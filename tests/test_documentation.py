"""Reference-document retrieval tests using the real SDK and fake HTTP only."""

from __future__ import annotations

from email.message import Message
from http.client import HTTPResponse, IncompleteRead
from io import BytesIO
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError, URLError

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT))

import dify_plugin  # noqa: F401; matches plugin initialization and gevent sockets
from dify_plugin.entities.model.message import PromptMessageTool
from gevent import sleep

from utils import documentation
from utils.documentation import fetch_documentation, normalize_documentation_url
from utils.skill_agent_runtime import _AgentRuntime
from utils.skill_agent_schemas import TOOL_SCHEMAS, _validate_tool_arguments
from utils.tools import _build_prompt_message_tools


CDN = "https://cdn.marmot-cloud.com/page/antom-integration-doc/"
GUIDE = CDN + "integration-guides/integration-testing-and-go-live-preparation.md"
CLI = "https://docs.antom.com/ac/ref/antom_cli.md"


class Response(BytesIO):
    def __init__(self, body=b"# Reference\nPublic instructions.", *, url=GUIDE, headers=None, status=200):
        super().__init__(body)
        self.url = url
        self.status = status
        self.headers = Message()
        for name, value in (headers or {}).items():
            self.headers[name] = value
        self.read_bytes = 0

    def geturl(self):
        return self.url

    def getcode(self):
        return self.status

    def read(self, size=-1):
        data = super().read(size)
        self.read_bytes += len(data)
        return data


def http_error(status, location=None):
    headers = Message()
    if location is not None:
        headers["Location"] = location
    return HTTPError(GUIDE, status, "PRIVATE_TRANSPORT_DETAIL", headers, BytesIO(b"PRIVATE_BODY"))


class DocumentationTests(unittest.TestCase):
    def fake_open(self, *responses):
        opener = Mock()
        opener.open.side_effect = list(responses)
        return opener

    def test_official_document_routes_and_all_sdk_sources_are_supported(self):
        for path in (
            "references/product-decision.md", "billing/arbitrary/future-guide.md",
            "sample-code/languages/python.md", "integration-guides/merchant-onboarding.md",
        ):
            self.assertEqual(normalize_documentation_url(CDN + path), CDN + path)
        self.assertEqual(normalize_documentation_url(CLI + "#install"), CLI)
        self.assertEqual(normalize_documentation_url("https://docs.antom.com:443/ac/guide/checkout"), "https://docs.antom.com/ac/guide/checkout")
        for language in ("dotnet", "go", "java", "php", "python"):
            repo = "alipay/global-open-sdk-" + language
            with self.subTest(language=language):
                self.assertEqual(normalize_documentation_url("https://github.com/" + repo), "https://raw.githubusercontent.com/" + repo + "/master/README.md")
                self.assertEqual(normalize_documentation_url("https://github.com/" + repo + "/blob/master/src/example.txt"), "https://raw.githubusercontent.com/" + repo + "/master/src/example.txt")
                self.assertIsNotNone(normalize_documentation_url("https://raw.githubusercontent.com/" + repo + "/main/README.md"))

    def test_unsafe_or_non_document_urls_never_open_network(self):
        urls = (
            "http://docs.antom.com/ac/ref/a.md", "file:///etc/passwd", "https://127.0.0.1/ac/a.md",
            "https://docs.antom.com.evil.example/ac/a.md", "https://user:secret@docs.antom.com/ac/a.md",
            "https://docs.antom.com:8443/ac/a.md", "https://docs.antom.com/ac/a.md?token=private",
            "https://dashboard.antom.com/ac/a.md", "https://s.antom.com/joinDify",
            CDN + "../private.md", CDN + "%2e%2e/private.md", CDN + "%252e%252e/private.md",
            CDN + "folder\\private.md", CDN + "folder/%00.md", CDN + "folder//test.md",
            CDN + "../antom-integration-doc-other/a.md", "https://cdn.marmot-cloud.com/other/a.md",
            "https://github.com/attacker/global-open-sdk-python/blob/main/README.md",
            "https://github.com/alipay/unrelated", "https://github.com/alipay/global-open-sdk-python/issues/1",
            "https://raw.githubusercontent.com/alipay/global-open-sdk-python/master/../private.md",
            "https://docs.antom.com/ac/ref/a.md\nX-Header: secret", None,
        )
        with patch.object(documentation, "build_opener", side_effect=AssertionError("network forbidden")):
            for url in urls:
                with self.subTest(url=url):
                    self.assertEqual(fetch_documentation(url), {"error": "unsupported_documentation_url"})

    def test_fetch_uses_direct_https_get_with_commands_unavailable(self):
        response = Response()
        opener = self.fake_open(response)
        with patch.object(documentation, "build_opener", return_value=opener), patch(
            "subprocess.Popen", side_effect=AssertionError("subprocess forbidden")
        ), patch("shutil.which", return_value=None):
            result = fetch_documentation(GUIDE)
        self.assertEqual(result, {"url": GUIDE, "content": "# Reference\nPublic instructions.", "bytes": 32})
        request = opener.open.call_args.args[0]
        self.assertEqual(request.get_method(), "GET")
        self.assertIsNone(request.data)
        self.assertIsNone(request.get_header("Authorization"))
        self.assertEqual(request.get_header("Accept-encoding"), "identity")
        self.assertTrue(response.closed)

    def test_redirects_validate_each_target_before_request(self):
        opener = self.fake_open(http_error(302, CLI), Response(url=CLI))
        with patch.object(documentation, "build_opener", return_value=opener):
            result = fetch_documentation(GUIDE)
        self.assertEqual(result["url"], CLI)
        self.assertEqual([call.args[0].full_url for call in opener.open.call_args_list], [GUIDE, CLI])
        for target in ("https://localhost/private", "https://dashboard.antom.com/", "/outside.md"):
            opener = self.fake_open(http_error(302, target))
            with patch.object(documentation, "build_opener", return_value=opener):
                self.assertEqual(fetch_documentation(GUIDE)["error"], "unsupported_documentation_redirect")
            self.assertEqual(opener.open.call_count, 1)
        handler = documentation._NoAutomaticRedirect()
        self.assertIsNone(handler.redirect_request(None, None, 302, "", {}, CLI))

    def test_relative_redirects_work_and_loops_are_bounded(self):
        target = CDN + "integration-guides/next.md"
        opener = self.fake_open(http_error(301, "next.md"), Response(url=target))
        with patch.object(documentation, "build_opener", return_value=opener):
            self.assertEqual(fetch_documentation(GUIDE)["url"], target)
        opener = self.fake_open(*(http_error(302, GUIDE) for _ in range(4)))
        with patch.object(documentation, "build_opener", return_value=opener):
            self.assertEqual(fetch_documentation(GUIDE), {"error": "documentation_redirect_failed"})
        self.assertEqual(opener.open.call_count, 4)

    def test_transport_cannot_silently_follow_unvalidated_redirect(self):
        with patch.object(documentation, "build_opener", return_value=self.fake_open(Response(url="https://invalid.example/"))):
            self.assertEqual(fetch_documentation(GUIDE), {"error": "unsupported_documentation_redirect"})

    def test_response_size_is_bounded_during_read_not_after_capture(self):
        oversized = Response(b"x" * 8192)
        with patch.object(documentation, "DOCUMENTATION_MAX_BYTES", 1024), patch.object(
            documentation, "build_opener", return_value=self.fake_open(oversized)
        ):
            self.assertEqual(fetch_documentation(GUIDE), {"error": "documentation_too_large", "max_bytes": 1024})
        self.assertEqual(oversized.read_bytes, 1025)
        self.assertTrue(oversized.closed)
        declared = Response(b"x", headers={"Content-Length": "99999999"})
        with patch.object(documentation, "build_opener", return_value=self.fake_open(declared)):
            self.assertEqual(fetch_documentation(GUIDE)["error"], "documentation_too_large")
        self.assertEqual(declared.read_bytes, 0)

    def test_total_deadline_interrupts_slow_response_read(self):
        class SlowResponse(Response):
            def read(self, size=-1):
                sleep(0.2)
                return super().read(size)

        response = SlowResponse()
        started = time.monotonic()
        with patch.object(documentation, "DOCUMENTATION_TIMEOUT_SECONDS", 0.02), patch.object(
            documentation, "build_opener", return_value=self.fake_open(response)
        ):
            self.assertEqual(fetch_documentation(GUIDE), {"error": "documentation_timeout", "timeout_seconds": 0.02})
        self.assertLess(time.monotonic() - started, 0.18)
        self.assertTrue(response.closed)

    def test_error_results_do_not_include_raw_transport_details(self):
        for error, expected in (
            (http_error(403), "documentation_http_error"),
            (URLError("PRIVATE_TOKEN_IN_EXCEPTION"), "documentation_unavailable"),
            (URLError(TimeoutError("PRIVATE_TOKEN_IN_EXCEPTION")), "documentation_timeout"),
            (OSError("PRIVATE_TOKEN_IN_EXCEPTION"), "documentation_unavailable"),
            (IncompleteRead(b"PRIVATE_RESPONSE"), "documentation_unavailable"),
        ):
            with self.subTest(error=type(error).__name__), patch.object(documentation, "build_opener", return_value=self.fake_open(error)):
                result = fetch_documentation(GUIDE)
                self.assertEqual(result["error"], expected)
                self.assertNotIn("PRIVATE", str(result))

    def test_incomplete_binary_or_encoded_content_is_not_returned_as_document(self):
        for response, expected in (
            (Response(b"partial", status=206), "documentation_http_error"),
            (Response(b"\xff\x00"), "documentation_not_text"),
            (Response(b"binary\x00content"), "documentation_not_text"),
            (Response(b" \n\t"), "documentation_empty"),
            (Response(headers={"Content-Encoding": "gzip"}), "unsupported_documentation_encoding"),
        ):
            with self.subTest(expected=expected), patch.object(documentation, "build_opener", return_value=self.fake_open(response)):
                self.assertEqual(fetch_documentation(GUIDE)["error"], expected)

    def test_real_http_response_early_eof_is_not_treated_as_complete(self):
        class FixtureSocket:
            def makefile(self, *args):
                return BytesIO(b"HTTP/1.1 200 OK\r\nContent-Length: 100\r\n\r\ntruncated")

        response = HTTPResponse(FixtureSocket(), url=GUIDE)
        response.begin()
        response.url = GUIDE  # urllib attaches the requested URL to HTTPResponse.
        with patch.object(documentation, "build_opener", return_value=self.fake_open(response)):
            self.assertEqual(fetch_documentation(GUIDE), {"error": "documentation_incomplete"})

    def test_success_and_failure_are_cached_only_for_current_runtime(self):
        for result in ({"url": GUIDE, "content": "example", "bytes": 7}, {"error": "documentation_unavailable"}):
            runtime = _AgentRuntime(skills_root=str(PLUGIN_ROOT / "skills"), session_dir=".", max_steps=4, memory_turns=1)
            runtime.get_skill_metadata("antom-integration")
            with patch("utils.skill_agent_runtime._fetch_documentation", return_value=result) as fetch:
                self.assertFalse(runtime.fetch_documentation(GUIDE)["cached"])
                repeated = runtime.fetch_documentation(GUIDE + "#section")
                self.assertTrue(repeated["cached"])
                self.assertEqual(fetch.call_count, 1)
                other = _AgentRuntime(skills_root=str(PLUGIN_ROOT / "skills"), session_dir=".", max_steps=4, memory_turns=1)
                other.get_skill_metadata("antom-integration")
                self.assertFalse(other.fetch_documentation(GUIDE)["cached"])
                self.assertEqual(fetch.call_count, 2)

    def test_document_fetch_requires_skill_read_without_running_any_request(self):
        runtime = _AgentRuntime(skills_root=None, session_dir=".", max_steps=4, memory_turns=1)
        with patch("utils.skill_agent_runtime._fetch_documentation", side_effect=AssertionError("no request before skill")):
            self.assertEqual(runtime.fetch_documentation(GUIDE)["error"], "skill_md_required")

    def test_tool_schema_uses_real_sdk_and_requires_nonempty_url(self):
        tools = _build_prompt_message_tools(TOOL_SCHEMAS, PromptMessageTool)
        doc_tool = next(tool for tool in tools if tool.name == "fetch_documentation")
        self.assertEqual(doc_tool.parameters["required"], ["url"])
        self.assertFalse(_validate_tool_arguments("fetch_documentation", {})[0])
        self.assertFalse(_validate_tool_arguments("fetch_documentation", {"url": " "})[0])
        self.assertTrue(_validate_tool_arguments("fetch_documentation", {"url": GUIDE})[0])


if __name__ == "__main__":
    unittest.main()
