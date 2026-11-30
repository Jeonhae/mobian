# Spec Delta

## ADDED Requirements

### Requirement: 整幅文本候选
系统 SHALL 把整幅画布的全部笔迹一次提交给 Windows Ink，返回最多 3 个整体文本候选；候选按识别顺序保留，去重后展示，空候选不伪造文本。

#### Scenario: 整幅识别成功
- **WHEN** 用户提交手写内容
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

### Requirement: 统一候选与自动首查
本地识别 SHALL 返回最多 3 个唯一整体文本候选，并自动采用第 1 个候选查询。候选面板 SHALL 保留所有候选和一份整体手动输入；空候选不伪造识别字。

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

## MODIFIED Requirements

### Requirement: 使用笔迹序列做本地识别
系统 SHALL 把画布中的笔迹序列（每笔的点、顺序与压感）交给 Windows Ink 本地识别，不依赖先把笔迹渲染成图片。

#### Scenario: 笔迹识别
- **WHEN** 用户提交手写内容
- **THEN** 本地识别器基于笔迹序列返回整体文本候选，而不是只基于渲染图片

#### Scenario: 多笔顺序保留
- **WHEN** 字符由多笔组成
- **THEN** 系统保留笔画顺序与压感信息提交给本地识别器，不重新排序或合并笔画

## REMOVED Requirements

### Requirement: 本地候选与自动首查
**Reason**: 单字/多字候选入口统一为整幅文本候选，不再按模式区分。
**Migration**: 使用“统一候选与自动首查”和“整幅文本候选”。

### Requirement: 多字整幅文本候选
**Reason**: 整幅文本候选现在是唯一识别路径，不再是“多字模式”专属行为。
**Migration**: 使用“整幅文本候选”。
