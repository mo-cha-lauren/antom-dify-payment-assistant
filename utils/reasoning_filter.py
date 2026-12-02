"""Separate provider reasoning markup from answer and tool protocol content."""

from __future__ import annotations

import json


_OPEN = "<think>"
_CLOSE = "</think>"
_MARKER = "<!--dify-deepseek-reasoning-->"
_INTERNAL_LABEL = "【Antom_Skill_Agent】"
_TOKENS = (_OPEN, _CLOSE, _MARKER, _INTERNAL_LABEL)
_MAX_TOKEN_LENGTH = max(map(len, _TOKENS))


class ReasoningStreamFilter:
    """Incrementally filter text without exposing a split markup prefix."""

    def __init__(self) -> None:
        self._pending = ""
        self._depth = 0

    def feed(self, text: str, *, final: bool = False) -> str:
        source = self._pending + str(text or "")
        self._pending = ""
        lowered = source.lower()
        output: list[str] = []
        index = 0
        while index < len(source):
            matched = next((token for token in _TOKENS if lowered.startswith(token.lower(), index)), None)
            if matched is not None:
                if matched == _OPEN:
                    self._depth += 1
                elif matched == _CLOSE:
                    self._depth = max(0, self._depth - 1)
                elif matched == _MARKER and self._depth == 0:
                    self._depth = 1
                index += len(matched)
                continue
            if len(source) - index < _MAX_TOKEN_LENGTH:
                remainder = lowered[index:]
                if any(token.lower().startswith(remainder) for token in _TOKENS):
                    if not final:
                        self._pending = source[index:]
                    elif not self._depth and remainder in {"<", "【"}:
                        output.append(source[index:])
                    break
            if not self._depth:
                output.append(source[index])
            index += 1
        return "".join(output)


def clean_model_text(text: str, *, final: bool = True, preserve_protocol: bool = False) -> str:
    """Remove reasoning, retaining incomplete markers until the next chunk.

    Dify can place DeepSeek reasoning markup in ordinary message content. The
    marker is an annotation inside a think block; outside a block it opens one.
    An unclosed block suppresses the remainder. Tool JSON is preserved verbatim
    when requested, so filtering presentation cannot mutate tool arguments.
    """
    if not preserve_protocol:
        return ReasoningStreamFilter().feed(text, final=final)
    source = str(text or "")
    lowered = source.lower()
    output: list[str] = []
    depth = 0
    index = 0
    decoder = json.JSONDecoder()
    while index < len(source):
        matched = next((token for token in _TOKENS if lowered.startswith(token.lower(), index)), None)
        if matched is not None:
            if matched == _OPEN:
                depth += 1
            elif matched == _CLOSE:
                depth = max(0, depth - 1)
            elif matched == _MARKER and depth == 0:
                depth = 1
            index += len(matched)
            continue

        # Never publish '<thi', a split provider marker, or an internal label
        # before knowing whether the following chunk completes it. At EOF a
        # partial marker is also discarded, rather than displaying internals.
        if len(source) - index < _MAX_TOKEN_LENGTH:
            remainder = lowered[index:]
            if any(token.lower().startswith(remainder) for token in _TOKENS):
                if final and not depth and remainder in {"<", "【"}:
                    output.append(source[index:])
                break

        if not depth and preserve_protocol and source[index] == "{":
            try:
                candidate, end = decoder.raw_decode(source, index)
            except ValueError:
                if not final:
                    break
            else:
                if isinstance(candidate, dict) and candidate.get("type") in {"tool", "final"}:
                    output.append(source[index:end])
                    index = end
                    continue
        if not depth:
            output.append(source[index])
        index += 1
    return "".join(output)


def clean_user_text(text: str) -> str:
    """Sanitize answer/history text, including content decoded from final JSON."""
    return clean_model_text(text).strip()
