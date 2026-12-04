"""Pipeline run history and counts for the dashboard."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import streamlit as st

from dashboard.presentation import format_count, pipeline_history_table, render_panel
from dashboard.queries import (
    compact_utc_timestamp,
    fetch_pipeline_runs,
    pipeline_runs_table,
)


@st.cache_data(ttl=60, show_spinner="Loading pipeline status...")
def load_pipeline_runs():
    """Cache ten recent pipeline runs for one minute."""
    return pipeline_runs_table(fetch_pipeline_runs())


st.title("Pipeline")

try:
    runs = load_pipeline_runs()
except Exception:
    st.error(
        "Unable to load pipeline history from PostgreSQL. Check the database "
        "configuration and try again."
    )
    st.stop()

if runs.empty:
    st.info("No pipeline runs are recorded yet.")
else:
    latest_run = runs.iloc[0]
    latest_time = compact_utc_timestamp(latest_run["Finished at"]) or "—"

    metric_columns = st.columns(4)
    metric_columns[0].metric("Latest run", latest_time)
    metric_columns[1].metric("Status", str(latest_run["Status"]).title())
    metric_columns[2].metric(
        "Jobs fetched", format_count(latest_run["Jobs fetched"])
    )
    metric_columns[3].metric(
        "Jobs upserted", format_count(latest_run["Jobs upserted"])
    )

    history = pipeline_history_table(runs)

    def render_history_visual():
        with st.container(key="pipeline_runs_table"):
            st.dataframe(
                history,
                width="stretch",
                hide_index=True,
                alt="The ten most recent pipeline runs and their job counts",
            )

    render_panel(
        "Recent pipeline runs",
        len(history),
        render_history_visual,
    )
