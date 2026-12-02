# Derived from skill_agent (https://github.com/lfenghx/skill_agent)
# Copyright 2025 lfenghx
# Modified for Antom payment integration use cases
# Licensed under the Apache License, Version 2.0

from __future__ import annotations

import hashlib
import json
import time
import uuid
from typing import Any

from utils.skill_agent_constants import HISTORY_KEY_PREFIX, RESUME_KEY_PREFIX, SESSION_DIR_KEY_PREFIX
from utils.tools import _safe_get


def _get_session_storage_id(session: Any) -> str:
    """Use SDK-provided scope, never a shared fallback for unrelated callers.

    Dify 0.10.2 supplies conversation_id for chat and session_id for an
    invocation. Without either, a random scope is retained on this session only;
    cross-invocation history/resume is intentionally unavailable in that case.
    The v2 prefix also prevents reading legacy unscoped storage keys.
    """
    def identifier(name: str) -> str:
        value = _safe_get(session, name)
        return value.strip() if isinstance(value, str) else ""

    conversation_id = identifier("conversation_id")
    session_id = identifier("session_id")
    if conversation_id:
        kind, scope = "conversation", conversation_id
    elif session_id:
        kind, scope = "invocation", session_id
    else:
        kind = "ephemeral"
        scope = identifier("_antom_ephemeral_storage_id")
        if not scope:
            scope = uuid.uuid4().hex
            try:
                if isinstance(session, dict):
                    session["_antom_ephemeral_storage_id"] = scope
                else:
                    setattr(session, "_antom_ephemeral_storage_id", scope)
            except (AttributeError, TypeError):
                # An immutable/unknown session loses persistence rather than
                # sharing another caller's query, files, or resume state.
                pass
    namespace = [identifier("app_id"), identifier("endpoint_id"), kind, scope]
    digest = hashlib.sha256(json.dumps(namespace).encode("utf-8")).hexdigest()
    return "v2:" + digest


def _get_resume_storage_key(session: Any) -> str:
    return RESUME_KEY_PREFIX + _get_session_storage_id(session)


def _get_history_storage_key(session: Any) -> str:
    return HISTORY_KEY_PREFIX + _get_session_storage_id(session)


def _get_session_dir_storage_key(session: Any) -> str:
    return SESSION_DIR_KEY_PREFIX + _get_session_storage_id(session)


def _storage_get_text(storage: Any, key: str) -> str:
    try:
        val = storage.get(key)
        if not val:
            return ""
        if isinstance(val, bytes):
            return val.decode("utf-8", errors="ignore")
        if isinstance(val, str):
            return val
        return ""
    except Exception:
        return ""


def _storage_set_text(storage: Any, key: str, text: str) -> None:
    try:
        storage.set(key, (text or "").encode("utf-8"))
    except Exception:
        return


def _storage_get_json(storage: Any, key: str) -> dict[str, Any]:
    raw = _storage_get_text(storage, key).strip()
    if not raw:
        return {}
    try:
        val = json.loads(raw)
        return val if isinstance(val, dict) else {}
    except Exception:
        return {}


def _storage_set_json(storage: Any, key: str, value: dict[str, Any] | None) -> None:
    if not value:
        _storage_set_text(storage, key, "")
        return
    try:
        _storage_set_text(storage, key, json.dumps(value, ensure_ascii=False))
    except Exception:
        _storage_set_text(storage, key, "")
        return


def _append_history_turn(
    storage: Any,
    *,
    history_key: str,
    user_text: str,
    assistant_text: str,
    max_turns: int = 50,
) -> None:
    state = _storage_get_json(storage, history_key)
    turns = state.get("turns")
    if not isinstance(turns, list):
        turns = []
    turns.append(
        {
            "user": str(user_text or ""),
            "assistant": str(assistant_text or ""),
            "created_at": int(time.time()),
        }
    )
    if max_turns < 1:
        max_turns = 1
    if len(turns) > max_turns:
        turns = turns[-max_turns:]
    _storage_set_json(storage, history_key, {"turns": turns})
