import pytest

from analysis.score_accuracy import (
    build_accuracy_summary,
    build_salary_mismatch_table,
    precision_recall_f1,
    score_salary_rows,
    score_skill_label_rows,
)


def test_precision_recall_and_f1_for_tiny_known_pair_example():
    scores = precision_recall_f1(
        predicted_pairs={("job_01", "Python"), ("job_01", "SQL"), ("job_02", "Go")},
        true_pairs={("job_01", "Python"), ("job_01", "Java"), ("job_02", "Go")},
    )

    assert scores["true_positive"] == 2
    assert scores["false_positive"] == 1
    assert scores["false_negative"] == 1
    assert scores["precision"] == 2 / 3
    assert scores["recall"] == 2 / 3
    assert scores["f1"] == 2 / 3


def test_skill_scoring_skips_empty_label_rows_and_scores_groups():
    rows = [
        {
            "sample_id": "job_01",
            "true_skills": "Python; SQL",
            "other_skills": "",
            "notes": "",
        },
        {
            "sample_id": "job_21",
            "true_skills": "Java",
            "other_skills": "Kotlin",
            "notes": "",
        },
        {
            "sample_id": "job_22",
            "true_skills": "",
            "other_skills": "",
            "notes": "",
        },
    ]

    result = score_skill_label_rows(
        rows,
        {
            "job_01": ["Python", "Java"],
            "job_21": ["Java"],
            "job_22": ["Python"],
        },
    )

    assert result["rows_used"] == 2
    assert result["metrics"]["all"]["true_positive"] == 2
    assert result["metrics"]["all"]["false_positive"] == 1
    assert result["metrics"]["all"]["false_negative"] == 1
    assert result["metrics"]["all"]["precision"] == 2 / 3
    assert result["metrics"]["tech"]["rows_used"] == 1
    assert result["metrics"]["other"]["rows_used"] == 1
    assert result["false_positives_by_skill"] == {"Java": 1}
    assert result["false_negatives_by_skill"] == {"SQL": 1}
    assert result["coverage_gap"] == 1 / 4


def test_salary_field_accuracy_uses_three_labeled_fake_rows_and_skips_empty():
    rows = [
        {
            "raw_text": "$100,000-$120,000 per year",
            "true_min": "100000",
            "true_max": "120000",
            "true_currency": "USD",
            "true_period": "yearly",
        },
        {
            "raw_text": "£20/hour",
            "true_min": "20",
            "true_max": "20",
            "true_currency": "GBP",
            "true_period": "hourly",
        },
        {
            "raw_text": "€4k/month",
            "true_min": "4000",
            "true_max": "4000",
            "true_currency": "EUR",
            "true_period": "monthly",
        },
        {
            "raw_text": "$50,000",
            "true_min": "",
            "true_max": "",
            "true_currency": "",
            "true_period": "",
        },
    ]

    result = score_salary_rows(rows)

    assert result["rows_used"] == 3
    assert result["complete_rows"] == 3
    assert result["exact_correct"] == 3
    assert result["exact_accuracy"] == 1
    assert all(
        field_result["accuracy"] == 1
        for field_result in result["field_accuracy"].values()
    )


def test_none_labels_an_empty_dictionary_set_and_blank_true_skills_are_skipped():
    rows = [
        {
            "sample_id": "job_01",
            "true_skills": "nOnE",
            "other_skills": "Kotlin",
            "notes": "",
        },
        {
            "sample_id": "job_02",
            "true_skills": "",
            "other_skills": "Rust",
            "notes": "reviewed",
        },
    ]

    result = score_skill_label_rows(
        rows,
        {"job_01": [], "job_02": ["Python"]},
    )

    assert result["rows_used"] == 1
    assert result["metrics"]["all"]["true_pairs"] == 0
    assert result["dictionary_skill_mentions"] == 0
    assert result["other_skill_mentions"] == 1


def test_true_skills_strip_spaces_and_match_dictionary_names_case_insensitively():
    result = score_skill_label_rows(
        [
            {
                "sample_id": "job_01",
                "true_skills": "  pYTHON ; sQl ; ;  ",
                "other_skills": "",
                "notes": "",
            }
        ],
        {"job_01": ["Python", "SQL"]},
    )

    assert result["rows_used"] == 1
    assert result["metrics"]["all"]["true_positive"] == 2
    assert result["metrics"]["all"]["false_negative"] == 0


def test_invalid_true_skill_error_names_sample_value_and_closest_dictionary_names():
    with pytest.raises(ValueError) as error:
        score_skill_label_rows(
            [
                {
                    "sample_id": "job_09",
                    "true_skills": "  Pythno  ",
                    "other_skills": "",
                    "notes": "",
                }
            ],
            {},
        )

    message = str(error.value)
    assert "job_09" in message
    assert "'  Pythno  '" in message
    assert "Python" in message


def test_no_salary_note_counts_as_a_labeled_no_salary_row():
    result = score_salary_rows(
        [
            {
                "sample_id": "job_01",
                "raw_text": "",
                "true_min": "",
                "true_max": "",
                "true_currency": "",
                "true_period": "",
                "notes": "No Salary listed",
            },
            {
                "sample_id": "job_02",
                "raw_text": "",
                "true_min": "",
                "true_max": "",
                "true_currency": "",
                "true_period": "",
                "notes": "Reviewed",
            },
        ]
    )

    assert result["rows_used"] == 1
    assert result["complete_rows"] == 1
    assert result["exact_correct"] == 1
    assert result["mismatches"] == []
    assert all(
        field["labeled"] == 0
        for field in result["field_accuracy"].values()
    )


def test_per_task_label_only_misses_the_period_field():
    result = score_salary_rows(
        [
            {
                "sample_id": "job_03",
                "raw_text": "$10,000-$20,000",
                "true_min": "10000",
                "true_max": "20000",
                "true_currency": "USD",
                "true_period": "per_task",
            }
        ]
    )

    fields = result["field_accuracy"]
    assert fields["true_min"]["accuracy"] == 1
    assert fields["true_max"]["accuracy"] == 1
    assert fields["true_currency"]["accuracy"] == 1
    assert fields["true_period"]["accuracy"] == 0
    assert result["exact_correct"] == 0
    assert result["mismatches"][0]["sample_id"] == "job_03"


def test_salary_mismatch_table_lists_only_nonmatching_fake_rows():
    salary_score = score_salary_rows(
        [
            {
                "sample_id": "job_01",
                "raw_text": "$100,000-$120,000 per year",
                "true_min": "100000",
                "true_max": "120000",
                "true_currency": "USD",
                "true_period": "yearly",
            },
            {
                "sample_id": "job_02",
                "raw_text": "€4k/month",
                "true_min": "5000",
                "true_max": "5000",
                "true_currency": "EUR",
                "true_period": "monthly",
            },
        ]
    )
    table = build_salary_mismatch_table(salary_score)
    summary = build_accuracy_summary(
        salary_score,
        score_skill_label_rows([], {}),
    )

    assert table.count("| job_") == 1
    assert "job_02" in table
    assert "€4k/month" in table
    assert "min=5000" in table
    assert "min=4000" in table
    assert "job_01" not in table
    assert "Salary rows that did not match" in summary
    assert "€4k/month" in summary