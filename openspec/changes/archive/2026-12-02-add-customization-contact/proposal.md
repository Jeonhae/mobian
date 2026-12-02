# Proposal

## Why

用户需要在应用内直接联系作者进行个人定制，目前 mobian 没有可见入口，只能依赖仓库文档或外部渠道。把 PomoZen 已验证的本地二维码入口带到 mobian，可以让有定制需求的用户在不离开应用的情况下扫码联系。

## What Changes

- 在主窗口内容区最上方增加一条通栏、左对齐的“点我定制”可点击链接。
- 点击链接打开模态“个人定制”弹窗，居中显示“个人定制，请扫码联系，谢谢！”和本地二维码。
- 二维码图片缺失时显示降级提示，不崩溃。
- 复用 PomoZen 的 `myQR.jpg`，复制到 `src/mobian/assets/`，随 exe 一起打包。
- README 增加功能说明和“联系与定制”章节，并说明只显示本地二维码、不上传任何数据。
- 不改变查询、手写识别、生词本、设置、应用图标或构建参数。

## Capabilities

### New Capabilities

- `customization-contact`: 应用内个人定制联系入口的展示、点击行为、二维码弹窗和资源缺失降级。

### Modified Capabilities

<!-- 无；本次不改变现有规格的行为要求。 -->

## Impact

- `src/mobian/ui/main_window.py`: 增加顶部链接、弹窗打开逻辑和顶部布局。
- `src/mobian/ui/customization.py`: 新增二维码弹窗。
- `src/mobian/assets/myQR.jpg`: 新增本地二维码资源。
- `tests/ui/test_customization.py`: 新增入口、弹窗和资源测试。
- `tests/ui/test_main_window.py`: 调整左栏布局测试，以适应顶部通栏。
- `README.md`: 增加功能说明和“联系与定制”章节。
- `scripts/build.ps1`: 不修改；现有 assets 收集规则会包含二维码。
