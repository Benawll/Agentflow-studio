"""Health check use case."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class HealthStatus:
    """Service health representation."""

    status: str
    service: str
    version: str


def get_health_status() -> HealthStatus:
    """Return current application health metadata."""
    return HealthStatus(
        status="ok",
        service="agentflow-studio",
        version="0.1.0",
    )
