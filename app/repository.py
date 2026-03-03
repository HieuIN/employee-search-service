from __future__ import annotations

import base64
import json
import sqlite3
from typing import Any, Optional, Sequence, Tuple

VALID_STATUS = {"Active", "Not started", "Terminated"}
SORT_FIELDS = ("last_name", "first_name", "id")


def _b64url_encode(obj: dict) -> str:
    raw = json.dumps(obj, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64url_decode(s: str) -> dict:
    pad = "=" * ((4 - len(s) % 4) % 4)
    raw = base64.urlsafe_b64decode((s + pad).encode("ascii"))
    return json.loads(raw.decode("utf-8"))


def build_where(
    organization_id: int,
    q: Optional[str],
    statuses: Optional[Sequence[str]],
    locations: Optional[Sequence[str]],
    companies: Optional[Sequence[str]],
    departments: Optional[Sequence[str]],
    positions: Optional[Sequence[str]],
    include_terminated: bool,
    use_prefix_search: bool = True,
) -> Tuple[str, list[Any]]:
    clauses = ["organization_id = ?"]
    params: list[Any] = [organization_id]

    if q:
        qn = q.strip().lower()
        if use_prefix_search:
            clauses.append("name_norm LIKE ?")
            params.append(f"{qn}%")
        else:
            clauses.append("name_norm LIKE ?")
            params.append(f"%{qn}%")

    if statuses:
        st = [s for s in statuses if s in VALID_STATUS]
        if st:
            placeholders = ",".join(["?"] * len(st))
            clauses.append(f"status IN ({placeholders})")
            params.extend(st)

    if not include_terminated:
        clauses.append("status != ?")
        params.append("Terminated")

    def add_in(field: str, values: Optional[Sequence[str]]):
        if values:
            vv = [v for v in values if v is not None and str(v).strip() != ""]
            if vv:
                placeholders = ",".join(["?"] * len(vv))
                clauses.append(f"{field} IN ({placeholders})")
                params.extend(vv)

    add_in("location", locations)
    add_in("company", companies)
    add_in("department", departments)
    add_in("position", positions)

    return " AND ".join(clauses), params


def search_employees(
    conn: sqlite3.Connection,
    organization_id: int,
    q: Optional[str],
    statuses: Optional[Sequence[str]],
    locations: Optional[Sequence[str]],
    companies: Optional[Sequence[str]],
    departments: Optional[Sequence[str]],
    positions: Optional[Sequence[str]],
    include_terminated: bool,
    page: int,
    page_size: int,
    cursor: Optional[str],
    direction: str,
    use_prefix_search: bool = True,
):
    """
    Performance:
    - If cursor is provided -> keyset pagination (fast for deep paging)
    - Else fallback to OFFSET/LIMIT (UI page numbers)
    """
    page = max(1, int(page))
    page_size = min(100, max(1, int(page_size)))

    where_sql, params = build_where(
        organization_id=organization_id,
        q=q,
        statuses=statuses,
        locations=locations,
        companies=companies,
        departments=departments,
        positions=positions,
        include_terminated=include_terminated,
        use_prefix_search=use_prefix_search,
    )

    order_asc = "ORDER BY last_name ASC, first_name ASC, id ASC"
    order_desc = "ORDER BY last_name DESC, first_name DESC, id DESC"
    want_prev = (direction or "next").lower() == "prev"

    if cursor:
        cur = _b64url_decode(cursor)
        ln = cur.get("ln")
        fn = cur.get("fn")
        _id = cur.get("id")

       
        if want_prev:
            where_sql2 = f"{where_sql} AND (last_name, first_name, id) < (?, ?, ?)"
            params2 = [*params, ln, fn, _id]
            order_sql = order_desc
        else:
            where_sql2 = f"{where_sql} AND (last_name, first_name, id) > (?, ?, ?)"
            params2 = [*params, ln, fn, _id]
            order_sql = order_asc

        rows = conn.execute(
            f"""SELECT
                id, first_name, last_name, contact_email, contact_phone,
                department, position, location, status, company
            FROM employees
            WHERE {where_sql2}
            {order_sql}
            LIMIT ?;""",
            [*params2, page_size + 1], 
        ).fetchall()

        has_more = len(rows) > page_size
        rows = rows[:page_size]

        if want_prev:
            rows = list(reversed(rows))

        next_cursor = None
        prev_cursor = None

        if rows:
            first = rows[0]
            last = rows[-1]
            prev_cursor = _b64url_encode({"ln": first["last_name"], "fn": first["first_name"], "id": first["id"]})
            next_cursor = _b64url_encode({"ln": last["last_name"], "fn": last["first_name"], "id": last["id"]})

        return {
            "rows": rows,
            "has_more": has_more,
            "next_cursor": next_cursor,
            "prev_cursor": prev_cursor,
            "mode": "cursor",
        }

    offset = (page - 1) * page_size
    rows = conn.execute(
        f"""SELECT
            id, first_name, last_name, contact_email, contact_phone,
            department, position, location, status, company
        FROM employees
        WHERE {where_sql}
        {order_asc}
        LIMIT ? OFFSET ?;""",
        [*params, page_size, offset],
    ).fetchall()

    return {
        "rows": rows,
        "has_more": len(rows) == page_size,
        "next_cursor": None,
        "prev_cursor": None,
        "mode": "offset",
    }


def count_employees(
    conn: sqlite3.Connection,
    organization_id: int,
    q: Optional[str],
    statuses: Optional[Sequence[str]],
    locations: Optional[Sequence[str]],
    companies: Optional[Sequence[str]],
    departments: Optional[Sequence[str]],
    positions: Optional[Sequence[str]],
    include_terminated: bool,
    use_prefix_search: bool = True,
) -> int:
    where_sql, params = build_where(
        organization_id=organization_id,
        q=q,
        statuses=statuses,
        locations=locations,
        companies=companies,
        departments=departments,
        positions=positions,
        include_terminated=include_terminated,
        use_prefix_search=use_prefix_search,
    )
    row = conn.execute(f"SELECT COUNT(1) AS c FROM employees WHERE {where_sql};", params).fetchone()
    return int(row["c"]) if row else 0


def _distinct(conn: sqlite3.Connection, org_id: int, field: str, include_terminated: bool):
    if field not in {"location", "company", "department", "position"}:
        return []

    params: list[Any] = [org_id]
    where = "organization_id = ?"
    if not include_terminated:
        where += " AND status != ?"
        params.append("Terminated")

    rows = conn.execute(
        f"SELECT DISTINCT {field} AS v FROM employees WHERE {where} AND {field} IS NOT NULL AND TRIM({field}) != '' ORDER BY v ASC;",
        params,
    ).fetchall()
    return [r["v"] for r in rows]


def get_filter_options(conn: sqlite3.Connection, organization_id: int, include_terminated: bool):
    return {
        "locations": _distinct(conn, organization_id, "location", include_terminated),
        "companies": _distinct(conn, organization_id, "company", include_terminated),
        "departments": _distinct(conn, organization_id, "department", include_terminated),
        "positions": _distinct(conn, organization_id, "position", include_terminated),
        "statuses": ["Active", "Not started", "Terminated"],
    }