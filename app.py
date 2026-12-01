from __future__ import annotations

import base64
import html
import json
from urllib.parse import urljoin
from urllib.request import Request, urlopen

import streamlit as st

from olive.agent import SYSTEM_PROMPT, ShopperAgent
from olive.catalog import load_catalog
from olive.config import get_settings
from olive.db import LocalDB
from olive.embeddings import Embeddings
from olive.geocode import enrich
from olive.pinecone_store import PineconeStore
from olive.vector_store import LocalVectorStore


st.set_page_config(
    page_title="Olive · Local personal shopper",
    page_icon=":material/local_florist:",
    layout="wide",
    initial_sidebar_state="collapsed",
)


@st.cache_resource
def runtime():
    settings = get_settings()
    items = enrich(load_catalog(settings.dataset_file))
    embedder = Embeddings(settings)
    store = LocalVectorStore(settings.index_file, embedder)
    store.build(items)
    pinecone = PineconeStore(settings)
    if pinecone.enabled and embedder.client:
        pinecone.upsert(items, store.vectors)
    db = LocalDB(settings.db_file)
    return settings, items, store, ShopperAgent(settings, store, db), db, pinecone


def _initialise_session() -> None:
    if "messages" not in st.session_state:
        st.session_state.messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "assistant",
                "content": (
                    "Hey, I'm Olive — your shortcut to Berlin's best independent labels. "
                    "Tell me what you're hunting for, or drop an outfit pic."
                ),
            },
        ]
    if "last_results" not in st.session_state:
        st.session_state.last_results = []

    # Older app runs could render and persist the same assistant response twice.
    # Clean those duplicate turns once when the session is restored.
    cleaned_messages = []
    seen_messages = set()
    for message in st.session_state.messages:
        fingerprint = (message.get("role"), str(message.get("content", "")))
        if fingerprint in seen_messages:
            continue
        seen_messages.add(fingerprint)
        cleaned_messages.append(message)
    st.session_state.messages = cleaned_messages


def _render_image_content(content: list[dict]) -> None:
    for part in content:
        if part.get("type") != "image_url":
            continue
        url = part.get("image_url", {}).get("url", "")
        if "," in url and url.startswith("data:"):
            st.image(base64.b64decode(url.split(",", 1)[1]), width=240, alt="Uploaded outfit")


def _render_messages(container) -> None:
    with container:
        for message in st.session_state.messages:
            if message.get("role") not in {"user", "assistant"}:
                continue
            content = message.get("content", "")
            if not content:
                continue
            avatar = ":material/local_florist:" if message["role"] == "assistant" else ":material/person:"
            with st.chat_message(message["role"], avatar=avatar):
                if isinstance(content, str):
                    st.markdown(content)
                elif isinstance(content, list):
                    text = "\n".join(
                        part.get("text", "") for part in content if part.get("type") == "text"
                    )
                    if text:
                        st.markdown(text)
                    _render_image_content(content)


def _catalog_price(item) -> str:
    price = item.price_eur if hasattr(item, "price_eur") else item.get("price", item.get("price_eur"))
    if price is not None and float(price) > 0:
        return f"€{float(price):,.2f}"
    price_range = item.price_range if hasattr(item, "price_range") else item.get("price_range", "")
    return price_range or "See current price"


def _item_value(item, key: str, default=""):
    return getattr(item, key, item.get(key, default) if isinstance(item, dict) else default)


def _first_url(*values: str) -> str:
    return next((value for value in values if isinstance(value, str) and value.startswith(("https://", "http://"))), "")


@st.cache_data(ttl=3600, max_entries=256)
def get_brand_snapshot(website_url: str) -> dict[str, str]:
    """Return Firecrawl screenshot/branding and OG-image fallbacks for a brand site."""
    if not website_url:
        return {}

    snapshot: dict[str, str] = {}
    settings = get_settings()
    if settings.firecrawl_api_key:
        try:
            from firecrawl import Firecrawl

            client = Firecrawl(api_key=settings.firecrawl_api_key)
            result = client.scrape(website_url, formats=["screenshot", "branding"])
            payload = result if isinstance(result, dict) else vars(result)
            data = payload.get("data", payload)
            if not isinstance(data, dict):
                data = vars(data) if hasattr(data, "__dict__") else {}
            metadata = data.get("metadata", payload.get("metadata", {}))
            if not isinstance(metadata, dict) and hasattr(metadata, "__dict__"):
                metadata = vars(metadata)
            branding = data.get("branding", payload.get("branding", {}))
            if not isinstance(branding, dict) and hasattr(branding, "__dict__"):
                branding = vars(branding)
            snapshot["screenshot_url"] = _first_url(data.get("screenshot"), payload.get("screenshot"))
            snapshot["og_image"] = _first_url(
                metadata.get("ogImage"), metadata.get("og:image"), data.get("ogImage")
            )
            snapshot["logo_url"] = _first_url(branding.get("logo"), branding.get("logo_url"))
            snapshot["colors"] = json.dumps(branding.get("colors", {})) if branding.get("colors") else ""
        except Exception:
            pass

    # Firecrawl metadata is the preferred source, but this keeps the fallback
    # useful when an existing deployment has no Firecrawl key yet.
    if not snapshot.get("og_image"):
        try:
            request = Request(website_url, headers={"User-Agent": "Olive/1.0 (+fashion catalogue)"})
            with urlopen(request, timeout=12) as response:
                source = response.read(1_000_000).decode("utf-8", errors="ignore")
            for marker in ('property="og:image"', "property='og:image'", 'name="twitter:image"'):
                position = source.lower().find(marker)
                if position < 0:
                    continue
                tag_start = source.rfind("<meta", 0, position)
                tag_end = source.find(">", position)
                tag = source[tag_start : tag_end + 1]
                content_marker = "content="
                content_start = tag.lower().find(content_marker)
                if content_start >= 0:
                    quote = tag[content_start + len(content_marker)]
                    value_start = content_start + len(content_marker) + 1
                    value_end = tag.find(quote, value_start)
                    if value_end > value_start:
                        snapshot["og_image"] = urljoin(website_url, html.unescape(tag[value_start:value_end]))
                        break
        except Exception:
            pass
    snapshot["image_url"] = _first_url(snapshot.get("og_image"), snapshot.get("screenshot_url"))
    return snapshot


def _item_visual(item) -> str:
    direct = _first_url(_item_value(item, "image_url"), _item_value(item, "og_image"))
    if direct:
        return direct
    snapshot = get_brand_snapshot(_item_value(item, "website"))
    return snapshot.get("image_url", "")


def _one_line(value: str, limit: int = 92) -> str:
    text = " ".join(str(value or "").split())
    return text if len(text) <= limit else f"{text[: limit - 1].rstrip()}…"


def _render_lookbook(items) -> None:
    if not items:
        with st.container(border=True):
            st.subheader("Your edit is waiting", divider=False)
            st.caption("Ask Olive for a vibe, occasion, city, or budget and your storefront will come alive here.")
            st.markdown(":material/auto_awesome: **Try:** “A sharp Berlin look under €200”")
        return

    st.caption(f"{len(items)} pieces pulled from the Olive catalogue")

    cards = st.grid(columns=2, min_column_width=210, gap="small")
    for item in items:
        with cards.container(border=True):
            brand = _item_value(item, "brand_name", "Independent label")
            title = _item_value(item, "product_name") or brand
            image_url = _item_visual(item)
            if image_url:
                st.image(image_url, width="stretch", alt=f"{title} product image")
            else:
                st.caption("Brand visual coming soon")
            st.badge(brand, icon=":material/verified:", color="green")
            st.markdown(f"**{title}**")
            description = _item_value(item, "description") or _item_value(item, "categories") or "Independent German label"
            st.caption(_one_line(description))
            st.markdown(f"**{_catalog_price(item)}**")
            shop_url = _item_value(item, "product_url") or _item_value(item, "website")
            if shop_url:
                st.link_button("Shop piece ↗", shop_url, width="stretch")

    # Each expander is an iframe-free, cached storefront snapshot.
    brand_urls = {}
    for item in items:
        brand = _item_value(item, "brand_name")
        website = _item_value(item, "website")
        if brand and website:
            brand_urls[brand] = website
    for brand, website in brand_urls.items():
        with st.expander(f"{brand} storefront preview", icon=":material/storefront:"):
            snapshot = get_brand_snapshot(website)
            preview_url = snapshot.get("screenshot_url") or snapshot.get("image_url")
            if preview_url:
                st.image(preview_url, width="stretch", alt=f"{brand} storefront preview")
            else:
                st.caption("A visual snapshot is not available for this shop yet.")
            st.link_button("Open Brand Website ↗", website, width="stretch")

@st.dialog("Reviewer queue", width="large")
def reviewer_queue(db: LocalDB, settings) -> None:
    st.caption("A quick human check before a new label joins the Olive edit.")
    password = st.text_input("Reviewer password", type="password", key="reviewer_drawer_password", placeholder="Enter password")
    if password != settings.reviewer_password:
        st.info("Enter the reviewer password to view pending submissions.", icon=":material/lock:")
        return

    pending = db.list_candidates(status="new")
    if not pending:
        st.success("The queue is clear.", icon=":material/check_circle:")
        return
    st.badge(f"{len(pending)} pending", color="orange", icon=":material/schedule:")
    for candidate in pending:
        with st.container(border=True):
            st.subheader(candidate.name, divider=False)
            st.caption(f"{candidate.city or 'Germany'} · {candidate.category or 'Fashion'} · submitted by {candidate.submitted_by}")
            st.markdown(candidate.website or "No website supplied")
            approve, reject = st.columns(2, vertical_alignment="bottom")
            if approve.button("Approve", key=f"drawer-approve-{candidate.id}", icon=":material/check:", width="stretch"):
                db.update_candidate(candidate.id, "approved", "Approved in reviewer drawer")
                st.toast(f"{candidate.name} approved", icon=":material/check_circle:")
                st.rerun()
            if reject.button("Reject", key=f"drawer-reject-{candidate.id}", icon=":material/close:", width="stretch"):
                db.update_candidate(candidate.id, "rejected", "Rejected in reviewer drawer")
                st.toast(f"{candidate.name} rejected", icon=":material/delete:")
                st.rerun()


settings, catalog, store, agent, db, pinecone = runtime()
_initialise_session()

with st.container(horizontal=True, vertical_alignment="center"):
    st.markdown("# :green[:material/local_florist:] Olive")
    st.badge("Berlin · DE", icon=":material/location_on:", color="green")
    st.badge("Bilingual", icon=":material/language:", color="blue")
    if st.button("Reviewer queue", icon=":material/admin_panel_settings:", type="secondary"):
        reviewer_queue(db, settings)

st.caption("Independent German fashion, edited with instinct — not endless scrolling.")

chat_left, storefront = st.columns([1.2, 1], gap="large", vertical_alignment="top")
with chat_left:
    st.header("Your personal edit", icon=":material/chat_bubble:")
    st.caption("Tell Olive the mood. She'll do the digging.")
    _render_messages(st.container())

with storefront:
    st.header("The lookbook", icon=":material/style:")
    st.caption("Live picks from local labels")
    _render_lookbook(st.session_state.last_results)

prompt = st.chat_input(
    "Try “linen tailoring for a gallery opening” …",
    accept_file=True,
    file_type=["png", "jpg", "jpeg", "webp"],
    submit_mode="disable",
)

if prompt is not None:
    uploaded_files = prompt.files or []
    text = prompt.text or ""
    content: str | list[dict] = text
    if uploaded_files:
        parts: list[dict] = [{"type": "text", "text": text}]
        for uploaded in uploaded_files:
            encoded = base64.b64encode(uploaded.getvalue()).decode("ascii")
            parts.append({"type": "image_url", "image_url": {"url": f"data:{uploaded.type};base64,{encoded}"}})
        content = parts

    if text or uploaded_files:
        st.session_state.messages.append({"role": "user", "content": content})
        with chat_left:
            with st.chat_message("user", avatar=":material/person:"):
                if text:
                    st.markdown(text)
                for uploaded in uploaded_files:
                    st.image(uploaded, width=240, alt="Uploaded outfit")

        with st.status("Styling your shortlist…", expanded=True) as status:
            try:
                answer, results, tools = agent.answer(st.session_state.messages)
                st.session_state.last_results = results
                status.update(label="Your edit is ready", state="complete", expanded=False)
            except Exception as exc:
                status.update(label="Olive hit a snag", state="error", expanded=True)
                st.error(str(exc), icon=":material/error:")
                answer, tools = "", []

        if answer:
            st.session_state.messages.append({"role": "assistant", "content": answer})
        db.log_chat("streamlit-session", "de", st.session_state.messages, tools, "gpt-4o-mini")
        st.rerun()
