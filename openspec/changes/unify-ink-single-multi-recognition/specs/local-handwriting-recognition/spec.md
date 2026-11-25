# Spec Delta

## ADDED Requirements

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
- **AND** 多字流程进入回退或错误处理

### Requirement: 多字本地识别复用与回退

多字识别 MUST 复用与单字相同的 Windows Ink 能力和中文识别器；Windows Ink 不可用或多字识别调用失败时，系统 SHALL 保留笔迹并回退到多字 VLM 路径。

#### Scenario: Windows Ink 可用

- **WHEN** 单字使用的中文 Windows Ink 识别器可用
- **THEN** 多字也使用同一识别器
- **AND** 不因多字模式切换到另一套本地识别实现

#### Scenario: Windows Ink 不可用

- **WHEN** 中文 Windows Ink 不可用或调用失败
- **THEN** 系统提示本地识别不可用
- **AND** 多字继续走现有 VLM 回退流程
