# Antom Payment Assistant：Dify 支付集成助手

在 Dify 工作流或 Agent 中获取 Antom 商户入驻指引、支付产品选型、集成答疑和代码生成帮助。插件内置来自 [Antom 官方仓库](https://github.com/ant-intl/antom-ai-tools/tree/main/skills/antom-integration)的集成 Skill，并根据任务读取其引用的线上文档。

**新商户从 Dify 专属入口入驻：[https://s.antom.com/joinDify](https://s.antom.com/joinDify)。** 已有商户继续使用原 Antom Dashboard 账号。一般咨询和使用占位符生成代码不要求先注册；实际测试和上线前，按 Antom 页面完成商户配置及所需产品开通。

发布者：`antom` · 插件名：`antom_payment_assistant` · 版本：`0.2.1`

## 如何使用

1. 安装插件。当前为迁移候选版本，正式市场条目审核上线前，可在工作区允许时通过本地插件包安装。
2. 到「集成 → 工具 → 工具插件」找到 Antom Payment Assistant，将工具加入工作流或 Agent。
3. 选择支持工具调用的大模型，填写业务场景、开发语言和集成需求。
4. 查看回答或下载生成的代码文件；在自己的开发环境配置服务端环境变量并测试。

例如：“我是 Dify 用户，第一次接入 Antom，如何注册？”或“为会员订阅业务选择支付产品，并生成 Python 接入示例。”

请勿在问题中粘贴商户私钥、密码、访问令牌或敏感客户资料。可选的 Client ID、公钥和网关仅作为生成代码的上下文，会进入模型提示，不会让插件自动获得 Antom 账号访问权限。Skill 中涉及的 Antom CLI 或 MCP 操作，需要在商户自己已配置并获授权的环境执行。

官方文档通过原生 HTTPS 工具读取，不依赖宿主安装 curl、wget 或运行命令。文件生成与 ZIP 打包也使用原生文件操作。运行生成项目的检查仍取决于宿主可用的语言环境；文件下载成功不表示生成项目或支付流程已验证。回答会过滤模型的思考标签和内部代理标记。

## Skill 更新与入驻链接

内置 Skill 固定到官方仓库的一个明确提交，保留原文并在构建时加入 Dify 入驻和文档读取适配说明。在本插件中，`fetch_documentation` 代替上游通用 curl 示例。即使引用的线上文档出现通用注册链接，面向 Dify 用户展示的入驻入口仍使用 **https://s.antom.com/joinDify**。技术文档和支付规范保持官方来源。

官方仓库更新后，已安装插件中的 Skill 不会自动变化，需要维护者同步、重新打包并发布新版。版本来源与校验值记录在源码锁定文件中。

## 从 ljf 发布的旧插件迁移

`ljf/antom_payment_assistant` 与 `antom/antom_payment_assistant` 是不同插件身份。安装新版后，逐个替换或重新选择工作流、Agent 中对应的工具节点，并检查模型和参数配置。验证应用正常后再移除旧插件。旧市场条目的弃用提示和跳转需由 Dify 维护者处理，目前不代表迁移已获批准或完成。

插件保留原有文件生成和命令执行能力。临时工作目录不是安全沙箱，命令具有插件进程可访问的权限；部署方需评估运行环境。查询、文件及上下文的数据处理见[隐私说明](../PRIVACY.md)。

源码与反馈：[GitHub 仓库](https://github.com/mo-cha-lauren/antom-dify-payment-assistant) · [维护者邮箱](mailto:luoxiaofan.lxf@ant-intl.com)。版权及第三方许可见项目 LICENSE、NOTICE 和 Skill 许可文件。
