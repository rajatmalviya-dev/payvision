"""Operational metrics for the inference service."""

from prometheus_client import (
    CollectorRegistry,
    Counter,
    Histogram,
    generate_latest,
)


class ServiceMetrics:
    """Application-scoped operational metrics."""

    def __init__(self) -> None:
        self.registry = CollectorRegistry()

        self.requests = Counter(
            "payvision_http_requests_total",
            "Number of completed HTTP requests",
            ["route", "status"],
            registry=self.registry,
        )

        self.latency = Histogram(
            "payvision_http_request_duration_seconds",
            "HTTP request duration in seconds",
            ["route"],
            buckets=(
                0.1,
                0.25,
                0.5,
                1,
                2,
                5,
                10,
                20,
                40,
                60,
                120,
            ),
            registry=self.registry,
        )

    def record(
        self,
        *,
        route: str,
        status: int,
        duration: float,
    ) -> None:
        """Record a completed request."""

        self.requests.labels(
            route=route,
            status=str(status),
        ).inc()

        self.latency.labels(
            route=route,
        ).observe(duration)

    def render(self) -> bytes:
        """Export metrics in Prometheus format."""

        return generate_latest(self.registry)
