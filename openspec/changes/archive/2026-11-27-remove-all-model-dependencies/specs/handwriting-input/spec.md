# Spec Delta

## REMOVED Requirements

### Requirement: 空画布校验
**Reason**: 空画布不再涉及模型请求，改为纯本地查询校验。
**Migration**: 使用“空画布本地校验”。

### Requirement: 提交图片紧贴墨迹裁剪
**Reason**: 不再向视觉模型提交图片；本地识别使用笔画序列。
**Migration**: 删除模型图片准备；多字 source PNG 仍按本地切分生成。

### Requirement: 提交图片尺寸归一化
**Reason**: 不再需要为模型缩放入口图片。
**Migration**: 删除模型图片归一化。

### Requirement: 多字提交保留可回溯源图
**Reason**: source PNG 不再用于模型 hint。
**Migration**: 使用“多字源图保留”；保留 source PNG 供本地重查和失败提示。

### Requirement: 多字内容区域切分
**Reason**: 切分后的图片不再送入 VLM；只用于本地 source PNG。
**Migration**: 使用“多字内容区域切分（本地）”。

## ADDED Requirements

### Requirement: 空画布本地校验

系统 SHALL 在提交前检查画布内容；画布为空时不得发起本地查询或任何网络请求。

#### Scenario: 空画布提交
- **WHEN** 画布为空时用户点击查询
- **THEN** 系统提示先书写
- **AND** 不发起本地识别或网络请求

### Requirement: 多字源图保留

多字字组 SHALL 保留各自裁剪的 source PNG，供本地失败提示和按字重查使用；source PNG MUST NOT 改变字组顺序。

#### Scenario: 按字重查源图
- **WHEN** 用户对多字结果中的某个字执行按字重查
- **THEN** 系统使用该字组的 source PNG 和确认字
- **AND** 不把其他字组的图片混入

### Requirement: 多字内容区域切分（本地）

多字提交时，系统 SHALL 先计算全部墨迹的整体 bounding box（含固定 padding），再在内容区域内做横向列投影和字组切分；阈值相对内容区域宽度计算，每个 source PNG 从同一内容区域裁剪并保持顺序。系统 MUST NOT 因切分结果调用模型。

#### Scenario: 宽画布小字
- **WHEN** 用户在较宽画布上把多个字集中写在中间
- **THEN** 系统先裁出整体墨迹内容区域
- **AND** 按内容区域宽度判断字间空隙

#### Scenario: 内容边界保留
- **WHEN** 墨迹靠近画布边缘
- **THEN** 内容区域保留固定 padding
- **AND** 不裁掉笔画边缘

#### Scenario: 空墨迹
- **WHEN** 画布没有有效墨迹
- **THEN** 系统保持空结果/错误行为
- **AND** 不调用模型

#### Scenario: 无法确定内容区域
- **WHEN** 墨迹边界无法可靠计算或裁剪后没有有效列范围
- **THEN** 系统报告可读错误
- **AND** 不返回错位字组
