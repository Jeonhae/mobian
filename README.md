# mobian

Windows 单机生僻字查询工具：数位板手写 → Windows Ink 本地识别 → 本地字库释义 → TSV 生词本。程序完全本地运行，不需要 API Key、模型名或网络连接。

## 安装与运行

```powershell
uv sync --extra dev
uv run python -m mobian
```

## 配置

设置页只保留生词本路径（默认在系统“文档/mobian/生词本.tsv”），没有 Base URL、模型名、API Key 或连接测试。旧版本留下的模型配置不会影响启动。

首次启动时，如果检测到旧版 `config.json` 中的 `base_url`/`model` 字段，或 Windows 凭据管理器中的 `mobian`/`api-key@mobian` 旧凭据，程序会询问是否删除。确认后：

- 只从 `config.json` 删除 `base_url`/`model`，保留生词本路径和其他未知字段，并原子写回。
- 只删除用户名为 `api-key` 的旧凭据；不读取、不记录 Key 值，也不动其他应用或用户的凭据。
- 取消后保留旧数据并继续启动，下次启动会再次询问。
- 清理失败只显示 warning，不阻塞启动。

## 手写识别

单字和多字查询都使用 Windows 内置手写识别，需要 Windows 10/11，并在“设置 → 时间和语言 → 语言”中安装中文手写语言包。

- 单字只展示 Windows Ink 本地候选，不调用模型；多个候选全部显示，空候选时提示手动输入。
- 多字查询先按墨迹内容外接框裁剪内容区域（四周留边距 `CONTENT_PADDING=16`），再在内容区域内按内容宽度计算切分阈值（最小间隙与最小字宽均为内容宽度的 2%），按横向位置逐字分组识别，自动采用每字首选本地候选；结果按横向位置从左到右显示，每个字保留自己在内容区域内的切分图像作为查询来源（source PNG）。
- 宽画布上小幅居中书写时，内容裁剪会把有效区域收紧到墨迹附近，切分阈值也随之按内容宽度而非整幅画布宽度计算，减少因大量留白导致的多字误判。
- 多字中某个字有多个本地候选时，自动采用第一个，并提示“可按字重查”；可用该字的“按字重查”按正确字重新查询。
- 多字本地切分或本地识别失败时，不自动回退模型，也不弹模型确认框；状态栏提示本地失败并保留画布，可重写或改用单字查询。
- 切分段数过多（切分过碎）时提示“切分过碎”，不自动继续；可重写或逐字查询。
- 重试只重查已确认的字；没有确认字时提示重新书写或手动输入。

### 单字

1. 用数位板在画布上写一个字。
2. 点“查询”，显示 Windows Ink 本地候选。
3. 点选一个本地候选；都不对时可选择“手动输入”，输入一个字后点“查释义”。
4. 查看结果：按“本地生词本 → 本地字库”的优先级标注来源并显示释义（见“本地字库与释义来源”）。
5. 确认后点结果卡右上角的星标收藏：`☆` 保存当前卡，`★` 经确认后从生词本移除（见“收藏星标”）。

### 多字

1. 切到“多字”，一次写出多个字，点一次“查询”。
2. 系统先按墨迹内容外接框裁剪出内容区域（四周留 `CONTENT_PADDING=16` 边距），再在内容区域内按内容宽度阈值（最小间隙 2%、最小字宽 2%）按笔迹的横向位置把笔画分到各字，然后逐字用 Windows Ink 本地识别。
3. 每个字自动采用首选本地候选，结果按横向位置从左到右显示；每个字保留自己在内容区域内的切分图像作为 source PNG，后续释义使用本地字库，保存流程与单字一致。
4. 某个字有多个本地候选时，会在该字结果上提示“本地识别有多个候选，已采用第一个，可按字重查”，可用该字的“按字重查”按正确字重新查询。
5. 本地切分或识别失败时，状态栏提示本地失败，不调用模型；切分过碎时提示“切分过碎”，可重写或逐字查询。

## 本地字库与释义来源

查询单个字时，结果按以下优先级产生：

1. **本地生词本**（`来源：本地生词本`）：命中已保存的完整记录时直接返回。
2. **本地字库**（`来源：本地字库`）：命中内置字库时返回本地结果。
3. **本地字库未收录**：两个内置字库都没有该字时显示“本地字库未收录”，保留手动输入和按字重查。

字库按字段组合：

- 读音、总笔画和结构主事实优先使用 Unicode Unihan。
- 中文释义优先使用汉语拼音辞典（`mapull/chinese-dictionary`）。
- 中文字典没有中文释义时，使用 Unihan 的英文 `kDefinition` 兜底，并标注“Unihan，英文”。
- 两者都没有释义时显示“字库未提供释义”。
- 中文字典的拼音不会覆盖 Unihan 读音；只有 Unihan 完全缺失该字时才使用中文字典的读音。

内置快照：

- Unihan 共 44,355 条：只要字有 `kMandarin` 读音就会收录，`kDefinition` 释义可选。只有读音、没有释义的字符也会命中；此时事实区显示“字库未提供释义”。只有 `kDefinition`、没有读音的 1,141 条记录暂不收录。
- 汉语拼音辞典共 16,221 条：只导入单字，每条至少有一条读音和一条中文释义。只有 `simplified`/`modern` 等字段而没有可展示释义的 4,820 条记录不收录；未导入 `word.json`/`idiom.json`。

### 结果卡片：只读字库事实

字库命中时，结果卡片显示“字库事实（只读）”：

- 显示字、拼音、字库释义、结构/笔画、来源/版本，不能直接编辑。
- 来源/版本显示读音/结构来源与实际释义来源、版本和许可证；中文字典释义标注“汉语拼音辞典”，英文兜底标注“Unihan，英文”。
- 修正识别字使用事实区下方的独立输入框，点“按字重查”按新字重新查询，而不是修改事实。
- 字库未命中时显示“本地字库未收录”和“重试”，可手动输入或按字重查。
- 保存时仍生成现有 8 列 TSV：字、拼音来自字库事实，现代义项来自字库释义（中文或英文兜底），其余解释列留空。

### 收藏星标

- 每张成功结果卡右上角显示 `☆`（未收藏）或 `★`（已收藏）；失败卡不显示星标。
- 点击 `☆` 保存当前卡片编辑后的行；点击 `★` 经确认后删除该字在生词本中的记录。
- 星标按当前字实时判断：编辑本地结果的“字”后星标跟随新字，旧收藏不会自动删除。
- 同字多卡同步刷新；收藏或取消收藏后生词本页立即刷新。

### 数据来源与更新

内置字库随程序分发两套快照：

- **Unicode Unihan Database**（版本 Unicode 18.0.0，许可证 Unicode License V3）：读音、总笔画、结构主事实和英文释义。文件 `src/mobian/data/unihan.json.gz`，许可证文本 `src/mobian/data/LICENSE-Unicode.txt`。
- **汉语拼音辞典**（`mapull/chinese-dictionary`，版本 2021，许可证 MIT）：中文释义。文件 `src/mobian/data/chinese_dictionary.json.gz`，许可证文本 `src/mobian/data/LICENSE-chinese-dictionary.txt`。

运行时通过 `importlib.resources` 读取打包的压缩数据文件，无需联网，也不会访问 GitHub。详细字段、覆盖率与许可证见 `src/mobian/data/README.md`。

重新生成 Unihan 数据：

```powershell
curl.exe -L --fail -o Unihan.zip "https://www.unicode.org/Public/18.0.0/ucd/Unihan.zip"
uv run --no-sync python scripts/build_unihan_data.py `
  --input Unihan.zip `
  --output src/mobian/data/unihan.json.gz `
  --source-version "18.0.0" `
  --source-url "https://www.unicode.org/Public/18.0.0/ucd/Unihan.zip"
```

重新生成中文词典数据（需要本地 `mapull/chinese-dictionary` 副本；只导入 `char_base.json` 与 `char_detail.json`，不导入 `word.json`/`idiom.json`）：

```powershell
uv run --no-sync python scripts/build_chinese_dictionary_data.py `
  --input-dir "C:\path\to\chinese-dictionary" `
  --output src/mobian/data/chinese_dictionary.json.gz `
  --source-version "2021" `
  --source-url "https://github.com/mapull/chinese-dictionary"
```

升级任一数据版本时，请同步更新 `src/mobian/data/README.md` 中的版本、URL 和生成命令。

## 生词本列

最终保存为 8 列 TSV：字、拼音、同音字、现代义项、文言语境例句、异体通假、专名读音、更新时间。字库命中时，字/拼音来自字库事实，现代义项来自字库释义，其余解释列留空；本地生词本记录沿用原有 8 列字段。

## 打包

在安装中文手写语言包的 Windows 上构建：

```powershell
powershell -ExecutionPolicy Bypass -File scripts/build.ps1
```

脚本通过 `--collect-data mobian` 收集 `src/mobian/data` 下的两套字库数据与许可证，并收集 WinRT 投影模块。依赖中不再包含 `httpx` 或 `keyring`。构建后请运行 `dist/mobian/mobian.exe`，确认无需任何模型配置即可启动并完成本地查询；设置页只有生词本路径；查询 `车`（中文字典释义）、`㺷`（仅 Unihan 英文兜底）和 `U+20003`（只有读音、无释义），确认来源/版本、英文兜底标注、本地未收录提示和数据读取正常。
