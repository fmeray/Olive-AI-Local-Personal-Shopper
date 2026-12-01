import base64

import streamlit as st
import streamlit.components.v1 as components

from olive.agent import SYSTEM_PROMPT, ShopperAgent
from olive.catalog import load_catalog
from olive.config import get_settings
from olive.db import LocalDB
from olive.embeddings import Embeddings
from olive.geocode import enrich
from olive.pinecone_store import PineconeStore
from olive.vector_store import LocalVectorStore


st.set_page_config(page_title="Olive · Local Personal Shopper", page_icon="🫒", layout="wide")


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


def render_card(item):
    with st.container(border=True):
        st.subheader(item.brand_name)
        st.caption(" · ".join(filter(None, [item.city, item.categories[:100]])))
        st.write(item.description[:280] + ("…" if len(item.description) > 280 else ""))
        if item.website:
            st.link_button("Visit verified shop", item.website)
        st.caption(f"Catalog similarity: {item.score:.2f} · source: approved local catalogue")


settings, catalog, store, agent, db, pinecone = runtime()
if "messages" not in st.session_state:
    st.session_state.messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "assistant", "content": "Hey! I'm Olive — your shortcut to Berlin's best independent fashion labels. Tell me what you're hunting for (or drop an outfit pic), and I'll pull the coolest local pieces for you."},
    ]
if "last_results" not in st.session_state:
    st.session_state.last_results = []

with st.sidebar:
    st.caption(f"Pinecone: {pinecone.status}")
    st.subheader("Reviewer queue")
    reviewer_password = st.text_input("Password", type="password")
    if reviewer_password == settings.reviewer_password:
        pending = db.list_candidates(status="new")
        if not pending:
            st.caption("No pending suggestions.")
        for candidate in pending:
            st.markdown(f"**{candidate.name}** — {candidate.website}")
            approve, reject = st.columns(2)
            if approve.button("Approve", key=f"sidebar-approve-{candidate.id}"):
                db.update_candidate(candidate.id, "approved", "Approved in sidebar")
                st.rerun()
            if reject.button("Reject", key=f"sidebar-reject-{candidate.id}"):
                db.update_candidate(candidate.id, "rejected", "Rejected in sidebar")
                st.rerun()

st.title("🫒 Olive")
st.caption("A bilingual personal shopper for independent German fashion and accessory brands.")

left, right = st.columns([1.3, 1], gap="large")
with left:
    st.subheader("Shopper chat")
    for message in st.session_state.messages:
        if message["role"] not in {"user", "assistant"}:
            continue
        content = message.get("content", "")
        if not isinstance(content, str) or not content:
            continue
        with st.chat_message(message["role"]):
            st.markdown(content)

    image = st.file_uploader("Optional outfit or inspiration image", type=["png", "jpg", "jpeg"], key="image")
    prompt = st.chat_input("Try: sustainable Berlin outfit under €150 for a summer wedding")
    if prompt:
        user_content: str | list[dict] = prompt
        if image:
            encoded = base64.b64encode(image.getvalue()).decode("ascii")
            user_content = [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": f"data:{image.type};base64,{encoded}"}},
            ]
        st.session_state.messages.append({"role": "user", "content": user_content})
        with st.chat_message("user"):
            st.markdown(prompt)
        with st.spinner("Searching the approved catalogue…"):
            answer, results, tools = agent.answer(st.session_state.messages)
        st.session_state.last_results = results
        model = "gpt-4o-mini"
        db.log_chat("streamlit-session", "de", st.session_state.messages, tools, model)
        st.rerun()

    if st.session_state.last_results:
        st.subheader("Recommendations")
        for item in st.session_state.last_results:
            render_card(item)

with right:
    with st.container():
        lookbook = st.session_state.last_results or catalog[:6]
        if lookbook:
            selected = st.selectbox("Live storefront", [item.brand_name for item in lookbook])
            selected_item = next(item for item in lookbook if item.brand_name == selected)
            for item in lookbook:
                with st.container(border=True):
                    st.markdown(f"**{item.brand_name}** · {item.city}")
                    st.caption(item.categories[:120])
                    if item.website:
                        st.link_button("Shop brand ↗", item.website)
                    if item.brand_name == selected and item.website:
                        try:
                            components.iframe(item.website, height=420, scrolling=True)
                        except Exception:
                            st.info("This shop blocks embedded previews. Use the direct shop link above.")
        else:
            st.info("The lookbook will populate after catalogue retrieval.")
