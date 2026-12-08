"""Password-gated human review queue for brand submissions."""

import streamlit as st

from olive.config import get_settings
from olive.db import LocalDB


st.set_page_config(
    page_title="Olive · Reviewer admin",
    page_icon=":material/admin_panel_settings:",
    layout="wide",
    initial_sidebar_state="expanded",
)
settings = get_settings()
db = LocalDB(settings.db_file)

st.title("Reviewer admin", anchor=False)
st.caption("Human review queue for customer and discovery brand submissions.")
st.page_link("app.py", label="Back to Olive", icon=":material/arrow_back:")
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

pending = db.list_candidates(status="new")
st.badge(f"{len(pending)} pending", color="orange", icon=":material/schedule:")
if not pending:
    st.success("No pending candidates.", icon=":material/check_circle:")
else:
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
