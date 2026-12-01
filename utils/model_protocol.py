"""Keep native tool exchanges intact when reducing a model's context."""

from __future__ import annotations

from typing import Any


def _field(value: Any, name: str) -> Any:
    return value.get(name) if isinstance(value, dict) else getattr(value, name, None)


def _role(message: Any) -> str:
    role = _field(message, "role")
    return str(getattr(role, "value", role))


def compact_prompt_messages(
    messages: list[Any], *, limit: int, pinned: tuple[Any, ...]
) -> list[Any]:
    """Keep a recent suffix of complete exchanges, plus task/system context.

    An assistant's native calls and all following tool results are atomic. Any
    generated retry instructions that follow those results stay with the same
    exchange. The most recent group is kept even if it exceeds the soft limit.
    """
    if len(messages) <= limit:
        return messages
    pinned_ids = {id(message) for message in pinned}
    groups: list[list[Any]] = []
    index = 0
    while index < len(messages):
        message = messages[index]
        group = [message]
        index += 1
        if _role(message) == "assistant" and _field(message, "tool_calls"):
            while index < len(messages) and _role(messages[index]) in {"tool", "user"}:
                group.append(messages[index])
                index += 1
        groups.append(group)

    selected = [group for group in groups if any(id(m) in pinned_ids for m in group)]
    selected_ids = {id(m) for group in selected for m in group}
    remaining = max(0, limit - len(selected_ids))
    kept_recent = False
    for group in reversed(groups):
        if any(id(m) in selected_ids for m in group):
            continue
        if len(group) > remaining and kept_recent:
            break
        selected_ids.update(id(m) for m in group)
        remaining -= len(group)
        kept_recent = True
    return [message for message in messages if id(message) in selected_ids]
