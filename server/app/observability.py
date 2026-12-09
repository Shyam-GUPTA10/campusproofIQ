import json
import logging
import threading
import time
from collections import deque
from datetime import datetime, timezone
from uuid import uuid4

from prometheus_client import CollectorRegistry, Counter, Histogram

registry = CollectorRegistry()

REQUESTS = Counter("campusproof_http_requests_total", "HTTP requests", ["method", "route", "status"], registry=registry)
LATENCY = Histogram("campusproof_http_duration_seconds", "HTTP request duration", ["method", "route"], registry=registry)
log = logging.getLogger("campusproof.http")

# In-process request history for the Main Admin health view. Route templates, status codes and timings only:
# never query strings, bodies, headers, user ids or exception messages (which can contain data).
PROCESS_STARTED_AT = datetime.now(timezone.utc)
_history_lock = threading.Lock()
_recent_requests = deque(maxlen=5000)      # (epoch_s, route, status, duration_ms)
_recent_errors = deque(maxlen=200)         # dicts: 5xx responses and unhandled exceptions
_recent_denials = deque(maxlen=500)        # dicts: 401/403 responses (failed auth, cross-tenant or role denials)


def _remember(route, method, status, duration_ms, request_id, exception_type):
    now = time.time()
    with _history_lock:
        _recent_requests.append((now, route, status, duration_ms))
        if status >= 500:
            _recent_errors.append({"at": datetime.fromtimestamp(now, timezone.utc).isoformat(), "requestId": request_id,
                                   "method": method, "route": route, "status": status, "durationMs": duration_ms,
                                   "exceptionType": exception_type})
        elif status in (401, 403):
            _recent_denials.append({"at": datetime.fromtimestamp(now, timezone.utc).isoformat(), "method": method,
                                    "route": route, "status": status})


def _percentile(sorted_values, fraction):
    if not sorted_values:
        return None
    return round(sorted_values[min(len(sorted_values) - 1, int(len(sorted_values) * fraction))], 1)


def request_window(seconds: int = 900) -> dict:
    """Traffic, error rate and latency for this API process over the last `seconds`."""
    cutoff = time.time() - seconds
    with _history_lock:
        rows = [r for r in _recent_requests if r[0] >= cutoff]
    durations = sorted(r[3] for r in rows)
    errors = sum(1 for r in rows if r[2] >= 500)
    return {
        "windowSeconds": seconds,
        "requests": len(rows),
        "errors5xx": errors,
        "errorRatePct": round(errors * 100 / len(rows), 2) if rows else None,
        "p50Ms": _percentile(durations, 0.5),
        "p95Ms": _percentile(durations, 0.95),
    }


def recent_errors(limit: int = 50) -> list:
    with _history_lock:
        return list(_recent_errors)[-limit:][::-1]


def recent_denials(limit: int = 100) -> list:
    with _history_lock:
        return list(_recent_denials)[-limit:][::-1]


def process_uptime_seconds() -> int:
    return int((datetime.now(timezone.utc) - PROCESS_STARTED_AT).total_seconds())


class JsonFormatter(logging.Formatter):
    def format(self, record):
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "severity": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            **getattr(record, "fields", {}),
        }
        if record.exc_info:
            payload["exception_type"] = record.exc_info[0].__name__
        return json.dumps(payload)


def configure_logging():
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)
    # httpx logs every request URL (query string included) at INFO. Outbound provider calls must never put URLs or
    # tokens in the logs; failures are recorded, redacted, as integration events instead.
    for noisy in ("httpx", "httpcore"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


async def observe_request(request, call_next):
    request_id = str(uuid4())
    started = time.perf_counter()
    status = 500
    exception_type = None
    try:
        response = await call_next(request)
        status = response.status_code
        response.headers["X-Request-ID"] = request_id
        return response
    except Exception as error:
        exception_type = type(error).__name__
        raise
    finally:
        # Newer FastAPI releases store prefixes in the effective route context.
        context = request.scope.get("fastapi", {}).get("effective_route_context")
        route = getattr(context or request.scope.get("route"), "path", "unmatched")
        if route not in ("/metrics", "/api/health", "/api/ready"):
            method = request.method if request.method in {"GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"} else "OTHER"
            duration = time.perf_counter() - started
            _remember(route, method, status, round(duration * 1000, 2), request_id, exception_type)
            REQUESTS.labels(method, route, status).inc()
            LATENCY.labels(method, route).observe(duration)
            log.info("HTTP request", extra={"fields": {
                "request_id": request_id, "method": method, "route": route,
                "status": status, "duration_ms": round(duration * 1000, 2),
            }})
