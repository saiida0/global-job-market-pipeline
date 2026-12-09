"""Presentation-only transformations for dashboard tables and labels."""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable
from typing import Literal

import altair as alt
import pandas as pd
import streamlit as st

from dashboard.queries import MIN_SALARY_JOBS_PER_CATEGORY, source_display_name
from dashboard.theme import (
    CHART_ACCENT_COLOR,
    CHART_NEUTRAL_COLOR,
    SPACE_12_PX,
    render_chart_heading,
    style_chart,
)


BAR_AXIS_HEADROOM = 1.08
BAR_TICK_BASE = 50
MAX_INTEGER_AXIS_TICKS = 5
POSTINGS_WINDOW_DAYS = 30
POSTINGS_TICK_INTERVAL_DAYS = 7


def integer_axis_tick_values(
    maximum: int, max_ticks: int = MAX_INTEGER_AXIS_TICKS
) -> list[int]:
    """Return rounded whole-number ticks from zero, capped at five values."""
    if max_ticks < 1:
        return []
    max_ticks = min(int(max_ticks), MAX_INTEGER_AXIS_TICKS)
    maximum = max(0, int(maximum))
    if maximum <= 10:
        return list(range(maximum + 1))
    if max_ticks == 1:
        return [0]

    magnitude = 10
    while True:
        for multiplier in (1, 2, 5):
            step = multiplier * magnitude
            tick_count = math.ceil(maximum / step) + 1
            if tick_count <= max_ticks:
                rounded_maximum = math.ceil(maximum / step) * step
                return list(range(0, rounded_maximum + 1, step))
        magnitude *= 10


def render_panel(
    title: str,
    sample_size: int,
    render_visual: Callable[[], None],
    captions: Iterable[str] = (),
    height: Literal["content", "stretch"] = "content",
) -> None:
    """Render a bordered panel with its heading, visual, then supporting text."""
    with st.container(border=True, height=height, gap=SPACE_12_PX):
        render_chart_heading(title, sample_size)
        render_visual()
        for caption in captions:
            st.caption(caption)


def default_skill_selection(skill_options: pd.DataFrame) -> list[str]:
    """Prefer Python and SQL when present; otherwise choose the top two skills."""
    if skill_options.empty or "skill_name" not in skill_options.columns:
        return []

    frame = skill_options.copy()
    frame = frame.loc[frame["skill_name"].notna()].copy()
    frame["skill_name"] = frame["skill_name"].astype(str).str.strip()
    frame = frame.loc[frame["skill_name"].ne("")]
    if "job_count" in frame.columns:
        frame["_job_count"] = pd.to_numeric(
            frame["job_count"], errors="coerce"
        ).fillna(0)
        frame = frame.sort_values(
            "_job_count", ascending=False, kind="stable"
        )

    names: list[str] = []
    seen: set[str] = set()
    for name in frame["skill_name"]:
        if name.casefold() not in seen:
            names.append(name)
            seen.add(name.casefold())
    names_by_fold = {name.casefold(): name for name in names}
    if "python" in names_by_fold and "sql" in names_by_fold:
        return [names_by_fold["python"], names_by_fold["sql"]]
    return names[:2]


def bar_chart_domain_and_ticks(
    maximum: int, max_ticks: int = 6
) -> tuple[list[float], list[int]]:
    """Return a padded zero-based domain and grouped ticks at 50-count steps."""
    if max_ticks < 1:
        return [0, 0], []

    maximum = max(0, float(maximum))
    domain_maximum = maximum * BAR_AXIS_HEADROOM if maximum else BAR_AXIS_HEADROOM
    step = max(
        BAR_TICK_BASE,
        math.ceil(maximum / max(1, max_ticks - 1) / BAR_TICK_BASE)
        * BAR_TICK_BASE,
    )
    tick_count = min(max_ticks, math.floor(domain_maximum / step) + 1)
    tick_values = [step * index for index in range(tick_count)]
    return [0, domain_maximum], tick_values


def format_count(value: object) -> str:
    """Format an integer count with comma thousands separators."""
    if value is None or pd.isna(value):
        return "0"
    return f"{int(value):,}"


def format_salary(value: object) -> str:
    """Format a salary value as whole-dollar USD with comma grouping."""
    numeric_value = pd.to_numeric(pd.Series([value]), errors="coerce").iloc[0]
    if pd.isna(numeric_value):
        return "—"
    return f"${float(numeric_value):,.0f}"


def date_axis_tick_values(values, max_ticks: int = 6) -> list[pd.Timestamp]:
    """Choose up to six evenly spaced dates for a continuous chart axis."""
    if max_ticks < 1:
        return []
    dates = (
        pd.to_datetime(pd.Series(values), errors="coerce", utc=True)
        .dropna()
        .drop_duplicates()
        .sort_values()
        .reset_index(drop=True)
    )
    if max_ticks == 1:
        return dates.iloc[:1].tolist()
    if len(dates) <= max_ticks:
        return dates.tolist()
    indices = [
        round(index * (len(dates) - 1) / (max_ticks - 1))
        for index in range(max_ticks)
    ]
    return dates.iloc[indices].tolist()


def _valid_posting_days(posting_data: pd.DataFrame) -> pd.DataFrame:
    """Return valid posting rows with UTC publication days normalized."""
    required_columns = {"publication_day", "source", "job_count"}
    if posting_data.empty or not required_columns.issubset(posting_data.columns):
        return pd.DataFrame(columns=["source", "day", "job_count"])

    frame = posting_data[["publication_day", "source", "job_count"]].copy()
    dates = pd.to_datetime(frame["publication_day"], errors="coerce", utc=True)
    frame["day"] = dates.dt.tz_localize(None).dt.normalize()
    frame["job_count"] = pd.to_numeric(
        frame["job_count"], errors="coerce"
    ).fillna(0)
    return frame.dropna(subset=["day", "source"])


def postings_window(
    posting_data: pd.DataFrame,
) -> tuple[pd.Timestamp, pd.Timestamp] | None:
    """Return the shared 30-day window ending at the latest publication day."""
    frame = _valid_posting_days(posting_data)
    if frame.empty:
        return None
    end = frame["day"].max()
    start = end - pd.Timedelta(days=POSTINGS_WINDOW_DAYS - 1)
    return start, end


def weekly_tick_days(start: pd.Timestamp, end: pd.Timestamp) -> list[pd.Timestamp]:
    """Return weekly axis dates counted backwards from the latest posting day."""
    ticks = []
    day = end
    while day >= start:
        ticks.append(day)
        day -= pd.Timedelta(days=POSTINGS_TICK_INTERVAL_DAYS)
    return list(reversed(ticks))


def postings_daily_counts(posting_data: pd.DataFrame) -> pd.DataFrame:
    """Return zero-filled daily counts per source over one shared window."""
    columns = ["source", "day", "job_count", "day_label", "date_text"]
    window = postings_window(posting_data)
    if window is None:
        return pd.DataFrame(columns=columns)

    start, end = window
    frame = _valid_posting_days(posting_data)
    frame = frame.loc[frame["day"].between(start, end)]
    all_days = pd.date_range(start, end, freq="D")
    sources = sorted(
        frame["source"].dropna().unique(), key=lambda value: str(value).casefold()
    )
    parts = []
    for source in sources:
        counts = (
            frame.loc[frame["source"] == source]
            .groupby("day")["job_count"]
            .sum()
            .reindex(all_days, fill_value=0)
        )
        parts.append(
            pd.DataFrame(
                {
                    "source": source,
                    "day": all_days,
                    "job_count": counts.to_numpy().astype(int),
                }
            )
        )

    if not parts:
        return pd.DataFrame(columns=columns)
    result = pd.concat(parts, ignore_index=True)
    result["day_label"] = result["day"].dt.strftime("%b %d")
    result["date_text"] = result["day"].dt.strftime("%Y-%m-%d")
    return result


def postings_window_job_count(posting_data: pd.DataFrame) -> int:
    """Count postings that fall inside the shared 30-day window."""
    daily = postings_daily_counts(posting_data)
    return int(daily["job_count"].sum()) if not daily.empty else 0


def postings_per_day_chart(posting_data: pd.DataFrame):
    """Build one bar panel per source with a shared window and weekly ticks."""
    daily = postings_daily_counts(posting_data)
    if daily.empty:
        return None

    start, end = daily["day"].min(), daily["day"].max()
    day_labels = [
        day.strftime("%b %d") for day in pd.date_range(start, end, freq="D")
    ]
    tick_labels = [
        day.strftime("%b %d") for day in weekly_tick_days(start, end)
    ]
    source_charts = []
    for source in sorted(
        daily["source"].dropna().unique(), key=lambda value: str(value).casefold()
    ):
        source_data = daily.loc[daily["source"] == source]
        maximum = int(source_data["job_count"].max())
        source_ticks = integer_axis_tick_values(maximum)
        source_charts.append(
            alt.Chart(source_data)
            .mark_bar(color=CHART_ACCENT_COLOR)
            .encode(
                x=alt.X(
                    "day_label:O",
                    title="Date posted",
                    sort=day_labels,
                    axis=alt.Axis(
                        values=tick_labels,
                        labelAngle=0,
                        labelOverlap=True,
                        ticks=False,
                    ),
                ),
                y=alt.Y(
                    "job_count:Q",
                    title=None,
                    axis=alt.Axis(values=source_ticks, format="d"),
                    scale=alt.Scale(
                        domain=[0, max(1, source_ticks[-1])],
                        nice=False,
                    ),
                ),
                tooltip=[
                    alt.Tooltip("source:N", title="Source"),
                    alt.Tooltip(
                        "date_text:N",
                        title="Date posted",
                    ),
                    alt.Tooltip("job_count:Q", title="Number of jobs", format=","),
                ],
            )
            .properties(height=220, title=source_display_name(source))
        )
    return style_chart(alt.vconcat(*source_charts).resolve_scale(y="independent"))


def skills_chart_frame(
    skill_data: pd.DataFrame, skill_column: str = "skill"
) -> pd.DataFrame:
    """Mark the three highest-ranked skills with the accent chart color."""
    frame = skill_data.copy()
    if frame.empty:
        frame["bar_color"] = pd.Series(index=frame.index, dtype="object")
        return frame

    frame = frame.sort_values(
        ["job_count", skill_column], ascending=[False, True], kind="stable"
    ).reset_index(drop=True)
    frame["bar_color"] = [
        CHART_ACCENT_COLOR if index < 3 else CHART_NEUTRAL_COLOR
        for index in range(len(frame))
    ]
    return frame


def category_jobs_table(category_data: pd.DataFrame) -> pd.DataFrame:
    """Build the ranked category table with numeric progress-bar values."""
    columns = ["Category", "Jobs"]
    if category_data.empty:
        return pd.DataFrame(columns=columns)

    ordered = category_data.sort_values(
        ["job_count", "category"],
        ascending=[False, True],
        kind="stable",
    )
    return ordered[["category", "job_count"]].rename(
        columns={"category": "Category", "job_count": "Jobs"}
    ).reset_index(drop=True)


def salary_category_table(salary_data: pd.DataFrame) -> pd.DataFrame:
    """Build the salary table from categories meeting the existing sample rule."""
    columns = ["Category", "Salary jobs n", "Median yearly USD"]
    if salary_data.empty:
        return pd.DataFrame(columns=columns)

    counts = pd.to_numeric(salary_data["salary_job_count"], errors="coerce")
    medians = pd.to_numeric(salary_data["median_salary_usd"], errors="coerce")
    ordered = salary_data.loc[
        counts.ge(MIN_SALARY_JOBS_PER_CATEGORY) & medians.notna()
    ].copy()
    ordered["salary_job_count"] = counts.loc[ordered.index].astype(int)
    ordered["median_salary_usd"] = medians.loc[ordered.index]
    ordered = ordered.sort_values(
        ["median_salary_usd", "category"],
        ascending=[False, True],
        kind="stable",
    )
    return ordered[
        ["category", "salary_job_count", "median_salary_usd"]
    ].rename(
        columns={
            "category": "Category",
            "salary_job_count": "Salary jobs n",
            "median_salary_usd": "Median yearly USD",
        }
    ).assign(
        **{
            "Salary jobs n": lambda frame: frame["Salary jobs n"].map(format_count),
            "Median yearly USD": lambda frame: frame["Median yearly USD"].map(
                format_salary
            ),
        }
    ).reset_index(drop=True)


def pipeline_history_table(run_table: pd.DataFrame) -> pd.DataFrame:
    """Limit formatted run history to ten and display snapshot reuse as text."""
    history = run_table.head(10).copy()
    if "Reused snapshot" in history.columns:

        def as_yes_no(value: object) -> str:
            if isinstance(value, str) and value.strip().casefold() in {"yes", "no"}:
                return value.strip().casefold()
            if value is None or (not isinstance(value, str) and pd.isna(value)):
                return "no"
            return "yes" if bool(value) else "no"

        history["Reused snapshot"] = history["Reused snapshot"].map(as_yes_no)
    for column in (
        "Jobs fetched",
        "Jobs cleaned",
        "Jobs skipped",
        "Jobs upserted",
    ):
        if column in history.columns:
            history[column] = history[column].map(format_count)
    return history.reset_index(drop=True)


def skill_match_metric_cards(
    jobs_any: int, jobs_all: int, selected_skill_count: int
) -> list[tuple[str, str]]:
    """Return one match card for one skill, and any/all cards for multiple."""
    cards = [("Jobs matching at least one chosen skill", format_count(jobs_any))]
    if selected_skill_count >= 2:
        cards.append(("Jobs matching all chosen skills", format_count(jobs_all)))
    return cards


def format_skill_match_summary(jobs_any: int, tracked_jobs: int) -> str:
    """Format the any-skill match share without changing its underlying counts."""
    match_percent = 100 * jobs_any / tracked_jobs if tracked_jobs else 0.0
    return (
        f"Your skills match {format_count(jobs_any)} of "
        f"{format_count(tracked_jobs)} jobs with tracked "
        f"skills ({match_percent:.1f}%)"
    )
