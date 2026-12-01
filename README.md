# Antom Payment Assistant for Dify

Get help with Antom merchant onboarding, payment product selection, integration questions, and code generation in a Dify workflow or agent. The plugin uses the official [Antom integration skill](https://github.com/ant-intl/antom-ai-tools/tree/main/skills/antom-integration) and reads the documentation that skill references when a task needs it.

**New to Antom? [Start merchant onboarding through the Dify entry](https://s.antom.com/joinDify).** You can ask questions and generate code with placeholders before completing registration. To test or launch a real integration, follow Antom's account setup and product activation requirements for your merchant.

Publisher: `antom` · Plugin: `antom_payment_assistant` · Version: `0.2.1`

[Chinese guide](readme/README_zh_Hans.md) · [Source code](https://github.com/mo-cha-lauren/antom-dify-payment-assistant) · [Privacy](PRIVACY.md)

## Start with your merchant account

1. **New merchants:** use [https://s.antom.com/joinDify](https://s.antom.com/joinDify) to start onboarding. Complete the steps Antom presents for your business and region.
2. **Existing merchants:** use your existing Antom Dashboard account. You do not need to register again to use this assistant.
3. Tell the assistant your business scenario, programming language, and preferred integration approach, if known. It can help select an approach and produce an implementation plan or project files.
4. Configure any merchant credentials in the generated application's secure server environment. Do not paste merchant private keys, access tokens, passwords, or sensitive customer data into the assistant's query.
5. Test the generated application in your own development environment before launch. Registration alone does not mean every product or environment is enabled.

The assistant covers the workflow described by the pinned official skill, including choosing payment products and integration modes, finding current SDK/API documentation, and preparing testing or troubleshooting instructions. When that workflow calls for Antom CLI or MCP, execute those account operations in your own appropriately configured environment. This Dify plugin does not ship an authenticated Antom CLI or an MCP connection.

## Install and configure

This source contains the `antom/antom_payment_assistant` 0.2.1 migration candidate. Until that Marketplace entry is reviewed and published, install the built `.difypkg` through Dify's local package installation option where your workspace policy permits it. Check the installed publisher and version before use.

1. Install the package in your Dify workspace.
2. Open **Integrations → Tools → Tool Plugins**, select **Antom Payment Assistant**, and add the `antom_payment_assistant` tool to a workflow or agent.
3. Choose a model available in your workspace that supports tool/function calling. The selected model provider's usage and billing policies apply.
4. Enter an onboarding or integration request in **Query string**. Adjust **Max steps** and the context/history options to suit the work.
5. Review the returned explanation and any generated files. Test generated code independently before deploying it.

Example requests:

- “I am new to Antom and use Dify. How do I register and start integrating?”
- “Help me select an integration for a subscription business.”
- “Generate a Python Checkout Page integration with server-side environment variable placeholders.”
- “Explain how to test this integration with Antom CLI in my local development environment.”

## Tool inputs and outputs

The stable tool name remains `antom_payment_assistant`.

| Input | Purpose |
| --- | --- |
| `query` | Your onboarding, integration, code generation, or troubleshooting request. |
| `model` | The Dify model used to reason and generate responses. |
| `max_steps` | Maximum internal reasoning/tool steps in a call. |
| `memory_turns` | Recent turns retained within a call. |
| `history_turns` | Prior runs requested as conversational context where the host provides a supported conversation identity. |
| `client_id`, `antom_public_key`, `gateway_url` | Optional integration context for generated examples. These values may be included in model prompts. They do not authenticate this plugin to Antom. |

Outputs can include text, structured tool results, generated files, and a project ZIP. The original file-generation engine is retained. Its commands execute in the plugin host environment; its temporary working directory is **not a security sandbox**. Workspace operators should review this capability before enabling the plugin. See [PRIVACY.md](PRIVACY.md) for model requests, storage, files, and network use.

Official references are read through a native HTTPS tool, without requiring `curl`, `wget`, or command execution. File creation and ZIP delivery also use native Python file operations. Optional checks of generated projects still depend on the runtimes available in the plugin host; a successful download does not mean that a generated application has been executed or its payment flow tested. Provider reasoning tags and internal agent markers are filtered from displayed answers.

## Official skill and Dify onboarding link

The embedded `skills/antom-integration/SKILL.md` is a pinned build-time copy of the canonical official skill, with a small Dify overlay directing new merchants to **https://s.antom.com/joinDify** and adapting documentation access to the native `fetch_documentation` tool. The canonical text is preserved, including its generic curl examples; the Dify access instructions take precedence inside this plugin. When referenced online documentation offers a generic signup link, the assistant should present the Dify link for merchant onboarding while preserving the official technical guidance.

The exact upstream commit, original checksum, and adapted checksum are recorded in [skill-source.json](skill-source.json). Updating the official GitHub repository does not automatically replace the skill inside an already installed plugin. A maintainer must synchronize it, rebuild the package, and publish a new version. Referenced online documentation can still change independently.

## Migrating from `ljf/antom_payment_assistant`

Version 0.2.0 changes the publisher to `antom` and refreshes the embedded skill and onboarding guidance. A different publisher creates a different plugin identity. Existing workflows do not automatically switch to it.

Install the new plugin, replace or reselect affected workflow/agent tool nodes, and review their model and tool settings. Test the application before removing the old plugin. Keep the old Marketplace entry until Dify maintainers coordinate its deprecation notice and redirect. The new entry and redirect are pending review; this repository does not claim that Marketplace migration is complete.

## Development

Use Python 3.12 and install the pinned dependencies from `requirements.txt`. Run `python scripts/sync_integration_skill.py --check` to verify the pinned skill against upstream, then `python -m unittest discover -s tests`. An offline checkout of the pinned upstream can be supplied with `--source-dir /path/to/checkout`. Package from the directory above this project:

```sh
dify plugin package ./antom-dify-payment-assistant
```

The `.difyignore` excludes tests, build scripts, local settings, caches, and development instructions from the runtime package. Follow [Dify's current Marketplace submission process](https://docs.dify.ai/en/develop-plugin/publishing/marketplace-listing/submit-plugin-to-marketplace) before submitting a package. Release preparation and verification notes are in `RELEASE.md`.

## Support and licenses

Report reproducible issues at [GitHub Issues](https://github.com/mo-cha-lauren/antom-dify-payment-assistant/issues), or email [the maintainer](mailto:luoxiaofan.lxf@ant-intl.com). Include your plugin version and a redacted error message.

The plugin is derived from the original `ljf/antom_payment_assistant` and [Skill Agent by lfenghx](https://github.com/lfenghx/skill_agent), licensed under Apache-2.0. The embedded official Antom integration skill is MIT-licensed. Original notices are preserved in [LICENSE](LICENSE), [NOTICE](NOTICE), and the skill's license file.
