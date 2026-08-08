const tableHead = document.getElementById("table-head");
const tableBody = document.getElementById("table-body");
const studentControls = document.getElementById("student-controls");
let activeTab = "students";

const EXAMPLE_QUERIES = [
  { label: "Top 10 GPA", sql: "SELECT first_name, last_name, class_year, gpa_cached\nFROM students\nORDER BY gpa_cached DESC\nLIMIT 10;" },
  { label: "Courses over 90% full", sql: "SELECT course_code, title, enrolled_count, capacity\nFROM v_course_roster\nWHERE enrolled_count >= capacity * 0.9;" },
  { label: "Dept avg GPA", sql: "SELECT d.name, ROUND(AVG(g.grade_points),2) AS avg_gpa\nFROM departments d\nJOIN courses c ON c.department_id = d.department_id\nJOIN enrollments e ON e.course_id = c.course_id\nJOIN grades g ON g.enrollment_id = e.enrollment_id\nGROUP BY d.name\nORDER BY avg_gpa DESC;" },
  { label: "GPA rank per class", sql: "SELECT student_number, class_year, gpa_cached,\n  RANK() OVER (PARTITION BY class_year ORDER BY gpa_cached DESC) AS rnk\nFROM students\nORDER BY class_year, rnk\nLIMIT 20;" },
];

async function fetchJSON(url, opts) {
  const res = await fetch(url, opts);
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: res.statusText }));
    throw new Error(err.error || "Request failed");
  }
  return res.json();
}

function renderTable(head, body, columns, rows, accessors) {
  head.innerHTML = "<tr>" + columns.map(c => `<th>${c}</th>`).join("") + "</tr>";
  if (!rows.length) {
    body.innerHTML = `<tr><td colspan="${columns.length}" style="color:var(--muted); padding:20px;">No rows returned.</td></tr>`;
    return;
  }
  body.innerHTML = rows.map(row => {
    const cells = accessors ? accessors(row) : row;
    return "<tr>" + cells.map(c => `<td>${c === null || c === undefined ? "—" : c}</td>`).join("") + "</tr>";
  }).join("");
}

async function loadSummary() {
  const s = await fetchJSON("/api/summary");
  document.getElementById("stat-students").textContent = s.students;
  document.getElementById("stat-courses").textContent = s.courses;
  document.getElementById("stat-instructors").textContent = s.instructors;
  document.getElementById("stat-enrollments").textContent = s.enrollments;
  document.getElementById("stat-gpa").textContent = s.avg_gpa;
}

async function loadStudents() {
  const q = document.getElementById("student-search").value;
  const classYear = document.getElementById("class-year-filter").value;
  const params = new URLSearchParams();
  if (q) params.set("q", q);
  if (classYear) params.set("class_year", classYear);
  const rows = await fetchJSON("/api/students?" + params.toString());
  renderTable(tableHead, tableBody,
    ["Student #", "First", "Last", "Class Year", "GPA", "Status", "Email"],
    rows,
    r => [r.student_number, r.first_name, r.last_name, r.class_year, r.gpa_cached, r.status, r.email]
  );
}

async function loadCourseRoster() {
  const rows = await fetchJSON("/api/analytics/course-roster");
  renderTable(tableHead, tableBody,
    ["Code", "Title", "Instructor", "Enrolled", "Capacity", "Seats Open"],
    rows,
    r => [r.course_code, r.title, r.instructor_name, r.enrolled_count, r.capacity, r.seats_open]
  );
}

async function loadLeaderboard() {
  const rows = await fetchJSON("/api/analytics/gpa-leaderboard");
  renderTable(tableHead, tableBody,
    ["Student #", "First", "Last", "Class Year", "GPA", "Rank in Class"],
    rows,
    r => [r.student_number, r.first_name, r.last_name, r.class_year, r.gpa_cached, r.rank_in_class]
  );
}

async function loadDepartmentGpa() {
  const rows = await fetchJSON("/api/analytics/department-gpa");
  renderTable(tableHead, tableBody,
    ["Department", "Avg GPA", "Students"],
    rows,
    r => [r.department, r.avg_gpa, r.students]
  );
}

async function loadTab(tab) {
  activeTab = tab;
  studentControls.style.display = tab === "students" ? "flex" : "none";
  try {
    if (tab === "students") await loadStudents();
    else if (tab === "courses") await loadCourseRoster();
    else if (tab === "leaderboard") await loadLeaderboard();
    else if (tab === "departments") await loadDepartmentGpa();
  } catch (e) {
    tableBody.innerHTML = `<tr><td style="color:var(--danger); padding:16px;">${e.message}</td></tr>`;
  }
}

document.querySelectorAll(".tab").forEach(btn => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach(b => b.classList.remove("active"));
    btn.classList.add("active");
    loadTab(btn.dataset.tab);
  });
});

document.getElementById("student-search").addEventListener("input", () => {
  if (activeTab === "students") loadStudents();
});
document.getElementById("class-year-filter").addEventListener("change", () => {
  if (activeTab === "students") loadStudents();
});

// ---------------- Query console ----------------
const sqlInput = document.getElementById("sql-input");
const consoleHead = document.getElementById("console-head");
const consoleBody = document.getElementById("console-body");
const queryStatus = document.getElementById("query-status");
const chipRow = document.getElementById("example-chips");

chipRow.innerHTML = EXAMPLE_QUERIES.map((q, i) => `<button class="chip" data-idx="${i}">${q.label}</button>`).join("");
chipRow.querySelectorAll(".chip").forEach(chip => {
  chip.addEventListener("click", () => {
    sqlInput.value = EXAMPLE_QUERIES[chip.dataset.idx].sql;
    runQuery();
  });
});

async function runQuery() {
  queryStatus.textContent = "Running…";
  queryStatus.className = "query-status";
  try {
    const start = performance.now();
    const result = await fetchJSON("/api/query", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sql: sqlInput.value }),
    });
    const ms = Math.round(performance.now() - start);
    renderTable(consoleHead, consoleBody, result.columns, result.rows);
    queryStatus.textContent = `${result.rows.length} row(s) · ${ms}ms`;
  } catch (e) {
    consoleHead.innerHTML = "";
    consoleBody.innerHTML = "";
    queryStatus.textContent = e.message;
    queryStatus.className = "query-status error";
  }
}

document.getElementById("run-query").addEventListener("click", runQuery);

// ---------------- init ----------------
loadSummary();
loadTab("students");
runQuery();
