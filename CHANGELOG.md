# Changelog

## 0.2.0 — 2026-12-01

- Prepare the `antom/antom_payment_assistant` publisher migration from `ljf/antom_payment_assistant` 0.1.0; existing workflow nodes require migration to the new plugin identity.
- Refresh the embedded integration skill from the canonical `ant-intl/antom-ai-tools` source, with pinned provenance and a reproducible synchronization script.
- Add Dify-specific merchant onboarding at https://s.antom.com/joinDify to the plugin descriptions, documentation, and assistant instructions.
- Replace obsolete local-template requirements with the current official skill workflow and its online references.
- Clarify that Antom CLI/MCP account operations take place in the merchant's own configured environment.
- Preserve original licensing and describe the inherited model, file, command, and storage behavior accurately.

## 0.1.0

Original `ljf/antom_payment_assistant` package published through [Dify PR #2497](https://github.com/langgenius/dify-plugins/pull/2497). The original package and the underlying Skill Agent notices are preserved in this project's provenance and licenses.
