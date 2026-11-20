# model-connection Specification

## Purpose
让用户配置任意 OpenAI 兼容的视觉模型端点，在本机安全保存连接信息，并在使用前验证配置是否可用。

## Requirements

### Requirement: 端点配置
系统 SHALL 允许用户配置 OpenAI 兼容端点的 base URL、API Key 和模型名，并持久化到本地配置。

#### Scenario: 保存配置后保持有效
- **WHEN** 用户保存完整配置并重启应用
- **THEN** 系统继续使用已保存的 base URL、模型名和 API Key

#### Scenario: 配置缺失
- **WHEN** base URL、API Key 或模型名任一为空时用户发起查询
- **THEN** 系统不发起请求，并引导用户前往设置补全配置

### Requirement: 本地密钥保护
系统 SHALL 仅在本地保存 API Key，不得将其写入生词本、导出文件或应用日志。

#### Scenario: 界面掩码
- **WHEN** 用户在设置界面查看已保存的 API Key
- **THEN** 默认以掩码显示，只有主动操作时才显示明文

#### Scenario: 日志不含密钥
- **WHEN** 系统记录请求错误或调试信息
- **THEN** 日志中不出现完整 API Key

### Requirement: 连接测试
系统 SHALL 提供连接测试，向配置的端点发送一次最小请求，并报告是否成功以及失败原因。

#### Scenario: 测试成功
- **WHEN** 配置有效且端点可达
- **THEN** 系统提示连接成功，并显示所用模型名

#### Scenario: 测试失败
- **WHEN** 端点不可达、鉴权失败或模型不存在
- **THEN** 系统提示具体失败原因，且不清除已保存的配置

### Requirement: OpenAI 兼容请求
系统 SHALL 以 OpenAI Chat Completions 兼容格式发送图像和提示词，并可适配用户提供的任意兼容 base URL。

#### Scenario: 自定义兼容端点
- **WHEN** 用户配置第三方 OpenAI 兼容端点的 base URL
- **THEN** 系统按该端点接受的方式拼接请求路径并完成查询

#### Scenario: 以图像方式提交手写内容
- **WHEN** 系统发起查询
- **THEN** 请求以图像内容加文本提示的形式提交手写字符，而不是依赖本地 OCR 结果
