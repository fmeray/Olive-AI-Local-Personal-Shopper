"""Password-gated reviewer area: curated brand profiles and brand submissions."""

import streamlit as st

from olive.config import get_settings
from olive.db import LocalDB
from olive.profiles import PRODUCT_TYPES, BrandProfile


st.set_page_config(
    page_title="Olive · Admin",
    page_icon=":material/admin_panel_settings:",
    layout="wide",
    initial_sidebar_state="expanded",
)
settings = get_settings()
db = LocalDB(settings.db_file)

st.title("Reviewer admin", anchor=False)
st.caption("Curate the brand profiles Olive recommends from, and review new brand submissions.")
password = st.text_input(
    "Reviewer password",
    type="password",
    key="reviewer_admin_password",
    placeholder="Enter the configured password",
)
if not settings.reviewer_enabled:
    st.warning("Reviewer tools are disabled until REVIEWER_PASSWORD is set.", icon=":material/lock:")
    st.stop()
if not settings.check_reviewer_password(password):
    st.info("Enter the configured reviewer password to continue.", icon=":material/lock:")
    st.stop()

profiles_tab, submissions_tab, operations_tab = st.tabs(["Brand profiles", "Brand submissions", "Operations"])

with profiles_tab:
    profiles = db.list_profiles()
    counts = {status: sum(1 for p in profiles.values() if p["status"] == status)
              for status in ("draft", "approved", "rejected")}
    with st.container(horizontal=True, vertical_alignment="center"):
        st.badge(f"{counts['draft']} to review", color="orange", icon=":material/schedule:")
        st.badge(f"{counts['approved']} approved", color="green", icon=":material/check:")
        st.badge(f"{counts['rejected']} rejected", color="gray", icon=":material/close:")
        if st.button("Publish to search", icon=":material/publish:",
                     help="Rebuild the search index and Pinecone from the current profiles."):
            from olive.profiles import publish_brands

            with st.spinner("Publishing profiles…"):
                try:
                    st.success(f"Published: {publish_brands()}")
                    st.cache_resource.clear()  # the shopper app reloads the catalogue
                except Exception as exc:
                    st.error(str(exc), icon=":material/error:")

    if not profiles:
        st.info("No profiles yet. Draft them with `python -m olive.profiles`.", icon=":material/info:")
    else:
        status_filter = st.segmented_control(
            "Show", ["draft", "approved", "rejected"], default="draft", key="profile_status_filter"
        )
        shown = {bid: p for bid, p in profiles.items() if not status_filter or p["status"] == status_filter}
        if not shown:
            st.success("Nothing here.", icon=":material/check_circle:")
        else:
            brand_id = st.selectbox(
                "Brand", list(shown), format_func=lambda bid: shown[bid]["brand_name"], key="profile_brand"
            )
            entry = shown[brand_id]
            profile = BrandProfile.model_validate(entry["profile"])
            with st.container(border=True):
                st.subheader(entry["brand_name"], divider=False)
                if entry["source_url"]:
                    st.link_button("Open website ↗", entry["source_url"])
                if not profile.sells_fashion:
                    st.warning("The draft says this site does not sell fashion. Approve only if that is wrong.",
                               icon=":material/warning:")
                with st.form(f"profile-{brand_id}"):
                    summary = st.text_area("Shopper summary", profile.summary, height=100)
                    left, right = st.columns(2)
                    product_types = left.multiselect("Product types", PRODUCT_TYPES, profile.product_types)
                    gender = right.multiselect("For", ["womenswear", "menswear", "unisex"], profile.gender)
                    style_tags = left.text_input("Style tags (comma separated)", ", ".join(profile.style_tags))
                    materials = right.text_input("Materials (comma separated)", ", ".join(profile.materials))
                    tiers = ["", "budget", "mid", "premium", "luxury"]
                    price_tier = left.selectbox("Price tier", tiers, tiers.index(profile.price_tier or ""),
                                                help="budget < €50 · mid €50–150 · premium €150–400 · luxury > €400")
                    low, high = right.columns(2)
                    price_min = low.number_input("Min price €", value=profile.price_min_eur, min_value=0.0, step=10.0)
                    price_max = high.number_input("Max price €", value=profile.price_max_eur, min_value=0.0, step=10.0)
                    sustainability = st.text_input("Sustainability claims", profile.sustainability)
                    store_address = left.text_input("Berlin store address", profile.store_address)
                    shop_url = right.text_input("Shop URL", profile.shop_url)
                    notes = st.text_area("Reviewer notes", entry["reviewer_notes"], height=70)
                    approve, save, reject = st.columns(3)
                    action = None
                    if approve.form_submit_button("Approve", icon=":material/check:", type="primary", width="stretch"):
                        action = "approved"
                    if save.form_submit_button("Save as draft", icon=":material/save:", width="stretch"):
                        action = "draft"
                    if reject.form_submit_button("Reject", icon=":material/close:", width="stretch"):
                        action = "rejected"
                if action:
                    split = lambda text: [part.strip().lower() for part in text.split(",") if part.strip()]  # noqa: E731
                    edited = BrandProfile(
                        summary=summary.strip(), product_types=product_types, gender=gender,
                        style_tags=split(style_tags), materials=split(materials), price_tier=price_tier or None,
                        price_min_eur=price_min or None, price_max_eur=price_max or None,
                        sustainability=sustainability.strip(), store_address=store_address.strip(),
                        shop_url=shop_url.strip(), sells_fashion=profile.sells_fashion or action == "approved",
                    )
                    db.save_profile(brand_id, entry["brand_name"], edited.model_dump(), status=action,
                                    reviewer_notes=notes)
                    st.toast(f"{entry['brand_name']}: {action}. Publish to update search.", icon=":material/check:")
                    st.rerun()

with submissions_tab:
    pending = db.list_candidates(status="new")
    st.badge(f"{len(pending)} pending", color="orange", icon=":material/schedule:")
    if not pending:
        st.success("No pending candidates.", icon=":material/check_circle:")
    for candidate in pending:
        with st.container(border=True):
            st.subheader(candidate.name, divider=False)
            if candidate.website:
                st.link_button("Open website ↗", candidate.website, width="content")
            st.caption(f"{candidate.city} · {candidate.category} · submitted by {candidate.submitted_by}")
            notes = st.text_area("Reviewer notes", key=f"notes-{candidate.id}", height=90)
            approve, reject = st.columns(2, vertical_alignment="bottom")
            if approve.button("Approve", key=f"approve-{candidate.id}", icon=":material/check:", width="stretch"):
                db.update_candidate(candidate.id, "approved", notes)
                st.rerun()
            if reject.button("Reject", key=f"reject-{candidate.id}", icon=":material/close:", width="stretch"):
                db.update_candidate(candidate.id, "rejected", notes)
                st.rerun()

with operations_tab:
    st.subheader("Product enrichment", divider=False)
    st.caption("Scrape products from brand websites already in Pinecone (Firecrawl) and embed them (Gemini).")
    force = st.checkbox("Re-scrape brands updated within the last 14 days", key="enrich_force")
    if st.button("Enrich catalogue products", type="primary", icon=":material/auto_awesome:"):
        from olive.enrich_products import enrich_products

        with st.status("Enriching products…", expanded=True) as status:
            try:
                st.json(enrich_products(force=force))
                status.update(label="Catalogue enrichment complete", state="complete")
            except Exception as exc:
                status.update(label="Catalogue enrichment failed", state="error")
                st.error(str(exc), icon=":material/error:")
