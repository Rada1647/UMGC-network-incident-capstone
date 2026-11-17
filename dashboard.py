import streamlit as st

from capstone.client import ApiClient, ClientError
from capstone.contracts import ReviewStatus, StoredAnalysis
from capstone.csv_adapter import RowError, parse_export
from capstone.review_export import export_review_csv

PRIORITIES = ["high", "medium", "low"]
STATUSES: tuple[ReviewStatus, ...] = ("unreviewed", "reviewed", "dismissed")
REASON_TEXT = {
    "BELOW_THRESHOLD": "Score below the anomaly threshold",
    "ANOMALY_THRESHOLD": "Score at or above the anomaly threshold",
    "CRITICAL_ASSET": "Synthetic asset marked critical",
    "REPEATED_ACTIVITY": "At least three flagged flows for this source and asset within five minutes",
}


def queue_analysis() -> None:
    st.session_state["analysis_pending"] = True


def analyze_upload(client: ApiClient, csv_bytes: bytes) -> tuple[str, str, list[RowError]]:
    imported = parse_export(csv_bytes)
    if imported.errors:
        return "error", f"Correct {len(imported.errors)} issue(s) before analysis.", imported.errors
    try:
        with st.spinner("Scoring flows and saving the analysis…"):
            st.session_state["analysis"] = client.analyze(imported.records)
    except ClientError as error:
        return "error", str(error), []
    return "success", f"Saved analysis. Exact duplicates skipped: {imported.duplicates_removed}.", []


def display_analysis(client: ApiClient, analysis: StoredAnalysis) -> None:
    st.subheader("Analysis results")
    st.code(analysis.analysis_id, language=None)
    st.caption(f"{analysis.record_count:,} flows · Model {analysis.model_version} · Assets {analysis.asset_config_version}")
    if analysis.model_version.startswith("iforest-synthetic-"):
        st.info("Demo model trained on synthetic flows. Use it to verify the review workflow.")
    if analysis.warnings:
        st.warning(f"{len(analysis.warnings)} flows used standard importance for an unknown asset.")

    st.download_button(
        "Download analyst review results (CSV)",
        data=export_review_csv(analysis),
        file_name=f"analysis_{analysis.analysis_id}_reviews.csv",
        mime="text/csv",
        help="Exports all analyzed flows and their saved review decisions; no new analysis is run.",
    )

    selected_priorities = st.multiselect("Show priorities", PRIORITIES, default=PRIORITIES)
    visible = sorted(
        (result for result in analysis.results if result.priority in selected_priorities),
        key=lambda result: (PRIORITIES.index(result.priority), -result.anomaly_score, result.event_id),
    )
    if not visible:
        st.write("No flows match the selected priorities.")
        return

    inputs = {record.event_id: record for record in analysis.records}
    by_id = {result.event_id: result for result in visible}
    st.dataframe([
        {
            "Priority": result.priority, "Score": round(result.anomaly_score, 4),
            "Source": inputs[result.event_id].source_id, "Asset": inputs[result.event_id].asset_id,
            "Repeated": result.repeat_count, "Review": result.review_status, "Event ID": result.event_id,
        }
        for result in visible
    ], hide_index=True)

    def label(event_id: str) -> str:
        return f"{by_id[event_id].priority.upper()} · {inputs[event_id].asset_id} · {event_id[:12]}"

    event_id = st.selectbox("Inspect a flow", list(by_id), format_func=label, key=f"flow-{analysis.analysis_id}")
    result = by_id[event_id]
    st.write(f"Suggested priority **{result.priority}** · Score **{result.anomaly_score:.4f}**")
    st.write(" · ".join(REASON_TEXT[reason] for reason in result.reasons))
    st.caption(f"Repeat count {result.repeat_count} · Threshold {analysis.threshold:.4f}")
    if result.review_updated_at:
        st.caption(f"Review updated {result.review_updated_at}")
    with st.expander("Original flow values"):
        st.json(inputs[event_id].model_dump())

    form_key = f"review-{analysis.analysis_id}-{event_id}-{result.review_updated_at}"
    with st.form(form_key):
        status = st.selectbox("Review status", STATUSES, index=STATUSES.index(result.review_status))
        save = st.form_submit_button("Save review")
    if save:
        try:
            review = client.set_review(analysis.analysis_id, event_id, status)
            result.review_status = review.review_status
            result.review_updated_at = review.review_updated_at
            st.session_state["notice"] = f"Saved review as {review.review_status}."
            st.rerun()
        except ClientError as error:
            st.error(str(error))


def main() -> None:
    st.set_page_config(page_title="Network Incident Review", layout="wide")
    st.title("Network Incident Review")
    st.caption("Scores suggest what to investigate. Repeat counts cover this batch only. Asset importance is synthetic.")
    client = ApiClient()
    upload = st.file_uploader("Upload Splunk CSV", type=["csv"], help="Up to 1,000 records and 2 MiB.")
    pending = st.session_state.get("analysis_pending", False)
    st.button("Analyze CSV", disabled=upload is None or pending, type="primary", on_click=queue_analysis)
    if pending:
        try:
            if upload is not None:
                st.session_state["upload_feedback"] = analyze_upload(client, upload.getvalue())
        finally:
            st.session_state["analysis_pending"] = False
        st.rerun()
    if feedback := st.session_state.pop("upload_feedback", None):
        level, message, errors = feedback
        if level == "success":
            st.success(message)
        else:
            st.error(message)
            for row in errors[:10]:
                prefix = f"Row {row.row_number} · " if row.row_number else ""
                st.write(prefix + " · ".join(row.issues))

    with st.form("reopen"):
        analysis_id = st.text_input("Saved analysis ID")
        reopen = st.form_submit_button("Reopen analysis")
    if reopen:
        try:
            st.session_state["analysis"] = client.get_analysis(analysis_id.strip().lower())
        except ClientError as error:
            st.error(str(error))

    if notice := st.session_state.pop("notice", None):
        st.success(notice)
    if analysis := st.session_state.get("analysis"):
        display_analysis(client, analysis)


if __name__ == "__main__":
    main()
