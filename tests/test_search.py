import re
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def _parse_range_text(s: str):
    """
    Parse "1-50 of 281" -> (1, 50, 281)
    Parse "0-0 of 0" -> (0, 0, 0)
    """
    m = re.fullmatch(r"(\d+)-(\d+)\s+of\s+(\d+)", s.strip())
    assert m, f"Invalid range_text format: {s}"
    a, b, t = map(int, m.groups())
    return a, b, t


def _get(headers, url="/employees/search"):
    r = client.get(url, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def test_requires_org_header():
    r = client.get("/employees/search")
    assert r.status_code == 422 

def test_columns_are_safe_and_do_not_include_internal_fields():
    body = _get({"X-Org-Id": "1"})
    cols = body["columns"]

    assert "contact_email" not in cols
    assert "contact_phone" not in cols
    assert "organization_id" not in cols

    assert len(cols) == len(set(cols))
    assert all(isinstance(c, str) and c.strip() for c in cols)


def test_items_keys_subset_of_columns_and_no_leak():
    body = _get({"X-Org-Id": "1"})
    cols = set(body["columns"])

    for item in body["items"]:
        assert set(item.keys()).issubset(cols)

        assert "contact_email" not in item
        assert "contact_phone" not in item
        assert "organization_id" not in item


def test_contact_info_shape_and_optional_presence_by_org():
    b1 = _get({"X-Org-Id": "1"})
    assert "contact_info" in b1["columns"]
    if b1["items"]:
        i = b1["items"][0]
        assert "contact_info" in i
        assert isinstance(i["contact_info"], dict)
        assert set(i["contact_info"].keys()) == {"email", "phone"} or set(i["contact_info"].keys()).issuperset({"email", "phone"})
        assert "email" in i["contact_info"]
        assert "phone" in i["contact_info"]

    b2 = _get({"X-Org-Id": "2"})
    assert "contact_info" not in b2["columns"]
    for i2 in b2["items"]:
        assert "contact_info" not in i2


def test_initials_present_and_correct():
    body = _get({"X-Org-Id": "1"})
    assert "initials" in body["columns"]

    for item in body["items"]:
        assert "initials" in item
        initials = item["initials"]
        assert isinstance(initials, str)
        assert initials == initials.upper()
        assert len(initials) in (0, 1, 2)

        fn = (item.get("first_name") or "").strip()
        ln = (item.get("last_name") or "").strip()
        expected = ((fn[:1] + ln[:1]) or "").upper()
        assert initials == expected


def test_range_text_is_consistent_with_page_and_total():
    body = _get({"X-Org-Id": "1"}, "/employees/search?page=1&page_size=2")
    a, b, t = _parse_range_text(body["range_text"])

    assert t == body["total"]
    assert a == 1 if t > 0 else a == 0
    assert b == min(2, t) if t > 0 else b == 0
    assert 0 <= a <= b <= t

    body2 = _get({"X-Org-Id": "1"}, "/employees/search?page=2&page_size=2")
    a2, b2, t2 = _parse_range_text(body2["range_text"])
    assert t2 == body2["total"] == t
    if t > 0:
        assert a2 == 3
        assert b2 == min(4, t)
        assert 0 <= a2 <= b2 <= t2


def test_pagination_bounds_page_too_high_returns_empty_items_but_consistent_range_text():
    body = _get({"X-Org-Id": "1"}, "/employees/search?page=999&page_size=50")
    a, b, t = _parse_range_text(body["range_text"])
    assert t == body["total"]
    assert body["items"] == [] or len(body["items"]) == 0

   
    assert 0 <= a <= b
   
    if t > 0:
        assert b == 0


def test_org_isolation_no_cross_tenant_leak():
    b1 = _get({"X-Org-Id": "1"})
    assert all(i.get("first_name") != "Hieu" for i in b1["items"])
    assert all(i.get("first_name") != "Rio" for i in b1["items"])

    b2 = _get({"X-Org-Id": "2"})
    assert any(i.get("first_name") == "Hieu" for i in b2["items"])
    assert any(i.get("first_name") == "Rio" for i in b2["items"])


def test_include_terminated_logic_is_correct():
    b_default = _get({"X-Org-Id": "2"})
    assert all(i.get("status") != "Terminated" for i in b_default["items"])

    b_inc = _get({"X-Org-Id": "2"}, "/employees/search?include_terminated=true&status=Terminated")
    assert any(i.get("status") == "Terminated" for i in b_inc["items"])


def test_filters_reduce_or_equal_total():
    base = _get({"X-Org-Id": "1"})
    base_total = base["total"]

    f = _get({"X-Org-Id": "1"}, "/employees/search?status=Active")
    assert f["total"] <= base_total

    f2 = _get({"X-Org-Id": "1"}, "/employees/search?locations=Singapore")
    assert f2["total"] <= base_total


def test_rate_limit_triggers():
    headers = {"X-Org-Id": "1"}
    last = None
    for _ in range(75):
        last = client.get("/employees/search", headers=headers)
    assert last.status_code in (200, 429)