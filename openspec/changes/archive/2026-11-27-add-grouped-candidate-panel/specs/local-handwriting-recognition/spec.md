# Spec Delta

## REMOVED Requirements

### Requirement: 本地候选与用户确认
**Reason**: 单字和多字都自动查询每组首个候选，不再等待用户确认。
**Migration**: 使用“本地候选与自动首查”。

### Requirement: 多字本地识别
**Reason**: 空字组不再让整批失败；每组候选保留给分组候选面板。
**Migration**: 使用“多字分组候选”。

## ADDED Requirements

### Requirement: 本地候选与自动首查

本地识别 SHALL 返回每组最多 3 个唯一候选；单字和多字都自动采用第 1 个候选查询。候选面板 SHALL 保留所有候选和每组一份手动输入，空候选不伪造识别字。

#### Scenario: 唯一候选
- **WHEN** 本地识别只返回一个有效候选
- **THEN** 系统自动查询该候选

#### Scenario: 多个候选
- **WHEN** 本地识别返回两个或更多候选
- **THEN** 系统自动查询第 1 个候选
- **AND** 候选面板保留其他候选供用户切换

#### Scenario: 没有候选
- **WHEN** 某组没有有效候选
- **THEN** 该组显示手动输入
- **AND** 不伪造识别字

### Requirement: 多字分组候选

多字识别 SHALL 为每个字组返回有序本地候选，并保留每组 source PNG 和顺序；每组自动查询第 1 个候选。空组 MUST 保留为可手动输入的字组，不得导致整批多字失败。

#### Scenario: 多字分组成功
- **WHEN** 所有字组都有本地候选
- **THEN** 系统按组顺序自动查询每组首候选
- **AND** 面板显示“第 1 字 … 第 N 字”

#### Scenario: 某个字组为空
- **WHEN** 多字中某个字组没有候选
- **THEN** 系统保留该组编号和手动输入
- **AND** 其他组继续处理
