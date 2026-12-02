"""Regression coverage for SDK streaming, complete exchanges, and delivery."""

from __future__ import annotations

import copy
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest

from dify_plugin.entities.model.llm import LLMResultChunk, LLMResultChunkDelta
from dify_plugin.entities.model.message import AssistantPromptMessage
from dify_plugin.entities.tool import ToolRuntime

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT))

from tools.antom_payment_assistant import AntomPaymentAssistantTool
from utils.skill_agent_storage import _get_history_storage_key, _get_session_dir_storage_key, _storage_set_json


class MemoryStorage:
    def __init__(self):
        self.values = {}

    def get(self, key):
        return self.values.get(key)

    def set(self, key, value):
        self.values[key] = value


def call(identifier, name, arguments):
    return {
        "id": identifier, "type": "function",
        "function": {"name": name, "arguments": json.dumps(arguments)},
    }


def result(calls=None, content=""):
    return SimpleNamespace(message={"content": content, "tool_calls": calls or []})


def sdk_chunk(calls, index):
    return LLMResultChunk(
        model="offline-model",
        delta=LLMResultChunkDelta(
            index=index, message=AssistantPromptMessage(content="", tool_calls=calls)
        ),
    )


class ModelProtocolTests(unittest.TestCase):
    def run_script(self, responses, *, memory_turns=12, max_steps=None, history_state=None):
        with tempfile.TemporaryDirectory(prefix="antom-protocol-test-") as temp:
            root = Path(temp)
            skill = root / "skills/antom-integration/SKILL.md"
            skill.parent.mkdir(parents=True)
            skill.write_bytes((PLUGIN_ROOT / "skills/antom-integration/SKILL.md").read_bytes())
            directory = root / "session"
            directory.mkdir()
            requests = []
            queue = list(responses)

            def invoke(**kwargs):
                requests.append(copy.deepcopy(kwargs["prompt_messages"]))
                response = queue.pop(0)
                if isinstance(response, Exception):
                    raise response
                return response

            session = SimpleNamespace(
                app_id="protocol-app", conversation_id="protocol-conversation",
                session_id="protocol-invocation", storage=MemoryStorage(),
                model=SimpleNamespace(llm=SimpleNamespace(invoke=invoke)),
            )
            session.storage.set(_get_session_dir_storage_key(session), str(directory).encode())
            self.last_storage = session.storage
            self.last_history_key = _get_history_storage_key(session)
            if history_state:
                _storage_set_json(session.storage, self.last_history_key, history_state)
            tool = AntomPaymentAssistantTool(
                runtime=ToolRuntime(credentials={}, user_id="test-user", session_id="test-session"),
                session=session,
            )
            emitted = list(tool._invoke({
                "query": "Prepare the requested integration example", "model": {},
                "skills_root": str(root / "skills"),
                "max_steps": max_steps if max_steps is not None else len(responses),
                "memory_turns": memory_turns, "history_turns": 2 if history_state else 0,
            }))
            text = "".join(m.message.text for m in emitted if m.type.value == "text")
            return requests, emitted, text

    def assert_valid_native_exchanges(self, messages):
        awaiting = set()
        for message in messages:
            if message.role.value == "tool":
                self.assertIn(message.tool_call_id, awaiting)
                awaiting.remove(message.tool_call_id)
            else:
                self.assertFalse(awaiting, "A tool batch was interrupted before all results arrived")
                if message.role.value == "assistant":
                    awaiting = {c.id for c in message.tool_calls}
        self.assertFalse(awaiting)

    def test_streamed_sdk_call_snapshots_execute_once(self):
        read = call("read", "get_skill_metadata", {"skill_name": "antom-integration"})
        context = call("context", "get_session_context", {})
        stream = iter([sdk_chunk([read], 0), sdk_chunk([read, context], 1)])
        requests, _, text = self.run_script([stream, result(content="Done")])
        self.assertEqual(text.count("Reading the skill guide"), 1)
        assistant = [m for m in requests[1] if getattr(m, "tool_calls", None)][0]
        self.assertEqual([c.id for c in assistant.tool_calls], ["read", "context"])
        self.assert_valid_native_exchanges(requests[1])

    def test_default_context_window_never_splits_parallel_tool_batches(self):
        responses = []
        for step in range(7):
            responses.append(result([
                call(f"{step}-{index}", "get_session_context", {}) for index in range(8)
            ]))
        responses.append(result(content="Done"))
        requests, _, _ = self.run_script(responses)
        self.assertEqual(len(requests), 8)
        self.assertLess(len(requests[-1]), 2 + 7 * 9)
        for request in requests:
            self.assert_valid_native_exchanges(request)
            self.assertEqual(request[0].role.value, "system")
            self.assertTrue(any(m.content == "Prepare the requested integration example" for m in request))

    def test_retry_instruction_follows_all_results_in_a_native_batch(self):
        invalid = call("invalid", "get_skill_metadata", {})
        valid = call("valid", "get_session_context", {})
        requests, _, _ = self.run_script([result([invalid, valid]), result(content="Done")], memory_turns=1)
        self.assert_valid_native_exchanges(requests[1])
        self.assertEqual([m.tool_call_id for m in requests[1] if m.role.value == "tool"], ["invalid", "valid"])

    def test_model_request_errors_are_explicit_redacted_and_not_retried(self):
        for error in (RuntimeError("PRIVATE-CREDENTIAL-SENTINEL"), TypeError("PRIVATE-CREDENTIAL-SENTINEL")):
            with self.subTest(error=type(error).__name__):
                requests, _, text = self.run_script([error], max_steps=5)
                self.assertEqual(len(requests), 1)
                self.assertIn("Model request failed", text)
                self.assertNotIn("PRIVATE-CREDENTIAL-SENTINEL", text)
                self.assertNotIn("No text or file output", text)

    def test_model_stream_errors_are_explicit_and_not_retried(self):
        def broken_stream():
            raise RuntimeError("PRIVATE-CREDENTIAL-SENTINEL")
            yield

        requests, _, text = self.run_script([broken_stream()], max_steps=5)
        self.assertEqual(len(requests), 1)
        self.assertIn("Model request failed", text)
        self.assertNotIn("PRIVATE-CREDENTIAL-SENTINEL", text)

    def test_normalized_direct_file_export_is_delivered_in_both_protocols(self):
        actions = [
            ("get_skill_metadata", {"skill_name": "antom-integration"}),
            ("write_temp_file", {"relative_path": "sample.txt", "content": "Example content"}),
            ("export_temp_file", {"temp_relative_path": " sample.txt ", "workspace_relative_path": " sample.txt "}),
        ]
        for native in (True, False):
            with self.subTest(native=native):
                responses = []
                for index, (name, arguments) in enumerate(actions):
                    responses.append(
                        result([call(str(index), name, arguments)]) if native else
                        result(content=json.dumps({"type": "tool", "name": name, "arguments": arguments}))
                    )
                responses.append(result(content="Done"))
                _, emitted, _ = self.run_script(responses)
                blobs = [m for m in emitted if m.type.value == "blob"]
                self.assertEqual(len(blobs), 1)
                self.assertEqual(blobs[0].message.blob, b"Example content")
                self.assertEqual(blobs[0].meta["filename"], "sample.txt")


if __name__ == "__main__":
    unittest.main()
