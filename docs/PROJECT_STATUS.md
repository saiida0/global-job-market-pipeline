# Project Status

## Current Scope

The project collects Remotive and Jobicy job listings, normalizes them, and
loads them into PostgreSQL. Pipeline run history and daily job and skill
snapshots are stored in PostgreSQL.

Remotive is fetched, cleaned, and loaded as before. Jobicy has a separate
fetch-and-clean path using its public cursor API. It requests up to twenty pages
of 100 jobs, pauses 1.5 seconds between pages, retries HTTP 429 and 503 using
Retry-After, and reuses its own raw snapshot for up to six hours. Jobicy's API
provides a rolling seven-day window with an approximately three-hour update
delay. Its cleaner decodes HTML entities in listing text. Cleaned records use
an empty tag list and save extracted skills
without copying description text into cleaned JSON or PostgreSQL.

The main pipeline attempts both sources even if one source fails. It records
combined run totals and exits unsuccessfully if either source fails.

## Dashboard

- Run from the project root with `streamlit run dashboard/app.py`.
- Uses fixed design tokens in `dashboard/theme.py`, a dark sans-serif theme,
  and one CSS injection from the app entrypoint. The overview title is
  “Remote job market” with the subtitle
  “Remotive and Jobicy postings, collected by a scheduled pipeline”.
- Chart headings show a right-aligned sample-size tag. Sample counts that
  were moved into those tags are no longer repeated in captions; captions that
  describe a method or excluded rows remain.
- Chart and table panels show the heading and sample tag, then the visual, then
  its captions and findings. Panels use one hairline frame, 12 px corners,
  20 px padding, transparent backgrounds, and 12 px internal gaps. Stacked
  panels use 24 px gaps, layout rows use 32 px gaps, and panels in the same
  column stretch to equal heights. Tables have no second outer frame.
- Uses `st.navigation` for Market Overview, Skill Match, and Pipeline. Pipeline
  shows four run summary cards and a ten-run UTC history table.
- Uses one system font stack in Streamlit controls, headings, metric cards,
  tables, captions, and Altair chart text. Findings and explanatory captions
  use the secondary text role; source credit and run-history timestamps use
  muted text. Metric timestamps use the primary text role.
- Section headings use 20 px type at weight 500 and 1.2 line height. Sidebar
  page links share the primary text color, with the active page on the raised
  surface. Heading anchor action icons are hidden.
- Market Overview starts with four equal-width summary cards, then gives the
  skills chart a wider column than the ranked category table. Salary categories
  appear in a median-sorted table, followed by the per-source daily chart and
  newest-first listings. Pipeline history is on its own page.
- Navigation page paths are absolute paths built from `dashboard/app.py`, so
  they resolve regardless of the process working directory. A test checks
  that each configured page file exists.
- Reads jobs from all sources in a read-only PostgreSQL transaction and caches
  results for 300 seconds. The app adds the project root to `sys.path` so this
  command works when launched from the project root.
- Adds deterministic analyst captions for tracked-skill cloud demand, yearly
  USD salary medians by Python skill, salary listing coverage, common tracked
  skill pairs, and the leading unchosen skill in Skill Match. Samples below ten
  use a fixed insufficient-data sentence; a single selected overview source is
  named at the end of each finding.
- The salary coverage finding counts listings with any salary, then counts
  yearly USD rows included in the displayed salary categories. Equal
  Python and non-Python salary medians are described as the same.
- Market Overview has an “About this data” expander describing the two source
  windows, the tech-focused skill dictionary, yearly USD salary coverage, and
  the project's private, non-commercial scope.
- Skill Match states its any-skill match share of jobs with tracked skills and
  uses integer x-axis ticks with at most six tick marks. Its missing-skill
  finding says “found in X of Y matching jobs”; sample-size tags remain beside
  the chart headings.
- Uses a dark Streamlit theme, sans-serif font, and the shared blue chart color
  in both dashboard pages. The theme border color matches the hairline, and
  viewer toolbar mode hides the Deploy button. Keyboard focus remains visible
  on controls while the main scroll container has no focus outline.
- The Role focus radio filters all charts and listings to software development,
  data and analytics, and AI and machine learning roles when selected.
- The daily postings chart uses one shared 30-day window ending at the latest
  publication day, zero-filled bars, weekly `Mon DD` ticks, independent integer
  scales, and a window-only sample count. Its caption describes each source's
  fetch window rather than total market volume.
- The top three skills use the blue accent and the remaining skill bars use
  neutral gray. The salary table uses yearly USD only, hides categories with
  fewer than ten salary jobs, and sorts by median salary. A job's salary value
  is the midpoint of min and max, or its available bound when only one is listed.
- The skills chart shows up to fifteen labels, uses 22 px rows, an 8% right
  margin, and grouped ticks at multiples of 50. Count displays use comma
  grouping, and salary displays use whole-dollar USD with comma grouping.
- Filters by source, shared category, job type, and location. The sidebar search
  matches title or company without regard to case.
- Maps provider category labels to shared dashboard names in
  `src/categories.py`; stored database values are unchanged.
- Shows job and salary metrics, extracted skills from `extracted_job_skills`,
  a ranked category table, a yearly USD salary table, a per-source postings
  chart, and newest-first links to original postings. Listings show their source.
- The skills chart is 320 px tall, counts distinct jobs with each extracted
  skill, and reports coverage against selected jobs. Category jobs use a
  progress-bar column without sample-count prefixes; its table height scales
  with the category row count so rows remain visible without an inner scrollbar.
- The Pipeline page shows the latest run, status, fetched count, and upserted
  count. Its last-ten-runs table uses UTC timestamps and displays snapshot
  reuse as yes/no text, with an empty state when run history is absent.
- Skill Match lists all tracked skills by demand, uses the same role-focus
  categories as Market Overview, and reports any/all job matches, selected-skill
  counts, the top ten co-occurring skills with percentages, yearly USD median
  salary when at least ten salary jobs are available, and up to 20 linked jobs.
  Its initial skill selection is Python and SQL when both are tracked, otherwise
  the two most demanded skills; the selection persists in session state and can
  be cleared.
  Its footer reports the number of jobs with tracked skills. Skill Match queries
  accept a connection and bind skill selections as SQL parameters.
- Query and shaping helpers live in `dashboard/queries.py`, with fake-data,
  pandas-only tests in `tests/test_dashboard_queries.py` and fake-connection
  query tests in `tests/test_skill_match_queries.py`.

## Run History and Daily Statistics

src/run_log.py records one pipeline_runs row for each completed or failed
pipeline attempt. Failure records contain a short generic error message so
exception text and credentials are not persisted.

After a successful load, the pipeline snapshots total jobs, jobs with salary,
and counts per source tag for the current UTC date. daily_stats is upserted
by day; daily_skill_counts is refreshed for that day using its (day, skill)
key, so a same-day rerun replaces the snapshot instead of adding duplicate
rows. These counts continue to represent provider tags, not extracted skills.

## Independent Skill Extraction

src/skill_extractor.py checks the job title and description against a
deterministic, case-insensitive dictionary and returns canonical skill names.
Cleaning stores the results in extracted_skills while keeping provider tags
separate. Full descriptions are omitted from cleaned JSON and PostgreSQL;
timestamped raw snapshots remain unchanged and available for reprocessing.

Extracted matches are stored in extracted_job_skills, one row per job and
skill, with the extractor version. Reprocessing replaces a job's previous
extracted skill rows instead of accumulating duplicates.

Extractor version 1.1.0 adds context checks for names with common non-skill
meanings. Excel matches only spreadsheet-related context; Java, React, Bash,
Git, pandas, Apache Spark, Azure, and the short JavaScript alias `JS` require
nearby technical wording. This filters obvious verb and everyday-language uses,
but can miss valid skills when a listing omits those cues. Other configured
skills continue to use case-insensitive word-boundary matching.

`analysis/skill_context_check.py` audits the newest local Jobicy snapshot and
writes only titles and up to 60 characters around each baseline Excel mention
to `analysis/excel_context_sample.txt`. In that snapshot, the previous matcher
matched 28 jobs and the context-aware matcher matched 10.

## Accuracy Labeling Workflow

Run `python -m analysis.make_samples` to make deterministic label templates
from the existing local snapshots (seed 42). It samples up to 50 unique
Remotive salary strings and 30 jobs from the newest Jobicy snapshot: 20 mapped
to Software Development, Data and Analytics, or AI and Machine Learning, then
10 from other categories. The label CSVs contain no parser or extractor
outputs. Job titles and HTML-stripped descriptions for skill review are stored
only in the gitignored `data/labelling/` directory; the dictionary names are
listed in `analysis/labels/skill_dictionary.txt`.

Fill salary bounds as numbers, currency as an ISO code, and period as hourly,
monthly, or yearly. A salary row with no salary expected can be labeled with a
`notes` value starting with `no salary`. `per_task` is a valid manually labeled
period; because the parser cannot return it, it counts as a period-field miss.

Enter `true_skills` as semicolon-separated names from the dictionary. Names
are matched case-insensitively and spaces around each name are ignored. Use
`NONE` in any case to mark a reviewed sample with no dictionary skills. An
empty `true_skills` cell is unlabelled and the scorer skips that row, regardless
of its `other_skills` or `notes` values. Enter `other_skills` as semicolon-
separated free text for skills outside the dictionary; those names are not
validated. Sample IDs `job_01`–`job_20` are the tech group and `job_21`–
`job_30` are the other group.

After labeling, run this command from the project root:

~~~powershell
python -m analysis.score_accuracy
~~~

The scorer reruns the parser and extractor locally, reports field accuracy,
four-field salary exact match, pair-level skill precision/recall/F1, false-
positive and false-negative skill names, and the share of manually noted skills
outside the dictionary. It prints the labeled-row counts and a short table of
salary rows that did not match. The full table is written in UTF-8 to
`analysis/results/accuracy_summary.md`.

Apply schema.sql to create these PostgreSQL tables:

- jobs
- extracted_job_skills
- pipeline_runs
- daily_stats
- daily_skill_counts

## Composite Job Keys

Jobs are keyed by `(source, source_id)`. The loader defaults missing sources to
`remotive` and converts the existing Remotive numeric `id` to text for
`source_id`, preserving its current identity. Extracted skills use the same
composite job key and cascade deletes through a matching foreign key. Daily
tag snapshots count distinct `(source, source_id)` pairs. The dashboard reads
both sources and maps category labels at display time without changing stored
values.

For a fresh database, apply schema.sql. For an existing database, run
`migrations/001_composite_job_key.sql` once in pgAdmin before using the updated
loader or dashboard.

## Remaining TODOs

- Use Jobicy `/api/jobs/status` to mark closed jobs.
- Choose a scheduled pipeline run minute other than minute 00.
- Add provider-specific fetch and cleaning steps before ingesting sources other
  than Remotive and Jobicy, with integration coverage using local fake data.

## Data Attribution

Job data from [Remotive](https://remotive.com) and [Jobicy](https://jobicy.com).
Each listing links to its original posting. Private, non-commercial academic
project.

## Scheduling

`scripts/run_pipeline.bat` is the Windows Task Scheduler entry point. It changes
into the project root, activates `.venv`, runs `python -m src.main`, appends
standard output and errors to `logs/scheduled_run.log` with start and end
timestamps, and returns the pipeline exit code.

## Local Commands

Install dependencies with pip install -r requirements.txt, then start the
dashboard with streamlit run dashboard/app.py. Run the project tests with:

~~~powershell
.\.venv\Scripts\python.exe -m pytest -q
~~~

## Documentation and CI

- The recruiter-focused README describes both source pipelines, the three dashboard pages, database tables, data-retention boundary, accuracy sample, and current limitations.
- `.github/workflows/tests.yml` runs `python -m pytest -q` on pushes and pull requests to `main` with Ubuntu and Python 3.11.
- Test imports use dummy PostgreSQL settings and a patched dotenv loader. Database access and API requests are replaced with fakes, and snapshot tests use temporary directories, so pytest does not require `.env`, a PostgreSQL server, or the local `data/` and `logs/` folders.
- `docs/images/README.txt` lists the three dashboard screenshots expected under `docs/images/`.
