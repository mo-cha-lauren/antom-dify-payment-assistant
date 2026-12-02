# Derived from skill_agent (https://github.com/lfenghx/skill_agent)
# Copyright 2025 lfenghx
# Modified for Antom payment integration use cases
# Licensed under the Apache License, Version 2.0

import re
import json
import os
import tempfile
import time
import uuid
import base64
import hashlib
from collections.abc import Generator
from typing import Any

from utils.tools import (
    _build_prompt_message_tools,
    _extract_first_json_object,
    _guess_mime_type,
    _is_allow_reply,
    _is_deny_reply,
    _list_dir,
    _parse_tool_call,
    _safe_get,
    _safe_join,
    _shorten_text,
    _split_message_content,
)

from utils.antom_prompt import build_system_prompt
from utils.model_protocol import compact_prompt_messages
from utils.reasoning_filter import ReasoningStreamFilter, clean_model_text, clean_user_text
from utils.skill_agent_constants import HISTORY_TRANSCRIPT_MAX_CHARS
from utils.skill_agent_debug import _dbg, _model_brief
from utils.skill_agent_exec import _detect_skills_root
from utils.skill_agent_runtime import _AgentRuntime
from utils.skill_agent_schemas import TOOL_SCHEMAS, _tool_call_retry_prompt, _validate_tool_arguments
from utils.skill_agent_storage import (
    _append_history_turn,
    _get_history_storage_key,
    _get_resume_storage_key,
    _get_session_dir_storage_key,
    _storage_get_json,
    _storage_get_text,
    _storage_set_json,
    _storage_set_text,
)

from dify_plugin import Tool
from dify_plugin.entities.model.message import (
    AssistantPromptMessage,
    PromptMessageTool,
    SystemPromptMessage,
    ToolPromptMessage,
    UserPromptMessage,
)
from dify_plugin.entities.tool import ToolInvokeMessage


class AntomPaymentAssistantTool(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage]:
        model = tool_parameters.get("model")
        query = tool_parameters.get("query")
        max_steps = int(tool_parameters.get("max_steps") or 8)
        memory_turns = int(tool_parameters.get("memory_turns") or 10)
        history_turns = int(tool_parameters.get("history_turns") or 0)
        system_prompt = str(tool_parameters.get("system_prompt") or "").strip()
        skills_root = _detect_skills_root(tool_parameters.get("skills_root"))

        # Optional merchant-provided context; the skill selects the applicable
        # environment and region rather than assuming a universal API gateway.
        client_id = tool_parameters.get("client_id") or ""
        antom_public_key = tool_parameters.get("antom_public_key") or ""
        gateway_url = tool_parameters.get("gateway_url") or ""

        if not query or not isinstance(query, str):
            yield self.create_text_message("❌ Missing query parameter.\n")
            return
        user_input = str(query)

        storage = self.session.storage
        resume_key = _get_resume_storage_key(self.session)
        history_key = _get_history_storage_key(self.session)
        session_dir_key = _get_session_dir_storage_key(self.session)
        resume_state = _storage_get_json(storage, resume_key)
        resume_pending = bool(resume_state.get("pending"))
        is_resuming = False

        plugin_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        temp_root = os.path.join(os.sep, "tmp", "dify-skill-temp")
        os.makedirs(temp_root, exist_ok=True)
        persisted_session_dir = _storage_get_text(storage, session_dir_key).strip()
        if persisted_session_dir and os.path.isdir(persisted_session_dir):
            session_dir = persisted_session_dir
        else:
            session_dir = ""
        resume_context = ""

        if resume_pending and _is_deny_reply(user_input):
            _storage_set_json(storage, resume_key, None)
            yield self.create_text_message("🤝 Request declined. No script will be created to resume this run.\n")
            return
        if resume_pending and _is_allow_reply(user_input):
            candidate = str(resume_state.get("session_dir") or "").strip()
            if candidate:
                session_dir = candidate
                os.makedirs(session_dir, exist_ok=True)
                _storage_set_text(storage, session_dir_key, session_dir)
                original_query_for_resume = str(resume_state.get("original_query") or "").strip()
                if original_query_for_resume:
                    query = original_query_for_resume
                is_resuming = True
                _storage_set_json(storage, resume_key, None)
                resume_context = (
                        "\n\n[Resume authorization]\n"
                        + "The user has authorized creating scripts in this temporary session directory, installing dependencies if needed, and resuming the unfinished generation.\n"
                        + "Continue from the existing intermediate files in this session directory and prepare the final deliverables.\n"
                )
        if not session_dir:
            session_dir = tempfile.mkdtemp(prefix="dify-skill-", dir=temp_root)
        _storage_set_text(storage, session_dir_key, session_dir)
        # The host owns temporary-file retention. A shared directory cleanup
        # here could remove files belonging to another concurrent invocation.

        runtime = _AgentRuntime(
            skills_root=skills_root,
            session_dir=session_dir,
            max_steps=max_steps,
            memory_turns=memory_turns,
        )

        history_messages: list[Any] = []
        if history_turns > 0:
            history_state = _storage_get_json(storage, history_key)
            turns = history_state.get("turns")
            if isinstance(turns, list) and turns:
                picked: list[tuple[str, str]] = []
                for t in reversed(turns[-history_turns:]):
                    if not isinstance(t, dict):
                        continue
                    u = str(t.get("user") or "").strip()
                    a = clean_user_text(str(t.get("assistant") or ""))
                    if not u and not a:
                        continue
                    picked.append((u, a))
                if picked:
                    acc: list[tuple[str, str]] = []
                    total = 0
                    for u, a in picked:
                        block_len = len(u) + len(a)
                        if total + block_len > HISTORY_TRANSCRIPT_MAX_CHARS and acc:
                            break
                        acc.append((u, a))
                        total += block_len
                        if total >= HISTORY_TRANSCRIPT_MAX_CHARS:
                            break
                    acc.reverse()
                    for u, a in acc:
                        if u:
                            history_messages.append(UserPromptMessage(content=u))
                        if a:
                            history_messages.append(AssistantPromptMessage(content=a))

        skills_index = runtime.load_skills_index()
        try:
            skills_count = len(skills_index.get("skills") or []) if isinstance(skills_index, dict) else 0
        except Exception:
            skills_count = 0
        _dbg(
            "start "
            + _model_brief(model)
            + f" session_dir={session_dir} skills_root={skills_root!s} skills_count={skills_count} "
            + f"query_len={len(query)}"
        )
        system_content = build_system_prompt(
            session_dir=session_dir,
            skills_root=skills_root,
            skills_index=skills_index,
            client_id=str(client_id),
            antom_public_key=str(antom_public_key),
            gateway_url=str(gateway_url),
            extra_context=system_prompt,
            resume_context=resume_context,
        )

        messages: list[Any] = [SystemPromptMessage(content=system_content)]
        if history_messages:
            messages.extend(history_messages)
        task_message = UserPromptMessage(content=query)
        messages.append(task_message)

        def compact() -> None:
            if memory_turns <= 0:
                return
            messages[:] = compact_prompt_messages(
                messages, limit=1 + memory_turns * 4,
                pinned=(messages[0], task_message),
            )

        final_text: str | None = None
        final_file_meta: dict[str, dict[str, str]] = {}
        empty_responses = 0
        saved_asset_fingerprints: set[str] = set()
        resume_saved = False
        final_text_already_streamed = False

        def stream_text_to_user(text: str, chunk_size: int = 8) -> Generator[ToolInvokeMessage]:
            s = clean_user_text(text)
            if not s:
                return
            step = max(1, int(chunk_size))
            for i in range(0, len(s), step):
                yield self.create_text_message(s[i: i + step])

        def redact_user_visible_text(text: str) -> str:
            s = str(text or "")
            if not s:
                return s
            for p in [session_dir, skills_root]:
                if p and isinstance(p, str):
                    s = s.replace(p, "<REDACTED_PATH>")
                    s = s.replace(p.replace("\\", "/"), "<REDACTED_PATH>")
            s = re.sub(r"[A-Za-z]:\\[^\s\r\n\t\"']+", "<REDACTED_PATH>", s)
            s = re.sub(r"/[^\s\r\n\t\"']+", "<REDACTED_PATH>", s)
            return s

        def persist_llm_assets(parts: Any) -> list[str]:
            if not parts or not isinstance(parts, list):
                return []
            saved: list[str] = []
            out_dir = _safe_join(session_dir, "llm_assets")
            os.makedirs(out_dir, exist_ok=True)
            for i, item in enumerate(parts):
                if not isinstance(item, dict):
                    continue
                item_type = str(item.get("type") or "")
                if item_type not in {"image", "document", "audio", "video"}:
                    continue
                mime = str(item.get("mime_type") or "")
                filename = str(item.get("filename") or "").strip()
                url = str(item.get("url") or item.get("data") or "").strip()
                b64 = str(item.get("base64_data") or "").strip()
                raw: bytes | None = None
                if b64:
                    try:
                        raw = base64.b64decode(b64, validate=False)
                    except Exception:
                        raw = None
                if raw is None and url.startswith("data:") and ";base64," in url:
                    try:
                        header, payload = url.split(";base64,", 1)
                        if not mime and header.startswith("data:"):
                            mime = header[5:]
                        raw = base64.b64decode(payload, validate=False)
                    except Exception:
                        raw = None
                if raw is None:
                    continue
                try:
                    fp = hashlib.sha1(raw).hexdigest()
                    key = f"{item_type}|{mime}|{fp}"
                except Exception:
                    key = f"{item_type}|{mime}|{len(raw)}"
                if key in saved_asset_fingerprints:
                    continue
                saved_asset_fingerprints.add(key)
                if not filename:
                    ext = ""
                    if mime:
                        if "png" in mime:
                            ext = ".png"
                        elif "jpeg" in mime or "jpg" in mime:
                            ext = ".jpg"
                        elif "pdf" in mime:
                            ext = ".pdf"
                        elif "json" in mime:
                            ext = ".json"
                        elif "text" in mime or "markdown" in mime:
                            ext = ".txt"
                    filename = f"{item_type}-{i + 1}{ext or ''}"
                dst = _safe_join(out_dir, filename)
                if os.path.exists(dst):
                    base, ext = os.path.splitext(filename)
                    dst = _safe_join(out_dir, f"{base}-{fp[:8] if 'fp' in locals() else uuid.uuid4().hex[:8]}{ext}")
                try:
                    with open(dst, "wb") as f:
                        f.write(raw)
                    saved.append(os.path.relpath(dst, session_dir))
                except Exception:
                    continue
            return saved

        def invoke_llm_live(
                *, prompt_messages: list[Any], tools: list[Any] | None
        ) -> Generator[ToolInvokeMessage, None, tuple[str, list[Any], Any, int, bool]]:
            nontext_content: list[dict[str, Any]] = []
            tool_calls_all: list[Any] = []
            text_parts: list[str] = []
            visible_parts: list[str] = []
            reasoning_filter = ReasoningStreamFilter()
            chunks_count = 0
            streamed_any = False
            saw_tool_calls = False
            typing_chunk = 6
            emitted_prefix = False
            emitted_len = 0

            def emit_typing(text: str) -> Generator[ToolInvokeMessage, None, None]:
                nonlocal streamed_any
                if not text:
                    return
                tagged = "\n" + clean_user_text(text) + "\n\n"
                step = max(1, int(typing_chunk))
                for i in range(0, len(tagged), step):
                    yield self.create_text_message(tagged[i: i + step])
                    streamed_any = True

            def should_emit_user_text(text: str, *, final: bool = False) -> bool:
                if not text:
                    return False
                s = str(text)
                stripped = s.lstrip()
                # Until complete, a JSON/fenced response may be the fallback
                # tool protocol. Do not flash raw protocol fragments to users.
                if not final and ("{" in s or "`" in s):
                    return False
                if stripped.startswith("{") and _extract_first_json_object(s) is None:
                    return False
                if stripped.startswith("```") and stripped.count("```") < 2:
                    return False
                json_text = _extract_first_json_object(text)
                if not json_text:
                    return True
                try:
                    obj = json.loads(json_text)
                except Exception:
                    return True
                if not isinstance(obj, dict):
                    return True
                t = obj.get("type")
                return t not in {"tool", "final"}

            try:
                try:
                    response = self.session.model.llm.invoke(
                        model_config=model,
                        prompt_messages=prompt_messages,
                        tools=tools,
                        stream=True,
                    )
                except TypeError as error:
                    error_text = str(error)
                    if not (
                        "unexpected keyword argument 'tools'" in error_text
                        or error_text == "tools are not supported"
                    ):
                        raise
                    response = self.session.model.llm.invoke(
                        model_config=model,
                        prompt_messages=prompt_messages,
                        stream=True,
                    )

                if _safe_get(response, "message") is not None:
                    msg = _safe_get(response, "message") or {}
                    content = _safe_get(msg, "content")
                    text, parts = _split_message_content(content)
                    if parts:
                        nontext_content.extend(parts)
                    tool_calls = _safe_get(msg, "tool_calls") or []
                    if isinstance(tool_calls, list):
                        tool_calls_all.extend(tool_calls)
                        if tool_calls:
                            saw_tool_calls = True
                    if text:
                        text_parts.append(text)
                    combined_text = clean_model_text("".join(text_parts), preserve_protocol=True).strip()
                    if combined_text and not saw_tool_calls and should_emit_user_text(combined_text, final=True):
                        yield from emit_typing(combined_text)
                    return combined_text, tool_calls_all, nontext_content, chunks_count, streamed_any

                for chunk in response:
                    chunks_count += 1
                    delta = _safe_get(chunk, "delta") or {}
                    msg = _safe_get(delta, "message") or {}
                    content = _safe_get(msg, "content")
                    t, parts = _split_message_content(content)
                    if parts:
                        nontext_content.extend(parts)
                    tc = _safe_get(msg, "tool_calls") or []
                    if isinstance(tc, list) and tc:
                        # Dify SDK 0.10.2 supplies the current call-list snapshot.
                        # Match its non-streaming accumulator: replacing the
                        # snapshot avoids executing the same call multiple times.
                        tool_calls_all = list(tc)
                        if not saw_tool_calls:
                            saw_tool_calls = True
                    if t:
                        text_parts.append(t)
                        visible_parts.append(reasoning_filter.feed(t))
                        combined_text_live = "".join(visible_parts).strip()
                        if combined_text_live and not saw_tool_calls and should_emit_user_text(combined_text_live):
                            if not emitted_prefix:
                                yield self.create_text_message("\n")
                                emitted_prefix = True
                            new = combined_text_live[emitted_len:]
                            if new:
                                step = max(1, int(typing_chunk))
                                for i in range(0, len(new), step):
                                    yield self.create_text_message(new[i: i + step])
                                    streamed_any = True
                                emitted_len = len(combined_text_live)
                combined_text = clean_model_text("".join(text_parts), preserve_protocol=True).strip()
                if not saw_tool_calls and should_emit_user_text(combined_text, final=True):
                    # Flush text held while a JSON/code block was incomplete.
                    remaining = clean_user_text(combined_text)[emitted_len:]
                    if emitted_prefix and remaining:
                        for i in range(0, len(remaining), typing_chunk):
                            yield self.create_text_message(remaining[i: i + typing_chunk])
                            streamed_any = True
                if emitted_prefix:
                    yield self.create_text_message("\n\n")
                elif combined_text and not saw_tool_calls and should_emit_user_text(combined_text, final=True):
                    yield from emit_typing(combined_text)
                return combined_text, tool_calls_all, nontext_content, chunks_count, streamed_any
            except Exception:
                # Provider exceptions can contain request headers or credentials.
                # Fail the invocation without returning arbitrary exception text.
                raise RuntimeError("model_invocation_failed") from None

        try:
            for step_idx in range(max_steps):
                compact()
                _dbg(f"step={step_idx + 1}/{max_steps} messages={len(messages)}")
                try:
                    res_text, tool_calls, nontext, chunks, streamed_any = yield from invoke_llm_live(
                        prompt_messages=messages,
                        tools=_build_prompt_message_tools(TOOL_SCHEMAS, PromptMessageTool),
                    )
                except Exception:
                    final_text = (
                        "❌ Model request failed. Check the selected model, its "
                        "workspace configuration, and provider availability. "
                        "This run stopped without retrying the failed request."
                    )
                    break

                _dbg(
                    f"llm_return content_len={len(res_text)} tool_calls={len(tool_calls)} chunks={chunks} "
                    f"nontext={_shorten_text(nontext, 200) if nontext else ''}"
                )
                if nontext:
                    saved_assets = persist_llm_assets(nontext)
                    if saved_assets:
                        _dbg(f"nontext_assets_saved={len(saved_assets)} paths={_shorten_text(saved_assets, 300)}")
                if tool_calls:
                    empty_responses = 0
                    messages.append(AssistantPromptMessage(content=clean_user_text(res_text), tool_calls=tool_calls))
                    forced_text: str | None = None
                    retry_prompts: list[str] = []
                    for tc in tool_calls:
                        call_id, name, arguments = _parse_tool_call(tc)
                        tool_name = str(name or "")
                        _dbg(f"tool_call name={tool_name} id={call_id!s} args={_shorten_text(arguments, 400)}")

                        ok_args, arg_detail = _validate_tool_arguments(tool_name, arguments)
                        if not ok_args:
                            result = {
                                "error": "invalid_tool_arguments",
                                "tool": tool_name,
                                "detail": arg_detail,
                                "got": arguments,
                            }
                            _dbg(f"tool_result name={tool_name} result={_shorten_text(result, 700)}")
                            messages.append(
                                ToolPromptMessage(
                                    tool_call_id=str(call_id or ""),
                                    name=tool_name,
                                    content=json.dumps(result, ensure_ascii=False),
                                )
                            )
                            retry_prompts.append(_tool_call_retry_prompt(tool_name, arg_detail))
                            continue

                        if tool_name in {"list_skill_files", "read_skill_file", "run_skill_command"}:
                            skill_name = str(arguments.get("skill_name") or "").strip()
                            if skill_name and not runtime.has_skill_metadata(skill_name):
                                result = {
                                    "error": "skill_md_required",
                                    "skill_name": skill_name,
                                    "detail": "Call get_skill_metadata(skill_name) to read SKILL.md before using this tool.",
                                }
                                _dbg(f"tool_result name={tool_name} result={_shorten_text(result, 700)}")
                                messages.append(
                                    ToolPromptMessage(
                                        tool_call_id=str(call_id or ""),
                                        name=tool_name,
                                        content=json.dumps(result, ensure_ascii=False),
                                    )
                                )
                                retry_prompts.append(
                                    f"You attempted `{tool_name}` before reading SKILL.md for {skill_name}. "
                                    f"Call get_skill_metadata({skill_name!r}), then retry the tool call."
                                )
                                continue
                            if tool_name == "run_skill_command" and skill_name and not runtime.has_listed_skill_files(
                                    skill_name):
                                result = {
                                    "error": "skill_files_listing_required",
                                    "skill_name": skill_name,
                                    "detail": "Call list_skill_files(skill_name) to inspect the bundled files before running a skill command.",
                                }
                                _dbg(f"tool_result name={tool_name} result={_shorten_text(result, 700)}")
                                messages.append(
                                    ToolPromptMessage(
                                        tool_call_id=str(call_id or ""),
                                        name=tool_name,
                                        content=json.dumps(result, ensure_ascii=False),
                                    )
                                )
                                retry_prompts.append(
                                    f"You attempted `{tool_name}` before inspecting the files for {skill_name}. "
                                    f"Call list_skill_files({skill_name!r}), then retry the tool call."
                                )
                                continue

                        if tool_name == "get_skill_metadata":
                            yield self.create_text_message(
                                f"Reading the skill guide: {str(arguments.get('skill_name') or '')}…\n"
                            )
                        elif tool_name == "fetch_documentation":
                            yield self.create_text_message("Reading Antom documentation…\n")
                        elif tool_name == "list_skill_files":
                            yield self.create_text_message(
                                f"Inspecting skill files: {str(arguments.get('skill_name') or '')}…\n"
                            )
                        elif tool_name == "read_skill_file":
                            yield self.create_text_message(
                                f"Reading skill file {str(arguments.get('relative_path') or '')} from {str(arguments.get('skill_name') or '')}…\n"
                            )
                        elif tool_name == "run_skill_command":
                            yield self.create_text_message(
                                f"Running a command for skill {str(arguments.get('skill_name') or '')}…\n"
                            )
                        elif tool_name == "write_temp_file":
                            yield self.create_text_message(
                                f"Writing session file: {str(arguments.get('relative_path') or '')}…\n"
                            )
                        elif tool_name == "read_temp_file":
                            yield self.create_text_message(
                                f"Reading session file: {str(arguments.get('relative_path') or '')}…\n"
                            )
                        elif tool_name == "list_temp_files":
                            yield self.create_text_message("Listing session files…\n")
                        elif tool_name == "run_temp_command":
                            yield self.create_text_message("Running a command in the session directory…\n")
                        elif tool_name == "export_temp_file":
                            yield self.create_text_message(
                                f"Marking file for delivery: {str(arguments.get('temp_relative_path') or '')}…\n"
                            )
                        elif tool_name == "create_zip_archive":
                            yield self.create_text_message("Creating ZIP archive…\n")

                        if tool_name == "get_skill_metadata":
                            result = runtime.get_skill_metadata(str(arguments.get("skill_name") or ""))
                        elif tool_name == "fetch_documentation":
                            result = runtime.fetch_documentation(str(arguments.get("url") or ""))
                        elif tool_name == "list_skill_files":
                            result = runtime.list_skill_files(
                                str(arguments.get("skill_name") or ""),
                                int(arguments.get("max_depth") or 2),
                            )
                        elif tool_name == "read_skill_file":
                            result = runtime.read_skill_file(
                                str(arguments.get("skill_name") or ""),
                                str(arguments.get("relative_path") or ""),
                                int(arguments.get("max_chars") or 12000),
                            )
                        elif tool_name == "run_skill_command":
                            result = runtime.run_skill_command(
                                skill_name=str(arguments.get("skill_name") or ""),
                                command=arguments.get("command") if isinstance(arguments.get("command"), list) else [],
                                cwd_relative=(
                                    str(arguments.get("cwd_relative")) if arguments.get("cwd_relative") else None
                                ),
                                auto_install=bool(arguments.get("auto_install") or False),
                            )
                            if (
                                    isinstance(result, dict)
                                    and result.get("returncode") is not None
                                    and int(result.get("returncode") or 0) != 0
                            ):
                                stderr = str(result.get("stderr") or "").strip()
                                if stderr:
                                    yield self.create_text_message(
                                        "❌ Command failed (stderr):\n" + _shorten_text(redact_user_visible_text(stderr),
                                                                                   1200) + "\n"
                                    )
                            if isinstance(result, dict) and result.get("error") == "no_executable_found":
                                skill = str(result.get("skill") or arguments.get("skill_name") or "")
                                module = str(result.get("module") or "")
                                forced_text = (
                                    f"No executable entry point, such as a script or Python module, was found in the skill package {skill}.\n"
                                    f"The attempted command was python -m {module}, but that module is not present in the skill directory.\n\n"
                                    "Any intermediate files created so far are retained.\n"
                                    "May I create an executable script in the temporary session directory, install dependencies if needed, and try generating the final files?"
                                )
                                _storage_set_json(
                                    storage,
                                    resume_key,
                                    {
                                        "pending": True,
                                        "session_dir": session_dir,
                                        "original_query": query,
                                        "reason": "no_executable_found",
                                        "skill": skill,
                                        "module": module,
                                        "created_at": int(time.time()),
                                    },
                                )
                                resume_saved = True
                                _dbg(
                                    "resume_state_saved "
                                    + _shorten_text(
                                        {"session_dir": session_dir, "skill": skill, "module": module, "pending": True},
                                        300,
                                    )
                                )
                        elif tool_name == "get_session_context":
                            result = runtime.get_session_context()
                        elif tool_name == "write_temp_file":
                            result = runtime.write_temp_file(
                                str(arguments.get("relative_path") or ""),
                                str(arguments.get("content") or ""),
                            )
                        elif tool_name == "read_temp_file":
                            result = runtime.read_temp_file(
                                str(arguments.get("relative_path") or ""),
                                int(arguments.get("max_chars") or 12000),
                            )
                        elif tool_name == "list_temp_files":
                            result = runtime.list_temp_files(int(arguments.get("max_depth") or 4))
                        elif tool_name == "run_temp_command":
                            result = runtime.run_temp_command(
                                command=arguments.get("command") if isinstance(arguments.get("command"), list) else [],
                                cwd_relative=(
                                    str(arguments.get("cwd_relative")) if arguments.get("cwd_relative") else None
                                ),
                                auto_install=bool(arguments.get("auto_install") or False),
                            )
                            if (
                                    isinstance(result, dict)
                                    and result.get("returncode") is not None
                                    and int(result.get("returncode") or 0) != 0
                            ):
                                stderr = str(result.get("stderr") or "").strip()
                                if stderr:
                                    yield self.create_text_message(
                                        "❌ Command failed (stderr):\n" + _shorten_text(redact_user_visible_text(stderr),
                                                                                   1200) + "\n"
                                    )
                        elif tool_name == "export_temp_file":
                            temp_rel = str(arguments.get("temp_relative_path") or "")
                            workspace_rel = str(arguments.get("workspace_relative_path") or "")
                            result = runtime.export_temp_file(
                                temp_relative_path=temp_rel,
                                workspace_relative_path=workspace_rel,
                                overwrite=bool(arguments.get("overwrite") or False),
                            )
                            out_name = os.path.basename(workspace_rel.strip().replace("\\", "/")) if workspace_rel else ""
                            if (
                                    isinstance(result, dict)
                                    and not result.get("error")
                                    and result.get("relative_path")
                                    and out_name
                            ):
                                output_relative_path = str(result["relative_path"])
                                final_file_meta[output_relative_path] = {
                                    **(final_file_meta.get(output_relative_path) or {}),
                                    "filename": out_name,
                                    "mime_type": _guess_mime_type(out_name),
                                }
                        elif tool_name == "create_zip_archive":
                            zip_name = str(arguments.get("output_name") or "project.zip")
                            result = runtime.create_zip_archive(output_name=zip_name)
                            if isinstance(result, dict) and not result.get("error") and result.get("relative_path"):
                                zip_relative_path = str(result["relative_path"])
                                final_file_meta[zip_relative_path] = {
                                    "filename": os.path.basename(zip_relative_path),
                                    "mime_type": "application/zip",
                                }
                        else:
                            result = {"error": f"unknown tool: {tool_name}"}

                        _dbg(f"tool_result name={tool_name} result={_shorten_text(result, 700)}")
                        messages.append(
                            ToolPromptMessage(
                                tool_call_id=str(call_id or ""),
                                name=tool_name,
                                content=json.dumps(result, ensure_ascii=False),
                            )
                        )
                    messages.extend(UserPromptMessage(content=prompt) for prompt in retry_prompts)
                    if forced_text:
                        final_text = forced_text
                        break
                    if step_idx >= max_steps - 1:
                        try:
                            has_files = any(
                                e.get("type") == "file"
                                for e in _list_dir(session_dir, max_depth=2)
                                if isinstance(e, dict)
                            )
                        except Exception:
                            has_files = False
                        if final_file_meta or has_files:
                            final_text = "Files generated."
                            break
                    continue

                json_text = _extract_first_json_object(res_text)
                action: dict[str, Any] | None = None
                if json_text:
                    try:
                        candidate = json.loads(json_text)
                        if isinstance(candidate, dict) and candidate.get("type") in {"tool", "final"}:
                            action = candidate
                    except Exception:
                        action = None
                _dbg(f"json_protocol detected={bool(action)} snippet={_shorten_text(json_text or '', 200)}")

                if not res_text and not action and not nontext:
                    empty_responses += 1
                    _dbg(f"empty_response_count={empty_responses}")
                    if empty_responses < 3:
                        messages.append(
                            UserPromptMessage(
                                content='Your response was empty. Continue the task using a native tool call if supported; otherwise return JSON: {"type":"final","content":"..."}'
                            )
                        )
                        continue
                    final_text = "The model repeatedly returned empty responses. No result was generated."
                    break

                if not action or action.get("type") == "final":
                    if action and action.get("type") == "final":
                        final_text = clean_user_text(str(action.get("content") or ""))
                        _dbg(f"final_json content_len={len(final_text)}")
                    else:
                        final_text = clean_user_text(res_text)
                        _dbg(f"final_text content_len={len(final_text)}")
                        if streamed_any and final_text:
                            final_text_already_streamed = True
                    # 如果 final 内容为空但还有剩余步骤，可能是模型误返回，提示继续执行
                    if not final_text.strip() and step_idx < max_steps - 1:
                        _dbg("empty_final_with_steps_remaining")
                        messages.append(
                            UserPromptMessage(
                                content="Your final response was empty. Continue the task: "
                                "use native tool calls to generate the requested files if supported; "
                                "otherwise return JSON: {\"type\":\"tool\",\"name\":\"write_temp_file\",...}"
                            )
                        )
                        continue
                    break

                if action.get("type") != "tool":
                    final_text = clean_user_text(res_text)
                    _dbg(f"final_non_tool type={action.get('type')!s} content_len={len(final_text)}")
                    break

                name = str(action.get("name") or "")
                arguments = action.get("arguments") or {}
                if not isinstance(arguments, dict):
                    arguments = {}

                ok_args, arg_detail = _validate_tool_arguments(name, arguments)
                if not ok_args:
                    messages.append(UserPromptMessage(content=_tool_call_retry_prompt(name, arg_detail)))
                    result = {
                        "error": "invalid_tool_arguments",
                        "tool": name,
                        "detail": arg_detail,
                        "got": arguments,
                    }
                    _dbg(f"json_tool_result name={name} result={_shorten_text(result, 700)}")
                    messages.append(
                        AssistantPromptMessage(
                            content="TOOL_RESULT\n" + json.dumps({"name": name, "result": result}, ensure_ascii=False)
                        )
                    )
                    continue

                if name in {"list_skill_files", "read_skill_file", "run_skill_command"}:
                    skill_name = str(arguments.get("skill_name") or "").strip()
                    if skill_name and not runtime.has_skill_metadata(skill_name):
                        messages.append(
                            UserPromptMessage(
                                content=(
                                    f"You attempted `{name}` before reading SKILL.md for {skill_name}. "
                                    f"Call get_skill_metadata({skill_name!r}), then retry the tool call."
                                )
                            )
                        )
                        result = {
                            "error": "skill_md_required",
                            "skill_name": skill_name,
                            "detail": "Call get_skill_metadata(skill_name) to read SKILL.md before using this tool.",
                        }
                        _dbg(f"json_tool_result name={name} result={_shorten_text(result, 700)}")
                        messages.append(
                            AssistantPromptMessage(
                                content="TOOL_RESULT\n" + json.dumps({"name": name, "result": result},
                                                                     ensure_ascii=False)
                            )
                        )
                        continue
                    if name == "run_skill_command" and skill_name and not runtime.has_listed_skill_files(skill_name):
                        messages.append(
                            UserPromptMessage(
                                content=(
                                    f"You attempted `{name}` before inspecting the files for {skill_name}. "
                                    f"Call list_skill_files({skill_name!r}), then retry the tool call."
                                )
                            )
                        )
                        result = {
                            "error": "skill_files_listing_required",
                            "skill_name": skill_name,
                            "detail": "Call list_skill_files(skill_name) to inspect the bundled files before running a skill command.",
                        }
                        _dbg(f"json_tool_result name={name} result={_shorten_text(result, 700)}")
                        messages.append(
                            AssistantPromptMessage(
                                content="TOOL_RESULT\n" + json.dumps({"name": name, "result": result},
                                                                     ensure_ascii=False)
                            )
                        )
                        continue

                _dbg(f"json_tool name={name} args={_shorten_text(arguments, 400)}")
                messages.append(AssistantPromptMessage(content=json.dumps(action, ensure_ascii=False)))

                if name == "get_skill_metadata":
                    yield self.create_text_message(f"Reading the skill guide: {str(arguments.get('skill_name') or '')}…\n")
                elif name == "fetch_documentation":
                    yield self.create_text_message("Reading Antom documentation…\n")
                elif name == "list_skill_files":
                    yield self.create_text_message(
                        f"Inspecting skill files: {str(arguments.get('skill_name') or '')}…\n")
                elif name == "read_skill_file":
                    yield self.create_text_message(
                        f"Reading skill file {str(arguments.get('relative_path') or '')} from {str(arguments.get('skill_name') or '')}…\n"
                    )
                elif name == "run_skill_command":
                    yield self.create_text_message(
                        f"Running a command for skill {str(arguments.get('skill_name') or '')}…\n"
                    )
                elif name == "write_temp_file":
                    yield self.create_text_message(
                        f"Writing session file: {str(arguments.get('relative_path') or '')}…\n")
                elif name == "read_temp_file":
                    yield self.create_text_message(f"Reading session file: {str(arguments.get('relative_path') or '')}…\n")
                elif name == "list_temp_files":
                    yield self.create_text_message("Listing session files…\n")
                elif name == "run_temp_command":
                    yield self.create_text_message("Running a command in the session directory…\n")
                elif name == "export_temp_file":
                    yield self.create_text_message(
                        f"Marking file for delivery: {str(arguments.get('temp_relative_path') or '')}…\n")
                elif name == "create_zip_archive":
                    yield self.create_text_message("Creating ZIP archive…\n")

                if name == "get_skill_metadata":
                    result = runtime.get_skill_metadata(str(arguments.get("skill_name") or ""))
                elif name == "fetch_documentation":
                    result = runtime.fetch_documentation(str(arguments.get("url") or ""))
                elif name == "list_skill_files":
                    result = runtime.list_skill_files(
                        str(arguments.get("skill_name") or ""),
                        int(arguments.get("max_depth") or 2),
                    )
                elif name == "read_skill_file":
                    result = runtime.read_skill_file(
                        str(arguments.get("skill_name") or ""),
                        str(arguments.get("relative_path") or ""),
                        int(arguments.get("max_chars") or 12000),
                    )
                elif name == "run_skill_command":
                    result = runtime.run_skill_command(
                        skill_name=str(arguments.get("skill_name") or ""),
                        command=arguments.get("command") if isinstance(arguments.get("command"), list) else [],
                        cwd_relative=(str(arguments.get("cwd_relative")) if arguments.get("cwd_relative") else None),
                        auto_install=bool(arguments.get("auto_install") or False),
                    )
                elif name == "get_session_context":
                    result = runtime.get_session_context()
                elif name == "write_temp_file":
                    result = runtime.write_temp_file(
                        str(arguments.get("relative_path") or ""),
                        str(arguments.get("content") or ""),
                    )
                elif name == "read_temp_file":
                    result = runtime.read_temp_file(
                        str(arguments.get("relative_path") or ""),
                        int(arguments.get("max_chars") or 12000),
                    )
                elif name == "list_temp_files":
                    result = runtime.list_temp_files(int(arguments.get("max_depth") or 4))
                elif name == "run_temp_command":
                    result = runtime.run_temp_command(
                        command=arguments.get("command") if isinstance(arguments.get("command"), list) else [],
                        cwd_relative=(str(arguments.get("cwd_relative")) if arguments.get("cwd_relative") else None),
                        auto_install=bool(arguments.get("auto_install") or False),
                    )
                elif name == "export_temp_file":
                    temp_rel = str(arguments.get("temp_relative_path") or "")
                    workspace_rel = str(arguments.get("workspace_relative_path") or "")
                    result = runtime.export_temp_file(
                        temp_relative_path=temp_rel,
                        workspace_relative_path=workspace_rel,
                        overwrite=bool(arguments.get("overwrite") or False),
                    )
                    out_name = os.path.basename(workspace_rel.strip().replace("\\", "/")) if workspace_rel else ""
                    if (
                            isinstance(result, dict)
                            and not result.get("error")
                            and result.get("relative_path")
                            and out_name
                    ):
                        output_relative_path = str(result["relative_path"])
                        final_file_meta[output_relative_path] = {
                            **(final_file_meta.get(output_relative_path) or {}),
                            "filename": out_name,
                            "mime_type": _guess_mime_type(out_name),
                        }
                elif name == "create_zip_archive":
                    zip_name = str(arguments.get("output_name") or "project.zip")
                    result = runtime.create_zip_archive(output_name=zip_name)
                    if isinstance(result, dict) and not result.get("error") and result.get("relative_path"):
                        zip_relative_path = str(result["relative_path"])
                        final_file_meta[zip_relative_path] = {
                            "filename": os.path.basename(zip_relative_path),
                            "mime_type": "application/zip",
                        }
                else:
                    result = {"error": f"unknown tool: {name}"}

                _dbg(f"json_tool_result name={name} result={_shorten_text(result, 700)}")
                messages.append(
                    AssistantPromptMessage(
                        content="TOOL_RESULT\n" + json.dumps({"name": name, "result": result}, ensure_ascii=False)
                    )
                )
            else:
                try:
                    has_files = any(
                        e.get("type") == "file" for e in _list_dir(session_dir, max_depth=2) if isinstance(e, dict)
                    )
                except Exception:
                    has_files = False
                if final_file_meta or has_files:
                    final_text = "Files generated."
                else:
                    final_text = f"❌ Reached max_steps={max_steps} without a final result."
        finally:
            if not resume_saved and not is_resuming and resume_pending:
                _storage_set_json(storage, resume_key, None)
            temp_files_text = ""
            try:
                temp_entries = _list_dir(session_dir, max_depth=10)
                rel_paths = [
                    str(e.get("relative_path"))
                    for e in temp_entries
                    if e.get("type") == "file" and isinstance(e.get("relative_path"), str)
                ]
                if rel_paths:
                    temp_files_text = "\n\n[temp_files]\n" + "\n".join(rel_paths)
                _dbg(f"temp_files_count={len(rel_paths)}")
            except Exception:
                temp_files_text = ""

            files_to_send: list[tuple[str, str, str, str]] = []
            try:
                _dbg(f"final_file_meta_keys={list((final_file_meta or {}).keys())}")
                for rel, meta_override in (final_file_meta or {}).items():
                    if not rel or not isinstance(rel, str):
                        _dbg(f"skip_invalid_rel rel={rel}")
                        continue
                    rel_norm = rel.replace("\\", "/").lstrip("/")
                    if not rel_norm:
                        _dbg(f"skip_empty_rel_norm rel={rel}")
                        continue
                    try:
                        path = _safe_join(session_dir, rel_norm)
                    except Exception as e:
                        _dbg(f"safe_join_failed rel={rel} error={str(e)}")
                        continue
                    if not os.path.isfile(path):
                        _dbg(f"file_not_found path={path}")
                        continue
                    filename = os.path.basename(rel_norm)
                    out_name = (meta_override.get("filename") if isinstance(meta_override, dict) else None) or filename
                    mime_type = (meta_override.get("mime_type") if isinstance(meta_override,
                                                                              dict) else None) or _guess_mime_type(
                        out_name or filename)
                    _dbg(f"queue_file rel={rel_norm} path={path} mime={mime_type} out_name={out_name}")
                    files_to_send.append((rel_norm, path, mime_type, out_name))
            except Exception as e:
                _dbg(f"build_files_to_send_error error={str(e)}")
                files_to_send = []
            _dbg(f"files_to_send_count={len(files_to_send)}")

            has_any_files = False
            try:
                temp_entries = _list_dir(session_dir, max_depth=10)
                has_any_files = any(e.get("type") == "file" for e in temp_entries if isinstance(e, dict))
            except Exception:
                has_any_files = False

            assistant_text_for_history = ""
            if final_text:
                final_text = clean_user_text(final_text)
            if final_text and final_text.strip():
                if not files_to_send and final_text.strip() == "Files generated.":
                    final_text = "Intermediate files were generated, but none were marked for delivery with export_temp_file."
                assistant_text_for_history = final_text.strip()
                _append_history_turn(
                    storage,
                    history_key=history_key,
                    user_text=user_input,
                    assistant_text=assistant_text_for_history,
                )
                if not final_text_already_streamed:
                    yield from stream_text_to_user(final_text)
            elif files_to_send:
                assistant_text_for_history = "Files generated."
                _append_history_turn(
                    storage,
                    history_key=history_key,
                    user_text=user_input,
                    assistant_text=assistant_text_for_history,
                )
                yield from stream_text_to_user("Files generated.")
            elif has_any_files:
                assistant_text_for_history = "Intermediate files were generated, but none were marked for delivery with export_temp_file."
                _append_history_turn(
                    storage,
                    history_key=history_key,
                    user_text=user_input,
                    assistant_text=assistant_text_for_history,
                )
                yield from stream_text_to_user("Intermediate files were generated, but none were marked for delivery with export_temp_file.")
            else:
                assistant_text_for_history = "No text or file output was generated."
                _append_history_turn(
                    storage,
                    history_key=history_key,
                    user_text=user_input,
                    assistant_text=assistant_text_for_history,
                )
                yield from stream_text_to_user("No text or file output was generated.")

            yielded: set[str] = set()
            yielded_fingerprints: set[str] = set()
            for rel, path, mime_type, out_name in files_to_send:
                if rel in yielded:
                    continue
                yielded.add(rel)
                try:
                    with open(path, "rb") as fp:
                        content = fp.read()
                    try:
                        content_fp = hashlib.sha1(content).hexdigest()
                    except Exception:
                        content_fp = str(len(content))
                    fingerprint_key = f"{out_name}|{mime_type}|{content_fp}"
                    if fingerprint_key in yielded_fingerprints:
                        _dbg(f"skip_duplicate fingerprint={fingerprint_key}")
                        continue
                    yielded_fingerprints.add(fingerprint_key)
                    _dbg(f"sending_file path={path} size={len(content)} mime={mime_type} name={out_name}")
                    # 如果文件小于 50KB，同时在文本中显示内容（避免文件链接失效问题）
                    if len(content) < 50000:
                        try:
                            text_content = content.decode('utf-8')
                            yield self.create_text_message(f"\n--- {out_name} ---\n```\n{text_content[:2000]}\n```\n")
                        except:
                            pass
                    yield self.create_blob_message(blob=content, meta={"mime_type": mime_type, "filename": out_name})
                    _dbg(f"file_sent name={out_name}")
                except Exception as e:
                    _dbg(f"file_send_failed path={path} error={str(e)}")
                    yield self.create_text_message(f"❌ File delivery failed: {out_name} - {str(e)}\n")
                    continue
            _dbg(f"temp_retained session_dir={session_dir}")
