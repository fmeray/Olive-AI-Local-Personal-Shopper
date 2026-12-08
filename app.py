"""Olive Streamlit entry point: shopper chat plus lookbook."""

from __future__ import annotations

import base64
import re
from uuid import uuid4

import streamlit as st

from olive.agent import ShopperAgent
from olive.catalog import load_catalog
from olive.config import get_settings
from olive.db import LocalDB
from olive.embeddings import Embeddings
from olive.geocode import enrich
from olive.pinecone_store import PineconeStore
from olive.utils import get_logger
from olive.vector_store import LocalVectorStore

log = get_logger("olive.app")
GREETING = (
    "Hey, I'm Olive — your shortcut to Berlin's best independent labels. "
    "Tell me what you're hunting for, or drop an outfit pic."
)
_GERMAN_HINTS = re.compile(r"\b(ich|und|nicht|eine?n?|der|die|das|für|mit|suche|bitte|unter)\b", re.IGNORECASE)


st.set_page_config(
    page_title="Olive · Local personal shopper",
    page_icon=":material/local_florist:",
    layout="wide",
    initial_sidebar_state="collapsed",
)


@st.cache_resource(show_spinner="Loading the Olive catalogue…")
def runtime():
    settings = get_settings()
    if not settings.has_gemini:
        raise RuntimeError("GEMINI_API_KEY is not configured.")
    if settings.is_production and not settings.reviewer_enabled:
        log.warning("REVIEWER_PASSWORD is unset or default; reviewer tools are disabled in production.")
    items = enrich(load_catalog(settings.dataset_file))
    store = LocalVectorStore(settings.index_file, Embeddings(settings))
    store.load_or_build(items)
    pinecone = PineconeStore(settings)
    db = LocalDB(settings.db_file)
    purged = db.purge_chat_logs(settings.chat_log_retention_days)
    if purged:
        log.info("Purged %d chat logs older than %d days", purged, settings.chat_log_retention_days)
    log.info("Olive ready: %d catalogue records, Pinecone %s", len(items), pinecone.status)
    return settings, ShopperAgent(settings, store, db, pinecone), db, pinecone


def _initialise_session() -> None:
    st.session_state.setdefault("messages", [{"role": "assistant", "content": GREETING}])
    st.session_state.setdefault("thread_id", f"streamlit-{uuid4().hex}")
    st.session_state.setdefault("last_results", [])
    st.session_state.setdefault("recently_viewed", [])
    st.session_state.setdefault("feedback", {})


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
    if not settings.reviewer_enabled:
        st.warning("Reviewer tools are disabled until REVIEWER_PASSWORD is set.", icon=":material/lock:")
        return
    if not settings.check_reviewer_password(password):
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
                log.exception("Catalog enrichment failed")
                status.update(label="Catalog enrichment failed", state="error")
                st.error(str(exc), icon=":material/error:")  # reviewer-only, so details are useful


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


def _render_messages(container, db: LocalDB, thread_id: str) -> None:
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
                        db.record_feedback(thread_id, str(index), rating)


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


def _one_line(value: str, limit: int = 92) -> str:
    text = " ".join(str(value or "").split())
    return text if len(text) <= limit else f"{text[: limit - 1].rstrip()}…"


def _build_user_content(text: str, uploaded_files) -> str | list[dict]:
    """Convert chat text and attachments into LangChain multimodal message parts."""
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


def _loggable(content: str | list[dict]) -> str:
    """Text-only view of a message: user photos are never persisted."""
    if isinstance(content, str):
        return content
    text = "\n".join(part.get("text", "") for part in content if part.get("type") == "text")
    images = sum(1 for part in content if part.get("type") == "image_url")
    return f"{text}\n[{images} image(s) omitted]" if images else text


def _detect_language(text: str) -> str:
    return "de" if len(_GERMAN_HINTS.findall(text)) >= 2 else "en"


def _render_submitted_user_message(container, text: str, uploaded_files) -> None:
    with container:
        with st.chat_message("user", avatar=":material/person:"):
            if text:
                st.markdown(text)
            for uploaded in uploaded_files:
                st.image(uploaded, width=240, alt="Uploaded outfit")


def _handle_chat_submission(chat_prompt, agent: ShopperAgent, db: LocalDB, settings, chat_left) -> None:
    """Persist one chat turn, run Olive, and refresh the conversation."""
    uploaded_files = chat_prompt.files or []
    text = (chat_prompt.text or "").strip()
    if not text and not uploaded_files:
        return
    limit = settings.max_upload_mb * 1024 * 1024
    if any(uploaded.size > limit for uploaded in uploaded_files):
        st.toast(f"Images must be under {settings.max_upload_mb} MB.", icon=":material/error:")
        return

    thread_id = st.session_state.thread_id
    content = _build_user_content(text, uploaded_files)
    st.session_state.messages.append({"role": "user", "content": content})
    _render_submitted_user_message(chat_left, text, uploaded_files)

    answer = ""
    with st.status("Styling your shortlist…", expanded=True) as status:
        try:
            with chat_left:
                with st.chat_message("assistant", avatar=":material/local_florist:"):
                    answer = st.write_stream(
                        _stream_without_images(agent.answer_stream(content, thread_id=thread_id))
                    )
                    answer = _text_without_images(answer if isinstance(answer, str) else "")
            results = agent.results_for(thread_id)
            # A clarification turn should not erase the previous lookbook.
            if results:
                st.session_state.last_results = results
            status.update(label="Your edit is ready", state="complete", expanded=False)
        except Exception:
            log.exception("Agent turn failed for thread %s", thread_id)
            status.update(label="Olive hit a snag", state="error", expanded=True)
            st.error("Something went wrong on our side. Please try again in a moment.", icon=":material/error:")

    if answer:
        st.session_state.messages.append({"role": "assistant", "content": answer})
    try:
        turn = [{"role": "user", "content": _loggable(content)}]
        if answer:
            turn.append({"role": "assistant", "content": answer})
        db.log_chat(thread_id, _detect_language(text), turn, agent.tools_for(thread_id), settings.gemini_model)
    except Exception:
        log.exception("Failed to persist chat log")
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


try:
    settings, agent, db, pinecone = runtime()
except Exception as exc:
    log.exception("Olive failed to start")
    detail = "Please try again later." if get_settings().is_production else str(exc)
    st.error(f"Olive could not start. {detail}", icon=":material/error:")
    st.stop()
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
    _render_messages(st.container(), db, st.session_state.thread_id)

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
    _handle_chat_submission(chat_prompt, agent, db, settings, chat_left)
