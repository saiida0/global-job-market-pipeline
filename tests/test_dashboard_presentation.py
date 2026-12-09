import altair as alt
import pandas as pd

from dashboard import presentation, queries, theme


def fake_posting_data():
    return pd.DataFrame(
        {
            "publication_day": pd.to_datetime(
                [
                    "2026-10-01",
                    "2026-12-01",
                    "2026-12-08",
                    "2026-12-08",
                ],
                utc=True,
            ),
            "source": ["Remotive", "Remotive", "Remotive", "Jobicy"],
            "job_count": [99, 2, 3, 1],
        }
    )


def test_axis_tick_helpers_never_exceed_six_ticks():
    domain, numeric_ticks = presentation.bar_chart_domain_and_ticks(101)
    fake_dates = pd.date_range("2026-11-01", periods=12, tz="UTC")
    date_ticks = presentation.date_axis_tick_values(fake_dates)

    assert domain[0] == 0
    assert abs(domain[1] - 109.08) < 1e-9
    assert numeric_ticks[0] == 0
    assert len(numeric_ticks) <= 6
    assert all(tick % 50 == 0 for tick in numeric_ticks)
    assert len(date_ticks) == 6
    assert date_ticks[0] == fake_dates[0]
    assert date_ticks[-1] == fake_dates[-1]
    assert presentation.date_axis_tick_values(fake_dates, max_ticks=1) == [
        fake_dates[0]
    ]


def test_postings_axis_ticks_round_up_to_nice_whole_numbers_and_at_most_five():
    ticks = presentation.integer_axis_tick_values(17)

    assert ticks == [0, 10, 20]
    assert len(ticks) <= 5
    assert len(ticks) == len(set(ticks))
    assert all(isinstance(tick, int) and tick % 10 == 0 for tick in ticks)
    assert presentation.integer_axis_tick_values(0) == [0]


def test_postings_ticks_show_a_rounded_200_maximum():
    assert presentation.integer_axis_tick_values(198) == [0, 50, 100, 150, 200]


def test_postings_panels_use_source_specific_integer_axis_ticks():
    spec = presentation.postings_per_day_chart(fake_posting_data()).to_dict()
    panels = {panel["title"]: panel for panel in spec["vconcat"]}
    expected_days = [
        day.strftime("%b %d")
        for day in pd.date_range("2026-11-09", "2026-12-08", freq="D")
    ]
    expected_ticks = ["Nov 10", "Nov 17", "Nov 24", "Dec 01", "Dec 08"]

    assert spec["resolve"]["scale"]["y"] == "independent"
    for panel in panels.values():
        assert panel["mark"]["type"] == "bar"
        assert panel["mark"]["color"] == theme.CHART_ACCENT_COLOR
        assert panel["encoding"]["x"]["sort"] == expected_days
        assert panel["encoding"]["x"]["axis"]["values"] == expected_ticks
        assert panel["encoding"]["x"]["axis"]["labelOverlap"] is True
        assert panel["encoding"]["y"]["axis"]["format"] == "d"

    assert panels["Remotive"]["encoding"]["y"]["axis"]["values"] == [
        0,
        1,
        2,
        3,
    ]
    assert panels["Jobicy"]["encoding"]["y"]["axis"]["values"] == [0, 1]
    assert panels["Remotive"]["encoding"]["y"]["scale"]["domain"] == [0, 3]
    assert panels["Jobicy"]["encoding"]["y"]["scale"]["domain"] == [0, 1]
    assert all(
        len(panel["encoding"]["y"]["axis"]["values"])
        == len(set(panel["encoding"]["y"]["axis"]["values"]))
        <= 5
        for panel in panels.values()
    )


def test_postings_daily_counts_use_one_30_day_window_and_fill_empty_days():
    daily = presentation.postings_daily_counts(fake_posting_data())
    expected_days = pd.date_range("2026-11-09", "2026-12-08", freq="D")

    assert presentation.postings_window(fake_posting_data()) == (
        expected_days[0],
        expected_days[-1],
    )
    assert daily.groupby("source").size().to_dict() == {
        "Jobicy": 30,
        "Remotive": 30,
    }
    for _, source_rows in daily.groupby("source"):
        assert source_rows["day"].tolist() == expected_days.tolist()

    zero_remotive_day = daily.loc[
        (daily["source"] == "Remotive") & (daily["day"] == expected_days[0]),
        "job_count",
    ].item()
    zero_jobicy_day = daily.loc[
        (daily["source"] == "Jobicy")
        & (daily["day"] == pd.Timestamp("2026-12-01")),
        "job_count",
    ].item()
    assert zero_remotive_day == 0
    assert zero_jobicy_day == 0
    assert "2026-10-01" not in daily["date_text"].tolist()


def test_postings_small_maximum_uses_integer_ticks_every_one():
    assert presentation.integer_axis_tick_values(3) == [0, 1, 2, 3]
    assert presentation.integer_axis_tick_values(10) == list(range(11))


def test_postings_window_job_count_excludes_postings_outside_window():
    assert presentation.postings_window_job_count(fake_posting_data()) == 6


def test_postings_chart_handles_empty_and_all_invalid_dates():
    frames = [
        pd.DataFrame(columns=["publication_day", "source", "job_count"]),
        pd.DataFrame(
            {
                "publication_day": ["not-a-date", None],
                "source": ["Remotive", "Jobicy"],
                "job_count": [1, 2],
            }
        ),
    ]

    for frame in frames:
        assert presentation.postings_daily_counts(frame).empty
        assert presentation.postings_window_job_count(frame) == 0
        assert presentation.postings_per_day_chart(frame) is None


def test_render_panel_keeps_heading_visual_and_captions_in_order(monkeypatch):
    rendered = []

    class FakePanel:
        def __enter__(self):
            rendered.append("enter")
            return self

        def __exit__(self, exc_type, exc_value, traceback):
            rendered.append("exit")
            return False

    def fake_container(**kwargs):
        rendered.append(("container", kwargs))
        return FakePanel()

    monkeypatch.setattr(presentation.st, "container", fake_container)
    monkeypatch.setattr(
        presentation,
        "render_chart_heading",
        lambda title, sample: rendered.append(("heading", title, sample)),
    )
    monkeypatch.setattr(
        presentation.st,
        "caption",
        lambda value: rendered.append(("caption", value)),
    )

    presentation.render_panel(
        "Fake panel",
        812,
        lambda: rendered.append(("visual",)),
        captions=["A caption", "A finding"],
        height="stretch",
    )

    assert rendered == [
        (
            "container",
            {"border": True, "height": "stretch", "gap": theme.SPACE_12_PX},
        ),
        "enter",
        ("heading", "Fake panel", 812),
        ("visual",),
        ("caption", "A caption"),
        ("caption", "A finding"),
        "exit",
    ]


def test_default_skill_selection_prefers_python_sql_then_uses_demand_rank():
    preferred_options = pd.DataFrame(
        {
            "skill_name": ["Rust", "SQL", "Python", "AWS"],
            "job_count": [100, 20, 30, 40],
        }
    )
    fallback_options = pd.DataFrame(
        {
            "skill_name": ["SQL", "AWS", "Rust"],
            "job_count": [7, 18, 42],
        }
    )

    assert presentation.default_skill_selection(preferred_options) == [
        "Python",
        "SQL",
    ]
    assert presentation.default_skill_selection(fallback_options) == [
        "Rust",
        "AWS",
    ]


def test_number_helpers_use_comma_grouping_and_usd_salary_format():
    assert presentation.format_count(2233) == "2,233"
    assert presentation.format_salary(195307) == "$195,307"
    assert presentation.format_salary(None) == "—"


def test_altair_accepts_the_explicit_date_tick_values():
    fake_dates = pd.date_range("2026-11-01", periods=12, tz="UTC")
    date_ticks = presentation.date_axis_tick_values(fake_dates)
    fake_postings = pd.DataFrame(
        {"publication_day": fake_dates, "job_count": range(len(fake_dates))}
    )
    chart = alt.Chart(fake_postings).mark_line().encode(
        x=alt.X(
            "publication_day:T",
            axis=alt.Axis(format="%b %d", values=date_ticks),
        ),
        y=alt.Y("job_count:Q"),
    )

    spec = theme.style_chart(chart).to_dict()

    assert len(spec["encoding"]["x"]["axis"]["values"]) == 6


def test_skills_chart_highlights_three_highest_jobs_with_accent():
    fake_skills = pd.DataFrame(
        {
            "skill": ["Rust", "Python", "SQL", "Go", "Google Cloud Platform"],
            "job_count": [2, 10, 8, 1, 6],
        }
    )

    chart_data = presentation.skills_chart_frame(fake_skills)

    assert chart_data["skill"].tolist() == [
        "Python",
        "SQL",
        "Google Cloud Platform",
        "Rust",
        "Go",
    ]
    assert chart_data["bar_color"].tolist() == [
        theme.CHART_ACCENT_COLOR,
        theme.CHART_ACCENT_COLOR,
        theme.CHART_ACCENT_COLOR,
        theme.CHART_NEUTRAL_COLOR,
        theme.CHART_NEUTRAL_COLOR,
    ]
    assert presentation.skills_chart_frame(pd.DataFrame()).empty


def test_skills_chart_frame_accepts_display_name_column():
    fake_counts = pd.DataFrame(
        {"display_name": ["SQL", "Python"], "job_count": [3, 8]}
    )

    chart_data = presentation.skills_chart_frame(fake_counts, "display_name")

    assert chart_data["display_name"].tolist() == ["Python", "SQL"]
    assert chart_data["bar_color"].tolist() == [
        theme.CHART_ACCENT_COLOR,
        theme.CHART_ACCENT_COLOR,
    ]


def test_category_jobs_table_is_ranked_and_has_no_count_prefix():
    fake_categories = pd.DataFrame(
        {
            "category": ["Design", "Sales", "Data and Analytics"],
            "category_label": ["n=2 · Design", "n=5 · Sales", "n=3 · Data"],
            "job_count": [2, 5, 3],
        }
    )

    table = presentation.category_jobs_table(fake_categories)

    assert table.columns.tolist() == ["Category", "Jobs"]
    assert table.to_dict("records") == [
        {"Category": "Sales", "Jobs": 5},
        {"Category": "Data and Analytics", "Jobs": 3},
        {"Category": "Design", "Jobs": 2},
    ]
    assert presentation.category_jobs_table(pd.DataFrame()).columns.tolist() == [
        "Category",
        "Jobs",
    ]


def test_salary_category_table_hides_small_samples_and_sorts_by_median():
    fake_salary = pd.DataFrame(
        [
            {
                "category": "Design",
                "salary_job_count": 12,
                "median_salary_usd": 90_000,
            },
            {
                "category": "Software Development",
                "salary_job_count": 20,
                "median_salary_usd": 120_000,
            },
            {
                "category": "Sales",
                "salary_job_count": 9,
                "median_salary_usd": 150_000,
            },
        ]
    )

    table = presentation.salary_category_table(fake_salary)

    assert table.columns.tolist() == [
        "Category",
        "Salary jobs n",
        "Median yearly USD",
    ]
    assert table.to_dict("records") == [
        {
            "Category": "Software Development",
            "Salary jobs n": "20",
            "Median yearly USD": "$120,000",
        },
        {
            "Category": "Design",
            "Salary jobs n": "12",
            "Median yearly USD": "$90,000",
        },
    ]
    assert presentation.salary_category_table(pd.DataFrame()).empty


def test_pipeline_history_shows_yes_no_text_and_limits_to_ten_fake_runs():
    fake_runs = pd.DataFrame(
        {
            "Started at": [f"2026-11-{day:02} 10:00 UTC" for day in range(1, 13)],
            "Finished at": [f"2026-11-{day:02} 10:02 UTC" for day in range(1, 13)],
            "Status": ["success"] * 12,
            "Jobs fetched": [1234, *range(1, 12)],
            "Jobs upserted": list(range(12)),
            "Reused snapshot": [False, True] * 6,
        }
    )

    table = presentation.pipeline_history_table(fake_runs)

    assert len(table) == 10
    assert table["Reused snapshot"].tolist()[:2] == ["no", "yes"]
    assert table["Jobs fetched"].tolist()[:3] == ["1,234", "1", "2"]
    assert table["Jobs upserted"].tolist()[:3] == ["0", "1", "2"]
    assert presentation.pipeline_history_table(pd.DataFrame()).empty


def test_fetch_pipeline_runs_requests_latest_ten_with_fake_result(monkeypatch):
    captured = {}

    def fake_read_only(query):
        captured["query"] = query
        return pd.DataFrame(columns=queries.PIPELINE_COLUMNS)

    monkeypatch.setattr(queries, "_fetch_read_only", fake_read_only)

    result = queries.fetch_pipeline_runs()

    assert result.empty
    assert "LIMIT 10" in captured["query"]


def test_skill_match_metrics_change_with_selected_count_and_summary_is_primary_copy():
    one_skill = presentation.skill_match_metric_cards(8, 3, 1)
    multiple_skills = presentation.skill_match_metric_cards(8, 3, 2)

    assert one_skill == [("Jobs matching at least one chosen skill", "8")]
    assert multiple_skills == [
        ("Jobs matching at least one chosen skill", "8"),
        ("Jobs matching all chosen skills", "3"),
    ]
    assert presentation.format_skill_match_summary(8, 20) == (
        "Your skills match 8 of 20 jobs with tracked skills (40.0%)"
    )
    assert presentation.format_skill_match_summary(994, 2233) == (
        "Your skills match 994 of 2,233 jobs with tracked skills (44.5%)"
    )
    assert presentation.format_skill_match_summary(0, 0) == (
        "Your skills match 0 of 0 jobs with tracked skills (0.0%)"
    )
