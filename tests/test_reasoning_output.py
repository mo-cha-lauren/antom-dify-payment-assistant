"""Synthetic provider-markup regressions; no real model reasoning fixtures."""

import json
import unittest

from dify_plugin.entities.model.llm import LLMResultChunk, LLMResultChunkDelta
from dify_plugin.entities.model.message import AssistantPromptMessage

import test_model_protocol as protocol
from utils.reasoning_filter import ReasoningStreamFilter, clean_model_text, clean_user_text
from utils.skill_agent_storage import _storage_get_json


HIDDEN = "SYNTHETIC-REASONING-SENTINEL"
MARKER = "<!--dify-deepseek-reasoning-->"


def streamed(text, size=1):
    return iter([
        LLMResultChunk(
            model="offline-model",
            delta=LLMResultChunkDelta(index=index, message=AssistantPromptMessage(content=text[index:index + size])),
        )
        for index in range(0, len(text), size)
    ])


class ReasoningFilterTests(unittest.TestCase):
    def test_every_split_holds_incomplete_tags_without_leaking(self):
        source = f"Intro. <think>{MARKER}{HIDDEN}</think>Answer."
        for split in range(len(source) + 1):
            with self.subTest(split=split):
                prefix = clean_model_text(source[:split], final=False)
                self.assertNotIn(HIDDEN, prefix)
                self.assertNotIn("<think>", prefix)
                self.assertTrue("Intro. Answer.".startswith(prefix))
                filter_ = ReasoningStreamFilter()
                actual = filter_.feed(source[:split]) + filter_.feed(source[split:]) + filter_.feed("", final=True)
                self.assertEqual(actual, "Intro. Answer.")
        self.assertEqual(clean_user_text(source), "Intro. Answer.")

    def test_unclosed_nested_blocks_and_standalone_provider_marker(self):
        samples = {
            f"Answer.<think>{HIDDEN}": "Answer.",
            f"<THINK>{HIDDEN}<think>nested</think>tail</THINK>Answer.": "Answer.",
            f"{MARKER}{HIDDEN}</think>Answer.": "Answer.",
            f"<think>{HIDDEN}</think>First.<think>second</think> Last.": "First. Last.",
        }
        for source, expected in samples.items():
            self.assertEqual(clean_user_text(source), expected)

    def test_normal_body_and_protocol_arguments_are_preserved(self):
        ordinary = 'I think 2 < 3.\n<div>Example</div>\n```json\n{"ok": true}\n```'
        self.assertEqual(clean_user_text(ordinary), ordinary)
        action = json.dumps({"type": "tool", "name": "write_temp_file", "arguments": {
            "relative_path": "example.html", "content": "<think>literal example</think>",
        }})
        self.assertEqual(clean_model_text(action, preserve_protocol=True), action)


class ReasoningOutputTests(unittest.TestCase):
    def run_script(self, *args, **kwargs):
        self.runner = protocol.ModelProtocolTests()
        return self.runner.run_script(*args, **kwargs)

    def assert_clean(self, text):
        self.assertNotIn(HIDDEN, text)
        self.assertNotIn("<think>", text)
        self.assertNotIn("</think>", text)
        self.assertNotIn("dify-deepseek-reasoning", text)
        self.assertNotIn("Antom_Skill_Agent", text)

    def test_real_sdk_character_chunks_only_show_answer_and_save_clean_history(self):
        source = f"<think>\n{MARKER}{HIDDEN}\n</think>\n【Antom_Skill_Agent】\nAnswer is ready."
        _, emitted, text = self.run_script([streamed(source)])
        self.assertEqual(text.strip(), "Answer is ready.")
        for message in emitted:
            if message.type.value == "text":
                self.assert_clean(message.message.text)
        history = _storage_get_json(self.runner.last_storage, self.runner.last_history_key)
        self.assertEqual(history["turns"][-1]["assistant"], "Answer is ready.")

    def test_native_nonstream_reasoning_does_not_hide_tool_calls(self):
        metadata = protocol.call("guide", "get_skill_metadata", {"skill_name": "antom-integration"})
        requests, _, text = self.run_script([
            protocol.result([metadata], f"<think>{MARKER}{HIDDEN}</think>"),
            protocol.result(content=f"<think>{HIDDEN}</think>Answer."),
        ])
        self.assertIn("Reading the skill guide", text)
        self.assertIn("Answer.", text)
        self.assertNotIn("✅", text)
        self.assert_clean(text)
        assistant = next(m for m in requests[1] if getattr(m, "tool_calls", None))
        self.assertEqual(assistant.content, "")
        self.assertEqual(assistant.tool_calls[0].id, "guide")

    def test_json_final_is_decoded_before_answer_cleaning(self):
        payload = json.dumps({"type": "final", "content": f"<think>{MARKER}{HIDDEN}</think>Answer."})
        for response in (protocol.result(content=payload), streamed(payload)):
            _, _, text = self.run_script([response])
            self.assertEqual(text.strip(), "Answer.")
            self.assert_clean(text)
            self.assertNotIn('"type"', text)

    def test_json_tool_ignores_reasoning_json_and_preserves_literal_arguments(self):
        guide = {"type": "tool", "name": "get_skill_metadata", "arguments": {"skill_name": "antom-integration"}}
        literal = "<think>literal code, not provider reasoning</think>"
        write = {"type": "tool", "name": "write_temp_file", "arguments": {"relative_path": "example.txt", "content": literal}}
        fake = json.dumps({"type": "final", "content": HIDDEN})
        requests, _, text = self.run_script([
            streamed(f"<think>{fake}</think>" + json.dumps(guide)),
            streamed(f"<think>{HIDDEN}</think>" + json.dumps(write)),
            protocol.result(content="Done."),
        ])
        self.assert_clean(text)
        self.assertNotIn('"type"', text)
        recorded = [json.loads(m.content) for m in requests[-1] if m.role.value == "assistant" and m.content.startswith('{')]
        self.assertEqual(recorded[-1]["arguments"]["content"], literal)

    def test_native_stream_keeps_calls_and_literal_code_arguments(self):
        literal = "<think>literal code</think>"
        guide = protocol.call("guide", "get_skill_metadata", {"skill_name": "antom-integration"})
        write = protocol.call("write", "write_temp_file", {"relative_path": "example.txt", "content": literal})
        chunks = list(streamed(f"<think>{MARKER}{HIDDEN}</think>"))
        chunks.append(protocol.sdk_chunk([write], len(chunks)))
        requests, _, text = self.run_script([
            protocol.result([guide]), iter(chunks), protocol.result(content="Done."),
        ])
        self.assert_clean(text)
        assistant = next(m for m in requests[-1] if getattr(m, "tool_calls", None) and m.tool_calls[0].id == "write")
        self.assertEqual(json.loads(assistant.tool_calls[0].function.arguments)["content"], literal)
        self.assertEqual(assistant.content, "")

    def test_plain_markdown_body_is_not_dropped_when_streaming(self):
        answer = 'I think 2 < 3.\n<div>Example</div>\n```json\n{"ok": true}\n```'
        _, _, text = self.run_script([streamed(answer)])
        self.assertEqual(text.strip(), answer)

    def test_unclosed_reasoning_never_becomes_user_or_history_output(self):
        for source in (f"Answer.<think>{HIDDEN}", f"<think>{HIDDEN}"):
            _, _, text = self.run_script([streamed(source)])
            self.assert_clean(text)
            history = _storage_get_json(self.runner.last_storage, self.runner.last_history_key)
            self.assert_clean(history["turns"][-1]["assistant"])
            if source.startswith("Answer."):
                self.assertEqual(text.strip(), "Answer.")

    def test_legacy_assistant_history_is_sanitized_before_model_reuse(self):
        requests, _, text = self.run_script([protocol.result(content="New answer.")], history_state={"turns": [{
            "user": "Earlier question", "assistant": f"<think>{HIDDEN}</think>Previous answer.",
        }]})
        previous = [m.content for m in requests[0] if m.role.value == "assistant"]
        self.assertEqual(previous, ["Previous answer."])
        self.assert_clean(text)


if __name__ == "__main__":
    unittest.main()
