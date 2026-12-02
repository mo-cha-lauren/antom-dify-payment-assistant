# Derived from skill_agent (https://github.com/lfenghx/skill_agent)
# Copyright 2025 lfenghx
# Modified for Antom payment integration use cases
# Licensed under the Apache License, Version 2.0

from __future__ import annotations

from typing import Any


TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "fetch_documentation",
            "description": "Read public Antom documentation or official SDK source directly over HTTPS. Use for links from the integration skill; no curl, Python command, or other executable is needed. Supports the Antom integration CDN, docs.antom.com/ac/, and the five alipay/global-open-sdk repositories. Results and failures are cached for this run; do not retry failed URLs using commands.",
            "parameters": {
                "type": "object",
                "properties": {"url": {"type": "string", "minLength": 1}},
                "required": ["url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_skill_metadata",
            "description": "Read SKILL.md and metadata from the specified skill package.",
            "parameters": {
                "type": "object",
                "properties": {"skill_name": {"type": "string"}},
                "required": ["skill_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_skill_files",
            "description": "List the files in the specified skill package.",
            "parameters": {
                "type": "object",
                "properties": {
                    "skill_name": {"type": "string"},
                    "max_depth": {"type": "integer", "default": 2},
                },
                "required": ["skill_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_skill_file",
            "description": "Read a file from the specified skill package.",
            "parameters": {
                "type": "object",
                "properties": {
                    "skill_name": {"type": "string"},
                    "relative_path": {"type": "string"},
                    "max_chars": {"type": "integer", "default": 12000},
                },
                "required": ["skill_name", "relative_path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_skill_command",
            "description": "Run a command in the skill directory using a supported executable.",
            "parameters": {
                "type": "object",
                "properties": {
                    "skill_name": {"type": "string"},
                    "command": {"type": "array", "items": {"type": "string"}},
                    "cwd_relative": {"type": "string"},
                    "auto_install": {"type": "boolean", "default": False},
                },
                "required": ["skill_name", "command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_session_context",
            "description": "Get the skill and temporary directory information for this session.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_temp_file",
            "description": "Write text to a relative path in the temporary session directory.",
            "parameters": {
                "type": "object",
                "properties": {
                    "relative_path": {"type": "string", "minLength": 1},
                    "content": {"type": "string"},
                },
                "required": ["relative_path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_temp_file",
            "description": "Read a file at a relative path in the temporary session directory.",
            "parameters": {
                "type": "object",
                "properties": {
                    "relative_path": {"type": "string", "minLength": 1},
                    "max_chars": {"type": "integer", "default": 12000},
                },
                "required": ["relative_path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_temp_files",
            "description": "List the files in the temporary session directory.",
            "parameters": {
                "type": "object",
                "properties": {"max_depth": {"type": "integer", "default": 4}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_temp_command",
            "description": "Run a command in the temporary session directory using a supported executable to prepare or check generated artifacts. Use fetch_documentation for public reference documents.",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "array", "items": {"type": "string"}, "description": "Command and arguments as a list."},
                    "cwd_relative": {"type": "string"},
                    "auto_install": {"type": "boolean", "default": False},
                },
                "required": ["command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "export_temp_file",
            "description": "Mark a temporary session file for final delivery without copying it.",
            "parameters": {
                "type": "object",
                "properties": {
                    "temp_relative_path": {"type": "string", "minLength": 1},
                    "workspace_relative_path": {"type": "string", "minLength": 1},
                    "overwrite": {"type": "boolean", "default": False},
                },
                "required": ["temp_relative_path", "workspace_relative_path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_zip_archive",
            "description": "Package the session files into a ZIP archive.",
            "parameters": {
                "type": "object",
                "properties": {
                    "output_name": {"type": "string", "default": "project.zip"},
                },
                "required": [],
            },
        },
    },
]


def _validate_tool_arguments(tool_name: str, arguments: Any) -> tuple[bool, str]:
    if not isinstance(arguments, dict):
        return False, "arguments must be an object (dict)"

    required: dict[str, list[str]] = {
        "fetch_documentation": ["url"],
        "get_skill_metadata": ["skill_name"],
        "list_skill_files": ["skill_name"],
        "read_skill_file": ["skill_name", "relative_path"],
        "run_skill_command": ["skill_name", "command"],
        "get_session_context": [],
        "write_temp_file": ["relative_path", "content"],
        "read_temp_file": ["relative_path"],
        "list_temp_files": [],
        "run_temp_command": ["command"],
        "export_temp_file": ["temp_relative_path", "workspace_relative_path"],
        "create_zip_archive": [],
    }

    if tool_name not in required:
        return True, ""

    missing: list[str] = []
    for key in required[tool_name]:
        val = arguments.get(key)
        if val is None:
            missing.append(key)
            continue
        if isinstance(val, str) and not val.strip():
            missing.append(key)
            continue
        if key == "command" and (not isinstance(val, list) or not val):
            missing.append(key)
            continue

    if missing:
        return False, "Missing or empty required arguments: " + ", ".join(missing)
    return True, ""


def _tool_call_retry_prompt(tool_name: str, detail: str) -> str:
    return (
        f"The arguments for your tool call `{tool_name}` are invalid: {detail}. "
        "Retry according to the tool schema. Include all required, nonempty arguments."
    )
