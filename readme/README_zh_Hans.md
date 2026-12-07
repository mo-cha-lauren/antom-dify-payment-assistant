# Antom Payment Assistant：Dify 支付集成助手

[![License: Apache 2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](https://github.com/mo-cha-lauren/antom-dify-payment-assistant/blob/main/LICENSE)
[![Dify Plugin](https://img.shields.io/badge/Dify-Plugin-green.svg)](https://marketplace.dify.ai/plugin/antom/antom_payment_assistant)

在 Dify 工作流或 Agent 中，用自然语言描述业务和技术栈，获取 **Antom 单笔支付、Tokenized Payment 和 Billing 订阅支付**的产品选型、集成指引与代码示例。插件内置 [Antom 官方集成 Skill](https://github.com/ant-intl/antom-ai-tools/tree/main/skills/antom-integration)，按任务读取相关 SDK、API 和集成文档。

**新商户从 [Dify 专属入口入驻 Antom](https://s.antom.com/joinDify)。** 未注册也可以先咨询、使用占位符准备代码；已有商户继续使用自己的 Antom 账号。

发布者：`antom` · 插件名：`antom_payment_assistant` · 版本：`0.2.2`

[从 Dify Marketplace 安装](https://marketplace.dify.ai/plugin/antom/antom_payment_assistant) · [English](../README.md) · [源码](https://github.com/mo-cha-lauren/antom-dify-payment-assistant) · [隐私说明](../PRIVACY.md)

## 可以集成哪些产品

| 支付产品 | 提供的集成指引 |
| --- | --- |
| **One-time Payments（单笔支付）** | 为商品、服务或独立订单接入收款。 |
| **Tokenized Payment** | 接入支付授权和后续 Token 支付，包括周期性自动扣款场景。 |
| **Billing / 订阅支付** | 规划订阅集成，并按官方产品文档实现相应账单与订阅流程。 |

助手可以帮助选择 **Checkout Page（托管收银台）**、**Payment Element（嵌入式支付组件）**或 **API-only** 集成。具体可用方式取决于所选产品、支付方式和商户配置。

## 能帮你做什么

- **产品与方案选型**：结合业务场景、目标市场和现有技术栈选择集成方式。
- **SDK 接入与代码生成**：查阅官方 SDK、API 和示例，准备适合项目的代码或工程文件。
- **支付处理指引**：覆盖服务端请求签名、异步通知验签和支付状态确认。
- **集成答疑与排障**：按需读取官方文档，解释结果码、集成错误和测试步骤。
- **文件交付**：根据任务返回文字、源代码文件或项目 ZIP；需要工程包时可以明确提出。
- **测试与上线准备**：说明凭证配置、沙箱验证和适用的上线检查项。生成的代码仍需在自己的环境中审核、测试。

## 安装与使用

1. 打开 [Dify Marketplace 插件页](https://marketplace.dify.ai/plugin/antom/antom_payment_assistant)，安装工作区可用的版本，确认发布者为 **antom**。
2. 到「集成 → 工具 → 工具插件」找到 **Antom Payment Assistant**，将 `antom_payment_assistant` 工具加入工作流或 Agent。
3. 选择工作区中**支持工具调用**的大模型。模型用量和计费遵循所选模型服务商的规则。
4. 在「查询语句」里填写业务场景、开发语言和需求。可以先使用默认执行轮数和上下文设置，再按任务调整。
5. 查看回答或下载生成文件，在自己的应用服务端配置凭证并完成测试。

可以这样提问：

- “我是 Dify 用户，第一次接入 Antom，如何注册并开始集成？”
- “请帮我比较单笔支付、Tokenized Payment 和 Billing，选择适合我业务的产品。”
- “生成 Python Checkout Page 集成项目，用环境变量占位，包含请求签名和通知验签，打包成 ZIP。”
- “我已经有接入代码，如何在本地使用 Antom CLI 做测试？”

## 商户入驻与凭证

新商户使用 **[https://s.antom.com/joinDify](https://s.antom.com/joinDify)**，按页面完成适用的账号配置和产品开通。一般咨询和占位代码不要求先注册；实际联调和上线需要相应商户环境。

请勿在问题中粘贴商户私钥、密码、访问令牌或敏感客户资料。应用凭证应安全保存在服务端。可选的 Client ID、Antom 公钥和网关输入用于生成示例的上下文，不会使插件获得 Antom 账号访问权限。

助手可以说明 Antom CLI 与 MCP 的使用流程。通过这些工具操作账号时，需要商户自己的配置和授权环境；插件不自带已认证的 CLI 或 MCP 连接。

## 输入与输出

| 输入 | 用途 |
| --- | --- |
| `query` | 入驻、选型、集成、代码生成或排障问题。 |
| `model` | 用于理解任务和生成回答的 Dify 大模型。 |
| `max_steps` | 单次调用内部执行轮数上限，默认 `90`。 |
| `memory_turns` | 单次调用内保留的最近上下文轮数，默认 `12`。 |
| `history_turns` | Dify 提供可用对话标识时请求的历史轮数，默认 `3`；设为 `0` 可不注入。 |
| `client_id`、`antom_public_key`、`gateway_url` | 可选集成上下文，可能进入模型提示，不用于获取账号权限。 |

输出可以包含**文字、结构化结果、文件和项目 ZIP**。纯咨询问题只返回文字、不生成文件属于正常情况；需要项目或 ZIP 时请在需求中说明。

## 常见问题

**没有 Antom 账号，可以先用吗？**

可以先咨询和生成带占位符的代码。需要商户环境联调或上线时，再通过 [Dify 入驻入口](https://s.antom.com/joinDify)准备账号。

**为什么只有回答，没有文件？**

产品选型和问答通常返回文字。需要文件时，说明支付产品、开发语言和交付物，并查看回答中是否还缺需求信息或出现生成错误。

**模型调用失败或提前结束怎么办？**

检查模型是否支持工具调用、工作区是否正确配置模型服务商，以及节点错误信息、可用额度和 `max_steps` 设置。反馈时附上插件版本及脱敏错误信息。

**插件会直接执行真实支付吗？**

插件提供集成指引并生成代码。支付凭证和实际支付请求由另外配置的应用处理。下载到工程不代表其构建或支付流程已经验证。

**内置 Skill 会自动更新吗？**

内置 Skill 固定到一个明确版本，由维护者同步后随新版插件发布；更新插件才能获得这些改动。其引用的线上文档会按需读取，可以独立变化。来源和校验值见 [skill-source.json](https://github.com/mo-cha-lauren/antom-dify-payment-assistant/blob/main/skill-source.json)。

## 从 ljf 旧插件迁移

`antom/antom_payment_assistant` 已从 0.2.1 起在 Marketplace 发布。2026 年 12 月 7 日，Dify 维护者[确认已为旧条目添加弃用提示并引导到新版插件](https://github.com/langgenius/dify-plugins/issues/4080#issuecomment-7470406552)。

安装 **antom** 发布的插件后，替换或重新选择工作流、Agent 中的工具节点，核对模型、输入参数和输出映射，验证应用正常后再移除旧插件。市场迁移本身不代表已安装应用的节点或另行发布的模板自动更新，也不代表两条市场记录的安装量、评分和历史数据会自动合并。

## 运行与隐私

官方参考资料通过原生 HTTPS 获取，不要求安装 `curl` 或 `wget`。插件同时保留代码生成任务所需的文件创建、ZIP 打包及命令执行能力。命令使用插件宿主权限运行，临时工作目录**不是安全沙箱**，工作区管理者应评估运行环境。

所选模型会接收问题及相关 Skill、文档和工具上下文。存储、文件与网络处理见[隐私说明](../PRIVACY.md)。生成代码及其支付行为需要独立审核和测试。

## 支持与许可证

问题反馈：[GitHub Issues](https://github.com/mo-cha-lauren/antom-dify-payment-assistant/issues) · [维护者邮箱](mailto:luoxiaofan.lxf@ant-intl.com)。请附上插件版本和脱敏错误信息。

插件源自 `ljf/antom_payment_assistant` 和 [Skill Agent by lfenghx](https://github.com/lfenghx/skill_agent)，采用 **Apache-2.0** 许可证；内置 Antom 官方集成 Skill 采用 **MIT** 许可证。原版权与第三方许可保存在项目 LICENSE、NOTICE 和 Skill 许可文件中。
