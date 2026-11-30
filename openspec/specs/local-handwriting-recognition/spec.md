# local-handwriting-recognition Specification

## Purpose
使用 Windows Ink 系统手写识别，把画布上的笔迹序列转换为本地候选字，为单字查询提供免费、快速的本地识别来源。

## Requirements

### Requirement: 使用笔迹序列做本地识别
系统 SHALL 把画布中的笔迹序列（每笔的点、顺序与压感）交给 Windows Ink 本地识别，不依赖先把笔迹渲染成图片。

#### Scenario: 笔迹识别
- **WHEN** 用户在单字模式下提交一个手写字符
- **THEN** 本地识别器基于笔迹序列返回候选字，而不是只基于渲染图片

#### Scenario: 多笔顺序保留
- **WHEN** 字符由多笔组成
- **THEN** 系统保留笔画顺序与压感信息提交给本地识别器，不重新排序或合并笔画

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
