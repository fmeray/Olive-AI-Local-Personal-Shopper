"""Website tests with a fake agent: no API keys, no network."""

import json
import re
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from olive.config import Settings
from olive.db import LocalDB
from olive.embeddings import Embeddings
from olive.models import CatalogItem
from olive.vector_store import LocalVectorStore
from olive.web.app import create_app
from olive.web.runtime import Runtime


def _brand(id, name, **kw):
    base = dict(website=f"https://{id}.de", city="Berlin", postal_code="", country_code="DE",
                description=f"{name} makes things", categories="")
    base.update(kw)
    return CatalogItem(id=id, doc_type="brand", brand_name=name, **base)


class FakeAgent:
    def __init__(self, results, fail=False):
        self.results, self.fail, self.calls = results, fail, []

    def answer_stream(self, content, thread_id):
        self.calls.append((content, thread_id))
        if self.fail:
            raise RuntimeError("model down")
        yield "Try **Coat Co**"
        yield " for a warm coat."

    def results_for(self, thread_id):
        return self.results

    def tools_for(self, thread_id):
        return ["search_catalog"]


@pytest.fixture
def make_client(tmp_path):
    def factory(fail=False):
        items = [
            _brand("1", "Coat Co", product_types=["coats"], gender=["menswear"], style_tags=["minimal"],
                   price_tier="premium", profile_status="draft", latitude=52.5, longitude=13.4),
            _brand("2", "Dress Lab", product_types=["dresses"], gender=["womenswear"], style_tags=["romantic"],
                   profile_status="approved"),
            _brand("3", "Unknown Label"),
        ]
        store = LocalVectorStore(tmp_path / "v.npz", Embeddings(SimpleNamespace(has_gemini=False)))
        store.load_or_build(items)
        settings = Settings(_env_file=None, local_db_path=str(tmp_path / "db.sqlite3"))
        agent = FakeAgent([items[0]], fail=fail)
        runtime = Runtime(settings=settings, db=LocalDB(tmp_path / "db.sqlite3"), store=store, agent=agent)
        client = TestClient(create_app(lambda: runtime))
        client.__enter__()
        client.runtime = runtime
        return client
    return factory


def _events(text):
    return [(event, json.loads(data)) for event, data in re.findall(r"event: (\w+)\ndata: (.*)", text)]


def test_pages_render(make_client):
    client = make_client()
    assert client.get("/").status_code == 200
    page = client.get("/brands")
    assert page.status_code == 200 and "Coat Co" in page.text and "Dress Lab" in page.text
    assert client.get("/brands/coat-co").status_code == 200
    assert client.get("/map").status_code == 200
    assert client.get("/healthz").json() == {"status": "ok", "brands": 3}


def test_unknown_page_is_404_html(make_client):
    response = make_client().get("/brands/does-not-exist")
    assert response.status_code == 404 and "<html" in response.text


def test_directory_filters(make_client):
    client = make_client()
    text = client.get("/brands", params={"type": "coats"}).text
    assert "Coat Co" in text and "Dress Lab" not in text
    text = client.get("/brands", params={"gender": "womenswear"}).text
    assert "Dress Lab" in text and "Coat Co" not in text and "Unknown Label" not in text
    text = client.get("/brands", params={"q": "romantic"}).text
    assert "Dress Lab" in text and "Coat Co" not in text


def test_security_headers(make_client):
    headers = make_client().get("/").headers
    assert "script-src 'self'" in headers["content-security-policy"]
    assert headers["x-frame-options"] == "DENY"


def test_chat_streams_answer_and_cards(make_client):
    client = make_client()
    response = client.post("/api/chat", data={"message": "a warm coat"})
    assert response.status_code == 200
    events = _events(response.text)
    kinds = [event for event, _ in events]
    assert kinds[:2] == ["token", "token"] and kinds[-2:] == ["results", "done"]
    card = dict(events)["results"]["cards"][0]
    assert card["title"] == "Coat Co" and card["brand_url"] == "/brands/coat-co"
    session = response.cookies.get("olive_session")
    assert session and re.fullmatch(r"[0-9a-f]{32}", session)
    # The same session keeps the same conversation thread.
    client.post("/api/chat", data={"message": "cheaper?"})
    threads = {thread for _, thread in client.runtime.agent.calls}
    assert threads == {f"web-{session}"}


def test_chat_logs_text_only(make_client, tmp_path):
    client = make_client()
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 100
    client.post("/api/chat", data={"message": "style this"}, files=[("images", ("a.png", png, "image/png"))])
    content, _ = client.runtime.agent.calls[0]
    assert content[1]["type"] == "image_url"  # the image reached the model…
    import sqlite3
    rows = sqlite3.connect(tmp_path / "db.sqlite3").execute("SELECT messages FROM chat_logs").fetchall()
    assert "[1 image(s) omitted]" in rows[0][0] and "base64" not in rows[0][0]  # …but was not stored


@pytest.mark.parametrize("data,files,status", [
    ({"message": ""}, None, 400),
    ({"message": "x" * 2001}, None, 413),
    ({"message": "hi"}, [("images", ("a.pdf", b"%PDF", "application/pdf"))], 415),
])
def test_chat_validation(make_client, data, files, status):
    response = make_client().post("/api/chat", data=data, files=files)
    assert response.status_code == status and "error" in response.json()


def test_chat_error_is_generic(make_client):
    events = _events(make_client(fail=True).post("/api/chat", data={"message": "hi"}).text)
    assert events[-1][0] == "error" and "model down" not in events[-1][1]["message"]


def test_chat_rate_limit(make_client):
    client = make_client()
    codes = [client.post("/api/chat", data={"message": "hi"}).status_code for _ in range(21)]
    assert codes[:20] == [200] * 20 and codes[20] == 429


def test_feedback(make_client):
    client = make_client()
    assert client.post("/api/feedback", json={"message_id": "abc", "rating": 1}).json() == {"ok": True}
    assert client.post("/api/feedback", json={"message_id": "abc", "rating": 5}).status_code == 422
