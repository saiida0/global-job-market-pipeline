"""Visitor-facing skill matching and related market signals."""

from __future__ import annotations

from html import escape

import altair as alt
import pandas as pd
import streamlit as st

from dashboard.insights import skill_match_insight
from dashboard.presentation import (
    bar_chart_domain_and_ticks,
    format_count,
    format_salary,
    default_skill_selection,
    format_skill_match_summary,
    render_panel,
    skill_match_metric_cards,
    skills_chart_frame,
)
from dashboard.queries import (
    MIN_SALARY_JOBS_PER_CATEGORY,
    ROLE_FOCUS_OPTIONS,
    fetch_selected_skill_counts,
    fetch_skill_match_jobs,
    fetch_skill_match_salary,
    fetch_skill_match_summary,
    fetch_skill_options,
    fetch_skills_to_learn,
    open_read_only_connection,
    skill_display_name,
    source_display_name,
)
from dashboard.theme import SPACE_24_PX, style_chart


@st.cache_data(ttl=300, show_spinner="Loading tracked skills...")
def load_skill_options() -> pd.DataFrame:
    connection = open_read_only_connection()
    try:
        return fetch_skill_options(connection)
    finally:
        connection.close()


@st.cache_data(ttl=300, show_spinner="Calculating skill matches...")
def load_skill_match_results(
    selected_skills: tuple[str, ...], role_focus: str
) -> dict[str, pd.DataFrame]:
    connection = open_read_only_connection()
    try:
        return {
            "summary": fetch_skill_match_summary(
                connection, selected_skills, role_focus
            ),
            "selected_skill_counts": fetch_selected_skill_counts(
                connection, selected_skills, role_focus
            ),
            "skills_to_learn": fetch_skills_to_learn(
                connection, selected_skills, role_focus
            ),
            "salary": fetch_skill_match_salary(
                connection, selected_skills, role_focus
            ),
            "jobs": fetch_skill_match_jobs(connection, selected_skills, role_focus),
        }
    finally:
        connection.close()


st.title("Skill Match")
st.caption("Explore job demand and related skills across Remotive and Jobicy")

try:
    skill_options = load_skill_options()
except Exception:
    st.error(
        "Unable to load tracked skills from PostgreSQL. Check the local database "
        "configuration and try again."
    )
    st.stop()

option_names = skill_options["skill_name"].astype(str).tolist()
display_names = dict(
    zip(skill_options["skill_name"].astype(str), skill_options["display_name"])
)
SKILL_SELECTION_SESSION_KEY = "skill_match_selected_skills"
if SKILL_SELECTION_SESSION_KEY not in st.session_state:
    st.session_state[SKILL_SELECTION_SESSION_KEY] = default_skill_selection(
        skill_options
    )
else:
    previous_selection = st.session_state.get(SKILL_SELECTION_SESSION_KEY, [])
    if not isinstance(previous_selection, (list, tuple)):
        previous_selection = []
    st.session_state[SKILL_SELECTION_SESSION_KEY] = [
        skill for skill in previous_selection if skill in option_names
    ]

with st.sidebar:
    st.subheader("Skill match filters")
    selected_skills = st.multiselect(
        "Skills",
        options=option_names,
        format_func=lambda skill: display_names.get(skill, skill_display_name(skill)),
        help="Choose one or more skills to find jobs that ask for them.",
        key=SKILL_SELECTION_SESSION_KEY,
        persist_state="session",
    )
    role_focus = st.radio("Role focus", ROLE_FOCUS_OPTIONS)

try:
    results = load_skill_match_results(tuple(selected_skills), role_focus)
except Exception:
    st.error(
        "Unable to calculate skill matches from PostgreSQL. Check the local "
        "database configuration and try again."
    )
    st.stop()

summary = results["summary"].iloc[0]
tracked_jobs = int(summary["tracked_jobs"])
if selected_skills:
    jobs_any = int(summary["jobs_any"])
    jobs_all = int(summary["jobs_all"])
    st.markdown(
        '<div class="skill-match-summary">'
        f"{escape(format_skill_match_summary(jobs_any, tracked_jobs))}"
        "</div>",
        unsafe_allow_html=True,
    )

    match_metrics = skill_match_metric_cards(
        jobs_any, jobs_all, len(selected_skills)
    )
    metric_columns = st.columns(len(match_metrics))
    for metric_column, (label, value) in zip(metric_columns, match_metrics):
        metric_column.metric(label, value)

    if jobs_any == 0:
        st.info("No jobs match these skills and role focus. Try a different selection.")

    with st.container(gap=SPACE_24_PX):
        selected_counts = skills_chart_frame(
            results["selected_skill_counts"], "display_name"
        )

        def render_selected_skills_visual():
            if selected_counts.empty:
                st.info("No chosen skills are available to chart.")
                return

            max_job_count = int(
                pd.to_numeric(selected_counts["job_count"], errors="coerce").max()
            )
            skill_domain, tick_values = bar_chart_domain_and_ticks(max_job_count)
            selected_skill_chart = style_chart(
                alt.Chart(selected_counts)
                .mark_bar()
                .encode(
                    x=alt.X(
                        "job_count:Q",
                        title=None,
                        axis=alt.Axis(
                            format=",d",
                            values=tick_values,
                            grid=True,
                        ),
                        scale=alt.Scale(domain=skill_domain, nice=False),
                    ),
                    y=alt.Y(
                        "display_name:N",
                        title=None,
                        sort=alt.SortField(field="job_count", order="descending"),
                    ),
                    color=alt.Color("bar_color:N", scale=None, legend=None),
                    tooltip=[
                        alt.Tooltip("display_name:N", title="Skill"),
                        alt.Tooltip("job_count:Q", title="Jobs", format=","),
                    ],
                )
                .properties(height=min(500, max(140, 34 * len(selected_counts))))
            )
            st.altair_chart(
                selected_skill_chart,
                width="stretch",
                alt="Chosen skills ranked by the number of jobs that request each skill",
            )

        render_panel(
            "Chosen skills by job demand",
            jobs_any,
            render_selected_skills_visual,
        )

        next_skills = results["skills_to_learn"]
        match_insight_rows = next_skills.copy()
        if match_insight_rows.empty:
            match_insight_rows = pd.DataFrame(
                [{"skill_name": None, "display_name": None, "job_count": 0}]
            )
        match_insight_rows["matching_job_count"] = jobs_any
        match_sources = summary.get("matched_sources", [])
        match_insight_rows["sources"] = [match_sources] * len(match_insight_rows)

        def render_learning_visual():
            if jobs_any == 0:
                st.info("No matching jobs are available to identify related skills.")
                return
            if next_skills.empty:
                st.info("No other tracked skills were found in these matching jobs.")
                return

            learning_table = next_skills[
                ["display_name", "job_count", "percent_jobs"]
            ].rename(
                columns={
                    "display_name": "Skill",
                    "job_count": "Jobs",
                    "percent_jobs": "Share of matching jobs",
                }
            )
            learning_table["Jobs"] = learning_table["Jobs"].map(format_count)
            learning_table["Share of matching jobs"] = learning_table[
                "Share of matching jobs"
            ].map(lambda value: f"{float(value):.1f}%")
            st.dataframe(
                learning_table,
                width="stretch",
                hide_index=True,
                alt="Ten most common unchosen skills among jobs matching the selected skills",
            )

        learning_captions = []
        if jobs_any > 0 and not next_skills.empty:
            learning_captions.append(
                f"Shares use {format_count(jobs_any)} jobs matching at least one "
                "chosen skill as the sample"
            )
        learning_captions.append(skill_match_insight(match_insight_rows))
        render_panel(
            "Skills to learn next",
            jobs_any,
            render_learning_visual,
            captions=learning_captions,
        )

        st.header("Salary signal")
        salary = results["salary"].iloc[0]
        salary_job_count = int(salary["salary_job_count"])
        if salary_job_count < MIN_SALARY_JOBS_PER_CATEGORY:
            st.info(f"Not enough salary data (n={format_count(salary_job_count)})")
        else:
            st.metric(
                "Median yearly USD salary",
                format_salary(salary["median_salary_usd"]),
            )
            st.caption(
                f"Based on {format_count(salary_job_count)} matching jobs with yearly USD salary data"
            )

        matching_jobs = results["jobs"]

        def render_matching_jobs_visual():
            if matching_jobs.empty:
                st.info("No matching job listings to display.")
                return

            jobs_table = matching_jobs[
                ["title", "company_name", "source", "url"]
            ].rename(
                columns={
                    "title": "Title",
                    "company_name": "Company",
                    "url": "Original posting",
                }
            )
            jobs_table["Source"] = jobs_table["source"].map(source_display_name)
            jobs_table = jobs_table[
                ["Title", "Company", "Source", "Original posting"]
            ]
            st.dataframe(
                jobs_table,
                width="stretch",
                hide_index=True,
                alt="Newest job postings matching at least one chosen skill",
                column_config={
                    "Original posting": st.column_config.LinkColumn(
                        "Original posting",
                        display_text="Open posting",
                    )
                },
            )

        matching_captions = []
        if not matching_jobs.empty:
            matching_captions.append(
                f"Showing {format_count(len(matching_jobs))} of "
                f"{format_count(jobs_any)} jobs matching at least one chosen skill; "
                "at most 20 postings are shown"
            )
        render_panel(
            "Matching jobs",
            jobs_any,
            render_matching_jobs_visual,
            captions=matching_captions,
        )
else:
    st.info("Choose at least one tracked skill to see matching jobs and related skills.")

st.divider()
st.caption(
    f"Only jobs with at least one tracked skill can match ({format_count(tracked_jobs)} jobs in this role focus). "
    "Data comes from Remotive and Jobicy."
)
