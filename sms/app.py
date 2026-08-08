"""
Student Information System — Flask API + Dashboard
====================================================
A thin API layer over the normalized SQLite schema. Every endpoint is
backed by a real SQL statement (joins, aggregation, views) rather than
doing the work in Python, to keep the "data engineering" logic in the
database layer where it belongs.

Run:
    python app.py
Then open http://127.0.0.1:5000
"""

import sqlite3
from pathlib import Path
from flask import Flask, g, jsonify, render_template, request

DB_PATH = Path(__file__).parent / "student_information_system.db"

app = Flask(__name__)


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def rows_to_dicts(rows):
    return [dict(r) for r in rows]


# -------------------------------------------------------------------
# Pages
# -------------------------------------------------------------------
@app.route("/")
def dashboard():
    return render_template("index.html")


# -------------------------------------------------------------------
# Summary / analytics endpoints (aggregation-heavy SQL)
# -------------------------------------------------------------------
@app.route("/api/summary")
def summary():
    db = get_db()
    counts = {}
    for table in ["students", "courses", "instructors", "departments", "enrollments"]:
        counts[table] = db.execute(f"SELECT COUNT(*) c FROM {table}").fetchone()["c"]
    avg_gpa = db.execute("SELECT ROUND(AVG(gpa_cached), 3) g FROM students").fetchone()["g"]
    counts["avg_gpa"] = avg_gpa
    return jsonify(counts)


@app.route("/api/analytics/gpa-bands")
def gpa_bands():
    db = get_db()
    sql = """
        SELECT
            CASE
                WHEN gpa_cached >= 3.7 THEN "Dean's List"
                WHEN gpa_cached >= 3.0 THEN 'Good Standing'
                WHEN gpa_cached >= 2.0 THEN 'Satisfactory'
                ELSE 'Academic Probation'
            END AS band,
            COUNT(*) AS num_students
        FROM students
        GROUP BY band
        ORDER BY num_students DESC
    """
    return jsonify(rows_to_dicts(db.execute(sql).fetchall()))


@app.route("/api/analytics/department-gpa")
def department_gpa():
    db = get_db()
    sql = """
        SELECT d.name AS department, ROUND(AVG(g.grade_points), 2) AS avg_gpa,
               COUNT(DISTINCT e.student_id) AS students
        FROM departments d
        JOIN courses c ON c.department_id = d.department_id
        JOIN enrollments e ON e.course_id = c.course_id
        JOIN grades g ON g.enrollment_id = e.enrollment_id
        GROUP BY d.department_id
        ORDER BY avg_gpa DESC
    """
    return jsonify(rows_to_dicts(db.execute(sql).fetchall()))


@app.route("/api/analytics/course-roster")
def course_roster():
    db = get_db()
    return jsonify(rows_to_dicts(db.execute("SELECT * FROM v_course_roster ORDER BY course_code").fetchall()))


@app.route("/api/analytics/gpa-leaderboard")
def gpa_leaderboard():
    db = get_db()
    sql = """
        SELECT student_number, first_name, last_name, class_year, gpa_cached,
               RANK() OVER (PARTITION BY class_year ORDER BY gpa_cached DESC) AS rank_in_class
        FROM students
        ORDER BY class_year, rank_in_class
    """
    return jsonify(rows_to_dicts(db.execute(sql).fetchall()))


# -------------------------------------------------------------------
# Students CRUD
# -------------------------------------------------------------------
@app.route("/api/students")
def list_students():
    db = get_db()
    q = request.args.get("q", "").strip()
    class_year = request.args.get("class_year", "").strip()

    sql = "SELECT * FROM students WHERE 1=1"
    params = []
    if q:
        sql += " AND (first_name LIKE ? OR last_name LIKE ? OR student_number LIKE ?)"
        like = f"%{q}%"
        params += [like, like, like]
    if class_year:
        sql += " AND class_year = ?"
        params.append(class_year)
    sql += " ORDER BY last_name, first_name"

    return jsonify(rows_to_dicts(db.execute(sql, params).fetchall()))


@app.route("/api/students/<int:student_id>")
def get_student(student_id):
    db = get_db()
    student = db.execute("SELECT * FROM students WHERE student_id = ?", (student_id,)).fetchone()
    if not student:
        return jsonify({"error": "not found"}), 404

    courses = db.execute("""
        SELECT c.course_code, c.title, e.term, g.letter_grade, g.grade_points
        FROM enrollments e
        JOIN courses c ON c.course_id = e.course_id
        LEFT JOIN grades g ON g.enrollment_id = e.enrollment_id
        WHERE e.student_id = ?
        ORDER BY e.term, c.course_code
    """, (student_id,)).fetchall()

    result = dict(student)
    result["enrollments"] = rows_to_dicts(courses)
    return jsonify(result)


@app.route("/api/students", methods=["POST"])
def create_student():
    data = request.get_json(force=True)
    required = ["student_number", "first_name", "last_name", "email", "date_of_birth", "class_year"]
    missing = [f for f in required if not data.get(f)]
    if missing:
        return jsonify({"error": f"Missing fields: {', '.join(missing)}"}), 400

    db = get_db()
    try:
        cur = db.execute(
            """INSERT INTO students
               (student_number, first_name, last_name, email, date_of_birth, class_year)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (data["student_number"], data["first_name"], data["last_name"],
             data["email"], data["date_of_birth"], data["class_year"]),
        )
        db.commit()
    except sqlite3.IntegrityError as e:
        return jsonify({"error": str(e)}), 409

    return jsonify({"student_id": cur.lastrowid}), 201


@app.route("/api/students/<int:student_id>", methods=["DELETE"])
def delete_student(student_id):
    db = get_db()
    db.execute("DELETE FROM students WHERE student_id = ?", (student_id,))
    db.commit()
    return jsonify({"deleted": student_id})


# -------------------------------------------------------------------
# Courses
# -------------------------------------------------------------------
@app.route("/api/courses")
def list_courses():
    db = get_db()
    return jsonify(rows_to_dicts(db.execute("SELECT * FROM v_course_roster ORDER BY course_code").fetchall()))


# -------------------------------------------------------------------
# Ad-hoc read-only query console (SELECT-only, for teaching purposes)
# -------------------------------------------------------------------
@app.route("/api/query", methods=["POST"])
def run_query():
    data = request.get_json(force=True)
    sql = (data.get("sql") or "").strip()

    if not sql.lower().startswith("select"):
        return jsonify({"error": "Only SELECT statements are allowed in the query console."}), 400
    if ";" in sql.rstrip(";"):
        return jsonify({"error": "Only a single statement is allowed."}), 400

    db = get_db()
    try:
        cur = db.execute(sql)
        rows = cur.fetchall()
        columns = [d[0] for d in cur.description] if cur.description else []
        return jsonify({"columns": columns, "rows": [list(r) for r in rows]})
    except sqlite3.Error as e:
        return jsonify({"error": str(e)}), 400


if __name__ == "__main__":
    app.run(debug=True, port=5000)
