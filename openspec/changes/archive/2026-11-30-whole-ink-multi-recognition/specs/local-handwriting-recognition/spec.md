# Spec Delta

## ADDED Requirements

### Requirement: 多字整幅文本候选
系统 SHALL 在多字模式把整幅画布的全部笔迹一次提交给 Windows Ink，返回最多 3 个整体文本候选；候选按识别顺序保留，去重后展示，空候选不伪造文本。

#### Scenario: 整幅识别成功
- **WHEN** 用户在多字模式下提交多个字的笔迹
- **THEN** 系统返回整体文本候选
- **AND** 不再返回逐字组候选

#### Scenario: 多个文本候选
- **WHEN** Windows Ink 返回多个整体文本候选
- **THEN** 系统按识别顺序保留前 3 个唯一候选
- **AND** 自动采用第 1 个候选

#### Scenario: 空候选
- **WHEN** Windows Ink 没有返回可用整体文本
- **THEN** 系统显示手动输入
- **AND** 不伪造识别文本

## MODIFIED Requirements

### Requirement: 本地候选与自动首查
本地识别 SHALL 在单字模式返回最多 3 个唯一单字候选，在多字模式返回最多 3 个整体文本候选；两种模式都自动采用第 1 个候选查询。单字模式保留每组一份手动输入，多字模式保留一份整体手动输入；空候选不伪造识别字。

#### Scenario: 唯一候选
- **WHEN** 本地识别只返回一个有效候选
- **THEN** 系统自动查询该候选

#### Scenario: 多个候选
- **WHEN** 本地识别返回两个或更多候选
- **THEN** 系统自动查询第 1 个候选
- **AND** 候选面板保留其他候选供用户切换

#### Scenario: 没有候选
- **WHEN** 本地识别没有有效候选
- **THEN** 系统显示手动输入
- **AND** 不伪造识别字

## REMOVED Requirements

### Requirement: 多字分组候选
**Reason**: 多字模式改为整幅文本候选，不再生成逐字组候选。
**Migration**: 使用整幅识别返回的整体文本候选；“逐字查看”按整体文本拆字。
