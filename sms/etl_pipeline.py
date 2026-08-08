"""
ETL Pipeline for the Student Information System
=================================================
Simulates a real-world data engineering workflow:

  EXTRACT  -> raw, messy CSV "source system" files are generated in data/raw/
  TRANSFORM-> data is cleaned, typed, validated, and normalized in memory
  LOAD     -> clean records are inserted into the normalized SQLite schema

Run:
    python etl_pipeline.py
"""

import csv
import random
import sqlite3
import datetime as dt
from pathlib import Path
from faker import Faker

fake = Faker()
Faker.seed(42)
random.seed(42)

BASE_DIR = Path(__file__).parent
RAW_DIR = BASE_DIR / "data" / "raw"
DB_PATH = BASE_DIR / "student_information_system.db"
SCHEMA_PATH = BASE_DIR / "schema.sql"

RAW_DIR.mkdir(parents=True, exist_ok=True)

DEPARTMENTS = [
    ("Computer Science", "Turing Hall"),
    ("Mathematics", "Euler Hall"),
    ("Physics", "Newton Hall"),
    ("Economics", "Smith Hall"),
    ("Biology", "Darwin Hall"),
]

CLASS_YEARS = ["Freshman", "Sophomore", "Junior", "Senior"]
GRADE_POINTS = {
    "A": 4.0, "A-": 3.7, "B+": 3.3, "B": 3.0, "B-": 2.7,
    "C+": 2.3, "C": 2.0, "C-": 1.7, "D": 1.0, "F": 0.0,
}
TERMS = ["2025-Fall", "2026-Spring"]


# ---------------------------------------------------------------
# EXTRACT: write intentionally messy raw CSVs, like a real source
# system dump (inconsistent casing, whitespace, mixed date formats)
# ---------------------------------------------------------------
def extract_students(n=120):
    path = RAW_DIR / "students_raw.csv"
    rows = []
    for i in range(1, n + 1):
        first, last = fake.first_name(), fake.last_name()
        dob = fake.date_of_birth(minimum_age=18, maximum_age=23)
        # deliberately inconsistent formatting to force a transform step
        date_fmt = random.choice(["%Y-%m-%d", "%m/%d/%Y"])
        rows.append({
            "student_number": f" s{i:05d} ".upper(),          # stray whitespace/case
            "first_name": first,
            "last_name": last.upper() if i % 7 == 0 else last, # inconsistent casing
            "email": f"{first}.{last}{i}@campus.edu".lower(),
            "date_of_birth": dob.strftime(date_fmt),
            "class_year": random.choice(CLASS_YEARS),
        })
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    return path


def extract_departments_instructors():
    dpath = RAW_DIR / "departments_raw.csv"
    ipath = RAW_DIR / "instructors_raw.csv"
    with open(dpath, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["name", "building"])
        w.writerows(DEPARTMENTS)

    with open(ipath, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["first_name", "last_name", "email", "department"])
        for dept, _ in DEPARTMENTS:
            for _ in range(3):
                fn, ln = fake.first_name(), fake.last_name()
                w.writerow([fn, ln, f"{fn}.{ln}@faculty.campus.edu".lower(), dept])
    return dpath, ipath


def extract_courses():
    path = RAW_DIR / "courses_raw.csv"
    prefixes = {"Computer Science": "CS", "Mathematics": "MATH", "Physics": "PHYS",
                "Economics": "ECON", "Biology": "BIO"}
    titles = {
        "CS": ["Intro to Programming", "Data Structures", "Databases", "Operating Systems", "Machine Learning"],
        "MATH": ["Calculus I", "Linear Algebra", "Discrete Math", "Statistics"],
        "PHYS": ["Mechanics", "Electromagnetism", "Thermodynamics"],
        "ECON": ["Microeconomics", "Macroeconomics", "Econometrics"],
        "BIO": ["Cell Biology", "Genetics", "Ecology"],
    }
    rows = []
    for dept, _ in DEPARTMENTS:
        pfx = prefixes[dept]
        for idx, title in enumerate(titles[pfx], start=1):
            rows.append({
                "course_code": f"{pfx}-{100 + idx*10}",
                "title": title,
                "credits": random.choice([3, 4]),
                "department": dept,
                "capacity": random.choice([20, 25, 30, 35]),
            })
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    return path


# ---------------------------------------------------------------
# TRANSFORM helpers
# ---------------------------------------------------------------
def clean_student_number(raw):
    return raw.strip().upper()


def parse_flexible_date(raw):
    raw = raw.strip()
    for fmt in ("%Y-%m-%d", "%m/%d/%Y"):
        try:
            return dt.datetime.strptime(raw, fmt).date().isoformat()
        except ValueError:
            continue
    raise ValueError(f"Unrecognized date format: {raw}")


def title_case(name):
    return name.strip().title()


# ---------------------------------------------------------------
# LOAD
# ---------------------------------------------------------------
def build_schema(conn):
    with open(SCHEMA_PATH) as f:
        conn.executescript(f.read())


def load_departments(conn, path):
    dept_ids = {}
    with open(path) as f:
        for row in csv.DictReader(f):
            cur = conn.execute(
                "INSERT INTO departments (name, building) VALUES (?, ?)",
                (row["name"], row["building"]),
            )
            dept_ids[row["name"]] = cur.lastrowid
    return dept_ids


def load_instructors(conn, path, dept_ids):
    instr_ids = {}
    with open(path) as f:
        for row in csv.DictReader(f):
            cur = conn.execute(
                "INSERT INTO instructors (first_name, last_name, email, department_id) VALUES (?, ?, ?, ?)",
                (row["first_name"], row["last_name"], row["email"], dept_ids[row["department"]]),
            )
            instr_ids.setdefault(row["department"], []).append(cur.lastrowid)
    return instr_ids


def load_courses(conn, path, dept_ids, instr_ids):
    course_ids = []
    with open(path) as f:
        for row in csv.DictReader(f):
            dept = row["department"]
            instructor_id = random.choice(instr_ids[dept])
            cur = conn.execute(
                """INSERT INTO courses (course_code, title, credits, department_id, instructor_id, capacity)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (row["course_code"], row["title"], int(row["credits"]),
                 dept_ids[dept], instructor_id, int(row["capacity"])),
            )
            course_ids.append(cur.lastrowid)
    return course_ids


def load_students(conn, path):
    student_ids = []
    with open(path) as f:
        for row in csv.DictReader(f):
            # --- TRANSFORM step, applied right before load ---
            student_number = clean_student_number(row["student_number"])
            first_name = title_case(row["first_name"])
            last_name = title_case(row["last_name"])
            dob_iso = parse_flexible_date(row["date_of_birth"])
            enrollment_date = fake.date_between(start_date="-3y", end_date="-1y").isoformat()

            cur = conn.execute(
                """INSERT INTO students
                   (student_number, first_name, last_name, email, date_of_birth,
                    enrollment_date, class_year, status)
                   VALUES (?, ?, ?, ?, ?, ?, ?, 'Active')""",
                (student_number, first_name, last_name, row["email"],
                 dob_iso, enrollment_date, row["class_year"]),
            )
            student_ids.append(cur.lastrowid)
    return student_ids


def load_enrollments_and_grades(conn, student_ids, course_ids):
    for student_id in student_ids:
        n_courses = random.randint(3, 6)
        chosen = random.sample(course_ids, k=min(n_courses, len(course_ids)))
        for course_id in chosen:
            term = random.choice(TERMS)
            try:
                cur = conn.execute(
                    "INSERT INTO enrollments (student_id, course_id, term) VALUES (?, ?, ?)",
                    (student_id, course_id, term),
                )
            except sqlite3.IntegrityError:
                continue  # duplicate or capacity trigger fired -> skip, like a real pipeline would log & continue

            enrollment_id = cur.lastrowid
            # ~85% of enrollments already have a posted grade
            if random.random() < 0.85:
                letter = random.choices(
                    list(GRADE_POINTS.keys()),
                    weights=[15, 12, 10, 15, 10, 8, 10, 6, 8, 6],
                )[0]
                conn.execute(
                    "INSERT INTO grades (enrollment_id, letter_grade, grade_points) VALUES (?, ?, ?)",
                    (enrollment_id, letter, GRADE_POINTS[letter]),
                )


def refresh_gpa_cache(conn):
    conn.execute("""
        UPDATE students
        SET gpa_cached = COALESCE((
            SELECT ROUND(AVG(g.grade_points), 3)
            FROM enrollments e JOIN grades g ON g.enrollment_id = e.enrollment_id
            WHERE e.student_id = students.student_id
        ), 0.0)
    """)


def run():
    print("EXTRACT: writing raw source CSVs to data/raw/ ...")
    students_csv = extract_students()
    dept_csv, instr_csv = extract_departments_instructors()
    courses_csv = extract_courses()

    if DB_PATH.exists():
        DB_PATH.unlink()

    print("LOAD: building schema and loading dimension tables ...")
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    build_schema(conn)

    dept_ids = load_departments(conn, dept_csv)
    instr_ids = load_instructors(conn, instr_csv, dept_ids)
    course_ids = load_courses(conn, courses_csv, dept_ids, instr_ids)

    print("TRANSFORM + LOAD: cleaning and loading student records ...")
    student_ids = load_students(conn, students_csv)

    print("LOAD: generating enrollments and grades ...")
    load_enrollments_and_grades(conn, student_ids, course_ids)
    refresh_gpa_cache(conn)

    conn.commit()

    counts = {
        table: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        for table in ["departments", "instructors", "students", "courses", "enrollments", "grades"]
    }
    conn.close()

    print("\nETL complete. Row counts:")
    for table, count in counts.items():
        print(f"  {table:14s} {count}")
    print(f"\nDatabase written to: {DB_PATH}")


if __name__ == "__main__":
    run()
