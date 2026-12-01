# Derived from skill_agent (https://github.com/lfenghx/skill_agent)
# Copyright 2025 lfenghx
# Modified for Antom payment integration use cases
# Licensed under the Apache License, Version 2.0

from __future__ import annotations

import importlib.util
import os
import re
import selectors
import shutil
import signal
import subprocess
import sys
import time
from typing import Any

from utils.skill_agent_constants import TEMP_SESSION_PREFIX


COMMAND_TIMEOUT_SECONDS = 60
INSTALL_TIMEOUT_SECONDS = 120
COMMAND_OUTPUT_LIMIT_BYTES = 1_048_576


def _stop_command(proc: subprocess.Popen) -> None:
    """Stop the isolated process group, including children retaining pipes."""
    try:
        if os.name == "posix":
            os.killpg(proc.pid, signal.SIGTERM)
        elif proc.poll() is None:
            proc.terminate()
    except ProcessLookupError:
        pass
    try:
        proc.wait(timeout=0.2)
    except subprocess.TimeoutExpired:
        pass
    # A shell can exit while a descendant ignores SIGTERM. Kill its group even
    # after the group leader exits, rather than waiting forever for pipe EOF.
    try:
        if os.name == "posix":
            os.killpg(proc.pid, signal.SIGKILL)
        elif proc.poll() is None:
            proc.kill()
    except ProcessLookupError:
        pass
    try:
        proc.wait(timeout=1)
    except subprocess.TimeoutExpired:
        pass


def _run_bounded_command(
    command: list[str], *, cwd: str,
    timeout: float = COMMAND_TIMEOUT_SECONDS,
    max_output_bytes: int = COMMAND_OUTPUT_LIMIT_BYTES,
) -> dict[str, Any]:
    """Capture bounded output while enforcing a wall-clock deadline.

    Dify's plugin host is POSIX. Pipes are drained incrementally, so oversized
    output is rejected before it can be accumulated in memory. Failure results
    deliberately omit arguments and partial output.
    """
    if timeout <= 0 or max_output_bytes < 1:
        return {"error": "invalid_command_limits"}
    proc = None
    try:
        proc = subprocess.Popen(
            command, cwd=cwd, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            start_new_session=(os.name == "posix"),
        )
        buffers = {"stdout": bytearray(), "stderr": bytearray()}
        total = 0
        deadline = time.monotonic() + timeout
        with selectors.DefaultSelector() as selector:
            for stream, label in ((proc.stdout, "stdout"), (proc.stderr, "stderr")):
                os.set_blocking(stream.fileno(), False)
                selector.register(stream, selectors.EVENT_READ, label)
            while selector.get_map() or proc.poll() is None:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    _stop_command(proc)
                    return {"error": "command_timeout", "timeout_seconds": timeout}
                for key, _ in selector.select(min(remaining, 0.1)):
                    try:
                        chunk = os.read(key.fileobj.fileno(), min(65_536, max_output_bytes - total + 1))
                    except BlockingIOError:
                        continue
                    if not chunk:
                        selector.unregister(key.fileobj)
                        continue
                    total += len(chunk)
                    if total > max_output_bytes:
                        _stop_command(proc)
                        return {"error": "command_output_limit_exceeded", "max_output_bytes": max_output_bytes}
                    buffers[key.data].extend(chunk)
                if not selector.get_map() and proc.poll() is None:
                    time.sleep(min(remaining, 0.01))
        return {
            "returncode": proc.returncode,
            "stdout": buffers["stdout"].decode("utf-8", errors="replace").strip(),
            "stderr": buffers["stderr"].decode("utf-8", errors="replace").strip(),
        }
    except FileNotFoundError:
        return {"error": "executable_not_found"}
    except (OSError, ValueError):
        return {"error": "subprocess_failed"}
    finally:
        if proc is not None:
            if proc.poll() is None:
                _stop_command(proc)
            for stream in (proc.stdout, proc.stderr):
                if stream is not None:
                    stream.close()


def _detect_skills_root(explicit_path: str | None) -> str | None:
    if explicit_path and os.path.isdir(explicit_path):
        return os.path.abspath(explicit_path)

    env_path = os.getenv("SKILLS_ROOT")
    if env_path and os.path.isdir(env_path):
        return os.path.abspath(env_path)

    plugin_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    candidates = [os.path.join(plugin_root, "skills")]
    for p in candidates:
        if os.path.isdir(p):
            return os.path.abspath(p)
    return None


def _cleanup_old_temp_sessions(temp_root: str, *, keep: int, protect_dirs: set[str] | None = None) -> None:
    protect = {os.path.abspath(p) for p in (protect_dirs or set()) if p}
    try:
        entries: list[tuple[float, str]] = []
        for name in os.listdir(temp_root):
            if not isinstance(name, str) or not name.startswith(TEMP_SESSION_PREFIX):
                continue
            path = os.path.join(temp_root, name)
            if not os.path.isdir(path):
                continue
            abs_path = os.path.abspath(path)
            if abs_path in protect:
                continue
            try:
                mtime = os.path.getmtime(abs_path)
            except Exception:
                mtime = 0.0
            entries.append((mtime, abs_path))
        entries.sort(key=lambda x: x[0])
        if keep < 0:
            keep = 0
        excess = len(entries) - keep
        if excess <= 0:
            return
        for _, path in entries[:excess]:
            try:
                for _ in range(2):
                    try:
                        shutil.rmtree(path, ignore_errors=False)
                        break
                    except Exception:
                        time.sleep(0.1)
                else:
                    shutil.rmtree(path, ignore_errors=True)
            except Exception:
                continue
    except Exception:
        return


def _is_safe_module_name(name: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z0-9_.-]+", name or ""))


def _skill_contains_python_module(skill_path: str, module_name: str) -> bool:
    base = (module_name or "").split(".", 1)[0].strip()
    if not base:
        return False
    if not _is_safe_module_name(base):
        return False
    file_candidate = os.path.join(skill_path, base + ".py")
    if os.path.isfile(file_candidate):
        return True
    dir_candidate = os.path.join(skill_path, base)
    if not os.path.isdir(dir_candidate):
        return False
    init_candidate = os.path.join(dir_candidate, "__init__.py")
    if os.path.isfile(init_candidate):
        return True
    for _, _, files in os.walk(dir_candidate):
        if any(str(f).lower().endswith(".py") for f in files):
            return True
    return False


def _ensure_python_module(module_name: str, *, auto_install: bool, cwd: str) -> dict[str, Any]:
    if not module_name or not _is_safe_module_name(module_name):
        return {"ok": False, "error": "invalid module name", "module": module_name}
    try:
        installed = importlib.util.find_spec(module_name) is not None
    except (ModuleNotFoundError, ValueError):
        installed = False
    if installed:
        return {"ok": True, "module": module_name}
    if not auto_install:
        return {"ok": False, "error": "python module not found", "module": module_name}

    result = _run_bounded_command(
        [sys.executable, "-m", "pip", "install", module_name, "--no-input", "--disable-pip-version-check"],
        cwd=cwd, timeout=INSTALL_TIMEOUT_SECONDS,
    )
    if result.get("returncode") == 0:
        return {"ok": True, "module": module_name, "installed": True}
    return {"ok": False, "module": module_name, **result, "error": result.get("error", "pip install failed")}


def _resolve_executable(exe: str) -> str | None:
    e = str(exe or "").strip()
    if not e:
        return None
    from utils.skill_agent_paths import _is_abs_path

    if _is_abs_path(e):
        return e
    found = shutil.which(e)
    if found:
        return found
    if os.name == "nt":
        for ext in (".cmd", ".exe", ".bat"):
            found = shutil.which(e + ext)
            if found:
                return found
    return None


def _missing_executable_hint(exe: str) -> str:
    base = os.path.basename(str(exe or "")).lower()
    base = base.split(".", 1)[0]
    if base in {"node", "npm", "npx"}:
        return "Install Node.js in the plugin_daemon container and ensure node/npm/npx are available on PATH."
    return "Ensure the command is installed and available on PATH."
