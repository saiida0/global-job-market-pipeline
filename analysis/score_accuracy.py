"""Score manually completed salary and skill label sheets."""

from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path
from typing import Iterable, Mapping

from src.clean_jobs import SalaryParser
from src.skill_extractor import SKILL_ALIASES, extract_skills


PROJECT_ROOT = Path(__file__).resolve().parents[1]
LABEL_DIR = PROJECT_ROOT / "analysis" / "labels"
JOB_TEXT_DIR = PROJECT_ROOT / "data" / "labelling"
RESULT_PATH = PROJECT_ROOT / "analysis" / "results" / "accuracy_summary.md"
SALARY_LABEL_FIELDS = (
    "true_min",
    "true_max",
    "true_currency",
    "true_period",
)
PARSER_FIELDS = ("min_value", "max_value", "currency", "frequency")
SKILL_CANONICAL_NAMES = {name.casefold(): name for name in SKILL_ALIASES}
PERIOD_ALIASES = {
    "hour": "hourly",
    "hourly": "hourly",
    "per hour": "hourly",
    "month": "monthly",
    "monthly": "monthly",
    "per month": "monthly",
    "year": "yearly",
    "yearly": "yearly",
    "annual": "yearly",
    "annually": "yearly",
    "per year": "yearly",
}


def _is_filled(value: object) -> bool:
    return value is not None and str(value).strip() != ""


def _normalize_salary_label(field: str, value: object) -> object:
    text = str(value).strip()
    if field in {"true_min", "true_max"}:
        return int(float(text.replace(",", "")))
    if field == "true_currency":
        return text.upper()
    if field == "true_period":
        return PERIOD_ALIASES.get(text.casefold(), text.casefold())
    raise ValueError(f"Unsupported salary label field: {field}")


def score_salary_rows(
    rows: Iterable[Mapping[str, object]],
) -> dict[str, object]:
    """Score labeled salary fields and complete four-field exact matches."""
    field_counts = {
        label_field: {"correct": 0, "labeled": 0}
        for label_field in SALARY_LABEL_FIELDS
    }
    rows_used = 0
    complete_rows = 0
    exact_rows = 0

    for row in rows:
        if not any(_is_filled(row.get(field)) for field in SALARY_LABEL_FIELDS):
            continue
        rows_used += 1
        parsed = SalaryParser.parse(str(row.get("raw_text", "")))
        parsed_values = (
            {
                "min_value": parsed.min_value,
                "max_value": parsed.max_value,
                "currency": parsed.currency,
                "frequency": parsed.frequency,
            }
            if parsed is not None
            else {}
        )

        expected_values = {}
        complete = True
        for label_field, parser_field in zip(SALARY_LABEL_FIELDS, PARSER_FIELDS):
            raw_truth = row.get(label_field)
            if not _is_filled(raw_truth):
                complete = False
                continue
            expected = _normalize_salary_label(label_field, raw_truth)
            expected_values[parser_field] = expected
            field_counts[label_field]["labeled"] += 1
            if parsed_values.get(parser_field) == expected:
                field_counts[label_field]["correct"] += 1

        if complete:
            complete_rows += 1
            if all(parsed_values.get(field) == expected for field, expected in expected_values.items()):
                exact_rows += 1

    accuracy = {
        label_field: {
            **counts,
            "accuracy": (
                counts["correct"] / counts["labeled"] if counts["labeled"] else None
            ),
        }
        for label_field, counts in field_counts.items()
    }
    return {
        "rows_used": rows_used,
        "complete_rows": complete_rows,
        "exact_correct": exact_rows,
        "exact_labeled": complete_rows,
        "exact_accuracy": exact_rows / complete_rows if complete_rows else None,
        "field_accuracy": accuracy,
    }


def precision_recall_f1(
    predicted_pairs: Iterable[tuple[str, str]],
    true_pairs: Iterable[tuple[str, str]],
) -> dict[str, int | float]:
    """Return pair-level precision, recall, F1, and confusion counts."""
    predicted = set(predicted_pairs)
    truth = set(true_pairs)
    true_positive = len(predicted & truth)
    false_positive = len(predicted - truth)
    false_negative = len(truth - predicted)
    precision = (
        true_positive / (true_positive + false_positive)
        if true_positive + false_positive
        else 0.0
    )
    recall = (
        true_positive / (true_positive + false_negative)
        if true_positive + false_negative
        else 0.0
    )
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "true_positive": true_positive,
        "false_positive": false_positive,
        "false_negative": false_negative,
        "precision": precision,
        "recall": recall,
        "f1": f1,
    }


def _skill_names(value: object, *, dictionary_names_only: bool) -> set[str]:
    if not isinstance(value, str):
        return set()
    names = set()
    for raw_name in value.split(";"):
        name = raw_name.strip()
        if not name:
            continue
        canonical = SKILL_CANONICAL_NAMES.get(name.casefold())
        if canonical is None and dictionary_names_only:
            raise ValueError("true_skills must use canonical dictionary names")
        names.add(canonical or name)
    return names


def _sample_group(sample_id: str) -> str:
    """Samples 01–20 are tech roles; 21–30 are other roles."""
    try:
        index = int(sample_id.rsplit("_", 1)[-1])
    except (TypeError, ValueError):
        return "other"
    return "tech" if 1 <= index <= 20 else "other"


def score_skill_label_rows(
    label_rows: Iterable[Mapping[str, object]],
    predictions_by_sample: Mapping[str, Iterable[str]],
) -> dict[str, object]:
    """Score labeled job-skill pairs, skipping rows with no labels or note."""
    groups: dict[str, dict[str, object]] = {
        name: {"predicted": set(), "truth": set(), "rows_used": 0}
        for name in ("all", "tech", "other")
    }
    false_positives: Counter[str] = Counter()
    false_negatives: Counter[str] = Counter()
    dictionary_mentions = 0
    other_mentions = 0

    for row in label_rows:
        sample_id = str(row.get("sample_id", "")).strip()
        true_text = row.get("true_skills", "")
        other_text = row.get("other_skills", "")
        notes = row.get("notes", "")
        if not any(_is_filled(value) for value in (true_text, other_text, notes)):
            continue

        group_name = _sample_group(sample_id)
        true_names = _skill_names(true_text, dictionary_names_only=True)
        predicted_names = set(predictions_by_sample.get(sample_id, ()))
        predicted_names = {
            SKILL_CANONICAL_NAMES.get(name.casefold(), name)
            for name in predicted_names
        }
        pairs_predicted = {(sample_id, name) for name in predicted_names}
        pairs_truth = {(sample_id, name) for name in true_names}
        groups["all"]["predicted"].update(pairs_predicted)
        groups["all"]["truth"].update(pairs_truth)
        groups["all"]["rows_used"] += 1
        groups[group_name]["predicted"].update(pairs_predicted)
        groups[group_name]["truth"].update(pairs_truth)
        groups[group_name]["rows_used"] += 1

        false_positives.update(predicted_names - true_names)
        false_negatives.update(true_names - predicted_names)
        dictionary_mentions += len(true_names)
        other_mentions += len(_skill_names(other_text, dictionary_names_only=False))

    metrics = {}
    for group_name, group in groups.items():
        pair_metrics = precision_recall_f1(group["predicted"], group["truth"])
        metrics[group_name] = {
            **pair_metrics,
            "rows_used": group["rows_used"],
            "true_pairs": len(group["truth"]),
            "pairs_scored": len(group["predicted"] | group["truth"]),
        }

    all_skill_mentions = dictionary_mentions + other_mentions
    return {
        "rows_used": metrics["all"]["rows_used"],
        "metrics": metrics,
        "false_positives_by_skill": false_positives,
        "false_negatives_by_skill": false_negatives,
        "dictionary_skill_mentions": dictionary_mentions,
        "other_skill_mentions": other_mentions,
        "coverage_gap": (
            other_mentions / all_skill_mentions if all_skill_mentions else None
        ),
    }


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def _extract_sample_description(sample_id: str) -> str:
    path = JOB_TEXT_DIR / f"{sample_id}.txt"
    text = path.read_text(encoding="utf-8")
    _title, separator, description = text.partition("\n\n")
    if not separator:
        return ""
    return description.strip()


def _percentage(value: float | None) -> str:
    return "—" if value is None else f"{value:.1%}"


def _count(value: int) -> str:
    return f"{value:,}"


def _skill_names_summary(counts: Counter[str]) -> str:
    if not counts:
        return "None"
    return "; ".join(
        f"{name} ({_count(count)})"
        for name, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    )


def build_accuracy_summary(
    salary_score: Mapping[str, object], skill_score: Mapping[str, object]
) -> str:
    """Format scores as a compact Markdown table without source text."""
    lines = [
        "# Parser and extractor accuracy",
        "",
        "| Evaluation | Accuracy / score | Labeled rows or pairs |",
        "|---|---:|---:|",
    ]
    salary_fields = salary_score["field_accuracy"]
    for label_field, display_name in (
        ("true_min", "Salary minimum"),
        ("true_max", "Salary maximum"),
        ("true_currency", "Salary currency"),
        ("true_period", "Salary period"),
    ):
        item = salary_fields[label_field]
        lines.append(
            f"| {display_name} | {_percentage(item['accuracy'])} | "
            f"{_count(item['labeled'])} |"
        )
    lines.append(
        f"| Salary exact match (all four fields) | "
        f"{_percentage(salary_score['exact_accuracy'])} | "
        f"{_count(salary_score['exact_labeled'])} |"
    )
    lines.append(
        f"| Salary rows used | {_count(salary_score['rows_used'])} | — |"
    )

    skill_metrics = skill_score["metrics"]
    for group_name, display_name in (
        ("all", "Skills: all jobs"),
        ("tech", "Skills: tech sample"),
        ("other", "Skills: other sample"),
    ):
        item = skill_metrics[group_name]
        score = (
            f"P {_percentage(item['precision'])}; R {_percentage(item['recall'])}; "
            f"F1 {_percentage(item['f1'])}"
            if item["rows_used"]
            else "—"
        )
        lines.append(
            f"| {display_name} | {score} | "
            f"{_count(item['rows_used'])} rows; "
            f"{_count(item['pairs_scored'])} job-skill pairs; "
            f"{_count(item['true_pairs'])} true pairs |"
        )
    lines.append(
        f"| Skill rows used | {_count(skill_score['rows_used'])} | — |"
    )
    lines.append(
        f"| False positives by skill | "
        f"{_skill_names_summary(skill_score['false_positives_by_skill'])} | — |"
    )
    lines.append(
        f"| False negatives by skill | "
        f"{_skill_names_summary(skill_score['false_negatives_by_skill'])} | — |"
    )
    gap = _percentage(skill_score["coverage_gap"])
    all_mentions = (
        skill_score["dictionary_skill_mentions"] + skill_score["other_skill_mentions"]
    )
    lines.append(
        f"| Other-skill coverage gap | {gap} | "
        f"{_count(skill_score['other_skill_mentions'])} of "
        f"{_count(all_mentions)} manually labeled skill mentions |"
    )
    return "\n".join(lines) + "\n"


def score_accuracy() -> dict[str, object]:
    """Score the current label sheets and write the summary Markdown table."""
    salary_rows = _read_csv(LABEL_DIR / "salary_labels.csv")
    skill_rows = _read_csv(LABEL_DIR / "skill_labels.csv")
    salary_score = score_salary_rows(salary_rows)

    predictions = {}
    for row in skill_rows:
        sample_id = row["sample_id"]
        description = _extract_sample_description(sample_id)
        predictions[sample_id] = extract_skills(
            description=description,
            title=row.get("title", ""),
        )
    skill_score = score_skill_label_rows(skill_rows, predictions)

    RESULT_PATH.parent.mkdir(parents=True, exist_ok=True)
    RESULT_PATH.write_text(
        build_accuracy_summary(salary_score, skill_score),
        encoding="utf-8",
    )
    print(f"Salary labeled rows used: {salary_score['rows_used']}.")
    print(f"Skill labeled rows used: {skill_score['rows_used']}.")
    print("Wrote analysis/results/accuracy_summary.md.")
    return {"salary": salary_score, "skills": skill_score}


if __name__ == "__main__":
    score_accuracy()
