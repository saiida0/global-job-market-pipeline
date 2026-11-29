"""Create blinded local label files for salary and skill evaluation."""

from __future__ import annotations

import csv
import json
import random
import re
from html import unescape
from html.parser import HTMLParser
from pathlib import Path

from src.categories import normalize_category
from src.skill_extractor import SKILL_ALIASES


SEED = 42
SALARY_SAMPLE_LIMIT = 50
TECH_SAMPLE_SIZE = 20
OTHER_SAMPLE_SIZE = 10
TECH_CATEGORIES = {
    "Software Development",
    "Data and Analytics",
    "AI and Machine Learning",
}

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_ROOT / "data" / "raw"
LABEL_DIR = PROJECT_ROOT / "analysis" / "labels"
JOB_TEXT_DIR = PROJECT_ROOT / "data" / "labelling"
SALARY_COLUMNS = [
    "sample_id",
    "raw_text",
    "true_min",
    "true_max",
    "true_currency",
    "true_period",
    "notes",
]
SKILL_COLUMNS = [
    "sample_id",
    "source_id",
    "title",
    "true_skills",
    "other_skills",
    "notes",
]


class _TextOnlyParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def strip_html(value: object) -> str:
    """Return display text without tags or encoded HTML entities."""
    if not isinstance(value, str):
        return ""
    parser = _TextOnlyParser()
    parser.feed(value)
    parser.close()
    return re.sub(r"\s+", " ", unescape(" ".join(parser.parts))).strip()


def _jobs_from_snapshot(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8") as file:
        payload = json.load(file)
    jobs = payload.get("jobs") if isinstance(payload, dict) else payload
    if not isinstance(jobs, list):
        return []
    return [job for job in jobs if isinstance(job, dict)]


def _salary_strings() -> list[str]:
    unique: set[str] = set()
    for snapshot in sorted(RAW_DIR.glob("remotive_jobs_*.json")):
        for job in _jobs_from_snapshot(snapshot):
            value = job.get("salary")
            if isinstance(value, str) and value.strip():
                unique.add(value.strip())
    return sorted(unique, key=lambda value: (value.casefold(), value))


def _first_industry_label(value: object) -> str:
    values = value if isinstance(value, list) else [value]
    for item in values:
        if isinstance(item, dict):
            item = item.get("label") or item.get("name")
        if isinstance(item, str) and item.strip():
            return unescape(item.strip())
    return ""


def _newest_jobicy_snapshot() -> Path:
    snapshots = sorted(RAW_DIR.glob("jobicy_jobs_*.json"))
    if not snapshots:
        raise FileNotFoundError("No local Jobicy snapshots are available.")
    return snapshots[-1]


def _eligible_jobs(path: Path) -> tuple[list[dict], list[dict]]:
    tech_jobs = []
    other_jobs = []
    seen_source_ids: set[str] = set()
    for job in _jobs_from_snapshot(path):
        raw_id = job.get("id")
        source_id = "" if raw_id is None else str(raw_id).strip()
        title = strip_html(job.get("jobTitle"))
        if not source_id or not title or source_id in seen_source_ids:
            continue
        seen_source_ids.add(source_id)
        category = normalize_category(_first_industry_label(job.get("jobIndustry")))
        (tech_jobs if category in TECH_CATEGORIES else other_jobs).append(job)
    return tech_jobs, other_jobs


def _write_csv(path: Path, columns: list[str], rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def make_samples() -> dict[str, int | str]:
    """Write blind CSV label sheets and local Jobicy text samples."""
    output_files = (
        LABEL_DIR / "salary_labels.csv",
        LABEL_DIR / "skill_labels.csv",
        LABEL_DIR / "skill_dictionary.txt",
    )
    if any(path.exists() for path in output_files) or any(
        JOB_TEXT_DIR.glob("job_*.txt")
    ):
        raise FileExistsError(
            "Accuracy sample files already exist; refusing to overwrite labels."
        )

    salary_values = _salary_strings()
    salary_sample = random.Random(SEED).sample(
        salary_values, min(SALARY_SAMPLE_LIMIT, len(salary_values))
    )

    snapshot = _newest_jobicy_snapshot()
    tech_jobs, other_jobs = _eligible_jobs(snapshot)
    if len(tech_jobs) < TECH_SAMPLE_SIZE or len(other_jobs) < OTHER_SAMPLE_SIZE:
        raise ValueError(
            "The newest Jobicy snapshot does not contain enough eligible jobs "
            f"({len(tech_jobs)} tech, {len(other_jobs)} other)."
        )
    picker = random.Random(SEED)
    selected_tech = picker.sample(tech_jobs, TECH_SAMPLE_SIZE)
    selected_other = picker.sample(other_jobs, OTHER_SAMPLE_SIZE)
    selected_jobs = selected_tech + selected_other

    LABEL_DIR.mkdir(parents=True, exist_ok=True)
    JOB_TEXT_DIR.mkdir(parents=True, exist_ok=True)

    salary_rows = [
        {
            "sample_id": f"salary_{index:02d}",
            "raw_text": raw_text,
            "true_min": "",
            "true_max": "",
            "true_currency": "",
            "true_period": "",
            "notes": "",
        }
        for index, raw_text in enumerate(salary_sample, start=1)
    ]
    _write_csv(LABEL_DIR / "salary_labels.csv", SALARY_COLUMNS, salary_rows)

    skill_rows = []
    for index, job in enumerate(selected_jobs, start=1):
        sample_id = f"job_{index:02d}"
        source_id = str(job.get("id")).strip()
        title = strip_html(job.get("jobTitle"))
        description = strip_html(job.get("jobDescription"))
        (JOB_TEXT_DIR / f"{sample_id}.txt").write_text(
            f"{title}\n\n{description}\n",
            encoding="utf-8",
        )
        skill_rows.append(
            {
                "sample_id": sample_id,
                "source_id": source_id,
                "title": title,
                "true_skills": "",
                "other_skills": "",
                "notes": "",
            }
        )

    _write_csv(LABEL_DIR / "skill_labels.csv", SKILL_COLUMNS, skill_rows)
    (LABEL_DIR / "skill_dictionary.txt").write_text(
        "\n".join(SKILL_ALIASES) + "\n",
        encoding="utf-8",
    )

    if len(salary_values) < SALARY_SAMPLE_LIMIT:
        print(
            f"Found {len(salary_values)} unique non-empty Remotive salary strings; "
            "used all of them."
        )
    else:
        print(
            f"Found {len(salary_values)} unique non-empty Remotive salary strings; "
            f"sampled {len(salary_sample)}."
        )
    print(
        f"Created {len(selected_jobs)} Jobicy text files from {snapshot.name}: "
        f"{len(selected_tech)} tech and {len(selected_other)} other."
    )
    print(f"Wrote label templates and {len(SKILL_ALIASES)} dictionary names.")

    return {
        "salary_unique": len(salary_values),
        "salary_sampled": len(salary_sample),
        "job_text_files": len(selected_jobs),
        "tech_jobs": len(selected_tech),
        "other_jobs": len(selected_other),
        "snapshot": snapshot.name,
    }


if __name__ == "__main__":
    make_samples()
