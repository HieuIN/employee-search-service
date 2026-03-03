from __future__ import annotations

import os
import sqlite3
import tempfile
from contextlib import contextmanager
from typing import Iterator

DB_PATH = os.getenv("DB_PATH", os.path.join(tempfile.gettempdir(), "employees.db"))


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row

    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA temp_store=MEMORY;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


@contextmanager
def conn_ctx() -> Iterator[sqlite3.Connection]:
    conn = get_conn()
    try:
        yield conn
    finally:
        conn.close()


BASE_TABLE_SQL = """\
CREATE TABLE IF NOT EXISTS employees (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    organization_id INTEGER NOT NULL,
    first_name TEXT NOT NULL,
    last_name TEXT NOT NULL,
    contact_email TEXT,
    contact_phone TEXT,
    department TEXT,
    position TEXT,
    location TEXT,
    status TEXT NOT NULL, -- Active | Not started | Terminated
    company TEXT,
    created_at INTEGER NOT NULL
);
"""

INDEXES_SQL = """\
-- Core indexes
CREATE INDEX IF NOT EXISTS idx_emp_org ON employees(organization_id);
CREATE INDEX IF NOT EXISTS idx_emp_org_status ON employees(organization_id, status);
CREATE INDEX IF NOT EXISTS idx_emp_org_location ON employees(organization_id, location);
CREATE INDEX IF NOT EXISTS idx_emp_org_company ON employees(organization_id, company);
CREATE INDEX IF NOT EXISTS idx_emp_org_department ON employees(organization_id, department);
CREATE INDEX IF NOT EXISTS idx_emp_org_position ON employees(organization_id, position);

-- Sorting / keyset pagination
CREATE INDEX IF NOT EXISTS idx_emp_org_sort ON employees(organization_id, last_name, first_name, id);
"""

NAME_NORM_INDEX_SQL = """\
CREATE INDEX IF NOT EXISTS idx_emp_org_name_norm ON employees(organization_id, name_norm);
"""


def _column_exists(conn: sqlite3.Connection, table: str, col: str) -> bool:
    rows = conn.execute(f"PRAGMA table_info({table});").fetchall()
    return any(r["name"] == col for r in rows)


def init_db() -> None:
    with conn_ctx() as conn:
        conn.executescript(BASE_TABLE_SQL)

        if not _column_exists(conn, "employees", "name_norm"):
            conn.execute("ALTER TABLE employees ADD COLUMN name_norm TEXT;")
            conn.execute(
                "UPDATE employees SET name_norm = lower(trim(first_name) || ' ' || trim(last_name)) WHERE name_norm IS NULL;"
            )

        conn.executescript(INDEXES_SQL)
        conn.executescript(NAME_NORM_INDEX_SQL)

        conn.commit()


def seed_if_empty() -> None:
    with conn_ctx() as conn:
        c = conn.execute("SELECT COUNT(1) as c FROM employees;").fetchone()["c"]
        if c and int(c) > 0:
            return

        import time
        now = int(time.time())

        def nn(fn: str, ln: str) -> str:
            return f"{fn.strip()} {ln.strip()}".lower()

        rows = [
            (1, "Amelia", "Stone", "amelia@org1.example", "+65-1111", "Engineering", "Assistant Manager", "Singapore", "Active", "OrgOne", nn("Amelia","Stone"), now),
            (1, "Amanda", "Cerny", "amanda@org1.example", "+65-2222", "Engineering", "Assistant Manager", "Singapore", "Active", "OrgOne", nn("Amanda","Cerny"), now),
            (1, "Ana", "Test", "ana@org1.example", "+65-3333", None, None, None, "Not started", "OrgOne", nn("Ana","Test"), now),
            (1, "Arlani", "Sosaia", "arlani@org1.example", "+65-4444", None, None, "Somewhere", "Active", "OrgOne", nn("Arlani","Sosaia"), now),
            (1, "005Test", "005", "005@org1.example", "+65-5555", "asd", "Assistant Manager", "Singapore", "Active", "OrgOne", nn("005Test","005"), now),
            (1, "007Test", "007", "007@org1.example", "+65-6666", None, None, None, "Active", "OrgOne", nn("007Test","007"), now),

            (2, "Hieu", "Doan", "hieu@org2.example", "+84-9999", "Platform", "Backend Engineer", "Hanoi", "Active", "OrgTwo", nn("Hieu","Doan"), now),
            (2, "Rio", "Doan", "rio@org2.example", "+84-8888", "Platform", "Senior Backend Engineer", "Hanoi", "Active", "OrgTwo", nn("Rio","Doan"), now),
            (2, "Minh", "Ngoc", "minh@org2.example", "+84-7777", "HR", "Coordinator", "Hanoi", "Terminated", "OrgTwo", nn("Minh","Ngoc"), now),
        ]

        conn.executemany(
            """INSERT INTO employees(
                organization_id, first_name, last_name, contact_email, contact_phone,
                department, position, location, status, company, name_norm, created_at
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
            rows,
        )
        conn.commit()