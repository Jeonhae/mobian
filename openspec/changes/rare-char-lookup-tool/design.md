# Design

## Context

- 全新仓库，目前只有 OpenSpec 与 opencode 配置，没有应用代码。
- 目标运行环境为 Windows 10/11 单机桌面；本机已有 Python 3.10.11、Python 3.14.2 与 `uv`。
- 用户已确认：桌面 GUI、任意 OpenAI 兼容端点、单字与多字都支持、TSV 固定列并按字去重合并。
- 需求见 `proposal.md` 与 `specs/`；本文件只记录实现方式与取舍。

## Goals / Non-Goals

**Goals:**
- 数位板书写体验流畅，笔迹可直接作为图像提交给视觉模型。
- 模型接入与业务逻辑解耦，便于替换端点和做自动化测试。
- 模型输出经过严格校验，失败可读、可重试、不污染生词本。
- 生词本写入安全（原子写入、按字合并、字段转义）。
- 能打包为单个可分发目录，在无 Python 环境的 Windows 机器上运行。

**Non-Goals:**
- 不实现离线 OCR 或本地视觉模型推理。
- 不做跨平台打包、云同步、多用户协作。
- 不训练或微调字形识别模型。
- 本期不做生词本复习算法（仅记录与查看）。

## Decisions

### 1. 技术栈：Python 3.10 + PySide6

- 选 PySide6（Qt for Python）：原生支持 `QTabletEvent` 压感/倾斜事件，`QPainter` 适合手写轨迹渲染与导出 PNG，桌面打包成熟。
- 备选：Electron（体积大、数位板压感需额外处理）、Tauri（引入 Rust 工具链）、WPF（Windows 原生但与 Python 生态割裂）。
- 使用 `uv` 创建 Python 3.10 虚拟环境，避免 PySide6 对 3.14 的 wheel 支持不确定性；依赖锁定在 `pyproject.toml` + `uv.lock`。

### 2. 分层结构

```
src/mobian/
  app.py            # 入口、主窗口装配
  ui/               # PySide6 视图：画布、结果面板、设置、生词本
  core/             # 数据模型与业务规则：RareCharEntry、结果校验、去重
  services/         # 用例：lookup_service、notebook_service、settings_service
  infra/            # llm_client、tsv_repository、config_store、image_renderer
```

- UI 只负责交互与展示；`core` 为纯 Python，便于无 GUI 单元测试；`infra` 承担网络与文件 IO，可替换实现。

### 3. 手写捕获与多字切分

- 画布记录矢量笔画（点序列 + 压感），实时绘制；提交时按固定内边距渲染为白底黑字 PNG（data URL 提交）。
- 多字模式用 Pillow + NumPy 做列投影切分：统计笔画像素的列占用，按连续空白列切出字符框；空白过窄时按固定宽度兜底。切分在后台线程完成。
- 备选：直接让模型返回多字结果。这里选择本地切分，保证每个字独立请求、独立校验、独立记录，符合 `character-lookup` 的逐字语义。
- 切分结果按书写顺序（从左到右）提交；单字模式不切分。

### 4. 调用 OpenAI 兼容视觉模型

- 使用 `httpx` 同步客户端，在 `QThreadPool` 工作线程中调用，避免阻塞 UI；默认超时 60 秒。
- 请求 `POST {base_url}/chat/completions`，消息包含文本提示词与 `image_url`（`data:image/png;base64,...`）。
- `base_url` 规范化：去掉末尾 `/`；若用户粘贴的是完整 `.../chat/completions`，原样使用；否则自动补 `/chat/completions`。
- 提示词要求模型只输出约定 JSON（字段：字、拼音、同音字、现代义项、文言例句、异体通假、专名读音），解析时先做容错提取（代码围栏/前后缀文本），再用 `core` 校验必需字段。不依赖所有端点都支持 `response_format`。
- 错误映射：401/403 → 密钥无效；404 → 模型或路径不存在；429 → 配额/限流；超时 → 超时；其它非 2xx → 原始状态与摘要。错误信息中剔除密钥。

### 5. 密钥与配置存储

- `base_url`、`model` 存入 `%APPDATA%/mobian/config.json`。
- API Key 用 `keyring` 保存到 Windows 凭据管理器，不写入 config.json；界面默认掩码，日志与异常信息统一脱敏。
- 备选：DPAPI 加密后存配置文件（需 pywin32），或明文存储（不可接受）。

### 6. 生词本存储

- 固定列顺序：字、拼音、同音字、现代义项、文言语境例句、异体通假、专名读音、更新时间。
- 使用 Python `csv` 模块，`delimiter="\t"`、`QUOTE_MINIMAL`；写入前把字段中的 `\t`、`\r`、`\n` 替换为空格，保证列可解析。
- 读取兼容 `utf-8-sig`，写入使用 `utf-8-sig`（带 BOM，便于 Excel 直接打开中文）；两处都显式指定编码。
- 去重：读取现有行到 `OrderedDict[str, Row]`，按字更新或追加，再写临时文件并 `os.replace` 原子替换；表头不一致时拒绝写入。

### 7. 结果确认与写入流程

- 查询成功后进入可编辑结果面板（识别字、各字段），用户确认后调用 `notebook_service.save()`；取消则不改文件。
- 查询失败时保留画布内容与已填写配置，展示错误并提供重试。

### 8. 测试与打包

- `pytest` 覆盖：JSON 提取与校验、TSV 去重/转义/表头校验、base URL 规范化、错误映射、多字切分。
- `pytest-qt` 覆盖画布提交与模式切换的交互；网络层用 mock，不发真实请求。
- 打包用 PyInstaller `--onedir`，附带 Qt 插件；本期只产出 Windows 构建脚本，不做安装器。

## Risks / Trade-offs

- [PySide6 与 Python 版本不匹配] → 固定 Python 3.10 + `uv` 锁版本。
- [多字连笔导致切分失败] → 列投影阈值可调，切分结果在提交前预览；无法切分时提示用户改用单字模式。
- [各兼容端点 JSON 遵从度不一] → 容错提取 + 严格校验 + 用户可编辑，不把残缺数据写入。
- [视觉模型识别错字] → 结果面板展示识别字并允许修改，确认后才入生词本。
- [API Key 泄露] → 凭据管理器 + 掩码 + 日志脱敏。
- [TSV 被 Excel 改写编码/引号] → 固定列与严格表头校验；写入用原子替换避免半写文件。
- [后台线程与 UI 生命周期] → 查询任务持有取消标志，窗口关闭时等待/取消任务。

## Migration Plan

- 全新项目，无数据迁移。
- 开发环境：`uv sync` 后在源码目录运行；发布用 PyInstaller 生成目录包。
- 回滚：删除生成目录即可，不影响用户生词本与配置（两者独立存放）。

## Open Questions

- 默认模型名是否需要在设置里提供推荐值（如常见 qwen-vl 型号）？可在实现阶段以占位文本处理，不影响规格与任务拆分。
