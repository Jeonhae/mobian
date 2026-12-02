# Design

## Context

mobian 的主窗口目前是单个水平分栏：左侧为画布、操作按钮和识别候选，右侧为“查询结果 / 生词本”页签；没有顶部工具栏或联系方式入口。PomoZen 已经把同一套个人定制二维码交互做成顶部富文本链接加模态弹窗，行为简单且可在无网络环境使用。

本次只增加联系入口，不改变查询、手写识别、生词本或设置逻辑。现有 `scripts/build.ps1` 会把整个 `src/mobian/assets/` 目录作为数据收集，因此二维码放进该目录即可随 exe 分发。

## Goals / Non-Goals

**Goals:**

- 在主窗口内容区顶部提供通栏、左对齐的“点我定制”入口。
- 点击后打开与 PomoZen 一致的模态二维码弹窗，且不干扰当前查询状态。
- 二维码从本地资源加载，资源缺失时降级，不崩溃。
- 保持现有窗口布局测试和最小高度行为可验证。

**Non-Goals:**

- 不实现在线客服、表单提交、网络请求或数据上传。
- 不改变查询、手写识别、生词本、设置、图标或构建参数。
- 不自定义 Windows 标题栏。

## Decisions

### 顶部通栏使用外层垂直布局

在 `MainWindow` 的 central widget 中使用 `QVBoxLayout`：第一行是顶部 `QHBoxLayout`，包含“点我定制”链接和右侧 stretch；第二行保留现有左右分栏。这样链接横跨左右两栏并位于画布和结果页签上方。

替代方案是放在左侧画布上方，但链接会看起来只属于左栏，不符合“画面上方”的确认结果；自定义标题栏则会引入平台差异和额外维护成本。

### 使用富文本 QLabel 作为入口

入口使用 `QLabel` 富文本链接，objectName 为 `customizationLink`，文字为“点我定制”，内联颜色 `#e05a4f`，字号 13px，鼠标指针为手型。`linkActivated` 连接到主窗口的弹窗方法。

替代方案是 `QPushButton`，但参考程序使用文字链接，且链接更轻量，不会与现有“查询 / 清空 / 设置”按钮混淆。

### 独立的 CustomizationDialog

新增 `src/mobian/ui/customization.py`，其中 `CustomizationDialog` 是模态 `QDialog`：

- 标题为“个人定制”。
- 提示文字为“个人定制，请扫码联系，谢谢！”，居中、自动换行。
- 二维码从本地资源加载，按宽高比平滑缩放到最大 300×300，并居中显示。
- 图片缺失或无法读取时，二维码区域显示“二维码图片缺失”，弹窗仍可关闭。

主窗口只调用 `CustomizationDialog(self).exec()`，不取消 worker、不切换页签、不修改查询状态。

替代方案是把弹窗逻辑直接写在 `main_window.py`，但独立模块更便于测试图片缺失和尺寸约束，也避免主窗口继续膨胀。

### 二维码放入现有 assets 目录

二维码复制为 `src/mobian/assets/myQR.jpg`，通过现有 `assets_dir()` 定位。`build.ps1` 已用 `--add-data` 收集整个 assets 目录，不需要修改构建脚本。

替代方案是新建 `ui/resources/images/`，但当前打包规则没有显式收集该路径，会增加打包配置和测试复杂度。

### 测试覆盖入口、弹窗和布局

新增 `tests/ui/test_customization.py`，覆盖：

- 二维码资源存在且可被 Qt 读取。
- 弹窗文字、居中、二维码尺寸上限。
- 图片缺失时显示“二维码图片缺失”。
- 主窗口链接文字、位置在画布和页签上方、点击打开弹窗。

现有 `test_left_layout_has_no_trailing_stretch` 改为从 `window.canvas.parentWidget()` 获取左栏，因为 central layout 的第一项从“左栏 widget”变成“顶部布局项”。

## Risks / Trade-offs

- **顶部行占用约 20–30 px 垂直空间** → 使用单行薄布局，不增加额外容器边距；保持画布最小高度 400 px，并在 760 px 窗口高度下回归现有测试。
- **红色链接在暗色主题下对比度不足** → 使用 PomoZen 已验证的 `#e05a4f`，实现后在实际界面和测试截图中确认可读性。
- **二维码在高 DPI 下可能略软** → 使用 570×571 原图、平滑缩放和 300 px 上限；与 PomoZen 行为一致，扫码质量在手动检查中确认。
- **新增 assets 文件可能影响资产测试** → 现有测试只枚举 `icon-*.png` 和 `mobian.ico`，不会把 `myQR.jpg` 当作图标；新增测试单独校验二维码。
- **布局结构调整可能破坏现有测试** → 只调整左栏定位方式，不改变左栏内部结构或行为断言。

## Migration Plan

无需数据或配置迁移。发布后旧版本用户升级即获得入口；如需回滚，移除顶部链接、弹窗模块和二维码资源，并还原 README 即可。打包验证需确认 `dist/mobian/_internal/mobian/assets/myQR.jpg` 存在。
