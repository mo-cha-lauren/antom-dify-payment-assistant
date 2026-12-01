# Antom Payment Assistant 0.2.0 release preparation

This is a source and package candidate for `antom/antom_payment_assistant`. It is derived from the public `ljf/antom_payment_assistant` 0.1.0 package submitted in [Dify PR #2497](https://github.com/langgenius/dify-plugins/pull/2497). See [source-provenance.json](source-provenance.json) for the immutable package source and SHA-256, and [skill-source.json](skill-source.json) for the canonical Antom skill source and adaptation checksums.

The source repository is `mo-cha-lauren/antom-dify-payment-assistant`. No Marketplace ownership transfer is implied by creating the repository or changing the author field. Original publisher migration consent has not been verified. Dify maintainers must review the requested `antom` namespace and coordinate any deprecation or redirect of the existing `ljf` entry. Existing applications must explicitly select and configure the new plugin identity.

## Scope

- Update the embedded canonical integration skill to upstream commit `e8a1bca42be67cfaf3a884f074e395e20171615f` (2026-12-01), preserving its text except for the documented Dify onboarding overlay.
- Use `https://s.antom.com/joinDify` in the plugin description, README, embedded onboarding instructions, and actual model system prompt.
- Retain the `antom_payment_assistant` tool and file-generation engine. Remove obsolete local-template prerequisites, add isolation for conversation storage and temporary directories, restrict ZIP paths, and disable payload debug logging.
- Use the supplied Antom PNG for both plugin themes and the tool provider. Keep native streamed tool calls deduplicated, compact only complete tool exchanges, report model failures explicitly without exception payloads, and normalize direct-file export paths.
- Reject symlinks below the trusted file/skill roots. Bound command execution to 60 seconds and dependency installation to 120 seconds, with a combined output limit of 1 MiB and POSIX process-group cleanup. These controls do not create an OS sandbox.
- Keep only required model and storage reverse-invocation permissions. The internal command runner still permits code execution and network access in the plugin host; this capability requires high-risk disclosure and appropriate host controls.
- Preserve Apache-2.0 and MIT notices. Do not ship development-agent instructions, credentials, caches or tests in the runtime package.

## Verification

The pinned skill and license were verified against the upstream snapshot. The Dify registration short link returned HTTP 200 at the Antom Start Now page on 2026-12-01; browser rendering and completed registration were not verified.

43 tests passed using `python -m unittest discover -s tests -v` with Python 3.12.13 and the real Dify SDK 0.10.2. Tests use fake model responses, local temporary files and benign subprocesses; they do not make merchant requests or execute a generated payment flow. Coverage includes native and JSON tool calls, streamed-call snapshots, complete context exchanges, explicit/redacted model errors, normalized file/ZIP delivery, skill reads and source checksums, isolated directories/storage, resume refusal, event-only logging, symlink/special-file rejection, command deadlines/output limits, and POSIX child-process cleanup. The SDK registration loader also loads the declared provider/tool classes and PNG assets. These checks were run locally; this source PR does not configure an automatic test workflow.

The official Marketplace Toolkit pinned to `83ee707c1dde758678f94a311f15b42d74f8c402` completed offline package validation with zero blocking failures. Four warning categories remain disclosed for review: financial-content signals, outbound domains/dynamic destinations, offline dependency lookup, and sensitive command/filesystem/network capabilities. No dependency vulnerability conclusion is claimed from an offline run. The final package checksum and corresponding source commit are recorded in the release PR.

Still unverified: installation in Dify Cloud and Community Edition, an independent workspace, live model code generation, generated-project payment E2E, and Marketplace publisher migration. Offline package validation is not an OSV dependency vulnerability assessment or a substitute for these checks.
