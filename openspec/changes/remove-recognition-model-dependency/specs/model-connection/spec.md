# Spec Delta

## MODIFIED Requirements

### Requirement: 端点配置
系统 SHALL 允许用户配置 OpenAI 兼容端点的 base URL、API Key 和模型名，并持久化到本地配置；模型配置是可选增强，不是本地识别或本地查询的前置条件。

#### Scenario: 保存配置后保持有效
- **WHEN** 用户保存完整配置并重启应用
- **THEN** 系统继续使用已保存的 base URL、模型名和 API Key

#### Scenario: 配置缺失
- **WHEN** base URL、API Key 或模型名任一为空
- **THEN** 系统仍允许启动、本地识别和本地查询
- **AND** 不因配置缺失打开设置或阻止查询

## ADDED Requirements

### Requirement: 模型操作需要配置

系统 SHALL 只在用户主动触发模型增强操作时检查模型配置；配置缺失时不得自动发起模型请求，应提示用户前往设置。

#### Scenario: 未配置模型点击模型按钮
- **WHEN** 用户点击“模型再找找”或“模型识别”，但模型配置不完整
- **THEN** 系统不发起模型请求
- **AND** 提示用户先配置模型端点

#### Scenario: 未配置模型不自动调用
- **WHEN** 用户只进行本地识别或本地字库查询
- **THEN** 系统不检查模型请求前置条件
- **AND** 不发起任何模型请求
