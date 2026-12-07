"""Live activity card state model."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

ActivityStatus = Literal["running", "waiting", "done", "cancelled", "failed"]


@dataclass(frozen=True)
class PermissionChoice:
    """One selectable permission decision shown on a card."""

    decision: str
    label: str
    description: str


@dataclass(frozen=True)
class PermissionPrompt:
    """A pending OpenCode permission request rendered on a card."""

    request_id: str
    action: str
    resources: tuple[str, ...]
    message: str
    choices: tuple[PermissionChoice, ...] = field(default_factory=tuple)

    @property
    def summary(self) -> str:
        """Return a short one-line description of the request."""

        resource = ", ".join(self.resources[:2]) if self.resources else "-"
        return f"{self.action}: {resource}"


@dataclass(frozen=True)
class ActivityState:
    """Snapshot rendered into a live activity card."""

    key: str
    prompt: str
    status: ActivityStatus
    model: str
    effort: str
    elapsed_seconds: int
    logs: tuple[str, ...] = field(default_factory=tuple)
    permission: PermissionPrompt | None = None
    branch: str = ""

    @property
    def is_running(self) -> bool:
        """Return True while the operation is still active."""

        return self.status in ("running", "waiting")

    @property
    def title(self) -> str:
        """Return the card title for the current status."""

        labels = {
            "running": "Live Activity",
            "waiting": "Waiting for Your Confirmation",
            "done": "Activity Complete",
            "cancelled": "Activity Cancelled",
            "failed": "Activity Failed",
        }
        return labels[self.status]
