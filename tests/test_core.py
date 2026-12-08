from types import SimpleNamespace

import pytest

from olive.agent import ShopperAgent
from olive.config import Settings
from olive.db import LocalDB
from olive.embeddings import Embeddings
from olive.models import Candidate, CatalogItem
from olive.utils import https_url, slugify
from olive.vector_store import LocalVectorStore


def _item(id, doc_type="product", **kw):
    base = dict(brand_name="Brand", website="https://b.de", city="Berlin", postal_code="",
                country_code="DE", description="", categories="")
    base.update(kw)
    return CatalogItem(id=id, doc_type=doc_type, **base)


def test_https_url_normalises_and_rejects():
    assert https_url("/p/1", "https://shop.de/") == "https://shop.de/p/1"
    assert https_url("http://shop.de/x") == "https://shop.de/x"
    assert https_url("javascript:alert(1)") == ""
    assert https_url("") == ""


def test_slugify():
    assert slugify("Lala Berlin GmbH") == "lala-berlin-gmbh"
    assert slugify("!!!") == "brand"


@pytest.mark.parametrize("query,expected", [
    ("a warm wool coat for winter", "coat"),
    ("Ich suche einen Mantel", "coat"),
    ("black dresses under 200", "dress"),
    ("something for a gallery opening", ""),
    ("raincoats", ""),  # no false positive on substrings
])
def test_requested_garment_type(query, expected):
    assert ShopperAgent.requested_garment_type(query) == expected


def test_filter_garment_type_keeps_only_matches():
    items = [_item("1", product_name="Wool Coat"), _item("2", product_name="Grey Hoodie")]
    assert [i.id for i in ShopperAgent.filter_garment_type(items, "coat")] == ["1"]
    assert ShopperAgent.filter_garment_type(items, "") == items


def test_reviewer_password_rules():
    dev = Settings(_env_file=None, reviewer_password="change-me")
    assert dev.check_reviewer_password("change-me")
    assert not dev.check_reviewer_password("wrong")
    prod_default = Settings(_env_file=None, app_env="production", reviewer_password="change-me")
    assert not prod_default.reviewer_enabled
    assert not prod_default.check_reviewer_password("change-me")
    prod = Settings(_env_file=None, app_env="production", reviewer_password="s3cret")
    assert prod.check_reviewer_password("s3cret")


def test_local_vector_store_search_and_cache(tmp_path):
    embedder = Embeddings(SimpleNamespace(has_gemini=False))
    items = [
        _item("1", product_name="linen blazer", price_eur=150.0),
        _item("2", product_name="wool coat", price_eur=400.0, city="Hamburg"),
        _item("3", doc_type="brand", product_name=""),
    ]
    store = LocalVectorStore(tmp_path / "v.npz", embedder)
    assert store.load_or_build(items) is False
    results = store.search("linen blazer", k=5, filters={"doc_type": "product", "max_price": 200})
    assert [r.id for r in results] == ["1"]
    assert items[0].score == 0.0  # shared catalogue is not mutated
    assert LocalVectorStore(tmp_path / "v.npz", embedder).load_or_build(items) is True
    assert store.search("coat", filters={"city": "berlin", "doc_type": "product"})[0].id == "1"


def test_db_roundtrip(tmp_path):
    db = LocalDB(tmp_path / "olive.sqlite3")
    db.add_candidate(Candidate("c1", "Brand", "https://b.de"))
    assert [c.id for c in db.list_candidates("new")] == ["c1"]
    db.update_candidate("c1", "approved", "ok")
    assert db.list_candidates("new") == []
    with pytest.raises(ValueError):
        db.update_candidate("c1", "bogus")
    db.log_chat("t", "en", [{"role": "user", "content": "hi"}], [], "m")
    db.record_feedback("t", "1", 1)
    assert db.purge_chat_logs(30) == 0


def test_tracing_enabled_by_key_unless_disabled():
    assert Settings(_env_file=None, langchain_api_key="k").tracing_enabled
    assert not Settings(_env_file=None, langchain_api_key="k", langsmith_tracing=False).tracing_enabled
    assert not Settings(_env_file=None).tracing_enabled


def test_text_of_claude_content_blocks():
    from olive.agent import _text_of

    blocks = [{"type": "thinking", "thinking": ""}, {"type": "text", "text": "Hi"},
              {"type": "tool_use", "id": "t", "name": "x", "input": {}}]
    assert _text_of(blocks) == "Hi"
    assert _text_of("plain") == "plain"


def _profiles(**entries):
    return {bid: {"brand_name": bid, "status": status, "profile": profile, "source_url": "", "reviewer_notes": ""}
            for bid, (status, profile) in entries.items()}


def test_apply_profiles_merges_and_curates():
    from olive.catalog import apply_profiles

    items = [_item("a", "brand", brand_name="a"), _item("b", "brand", brand_name="b"),
             _item("c", "brand", brand_name="c"), _item("d", "brand", brand_name="d"),
             _item("p1", "product", brand_name="b", product_name="x")]
    profiles = _profiles(
        a=("draft", {"summary": "Minimal coats", "product_types": ["coats"], "price_tier": "premium",
                     "price_min_eur": 150.0, "price_max_eur": 400.0, "sells_fashion": True}),
        b=("rejected", {}),
        c=("draft", {"sells_fashion": False}),
    )
    kept = {item.id: item for item in apply_profiles(items, profiles)}
    assert set(kept) == {"a", "d"}  # rejected, non-fashion and the rejected brand's product removed
    assert kept["a"].description == "Minimal coats"
    assert kept["a"].product_types == ["coats"]
    assert kept["a"].price_range == "€150–400 · premium"


def test_local_search_profile_filters(tmp_path):
    embedder = Embeddings(SimpleNamespace(has_gemini=False))
    items = [
        _item("1", "brand", brand_name="CoatCo", product_types=["coats"], gender=["womenswear"], price_min_eur=300.0),
        _item("2", "brand", brand_name="ShoeCo", product_types=["shoes"], gender=["unisex"]),
        _item("3", "brand", brand_name="Unknown"),
    ]
    store = LocalVectorStore(tmp_path / "v.npz", embedder)
    store.load_or_build(items)
    ids = lambda **f: {r.id for r in store.search("x", k=10, filters={"doc_type": "brand", **f})}  # noqa: E731
    assert ids(product_types=("coats",)) == {"1"}
    assert ids(gender="menswear") == {"2", "3"}  # unisex and unknown gender are kept
    assert ids(product_types=("coats",), max_price=200) == set()


def test_garment_request_falls_back_to_profiled_brands(tmp_path):
    embedder = Embeddings(SimpleNamespace(has_gemini=False))
    store = LocalVectorStore(tmp_path / "v.npz", embedder)
    store.load_or_build([
        _item("1", "brand", brand_name="CoatCo", product_types=["coats"]),
        _item("2", "brand", brand_name="ShoeCo", product_types=["shoes"]),
    ])
    agent = ShopperAgent.__new__(ShopperAgent)  # retrieval only; no model needed
    agent.store, agent.pinecone = store, None
    assert [i.id for i in agent._search_catalog("a warm wool coat")] == ["1"]


def test_pinecone_metadata_round_trip():
    from olive.pinecone_store import item_from_metadata, item_metadata

    item = _item("1", "brand", product_types=["coats"], gender=["unisex"], price_min_eur=100.0, score=0.9)
    metadata = item_metadata(item)
    assert None not in metadata.values() and "score" not in metadata
    back = item_from_metadata("1", metadata, 0.5)
    assert back.product_types == ["coats"] and back.price_min_eur == 100.0 and back.score == 0.5
    legacy = item_from_metadata("p", {"doc_type": "product", "price": 49.0, "product_name": "Tee"})
    assert legacy.price_eur == 49.0 and legacy.product_types == []
