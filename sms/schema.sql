-- =========================================================
-- Student Information System — Schema
-- Demonstrates: 3NF normalization, PK/FK constraints, CHECK
-- constraints, indexes, views, and triggers.
-- =========================================================

PRAGMA foreign_keys = ON;

DROP VIEW IF EXISTS v_student_gpa;
DROP VIEW IF EXISTS v_course_roster;
DROP TRIGGER IF EXISTS trg_enrollment_no_duplicate;
DROP TRIGGER IF EXISTS trg_grade_updated_at;
DROP TABLE IF EXISTS enrollments;
DROP TABLE IF EXISTS grades;
DROP TABLE IF EXISTS courses;
DROP TABLE IF EXISTS instructors;
DROP TABLE IF EXISTS departments;
DROP TABLE IF EXISTS students;

-- ---------------------------------------------------------
-- Reference / dimension tables
-- ---------------------------------------------------------
CREATE TABLE departments (
    department_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL UNIQUE,
    building        TEXT
);

CREATE TABLE instructors (
    instructor_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    first_name      TEXT NOT NULL,
    last_name       TEXT NOT NULL,
    email           TEXT NOT NULL UNIQUE,
    department_id   INTEGER NOT NULL REFERENCES departments(department_id)
);

-- ---------------------------------------------------------
-- Core entity tables
-- ---------------------------------------------------------
CREATE TABLE students (
    student_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    student_number  TEXT NOT NULL UNIQUE,        -- e.g. "S00042"
    first_name      TEXT NOT NULL,
    last_name       TEXT NOT NULL,
    email           TEXT NOT NULL UNIQUE,
    date_of_birth   DATE NOT NULL,
    enrollment_date DATE NOT NULL DEFAULT (date('now')),
    class_year      TEXT NOT NULL CHECK (class_year IN ('Freshman','Sophomore','Junior','Senior')),
    gpa_cached      REAL DEFAULT 0.0 CHECK (gpa_cached >= 0.0 AND gpa_cached <= 4.0),
    status          TEXT NOT NULL DEFAULT 'Active' CHECK (status IN ('Active','Graduated','Withdrawn','On Leave'))
);

CREATE TABLE courses (
    course_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    course_code     TEXT NOT NULL UNIQUE,         -- e.g. "CS-201"
    title           TEXT NOT NULL,
    credits         INTEGER NOT NULL CHECK (credits BETWEEN 1 AND 6),
    department_id   INTEGER NOT NULL REFERENCES departments(department_id),
    instructor_id   INTEGER NOT NULL REFERENCES instructors(instructor_id),
    capacity        INTEGER NOT NULL CHECK (capacity > 0)
);

-- ---------------------------------------------------------
-- Associative / fact table (many-to-many: students <-> courses)
-- ---------------------------------------------------------
CREATE TABLE enrollments (
    enrollment_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id      INTEGER NOT NULL REFERENCES students(student_id) ON DELETE CASCADE,
    course_id       INTEGER NOT NULL REFERENCES courses(course_id) ON DELETE CASCADE,
    term            TEXT NOT NULL,                -- e.g. "2026-Fall"
    enrolled_on     DATE NOT NULL DEFAULT (date('now')),
    UNIQUE (student_id, course_id, term)
);

CREATE TABLE grades (
    grade_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    enrollment_id   INTEGER NOT NULL UNIQUE REFERENCES enrollments(enrollment_id) ON DELETE CASCADE,
    letter_grade    TEXT CHECK (letter_grade IN ('A','A-','B+','B','B-','C+','C','C-','D','F', NULL)),
    grade_points    REAL CHECK (grade_points BETWEEN 0.0 AND 4.0),
    updated_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ---------------------------------------------------------
-- Indexes for common lookup / join patterns
-- ---------------------------------------------------------
CREATE INDEX idx_students_last_name   ON students(last_name);
CREATE INDEX idx_students_status      ON students(status);
CREATE INDEX idx_enrollments_student  ON enrollments(student_id);
CREATE INDEX idx_enrollments_course   ON enrollments(course_id);
CREATE INDEX idx_courses_department   ON courses(department_id);

-- ---------------------------------------------------------
-- Views (encapsulate multi-table joins/aggregations)
-- ---------------------------------------------------------
CREATE VIEW v_student_gpa AS
SELECT
    s.student_id,
    s.student_number,
    s.first_name || ' ' || s.last_name AS full_name,
    COUNT(e.enrollment_id)                         AS courses_taken,
    ROUND(AVG(g.grade_points), 3)                  AS computed_gpa
FROM students s
LEFT JOIN enrollments e ON e.student_id = s.student_id
LEFT JOIN grades g      ON g.enrollment_id = e.enrollment_id
GROUP BY s.student_id;

CREATE VIEW v_course_roster AS
SELECT
    c.course_id,
    c.course_code,
    c.title,
    c.capacity,
    COUNT(e.enrollment_id)               AS enrolled_count,
    c.capacity - COUNT(e.enrollment_id)  AS seats_open,
    i.first_name || ' ' || i.last_name   AS instructor_name
FROM courses c
LEFT JOIN enrollments e ON e.course_id = c.course_id
JOIN instructors i ON i.instructor_id = c.instructor_id
GROUP BY c.course_id;

-- ---------------------------------------------------------
-- Triggers
-- ---------------------------------------------------------

-- Keep grades.updated_at fresh on every UPDATE
CREATE TRIGGER trg_grade_updated_at
AFTER UPDATE ON grades
FOR EACH ROW
BEGIN
    UPDATE grades SET updated_at = CURRENT_TIMESTAMP WHERE grade_id = NEW.grade_id;
END;

-- Enforce capacity at insert time (defense in depth beyond app-layer checks)
CREATE TRIGGER trg_enrollment_no_duplicate
BEFORE INSERT ON enrollments
FOR EACH ROW
WHEN (SELECT COUNT(*) FROM enrollments
      WHERE course_id = NEW.course_id AND term = NEW.term) >=
     (SELECT capacity FROM courses WHERE course_id = NEW.course_id)
BEGIN
    SELECT RAISE(ABORT, 'Course capacity exceeded for this term');
END;
