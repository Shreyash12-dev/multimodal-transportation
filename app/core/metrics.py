"""(+) Prometheus metrics of this process, served by GET /metrics (app/api/routes_admin.py).

    travel_http_requests_total{method,route,status}        travel_http_request_duration_seconds{method,route}
    travel_plan_requests_total{status}                     travel_plan_node_duration_seconds{node}
    travel_plan_warnings_total{code}
    travel_model_calls_total{model,answered_by,outcome}    travel_model_call_duration_seconds{model}

Labels never carry a user, an id or a place: `route` is the route template ("/v1/bookings/{booking_id}"), and
anything that matched no route is "unmatched". The counters live in memory, so they start at zero with the
process; the API runs one worker process (deploy/docker-compose.prod.yml). model_call_log keeps the history
(GET /v1/models/status).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Final

from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Counter, Histogram, generate_latest

REGISTRY: Final = CollectorRegistry()
BUCKETS: Final = (0.01, 0.025, 0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 5.0, 10.0)

HTTP_REQUESTS: Final = Counter(
    "travel_http_requests_total", "HTTP requests answered", ("method", "route", "status"), registry=REGISTRY
)
HTTP_SECONDS: Final = Histogram(
    "travel_http_request_duration_seconds",
    "Time to send the whole HTTP response",
    ("method", "route"),
    buckets=BUCKETS,
    registry=REGISTRY,
)
PLANS: Final = Counter("travel_plan_requests_total", "Plans computed", ("status",), registry=REGISTRY)
NODE_SECONDS: Final = Histogram(
    "travel_plan_node_duration_seconds",
    "Time spent in an orchestrator node",
    ("node",),
    buckets=BUCKETS,
    registry=REGISTRY,
)
PLAN_WARNINGS: Final = Counter(
    "travel_plan_warnings_total", "Warning codes sent with plans", ("code",), registry=REGISTRY
)
MODEL_CALLS: Final = Counter(
    "travel_model_calls_total",
    "Model batch calls",
    ("model", "answered_by", "outcome"),
    registry=REGISTRY,
)
MODEL_SECONDS: Final = Histogram(
    "travel_model_call_duration_seconds",
    "Time of a model batch call",
    ("model",),
    buckets=BUCKETS,
    registry=REGISTRY,
)


def observe_http(method: str, route: str, status: int, seconds: float) -> None:
    HTTP_REQUESTS.labels(method, route, str(status)).inc()
    HTTP_SECONDS.labels(method, route).observe(seconds)


def observe_plan(status: str, timings_ms: Mapping[str, int], warnings: Sequence[str]) -> None:
    PLANS.labels(status).inc()
    for node, ms in timings_ms.items():
        NODE_SECONDS.labels(node).observe(ms / 1000)
    for code in warnings:
        PLAN_WARNINGS.labels(code.split(":", 1)[0]).inc()  # "routing_partial:car" counts as routing_partial


def observe_model(model: str, used_stub: bool, failed: bool, seconds: float) -> None:
    """answered_by stub = the local stub (flag on, or the fallback after an error: outcome says which)."""
    MODEL_CALLS.labels(model, "stub" if used_stub else "service", "error" if failed else "ok").inc()
    MODEL_SECONDS.labels(model).observe(seconds)


def render() -> tuple[bytes, str]:
    return generate_latest(REGISTRY), CONTENT_TYPE_LATEST
