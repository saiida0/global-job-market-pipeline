"""Presentation-only transformations for dashboard tables and labels."""

from __future__ import annotations

import math

import pandas as pd

from dashboard.queries import MIN_SALARY_JOBS_PER_CATEGORY
from dashboard.theme import CHART_ACCENT_COLOR, CHART_NEUTRAL_COLOR


BAR_AXIS_HEADROOM = 1.08
BAR_TICK_BASE = 50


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
