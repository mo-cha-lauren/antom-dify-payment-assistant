"""Exercise both model dispatch paths through the real SDK and a fake HTTP transport."""

import json
import unittest
from unittest.mock import Mock, patch
from urllib.error import URLError

import test_documentation as docs
import test_model_protocol as protocol


def response(native, identifier, name, arguments):
    if native:
        return iter([protocol.sdk_chunk([protocol.call(identifier, name, arguments)], 0)])
    return protocol.result(content=json.dumps({"type": "tool", "name": name, "arguments": arguments}))


def tool_results(messages, native):
    if native:
        return [json.loads(m.content) for m in messages if m.role.value == "tool"]
    return [json.loads(m.content.removeprefix("TOOL_RESULT\n"))["result"]
            for m in messages if isinstance(m.content, str) and m.content.startswith("TOOL_RESULT\n")]


class DocumentationProtocolTests(unittest.TestCase):
    def test_question_can_read_document_after_skill_without_shell_or_file_listing(self):
        for native in (True, False):
            with self.subTest(native=native):
                opener = Mock()
                opener.open.return_value = docs.Response()
                script = [
                    response(native, "early", "fetch_documentation", {"url": docs.GUIDE}),
                    response(native, "guide", "get_skill_metadata", {"skill_name": "antom-integration"}),
                    response(native, "doc", "fetch_documentation", {"url": docs.GUIDE}),
                    protocol.result(content="Reference answer."),
                ]
                with patch("utils.documentation.build_opener", return_value=opener), patch(
                    "subprocess.Popen", side_effect=AssertionError("commands are not needed")
                ), patch("shutil.which", return_value=None):
                    requests, _, text = protocol.ModelProtocolTests().run_script(script)
                results = tool_results(requests[-1], native)
                self.assertEqual(results[0]["error"], "skill_md_required")
                self.assertEqual(results[-1]["content"], "# Reference\nPublic instructions.")
                self.assertEqual(opener.open.call_count, 1)
                self.assertIn("Reference answer.", text)
                self.assertNotIn("✅", text)

    def test_failed_document_fetch_is_cached_and_returns_safe_model_error(self):
        for native in (True, False):
            with self.subTest(native=native):
                opener = Mock()
                opener.open.side_effect = URLError("PRIVATE_TRANSPORT_SENTINEL")
                script = [
                    response(native, "guide", "get_skill_metadata", {"skill_name": "antom-integration"}),
                    response(native, "doc", "fetch_documentation", {"url": docs.GUIDE}),
                    response(native, "again", "fetch_documentation", {"url": docs.GUIDE}),
                    protocol.result(content="The reference document is currently unavailable."),
                ]
                with patch("utils.documentation.build_opener", return_value=opener):
                    requests, _, text = protocol.ModelProtocolTests().run_script(script)
                results = tool_results(requests[-1], native)
                self.assertEqual([item["error"] for item in results[-2:]], ["documentation_unavailable"] * 2)
                self.assertEqual(opener.open.call_count, 1)
                self.assertNotIn("PRIVATE_TRANSPORT_SENTINEL", text + json.dumps(results))


if __name__ == "__main__":
    unittest.main()
