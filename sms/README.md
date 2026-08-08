# Student Information System

A database-focused student information system demonstrating data engineering
and SQL concepts: schema design, ETL, normalization, joins, aggregation,
window functions, views, and triggers — wired up to a small Flask API and
a live dashboard.

## Why this project

Rather than hiding the database behind a generic CRUD app, this project is
built so the SQL itself is the point:

- **Schema design** — a normalized (3NF) relational schema with primary
  keys, foreign keys, `CHECK` constraints, and indexes.
- **ETL pipeline** — a standalone script that *extracts* intentionally
  messy raw CSVs (inconsistent casing, mixed date formats, stray
  whitespace — like a real upstream source system), *transforms* them
  into clean typed records, and *loads* them into the normalized schema.
- **SQL concepts in the API layer** — every dashboard endpoint is backed by
  a real SQL statement (multi-table joins, `GROUP BY`/`HAVING`, correlated
  subqueries, `RANK() OVER (PARTITION BY ...)`, `CASE`, `EXCEPT`, CTEs, and
  views) instead of doing the work in application code.
- **Live query console** — the dashboard includes a SELECT-only SQL console
  so you can run your own queries directly against the database and see
  results instantly.

## Project structure

```
sms/
├── schema.sql              # DDL: tables, constraints, indexes, views, triggers
├── etl_pipeline.py         # Extract -> Transform -> Load script (uses Faker for sample data)
├── queries_demo.sql        # 10 annotated queries covering core SQL concepts
├── app.py                  # Flask API + dashboard route
├── templates/index.html    # Dashboard UI
├── static/style.css        # Dashboard styling
├── static/script.js        # Dashboard client logic (fetches the API)
├── data/raw/                # Generated "source system" CSVs (created by the ETL script)
├── student_information_system.db   # Generated SQLite database
└── requirements.txt
```

## Data model

Six tables: `departments` and `instructors` (reference data), `students`
and `courses` (core entities), and `enrollments` / `grades` (the
many-to-many relationship between students and courses, split out so a
grade is only ever recorded against one specific enrollment).

```
departments ──< instructors ──< courses ──< enrollments >── students
                                                │
                                                └──< grades
```

Two views (`v_student_gpa`, `v_course_roster`) encapsulate the most common
joins/aggregations, and two triggers enforce a capacity check on enrollment
insert and keep `grades.updated_at` current.

## Setup

```bash
python3 -m venv venv
source venv/bin/activate          # venv\Scripts\activate on Windows
pip install -r requirements.txt

# 1. Run the ETL pipeline to (re)generate sample data and the database
python etl_pipeline.py

# 2. Start the dashboard
python app.py
```

Then open **http://127.0.0.1:5000**.

To explore the schema and demo queries directly with the `sqlite3` CLI:

```bash
sqlite3 student_information_system.db
sqlite> .read queries_demo.sql
```

## API reference

| Endpoint | Method | Description |
|---|---|---|
| `/api/summary` | GET | Row counts + average GPA across the system |
| `/api/students` | GET | List/search students (`?q=`, `?class_year=`) |
| `/api/students/<id>` | GET | One student + their enrollment/grade history |
| `/api/students` | POST | Create a student |
| `/api/students/<id>` | DELETE | Remove a student (cascades to enrollments/grades) |
| `/api/courses` | GET | Course roster view |
| `/api/analytics/gpa-bands` | GET | Student counts by GPA band (`CASE` expression) |
| `/api/analytics/department-gpa` | GET | Average GPA per department (multi-join aggregation) |
| `/api/analytics/course-roster` | GET | Enrollment counts / open seats per course |
| `/api/analytics/gpa-leaderboard` | GET | GPA rank within each class year (window function) |
| `/api/query` | POST | Run an arbitrary **SELECT-only** query, `{ "sql": "..." }` |

## Extending it

- Swap SQLite for Postgres by changing the connection in `app.py` (the
  schema and queries in this project are close to standard SQL and port
  with minor changes — mainly `AUTOINCREMENT` → `SERIAL`/`IDENTITY`).
- Add a real ingestion source (e.g. a registrar CSV export or a REST API)
  to `etl_pipeline.py`'s `extract_*` functions in place of the synthetic
  data generator.
- Add authentication and role-based access (student vs. instructor vs.
  admin views) in front of the write endpoints.
