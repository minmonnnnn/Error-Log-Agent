"""Incident Logger Assistant - Streamlit UI."""
from pathlib import Path

import pandas as pd
import streamlit as st

from src import agent, knowledge_base as kb
from src.schema import Incident, ResolutionStatus

SAMPLE_DIR = Path(__file__).parent / "data" / "sample_logs"
SEVERITY_COLOR = {"low": "green", "medium": "orange", "high": "red", "critical": "violet"}
CONFIDENCE_COLOR = {"low": "red", "medium": "orange", "high": "green"}

st.set_page_config(page_title="Incident Logger Assistant", layout="wide")


def badges(inc: Incident) -> None:
    cols = st.columns([1, 1, 1, 3])
    with cols[0]:
        st.badge(f"Severity: {inc.severity.value}", color=SEVERITY_COLOR[inc.severity.value])
    with cols[1]:
        st.badge(f"Confidence: {inc.confidence.value}", color=CONFIDENCE_COLOR[inc.confidence.value])
    with cols[2]:
        if inc.needs_review:
            st.badge("Needs human review", color="red")


def show_record(inc: Incident) -> None:
    badges(inc)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Machine", inc.machine)
    c2.metric("Line", inc.line)
    c3.metric("Error code", inc.error_code)
    c4.metric("Timestamp", inc.timestamp)
    st.markdown(f"**Summary:** {inc.summary}")
    st.markdown(f"**Probable cause:** {inc.probable_cause}")
    st.markdown(f"**Suggested fix:** {inc.suggested_fix}")
    if inc.actions_taken:
        st.markdown(f"**Actions taken:** {inc.actions_taken}")
    st.markdown(f"**Status:** {inc.resolution_status.value}")
    if inc.missing_info:
        st.caption("Missing info: " + ", ".join(inc.missing_info))


def reset_draft() -> None:
    for key in ("draft", "questions", "stage"):
        st.session_state.pop(key, None)


def load_sample() -> None:
    choice = st.session_state.sample_choice
    st.session_state.log_text = (
        (SAMPLE_DIR / choice).read_text(encoding="utf-8") if choice != "(none)" else ""
    )
    reset_draft()


# ------------------------------------------------------------------ header
st.title("Incident Logger Assistant")
if agent.is_mock_mode():
    st.warning("**Mock mode:** no ANTHROPIC_API_KEY found, so results are canned demo output, not real AI analysis.")
st.caption("Educational demo. Review all output with a qualified engineer before acting on it.")

tab_new, tab_kb = st.tabs(["New Incident", "Knowledge Base"])

# ------------------------------------------------------------ new incident
with tab_new:
    samples = ["(none)"] + sorted(p.name for p in SAMPLE_DIR.glob("*.txt"))
    st.selectbox("Load a sample log", samples, key="sample_choice", on_change=load_sample)
    log_text = st.text_area("Machine error log", key="log_text", height=180,
                            placeholder="Paste a raw error log here...")

    if st.button("Extract incident", type="primary"):
        if not log_text.strip():
            st.warning("Paste a log or pick a sample first.")
        else:
            reset_draft()
            try:
                with st.spinner("Analysing log..."):
                    draft = agent.extract_incident(log_text)
                st.session_state.draft = draft
                st.session_state.questions = agent.generate_followups(draft)
                st.session_state.stage = "followup" if st.session_state.questions else "review"
            except agent.ExtractionError as e:
                st.error(f"Could not get a valid record from the model. Please try again. ({e})")
            except Exception as e:  # network, auth, rate limit...
                st.error(f"Extraction failed: {e}")

    stage = st.session_state.get("stage")
    draft: Incident | None = st.session_state.get("draft")

    if draft and stage == "followup":
        st.divider()
        st.subheader("Follow-up questions")
        st.info("Some details are missing. Answer what you can (blank answers are ignored).")
        with st.form("followups"):
            answers = {q: st.text_input(q) for q in st.session_state.questions}
            submitted = st.form_submit_button("Submit answers")
        if submitted:
            try:
                with st.spinner("Updating record..."):
                    st.session_state.draft = agent.finalize_incident(draft, answers)
                st.session_state.stage = "review"
                st.rerun()
            except Exception as e:
                st.error(f"Could not update the record: {e}")
        if st.button("Skip questions"):
            st.session_state.stage = "review"
            st.rerun()

    if draft and stage == "review":
        st.divider()
        st.subheader("Review record")
        show_record(draft)

        similar = kb.find_similar(draft)
        if similar:
            st.subheader("Similar past incidents")
            for past, score in similar:
                with st.expander(f"{past.id} · {past.machine} · {past.error_code} (match score {score})"):
                    st.markdown(f"**Summary:** {past.summary}")
                    st.markdown(f"**Probable cause:** {past.probable_cause}")
                    st.markdown(f"**Suggested fix:** {past.suggested_fix}")
                    if past.actions_taken:
                        st.markdown(f"**Actions taken:** {past.actions_taken}")
        else:
            st.caption("No similar past incidents found.")

        st.subheader("Before saving")
        actions = st.text_area("Actions taken (optional)", value=draft.actions_taken)
        status = st.selectbox("Resolution status", [s.value for s in ResolutionStatus],
                              index=[s.value for s in ResolutionStatus].index(draft.resolution_status.value))
        if st.button("Confirm and save to knowledge base", type="primary"):
            final = draft.model_copy(update={
                "actions_taken": actions.strip(),
                "resolution_status": ResolutionStatus(status),
            })
            saved = kb.save_incident(final)
            reset_draft()
            st.session_state.saved_msg = f"Saved as {saved.id}."
            st.rerun()

    if msg := st.session_state.pop("saved_msg", None):
        st.success(msg)

# ---------------------------------------------------------- knowledge base
with tab_kb:
    incidents = kb.load_incidents()
    if not incidents:
        st.info("The knowledge base is empty. Save an incident from the New Incident tab.")
    else:
        f1, f2, f3 = st.columns([3, 1, 2])
        query = f1.text_input("Search keywords")
        severity = f2.selectbox("Severity", ["all", "low", "medium", "high", "critical"])
        machines = ["all"] + sorted({i.machine for i in incidents})
        machine = f3.selectbox("Machine", machines)

        results = kb.search_incidents(
            query,
            severity=None if severity == "all" else severity,
            machine=None if machine == "all" else machine,
        )
        st.caption(f"{len(results)} of {len(incidents)} incidents")
        if results:
            st.dataframe(
                pd.DataFrame([{
                    "ID": i.id, "Time": i.timestamp, "Machine": i.machine, "Line": i.line,
                    "Error code": i.error_code, "Severity": i.severity.value,
                    "Confidence": i.confidence.value, "Status": i.resolution_status.value,
                } for i in results]),
                hide_index=True, width="stretch",
            )
            for inc in results:
                with st.expander(f"{inc.id} · {inc.machine} · {inc.error_code}"):
                    show_record(inc)
                    st.text_area("Raw log", inc.raw_log, height=120, disabled=True, key=f"raw_{inc.id}")
