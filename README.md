# Fetch OpenFDA

Fetch OpenFDA pulls drug adverse-event reports from the openFDA FAERS REST API, caches raw records to disk in Parquet, normalizes patient and reaction fields, and loads deduplicated tables into PostgreSQL. A Streamlit dashboard lets you filter cohorts and inspect top reactions for comparative safety signal analysis (`PRR`, `ROR`, and raw counts).

> **Methodological Caveat:** FAERS signals measure spontaneous report volume rather than clinical incidence rates. Underreporting, stimulated reporting, and confounding by indication skew the counts. Pair ratios with raw report counts (`n`).

---

## Pipeline Overview

| Stage | Modules | Capabilities |
| :--- | :--- | :--- |
| **Extract** | `src/config.py`, `src/openfda_client.py`, `src/implementation.py` | Runs exact-match API queries with an optional `OPENFDA_API_KEY` from `.env`. Handles `404` responses, retries `429` and `5xx` errors with exponential backoff, paginates with `skip` up to 26,000 raw reports per query, and writes a Parquet cache. |
| **Transform** | `src/implementation.py`, `src/table_loader.py` | Filters to primary-suspect drugs (`drugcharacterization = "1"`). Normalizes patient ages using openFDA codes `800`–`805` (365.25 days/year, bounded to `0–120`, setting missing or unknown values to `None`). Splits rows into three tables and converts `NaN`/`NaT` to `None`. |
| **Load** | `src/tables.sql`, `src/table_loader.py` | Writes to a normalized PostgreSQL 17 schema with primary keys, composite keys, foreign keys, and `CHECK` constraints. Executes atomic, parent-first `ON CONFLICT DO NOTHING` upserts so repeated loads stay idempotent. |
| **Explore** | `app.py`, `run_viewer.bat` | Launches a Streamlit dashboard with KPI cards, cohort filters, a Top 15 MedDRA Preferred Term chart, and CSV export. Includes a sidebar fetch-and-load form plus a confirmation-gated wipe control. |
| **Analyze** | `src/analytics.sql` *(In Progress)* | Planned SQL layer for cohort summaries, top reactions per drug, and head-to-head `PRR`/`ROR` disproportionality with `NULLIF` zero-denominator guards. |

---

## Database Schema

`src/tables.sql` defines three tables inside the `fda_monitor` database:

- **`reports`** (1 row per `safety_report_id`)
  - `safety_report_id` (`VARCHAR(50)`, PK)
  - `receive_date` (`DATE`)
  - `patient_age_yrs` (`DOUBLE PRECISION`, `CHECK (0 <= x <= 120)`)
  - `patient_sex` (`TEXT`, `CHECK (IN ('Male', 'Female', 'Unknown'))`)
  - `is_serious` (`BOOLEAN NOT NULL`)
- **`report_drugs`** (1 row per `(safety_report_id, standard_generic)`)
  - `safety_report_id` (`VARCHAR(50)`, FK to `reports`)
  - `standard_generic` (`TEXT NOT NULL`)
  - `reported_drug_name` (`TEXT`)
  - Composite PK: `(safety_report_id, standard_generic)`
- **`report_reactions`** (1 row per `(safety_report_id, adverse_event_pt)`)
  - `safety_report_id` (`VARCHAR(50)`, FK to `reports`)
  - `adverse_event_pt` (`TEXT NOT NULL`)
  - Composite PK: `(safety_report_id, adverse_event_pt)`

### Sample Dataset Snapshot (GLP-1 Cohorts)

Verified load from December 30, 2026:

- **`reports`:** `19,487` unique patient reports
- **`report_drugs`:** `9,855` `Semaglutide` · `9,633` `Liraglutide`
- **`report_reactions`:** `55,897` `(report × reaction)` rows

One report lists both `Semaglutide` and `Liraglutide` as primary suspects, which gives `19,488` drug rows across `19,487` unique reports. Account for that overlap in comparative queries. The `standard_generic` column stores capitalized names, and PostgreSQL treats `=` comparisons as case-sensitive.

---

## Tech Stack

- **Python:** 3.14.6 (`pandas`, `numpy`, `pyarrow`, `requests`, `SQLAlchemy`, `psycopg2-binary`, `streamlit`)
- **Database:** PostgreSQL 17
- **Testing:** Python standard library `unittest`

---

## Repository Structure

```text
Fetch OpenFDA/
├── app.py                  # Streamlit dashboard
├── run_viewer.bat          # Windows launcher for the Streamlit app
├── requirements.txt        # Pinned Python dependencies
├── .env.example            # Environment variable template
├── .gitignore
├── Documents/              # Data dictionary, methodology, and ADRs
├── src/
│   ├── config.py           # .env loader and configuration helpers
│   ├── openfda_client.py   # Resilient openFDA REST client
│   ├── implementation.py   # Query builder, cleaning, and Parquet caching
│   ├── tables.sql          # PostgreSQL DDL schema
│   └── table_loader.py     # Grain splitting and idempotent Postgres loader
└── tests/
    ├── test_config.py
    ├── test_openfda_client.py
    └── test_implementation.py
```

---

## Setup & Usage

### 1. Set Up the Environment

```powershell
git clone <your-repo-url>
cd "Fetch OpenFDA"
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
```

### 2. Add Credentials

Copy `.env.example` to `.env`, then enter your local PostgreSQL credentials. Add an optional `OPENFDA_API_KEY` if you want higher rate limits.

```powershell
Copy-Item .env.example .env
```

### 3. Initialize the Database

Create a PostgreSQL database named `fda_monitor` (default `localhost:5432`) and run `src/tables.sql` in `psql` or pgAdmin 4:

```powershell
psql -U <your_user> -d fda_monitor -f src/tables.sql
```

### 4. Run the Pipeline or Viewer

```powershell
# Run the ETL script
.\.venv\Scripts\python.exe -m src.implementation

# Launch the Streamlit dashboard (or double-click run_viewer.bat on Windows)
.\.venv\Scripts\python.exe -m streamlit run app.py
```

### 5. Run Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

---

## Roadmap

- [x] OpenFDA extraction, pagination, and Parquet caching
- [x] Core normalization (dates, brand matching, age conversion, primary-suspect filter)
- [x] Normalized 3-table PostgreSQL schema and idempotent transactional loader
- [x] Interactive Streamlit viewer with fetch-and-load controls
- [ ] `src/analytics.sql`: cohort summary, top reactions per drug, and head-to-head `PRR`/`ROR` disproportionality queries
- [ ] Display `PRR`/`ROR` analytics inside `app.py`
