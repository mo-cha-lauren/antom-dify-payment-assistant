#!/usr/bin/env python3
"""Build the Dify copy of the pinned official Antom integration skill.

Merchant registration attribution and Dify document access are adapted with an
overlay; canonical text is preserved. Online documentation remains upstream-owned.
Use --source-dir with an upstream checkout for an offline build.
This script downloads text, verifies pinned digests, and never executes it.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
from urllib.request import Request, urlopen


REPOSITORY = "ant-intl/antom-ai-tools"
REVISION = "e8a1bca42be67cfaf3a884f074e395e20171615f"
SKILL_PATH = "skills/antom-integration/SKILL.md"
SKILL_SHA256 = "5e8bf2fcdadf50ac4dd530e456c0ffedec3e3159db4b72ddfa8d4dcaf546a3aa"
LICENSE_SHA256 = "240c1022b65c19d0b344cb615f99b165fc5667b54f204182dd144a18acc25ca1"
REGISTRATION_URL = "https://s.antom.com/joinDify"
MAX_TEXT_BYTES = 1024 * 1024
PLUGIN_ROOT = Path(__file__).resolve().parent.parent

DIFY_ONBOARDING = """# Dify Merchant Onboarding

When a merchant needs a new Antom account, use the [Antom registration entry for Dify](https://s.antom.com/joinDify).

- Use the current official onboarding documentation for account preparation, sandbox choices, credential locations, review, and activation requirements.
- In answers, generated README files, and setup instructions, always use `https://s.antom.com/joinDify` for new merchant registration. If fetched documentation shows a generic Antom registration link, substitute this Dify entry in the merchant-facing guidance. Preserve official documentation, API, Dashboard sign-in, and credential-management URLs.
- Merchants with an existing Antom account should continue with their own account; do not ask them to register again.
- Account registration is not a prerequisite for preparing code, local builds, or offline tests. Explain the available starting paths from the official onboarding guide and reuse the merchant's existing choice.

# Dify Documentation Access

Inside this Dify plugin, use `fetch_documentation(url)` to read the official documentation and SDK source linked by this skill. This native HTTP tool replaces the general-purpose `curl` command examples below and does not require a shell or external executables. Use the current document links to select the appropriate references. Dashboard and signup links are for the merchant's browser, not documentation retrieval. If retrieval fails, report the tool's actual error and the unverified details; do not cycle through curl, wget, Python, and Node to fetch the same document. File generation and ZIP delivery use the plugin's native file tools independently of command availability.

"""


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def source_bytes(relative: str, expected_sha256: str, source_dir: Path | None) -> bytes:
    if source_dir is not None:
        candidate = source_dir / relative
        if candidate.is_symlink() or not candidate.is_file():
            raise ValueError(f"Expected a regular upstream file: {relative}")
        if candidate.stat().st_size > MAX_TEXT_BYTES:
            raise ValueError(f"Upstream text file is too large: {relative}")
        data = candidate.read_bytes()
    else:
        url = f"https://raw.githubusercontent.com/{REPOSITORY}/{REVISION}/{relative}"
        request = Request(url, headers={"User-Agent": "antom-dify-skill-sync/1.0"})
        # Default SSL verification remains enabled; do not disable it on failure.
        with urlopen(request, timeout=30) as response:
            if response.geturl() != url:
                raise ValueError(f"Unexpected redirect while reading {relative}")
            data = response.read(MAX_TEXT_BYTES + 1)
        if len(data) > MAX_TEXT_BYTES:
            raise ValueError(f"Upstream text file is too large: {relative}")
    if digest(data) != expected_sha256:
        raise ValueError(f"Pinned upstream digest does not match: {relative}")
    data.decode("utf-8")
    return data


def artifacts(skill: bytes, license_text: bytes) -> dict[str, bytes]:
    source = skill.decode("utf-8")
    marker = "# Scope\n"
    if source.count(marker) != 1:
        raise ValueError("Pinned skill has an unexpected structure")
    # The pinned canonical skill delegates registration to online documentation
    # and contains no registration URL itself. An explicit Dify instruction
    # keeps the attribution effective when those online guides are consulted.
    adapted = source.replace(marker, DIFY_ONBOARDING + marker, 1).encode("utf-8")
    lock = {
        "schema_version": 1,
        "upstream": {
            "repository": f"https://github.com/{REPOSITORY}",
            "revision": REVISION,
            "skill_path": SKILL_PATH,
            "skill_sha256": digest(skill),
            "license_path": "LICENSE",
            "license_sha256": digest(license_text),
        },
        "adaptation": {
            "registration_url": REGISTRATION_URL,
            "method": "prepend_dify_onboarding_and_document_access_sections",
            "documentation_tool": "fetch_documentation",
            "direct_url_replacements": [],
            "reason": "The canonical skill contains no registration URL. The Dify overlay selects joinDify for merchant-facing registration and uses the plugin's native documentation tool in place of shell-based curl examples.",
            "preserved": "All canonical skill content, online documentation links, payment guidance, and security red lines.",
            "skill_sha256": digest(adapted),
        },
    }
    return {
        "skills/antom-integration/SKILL.md": adapted,
        "skills/antom-integration/LICENSE": license_text,
        "skill-source.json": (json.dumps(lock, ensure_ascii=False, indent=2) + "\n").encode("utf-8"),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, help="Pinned upstream checkout or snapshot containing skills/antom-integration/SKILL.md and LICENSE")
    parser.add_argument("--check", action="store_true", help="Compare generated files without writing them")
    args = parser.parse_args()
    try:
        source_dir = args.source_dir.resolve() if args.source_dir else None
        skill = source_bytes(SKILL_PATH, SKILL_SHA256, source_dir)
        license_text = source_bytes("LICENSE", LICENSE_SHA256, source_dir)
        generated = artifacts(skill, license_text)
        for relative, data in generated.items():
            target = PLUGIN_ROOT / relative
            if target.is_symlink() or any(parent.is_symlink() for parent in target.parents if parent != PLUGIN_ROOT and PLUGIN_ROOT in parent.parents):
                raise ValueError(f"Refusing a symlink output: {relative}")
            if args.check:
                if not target.is_file() or target.read_bytes() != data:
                    raise ValueError(f"Generated file differs: {relative}")
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
    except (OSError, ValueError) as exc:
        print(f"Skill sync failed: {exc}", file=sys.stderr)
        return 1
    print(f"{'Verified' if args.check else 'Generated'} {len(generated)} files from {REPOSITORY}@{REVISION}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
