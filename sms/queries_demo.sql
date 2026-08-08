-- =========================================================
-- Demonstration Queries
-- Run against student_information_system.db, e.g.:
--   sqlite3 student_information_system.db < queries_demo.sql
-- =========================================================

-- 1. INNER JOIN across 3 tables: roster for a specific course
SELECT s.student_number, s.first_name, s.last_name, c.course_code, e.term
FROM enrollments e
JOIN students s ON s.student_id = e.student_id
JOIN courses c  ON c.course_id  = e.course_id
WHERE c.course_code = 'CS-110'
ORDER BY s.last_name;

-- 2. LEFT JOIN + aggregation: every course's enrollment count, including empty ones
SELECT c.course_code, c.title, COUNT(e.enrollment_id) AS enrolled
FROM courses c
LEFT JOIN enrollments e ON e.course_id = c.course_id
GROUP BY c.course_id
ORDER BY enrolled DESC;

-- 3. Aggregation + HAVING: departments with average class GPA below 3.0
SELECT d.name AS department, ROUND(AVG(g.grade_points), 2) AS avg_gpa
FROM departments d
JOIN courses c      ON c.department_id = d.department_id
JOIN enrollments e  ON e.course_id = c.course_id
JOIN grades g       ON g.enrollment_id = e.enrollment_id
GROUP BY d.department_id
HAVING avg_gpa < 3.0
ORDER BY avg_gpa;

-- 4. Correlated subquery: students whose GPA beats their class year's average
SELECT s.student_number, s.first_name, s.last_name, s.class_year, s.gpa_cached
FROM students s
WHERE s.gpa_cached > (
    SELECT AVG(s2.gpa_cached) FROM students s2 WHERE s2.class_year = s.class_year
)
ORDER BY s.class_year, s.gpa_cached DESC;

-- 5. Window function: rank students by GPA within each class year
SELECT
    student_number, first_name, last_name, class_year, gpa_cached,
    RANK() OVER (PARTITION BY class_year ORDER BY gpa_cached DESC) AS rank_in_class
FROM students
ORDER BY class_year, rank_in_class;

-- 6. Window function: running count of cumulative enrollments per term, ordered by date
SELECT
    term, enrolled_on,
    COUNT(*) OVER (PARTITION BY term ORDER BY enrolled_on
                    ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS running_total
FROM enrollments
ORDER BY term, enrolled_on;

-- 7. Using the pre-built views (encapsulated joins/aggregation)
SELECT * FROM v_student_gpa ORDER BY computed_gpa DESC LIMIT 10;
SELECT * FROM v_course_roster ORDER BY seats_open ASC;

-- 8. Set operations: students enrolled in CS courses but NOT in MATH courses
SELECT student_id FROM enrollments e JOIN courses c ON c.course_id = e.course_id
WHERE c.course_code LIKE 'CS-%'
EXCEPT
SELECT student_id FROM enrollments e JOIN courses c ON c.course_id = e.course_id
WHERE c.course_code LIKE 'MATH-%';

-- 9. CASE expression: bucket students into GPA bands
SELECT
    CASE
        WHEN gpa_cached >= 3.7 THEN 'Dean''s List'
        WHEN gpa_cached >= 3.0 THEN 'Good Standing'
        WHEN gpa_cached >= 2.0 THEN 'Satisfactory'
        ELSE 'Academic Probation'
    END AS gpa_band,
    COUNT(*) AS num_students
FROM students
GROUP BY gpa_band
ORDER BY num_students DESC;

-- 10. Common Table Expression (CTE): instructors teaching over-capacity risk courses
WITH course_load AS (
    SELECT c.course_id, c.course_code, c.capacity, COUNT(e.enrollment_id) AS enrolled
    FROM courses c
    LEFT JOIN enrollments e ON e.course_id = c.course_id
    GROUP BY c.course_id
)
SELECT i.first_name || ' ' || i.last_name AS instructor, cl.course_code, cl.enrolled, cl.capacity
FROM course_load cl
JOIN courses c ON c.course_id = cl.course_id
JOIN instructors i ON i.instructor_id = c.instructor_id
WHERE cl.enrolled >= cl.capacity * 0.9
ORDER BY cl.enrolled DESC;
