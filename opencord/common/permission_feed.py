"""Parse pending OpenCode permission requests for activity cards."""

from __future__ import annotations

from typing import Any

from opencord.models.activity import PermissionChoice, PermissionPrompt

_DECISIONS = (
    PermissionChoice("once", "Allow once", "Approve this action only."),
    PermissionChoice("always", "Always allow", "Approve and save this pattern."),
    PermissionChoice("reject", "Reject", "Deny this action."),
)


def _first(data: Any) -> list[dict[str, Any]]:
    """Normalize both array and wrapped permission-list responses."""

    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    if isinstance(data, dict):
        for key in ("data", "requests", "items"):
            value = data.get(key)
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]
    return []


def parse_permission(data: Any) -> PermissionPrompt | None:
    """Return the first pending permission request, if any."""

    requests = _first(data)
    if not requests:
        return None
    request = requests[0]
    request_id = str(request.get("id") or "")
    if not request_id:
        return None
    resources = request.get("resources")
    if not isinstance(resources, list):
        resources = []
    return PermissionPrompt(
        request_id=request_id,
        action=str(request.get("action") or "permission"),
        resources=tuple(str(item) for item in resources),
        message=str(request.get("message") or ""),
        choices=_DECISIONS,
    )
