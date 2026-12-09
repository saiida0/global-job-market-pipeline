# Global Job Market Intelligence Pipeline

A Python pipeline that collects remote job listings from Remotive and Jobicy, stores cleaned records and extracted skills in PostgreSQL, and presents the data in a three-page Streamlit dashboard.

![tests](https://github.com/saiida0/global-job-market-pipeline/actions/workflows/tests.yml/badge.svg)

## What it does

- Fetches listings from Remotive and Jobicy and saves timestamped raw JSON snapshots.
- Cleans provider records, parses salaries, normalizes dates to UTC, and extracts tracked skills from titles and descriptions.
- Upserts jobs by `(source, source_id)` and stores extracted skills separately from provider tags.
- Summarizes listings, salary data, skills, and pipeline runs in a read-only Streamlit dashboard.
- Is scheduled twice daily through Windows Task Scheduler and `scripts/run_pipeline.bat`; runs happen whenever the host machine is on.

## Architecture

```mermaid
flowchart LR
    Scheduler["Windows Task Scheduler<br/>twice daily"] --> Batch["scripts/run_pipeline.bat"]
    Batch --> Main["python -m src.main"]

    Remotive["Remotive API"] --> Fetch
    Jobicy["Jobicy API"] --> Fetch
    Main --> Fetch["Fetch<br/>retries · six-hour snapshot guard<br/>Jobicy: 1.5-second page interval; Retry-After"]
    Fetch --> Raw["Timestamped raw JSON snapshots<br/>original provider responses"]
    Raw --> Clean["Clean<br/>salary parser · UTC dates · skill extraction<br/>provider category and tag fields"]
    Clean --> Load["Load<br/>UPSERT on (source, source_id)"]

    subgraph PostgreSQL
        Jobs[(jobs)]
        ExtractedSkills[(extracted_job_skills)]
        PipelineRuns[(pipeline_runs)]
        DailyStats[(daily_stats)]
        DailySkills[(daily_skill_counts)]
    end

    Load --> Jobs
    Load --> ExtractedSkills
    Main --> RunLog["Run and daily statistics"]
    RunLog --> PipelineRuns
    RunLog --> DailyStats
    RunLog --> DailySkills

    Jobs --> CategoryMap["Shared category mapping<br/>for dashboard display"]
    CategoryMap --> Dashboard["Streamlit dashboard"]
    Jobs --> Dashboard
    ExtractedSkills --> Dashboard
    PipelineRuns --> Dashboard
    Dashboard --> Overview["Market Overview"]
    Dashboard --> Match["Skill Match"]
    Dashboard --> Pipeline["Pipeline"]
```

## Screenshots

Market Overview:

![Market Overview](docs/images/market-overview-1.png)

![Market Overview, salary and postings](docs/images/market-overview-2.png)

Skill Match, with Python and SQL selected:

![Skill Match](docs/images/skill-match-1.png)

Pipeline status:

![Pipeline](docs/images/pipeline.png)

## Key results

Data as of 9 December 2026, refreshed by the scheduled pipeline:

- 5,156 listings stored from two sources. 1,816 (35.2%) mention at least one tracked skill, and 1,776 list a yearly USD salary.
- Most requested tracked skills: Python, AWS, SQL, Kubernetes, Google Cloud Platform.
- 185 automated tests, using fake data only, run on every push through GitHub Actions.
- The salary parser matched 12 of 13 labeled salary strings.
- On 30 hand-labeled postings, the skill extractor scored 100.0% precision, 95.6% recall, and 97.7% F1. Labels were AI-assisted and reviewed by the author; this is a small sample.
- The dictionary covers 43.6% of labeled skill mentions; 88 of 156 mentions are outside it.

## Quick start

Use PowerShell from the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Add the PostgreSQL settings to `.env`, then apply `schema.sql` to that database before the first pipeline run. The `.env` file is local and should not be committed.

Run the pipeline, reprocess the newest saved Remotive snapshot, start the dashboard, or run the tests:

```powershell
python -m src.main
python -m src.reprocess
python -m streamlit run dashboard/app.py
.\.venv\Scripts\python.exe -m pytest -q
```

## Project structure

```text
.
├── .github/workflows/tests.yml
├── .streamlit/config.toml
├── analysis/
│   ├── eda.ipynb
│   ├── excel_context_sample.txt
│   ├── labels/
│   │   ├── salary_labels.csv
│   │   ├── skill_dictionary.txt
│   │   └── skill_labels.csv
│   ├── results/accuracy_summary.md
│   ├── make_samples.py
│   ├── score_accuracy.py
│   └── skill_context_check.py
├── dashboard/
│   ├── app.py
│   ├── market_overview.py
│   ├── skill_match.py
│   ├── pipeline_status.py
│   ├── queries.py
│   ├── presentation.py
│   ├── insights.py
│   ├── insight_format.py
│   └── theme.py
├── docs/
│   ├── images/
│   │   ├── .gitkeep
│   │   └── README.txt
│   └── PROJECT_STATUS.md
├── migrations/001_composite_job_key.sql
├── scripts/run_pipeline.bat
├── src/
│   ├── __init__.py
│   ├── categories.py
│   ├── clean_jobs.py
│   ├── config.py
│   ├── fetch_jobs.py
│   ├── jobicy.py
│   ├── load_jobs.py
│   ├── logging_config.py
│   ├── main.py
│   ├── reprocess.py
│   ├── run_log.py
│   ├── schemas.py
│   ├── skill_extractor.py
│   ├── time_utils.py
│   └── validators.py
├── tests/
│   └── conftest.py
├── .env.example
├── .gitignore
├── pyproject.toml
├── requirements.txt
└── schema.sql
```

The pipeline creates local `data/` and `logs/` output; both are excluded from Git.

## Data sources and terms

Job data comes from [Remotive](https://remotive.com) and [Jobicy](https://jobicy.com). Each cleaned listing links to its original posting. Both fetchers reuse snapshots for six hours. Jobicy waits 1.5 seconds between pages and honors `Retry-After` on HTTP 429 and 503 responses, keeping pagination at no more than one request per second.

Cleaned JSON and PostgreSQL store extracted skill names, not job descriptions. Raw API snapshots preserve the provider responses and may include descriptions; they remain local runtime data. The project is private, non-commercial, and academic.

## Limitations

- Remotive provides a small sample.
- Jobicy provides a rolling seven-day window.
- The skill extractor uses a tech-focused dictionary of 23 skills and can miss unlisted skills or context-dependent mentions.
- Salary charts include yearly USD listings only.
- Windows Task Scheduler runs only while its host machine is available.

## Credits

Job data: [Remotive](https://remotive.com) and [Jobicy](https://jobicy.com). Dashboard design rules adapted from [unslop by Damir Sokolovsky](https://github.com/heydamir/unslop), licensed under CC BY 4.0.
