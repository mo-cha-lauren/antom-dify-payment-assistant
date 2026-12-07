# Antom Payment Assistant 0.2.2 release preparation

Version 0.2.2 is a documentation and Marketplace metadata update prepared for source review and a new package submission. Version 0.2.1 is already [published under antom](https://marketplace.dify.ai/plugin/antom/antom_payment_assistant); preparing this release does not claim that 0.2.2 is published.

## Changes in 0.2.2

- Restore the Apache-2.0 license and Dify Plugin README badges in English and Chinese. These identify the license and plugin type; they do not represent a new verification or security certification.
- Explain the products and integration approaches covered by the pinned skill: One-time Payments, Tokenized Payment, Billing subscriptions, Checkout Page, Payment Element and API-only, subject to product and merchant applicability.
- Restore practical feature descriptions, installation steps, input/output reference, example requests, FAQ and support information. Keep the Dify merchant onboarding link `https://s.antom.com/joinDify`.
- Replace obsolete pre-publication instructions with the published Marketplace installation route and verified migration status. Dify confirmed the old listing's deprecation notice and referral to the antom listing on 2026-12-07 in [Issue #4080](https://github.com/langgenius/dify-plugins/issues/4080#issuecomment-7470406552). Existing application nodes, separately published templates, and historical metrics are not assumed to migrate automatically.
- Update manifest and provider descriptions and both manifest version fields to 0.2.2. Runtime Python, tool schema, model prompts, bundled skill, dependency versions, permissions and Antom PNG assets are unchanged from the published 0.2.1 source.

## Verification for this update

On 2026-12-07, all 70 existing tests passed with Python 3.12.13 and Dify SDK 0.10.2 using simulated model/HTTP responses and local file/process checks. Official CLI packaging, archive CRC, exclusions and byte comparisons of all 35 packaged files passed. Only the two READMEs, manifest and provider metadata differ from the 0.2.1 package. Package SHA-256: `c8fc7f66eb208fefb9a4d7cc65555dccc3bf3c2c22e55f479b04e0331767422a`.

Marketplace Toolkit `83ee707c1dde758678f94a311f15b42d74f8c402` offline validation completed with zero blocking failures and zero check-execution failures. Four warning categories remain for review: financial-content signals, outbound domains/dynamic destinations, offline dependency lookup, and sensitive command/filesystem/network capabilities. Offline mode does not establish the absence of dependency vulnerabilities, and the validator did not run live installation/upload checks. No new live model generation, ZIP delivery or payment E2E acceptance is claimed. The 0.2.1 evidence below remains historical.

## Published 0.2.1 provenance and verification

The plugin is derived from the public `ljf/antom_payment_assistant` 0.1.0 package submitted in [Dify PR #2497](https://github.com/langgenius/dify-plugins/pull/2497). See [source-provenance.json](source-provenance.json) for the immutable package source and SHA-256, and [skill-source.json](skill-source.json) for the canonical Antom skill source and adaptation checksums.

The source repository is `mo-cha-lauren/antom-dify-payment-assistant`. [Source PR #1](https://github.com/mo-cha-lauren/antom-dify-payment-assistant/pull/1) merged as `e4556b5de588b628cef0ba1fdfd05904f550fdc4`. Dify merged the 0.2.1 package in [Marketplace PR #4067](https://github.com/langgenius/dify-plugins/pull/4067) on 2026-12-02. The subsequent ownership-migration response and old-listing notice are recorded in Issue #4080 above. Existing applications still need to select and configure the new plugin identity.

### Scope

- Update the embedded canonical integration skill to upstream commit `e8a1bca42be67cfaf3a884f074e395e20171615f` (2026-12-01), preserving its text after the documented Dify onboarding and documentation-access overlays.
- Use `https://s.antom.com/joinDify` in the plugin description, README, embedded onboarding instructions, and actual model system prompt.
- Retain the `antom_payment_assistant` tool and file-generation engine. Remove obsolete local-template prerequisites, add isolation for conversation storage and temporary directories, restrict ZIP paths, and disable payload debug logging.
- Use the supplied Antom PNG for both plugin themes and the tool provider. Keep native streamed tool calls deduplicated, compact only complete tool exchanges, report model failures explicitly without exception payloads, and normalize direct-file export paths.
- Filter provider reasoning markup and internal role labels from streamed/non-streamed answers and reused assistant history. Preserve tool arguments and generated file contents, including literal markup. Progress messages describe attempted actions without reporting success prematurely.
- Add native HTTPS documentation retrieval for the official Antom documentation routes and five Alipay SDK repositories. It does not require curl, wget, Python CLI, or Node CLI. Require loading the skill first; validate each redirect; bound retrieval to 30 seconds and 1 MiB; reject incomplete bodies; cache results only within the current invocation. Both native and JSON tool protocols use this path.
- Reject symlinks below the trusted file/skill roots. Bound command execution to 60 seconds and dependency installation to 120 seconds, with a combined output limit of 1 MiB and POSIX process-group cleanup. These controls do not create an OS sandbox.
- Keep only required model and storage reverse-invocation permissions. The internal command runner still permits code execution and network access in the plugin host; this capability requires high-risk disclosure and appropriate host controls.
- Preserve Apache-2.0 and MIT notices. Do not ship development-agent instructions, credentials, caches or tests in the runtime package.

### Verification

The pinned skill and license were verified against the upstream snapshot. The Dify registration short link returned HTTP 200 at the Antom Start Now page on 2026-12-01; browser rendering and completed registration were not verified.

For the 0.2.1 release, 70 tests passed using `python -m unittest discover -s tests -v` with Python 3.12.13 and the real Dify SDK 0.10.2. Tests use fake model responses, simulated HTTP responses, local temporary files and benign subprocesses; they do not make merchant requests or execute a generated payment flow. Coverage includes native and JSON tool calls, streamed-call snapshots, complete context exchanges, explicit/redacted model errors, normalized file/ZIP delivery, skill reads and source checksums, isolated directories/storage, resume refusal, event-only logging, symlink/special-file rejection, command deadlines/output limits, and POSIX child-process cleanup. New regressions cover split/unclosed reasoning markup, clean assistant history, literal markup in generated files, direct documentation fetch through both model protocols without shell commands, redirects, deadlines, size limits, truncated responses, and per-run caching. The SDK registration loader also loads the declared provider/tool classes and PNG assets. These checks were run locally; this source PR does not configure an automatic test workflow.

On 2026-12-01, a user-supplied Dify Cloud run of 0.2.0 returned the correct onboarding link but exposed provider reasoning and reported missing command-line tools while attempting documentation retrieval. That run is not an acceptance pass. Version 0.2.1 addresses those defects. Separately, the new native HTTP implementation was exercised locally with the real SDK and subprocess execution disabled: three Antom CDN documents, the session API documentation, and the official Python SDK README all returned nonempty content. This confirms public-document retrieval from the local environment, not from Dify Cloud.

The official Marketplace Toolkit pinned to `83ee707c1dde758678f94a311f15b42d74f8c402` completed offline package validation with zero blocking failures. Four warning categories remain disclosed for review: financial-content signals, outbound domains/dynamic destinations, offline dependency lookup, and sensitive command/filesystem/network capabilities. No dependency vulnerability conclusion is claimed from an offline run. The 0.2.1 package checksum and corresponding source commit are recorded in the release PR.

A user-supplied Dify Cloud onboarding Q&A run on 2026-12-01 at 21:31 Asia/Shanghai completed in 32.484 seconds with deepseek-v4-flash, returned the correct Dify onboarding link, and did not display reasoning markup, internal role markers or missing-command errors. The task requested advice, so empty file output was expected. Documentation progress messages do not independently prove each HTTP request succeeded.

Still unverified in the recorded 0.2.1 acceptance: live model project generation and ZIP delivery, Community Edition, independent-workspace use, and generated-project payment E2E. Offline package validation is not an OSV dependency vulnerability assessment or a substitute for these checks.
