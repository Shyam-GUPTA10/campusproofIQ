"""Live system health for the Main Admin console.

Every component is checked by actually exercising it (a query, a ping, a worker round trip, measured traffic).
A component is never reported healthy because its configuration exists. Each run is stored in
health_snapshots so uptime history reflects what was measured, at the times it was measured.
"""
import json
import os
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .. import observability
from ..db import get_db_mode, is_postgres, pool_stats, query, query_all, query_one
from .integrations import DEGRADED, HEALTHY, STATUS_ORDER, UNAVAILABLE, UNKNOWN, redact

AUDIT_FAILURE_LOG = Path(__file__).resolve().parent.parent.parent / "audit_failures.log"


def _component(key, name, status, reason, latency_ms=None, **extra):
    return {"key": key, "name": name, "status": status, "reason": reason,
            "latencyMs": None if latency_ms is None else round(latency_ms, 1), **extra}


def check_database(expected_head=None):
    started = time.perf_counter()
    try:
        query("SELECT 1")
        latency = (time.perf_counter() - started) * 1000
    except Exception as err:
        return _component("database", "Database", UNAVAILABLE, redact(f"{type(err).__name__}: {err}"), engine=get_db_mode())
    pool = pool_stats()
    extra = {"engine": get_db_mode(), "pool": pool}
    if is_postgres():
        row = query_one("SELECT version_num FROM alembic_version LIMIT 1")
        extra["migration"] = (row or {}).get("version_num")
        if expected_head and extra["migration"] != expected_head:
            return _component("database", "Database", DEGRADED,
                              f"Schema is at migration {extra['migration']}, the code expects {expected_head}.", latency, **extra)
        if pool.get("inUse") is not None and pool.get("max") and pool["inUse"] >= pool["max"]:
            return _component("database", "Database", DEGRADED, "Every pooled connection is busy.", latency, **extra)
    else:
        return _component("database", "Database", DEGRADED,
                          "Running on the built-in in-memory SQLite database: data is lost on restart.", latency, **extra)
    if latency > 500:
        return _component("database", "Database", DEGRADED, f"Slow query round trip ({round(latency)} ms).", latency, **extra)
    return _component("database", "Database", HEALTHY, "Query round trip succeeded.", latency, **extra)


def check_redis():
    from ..redis_store import redis_client

    client = redis_client()
    production = (os.getenv("APP_ENV") or "").strip().lower() == "production"
    if client is None:
        if production:
            return _component("redis", "Redis cache", UNAVAILABLE, "REDIS_URL is not configured (required in production).")
        return _component("redis", "Redis cache", UNKNOWN, "Not configured (optional in development).")
    started = time.perf_counter()
    try:
        client.ping()
    except Exception as err:
        return _component("redis", "Redis cache", UNAVAILABLE, redact(f"{type(err).__name__}: {err}"))
    latency = (time.perf_counter() - started) * 1000
    status = DEGRADED if latency > 200 else HEALTHY
    return _component("redis", "Redis cache", status, "Ping succeeded." if status == HEALTHY else "Slow ping.", latency)


def check_worker():
    if not os.getenv("CELERY_BROKER_URL"):
        return _component("worker", "Background worker", UNKNOWN, "Queue not configured; GitHub analysis runs inside API requests.")
    started = time.perf_counter()
    try:
        from ..worker import queue

        replies = queue.control.ping(timeout=2.0) or []
    except Exception as err:
        return _component("worker", "Background worker", UNAVAILABLE, redact(f"{type(err).__name__}: {err}"))
    latency = (time.perf_counter() - started) * 1000
    if not replies:
        return _component("worker", "Background worker", UNAVAILABLE, "No worker answered a ping within 2 seconds.", latency)
    return _component("worker", "Background worker", HEALTHY, f"{len(replies)} worker(s) answered.", latency, workers=len(replies))


def check_api():
    window = observability.request_window(900)
    uptime = observability.process_uptime_seconds()
    extra = {"traffic": window, "processUptimeSeconds": uptime}
    if not window["requests"]:
        return _component("api", "API service", UNKNOWN, "No traffic recorded in the last 15 minutes.", **extra)
    rate, p95 = window["errorRatePct"] or 0, window["p95Ms"] or 0
    if rate >= 5:
        return _component("api", "API service", UNAVAILABLE if rate >= 25 else DEGRADED,
                          f"{rate}% of requests failed with a server error in the last 15 minutes.", p95, **extra)
    if p95 > 2000:
        return _component("api", "API service", DEGRADED, f"Slow responses: p95 {round(p95)} ms.", p95, **extra)
    return _component("api", "API service", HEALTHY, f"{window['requests']} requests, {rate}% server errors.", p95, **extra)


def check_audit_writer():
    if not AUDIT_FAILURE_LOG.exists():
        return _component("audit", "Audit writer", HEALTHY, "No failed audit writes recorded.")
    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
    recent = 0
    try:
        for line in AUDIT_FAILURE_LOG.read_text(encoding="utf-8").splitlines()[-500:]:
            try:
                at = datetime.fromisoformat(json.loads(line)["at"])
            except Exception:
                continue
            if at >= cutoff:
                recent += 1
    except OSError:
        return _component("audit", "Audit writer", UNKNOWN, "The audit failure log could not be read.")
    if recent:
        return _component("audit", "Audit writer", DEGRADED, f"{recent} audit write(s) failed in the last 24 hours.")
    return _component("audit", "Audit writer", HEALTHY, "No failed audit writes in the last 24 hours.")


def overall_status(components):
    known = [c["status"] for c in components if c["status"] != UNKNOWN]
    if not known:
        return UNKNOWN
    return max(known, key=lambda s: STATUS_ORDER[s])


# The dashboard refreshes itself, so several open tabs could call run_checks every few seconds. The checks always
# run live, but at most one result per SNAPSHOT_MIN_SECONDS is stored for the availability history.
SNAPSHOT_MIN_SECONDS = 60
_snapshot_lock = threading.Lock()
_last_snapshot_at = 0.0


def _snapshot_due():
    global _last_snapshot_at
    with _snapshot_lock:
        now = time.monotonic()
        if _last_snapshot_at and now - _last_snapshot_at < SNAPSHOT_MIN_SECONDS:
            return False
        _last_snapshot_at = now
        return True


def run_checks(expected_head=None, record=True):
    components = [check_api(), check_database(expected_head), check_redis(), check_worker(), check_audit_writer()]
    overall = overall_status(components)
    checked_at = datetime.now(timezone.utc).isoformat()
    if record and _snapshot_due():
        compact = {c["key"]: {"status": c["status"], "latencyMs": c["latencyMs"]} for c in components}
        try:
            query("INSERT INTO health_snapshots (overall, components_json) VALUES ($1, $2)", [overall, json.dumps(compact)])
        except Exception:
            pass                                        # the database check above already reports the failure
    return {"overall": overall, "checkedAt": checked_at, "components": components,
            "recentErrors": observability.recent_errors(50)}


def history(hours=168, limit=500):
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M:%S")
    rows = query_all("SELECT overall, components_json, created_at FROM health_snapshots WHERE created_at >= $1 ORDER BY id DESC LIMIT $2",
                     [cutoff, limit])
    snapshots, per_component = [], {}
    for r in rows:
        comps = json.loads(r["components_json"] or "{}")
        snapshots.append({"at": str(r["created_at"]), "overall": r["overall"], "components": comps})
        for key, value in comps.items():
            if value.get("status") == UNKNOWN:
                continue
            counts = per_component.setdefault(key, {"checks": 0, "up": 0})
            counts["checks"] += 1
            counts["up"] += 1 if value.get("status") in (HEALTHY, DEGRADED) else 0
    availability = {k: {**v, "availabilityPct": round(v["up"] * 100 / v["checks"], 2)} for k, v in per_component.items()}
    return {"windowHours": hours, "snapshots": snapshots, "availability": availability,
            "note": "Availability is the share of recorded checks in which the component answered. Checks run when an administrator "
                    "opens the health page or when HEALTH_SNAPSHOT_SECONDS schedules them."}
