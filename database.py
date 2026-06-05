"""
database.py — SQLite database layer
Replaces all CSV files with a proper relational database.
"""

import sqlite3
import os
import datetime
import hashlib

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH  = os.path.join(BASE_DIR, "attendance.db")


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Create all tables on first run."""
    conn = get_conn()
    c    = conn.cursor()

    # Students — alphanumeric roll_id as primary key
    c.execute("""
        CREATE TABLE IF NOT EXISTS students (
            roll_id    TEXT PRIMARY KEY,
            name       TEXT NOT NULL,
            int_id     INTEGER UNIQUE,   -- internal numeric id for LBPH
            created_at TEXT DEFAULT (datetime('now','localtime'))
        )
    """)

    # Attendance records
    c.execute("""
        CREATE TABLE IF NOT EXISTS attendance (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            roll_id    TEXT NOT NULL,
            name       TEXT NOT NULL,
            status     TEXT NOT NULL DEFAULT 'Present',
            date       TEXT NOT NULL,
            time       TEXT NOT NULL,
            FOREIGN KEY(roll_id) REFERENCES students(roll_id)
        )
    """)

    # Admin accounts
    c.execute("""
        CREATE TABLE IF NOT EXISTS admins (
            username   TEXT PRIMARY KEY,
            password   TEXT NOT NULL   -- SHA-256 hash
        )
    """)

    # Seed default admin  (username: admin  password: admin123)
    default_pw = _hash("admin123")
    c.execute("INSERT OR IGNORE INTO admins VALUES (?,?)", ("admin", default_pw))

    conn.commit()
    conn.close()


# ── Auth ───────────────────────────────────────────────────────────────────────
def _hash(pw: str) -> str:
    return hashlib.sha256(pw.encode()).hexdigest()


def verify_admin(username: str, password: str) -> bool:
    conn = get_conn()
    row  = conn.execute(
        "SELECT password FROM admins WHERE username=?", (username,)
    ).fetchone()
    conn.close()
    return row is not None and row["password"] == _hash(password)


def change_password(username: str, new_pw: str):
    conn = get_conn()
    conn.execute("UPDATE admins SET password=? WHERE username=?",
                 (_hash(new_pw), username))
    conn.commit()
    conn.close()


# ── Students ───────────────────────────────────────────────────────────────────
def add_student(roll_id: str, name: str) -> int:
    """Insert or update student. Returns internal integer id for LBPH."""
    conn = get_conn()
    c    = conn.cursor()

    # Check if already exists
    row = c.execute("SELECT int_id FROM students WHERE roll_id=?",
                    (roll_id,)).fetchone()
    if row:
        c.execute("UPDATE students SET name=? WHERE roll_id=?", (name, roll_id))
        int_id = row["int_id"]
    else:
        # Next available int_id
        max_row = c.execute("SELECT MAX(int_id) as m FROM students").fetchone()
        int_id  = (max_row["m"] or 0) + 1
        c.execute("INSERT INTO students (roll_id, name, int_id) VALUES (?,?,?)",
                  (roll_id, name, int_id))

    conn.commit()
    conn.close()
    return int_id


def get_all_students() -> list:
    conn  = get_conn()
    rows  = conn.execute(
        "SELECT roll_id, name, int_id, created_at FROM students ORDER BY roll_id"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_name_map() -> dict:
    """Returns {int_id: (roll_id, name)} for recognition."""
    conn = get_conn()
    rows = conn.execute("SELECT int_id, roll_id, name FROM students").fetchall()
    conn.close()
    return {r["int_id"]: (r["roll_id"], r["name"]) for r in rows}


# ── Attendance ─────────────────────────────────────────────────────────────────
def mark_present(roll_id: str, name: str):
    date = datetime.date.today().isoformat()
    time = datetime.datetime.now().strftime("%H:%M:%S")
    conn = get_conn()
    # Avoid duplicate present entry for same student on same date
    exists = conn.execute(
        "SELECT id FROM attendance WHERE roll_id=? AND date=? AND status='Present'",
        (roll_id, date)
    ).fetchone()
    if not exists:
        conn.execute(
            "INSERT INTO attendance (roll_id, name, status, date, time) VALUES (?,?,?,?,?)",
            (roll_id, name, "Present", date, time)
        )
        conn.commit()
    conn.close()
    return not exists   # True = newly marked


def mark_absent_all(session_roll_ids: set):
    """Mark all registered students NOT in session_roll_ids as Absent for today."""
    date     = datetime.date.today().isoformat()
    time_str = datetime.datetime.now().strftime("%H:%M:%S")
    conn     = get_conn()
    students = conn.execute("SELECT roll_id, name FROM students").fetchall()
    count    = 0
    for s in students:
        rid = s["roll_id"]
        if rid in session_roll_ids:
            continue
        exists = conn.execute(
            "SELECT id FROM attendance WHERE roll_id=? AND date=?",
            (rid, date)
        ).fetchone()
        if not exists:
            conn.execute(
                "INSERT INTO attendance (roll_id, name, status, date, time) VALUES (?,?,?,?,?)",
                (rid, s["name"], "Absent", date, time_str)
            )
            count += 1
    conn.commit()
    conn.close()
    return count


def get_attendance_today() -> list:
    date = datetime.date.today().isoformat()
    conn = get_conn()
    rows = conn.execute(
        "SELECT roll_id, name, status, date, time FROM attendance "
        "WHERE date=? ORDER BY time", (date,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_attendance_by_date(date: str) -> list:
    conn = get_conn()
    rows = conn.execute(
        "SELECT roll_id, name, status, date, time FROM attendance "
        "WHERE date=? ORDER BY time", (date,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_attendance_summary() -> list:
    """Per-student present count, absent count, percentage."""
    conn = get_conn()
    rows = conn.execute("""
        SELECT
            s.roll_id,
            s.name,
            COUNT(CASE WHEN a.status='Present' THEN 1 END) AS present,
            COUNT(CASE WHEN a.status='Absent'  THEN 1 END) AS absent,
            COUNT(DISTINCT a.date)                          AS total_days,
            ROUND(
                100.0 * COUNT(CASE WHEN a.status='Present' THEN 1 END)
                      / NULLIF(COUNT(DISTINCT a.date), 0),
                1
            ) AS percentage
        FROM students s
        LEFT JOIN attendance a ON s.roll_id = a.roll_id
        GROUP BY s.roll_id
        ORDER BY s.roll_id
    """).fetchall()
    conn.close()
    return [dict(r) for r in rows]


# Initialise on import
init_db()
