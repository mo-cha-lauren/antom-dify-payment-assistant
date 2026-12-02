# Privacy and runtime behavior

Effective date: 2026-12-01 · Plugin version: 0.2.1

Antom Payment Assistant runs inside your Dify plugin host. It has no separate developer-operated backend or analytics service. This statement does not mean that prompts or files stay only on your device: Dify, your selected model provider, and destinations requested by tools can process data as described below.

## Data processed

| Data | Processing and retention |
| --- | --- |
| Queries, model context, skill text, and tool results | Sent through Dify to the selected model provider to answer questions and generate files. The provider's retention and billing policies apply. |
| Optional Client ID, Antom public key, and gateway URL | Included in integration context sent to the model. They do not authenticate this plugin to Antom. |
| Conversation history and resume metadata | Stored through Dify's plugin storage. The inherited engine records recent query/answer turns (up to 50 retained turns per storage key), resume state, and working-directory references. The history input controls context injection; setting it to zero does not disable all storage writes. |
| Generated files and downloaded public references | Written to a temporary working directory on the plugin host and returned through Dify when exported. Files can remain after a call; there is no automatic per-call deletion guarantee. Host administrators manage storage lifecycle and cleanup. |
| Logs | Detailed plugin diagnostics are disabled by default. Optional debug logging records event names rather than model arguments or result bodies. Dify, subprocesses, or model-provider infrastructure may still maintain their own operational logs. |

Version 0.2.0 isolates storage keys by the host's application/endpoint and conversation/session identifiers. When usable identifiers are absent, it uses a new ephemeral key instead of a shared global key. It does not load legacy global history. Installing this release does not erase data already stored by an older plugin.

## Network and command execution

The assistant reads public Antom documentation referenced by its pinned skill at docs.antom.com and cdn.marmot-cloud.com, plus official Alipay Global Open SDK source on GitHub/raw.githubusercontent.com. The native documentation tool makes public HTTPS GET requests without merchant credentials, rejects unsupported destinations, bounds response size and duration, and keeps results in memory for the current run. Retrieved text is sent to the selected model as reference material. Merchant registration links use https://s.antom.com/joinDify and lead to Antom's onboarding site; normal browser data is then handled by that site.

The inherited file-generation engine can run commands such as Python, shell commands, package managers, and HTTP clients with the plugin process's permissions. Commands can contact destinations beyond the documentation hosts and process files they can access. The temporary working directory is not an operating-system sandbox. Administrators must evaluate the plugin host's filesystem access, network access, and deployment isolation before enabling this capability.

File tools reject symlinks below their allowed root. Ordinary commands have a 60-second limit, automatic Python dependency installation has a 120-second limit, and each process is limited to 1 MiB of combined captured stdout and stderr. Exceeding a limit stops the process group on POSIX hosts and returns a structured error without partial output. These limits do not restrict every filesystem or network operation performed by a command, nor replace host CPU, memory, disk, or network controls.

The assistant is instructed to generate integration code and guidance without requesting merchant private keys, passwords, or access tokens. Antom CLI, MCP authentication, and merchant API operations belong in the merchant's own authorized environment. The plugin does not bundle a logged-in CLI/MCP account or shared merchant credentials. These instructions do not turn its command runner into a security boundary.

## User and administrator controls

- Keep secrets and sensitive customer data out of queries, optional context, and uploaded/generated files.
- Review model-provider settings and returned code before using it with real merchant data.
- Contact your Dify administrator about stored history, temporary files, logs, and deletion. Uninstalling a plugin should not be assumed to delete all host backups or model-provider records.
- Old and new publisher entries are separate plugin identities. Review each entry's retained data when migrating.

For plugin questions, contact [the maintainer](mailto:luoxiaofan.lxf@ant-intl.com) or open a [GitHub issue](https://github.com/mo-cha-lauren/antom-dify-payment-assistant/issues). Send only redacted diagnostics.
