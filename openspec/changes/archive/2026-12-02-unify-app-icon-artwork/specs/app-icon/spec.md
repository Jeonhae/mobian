# Spec Delta

## REMOVED Requirements

### Requirement: 多尺寸窗口图标
**Reason**: 16–40 px 简化、48 px 及以上原始徽章的混合策略，在 150%/200% 缩放下会让标题栏使用简化图、任务栏使用原始徽章，应用身份不一致。
**Migration**: 所有尺寸改用统一的简化笔尖标记；标题栏、任务栏、Alt+Tab、Explorer 和固定快捷方式使用同一图形。

## ADDED Requirements

### Requirement: 统一简化窗口图标

应用 SHALL 在标题栏、任务栏、Alt+Tab、Explorer 和固定快捷方式使用同一简化图标：深蓝圆底、金色圆环、金色笔尖。所有尺寸 SHALL 使用该图形，MUST NOT 因尺寸变大切换到原始徽章。

#### Scenario: 常规缩放
- **WHEN** 应用在 100% 或 150% 系统缩放下显示
- **THEN** 标题栏和任务栏显示同一简化图形
- **AND** 不显示 Python 或 PyInstaller 的默认图标

#### Scenario: 高 DPI
- **WHEN** 应用在 200% 或 300% 系统缩放下显示
- **THEN** 标题栏、任务栏和 Alt+Tab 仍显示同一简化图形
- **AND** 不因尺寸变大切换到原始徽章

#### Scenario: 大尺寸
- **WHEN** Explorer、文件属性或固定快捷方式请求 128 或 256 px 图标
- **THEN** 仍使用简化图形
- **AND** 不使用原始徽章
