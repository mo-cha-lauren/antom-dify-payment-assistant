"""Offline behavior checks using the real Dify SDK and a scripted model.

No merchant services, generated commands, payment APIs, or network are used.
Run with: python -m unittest discover -s tests -v
"""

from __future__ import annotations

import contextlib
import copy
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

import yaml
from dify_plugin.entities.tool import ToolRuntime

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT))

from tools.antom_payment_assistant import AntomPaymentAssistantTool
from utils.antom_prompt import build_system_prompt
from utils.skill_agent_debug import _dbg
from utils.skill_agent_runtime import _AgentRuntime
from utils.skill_agent_storage import (
    _get_history_storage_key,
    _get_resume_storage_key,
    _get_session_dir_storage_key,
    _get_session_storage_id,
)
from utils.tools import _parse_tool_call

_spec = importlib.util.spec_from_file_location(
    "sync_integration_skill", PLUGIN_ROOT / "scripts/sync_integration_skill.py"
)
sync = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sync)

SKILL = (PLUGIN_ROOT / "skills/antom-integration/SKILL.md").read_text(encoding="utf-8")


class _RuntimeFixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="antom-dify-test-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.skills = self.root / "skills"
        self.skill = self.skills / "antom-integration/SKILL.md"
        self.skill.parent.mkdir(parents=True)
        self.skill.write_text(SKILL, encoding="utf-8")
        self.session_dir = self.root / "session"
        self.session_dir.mkdir()
        self.runtime = _AgentRuntime(
            skills_root=str(self.skills), session_dir=str(self.session_dir),
            max_steps=8, memory_turns=4,
        )


class RuntimeTests(_RuntimeFixture):
    def test_skill_only_directory_can_generate_and_export_zip(self):
        index = self.runtime.load_skills_index()
        self.assertEqual([s["name"] for s in index["skills"]], ["antom-integration"])
        self.assertEqual(self.runtime.get_skill_metadata("antom-integration")["skill_md"], SKILL)
        self.assertEqual(list(self.skill.parent.iterdir()), [self.skill])
        self.assertNotIn("error", self.runtime.write_temp_file("sample/README.md", "Local example"))
        self.assertEqual(self.runtime.read_temp_file("sample/README.md")["content"], "Local example")
        exported = self.runtime.export_temp_file(
            temp_relative_path="sample/README.md", workspace_relative_path="README.md"
        )
        self.assertEqual(Path(exported["source"]).read_text(), "Local example")
        archive = self.runtime.create_zip_archive("sample.zip")
        with zipfile.ZipFile(archive["path"]) as zf:
            self.assertEqual(zf.namelist(), ["sample/README.md"])
            self.assertEqual(zf.read("sample/README.md"), b"Local example")

    def test_unread_skill_blocks_file_generation(self):
        result = self.runtime.write_temp_file("sample.py", "print('example')")
        self.assertEqual(result["error"], "skill_md_required")
        self.assertFalse((self.session_dir / "sample.py").exists())

    def test_skill_read_is_complete_beyond_legacy_12000_char_limit(self):
        content = "---\nname: antom-integration\n---\n" + "reference\n" * 1800 + "TAIL SAFETY RULE"
        self.skill.write_text(content, encoding="utf-8")
        result = self.runtime.get_skill_metadata("antom-integration")
        self.assertEqual(result["skill_md"], content)
        self.assertTrue(result["skill_md"].endswith("TAIL SAFETY RULE"))

    def test_failed_read_never_authorizes_writes_and_revokes_old_read(self):
        invalid_documents = [
            (b"", "skill_md_empty"),
            (b"x" * 256_001, "skill_md_too_large"),
            (b"\xff\xfe", "skill_md_unreadable"),
            (None, "SKILL.md not found"),
        ]
        for content, expected in invalid_documents:
            with self.subTest(expected=expected):
                self.skill.write_text(SKILL, encoding="utf-8")
                self.runtime.get_skill_metadata("antom-integration")
                self.assertTrue(self.runtime.has_skill_metadata("antom-integration"))
                if content is None:
                    self.skill.unlink()
                else:
                    self.skill.write_bytes(content)
                result = self.runtime.get_skill_metadata("antom-integration")
                self.assertEqual(result["error"], expected)
                self.assertFalse(self.runtime.has_skill_metadata("antom-integration"))
                self.assertEqual(self.runtime.write_temp_file("blocked.txt", "x")["error"], "skill_md_required")
                self.assertFalse((self.session_dir / "blocked.txt").exists())

    def test_zip_path_cannot_escape_session(self):
        self.runtime.get_skill_metadata("antom-integration")
        self.runtime.write_temp_file("README.md", "example")
        outside = self.root / "outside.zip"
        for name in ("../outside.zip", str(outside)):
            with self.subTest(name=name):
                result = self.runtime.create_zip_archive(name)
                self.assertIn("error", result)
                self.assertFalse(outside.exists())

    def test_zip_does_not_read_symlinked_external_file(self):
        outside = self.root / "private-example.txt"
        outside.write_text("EXTERNAL FILE SENTINEL")
        (self.session_dir / "linked.txt").symlink_to(outside)
        result = self.runtime.create_zip_archive("example.zip")
        self.assertIn("error", result)
        archive = self.session_dir / "example.zip"
        if archive.exists():
            with zipfile.ZipFile(archive) as zf:
                self.assertNotIn("linked.txt", zf.namelist())


class MemoryStorage:
    def __init__(self):
        self.values = {}

    def get(self, key):
        return self.values.get(key)

    def set(self, key, value):
        self.values[key] = value


class ModelPathTests(_RuntimeFixture):
    """Exercise both supported model protocols without invoking a command."""

    def run_model_path(self, native, include_read=True, typed_tools=True, zip_name="sample.zip", session_mode="persisted"):
        actions = []
        if include_read:
            actions.append(("get_skill_metadata", {"skill_name": "antom-integration"}))
        actions.extend([
            ("write_temp_file", {"relative_path": "sample/README.md", "content": "Join: https://s.antom.com/joinDify"}),
            ("create_zip_archive", {"output_name": zip_name}),
        ])
        responses = []
        for i, (name, args) in enumerate(actions):
            if native:
                msg = {"content": "", "tool_calls": [{
                    "id": f"call-{i}", "type": "function",
                    "function": {"name": name, "arguments": json.dumps(args)},
                }]}
            else:
                msg = {"content": json.dumps({"type": "tool", "name": name, "arguments": args})}
            responses.append(SimpleNamespace(message=msg))
        responses.append(SimpleNamespace(message={"content": json.dumps({"type": "final", "content": "Example prepared; no merchant test performed."})}))
        calls = []

        def invoke(**kwargs):
            if not typed_tools and "tools" in kwargs:
                raise TypeError("tools are not supported")
            calls.append(copy.deepcopy(kwargs))
            return responses.pop(0)

        session = SimpleNamespace(
            app_id="test-app", endpoint_id="test-endpoint", conversation_id="test-conversation",
            session_id="test-invocation", storage=MemoryStorage(),
            model=SimpleNamespace(llm=SimpleNamespace(invoke=invoke)),
        )
        if session_mode == "persisted":
            session.storage.set(_get_session_dir_storage_key(session), str(self.session_dir).encode())
        elif session_mode in {"resume", "decline"}:
            session.storage.set(_get_resume_storage_key(session), json.dumps({
                "pending": True, "session_dir": str(self.session_dir), "original_query": "Prepare an example",
            }).encode())
        tool = AntomPaymentAssistantTool(
            runtime=ToolRuntime(credentials={}, user_id="test-user", session_id="test-session"),
            session=session,
        )
        # A scripted model may never execute shell or merchant operations.
        real_mkdtemp = tempfile.mkdtemp

        def create_session(**kwargs):
            if session_mode != "new":
                raise AssertionError("Reusable or declined session must not allocate a new directory")
            # Exercise exclusive creation without leaving files in shared /tmp.
            return real_mkdtemp(prefix=kwargs["prefix"], dir=self.root)

        with patch.object(_AgentRuntime, "run_temp_command", side_effect=AssertionError("command execution prohibited")), \
             patch.object(_AgentRuntime, "run_skill_command", side_effect=AssertionError("command execution prohibited")), \
             patch("tools.antom_payment_assistant.tempfile.mkdtemp", side_effect=create_session) as allocator:
            messages = list(tool._invoke({
                "query": {"resume": "yes", "decline": "no"}.get(session_mode, "Prepare a small local integration example"), "model": {},
                "skills_root": str(self.skills), "max_steps": 6, "history_turns": 0,
            }))
        self.last_allocation_count = allocator.call_count
        self.last_session = session
        return calls, messages

    def assert_delivered_project(self, calls, messages, filename="sample.zip"):
        blobs = [m for m in messages if m.type.value == "blob"]
        self.assertEqual(len(blobs), 1)
        self.assertEqual(blobs[0].meta["filename"], filename)
        with zipfile.ZipFile(io.BytesIO(blobs[0].message.blob)) as zf:
            self.assertEqual(zf.namelist(), ["sample/README.md"])
            self.assertIn(b"https://s.antom.com/joinDify", zf.read("sample/README.md"))
        transcript = "\n".join(str(m.content) for c in calls for m in c["prompt_messages"])
        self.assertIn("# Security Red Lines", transcript)
        self.assertNotIn("TEMPLATES.md", transcript)
        self.assertNotIn("TROUBLESHOOTING.md", transcript)
        self.assertNotIn("api-metadata.json", transcript)

    def test_native_model_tool_call_path_delivers_skill_only_project(self):
        self.assert_delivered_project(*self.run_model_path(native=True))

    def test_json_fallback_without_model_tools_delivers_skill_only_project(self):
        self.assert_delivered_project(*self.run_model_path(native=False, typed_tools=False))

    def test_both_model_paths_cannot_bypass_skill_read(self):
        for native in (True, False):
            with self.subTest(native=native):
                calls, _ = self.run_model_path(native=native, include_read=False)
                self.assertFalse((self.session_dir / "sample/README.md").exists())
                transcript = "\n".join(str(m.content) for c in calls for m in c["prompt_messages"])
                self.assertIn("skill_md_required", transcript)

    def test_normalized_zip_path_is_delivered_in_both_model_protocols(self):
        for native in (True, False):
            with self.subTest(native=native):
                calls, messages = self.run_model_path(native=native, zip_name="  bundles/report.zip  ")
                self.assert_delivered_project(calls, messages, filename="report.zip")

    def test_new_sessions_allocate_distinct_exclusive_directories(self):
        directories = []
        for _ in range(2):
            self.assert_delivered_project(*self.run_model_path(native=True, session_mode="new"))
            self.assertEqual(self.last_allocation_count, 1)
            directories.append(self.last_session.storage.get(_get_session_dir_storage_key(self.last_session)).decode())
        self.assertNotEqual(directories[0], directories[1])
        for directory in directories:
            self.assertTrue((Path(directory) / "sample.zip").is_file())

    def test_persisted_and_resumed_sessions_reuse_existing_directory(self):
        for mode in ("persisted", "resume"):
            with self.subTest(mode=mode):
                self.assert_delivered_project(*self.run_model_path(native=True, session_mode=mode))
                self.assertEqual(self.last_allocation_count, 0)
                self.assertEqual(self.last_session.storage.get(_get_session_dir_storage_key(self.last_session)).decode(), str(self.session_dir))

    def test_declined_resume_never_calls_model_or_creates_session(self):
        calls, messages = self.run_model_path(native=True, session_mode="decline")
        self.assertEqual(calls, [])
        self.assertEqual(self.last_allocation_count, 0)
        self.assertTrue(messages)


class SessionAndLoggingTests(unittest.TestCase):
    def test_conversation_keys_are_stable_and_scoped(self):
        base = {"app_id": "app-1", "endpoint_id": "endpoint-1", "conversation_id": "chat-1", "session_id": "run-1"}
        key = _get_session_storage_id(base)
        self.assertTrue(key.startswith("v2:"))
        self.assertEqual(key, _get_session_storage_id({**base, "session_id": "run-2"}))
        for field, other in (("app_id", "app-2"), ("endpoint_id", "endpoint-2"), ("conversation_id", "chat-2")):
            with self.subTest(field=field):
                self.assertNotEqual(key, _get_session_storage_id({**base, field: other}))
        self.assertEqual(len({_get_history_storage_key(base), _get_resume_storage_key(base), _get_session_dir_storage_key(base)}), 3)

    def test_invocation_without_conversation_is_not_shared(self):
        self.assertNotEqual(_get_session_storage_id({"session_id": "one"}), _get_session_storage_id({"session_id": "two"}))
        self.assertNotEqual(_get_session_storage_id({"conversation_id": "same"}), _get_session_storage_id({"session_id": "same"}))

    def test_missing_ids_use_stable_per_object_ephemeral_key(self):
        for first, second in (({}, {}), (SimpleNamespace(), SimpleNamespace())):
            with self.subTest(kind=type(first).__name__):
                key = _get_session_storage_id(first)
                self.assertEqual(key, _get_session_storage_id(first))
                self.assertNotEqual(key, _get_session_storage_id(second))
                self.assertNotIn("global", key)

    def test_debug_default_is_silent_and_opt_in_excludes_values(self):
        payload = 'tool_call args={"private_key":"SENSITIVE-SENTINEL"} result=/private/path'
        for value, expected in ((None, ""), ("1", "[skill][debug] tool_call\n")):
            with self.subTest(debug=value), patch.dict(os.environ, {}, clear=False):
                if value is None:
                    os.environ.pop("ANTOM_PLUGIN_DEBUG", None)
                else:
                    os.environ["ANTOM_PLUGIN_DEBUG"] = value
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    _dbg(payload)
                self.assertEqual(output.getvalue(), expected)

    def test_malformed_native_arguments_never_log_payload(self):
        for raw in ('{"private_key":"SENSITIVE-SENTINEL"', ["SENSITIVE-SENTINEL"]):
            with self.subTest(raw_type=type(raw).__name__):
                output = io.StringIO()
                with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
                    result = _parse_tool_call({"id": "x", "function": {"name": "write_temp_file", "arguments": raw}})
                self.assertEqual(result, ("x", "write_temp_file", {}))
                self.assertNotIn("SENSITIVE-SENTINEL", output.getvalue())


class SyncAndMetadataTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="antom-skill-sync-test-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "source"
        self.source_skill = self.source / sync.SKILL_PATH
        self.source_skill.parent.mkdir(parents=True)
        # Reconstruct the immutable public source, then verify its pinned digest.
        self.original = SKILL.replace(sync.DIFY_ONBOARDING, "", 1).encode()
        self.source_skill.write_bytes(self.original)
        self.license = (PLUGIN_ROOT / "skills/antom-integration/LICENSE").read_bytes()
        (self.source / "LICENSE").write_bytes(self.license)
        self.output = self.root / "output"
        self.output.mkdir()

    def run_sync(self, check=False):
        args = ["sync_integration_skill.py", "--source-dir", str(self.source)]
        if check:
            args.append("--check")
        captured = io.StringIO()
        with patch.object(sync, "PLUGIN_ROOT", self.output), patch.object(sys, "argv", args), \
             patch.object(sync, "urlopen", side_effect=AssertionError("offline test")), \
             contextlib.redirect_stdout(captured), contextlib.redirect_stderr(captured):
            result = sync.main()
        return result, captured.getvalue()

    def test_offline_sync_preserves_upstream_body_and_records_hashes(self):
        self.assertEqual(self.run_sync()[0], 0)
        self.assertEqual(self.run_sync(check=True)[0], 0)
        adapted = (self.output / sync.SKILL_PATH).read_bytes()
        self.assertEqual(adapted.decode().replace(sync.DIFY_ONBOARDING, "", 1).encode(), self.original)
        lock = json.loads((self.output / "skill-source.json").read_text())
        self.assertEqual(lock["upstream"]["revision"], "e8a1bca42be67cfaf3a884f074e395e20171615f")
        self.assertEqual(lock["upstream"]["skill_sha256"], sync.digest(self.original))
        self.assertEqual(lock["upstream"]["license_sha256"], sync.digest(self.license))
        self.assertEqual(lock["adaptation"]["skill_sha256"], sync.digest(adapted))
        self.assertEqual(lock["adaptation"]["registration_url"], "https://s.antom.com/joinDify")
        self.assertEqual((self.output / "skills/antom-integration/LICENSE").read_bytes(), self.license)

    def test_changed_upstream_document_is_rejected_before_output(self):
        self.source_skill.write_bytes(self.original + b"\nAltered payment guidance\n")
        result, message = self.run_sync()
        self.assertEqual(result, 1)
        self.assertIn("Pinned upstream digest does not match", message)
        self.assertEqual(list(self.output.iterdir()), [])

    def test_changed_upstream_license_is_rejected(self):
        (self.source / "LICENSE").write_text("Different license")
        self.assertEqual(self.run_sync()[0], 1)
        self.assertEqual(list(self.output.iterdir()), [])

    def test_check_detects_adapted_body_changes_without_overwriting(self):
        self.assertEqual(self.run_sync()[0], 0)
        target = self.output / sync.SKILL_PATH
        modified = target.read_bytes() + b"\nModified local payment knowledge\n"
        target.write_bytes(modified)
        self.assertEqual(self.run_sync(check=True)[0], 1)
        self.assertEqual(target.read_bytes(), modified)

    def test_output_symlink_cannot_write_outside_plugin(self):
        outside = self.root / "outside"
        outside.mkdir()
        (self.output / "skills").symlink_to(outside, target_is_directory=True)
        self.assertEqual(self.run_sync()[0], 1)
        self.assertEqual(list(outside.iterdir()), [])

    def test_online_source_is_pinned_https_and_redirects_are_rejected(self):
        expected_url = f"https://raw.githubusercontent.com/ant-intl/antom-ai-tools/{sync.REVISION}/{sync.SKILL_PATH}"
        response = unittest.mock.MagicMock()
        response.__enter__.return_value = response
        response.geturl.return_value = "https://example.invalid/redirect"
        with patch.object(sync, "urlopen", return_value=response) as open_url:
            with self.assertRaisesRegex(ValueError, "Unexpected redirect"):
                sync.source_bytes(sync.SKILL_PATH, sync.SKILL_SHA256, None)
        self.assertEqual(open_url.call_args.args[0].full_url, expected_url)
        self.assertNotIn("context", open_url.call_args.kwargs)
        response.read.assert_not_called()

    def test_package_contract_has_antom_publisher_and_dify_onboarding(self):
        manifest = yaml.safe_load((PLUGIN_ROOT / "manifest.yaml").read_text())
        provider = yaml.safe_load((PLUGIN_ROOT / "provider/antom_payment_assistant.yaml").read_text())
        tool = yaml.safe_load((PLUGIN_ROOT / "tools/antom_payment_assistant.yaml").read_text())
        self.assertEqual(manifest["author"], "antom")
        self.assertEqual(provider["identity"]["author"], "antom")
        self.assertEqual(tool["identity"]["author"], "antom")
        for description in (manifest["description"], provider["identity"]["description"], tool["description"]["human"]):
            for language in ("en_US", "zh_Hans"):
                self.assertIn("https://s.antom.com/joinDify", description[language])

    def test_host_prompt_keeps_registration_optional_and_does_not_claim_cli_access(self):
        prompt = build_system_prompt(
            session_dir="/test/session", skills_root="/test/skills", skills_index={},
            client_id="", antom_public_key="", gateway_url="",
        )
        self.assertIn("https://s.antom.com/joinDify", prompt)
        self.assertIn("Do not require registration", prompt)
        self.assertIn("does not provide an authenticated", prompt)
        self.assertIn("merchant's own environment", prompt)
        self.assertNotIn("https://open-na-global.alipay.com", prompt)


if __name__ == "__main__":
    unittest.main()
