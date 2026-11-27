# local-handwriting-recognition Specification

## Purpose
使用 Windows Ink 系统手写识别，把画布上的笔迹序列转换为本地候选字，为单字和多字查询提供免费、快速、离线且不依赖生成式模型的识别来源。

## Requirements

### Requirement: 使用笔迹序列做本地识别
系统 SHALL 把画布中的笔迹序列（每笔的点、顺序与压感）交给 Windows Ink 本地识别，不依赖先把笔迹渲染成图片。

#### Scenario: 笔迹识别
- **WHEN** 用户在单字模式下提交一个手写字符
- **THEN** 本地识别器基于笔迹序列返回候选字，而不是只基于渲染图片

#### Scenario: 多笔顺序保留
- **WHEN** 字符由多笔组成
- **THEN** 系统保留笔画顺序与压感信息提交给本地识别器，不重新排序或合并笔画

### Requirement: 返回本地候选与歧义信号
本地识别 SHALL 返回按可能性排序的 1 到 3 个唯一候选字；由于 Windows Ink 不提供数值置信度，系统 SHALL 以候选数量作为歧义信号：唯一候选视为明确，多个候选视为歧义，空候选视为没有结果。

#### Scenario: 唯一候选视为明确
- **WHEN** 本地识别只返回一个有效候选
- **THEN** 该候选被视为明确，查询流程可以直接展示它
- **AND** 不自动发起其他识别请求

#### Scenario: 多个候选视为歧义
- **WHEN** 本地识别返回两个或更多有效候选
- **THEN** 查询流程展示全部本地候选并等待用户确认

#### Scenario: 丢弃无效候选
- **WHEN** 本地识别返回空、多码位或重复候选
- **THEN** 系统丢弃无效项，只保留唯一有效候选

#### Scenario: 没有本地候选
- **WHEN** 本地识别没有返回任何有效候选
- **THEN** 本地识别返回空候选
- **AND** 查询流程显示手动输入入口

### Requirement: 本地识别可用性
Windows Ink 不可用（缺少中文手写识别器/语言包、平台不支持或调用失败）时，系统 SHALL 报告可读原因且不得崩溃；用户 MAY 手动输入，系统 MUST NOT 自动回退到生成式模型。

#### Scenario: 没有中文手写识别器
- **WHEN** 系统未安装中文手写识别语言包或没有可用识别器
- **THEN** 系统提示本地手写识别不可用
- **AND** 允许手动输入

#### Scenario: 本地识别调用失败
- **WHEN** Windows Ink 调用抛出错误或超时
- **THEN** 系统保留手写内容
- **AND** 提示本地识别失败

### Requirement: 多字笔迹组识别
系统 SHALL 对多字的每个笔迹组复用单字使用的 Windows Ink 识别器；每组返回有序候选，查询流程自动采用首个候选。多个候选时 MUST 产生可读 warning，空候选时不得伪造识别字。

#### Scenario: 单组识别
- **WHEN** 一个多字笔迹组交给 Windows Ink
- **THEN** 系统返回该组的有序候选
- **AND** 查询流程采用第一个候选作为该字

#### Scenario: 多候选
- **WHEN** 一个笔迹组返回两个或更多候选
- **THEN** 系统采用第一个候选
- **AND** 提示该字存在多个本地候选、可重查

#### Scenario: 空候选
- **WHEN** 一个笔迹组没有返回有效候选
- **THEN** 系统不生成该字的本地识别结果
- **AND** 多字流程报告本地错误

### Requirement: 多字本地识别复用与失败处理
多字识别 MUST 复用与单字相同的 Windows Ink 能力和中文识别器；Windows Ink 不可用或多字识别调用失败时，系统 SHALL 保留笔迹并报告本地失败，不得调用生成式模型。

#### Scenario: Windows Ink 可用
- **WHEN** 单字使用的中文 Windows Ink 识别器可用
- **THEN** 多字也使用同一识别器
- **AND** 不因多字模式切换到另一套本地识别实现

#### Scenario: Windows Ink 不可用
- **WHEN** 中文 Windows Ink 不可用或调用失败
- **THEN** 系统提示本地识别不可用
- **AND** 多字流程报告本地失败
- **AND** 保留画布供用户重写或逐字查询
