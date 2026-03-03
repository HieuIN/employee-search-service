Employee Search Directory Service (FastAPI)

This project implements the Search API for a multi-tenant HR employee directory.

Scope:
- Search API only (no CRUD)
- Multi-tenant isolation via X-Org-Id header
- Dynamic output columns per organization
- Designed for large datasets (millions of rows)
- Custom rate limiting (no external library)
- Containerized
- OpenAPI documentation
- Unit tests included

--------------------------------------------------

Run Locally

1. Create virtual environment
   python -m venv .venv

2. Activate
   Windows: .venv\Scripts\activate
   macOS/Linux: source .venv/bin/activate

3. Install dependencies
   pip install -r requirements.txt

4. Start server
   uvicorn app.main:app --reload

Open:
- UI: http://127.0.0.1:8000/
- Docs: http://127.0.0.1:8000/docs

--------------------------------------------------

Run with Docker

1. Build image
   docker build -t employee-search .

2. Run container
   docker run --rm -p 8000:8000 employee-search

--------------------------------------------------

API Notes

Header required:
X-Org-Id: <organization_id>

Main endpoint:
GET /employees/search

Features:
- Prefix search on normalized name column
- Cursor (keyset) pagination for deep pages
- Offset pagination for UI
- Optional total count (can be disabled for performance)
- Indexed filtering fields
- Strict tenant isolation

--------------------------------------------------

Performance Design

- All queries scoped by organization_id (sharding-ready)
- Composite index for sorting and keyset pagination
- Prefix search (index-friendly)
- Lightweight in-memory TTL caching for counts
- Stateless and horizontally scalable

--------------------------------------------------

Tests

pytest -q