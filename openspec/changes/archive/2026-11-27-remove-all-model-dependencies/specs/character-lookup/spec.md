# Spec Delta

## REMOVED Requirements

### Requirement: 返回结构化释义
**Reason**: 结果不再由视觉模型生成，改为本地字库事实。
**Migration**: 使用“返回本地结构化释义”。

### Requirement: 校验模型输出
**Reason**: 没有模型输出需要校验。
**Migration**: 删除模型 JSON 解析与校验。

### Requirement: 查询错误处理
**Reason**: 删除所有模型网络、鉴权和配额错误。
**Migration**: 使用本地识别/字库失败提示。

### Requirement: 可修正识别字并重查
**Reason**: 重查只走本地字库，不再有文本模型/图片模型回退。
**Migration**: 使用“按字本地重查”。

### Requirement: 返回识别候选
**Reason**: 候选只来自 Windows Ink，不再来自模型。
**Migration**: 使用“返回本地识别候选”。

### Requirement: 本地生词本优先
**Reason**: 删除“模型解释”回退语义。
**Migration**: 使用“本地生词本优先（本地-only）”。

### Requirement: 两阶段失败处理
**Reason**: 识别和释义都不再涉及模型网络失败。
**Migration**: 使用“本地两阶段失败处理”。

### Requirement: 合并候选并标注识别来源
**Reason**: 没有模型候选需要合并。
**Migration**: 只展示本地候选。

### Requirement: 手动请求模型补找
**Reason**: 删除模型识别入口。
**Migration**: 本地候选或手动输入。

### Requirement: 模型补充期间的候选交互
**Reason**: 没有模型补充状态。
**Migration**: 本地候选立即可选。

### Requirement: 事实只读与修正字重查
**Reason**: 删除模型解释字段和文本模型回退。
**Migration**: 使用“本地事实只读与按字重查”。

### Requirement: 多字识别结果编排
**Reason**: 删除模型解释来源。
**Migration**: 使用“本地多字结果编排”。

### Requirement: 本地字库保存行组合
**Reason**: 删除“没有模型的字库结果”这类模型对比表述。
**Migration**: 使用“本地字库保存行组合（本地-only）”。

### Requirement: 释义阶段不使用模型
**Reason**: 整个程序不再使用模型，不再需要单独声明释义阶段。
**Migration**: 使用本地字库释义。

### Requirement: 单字本地识别与可选模型补充
**Reason**: 删除全部模型按钮和手动补充。
**Migration**: 使用“单字本地识别”。

### Requirement: 手动模型补充超时与取消
**Reason**: 没有手动模型补充。
**Migration**: 删除模型补充状态、超时和取消。

### Requirement: 多字本地失败与可选模型识别
**Reason**: 删除多字手动模型入口。
**Migration**: 使用“多字本地失败处理”。

### Requirement: 模型增强入口可用性
**Reason**: 没有模型增强入口。
**Migration**: 删除模型按钮和配置状态。

## ADDED Requirements

### Requirement: 返回本地结构化释义

系统 SHALL 为每个查询字符返回本地字库或本地生词本提供的结构化结果；系统 MUST NOT 调用任何生成式模型。

#### Scenario: 本地记录或字库命中
- **WHEN** 用户确认一个字且本地生词本或字库有记录
- **THEN** 系统展示该字可用的本地字段
- **AND** 不发起模型请求

#### Scenario: 本地未收录
- **WHEN** 本地生词本和所有本地字库都没有该字
- **THEN** 系统显示“本地字库未收录”
- **AND** 保留手动输入和按字重查

### Requirement: 单字本地识别

单字查询 SHALL 只使用 Windows Ink 本地候选；唯一候选直接展示，多候选等待用户选择，空候选显示手动输入。系统 MUST NOT 自动或手动调用模型。

#### Scenario: 唯一候选
- **WHEN** 本地识别只返回一个候选
- **THEN** 系统展示该候选

#### Scenario: 多候选
- **WHEN** 本地识别返回多个候选
- **THEN** 系统展示全部候选并等待用户选择

#### Scenario: 空候选
- **WHEN** 本地识别没有候选
- **THEN** 系统显示手动输入入口

### Requirement: 返回本地识别候选

单字第一步 SHALL 只做本地字形识别，返回 1 到 3 个唯一候选；每个候选包含字、置信度和简短说明，不包含模型来源。

#### Scenario: 本地候选列表
- **WHEN** 用户提交单字
- **THEN** 系统展示本地候选

#### Scenario: 无效候选
- **WHEN** 本地识别返回空、多码位或重复候选
- **THEN** 系统丢弃无效项

### Requirement: 本地生词本优先（本地-only）

用户确认字之后，系统 SHALL 先查本地 TSV；完整记录直接展示。记录缺失或不完整时查本地字库；字库和生词本都没有记录时显示“本地字库未收录”，不得调用模型。

#### Scenario: 本地记录完整
- **WHEN** 本地 TSV 有完整记录
- **THEN** 系统直接展示该记录

#### Scenario: 本地记录不完整
- **WHEN** 本地 TSV 缺失或不完整
- **THEN** 系统查询本地字库

#### Scenario: 都未收录
- **WHEN** 本地 TSV 和所有本地字库都没有记录
- **THEN** 系统显示“本地字库未收录”

### Requirement: 按字本地重查

系统 SHALL 显示识别字并允许用户修正；重查 MUST 只查询本地字库/生词本，以用户修正字为准，不得调用模型。

#### Scenario: 修正字重查
- **WHEN** 用户修改识别字并触发重查
- **THEN** 系统按修正字查询本地字库
- **AND** 不发起模型请求

### Requirement: 本地两阶段失败处理

系统 SHALL 分别处理本地识别阶段和本地查询阶段的失败，并保留画布、候选和用户选择。

#### Scenario: 识别失败
- **WHEN** Windows Ink 不可用或返回空候选
- **THEN** 系统提示失败并保留画布/手动输入

#### Scenario: 本地查询失败
- **WHEN** 本地字库读取失败或未收录
- **THEN** 系统显示可读错误并允许重试/重查

### Requirement: 本地事实只读与按字重查

字库命中时，事实区的字、读音、释义和结构 MUST 只读；系统 SHALL 提供独立的修正识别字输入，用该输入触发本地重查。

#### Scenario: 事实区只读
- **WHEN** 结果包含字库事实
- **THEN** 事实字段不可编辑

#### Scenario: 修正字重查
- **WHEN** 用户填写修正字并点击按字重查
- **THEN** 系统以修正字查询本地字库

### Requirement: 本地多字结果编排

多字每个笔迹组的首个本地候选 SHALL 进入与单字相同的本地 `lookup_confirmed` 流程，结果按横向位置从左到右返回，并保留 source PNG 与确认字。

#### Scenario: 本地多字成功
- **WHEN** 各字组都有本地候选
- **THEN** 系统按顺序查询释义
- **AND** 不调用 VLM

#### Scenario: 多候选提示
- **WHEN** 某个字组有多个本地候选
- **THEN** 系统采用首个候选并提示可按字重查

### Requirement: 多字本地失败处理

多字本地失败、切分不可靠或任一字组为空时，系统 SHALL 报告本地错误，保留画布和 source PNG；不得调用模型。

#### Scenario: 本地多字失败
- **WHEN** 多字本地识别不可用或任一字组为空
- **THEN** 系统显示本地失败
- **AND** 保留手写内容

### Requirement: 本地字库保存行组合（本地-only）

字库命中时，最终 8 列 TSV 行 SHALL 由本地字库事实和用户可编辑字段组合生成，不得写入模型内容；字库字段不得被解释字段覆盖。

#### Scenario: 保存本地字库结果
- **WHEN** 用户保存字库结果
- **THEN** 拼音来自字库读音
- **AND** 现代义项来自字库释义或用户编辑内容
- **AND** TSV 仍为 8 列
