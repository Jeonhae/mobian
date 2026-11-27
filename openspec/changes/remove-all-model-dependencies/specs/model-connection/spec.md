# Spec Delta

## REMOVED Requirements

### Requirement: 端点配置
**Reason**: 程序不再支持大模型端点、模型名或 API Key 配置。
**Migration**: 设置页只保留生词本路径；旧配置中的模型字段被忽略。

### Requirement: 本地密钥保护
**Reason**: 不再保存 API Key，也不需要 keyring 凭据存储。
**Migration**: 首次启动检测旧凭据并提示清理；用户确认后删除 `mobian`/`api-key` 凭据，取消则下次启动继续询问。

### Requirement: 连接测试
**Reason**: 没有模型端点可测试。
**Migration**: 删除连接测试和相应设置 UI。

### Requirement: OpenAI 兼容请求
**Reason**: 程序不再发送任何模型请求。
**Migration**: 使用 Windows Ink 本地识别和本地字库。

### Requirement: 模型操作需要配置
**Reason**: 没有模型操作或模型配置。
**Migration**: 删除模型按钮及配置检查。
