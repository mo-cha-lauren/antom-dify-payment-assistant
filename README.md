# Antom Payment Assistant for Dify

[![License: Apache 2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](https://github.com/mo-cha-lauren/antom-dify-payment-assistant/blob/main/LICENSE)
[![Dify Plugin](https://img.shields.io/badge/Dify-Plugin-green.svg)](https://marketplace.dify.ai/plugin/antom/antom_payment_assistant)

An AI assistant for integrating **Antom One-time Payments, Tokenized Payment and Billing subscriptions**. Describe your business and tech stack to get product recommendations, integration guidance, and code examples in a Dify workflow or agent. The assistant uses the official [Antom integration skill](https://github.com/ant-intl/antom-ai-tools/tree/main/skills/antom-integration) and reads the relevant SDK, API and integration documentation for each task.

**New to Antom? [Start merchant onboarding through the Dify entry](https://s.antom.com/joinDify).** You can ask questions and prepare code with placeholders before registering. Existing merchants can continue with their own Antom account.

Publisher: `antom` · Plugin: `antom_payment_assistant` · Version: `0.2.2`

[Install from Dify Marketplace](https://marketplace.dify.ai/plugin/antom/antom_payment_assistant) · [Chinese guide](readme/README_zh_Hans.md) · [Source code](https://github.com/mo-cha-lauren/antom-dify-payment-assistant) · [Privacy](PRIVACY.md)

## What you can build

| Payment product | Integration guidance |
| --- | --- |
| **One-time Payments** | Collect payment for individual orders, products or services. |
| **Tokenized Payment** | Integrate authorization and subsequent payments using a token, including recurring auto-debit scenarios. |
| **Billing / subscription payments** | Plan a subscription integration and implement the billing flows described by the official product documentation. |

The assistant helps select an integration approach: **Checkout Page** for hosted checkout, **Payment Element** for an embedded payment experience, or **API-only** integration. Available approaches depend on the selected product, payment method and merchant configuration.

## How the assistant helps

- **Product and integration selection:** work from your business scenario, target market and existing technology.
- **SDK-based implementation:** find official SDK and API references, then prepare code examples or project files for your stack.
- **Payment handling:** include guidance for server-side request signing, asynchronous notification signature verification, and checking payment status.
- **Documentation and troubleshooting:** read relevant official references on demand and explain result codes, integration errors, and testing steps.
- **File delivery:** return explanations, generated source files, and a project ZIP when the task calls for a downloadable project.
- **Testing and launch preparation:** guide credential configuration, sandbox testing and the applicable go-live checklist. Generated code still needs review and testing in your environment.

## Install and use

1. Open [Antom Payment Assistant in Dify Marketplace](https://marketplace.dify.ai/plugin/antom/antom_payment_assistant) and install the available version in your workspace. Check that the publisher is **antom**.
2. In **Integrations → Tools → Tool Plugins**, find **Antom Payment Assistant** and add the `antom_payment_assistant` tool to your workflow or agent.
3. Select a model available in your workspace that supports **tool/function calling**. The selected model provider's usage and billing policies apply.
4. Enter your request in **Query string**, including your business scenario and programming language. Keep the default step and context settings to start; adjust them for your task.
5. Review the answer or download the generated files. Configure credentials in the generated application's server environment and test before deployment.

Try these requests:

- “I am new to Antom and use Dify. How do I register and start integrating?”
- “Help me choose between One-time Payments, Tokenized Payment and Billing for my business.”
- “Generate a Python Checkout Page integration with environment variable placeholders, request signing and notification verification. Return the project as a ZIP.”
- “Explain how to test this integration with Antom CLI in my local development environment.”

## Merchant onboarding and credentials

New merchants should use **[https://s.antom.com/joinDify](https://s.antom.com/joinDify)** and complete the account setup and product activation steps applicable to their business and region. Registration is not required for general questions or placeholder code; real integration testing and launch require the appropriate merchant configuration.

Keep merchant private keys, passwords, access tokens and sensitive customer data out of the query. Store application credentials securely on your server. Optional Client ID, Antom public key and gateway inputs provide context for generated examples; they do not authenticate this plugin to Antom.

The assistant can explain Antom CLI and MCP workflows. Account operations through those tools require the merchant's own configured and authorized environment; the plugin does not include an authenticated CLI or MCP connection.

## Tool inputs and outputs

| Input | Purpose |
| --- | --- |
| `query` | Your onboarding, product selection, integration, code generation or troubleshooting request. |
| `model` | The Dify model used to reason and generate responses. |
| `max_steps` | Maximum internal reasoning/tool steps in a call; default `90`. |
| `memory_turns` | Recent turns retained within a call; default `12`. |
| `history_turns` | Prior runs requested as context where Dify provides a supported conversation identity; default `3`, or `0` to omit them. |
| `client_id`, `antom_public_key`, `gateway_url` | Optional integration context. These values may be included in model prompts; they do not grant account access. |

Outputs can include **text**, **structured results**, **files** and a **project ZIP**. A question that only asks for advice may return text without files. Ask explicitly for a project or ZIP when you need one.

## FAQ

**Do I need an Antom account to start?**

You can ask questions and generate code with placeholders first. Use the [Dify onboarding entry](https://s.antom.com/joinDify) when you need a merchant account for testing or launch.

**Why did I receive an explanation but no files?**

Product advice and integration Q&A usually return text. For files, specify the payment product, language and requested deliverable. Review the answer for missing requirements or reported generation errors.

**What if a model call fails or stops early?**

Confirm that the selected model supports tool calling and that its provider is configured in your workspace. Check the node's error message, available quota, and the `max_steps` setting. When reporting a problem, include the plugin version and a redacted error message.

**Does the assistant execute a real payment?**

The plugin provides integration guidance and generates code. Payment credentials and actual payment requests belong to your separately configured integration. Downloading a project does not verify its build or payment flow.

**Does the embedded skill update automatically?**

The skill is a pinned copy packaged with the plugin. Maintainers synchronize it and publish new plugin versions; install a newer version to receive those changes. Referenced online documentation is read when needed and can change independently. Source details are recorded in [skill-source.json](skill-source.json).

## Migrating from the `ljf` plugin

The `antom/antom_payment_assistant` listing was published with version 0.2.1. On 7 December 2026, Dify maintainers [confirmed the old listing's deprecation notice and link to the new plugin](https://github.com/langgenius/dify-plugins/issues/4080#issuecomment-7470406552).

Install the **antom** plugin, then replace or reselect affected workflow/agent tool nodes and check their model, inputs and output mappings. Test each application before removing the old plugin. Marketplace migration does not by itself update existing application nodes or separately published templates. Do not assume that installation counts, ratings or other historical statistics are combined across the two listings.

## Runtime and privacy

Official references are fetched through native HTTPS, without requiring `curl` or `wget`. The plugin also retains file creation, ZIP delivery and command execution for code-generation tasks. Commands run with the plugin host's permissions; the temporary working directory is **not a security sandbox**. Workspace operators should review the host environment before enabling this capability.

The selected model receives the query and relevant skill, documentation and tool context. See [PRIVACY.md](PRIVACY.md) for storage, files and network handling. Generated code and its payment behavior require independent review and tests.

## Development

Use Python 3.12 and the pinned dependencies in `requirements.txt`. Verify the skill source with `python scripts/sync_integration_skill.py --check`, then run `python -m unittest discover -s tests`. An offline upstream checkout can be supplied with `--source-dir /path/to/checkout`. Package from the directory above the project:

```sh
dify plugin package ./antom-dify-payment-assistant
```

The `.difyignore` excludes tests, build scripts, local settings, caches and development instructions from the runtime package. Follow [Dify's Marketplace submission process](https://docs.dify.ai/en/develop-plugin/publishing/marketplace-listing/submit-plugin-to-marketplace) for releases. Version-specific scope and verification are recorded in `RELEASE.md`.

## Support and licenses

Open a [GitHub issue](https://github.com/mo-cha-lauren/antom-dify-payment-assistant/issues) or email [the maintainer](mailto:luoxiaofan.lxf@ant-intl.com), including the plugin version and a redacted error message.

This plugin is derived from `ljf/antom_payment_assistant` and [Skill Agent by lfenghx](https://github.com/lfenghx/skill_agent), licensed under **Apache-2.0**. The embedded official Antom integration skill is **MIT-licensed**. Original notices are preserved in [LICENSE](LICENSE), [NOTICE](NOTICE), and the skill's license file.
