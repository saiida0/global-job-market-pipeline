"""Local, read-only dashboard for jobs from all configured sources."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import altair as alt
import streamlit as st

from dashboard.insights import (
    cloud_demand_insight,
    salary_coverage_insight,
    salary_gap_insight,
    skill_pair_insight,
)
from dashboard.insight_format import add_selected_source
from dashboard.queries import (
    MIN_SALARY_JOBS_PER_CATEGORY,
    ROLE_FOCUS_OPTIONS,
    compact_utc_timestamp,
    fetch_extracted_job_skills,
    fetch_jobs,
    filter_jobs,
    filter_options,
    filter_role_focus,
    jobs_by_category,
    jobs_table,
    postings_per_day,
    salary_by_category,
    search_jobs,
    skill_display_name,
    skills_counts,
    summary_metrics,
    tracked_skill_job_count,
)
from dashboard.presentation import (
    category_jobs_table,
    date_axis_tick_values,
    numeric_axis_tick_values,
    salary_category_table,
    skills_chart_frame,
)
from dashboard.theme import (
    CHART_ACCENT_COLOR,
    render_chart_heading,
    style_chart,
)


@st.cache_data(ttl=300, show_spinner="Loading jobs from PostgreSQL...")
def load_jobs():
    """Cache the read-only job query for five minutes."""
    return fetch_jobs()


@st.cache_data(ttl=300, show_spinner="Loading extracted skills...")
def load_extracted_skills():
    """Cache the read-only extracted-skill query for five minutes."""
    return fetch_extracted_job_skills()


st.title("Remote job market")
st.caption("Remotive and Jobicy postings, collected twice daily")

try:
    all_jobs = load_jobs()
    extracted_skills = load_extracted_skills()
except Exception:
    st.error(
        "Unable to load dashboard data from PostgreSQL. Check that the database is "
        "reachable and that the local .env database settings are valid, then "
        "rerun the dashboard."
    )
    st.stop()

with st.sidebar:
    st.header("Filters")
    role_focus_choice = st.radio("Role focus", ROLE_FOCUS_OPTIONS)
    source_options = filter_options(all_jobs, "source")
    categories = filter_options(all_jobs, "category")
    job_types = filter_options(all_jobs, "job_type")
    locations = filter_options(all_jobs, "location")

    selected_sources = st.multiselect(
        "Source", source_options, default=source_options
    )
    category_choice = st.selectbox("Category", ["All categories", *categories])
    job_type_choice = st.selectbox("Job type", ["All job types", *job_types])
    location_choice = st.selectbox("Location", ["All locations", *locations])
    search_term = st.text_input("Search title or company", placeholder="Search jobs")

selected_jobs = filter_jobs(
    all_jobs,
    category=None if category_choice == "All categories" else category_choice,
    job_type=None if job_type_choice == "All job types" else job_type_choice,
    location=None if location_choice == "All locations" else location_choice,
    sources=selected_sources,
)
selected_jobs = filter_role_focus(selected_jobs, role_focus_choice)
selected_jobs = search_jobs(selected_jobs, search_term)

metrics = summary_metrics(selected_jobs)
recent_update = metrics["most_recent_update"]
recent_label = (
    compact_utc_timestamp(recent_update)
    if recent_update is not None
    else "—"
)

metric_columns = st.columns(4)
metric_columns[0].metric("Total jobs", f"{metrics['total_jobs']:,}")
metric_columns[1].metric("Jobs with salary", f"{metrics['jobs_with_salary']:,}")
metric_columns[2].metric("Categories", f"{metrics['category_count']:,}")
with metric_columns[3].container(key="overview_latest_update"):
    st.metric("Most recent update", recent_label)

if all_jobs.empty:
    st.info("No jobs are available in the database yet.")
elif selected_jobs.empty:
    st.info("No jobs match these filters. Adjust the sidebar filters to see results.")

st.caption(f"Showing {len(selected_jobs):,} of {len(all_jobs):,} jobs")

insight_keys = [
    "source",
    "source_id",
    "category",
    "salary_min",
    "salary_max",
    "salary_type",
    "currency",
]
insight_job_rows = (
    selected_jobs[insight_keys]
    .merge(
        extracted_skills[["source", "source_id", "skill_name"]],
        on=["source", "source_id"],
        how="left",
    )
    .groupby(insight_keys, as_index=False, dropna=False, sort=False)
    .agg(
        skills=(
            "skill_name",
            lambda values: [
                skill_display_name(value) for value in values.dropna().unique()
            ],
        )
    )
)

skills_column, category_column = st.columns([2, 1])
with skills_column:
    skill_data = skills_chart_frame(
        skills_counts(selected_jobs, extracted_skills).head(15)
    )
    tracked_jobs = tracked_skill_job_count(selected_jobs, extracted_skills)
    render_chart_heading("Most demanded skills", tracked_jobs)
    if skill_data.empty:
        st.info("No tracked skills are available for these jobs.")
    else:
        skill_max_count = int(skill_data["job_count"].max())
        skill_tick_values = numeric_axis_tick_values(skill_max_count)
        skill_chart = style_chart(
            alt.Chart(skill_data)
            .mark_bar()
            .encode(
                x=alt.X(
                    "job_count:Q",
                    title=None,
                    axis=alt.Axis(values=skill_tick_values, grid=True),
                    scale=alt.Scale(domainMin=0),
                ),
                y=alt.Y(
                    "skill:N",
                    title=None,
                    axis=alt.Axis(labelLimit=240),
                    sort=alt.SortField(field="job_count", order="descending"),
                ),
                color=alt.Color(
                    "bar_color:N",
                    scale=None,
                    legend=None,
                ),
                tooltip=[
                    alt.Tooltip("skill:N", title="Skill"),
                    alt.Tooltip("job_count:Q", title="Number of jobs", format=","),
                ],
            ).properties(height=320)
        )
        st.altair_chart(
            skill_chart,
            width="stretch",
            alt="Top extracted skills sorted by the number of matching jobs",
        )
    st.caption(
        f"Jobs with at least one tracked skill (of {len(selected_jobs):,} jobs)"
    )
    st.caption(
        add_selected_source(cloud_demand_insight(insight_job_rows), selected_sources)
    )
    st.caption(
        add_selected_source(skill_pair_insight(insight_job_rows), selected_sources)
    )

with category_column:
    render_chart_heading("Jobs per category", len(selected_jobs))
    category_data = jobs_by_category(selected_jobs)
    category_table = category_jobs_table(category_data)
    if category_table.empty:
        st.info("No category data is available for these jobs.")
    else:
        st.dataframe(
            category_table,
            width="stretch",
            hide_index=True,
            alt="Categories ranked by job count",
            column_config={
                "Jobs": st.column_config.ProgressColumn(
                    "Jobs",
                    format="%d",
                    min_value=0,
                    max_value=max(1, int(category_table["Jobs"].max())),
                )
            },
        )

salary_column, posting_column = st.columns(2)
with salary_column:
    salary_data = salary_by_category(selected_jobs)
    salary_jobs_used = int(salary_data.attrs.get("jobs_used", 0))
    salary_table = salary_category_table(salary_data)
    render_chart_heading("Salary by category", salary_jobs_used)
    if salary_table.empty:
        if salary_data.attrs.get("eligible_jobs", 0):
            st.info(f"No category has at least {MIN_SALARY_JOBS_PER_CATEGORY} yearly USD salary jobs.")
        else:
            st.info("No yearly USD salary data is available for these jobs.")
    else:
        st.dataframe(
            salary_table,
            width="stretch",
            hide_index=True,
            alt="Yearly USD salary counts and medians by category",
            column_config={
                "Salary jobs n": st.column_config.NumberColumn(
                    "Salary jobs n", format="%d"
                ),
                "Median yearly USD": st.column_config.NumberColumn(
                    "Median yearly USD", format="$%d"
                ),
            },
        )
    st.caption(
        "Each job uses the midpoint of min and max when both are listed, or its "
        "available bound when only one is listed. "
        f"Categories with fewer than {MIN_SALARY_JOBS_PER_CATEGORY} salary jobs are hidden."
    )
    salary_chart_categories = set(salary_data["category"].astype(str))
    salary_coverage_rows = insight_job_rows.copy()
    salary_coverage_rows["salary_chart_used"] = salary_coverage_rows[
        "category"
    ].astype(str).isin(salary_chart_categories)
    st.caption(
        add_selected_source(
            salary_coverage_insight(salary_coverage_rows), selected_sources
        )
    )
    st.caption(
        add_selected_source(salary_gap_insight(insight_job_rows), selected_sources)
    )

with posting_column:
    posting_data = postings_per_day(selected_jobs)
    dated_jobs = int(posting_data["job_count"].sum()) if not posting_data.empty else 0
    render_chart_heading("Postings per day", dated_jobs)
    if posting_data.empty:
        st.info("No publication dates are available for these jobs.")
    else:
        posting_tick_values = date_axis_tick_values(
            posting_data["publication_day"]
        )
        postings_chart = style_chart(
            alt.Chart(posting_data)
            .mark_line(color=CHART_ACCENT_COLOR)
            .encode(
                x=alt.X(
                    "publication_day:T",
                    title="Date posted",
                    axis=alt.Axis(
                        format="%b %d",
                        values=posting_tick_values,
                    ),
                ),
                y=alt.Y(
                    "job_count:Q",
                    title=None,
                    scale=alt.Scale(zero=True),
                ),
                tooltip=[
                    alt.Tooltip("source:N", title="Source"),
                    alt.Tooltip(
                        "publication_day:T",
                        title="Date posted",
                        format="%Y-%m-%d",
                    ),
                    alt.Tooltip("job_count:Q", title="Number of jobs", format=","),
                ],
            )
            .properties(height=220)
            .facet(row=alt.Row("source:N", title=None))
            .resolve_scale(y="independent")
        )
        st.altair_chart(
            postings_chart,
            width="stretch",
            alt="Daily job postings by source in separate panels",
        )
    st.caption(
        "Counts reflect each source's fetch window, not total market volume"
    )

st.header("Job listings")
table_data = jobs_table(selected_jobs)
if table_data.empty:
    st.info("No job listings to display.")
else:
    st.dataframe(
        table_data,
        width="stretch",
        hide_index=True,
        alt="Newest job listings with source and original posting links",
        column_config={
            "Original posting": st.column_config.LinkColumn(
                "Original posting",
                display_text="Open posting",
            ),
            "Salary range": st.column_config.TextColumn(
                "Salary range",
                width="large",
            ),
        },
    )

with st.expander("About this data"):
    st.write(
        "Listings come from Remotive and Jobicy. Jobicy provides a rolling 7-day "
        "window; Remotive provides a small free sample. Extracted skills use a "
        "tech-focused dictionary against job titles and descriptions, so non-tech "
        "roles can show few skills. Salary summaries use yearly USD data only. "
        "This project is private and non-commercial."
    )

st.markdown(
    '<div class="source-credit">Job data from '
    '<a href="https://remotive.com">Remotive</a> and '
    '<a href="https://jobicy.com">Jobicy</a>. Each listing links to its original '
    "posting. Private, non-commercial academic project.</div>",
    unsafe_allow_html=True,
)
