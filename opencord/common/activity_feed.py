"""Extract readable one-line activity from OpenCode session messages."""

from __future__ import annotations

from typing import Any

_LINE_LIMIT = 120


def _one_line(text: str) -> str:
    """Collapse whitespace and truncate text to one line."""

    cleaned = " ".join(text.split())
    if len(cleaned) > _LINE_LIMIT:
        return cleaned[: _LINE_LIMIT - 1] + "…"
    return cleaned


def _part_line(part: dict[str, Any]) -> str | None:
    """Return a display line for one assistant content part."""

    if not isinstance(part, dict):
        return None
    kind = str(part.get("type", ""))
    if kind == "tool-call" or kind == "tool":
        name = part.get("tool") or part.get("name") or "tool"
        title = part.get("title") or part.get("description") or ""
        state = part.get("state")
        status = ""
        if isinstance(state, dict):
            status = str(state.get("status", ""))
        label = _one_line(title) if title else _one_line(str(name))
        return f"🔧 {label}" + (f" [{status}]" if status else "")
    if kind == "reasoning":
        text = part.get("text") or ""
        return f"💭 {_one_line(str(text))}" if text else None
    if kind == "text":
        text = part.get("text") or ""
        return f"💬 {_one_line(str(text))}" if text else None
    return None


def extract_activity(messages: Any, limit: int = 5) -> list[str]:
    """Return the newest activity lines from a session message list.

    OpenCode returns messages newest-first. Each assistant message carries a
    ``content`` array whose parts describe thinking and tool calls.
    """

    if not isinstance(messages, list):
        return []
    found: list[str] = []
    for message in messages:
        if not isinstance(message, dict) or message.get("type") != "assistant":
            continue
        content = message.get("content")
        if not isinstance(content, list):
            continue
        for part in content:
            line = _part_line(part)
            if line:
                found.append(line)
        if len(found) >= limit:
            break
    return list(reversed(found))[:limit]
