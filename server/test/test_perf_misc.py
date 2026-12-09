import importlib.util, logging, time
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from conftest import ROOT, FAKE, add_user


# ============================================================ auth cache (security trade-off is explicit and bounded)
def counting(auth):
    calls = {"n": 0}; real = auth.query_one
    def q(sql, params=None): calls["n"] += 1; return real(sql, params)
    auth.query_one = q; return calls

def test_auth_cache_skips_db_within_ttl_and_expires(auth, monkeypatch):
    monkeypatch.setenv("AUTH_CACHE_TTL_SECONDS", "0.3"); add_user(1, "student", 1); calls = counting(auth)
    for _ in range(5): auth.load_active_user(1)
    assert calls["n"] == 1
    time.sleep(0.35); auth.load_active_user(1); assert calls["n"] == 2

def test_auth_cache_ttl_zero_always_checks_db(auth):
    add_user(1, "student", 1); calls = counting(auth)
    for _ in range(3): auth.load_active_user(1)
    assert calls["n"] == 3

def test_role_change_and_disable_take_effect_within_ttl_or_on_invalidate(auth, monkeypatch):
    monkeypatch.setenv("AUTH_CACHE_TTL_SECONDS", "60"); add_user(1, "tnp_officer", 1)
    assert auth.load_active_user(1)["role"] == "tnp_officer"
    FAKE["users"][1]["role"] = "student"
    assert auth.load_active_user(1)["role"] == "tnp_officer"          # documented window
    auth.invalidate_user(1); assert auth.load_active_user(1)["role"] == "student"
    FAKE["users"][1]["status"] = "disabled"; auth.invalidate_user(1)
    with pytest.raises(Exception) as e: auth.load_active_user(1)
    assert e.value.status_code == 403

def test_disabled_users_are_never_cached_and_copies_are_returned(auth, monkeypatch):
    monkeypatch.setenv("AUTH_CACHE_TTL_SECONDS", "60"); add_user(2, "student", 1, status="disabled"); calls = counting(auth)
    for _ in range(2):
        with pytest.raises(Exception): auth.load_active_user(2)
    assert calls["n"] == 2
    add_user(3, "student", 1); u = auth.load_active_user(3); u["role"] = "main_admin"
    assert auth.load_active_user(3)["role"] == "student"                # caller mutation must not poison the cache


# ============================================================ monitoring middleware
def test_perf_middleware_headers_route_keys_and_no_secrets(auth, caplog):
    perf_spec = importlib.util.spec_from_file_location("perf_t", ROOT / "app/perf.py"); perf = importlib.util.module_from_spec(perf_spec); perf_spec.loader.exec_module(perf)
    perf.LOG_ALL_REQUESTS = True
    app = FastAPI(); app.middleware("http")(perf.perf_middleware)
    @app.get("/api/student/appeals/{aid}")
    def a(aid: int): return {"aid": aid}
    @app.get("/api/files/{name}")
    def f(name: str): return {"n": name}
    @app.get("/boom")
    def boom(): raise RuntimeError("x")
    c = TestClient(app, raise_server_exceptions=False)
    with caplog.at_level(logging.INFO, logger="campusproof.perf"):
        r = c.get("/api/student/appeals/42?t=SECRET-JWT&email=a@b.io"); c.get("/api/files/9f8e7d6c5b4a.pdf?t=SECRET-JWT"); assert c.get("/boom").status_code == 500
    assert "dur=" in r.headers["server-timing"] and r.headers["x-db-queries"] == "0"
    assert "SECRET-JWT" not in caplog.text and "a@b.io" not in caplog.text and "9f8e7d6c5b4a" not in caplog.text
    s = perf.summary()["routes"]
    assert "GET /api/student/appeals/{id}" in s and "GET /api/files/{name}" in s and s["GET /boom"]["errors5xx"] == 1


# ============================================================ token validity + account switching with the cache on
def test_expired_and_forged_tokens_rejected_even_with_cache(auth, monkeypatch):
    import jwt as pyjwt, datetime as dt
    monkeypatch.setenv("AUTH_CACHE_TTL_SECONDS", "60"); add_user(1, "student", 1)
    app = FastAPI()
    @app.get("/who")
    def who(u: dict = __import__("fastapi").Depends(auth.get_current_user)): return {"id": u["id"]}
    c = TestClient(app)
    good = auth.sign_token(FAKE["users"][1]); assert c.get("/who", headers={"Authorization": f"Bearer {good}"}).json() == {"id": 1}   # populates cache
    expired = pyjwt.encode({"id": 1, "exp": dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=5)}, auth.JWT_SECRET, algorithm="HS256")
    forged = pyjwt.encode({"id": 1, "exp": dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=1)}, "wrong-secret-" + "x" * 30, algorithm="HS256")
    for tok in (expired, forged, "garbage", ""):
        assert c.get("/who", headers={"Authorization": f"Bearer {tok}"}).status_code == 401           # cached user does NOT bypass token validation
    assert c.get("/who").status_code == 401

def test_switching_accounts_never_returns_the_previous_users_identity(auth, monkeypatch):
    monkeypatch.setenv("AUTH_CACHE_TTL_SECONDS", "60"); add_user(1, "student", 1); add_user(2, "tnp_officer", 2)
    app = FastAPI()
    @app.get("/who")
    def who(u: dict = __import__("fastapi").Depends(auth.get_current_user)): return {"id": u["id"], "role": u["role"], "college": u["collegeId"]}
    c = TestClient(app); H = lambda uid: {"Authorization": "Bearer " + auth.sign_token(FAKE["users"][uid])}   # noqa: E731
    for _ in range(3):                                                                  # logout/login/alternate repeatedly
        assert c.get("/who", headers=H(1)).json() == {"id": 1, "role": "student", "college": 1}
        assert c.get("/who", headers=H(2)).json() == {"id": 2, "role": "tnp_officer", "college": 2}