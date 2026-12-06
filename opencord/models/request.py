"""Standardized OpenCode execution request models."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ModelRef:
    """A provider/model pair passed to OpenCode."""

    provider_id: str
    model_id: str

    def to_payload(self) -> dict[str, str]:
        """Return the OpenCode API payload form."""

        return {"providerID": self.provider_id, "id": self.model_id}


@dataclass(frozen=True)
class ExecutionRequest:
    """A prompt to execute inside an OpenCode session."""

    session_id: str
    text: str
    model: ModelRef | None = None
