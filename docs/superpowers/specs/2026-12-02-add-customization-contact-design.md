# Add Customization Contact Design

**Date:** 2026-12-02

**Status:** Proposed

**OpenSpec change:** `openspec/changes/add-customization-contact/`

## Context

mobian 的主窗口目前是单个水平分栏：

```text
+------------------------------------------------------+
| canvas                         | 查询结果 / 生词本    |
| [查询] [清空] [设置]           |                      |
| 识别候选                       |                      |
+------------------------------------------------------+
| 状态栏                                                |
+------------------------------------------------------+
```

没有顶部工具栏或联系方式入口。PomoZen 已经使用“顶部富文本链接 + 模态二维码弹窗”的方式提供个人定制入口，交互简单、完全离线，适合直接复用。

本次只增加联系入口，不改变查询、手写识别、生词本、设置、应用图标或构建参数。`scripts/build.ps1` 会收集整个 `src/mobian/assets/`，所以二维码放进该目录即可随 exe 分发。

## Goals / Non-Goals

**Goals:**

- 在主窗口内容区最上方提供通栏、左对齐的“点我定制”入口。
- 点击后打开与 PomoZen 一致的模态二维码弹窗，且不干扰当前查询状态。
- 二维码从本地资源加载，资源缺失时显示降级提示，不崩溃。
- README 增加功能说明和“联系与定制”章节。
- 保持现有窗口布局、查询行为和打包方式可验证。

**Non-Goals:**

- 不实现在线客服、表单提交、网络请求或数据上传。
- 不改变查询、手写识别、生词本、设置、图标或构建参数。
- 不自定义 Windows 标题栏。
- 不增加键盘激活；入口只支持鼠标点击，与 PomoZen 一致。

## Decisions

### 1. 顶部通栏使用外层垂直布局

主窗口的 central widget 改为 `QVBoxLayout`：

```text
central
  +-- header QHBoxLayout
  |     +-- customizationLink QLabel
  |     +-- stretch
  +-- content QHBoxLayout
        +-- left panel
        +-- tabs
```

- 顶部行横跨左右两栏，链接左对齐。
- 保留现有左栏内部结构：画布、按钮行、候选面板不变。
- 现有 `test_left_layout_has_no_trailing_stretch` 改为通过 `window.canvas.parentWidget()` 定位左栏，因为 central layout 的第一项从“左栏 widget”变成“顶部布局项”。
- 备选：把链接放在左侧画布上方；会看起来只属于左栏，不符合已确认的“画面上方”。自定义标题栏则引入平台差异，不采用。

### 2. 入口使用富文本 QLabel

- 使用 `QLabel` 富文本链接，objectName 为 `customizationLink`。
- 设置 `TextFormat.RichText` 和 `LinksAccessibleByMouse`，文字为 `点我定制`，颜色 `#e05a4f`，字号 13px，无下划线。
- 鼠标指针为手型，`linkActivated` 连接 `MainWindow._show_customization_dialog`。
- 只启用鼠标交互，不增加键盘焦点或 Enter 激活。
- 备选：`QPushButton` 做成扁平链接；可访问性更好，但外观偏离 PomoZen，且用户已确认鼠标点击即可。

### 3. 独立的 CustomizationDialog

新增 `src/mobian/ui/customization.py`：

```text
CustomizationDialog(QDialog)
  title: 个人定制
  message_label: 个人定制，请扫码联系，谢谢！
  qr_label: 本地二维码 / 二维码图片缺失
```

- 模态弹窗，主窗口调用 `CustomizationDialog(self).exec()`。
- 提示文字居中、自动换行。
- 二维码按宽高比平滑缩放，最大 300×300，居中。
- 图片缺失或无法读取时，`qr_label` 显示 `二维码图片缺失`，弹窗仍可关闭。
- 不使用网络请求，不读取 PomoZen 目录或桌面路径。
- 备选：把弹窗逻辑写在 `main_window.py`；会让主窗口继续膨胀，且不利于单独测试资源缺失，不采用。

### 4. 二维码放入现有 assets 目录

```text
src/mobian/assets/
  icon-16.png
  ...
  icon-256.png
  mobian.ico
  myQR.jpg          <- 新增
```

- 从 `D:\myCode\pomozen\src\pomozen\ui\resources\images\myQR.jpg` 复制。
- 通过现有 `assets_dir()` 定位，模块级 `QR_PATH` 指向 `assets_dir() / "myQR.jpg"`，便于测试替换为缺失路径。
- `build.ps1` 已用 `--add-data` 收集整个 assets 目录，不需要修改构建参数。
- 备选：新建 `ui/resources/images/`；当前打包规则没有显式收集该路径，会增加配置复杂度，不采用。

### 5. 测试覆盖入口、弹窗和布局

新增 `tests/ui/test_customization.py`，覆盖：

- `myQR.jpg` 存在且可被 Qt 读取。
- 弹窗标题、提示文字、文字和二维码居中。
- 二维码保持宽高比，宽高不超过 300。
- 图片缺失时显示 `二维码图片缺失`，不抛异常。
- 主窗口链接文字为 `点我定制`。
- 链接位置在画布和结果页签上方。
- 点击链接会打开弹窗。
- 打开弹窗前后，当前页签和查询状态不变。

现有 `test_left_layout_has_no_trailing_stretch` 只调整左栏定位方式，不断言新的顶部行。

### 6. README

- 功能列表增加：`点我定制：通过本地二维码联系作者定制`。
- 新增 `联系与定制` 章节，展示 `src/mobian/assets/myQR.jpg`，宽度约 240。
- 说明只显示本地二维码，不上传任何数据。
- 不新增独立的隐私章节；隐私说明放在联系章节内。

## Data Flow

```text
用户点击 “点我定制”
        |
        v
MainWindow._show_customization_dialog()
        |
        v
CustomizationDialog(self).exec()
        |
        +-- 加载 assets/myQR.jpg
        |       |
        |       +-- 成功 -> 缩放并显示二维码
        |       +-- 失败 -> 显示“二维码图片缺失”
        |
        v
关闭弹窗，返回主窗口
```

打开和关闭弹窗不改变画布、候选、结果页签或查询 worker。

## Error Handling

| 情况 | 行为 |
|------|------|
| 二维码文件不存在 | 显示 `二维码图片缺失`，弹窗可关闭 |
| 二维码文件损坏/无法解码 | 显示 `二维码图片缺失`，不抛异常 |
| 主窗口已打开弹窗 | 模态阻止重复操作，关闭后恢复 |
| 弹窗打开期间有后台查询 worker | 不取消、不等待、不修改 worker 状态 |

## Risks / Trade-offs

- **顶部行占用约 20–30 px 垂直空间** → 单行薄布局，不增加额外容器边距；回归 760 px 窗口高度下画布最小高度测试。
- **红色链接在暗色主题下对比度不足** → 使用 PomoZen 已验证的 `#e05a4f`，实现后在真实界面和截图中确认可读性。
- **二维码在高 DPI 下可能略软** → 使用 570×571 原图、平滑缩放和 300 px 上限；手动确认扫码质量。
- **新增 assets 文件影响现有资产测试** → 现有测试只枚举 `icon-*.png` 和 `mobian.ico`；二维码由新测试单独校验。
- **布局结构调整破坏现有测试** → 只调整左栏定位方式，不改变左栏内部结构或行为断言。
- **鼠标-only 入口不利于键盘用户** → 已确认与 PomoZen 保持一致；未来如需可访问性，再单独设计。

## Migration Plan

1. 复制二维码资源并实现 `CustomizationDialog`，先让弹窗测试通过。
2. 增加主窗口顶部行和链接，调整左栏布局测试，让入口测试通过。
3. 更新 README。
4. 运行全量 pytest/ruff/mypy/diff-check 和 `openspec validate --all --strict`。
5. 重建 exe，确认 `dist/mobian/_internal/mobian/assets/myQR.jpg` 存在，手动检查入口和二维码。
6. 回滚：移除链接、弹窗、二维码资源和 README 变更；无数据或配置迁移。

## Open Questions

无。位置、样式、交互、资源来源、README 范围和验收方式均已确认。
