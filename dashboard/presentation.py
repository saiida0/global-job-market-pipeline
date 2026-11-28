"""Presentation-only transformations for dashboard tables and labels."""

from __future__ import annotations

import math

import pandas as pd

from dashboard.queries import MIN_SALARY_JOBS_PER_CATEGORY
from dashboard.theme import CHART_ACCENT_COLOR, CHART_NEUTRAL_COLOR


def numeric_axis_tick_values(maximum: int, max_ticks: int = 6) -> list[int]:
    """Return no more than the requested number of zero-based numeric ticks."""
    if max_ticks < 1:
        return []
    maximum = max(0, int(maximum))
    step = max(1, math.ceil(maximum / max(1, max_ticks - 1)))
    return list(range(0, maximum + 1, step))[:max_ticks]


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
    return history.reset_index(drop=True)


def skill_match_metric_cards(
    jobs_any: int, jobs_all: int, selected_skill_count: int
) -> list[tuple[str, str]]:
    """Return one match card for one skill, and any/all cards for multiple."""
    cards = [("Jobs matching at least one chosen skill", f"{jobs_any:,}")]
    if selected_skill_count >= 2:
        cards.append(("Jobs matching all chosen skills", f"{jobs_all:,}"))
    return cards


def format_skill_match_summary(jobs_any: int, tracked_jobs: int) -> str:
    """Format the any-skill match share without changing its underlying counts."""
    match_percent = 100 * jobs_any / tracked_jobs if tracked_jobs else 0.0
    return (
        f"Your skills match {jobs_any:,} of {tracked_jobs:,} jobs with tracked "
        f"skills ({match_percent:.1f}%)"
    )
