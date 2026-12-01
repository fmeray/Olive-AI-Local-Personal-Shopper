import streamlit as st
import pydeck as pdk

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
    tab_map, tab_inspector = st.tabs(["Brand map", "Agent inspector"])
    with tab_map:
        map_items = [x for x in (st.session_state.last_results or catalog) if x.latitude and x.longitude]
        if map_items:
            data = [{"lat": x.latitude, "lon": x.longitude, "name": x.brand_name, "city": x.city, "website": x.website} for x in map_items]
            layer = pdk.Layer("ScatterplotLayer", data=data, get_position="[lon, lat]", get_radius=5000, get_fill_color="[57, 181, 74, 190]", pickable=True)
            view = pdk.ViewState(latitude=51.1, longitude=10.4, zoom=5)
            st.pydeck_chart(pdk.Deck(layers=[layer], initial_view_state=view, tooltip={"html": "<b>{name}</b><br/>{city}<br/>{website}"}, map_style=None))
        else:
            st.info("No geocoded catalogue records are available yet. Add postal codes or configure pgeocode data.")
        st.caption(f"Showing {len(map_items)} approved catalogue location(s).")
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
