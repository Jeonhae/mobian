# mobian

Windows 单机生僻字查询工具：数位板手写 → Windows Ink 本地识别（可选）→ OpenAI 兼容视觉模型兜底 → TSV 生词本。

## 安装与运行

```powershell
uv sync --extra dev
uv run python -m mobian
```

## 配置

在“设置”中填写：
- Base URL，例如 `https://api.example.com/v1`
- 模型名
- API Key（只保存在 Windows 凭据管理器）
- 生词本路径（默认在系统“文档/mobian/生词本.tsv”）

## 手写识别

单字查询优先使用 Windows 内置手写识别。需要 Windows 10/11，并在“设置 → 时间和语言 → 语言”中安装中文手写语言包。

- 本地候选先显示；本地只有唯一候选时直接采用，不调用模型。
- 本地有多个候选或没有候选时，模型在后台补充；候选按钮标注“本地识别”或“模型识别”。
- 自动补充最多 15 秒；超时保留已显示的本地候选，并在状态栏提示。
- 补充期间可直接点本地候选，选择即取消模型补充，后续结果不会覆盖你的选择。
- 点“取消模型补充”可提前停止补充，候选保留、查询按钮恢复。
- 想补充模型候选或让模型再试一次时，点“模型再找找”；这是 60 秒的手动补找，结果会与现有候选合并。
- 本地识别不可用或失败时，自动回退到模型，并在状态栏提示；本地有候选但模型失败时保留本地候选。
- 多字模式不变，仍由模型按切分结果识别。

### 单字

1. 用数位板在画布上写一个字。
2. 点“查询”，先显示 Windows Ink 本地候选；模型在后台自动补充（最多 15 秒，超时保留本地候选）。
3. 补充期间可直接点选本地候选，选择会取消补充；都不对时可选择“手动输入”，输入一个字后点“查释义”，或点“模型再找找”（60 秒）让模型补充识别。
4. 查看结果：按“本地生词本 → 权威字库 → 模型解释”的优先级标注来源并显示释义（见“权威字库与释义来源”）。
5. 确认后点“保存全部成功项”。

### 多字

多字模式保持不变：切到“多字”，一次写出多个字，点一次“查询”后按切分结果分别显示各字。

## 权威字库与释义来源

查询单个字时，结果按以下优先级产生：

1. **本地生词本**（`来源：本地生词本`）：命中已保存的完整记录时直接返回，不调用模型。
2. **权威字库 + 模型解释**（`来源：权威字库 + 模型解释`）：字库命中的读音、笔画和英文定义作为权威事实；模型只在此基础上整理中文释义，与字库冲突的读音会被丢弃。
3. **权威字库（未采用模型解释）**（`来源：权威字库（未采用模型解释）`）：模型不可用、返回无效内容，或模型读音完全与字库冲突时，仍显示字库的英文原文定义，不伪造中文释义。
4. **模型解释（未校验）**（`来源：模型解释（未校验）`）：字库未收录该字时回退到模型解释，结果未经字库校验。

字库定义来自 Unicode Unihan 的 `kDefinition` 字段，原文为英文；中文字义表达由模型整理，不保证是权威中文原文。模型读音与字库不一致时，采用字库读音并在状态栏提示。

### 数据来源与更新

内置权威字库来自 Unicode Unihan Database（当前版本 Unicode 18.0.0，许可证 Unicode License V3），详细字段与许可证见 `src/mobian/data/README.md`；完整许可证文本见 `src/mobian/data/LICENSE-Unicode.txt`。运行时通过 `importlib.resources` 读取打包的 `unihan.json.gz`，无需联网。

重新生成数据：

```powershell
curl.exe -L --fail -o Unihan.zip "https://www.unicode.org/Public/18.0.0/ucd/Unihan.zip"
uv run --no-sync python scripts/build_unihan_data.py `
  --input Unihan.zip `
  --output src/mobian/data/unihan.json.gz `
  --source-version "18.0.0" `
  --source-url "https://www.unicode.org/Public/18.0.0/ucd/Unihan.zip"
```

升级 Unicode 版本时，请同步更新 `src/mobian/data/README.md` 中的版本、URL 和生成命令。

## 生词本列

字、拼音、同音字、现代义项、文言语境例句、异体通假、专名读音、更新时间。

## 打包

在安装中文手写语言包的 Windows 上构建：

```powershell
powershell -ExecutionPolicy Bypass -File scripts/build.ps1
```

脚本会收集 WinRT 投影模块。构建后请运行 `dist/mobian/mobian.exe`，完成一次本地识别查询以确认打包正常。
