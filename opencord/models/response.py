"""Standardized execution result models."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ExecutionResult:
    """Raw result returned by the OpenCode CLI adapter."""

    success: bool
    returncode: int = 0
    stdout: str = ""
    stderr: str = ""
    data: Any = None
    error: str = ""
    duration_ms: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ExecutionResponse:
    """Service-level response ready for Discord formatting."""

    session_id: str
    text: str
    failed: bool = False
    model_used: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    cost: float = 0.0
