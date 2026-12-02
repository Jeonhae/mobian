# app-icon Specification

## Purpose
为桌面程序提供统一的窗口、任务栏和可执行文件图标，所有尺寸使用简化的深蓝金色笔尖图形，保证不同 DPI 下应用身份一致。

## Requirements

### Requirement: 可执行文件图标

构建出的可执行文件 SHALL 携带多尺寸应用图标，使 Explorer、固定快捷方式和文件属性使用应用图标。

#### Scenario: Explorer 显示 exe 图标
- **WHEN** 用户在 Explorer 中查看 `mobian.exe`
- **THEN** 文件显示应用图标
- **AND** 不显示 PyInstaller 的默认图标

#### Scenario: 固定到任务栏
- **WHEN** 用户从运行中的应用的任务栏按钮固定到任务栏
- **THEN** 固定项显示应用图标
- **AND** 启动后仍使用同一应用身份

### Requirement: 稳定的任务栏身份

在 Windows 上运行的应用 SHALL 使用稳定的应用身份进行任务栏分组、固定和重启，不得因从源码或打包方式启动而显示为 Python 进程。

#### Scenario: 从源码启动
- **WHEN** 用户通过 `python -m mobian` 启动应用
- **THEN** 任务栏按应用身份分组并使用应用图标

#### Scenario: 从 exe 启动
- **WHEN** 用户启动打包后的 `mobian.exe`
- **THEN** 任务栏使用与固定项一致的应用身份和图标

### Requirement: 图标资产随程序分发

图标资产 SHALL 随程序一起分发，并在任意工作目录、打包环境或离线环境下加载；系统 MUST NOT 依赖桌面上的原始图片或网络资源。

#### Scenario: 从其他目录启动
- **WHEN** 用户从非仓库目录启动打包后的程序
- **THEN** 标题栏和任务栏仍能加载应用图标

#### Scenario: 离线环境
- **WHEN** 设备没有网络连接
- **THEN** 应用图标仍正常显示
- **AND** 不发起任何图标下载请求

#### Scenario: 缺失某一尺寸
- **WHEN** 某一尺寸的图标资源不可用
- **THEN** 系统使用最接近的可用尺寸
- **AND** 不显示空图标或崩溃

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
