"""Local-only regressions for file boundaries and bounded command execution.

The child programs below are fixed benign test fixtures. No model-generated
commands, dependency installs, network requests, or merchant services are used.
"""

from __future__ import annotations

import os
from pathlib import Path
import signal
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT))

# Exercise subprocess behavior with the same SDK initialization as the plugin.
import dify_plugin  # noqa: F401

from utils.skill_agent_exec import (
    INSTALL_TIMEOUT_SECONDS,
    _ensure_python_module,
    _run_bounded_command,
)
from utils.skill_agent_runtime import _AgentRuntime
from utils.tools import _safe_join


class FileExecutionBoundaries(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix=".boundary-fixture-", dir=Path(__file__).parent)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.session = self.root / "session"
        self.session.mkdir()
        self.outside = self.root / "outside"
        self.outside.mkdir()
        self.sentinel = self.outside / "dummy.txt"
        self.sentinel.write_text("LOCAL_SENTINEL", encoding="utf-8")
        self.runtime = _AgentRuntime(
            skills_root=str(PLUGIN_ROOT / "skills"), session_dir=str(self.session),
            max_steps=8, memory_turns=4,
        )
        self.runtime.get_skill_metadata("antom-integration")

    def test_file_helpers_reject_leaf_parent_and_dangling_symlinks(self):
        (self.session / "leaf.txt").symlink_to(self.sentinel)
        (self.session / "parent").symlink_to(self.outside, target_is_directory=True)
        (self.session / "dangling.txt").symlink_to(self.outside / "new.txt")
        for name in ["leaf.txt", "parent/dummy.txt", "dangling.txt"]:
            with self.subTest(path=name):
                self.assertIn("error", self.runtime.read_temp_file(name))
                self.assertIn("error", self.runtime.export_temp_file(
                    temp_relative_path=name, workspace_relative_path="result.txt"
                ))
                self.assertIn("error", self.runtime.write_temp_file(name, "CHANGED"))
        self.assertEqual(self.sentinel.read_text(), "LOCAL_SENTINEL")
        self.assertFalse((self.outside / "new.txt").exists())

    def test_in_root_symlink_is_rejected_but_system_root_alias_is_supported(self):
        inside = self.session / "inside.txt"
        inside.write_text("example")
        (self.session / "alias.txt").symlink_to(inside)
        with self.assertRaises(ValueError):
            _safe_join(str(self.session), "alias.txt")
        # Model /tmp -> /private/tmp without depending on the host OS layout.
        root_alias = self.root / "root-alias"
        root_alias.symlink_to(self.root, target_is_directory=True)
        result = _safe_join(str(root_alias / "session"), "inside.txt")
        self.assertEqual(Path(result).read_text(), "example")

    def test_normal_read_write_export_preserve_normalized_path(self):
        self.assertNotIn("error", self.runtime.write_temp_file("app/README.md", "example"))
        self.assertEqual(self.runtime.read_temp_file("app/README.md")["content"], "example")
        result = self.runtime.export_temp_file(
            temp_relative_path=" app/README.md ", workspace_relative_path="README.md"
        )
        self.assertEqual(result["relative_path"], "app/README.md")
        self.assertEqual(Path(result["source"]).read_text(), "example")

    def test_skill_index_and_metadata_reject_file_and_directory_symlinks(self):
        skills = self.root / "skills"
        safe = skills / "safe"
        leaf = skills / "leaf"
        safe.mkdir(parents=True)
        leaf.mkdir()
        (safe / "SKILL.md").write_text("---\nname: safe\n---\nSafe skill.")
        leaf_md = leaf / "SKILL.md"
        leaf_md.write_text("---\nname: leaf\n---\nOriginal skill.")
        runtime = _AgentRuntime(
            skills_root=str(skills), session_dir=str(self.session),
            max_steps=8, memory_turns=4,
        )
        self.assertNotIn("error", runtime.get_skill_metadata("leaf"))
        self.assertTrue(runtime.has_skill_metadata("leaf"))
        leaf_md.rename(leaf / "original.md")
        leaf_md.symlink_to(self.sentinel)
        (skills / "directory-link").symlink_to(safe, target_is_directory=True)

        self.assertEqual([item["folder"] for item in runtime.load_skills_index()["skills"]], ["safe"])
        for name in ("leaf", "directory-link"):
            with self.subTest(skill=name):
                self.assertEqual(runtime.get_skill_metadata(name), {"error": "invalid_skill_path"})
                self.assertFalse(runtime.has_skill_metadata(name))
        self.assertIn("Safe skill.", runtime.get_skill_metadata("safe")["skill_md"])

    @unittest.skipUnless(hasattr(os, "mkfifo"), "requires POSIX named pipes")
    def test_write_and_zip_reject_special_files_without_opening_them(self):
        os.mkfifo(self.session / "pipe")
        self.assertIn("error", self.runtime.write_temp_file("pipe", "example"))
        self.assertIn("error", self.runtime.create_zip_archive("example.zip"))

    def test_command_runner_captures_stdout_and_stderr(self):
        result = _run_bounded_command(
            [sys.executable, "-c", "import sys; print('output'); sys.stderr.write('diagnostic\\n')"],
            cwd=str(self.session), timeout=3,
        )
        self.assertEqual(result, {"returncode": 0, "stdout": "output", "stderr": "diagnostic"})

    def test_command_timeout_does_not_return_arguments_or_partial_output(self):
        started = time.monotonic()
        result = _run_bounded_command(
            [sys.executable, "-c", "import time; print('PRIVATE_FIXTURE', flush=True); time.sleep(10)"],
            cwd=str(self.session), timeout=0.2,
        )
        self.assertEqual(result["error"], "command_timeout")
        self.assertNotIn("PRIVATE_FIXTURE", str(result))
        self.assertLess(time.monotonic() - started, 3)

    def test_output_limit_stops_process_while_reading(self):
        result = _run_bounded_command(
            [sys.executable, "-c", "import os; os.write(1, b'x' * 100000); os.write(2, b'y' * 100000)"],
            cwd=str(self.session), timeout=3, max_output_bytes=4096,
        )
        self.assertEqual(result, {"error": "command_output_limit_exceeded", "max_output_bytes": 4096})

    @unittest.skipUnless(os.name == "posix", "requires POSIX process groups")
    def test_timeout_kills_child_after_group_leader_exits(self):
        pid_file = self.root / "child.pid"
        survived = self.root / "child-survived.txt"
        child = (
            "import os,signal,sys,time; from pathlib import Path; "
            "signal.signal(signal.SIGTERM, signal.SIG_IGN); "
            "Path(sys.argv[1]).write_text(str(os.getpid())); "
            "time.sleep(1.2); Path(sys.argv[2]).write_text('survived'); time.sleep(10)"
        )
        leader = "import subprocess,sys; subprocess.Popen([sys.executable, '-c', sys.argv[1], sys.argv[2], sys.argv[3]])"
        try:
            result = _run_bounded_command(
                [sys.executable, "-c", leader, child, str(pid_file), str(survived)],
                cwd=str(self.session), timeout=0.5,
            )
            self.assertTrue(pid_file.exists(), "child fixture did not start")
            self.assertEqual(result["error"], "command_timeout")
            time.sleep(1.3)
            self.assertFalse(survived.exists(), "descendant survived process-group cleanup")
        finally:
            if pid_file.exists():
                try:
                    os.kill(int(pid_file.read_text()), signal.SIGKILL)
                except ProcessLookupError:
                    pass

    def test_both_command_entrypoints_use_bounded_helper(self):
        expected = {"error": "command_timeout", "timeout_seconds": 60}
        with patch("utils.skill_agent_runtime._run_bounded_command", return_value=expected) as runner:
            self.assertEqual(self.runtime.run_temp_command(command=["python", "-c", "pass"]), expected)
            self.assertEqual(self.runtime.run_skill_command(skill_name="antom-integration", command=["python", "-c", "pass"]), expected)
        self.assertEqual(runner.call_count, 2)

    def test_install_uses_bounded_helper_without_running_pip(self):
        with patch("utils.skill_agent_exec.importlib.util.find_spec", return_value=None), patch(
            "utils.skill_agent_exec._run_bounded_command", return_value={"error": "command_timeout"}
        ) as runner:
            result = _ensure_python_module("fixture_module", auto_install=True, cwd=str(self.session))
        self.assertEqual(runner.call_args.kwargs["timeout"], INSTALL_TIMEOUT_SECONDS)
        self.assertEqual(result, {"ok": False, "module": "fixture_module", "error": "command_timeout"})


if __name__ == "__main__":
    unittest.main()
