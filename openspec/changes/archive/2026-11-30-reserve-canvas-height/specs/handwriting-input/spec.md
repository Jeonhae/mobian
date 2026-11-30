# Spec Delta

## ADDED Requirements

### Requirement: 稳定书写区域

系统 SHALL 为手写画布保留固定高度约 400 px，并设置主窗口最小高度约 760 px；候选面板展开、收起或内容变化时，画布高度 MUST NOT 改变。

#### Scenario: 候选面板展开
- **WHEN** 候选面板从空闲占位扩展为多组候选
- **THEN** 画布高度保持不变
- **AND** 候选面板在剩余空间内显示，超过上限时内部滚动

#### Scenario: 窗口最小高度
- **WHEN** 用户缩小主窗口
- **THEN** 窗口不会低于约 760 px
- **AND** 画布保持约 400 px 高度

#### Scenario: 旧笔迹
- **WHEN** 画布已有笔迹，候选面板随后展开
- **THEN** 画布不缩小
- **AND** 已有笔迹仍在可见书写区域内
