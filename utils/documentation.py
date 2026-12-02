"""Read public Antom reference documents without host command-line tools."""

from __future__ import annotations

from http.client import HTTPException
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urljoin, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from gevent import Timeout


DOCUMENTATION_TIMEOUT_SECONDS = 30
DOCUMENTATION_MAX_BYTES = 1_048_576
DOCUMENTATION_MAX_REDIRECTS = 3
SDK_REPOSITORIES = frozenset(
    "global-open-sdk-" + language for language in ("dotnet", "go", "java", "php", "python")
)


def normalize_documentation_url(url: Any) -> str | None:
    """Accept public documentation paths, not arbitrary URLs or merchant APIs."""
    if not isinstance(url, str):
        return None
    url = url.strip()
    if not url or len(url) > 4096 or any(ord(char) < 32 or ord(char) == 127 for char in url):
        return None
    try:
        parsed = urlsplit(url)
        if (
            parsed.scheme.lower() != "https" or parsed.username is not None
            or parsed.password is not None or parsed.port not in (None, 443)
            or parsed.query
        ):
            return None
        host = (parsed.hostname or "").lower()
        path = unquote(parsed.path, encoding="utf-8", errors="strict")
    except (ValueError, UnicodeError):
        return None
    # Reject ambiguous paths before either the HTTP server or a redirect can
    # normalize them outside the intended reference-document subtree.
    if (
        not path.startswith("/") or "\\" in path or "%" in path or "//" in path
        or any(ord(char) < 32 or ord(char) == 127 for char in path)
        or any(part in (".", "..") for part in path.split("/"))
    ):
        return None
    if host == "cdn.marmot-cloud.com":
        if not path.startswith("/page/antom-integration-doc/") or not path.lower().endswith(".md"):
            return None
    elif host == "docs.antom.com":
        if not path.startswith("/ac/"):
            return None
    elif host in ("github.com", "raw.githubusercontent.com"):
        parts = path.strip("/").split("/")
        if len(parts) < 2 or parts[0] != "alipay" or parts[1] not in SDK_REPOSITORIES:
            return None
        if host == "github.com":
            if len(parts) == 2:
                path = "/" + "/".join(parts) + "/master/README.md"
            elif len(parts) >= 5 and parts[2] == "blob":
                path = "/" + "/".join(parts[:2] + parts[3:])
            else:
                return None
            host = "raw.githubusercontent.com"
        elif len(parts) < 4:
            return None
    else:
        return None
    # Preserve URL quoting for non-ASCII names, and remove fragments/explicit
    # :443 so the same document shares one per-invocation cache entry.
    from urllib.parse import quote

    return urlunsplit(("https", host, quote(path, safe="/-._~"), "", ""))


class _NoAutomaticRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class _DocumentationTimeout(Exception):
    pass


def fetch_documentation(url: Any) -> dict[str, Any]:
    """Fetch a complete bounded document, validating every redirect before GET.

    The Dify SDK initializes gevent-patched sockets/SSL before loading tools.
    Its Timeout bounds the whole operation, including DNS and slow body reads;
    urllib's socket timeout additionally bounds an individual blocking request.
    No caller-provided headers, credentials, request bodies, or subprocesses are
    accepted. Raw transport exceptions are never returned to the model.
    """
    current = normalize_documentation_url(url)
    if current is None:
        return {"error": "unsupported_documentation_url"}
    try:
        with Timeout(DOCUMENTATION_TIMEOUT_SECONDS, _DocumentationTimeout()):
            opener = build_opener(_NoAutomaticRedirect())
            for redirect_count in range(DOCUMENTATION_MAX_REDIRECTS + 1):
                request = Request(
                    current, method="GET",
                    headers={
                        "User-Agent": "antom-dify-documentation/1.0",
                        "Accept": "text/markdown, text/plain, text/html;q=0.8, */*;q=0.1",
                        "Accept-Encoding": "identity",
                    },
                )
                try:
                    response = opener.open(request, timeout=DOCUMENTATION_TIMEOUT_SECONDS)
                except HTTPError as exc:
                    status = exc.code
                    location = exc.headers.get("Location") if exc.headers else None
                    exc.close()
                    if status in (301, 302, 303, 307, 308):
                        if not location or redirect_count >= DOCUMENTATION_MAX_REDIRECTS:
                            return {"error": "documentation_redirect_failed"}
                        destination = normalize_documentation_url(urljoin(current, location))
                        if destination is None:
                            return {"error": "unsupported_documentation_redirect"}
                        current = destination
                        continue
                    return {"error": "documentation_http_error", "status": status}
                with response:
                    # Never accept an unvalidated redirect from an alternate
                    # transport handler or test fixture.
                    if response.geturl() != current:
                        return {"error": "unsupported_documentation_redirect"}
                    if response.getcode() != 200:
                        return {"error": "documentation_http_error", "status": response.getcode()}
                    encoding = response.headers.get("Content-Encoding", "identity").lower()
                    if encoding not in ("", "identity"):
                        return {"error": "unsupported_documentation_encoding"}
                    declared = response.headers.get("Content-Length", "").strip()
                    expected_bytes = int(declared) if declared.isdecimal() else None
                    if expected_bytes is not None and expected_bytes > DOCUMENTATION_MAX_BYTES:
                        return {"error": "documentation_too_large", "max_bytes": DOCUMENTATION_MAX_BYTES}
                    body = bytearray()
                    while True:
                        chunk = response.read(min(65_536, DOCUMENTATION_MAX_BYTES - len(body) + 1))
                        if not chunk:
                            break
                        if len(body) + len(chunk) > DOCUMENTATION_MAX_BYTES:
                            return {"error": "documentation_too_large", "max_bytes": DOCUMENTATION_MAX_BYTES}
                        body.extend(chunk)
                    # HTTPResponse.read(amt) may return EOF without raising
                    # IncompleteRead when the peer closes early.
                    if expected_bytes is not None and len(body) != expected_bytes:
                        return {"error": "documentation_incomplete"}
                    try:
                        content = body.decode("utf-8-sig")
                    except UnicodeError:
                        return {"error": "documentation_not_text"}
                    if "\x00" in content:
                        return {"error": "documentation_not_text"}
                    if not content.strip():
                        return {"error": "documentation_empty"}
                    return {"url": current, "content": content, "bytes": len(body)}
    except (_DocumentationTimeout, TimeoutError):
        return {"error": "documentation_timeout", "timeout_seconds": DOCUMENTATION_TIMEOUT_SECONDS}
    except URLError as exc:
        if isinstance(exc.reason, TimeoutError):
            return {"error": "documentation_timeout", "timeout_seconds": DOCUMENTATION_TIMEOUT_SECONDS}
        return {"error": "documentation_unavailable"}
    except (OSError, ValueError, HTTPException):
        return {"error": "documentation_unavailable"}
    return {"error": "documentation_redirect_failed"}
