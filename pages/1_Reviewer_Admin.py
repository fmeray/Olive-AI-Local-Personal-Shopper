import streamlit as st

from olive.config import get_settings
from olive.db import LocalDB


st.set_page_config(page_title="Olive Reviewer Admin", page_icon="🫒")
settings = get_settings()
db = LocalDB(settings.db_file)

st.title("Reviewer admin")
st.caption("Human review queue for customer and discovery brand submissions.")
password = st.text_input("Reviewer password", type="password")
if password != settings.reviewer_password:
    st.info("Enter the configured reviewer password to continue.")
    st.stop()

pending = db.list_candidates(status="new")
if not pending:
    st.success("No pending candidates.")
else:
    for candidate in pending:
        with st.container(border=True):
            st.subheader(candidate.name)
            st.write(candidate.website)
            st.caption(f"{candidate.city} · {candidate.category} · submitted by {candidate.submitted_by}")
            notes = st.text_area("Reviewer notes", key=f"notes-{candidate.id}")
            approve, reject = st.columns(2)
            if approve.button("Approve", key=f"approve-{candidate.id}"):
                db.update_candidate(candidate.id, "approved", notes)
                st.rerun()
            if reject.button("Reject", key=f"reject-{candidate.id}"):
                db.update_candidate(candidate.id, "rejected", notes)
                st.rerun()
