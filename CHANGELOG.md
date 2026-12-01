# Changelog

## 0.2.1 — 2026-12-01

- Read official documentation and SDK references through a native HTTPS tool, independently of host command executables. Adapt the Dify prompt and skill overlay to use it for both native and JSON tool calls.
- Filter provider reasoning tags and internal agent markers from answers and stored answer history, including streamed tag fragments. Keep tool-call arguments intact.
- Use neutral in-progress messages instead of marking attempted tool calls as successful before they return.
- Preserve the original Antom PNG, Dify merchant registration link and canonical skill source revision.

## 0.2.0 — 2026-12-01

- Prepare the `antom/antom_payment_assistant` publisher migration from `ljf/antom_payment_assistant` 0.1.0; existing workflow nodes require migration to the new plugin identity.
- Refresh the embedded integration skill from the canonical `ant-intl/antom-ai-tools` source, with pinned provenance and a reproducible synchronization script.
- Add Dify-specific merchant onboarding at https://s.antom.com/joinDify to the plugin descriptions, documentation, and assistant instructions.
- Replace obsolete local-template requirements with the current official skill workflow and its online references.
- Clarify that Antom CLI/MCP account operations take place in the merchant's own configured environment.
- Preserve original licensing and describe the inherited model, file, command, and storage behavior accurately.
- Use the supplied Antom PNG logo for both plugin themes and the tool provider.
- Handle Dify streaming tool-call snapshots without duplicate execution, preserve complete tool-message groups during context compaction, surface model failures safely, and normalize direct file-export paths.
- Reject symlink escapes in ordinary file tools and bound command execution time and captured output. These controls do not replace host sandboxing.
- Add regression coverage for the model protocol, file boundaries and bounded command execution.

## 0.1.0

Original `ljf/antom_payment_assistant` package published through [Dify PR #2497](https://github.com/langgenius/dify-plugins/pull/2497). The original package and the underlying Skill Agent notices are preserved in this project's provenance and licenses.
