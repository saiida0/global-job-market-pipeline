from analysis.score_accuracy import (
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
