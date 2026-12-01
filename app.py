import streamlit as st
import streamlit.components.v1 as components

from olive.agent import ShopperAgent
from olive.catalog import load_catalog
from olive.config import get_settings
from olive.db import LocalDB
from olive.embeddings import Embeddings
from olive.geocode import enrich
from olive.vector_store import LocalVectorStore
from olive.vision import VisionService


st.set_page_config(page_title="Olive · Local Personal Shopper", page_icon="🫒", layout="wide")


@st.cache_resource
def runtime():
    settings = get_settings()
    items = enrich(load_catalog(settings.dataset_file))
    embedder = Embeddings(settings)
    store = LocalVectorStore(settings.index_file, embedder)
    store.build(items)
    db = LocalDB(settings.db_file)
    return settings, items, store, ShopperAgent(settings, store, VisionService(settings), db), db


def render_card(item):
    with st.container(border=True):
        st.subheader(item.brand_name)
        st.caption(" · ".join(filter(None, [item.city, item.categories[:100]])))
        st.write(item.description[:280] + ("…" if len(item.description) > 280 else ""))
        if item.website:
            st.link_button("Visit verified shop", item.website)
        st.caption(f"Catalog similarity: {item.score:.2f} · source: approved local catalogue")


settings, catalog, store, agent, db = runtime()
if "messages" not in st.session_state:
    st.session_state.messages = []
if "last_results" not in st.session_state:
    st.session_state.last_results = []
if "inspector" not in st.session_state:
    st.session_state.inspector = {}

with st.sidebar:
    st.subheader("Reviewer queue")
    reviewer_password = st.text_input("Password", type="password")
    if reviewer_password == settings.reviewer_password:
        pending = db.list_candidates(status="new")
        if not pending:
            st.caption("No pending suggestions.")
        for candidate in pending:
            st.markdown(f"**{candidate.name}**  \\n+{candidate.website}")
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
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    image = st.file_uploader("Optional outfit or inspiration image", type=["png", "jpg", "jpeg"], key="image")
    prompt = st.chat_input("Try: sustainable Berlin outfit under €150 for a summer wedding")
    if prompt:
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)
        image_bytes = image.getvalue() if image else None
        image_type = image.type if image else "image/jpeg"
        with st.spinner("Searching the approved catalogue…"):
            answer, results, tools, visual = agent.answer(prompt, image_bytes, image_type)
        st.session_state.messages.append({"role": "assistant", "content": answer})
        st.session_state.last_results = results
        st.session_state.inspector = {"tools": tools, "visual": visual, "query": prompt, "model": settings.openai_chat_model if settings.has_openai else "local grounded fallback"}
        db.log_chat("streamlit-session", "de", st.session_state.messages[-10:], tools, st.session_state.inspector["model"])
        st.rerun()

    if st.session_state.last_results:
        st.subheader("Recommendations")
        for item in st.session_state.last_results:
            render_card(item)

with right:
    tab_lookbook, tab_inspector = st.tabs(["Brand lookbook", "Agent inspector"])
    with tab_lookbook:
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
    with tab_inspector:
        inspector = st.session_state.inspector
        if inspector:
            st.json(inspector)
        else:
            st.info("The inspector will show retrieved filters, visual descriptors, tools, and model after your first request.")

st.divider()
with st.expander("Suggest a local brand"):
    with st.form("candidate_form"):
        name = st.text_input("Brand name")
        website = st.text_input("Website")
        city = st.text_input("City")
        category = st.text_input("Category")
        contact = st.text_input("Contact (optional)")
        if st.form_submit_button("Submit for review"):
            if name and website:
                agent.submit_candidate(name, website, city, category, contact)
                st.success("Thanks — the brand was added to the reviewer queue.")
            else:
                st.error("Brand name and website are required.")
