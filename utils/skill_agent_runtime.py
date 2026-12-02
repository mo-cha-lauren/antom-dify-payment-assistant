# Derived from skill_agent (https://github.com/lfenghx/skill_agent)
# Copyright 2025 lfenghx
# Modified for Antom payment integration use cases
# Licensed under the Apache License, Version 2.0

from __future__ import annotations

import os
import sys
from typing import Any

from utils.documentation import fetch_documentation as _fetch_documentation, normalize_documentation_url
from utils.skill_agent_constants import ALLOWED_COMMANDS
from utils.skill_agent_exec import (
    _ensure_python_module,
    _missing_executable_hint,
    _resolve_executable,
    _run_bounded_command,
    _skill_contains_python_module,
)
from utils.skill_agent_paths import (
    _is_abs_path,
    _normalize_relative_file_path,
    _rewrite_existing_session_files_to_abs,
    _rewrite_out_arg_to_session_dir,
    _rewrite_uploads_paths_to_session_dir,
)
from utils.tools import _list_dir, _parse_frontmatter, _read_text, _safe_join


class _AgentRuntime:
    def __init__(
        self,
        *,
        skills_root: str | None,
        session_dir: str,
        max_steps: int,
        memory_turns: int,
    ) -> None:
        self.skills_root = skills_root
        self.session_dir = session_dir
        self.max_steps = max_steps
        self.memory_turns = memory_turns
        self._skill_metadata_cache: dict[str, dict[str, Any]] = {}
        self._skill_files_listed: set[str] = set()
        self._documentation_cache: dict[str, dict[str, Any]] = {}

    def fetch_documentation(self, url: str) -> dict[str, Any]:
        if not self.has_skill_metadata("antom-integration"):
            return {
                "error": "skill_md_required", "skill": "antom-integration",
                "detail": "Read the bundled antom-integration SKILL.md with get_skill_metadata before retrieving references.",
            }
        normalized = normalize_documentation_url(url)
        if normalized is None:
            return {"error": "unsupported_documentation_url"}
        if normalized in self._documentation_cache:
            return {**self._documentation_cache[normalized], "cached": True}
        result = _fetch_documentation(normalized)
        self._documentation_cache[normalized] = result
        return {**result, "cached": False}

    def has_skill_metadata(self, skill_name: str) -> bool:
        cached = self._skill_metadata_cache.get(skill_name)
        return bool(isinstance(cached, dict) and cached.get("skill") == skill_name)

    def load_skills_index(self) -> dict[str, Any]:
        if not self.skills_root:
            return {"root": None, "skills": []}
        skills: list[dict[str, Any]] = []
        for folder in sorted(os.listdir(self.skills_root)):
            try:
                path = _safe_join(self.skills_root, folder)
                skill_md = _safe_join(path, "SKILL.md")
            except (OSError, ValueError, TypeError):
                continue
            if not os.path.isdir(path):
                continue
            meta: dict[str, str] = {}
            if os.path.isfile(skill_md):
                meta = _parse_frontmatter(_read_text(skill_md, 4000))
            skills.append(
                {
                    "name": meta.get("name") or folder,
                    "folder": folder,
                    "description": meta.get("description") or "",
                }
            )
        return {"root": self.skills_root, "skills": skills}

    def get_skill_metadata(self, skill_name: str) -> dict[str, Any]:
        self._skill_metadata_cache.pop(skill_name, None)
        if not self.skills_root:
            return {"error": "skills_root not found"}
        try:
            path = _safe_join(self.skills_root, skill_name)
            skill_md = _safe_join(path, "SKILL.md")
        except (OSError, ValueError, TypeError):
            return {"error": "invalid_skill_path"}
        if not os.path.isfile(skill_md):
            return {"error": "SKILL.md not found", "skill": skill_name}
        # A truncated skill can omit onboarding and safety instructions. Load the
        # full document, or report an explicit error without marking it as read.
        max_skill_chars = 256_000
        try:
            with open(skill_md, encoding="utf-8") as source:
                content = source.read(max_skill_chars + 1)
        except (OSError, UnicodeError):
            return {"error": "skill_md_unreadable", "skill": skill_name}
        if len(content) > max_skill_chars:
            return {"error": "skill_md_too_large", "skill": skill_name, "max_chars": max_skill_chars}
        if not content.strip():
            return {"error": "skill_md_empty", "skill": skill_name}
        meta = _parse_frontmatter(content)
        self._skill_metadata_cache[skill_name] = {"skill": skill_name, "metadata": meta}
        return {"skill": skill_name, "metadata": meta, "skill_md": content}

    def list_skill_files(self, skill_name: str, max_depth: int = 2) -> dict[str, Any]:
        if not self.skills_root:
            return {"error": "skills_root not found"}
        try:
            skill_path = _safe_join(self.skills_root, skill_name)
        except (OSError, ValueError, TypeError):
            return {"error": "invalid_skill_path"}
        self._skill_files_listed.add(skill_name)
        return {"skill": skill_name, "entries": _list_dir(skill_path, max_depth=max_depth)}

    def has_listed_skill_files(self, skill_name: str) -> bool:
        return str(skill_name or "").strip() in self._skill_files_listed

    def read_skill_file(self, skill_name: str, relative_path: str, max_chars: int = 12000) -> dict[str, Any]:
        if not self.skills_root:
            return {"error": "skills_root not found"}
        try:
            skill_path = _safe_join(self.skills_root, skill_name)
        except (OSError, ValueError, TypeError):
            return {"error": "invalid_skill_path"}
        rp = _normalize_relative_file_path(relative_path)
        if not rp:
            return {"error": "invalid relative_path", "relative_path": relative_path}
        try:
            file_path = _safe_join(skill_path, rp)
        except (OSError, ValueError, TypeError):
            return {"error": "invalid_relative_path"}
        if not os.path.isfile(file_path):
            return {"error": "file not found", "path": relative_path}
        return {"path": file_path, "content": _read_text(file_path, max_chars)}

    def write_temp_file(self, relative_path: str, content: str) -> dict[str, Any]:
        if not self.has_skill_metadata("antom-integration"):
            return {
                "error": "skill_md_required",
                "skill": "antom-integration",
                "detail": "Read the bundled antom-integration SKILL.md with get_skill_metadata before generating files.",
            }
        os.makedirs(self.session_dir, exist_ok=True)
        rp = _normalize_relative_file_path(relative_path)
        if not rp:
            return {"error": "invalid relative_path", "relative_path": relative_path}
        try:
            path = _safe_join(self.session_dir, rp)
        except Exception as e:
            return {"error": "invalid relative_path", "relative_path": relative_path, "exception": str(e)}
        if os.path.isdir(path):
            return {"error": "path is a directory", "relative_path": relative_path, "path": path}
        if os.path.lexists(path) and not os.path.isfile(path):
            return {"error": "path is not a regular file", "relative_path": relative_path}
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(content or "")
        except Exception as e:
            return {"error": "write failed", "relative_path": relative_path, "path": path, "exception": str(e)}
        return {
            "path": path,
            "relative_path": rp,
            "bytes": len((content or "").encode("utf-8")),
            "note": "File written. To deliver it to the user, call export_temp_file(temp_relative_path='" + rp + "', workspace_relative_path='<output-filename>')",
        }

    def read_temp_file(self, relative_path: str, max_chars: int = 12000) -> dict[str, Any]:
        os.makedirs(self.session_dir, exist_ok=True)
        rp = _normalize_relative_file_path(relative_path)
        if not rp:
            return {"error": "invalid relative_path", "relative_path": relative_path}
        try:
            path = _safe_join(self.session_dir, rp)
        except Exception as e:
            return {"error": "invalid relative_path", "relative_path": relative_path, "exception": str(e)}
        if os.path.isdir(path):
            return {"error": "path is a directory", "relative_path": relative_path, "path": path}
        if not os.path.isfile(path):
            return {"error": "file not found", "relative_path": relative_path}
        try:
            return {"path": path, "content": _read_text(path, max_chars)}
        except Exception as e:
            return {"error": "read failed", "relative_path": relative_path, "path": path, "exception": str(e)}

    def list_temp_files(self, max_depth: int = 4) -> dict[str, Any]:
        os.makedirs(self.session_dir, exist_ok=True)
        return {"session_dir": self.session_dir, "entries": _list_dir(self.session_dir, max_depth=max_depth)}

    def get_session_context(self) -> dict[str, Any]:
        return {
            "skills_root": self.skills_root,
            "session_dir": self.session_dir,
        }

    def run_skill_command(
        self,
        *,
        skill_name: str,
        command: list[str],
        cwd_relative: str | None = None,
        auto_install: bool = False,
    ) -> dict[str, Any]:
        if not self.skills_root:
            return {"error": "skills_root not found"}
        if not command:
            return {"error": "command must be a non-empty list"}
        try:
            skill_path = _safe_join(self.skills_root, skill_name)
        except (OSError, ValueError, TypeError):
            return {"error": "invalid_skill_path"}
        exe = command[0]
        if exe == "python":
            if "-m" in command:
                module_index = command.index("-m") + 1
                if module_index < len(command):
                    module_name = command[module_index]
                    if not _skill_contains_python_module(skill_path, str(module_name)):
                        return {
                            "error": "no_executable_found",
                            "skill": skill_name,
                            "reason": "python -m module not found in skill folder",
                            "module": str(module_name),
                        }
                    module_check = _ensure_python_module(str(module_name), auto_install=auto_install, cwd=self.session_dir)
                    if not module_check.get("ok"):
                        return module_check
            command = [sys.executable] + command[1:]
        elif exe not in ALLOWED_COMMANDS:
            return {"error": f"command not allowed: {exe}"}
        resolved0 = _resolve_executable(str(command[0] or ""))
        if not resolved0:
            missing = str(command[0] or exe)
            return {"error": "executable_not_found", "exe": missing, "hint": _missing_executable_hint(missing)}
        command = [resolved0] + command[1:]
        try:
            command = _rewrite_uploads_paths_to_session_dir(command, session_dir=self.session_dir)
            command = _rewrite_existing_session_files_to_abs(command, session_dir=self.session_dir)
            command = _rewrite_out_arg_to_session_dir(command, session_dir=self.session_dir)
            if cwd_relative:
                cr = _normalize_relative_file_path(cwd_relative)
                if not cr:
                    return {"error": "invalid cwd_relative", "cwd_relative": cwd_relative}
                cwd = _safe_join(skill_path, cr)
            else:
                cwd = skill_path
        except (OSError, ValueError, TypeError):
            return {"error": "invalid_command_path"}
        return _run_bounded_command(command, cwd=cwd)

    def run_temp_command(
        self, *, command: list[str], cwd_relative: str | None = None, auto_install: bool = False
    ) -> dict[str, Any]:
        if not command:
            return {"error": "command must be a non-empty list"}
        exe = command[0]
        if exe == "python":
            if "-m" in command:
                module_index = command.index("-m") + 1
                if module_index < len(command):
                    module_name = command[module_index]
                    module_check = _ensure_python_module(str(module_name), auto_install=auto_install, cwd=self.session_dir)
                    if not module_check.get("ok"):
                        return module_check
            command = [sys.executable] + command[1:]
        elif exe not in ALLOWED_COMMANDS:
            return {"error": f"command not allowed: {exe}"}
        resolved0 = _resolve_executable(str(command[0] or ""))
        if not resolved0:
            missing = str(command[0] or exe)
            return {"error": "executable_not_found", "exe": missing, "hint": _missing_executable_hint(missing)}
        command = [resolved0] + command[1:]
        try:
            command = _rewrite_uploads_paths_to_session_dir(command, session_dir=self.session_dir)
            command = _rewrite_existing_session_files_to_abs(command, session_dir=self.session_dir)
            os.makedirs(self.session_dir, exist_ok=True)
            if cwd_relative:
                cr = _normalize_relative_file_path(cwd_relative)
                if not cr:
                    return {"error": "invalid cwd_relative", "cwd_relative": cwd_relative}
                cwd = _safe_join(self.session_dir, cr)
            else:
                cwd = self.session_dir
        except (OSError, ValueError, TypeError):
            return {"error": "invalid_command_path"}
        return _run_bounded_command(command, cwd=cwd)

    def export_temp_file(
        self,
        *,
        temp_relative_path: str,
        workspace_relative_path: str,
        overwrite: bool = False,
    ) -> dict[str, Any]:
        os.makedirs(self.session_dir, exist_ok=True)
        rp = _normalize_relative_file_path(temp_relative_path)
        if not rp:
            return {"error": "invalid temp_relative_path", "temp_relative_path": temp_relative_path}
        try:
            src = _safe_join(self.session_dir, rp)
        except Exception as e:
            return {"error": "invalid temp_relative_path", "temp_relative_path": temp_relative_path, "exception": str(e)}
        if os.path.isdir(src):
            return {"error": "source path is a directory", "temp_relative_path": temp_relative_path, "source": src}
        if not os.path.isfile(src):
            return {"error": "source file not found", "temp_relative_path": temp_relative_path}
        return {
            "source": src,
            "relative_path": rp,
            "bytes": os.path.getsize(src),
            "note": "export_temp_file does not copy files; tool marks final output only",
            "requested_name": workspace_relative_path,
            "overwrite": overwrite,
        }

    def create_zip_archive(self, output_name: str = "project.zip") -> dict[str, Any]:
        """Package the session files into a ZIP archive."""
        import zipfile

        if _is_abs_path(output_name):
            return {"error": "invalid_output_name"}
        relative_name = _normalize_relative_file_path(output_name)
        if not relative_name:
            return {"error": "invalid_output_name"}
        os.makedirs(self.session_dir, exist_ok=True)

        try:
            zip_path = _safe_join(self.session_dir, relative_name)
            real_root = os.path.realpath(self.session_dir)
            if (
                os.path.islink(zip_path)
                or os.path.commonpath([real_root, os.path.realpath(zip_path)]) != real_root
            ):
                return {"error": "invalid_output_name"}
            archive_files: list[tuple[str, str]] = []
            for root, dirs, files in os.walk(self.session_dir, followlinks=False):
                for entry in dirs + files:
                    entry_path = os.path.join(root, entry)
                    if (
                        os.path.islink(entry_path)
                        or os.path.commonpath([real_root, os.path.realpath(entry_path)]) != real_root
                    ):
                        return {"error": "unsafe_archive_entry", "relative_path": os.path.relpath(entry_path, self.session_dir)}
                for file in files:
                    file_path = os.path.join(root, file)
                    if not os.path.isfile(file_path):
                        return {"error": "unsafe_archive_entry", "relative_path": os.path.relpath(file_path, self.session_dir)}
                    if file.endswith('.zip') or file_path == zip_path:
                        continue
                    archive_files.append((file_path, os.path.relpath(file_path, self.session_dir)))
            os.makedirs(os.path.dirname(zip_path), exist_ok=True)
            with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
                for file_path, arcname in archive_files:
                    zf.write(file_path, arcname)

            return {
                "path": zip_path,
                "relative_path": relative_name,
                "bytes": os.path.getsize(zip_path),
                "note": f"ZIP archive created with all files from {self.session_dir}",
            }
        except Exception as e:
            return {"error": "zip_creation_failed", "exception": str(e)}
