# Spec Delta

## REMOVED Requirements

### Requirement: 返回本地候选与歧义信号
**Reason**: 候选歧义不再通过模型补充处理。
**Migration**: 使用“本地候选与用户确认”；多候选只展示给用户确认。

### Requirement: 本地识别可用性
**Reason**: Windows Ink 不可用时不再回退模型。
**Migration**: 使用“本地识别不可用”；保留手动输入。

### Requirement: 多字笔迹组识别
**Reason**: 空字组不再进入模型回退路径。
**Migration**: 使用“多字本地识别”；任一组失败直接报告本地错误。

### Requirement: 多字本地识别复用与失败处理
**Reason**: 删除模型回退和手动模型入口。
**Migration**: 使用“多字本地识别”与本地失败处理。

## ADDED Requirements

### Requirement: 本地候选与用户确认

本地识别 SHALL 返回按可能性排序的 1 到 3 个唯一候选字；唯一候选可直接展示，多候选由用户选择，空候选显示手动输入。系统 MUST NOT 调用任何模型补充候选。

#### Scenario: 唯一候选
- **WHEN** 本地识别只返回一个有效候选
- **THEN** 系统展示该候选
- **AND** 不调用模型

#### Scenario: 多个候选
- **WHEN** 本地识别返回两个或更多有效候选
- **THEN** 系统展示全部本地候选
- **AND** 等待用户确认

#### Scenario: 没有候选
- **WHEN** 本地识别没有返回有效候选
- **THEN** 系统返回空候选
- **AND** 显示手动输入入口

### Requirement: 本地识别不可用

Windows Ink 不可用或调用失败时，系统 SHALL 报告可读原因并保留手写内容；用户 MAY 手动输入，系统 MUST NOT 自动回退模型。

#### Scenario: Windows Ink 不可用
- **WHEN** 中文手写识别器不可用
- **THEN** 系统提示本地识别不可用
- **AND** 允许手动输入
- **AND** 不发起模型请求

#### Scenario: 本地识别异常
- **WHEN** Windows Ink 调用抛出错误
- **THEN** 系统保留手写内容并提示失败
- **AND** 不发起模型请求

### Requirement: 多字本地识别

多字识别 SHALL 复用单字的 Windows Ink 识别器；每组返回有序候选并采用首个候选。多个候选时产生可读 warning；空候选或识别异常时报告本地失败，不调用 VLM。

#### Scenario: 多字本地成功
- **WHEN** 所有字组都返回本地候选
- **THEN** 系统按顺序采用每组首个候选
- **AND** 不调用 VLM

#### Scenario: 多字本地失败
- **WHEN** 任一字组为空、切分失败或本地识别异常
- **THEN** 系统报告本地失败
- **AND** 不伪造识别字或调用模型
