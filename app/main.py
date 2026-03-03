from __future__ import annotations

import os
import threading
import time
from typing import List, Optional, Tuple

from fastapi import FastAPI, Query, Header, Request
from fastapi.responses import JSONResponse, FileResponse

from .config import ORG_COLUMN_CONFIG, DEFAULT_COLUMNS, ALLOWED_COLUMNS
from .db import init_db, seed_if_empty, conn_ctx
from .repository import search_employees, get_filter_options, count_employees
from .rate_limiter import TokenBucketRateLimiter

app = FastAPI(
    title="Employee Search Directory Service",
    version="2.0.0",
    description="Search API optimized for large datasets (keyset pagination + prefix search + caching).",
)

limiter = TokenBucketRateLimiter(capacity=60, refill_per_sec=60 / 60.0, idle_ttl_sec=10 * 60)

UI_DIR = os.path.join(os.path.dirname(__file__), "..", "ui")
UI_DIR = os.path.abspath(UI_DIR)

_cache_lock = threading.Lock()
_cache: dict[str, Tuple[float, object]] = {}  # key -> (expires_at, value)

def cache_get(key: str):
    now = time.time()
    with _cache_lock:
        item = _cache.get(key)
        if not item:
            return None
        exp, val = item
        if exp < now:
            _cache.pop(key, None)
            return None
        return val

def cache_set(key: str, val: object, ttl_sec: int):
    with _cache_lock:
        _cache[key] = (time.time() + ttl_sec, val)

def cache_cleanup():
    now = time.time()
    with _cache_lock:
        dead = [k for k, (exp, _) in _cache.items() if exp < now]
        for k in dead:
            _cache.pop(k, None)

def _cleanup_loop():
    while True:
        time.sleep(30)
        limiter.cleanup()
        cache_cleanup()

threading.Thread(target=_cleanup_loop, daemon=True).start()


@app.on_event("startup")
def startup() -> None:
    init_db()
    seed_if_empty()


@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    client_ip = request.client.host if request.client else "unknown"
    org = request.headers.get("x-org-id", "unknown")
    key = f"{client_ip}:{org}"
    if not limiter.allow(key):
        return JSONResponse(status_code=429, content={"detail": "Rate limit exceeded"})
    return await call_next(request)


def _columns_for_org(org_id: int) -> List[str]:
    cols = ORG_COLUMN_CONFIG.get(org_id, DEFAULT_COLUMNS)
    cols = [c for c in cols if c in ALLOWED_COLUMNS and c != "organization_id"]
    return cols


def _compute_initials(first_name: Optional[str], last_name: Optional[str]) -> str:
    f = (first_name or "").strip()
    l = (last_name or "").strip()
    return ((f[:1] + l[:1]) or "").upper()


@app.get("/")
def ui_index():
    return FileResponse(os.path.join(UI_DIR, "index.html"))

@app.get("/static/{path:path}")
def ui_static(path: str):
    full = os.path.abspath(os.path.join(UI_DIR, path))
    if not full.startswith(UI_DIR):
        return JSONResponse(status_code=400, content={"detail": "invalid path"})
    if not os.path.exists(full):
        return JSONResponse(status_code=404, content={"detail": "not found"})
    return FileResponse(full)



@app.get("/employees/filters", response_model=dict)
def employees_filters(
    x_org_id: int = Header(..., alias="X-Org-Id"),
    include_terminated: bool = Query(False),
):
    org_id = int(x_org_id)
    ck = f"filters:{org_id}:{int(include_terminated)}"
    cached = cache_get(ck)
    if cached is not None:
        return cached

    with conn_ctx() as conn:
        data = get_filter_options(conn, org_id, include_terminated)

    cache_set(ck, data, ttl_sec=60)
    return data


@app.get("/employees/search", response_model=dict)
def employees_search(
    request: Request,
    x_org_id: int = Header(..., alias="X-Org-Id"),
    q: Optional[str] = Query(None),
    status: Optional[List[str]] = Query(None),
    locations: Optional[List[str]] = Query(None),
    companies: Optional[List[str]] = Query(None),
    departments: Optional[List[str]] = Query(None),
    positions: Optional[List[str]] = Query(None),
    include_terminated: bool = Query(False),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    cursor: Optional[str] = Query(None, description="Opaque cursor token for keyset pagination"),
    direction: str = Query("next", pattern="^(next|prev)$"),
    include_total: bool = Query(True, description="If false, skip COUNT(*) to reduce load"),
):
    org_id = int(x_org_id)
    cols = _columns_for_org(org_id)

    use_prefix_search = True

    with conn_ctx() as conn:
        result = search_employees(
            conn=conn,
            organization_id=org_id,
            q=q,
            statuses=status,
            locations=locations,
            companies=companies,
            departments=departments,
            positions=positions,
            include_terminated=include_terminated,
            page=page,
            page_size=page_size,
            cursor=cursor,
            direction=direction,
            use_prefix_search=use_prefix_search,
        )

        total = None
        if include_total:
            sig = (
                org_id, q or "", tuple(status or ()), tuple(locations or ()), tuple(companies or ()),
                tuple(departments or ()), tuple(positions or ()), include_terminated, use_prefix_search
            )
            ck = f"count:{hash(sig)}"
            cached_total = cache_get(ck)
            if cached_total is None:
                total = count_employees(
                    conn=conn,
                    organization_id=org_id,
                    q=q,
                    statuses=status,
                    locations=locations,
                    companies=companies,
                    departments=departments,
                    positions=positions,
                    include_terminated=include_terminated,
                    use_prefix_search=use_prefix_search,
                )
                cache_set(ck, total, ttl_sec=10)
            else:
                total = int(cached_total)

    rows = result["rows"]

    if include_total and result["mode"] == "offset" and total is not None:
        start_index = (page - 1) * page_size + 1 if total > 0 else 0
        end_index = min((page - 1) * page_size + len(rows), total) if total > 0 else 0
        range_text = f"{start_index}-{end_index} of {total}" if total > 0 else "0-0 of 0"
    else:
        range_text = None

    items = []
    for r in rows:
        initials = _compute_initials(r["first_name"], r["last_name"])

        formatted = {}
        for c in cols:
            if c == "contact_info":
                formatted["contact_info"] = {"email": r["contact_email"], "phone": r["contact_phone"]}
            elif c == "initials":
                formatted["initials"] = initials
            elif c in r.keys():
                formatted[c] = r[c]
        items.append(formatted)

    resp = {
        "items": items,
        "columns": cols,
        "mode": result["mode"],                
        "has_more": result["has_more"],
        "next_cursor": result["next_cursor"],
        "prev_cursor": result["prev_cursor"],
        "page": page,
        "page_size": page_size,
    }

    if include_total:
        resp["total"] = total if total is not None else 0
    if range_text is not None:
        resp["range_text"] = range_text

    return resp


@app.get("/healthz")
def healthz():
    return {"status": "ok"}