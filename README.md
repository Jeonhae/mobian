# mobian

**Windows 单机生僻字查询工具**：数位板手写 → Windows Ink 本地识别 → 本地字库释义 → TSV 生词本。

完全离线运行，不需要 API Key、模型名或网络连接。

> 适合阅读古籍、碑帖、方志时随手查生僻字，也适合把手写查询结果整理成自己的生词本。

![mobian 界面](docs/assets/screenshot.png)

*界面示意：整幅手写识别后显示多字结果卡和本地候选。*

## 功能

- **整幅手写识别**：把整幅画布笔迹一次交给 Windows Ink，返回最多 3 个整体文本候选，自动查询第 1 个。
- **按可见字符路由**：跳过空白和标点后，0 个字符提示“没有可查询的文字”，1 个显示单字卡，2 个及以上显示词语卡。
- **词语卡**：用内置词语库按完整词精确查询，显示词形、拼音、释义和来源；支持“逐字查看”。
- **逐字查看**：按识别文本拆字，跳过标点和空白、按首次出现顺序去重，生成可收藏、可重试的单字卡。
- **本地字库**：内置 Unicode Unihan 与汉语拼音辞典离线快照，不联网即可查询读音、结构、笔画和释义。
- **TSV 生词本**：收藏单字卡写入本地 8 列 TSV，按字去重合并；可在结果卡中编辑，并在生词本页查看。
- **点我定制**：通过本地二维码联系作者定制。
- **完全离线**：没有云端模型、API Key、账号或遥测；字库和词语库随程序分发。

## 环境要求

| 项目 | 要求 |
|------|------|
| 操作系统 | Windows 10 / 11 |
| 手写识别 | 系统中已安装中文手写组件（Windows 语言功能 / FOD） |
| 运行源码 | Python 3.10–3.12，[uv](https://docs.astral.sh/uv/) |
| 输入设备 | 数位板 / 触控笔；鼠标也可书写 |

中文手写组件安装位置：

- **Windows 11**：设置 → 时间和语言 → 语言和区域 → 中文(简体) → 语言选项 → 手写 → 安装。
- **Windows 10**：设置 → 时间和语言 → 语言 → 中文(简体) → 选项 → 手写 → 下载。

如果列表中没有中文，先添加中文语言。Windows 10 可能需要管理员权限；Windows 11 标准用户通常可以直接安装。

mobian 不随程序分发微软语言包/功能按需（Feature on Demand，FOD）组件。安装通常通过 Windows 设置完成（多数情况下经 Windows Update 下载）；离线或企业环境可使用微软官方语言与可选功能介质。

缺少组件时，启动会显示安装引导，状态栏也保留“安装手写组件”入口。关闭引导后，在画布上写一笔并点击“查询”，候选面板会显示手动输入入口，可直接输入一个字或词。

## 快速开始

在仓库根目录执行：

```powershell
uv sync
uv run python -m mobian
```

开发环境（包含测试、lint、类型检查和打包工具）：

```powershell
uv sync --extra dev
```

## 构建独立 exe

```powershell
powershell -ExecutionPolicy Bypass -File scripts/build.ps1
```

输出位于 `dist/mobian/`，整个目录可分发，运行其中的 `mobian.exe`；目标机器不需要安装 Python。构建默认使用 PySide6 的 PyInstaller hooks，只收集实际使用的 QtCore/QtGui/QtWidgets 与必要插件，不再打包 WebEngine 和完整的 QML/3D/Designer/Multimedia 内容。默认 hooks 仍会通过 `imageformats/qpdf.dll` 和 `platforminputcontexts` 虚拟键盘插件带入 Qt6Pdf/Qt6Quick/Qml/Qt6Network 等少量模块，`opengl32sw` 与 Qt 翻译也会保留；第二层裁剪留作后续。也不包含未使用的 numpy；onedir 产物约 143 MB（原约 742 MB）。构建脚本会收集 `src/mobian/data` 下的离线字库、许可证文件和 WinRT 投影模块。

## 使用说明

### 书写与查询

1. 用数位板、触控笔或鼠标在画布上写一个字或一个词。
2. 点击“查询”。候选面板先显示“识别中…”，随后显示最多 3 个整体文本候选。
3. 系统自动查询第 1 个候选；点击其他候选或提交手动输入会切换到新的查询。
4. 结果按“本地生词本 → 本地字库 → 未收录”的优先级显示。

### 按可见字符路由

可见字符数会跳过空白和标点，但保留重复字：

| 书写内容 | 可见字符 | 结果 |
|----------|----------|------|
| `四` | 四 | 单字卡 |
| `四，` | 四 | 单字卡（逗号被跳过） |
| `四川，` | 四川 | 词语卡 |
| `哈哈` | 哈哈 | 词语卡（重复字保留） |

只有标点或空白时提示“没有可查询的文字”，不发起单字或词语查询。

### 候选与失败处理

- 1 个字有多个候选时，只在状态栏提示“本地识别有多个候选，已采用第一个……”，结果卡上不重复显示。
- 识别失败时，候选面板显示 FAILED 占位，状态栏同步提示，不弹模态框；画布笔迹保留，可重写或重新查询。
- 没有候选时保留整体手动输入，用户可以直接输入一个字或词。

### 结果卡

- **本地生词本命中**：显示已保存的 8 列 TSV 字段，本地生词本卡片保留行编辑能力。
- **本地字库命中**：显示字、拼音、字库释义、结构、笔画、来源/版本等只读事实，不提供识别字修正入口。
- **本地字库未收录**：显示“本地字库未收录”，保留候选面板的手动输入和重试。
- **词语卡**：显示词语、状态、拼音、释义和来源；词语卡本身不收藏，也不写入生词本。
- **逐字查看**：词语卡展开后生成单字卡；单字卡可收藏、写入 TSV，失败卡可重试。

### 收藏与生词本

- 每张成功单字卡右上角显示 `☆`（未收藏）或 `★`（已收藏）。
- 点击 `☆` 保存当前卡片内容；点击 `★` 经确认后从生词本删除该字。
- 生词本按「字」去重合并，同一字再次收藏会更新原行，不新增重复行。
- 默认路径为系统“文档/mobian/生词本.tsv”，可在设置页修改。

生词本为 UTF-8、带表头的 8 列 TSV：

```text
字	拼音	同音字	现代义项	文言语境例句	异体通假	专名读音	更新时间
```

## 工作原理

```text
笔迹序列 (x, y, pressure)
        |
        v
Windows Ink 本地识别  --->  整体文本候选（最多 3 个）
        |
        v
可见字符数（跳过空白与标点）
   |             |              |
   0             1              2+
   |             |              |
提示无文字   本地生词本/字库    本地词语库
                 |              |
                 v              v
              单字卡         词语卡 + 逐字查看
                 \             /
                  \           /
                   v         v
                 收藏  ->  TSV 生词本
```

主要模块：

```text
src/mobian/
  ui/          PySide6 界面：画布、候选面板、结果卡、生词本、设置
  services/    查询路由、生词本、设置
  infra/       Windows Ink、TSV 读写、字库读取、图片渲染
  core/        文本、数据模型、错误类型
  data/        离线字库快照与第三方许可证
tests/         pytest + pytest-qt 测试
scripts/       数据生成与 PyInstaller 构建脚本
```

## 数据来源与许可证

内置三套离线快照，随程序分发，运行时不会联网：

| 数据 | 内容 | 版本 | 许可证 |
|------|------|------|--------|
| [Unicode Unihan](https://www.unicode.org/Public/18.0.0/ucd/Unihan.zip) | 读音、总笔画、结构、英文释义（44,355 条） | 18.0.0 | Unicode License V3 |
| [汉语拼音辞典](https://github.com/mapull/chinese-dictionary) 单字 | 中文单字释义（16,221 条） | 2021 | MIT |
| 汉语拼音辞典词语 | 词语与成语的拼音、释义（304,130 条） | 2021 | MIT |

- 许可证全文：`src/mobian/data/LICENSE-Unicode.txt`、`src/mobian/data/LICENSE-chinese-dictionary.txt`
- 字段、覆盖率、生成命令与再生成说明：`src/mobian/data/README.md`

词语查询按去掉标点与空白后的完整词精确匹配，不做自动分词、拆词或模糊匹配。

## 开发

首次运行前先安装开发依赖：

```powershell
uv sync --extra dev
```

然后运行测试与检查：

```powershell
uv run pytest
uv run ruff check .
uv run mypy src
```

测试使用 `pytest` + `pytest-qt`；UI 测试通过 `QT_QPA_PLATFORM=offscreen` 运行，不需要真实显示器。

## 已知限制

- 仅支持 Windows；依赖 Windows Ink 与中文手写组件；应用不安装或分发微软 FOD。
- 词语查询为精确匹配，不做分词、拼音或模糊搜索。
- 生词本保存在本地 TSV，不提供云同步或多设备合并。
- 画布最小高度为 400 px；窗口缩小或候选面板展开时，画布外的旧笔迹可能暂时不可见，但查询始终使用完整笔迹。
- 项目处于早期开发阶段（v0.1.0），界面和行为仍可能调整。

## 联系与定制

<p align="center">
  <img src="src/mobian/assets/myQR.jpg" alt="个人定制二维码" width="240">
</p>

<p align="center">个人定制，请扫码联系，谢谢！</p>

「点我定制」只显示本地二维码图片，不会自动发送任何数据。

## 许可证

本项目代码采用 [MIT License](LICENSE)。

内置字库数据遵循各自的许可证，见上表及 `src/mobian/data/` 下的许可证文本。

## 致谢

- [Unicode Unihan Database](https://www.unicode.org/Public/18.0.0/ucd/Unihan.zip)
- [mapull/chinese-dictionary](https://github.com/mapull/chinese-dictionary)
- [PySide6 / Qt](https://doc.qt.io/qtforpython/)
- [pywinrt](https://github.com/pywinrt/pywinrt)
