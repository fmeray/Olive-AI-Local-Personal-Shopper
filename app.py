from __future__ import annotations

import base64
import html
import json
import re
from uuid import uuid4
from urllib.parse import urljoin
from urllib.request import Request, urlopen

import streamlit as st

from olive.agent import ShopperAgent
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
    store.load_or_build(items)
    pinecone = PineconeStore(settings)
    db = LocalDB(settings.db_file)
    return settings, items, store, ShopperAgent(settings, store, db, pinecone), db, pinecone


def _initialise_session() -> None:
    if "messages" not in st.session_state:
        st.session_state.messages = [
            {
                "role": "assistant",
                "content": (
                    "Hey, I'm Olive — your shortcut to Berlin's best independent labels. "
                    "Tell me what you're hunting for, or drop an outfit pic."
                ),
            },
        ]
    st.session_state.setdefault("thread_id", f"streamlit-{uuid4().hex}")
    if "last_results" not in st.session_state:
        st.session_state.last_results = []
    st.session_state.setdefault("recently_viewed", [])
    st.session_state.setdefault("feedback", {})
    # Remove this key from sessions created by the former quick-filter UI.
    st.session_state.pop("style_filters", None)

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


@st.dialog("Reviewer drawer", width="large")
def reviewer_drawer(settings, pinecone) -> None:
    """Run the opt-in Pinecone product enrichment job from the UI."""
    st.caption("Enrich products from brand URLs already stored in Pinecone.")
    password = st.text_input(
        "Reviewer password",
        type="password",
        key="app_reviewer_password",
        placeholder="Enter the configured reviewer password",
    )
    if password != settings.reviewer_password:
        st.info("Enter the configured reviewer password to continue.", icon=":material/lock:")
        return

    st.caption(f"Pinecone: {pinecone.status}")
    force = st.checkbox("Re-scrape brands updated within the last 14 days", key="enrich_force")
    if st.button("Enrich catalog products", type="primary", icon=":material/auto_awesome:"):
        from olive.enrich_products import enrich_products

        with st.status("Enriching products…", expanded=True) as status:
            try:
                summary = enrich_products(force=force)
                st.json(summary)
                status.update(label="Catalog enrichment complete", state="complete")
            except Exception as exc:
                status.update(label="Catalog enrichment failed", state="error")
                st.error(str(exc), icon=":material/error:")


def _text_without_images(text: str) -> str:
    """Prevent model-emitted image markdown from rendering in the conversation."""
    text = re.sub(r"!\[[^]]*\]\([^)]*\)", "", text)
    text = re.sub(r"<img\b[^>]*>", "", text, flags=re.IGNORECASE)
    return "\n".join(
        line for line in text.splitlines()
        if not re.fullmatch(r"\s*(?:[-*+•◦○o]|\d+[.)])\s*", line)
    )


def _stream_without_images(chunks):
    """Stream assistant text while withholding incomplete image markup."""
    buffer = ""
    for chunk in chunks:
        buffer += chunk
        while buffer:
            starts = [position for position in (buffer.find("!["), buffer.lower().find("<img")) if position >= 0]
            if not starts:
                if len(buffer) <= 64:
                    break
                yield buffer[:-64]
                buffer = buffer[-64:]
                break

            start = min(starts)
            if start:
                yield buffer[:start]
                buffer = buffer[start:]
                continue

            if buffer.startswith("!["):
                match = re.match(r"!\[[^]]*\]\([^)]*\)", buffer)
                if match:
                    buffer = buffer[match.end():]
                    continue
            else:
                end = buffer.find(">")
                if end >= 0:
                    buffer = buffer[end + 1:]
                    continue
            break

    if buffer:
        yield _text_without_images(buffer)


def _render_image_content(content: list[dict]) -> None:
    """Show only images explicitly uploaded by the user."""
    for part in content:
        if part.get("type") != "image_url":
            continue
        url = part.get("image_url", {}).get("url", "")
        if "," in url and url.startswith("data:"):
            st.image(base64.b64decode(url.split(",", 1)[1]), width=240, alt="Uploaded outfit")


def _render_messages(container, db: LocalDB) -> None:
    with container:
        for index, message in enumerate(st.session_state.messages):
            if message.get("role") not in {"user", "assistant"}:
                continue
            content = message.get("content", "")
            if not content:
                continue
            avatar = ":material/local_florist:" if message["role"] == "assistant" else ":material/person:"
            with st.chat_message(message["role"], avatar=avatar):
                if isinstance(content, str):
                    st.markdown(_text_without_images(content))
                elif isinstance(content, list):
                    text = "\n".join(
                        part.get("text", "") for part in content if part.get("type") == "text"
                    )
                    if text:
                        st.markdown(_text_without_images(text))
                    if message["role"] == "user":
                        _render_image_content(content)
                if message["role"] == "assistant" and index > 0:
                    rating = st.feedback("thumbs", key=f"feedback-{index}")
                    if rating is not None and rating != st.session_state.feedback.get(str(index)):
                        st.session_state.feedback[str(index)] = rating
                        db.record_feedback("streamlit-session", str(index), rating)


@st.dialog("Piece details", width="large")
def product_detail(item) -> None:
    title = _item_value(item, "product_name") or _item_value(item, "brand_name", "Olive pick")
    brand = _item_value(item, "brand_name", "Independent label")
    st.badge(brand, icon=":material/verified:", color="green")
    st.subheader(title, divider=False)
    st.markdown(f"**{_catalog_price(item)}**")
    description = _item_value(item, "description") or _item_value(item, "categories")
    if description:
        st.write(description)
    city = _item_value(item, "city")
    if city:
        st.caption(f":material/location_on: {city} · independent German label")
    shop_url = _item_value(item, "product_url") or _item_value(item, "website")
    if shop_url:
        st.link_button("Shop this piece ↗", shop_url, width="stretch")


def _remember_recent(item) -> None:
    item_data = item.to_dict() if hasattr(item, "to_dict") else dict(item)
    item_id = item_data.get("id") or item_data.get("product_url") or item_data.get("brand_name")
    recent = [entry for entry in st.session_state.recently_viewed if entry.get("id") != item_id]
    recent.insert(0, item_data)
    st.session_state.recently_viewed = recent[:8]


def _render_recently_viewed() -> None:
    recent = st.session_state.recently_viewed
    if not recent:
        return
    st.caption("Recently viewed")
    labels = [item.get("product_name") or item.get("brand_name", "Olive pick") for item in recent]
    choice_label = st.pills(
        "Recently viewed pieces",
        labels,
        selection_mode="single",
        key="recent_choice",
        label_visibility="collapsed",
    )
    if choice_label:
        choice = recent[labels.index(choice_label)]
        product_detail(choice)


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
    """Return a persisted Firecrawl snapshot, refreshing only when expired."""
    if not website_url:
        return {}

    settings = get_settings()
    snapshot_db = LocalDB(settings.db_file)
    snapshot = snapshot_db.get_brand_snapshot(website_url, max_age_seconds=30 * 24 * 60 * 60)
    if snapshot:
        return snapshot

    snapshot = {}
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
    if snapshot:
        snapshot_db.save_brand_snapshot(website_url, snapshot)
    return snapshot


def _item_visual(item) -> str:
    """Return only catalogue media; never scrape while rendering cards.

    Brand snapshots remain available in the detail dialog, where the user has
    explicitly requested more information. Fetching them here made one slow
    website block the entire chat/lookbook rerun.
    """
    return _first_url(_item_value(item, "image_url"), _item_value(item, "og_image"))


def _one_line(value: str, limit: int = 92) -> str:
    text = " ".join(str(value or "").split())
    return text if len(text) <= limit else f"{text[: limit - 1].rstrip()}…"


def _build_user_content(text: str, uploaded_files) -> str | list[dict]:
    """Convert chat text and attachments into the OpenAI message format."""
    if not uploaded_files:
        return text

    parts: list[dict] = [{"type": "text", "text": text}]
    for uploaded in uploaded_files:
        encoded = base64.b64encode(uploaded.getvalue()).decode("ascii")
        parts.append({
            "type": "image_url",
            "image_url": {"url": f"data:{uploaded.type};base64,{encoded}"},
        })
    return parts


def _render_submitted_user_message(container, text: str, uploaded_files) -> None:
    with container:
        with st.chat_message("user", avatar=":material/person:"):
            if text:
                st.markdown(text)
            for uploaded in uploaded_files:
                st.image(uploaded, width=240, alt="Uploaded outfit")


def _handle_chat_submission(chat_prompt, agent: ShopperAgent, db: LocalDB, chat_left) -> None:
    """Persist one chat turn, run Olive, and refresh the conversation."""
    uploaded_files = chat_prompt.files or []
    text = chat_prompt.text or ""
    if not text and not uploaded_files:
        return

    content = _build_user_content(text, uploaded_files)
    st.session_state.messages.append({"role": "user", "content": content})
    _render_submitted_user_message(chat_left, text, uploaded_files)

    with st.status("Styling your shortlist…", expanded=True) as status:
        try:
            with chat_left:
                with st.chat_message("assistant", avatar=":material/local_florist:"):
                    answer = st.write_stream(
                        _stream_without_images(
                            agent.answer_stream(content, thread_id=st.session_state.thread_id)
                        )
                    )
                    answer = _text_without_images(answer)
            results = agent.last_results
            tools = getattr(agent, "last_tools", [])
            # A clarification turn should not erase the previous lookbook.
            if results:
                st.session_state.last_results = results
            status.update(label="Your edit is ready", state="complete", expanded=False)
        except Exception as exc:
            status.update(label="Olive hit a snag", state="error", expanded=True)
            st.error(str(exc), icon=":material/error:")
            answer, tools = "", []

    if answer:
        st.session_state.messages.append({"role": "assistant", "content": answer})
    db.log_chat(st.session_state.thread_id, "de", st.session_state.messages, tools, "gpt-4o-mini")
    st.rerun()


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
            logo_url = _item_value(item, "logo_url")
            if logo_url:
                st.image(logo_url, width=72, alt=f"{brand} logo")
            st.badge(brand, icon=":material/verified:", color="green")
            st.markdown(f"**{title}**")
            description = _item_value(item, "description") or _item_value(item, "categories") or "Independent German label"
            st.caption(_one_line(description))
            st.markdown(f"**{_catalog_price(item)}**")
            shop_url = _item_value(item, "product_url") or _item_value(item, "website")
            if shop_url:
                st.link_button("Shop piece ↗", shop_url, width="stretch")
            if st.button("View details", key=f"details-{_item_value(item, 'id', title)}", width="stretch", icon=":material/visibility:"):
                _remember_recent(item)
                product_detail(item)

    _render_recently_viewed()


settings, catalog, store, agent, db, pinecone = runtime()
_initialise_session()

with st.container(horizontal=True, vertical_alignment="center"):
    st.markdown("# :green[:material/local_florist:] Olive")
    st.badge("Berlin · DE", icon=":material/location_on:", color="green")
    st.badge("Bilingual", icon=":material/language:", color="blue")
    if st.button("Reviewer drawer", icon=":material/admin_panel_settings:"):
        reviewer_drawer(settings, pinecone)

st.caption("Independent German fashion, edited with instinct — not endless scrolling.")

chat_left, storefront = st.columns([1.2, 1], gap="large", vertical_alignment="top")
with chat_left:
    st.header("Your personal edit", icon=":material/chat_bubble:")
    st.caption("Tell Olive the mood — or use the + button to add or take a picture.")
    _render_messages(st.container(), db)

with storefront:
    st.header("The lookbook", icon=":material/style:")
    st.caption("Live picks from local labels")
    _render_lookbook(st.session_state.last_results)

chat_prompt = st.chat_input(
    "Try “linen tailoring for a gallery opening” …",
    # The native + attachment control supports image upload, pasted images,
    # and camera capture on devices whose browser exposes a camera picker.
    accept_file="multiple",
    file_type=["png", "jpg", "jpeg", "webp"],
    submit_mode="disable",
)

if chat_prompt is not None:
    _handle_chat_submission(chat_prompt, agent, db, chat_left)
