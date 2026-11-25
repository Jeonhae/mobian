# Spec Delta

## ADDED Requirements

### Requirement: 多字笔迹分组

多字提交时，系统 SHALL 同时携带画布笔迹序列和画布尺寸，并按横向墨迹空隙把笔迹分组成有序字组；每个字组 MUST 保留该组的原始 strokes 和裁剪后的 source PNG。

#### Scenario: 横向字组

- **WHEN** 多字模式下用户横向书写多个分开的字并提交
- **THEN** 系统按横向位置从左到右生成多个字组
- **AND** 每组包含属于该字的笔迹和对应 source PNG

#### Scenario: 保留笔画顺序

- **WHEN** 一个字由多笔组成
- **THEN** 分组后该字内部笔画顺序保持不变
- **AND** 不把该字内部笔画重新排序

#### Scenario: 无法可靠分组

- **WHEN** 笔迹无法形成可用字组，或分组数量异常
- **THEN** 系统不把错误字组交给识别器
- **AND** 使用多字回退路径或报告可读错误

### Requirement: 多字提交保留可回溯源图

多字字组 SHALL 保留各自的裁剪 source PNG，供识别失败提示、重查和模型 hint 使用；source PNG MUST NOT 改变字组顺序。

#### Scenario: 单字重查源图

- **WHEN** 用户对多字结果中的某一个字执行按字重查
- **THEN** 系统使用该字组的 source PNG 和确认字
- **AND** 不把其他字组的图片混入
