# mobian

Windows 单机生僻字查询工具：数位板手写 → Windows Ink 本地识别 → 本地字库释义 → TSV 生词本。程序完全本地运行，不需要 API Key、模型名或网络连接。

多字模式下，当前各组已选的字会按“第 N 字”顺序实时拼成一个只读词语卡，并用内置词语库按完整词精确查询；不会自动分词、拆词或做拼音/模糊匹配。命中时显示词形、拼音、释义与来源，未收录时显示“词语未收录”。词语卡与逐字结果卡共用同一套卡片布局（外边距、字段标签样式和透明释义背景），字段为“词语/拼音/释义/来源”；两者内容不同，不保证逐像素一致。词语卡与逐字结果卡位于同一个结果滚动区内，共用同一条垂直滚动条；长词语释义会随卡片增高并由结果区整体滚动，释义本身没有内部滚动条。词语卡不提供收藏星标，也不写入 TSV 生词本。

候选面板始终可见：启动和清空后显示“书写后显示本地候选”，查询时显示“识别中…”，识别失败时显示失败占位。整个候选面板（含标题）高度随内容自适应，最高约 300px，超出后在面板内滚动。单字/多字切换会清空旧候选并取消未完成的识别。

## 安装与运行

```powershell
uv sync --extra dev
uv run python -m mobian
```

## 配置

设置页只保留生词本路径（默认在系统“文档/mobian/生词本.tsv”），没有 Base URL、模型名、API Key 或连接测试。启动时仍会读取 `config.json` 中的生词本路径。不会使用或清理 `config.json` 中的旧模型字段，也不会访问或清理 Windows 凭据管理器中的旧凭据。旧数据会留在原处。

## 手写识别

单字和多字查询都使用 Windows 内置手写识别，需要 Windows 10/11，并在“设置 → 时间和语言 → 语言”中安装中文手写语言包。

- 单字和多字共用同一个分组候选面板：每组最多显示 3 个本地候选（1..3 个）；识别完成后每组保留手动输入框，无候选时显示等待手动输入占位。
- 多字查询先按墨迹内容外接框裁剪内容区域（四周留边距 `CONTENT_PADDING=16`），再在内容区域内按内容宽度计算切分阈值（最小间隙与最小字宽均为内容宽度的 2%），按横向位置逐字分组识别。单字查询同样使用分组流程，只是只有一个分组。
- 查询后每组自动采用第一个本地候选开始查询释义；不会自动尝试第 2、3 个候选。
- 结果按“第 N 字”逐组流式显示：某组查询完成就更新该组结果卡，其他组继续查询或保留占位。
- 点击某组的其他候选或提交该组的手动输入后，该组进入“更新中”；该组之前未完成的旧结果会被忽略。
- 没有本地候选的分组显示“等待手动输入”占位，可在该组手动输入后查询。
- 字库结果卡只读显示字库事实，不提供修正识别字或“按字重查”入口；有已确认字的失败卡可“重试”同一次查询。识别有误时回到候选面板改选候选或手动输入。
- 多字本地切分或本地识别失败时，不自动回退模型，也不弹模型确认框；状态栏提示本地失败并保留画布，可重写或改用单字查询。
- 切分段数过多（切分过碎）时提示“切分过碎”，不自动继续；可重写或逐字查询。

### 单字

1. 用数位板在画布上写一个字。
2. 点“查询”，候选面板先显示“识别中…”，识别完成后显示分组候选；单字只有一个分组，最多显示 3 个本地候选。
3. 第一个候选会自动查询释义；点选其他候选会切换该组的查询，都不对时在该组手动输入一个字后点“查释义”。
4. 查看结果：按“本地生词本 → 本地字库”的优先级标注来源并显示释义（见“本地字库与释义来源”）。
5. 确认后点结果卡右上角的星标收藏：`☆` 保存当前卡，`★` 经确认后从生词本移除（见“收藏星标”）。

### 多字

1. 切到“多字”，一次写出多个字，点一次“查询”。
2. 系统先按墨迹内容外接框裁剪出内容区域（四周留 `CONTENT_PADDING=16` 边距），再在内容区域内按内容宽度阈值（最小间隙 2%、最小字宽 2%）按笔迹的横向位置把笔画分到各字，然后逐字用 Windows Ink 本地识别。
3. 候选面板按“第 N 字”分组显示每组最多 3 个候选，并自动查询每组第一个候选；结果按横向位置从左到右逐组流式显示，每个字保留自己在内容区域内的切分图像作为 source PNG，后续释义使用本地字库，保存流程与单字一致。
4. 每组都可点选其他候选或手动输入；切换后该组显示“更新中”，旧结果被忽略。空组显示“等待手动输入”占位。
5. 右侧查询结果区顶部的词语卡（位于逐字结果卡上方，与逐字结果卡共用同一个滚动区）会按当前各组已选字实时拼接词语并精确查询：切换候选、手动输入或任意一组变化都会得到新词，旧词的迟到结果会被忽略。词语未收录时显示“词语未收录”，各组字卡继续保留；词语卡只读，没有收藏星标，也不会保存到 TSV。切回“单字”会立即隐藏词语卡并取消未完成的词语查询。
6. 本地切分或识别失败时，状态栏提示本地失败，不调用模型；切分过碎时提示“切分过碎”，可重写或逐字查询。

## 本地字库与释义来源

查询每个字时，结果按以下优先级产生：

1. **本地生词本**（`来源：本地生词本`）：命中已保存的完整记录时直接返回。
2. **本地字库**（`来源：本地字库`）：命中内置字库时返回本地结果。
3. **本地字库未收录**：两个内置字库都没有该字时显示“本地字库未收录”，保留候选面板的手动输入和重试。

字库按字段组合：

- 读音、总笔画和结构主事实优先使用 Unicode Unihan。
- 中文释义优先使用汉语拼音辞典（`mapull/chinese-dictionary`）。
- 中文字典没有中文释义时，使用 Unihan 的英文 `kDefinition` 兜底，并标注“Unihan，英文”。
- 两者都没有释义时显示“字库未提供释义”。
- 中文字典的拼音不会覆盖 Unihan 读音；只有 Unihan 完全缺失该字时才使用中文字典的读音。

内置快照：

- Unihan 共 44,355 条：只要字有 `kMandarin` 读音就会收录，`kDefinition` 释义可选。只有读音、没有释义的字符也会命中；此时事实区显示“字库未提供释义”。只有 `kDefinition`、没有读音的 1,141 条记录暂不收录。
- 汉语拼音辞典单字共 16,221 条：只导入 `character/char_base.json` 与 `character/char_detail.json`，每条至少有一条读音和一条中文释义。只有 `simplified`/`modern` 等字段而没有可展示释义的 4,820 条记录不收录。
- 汉语拼音辞典词语共 304,130 条：来自 `word/word.json`，包含词语和成语，按去掉标点与空白后的完整词精确查询；不做自动分词或模糊匹配。

### 结果卡片：只读字库事实

字库命中时，结果卡片显示“字库事实（只读）”：

- 显示字、拼音、字库释义、结构/笔画、来源/版本，不能直接编辑。
- 来源/版本显示读音/结构来源与实际释义来源、版本和许可证；中文字典释义标注“汉语拼音辞典”，英文兜底标注“Unihan，英文”。
- 结果卡只读显示字库事实，不提供修正识别字或“按字重查”；识别有误时回到候选面板改选候选或手动输入。
- 字库未命中时显示“本地字库未收录”和“重试”。
- 保存时仍生成现有 8 列 TSV：字、拼音来自字库事实，现代义项来自字库释义（中文或英文兜底），其余解释列留空。

### 收藏星标

- 每张成功结果卡右上角显示 `☆`（未收藏）或 `★`（已收藏）；失败卡不显示星标。
- 点击 `☆` 保存当前卡片编辑后的行；点击 `★` 经确认后删除该字在生词本中的记录。
- 星标按当前字实时判断：编辑本地结果的“字”后星标跟随新字，旧收藏不会自动删除。
- 同字多卡同步刷新；收藏或取消收藏后生词本页立即刷新。

### 数据来源与更新

内置字库随程序分发三套离线快照：

- **Unicode Unihan Database**（版本 Unicode 18.0.0，许可证 Unicode License V3）：读音、总笔画、结构主事实和英文释义。文件 `src/mobian/data/unihan.json.gz`，许可证文本 `src/mobian/data/LICENSE-Unicode.txt`。
- **汉语拼音辞典单字**（`mapull/chinese-dictionary`，版本 2021，许可证 MIT）：中文单字释义。文件 `src/mobian/data/chinese_dictionary.json.gz`，许可证文本 `src/mobian/data/LICENSE-chinese-dictionary.txt`。
- **汉语拼音辞典词语**（`mapull/chinese-dictionary` 的 `word/word.json`，版本 2021，许可证 MIT）：多字词语和成语的拼音与释义，供多字词语卡精确查询。文件 `src/mobian/data/word_dictionary.json.gz`，许可证文本 `src/mobian/data/LICENSE-chinese-dictionary.txt`。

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

重新生成中文单字释义数据（需要本地 `mapull/chinese-dictionary` 副本；只导入 `char_base.json` 与 `char_detail.json`，词语数据由下一步单独生成）：

```powershell
uv run --no-sync python scripts/build_chinese_dictionary_data.py `
  --input-dir "C:\path\to\chinese-dictionary" `
  --output src/mobian/data/chinese_dictionary.json.gz `
  --source-version "2021" `
  --source-url "https://github.com/mapull/chinese-dictionary"
```

重新生成词语数据（需要本地 `mapull/chinese-dictionary` 副本中的 `word/word.json`；原始 `word.json` 不提交到仓库）：

```powershell
uv run --no-sync python scripts/build_word_dictionary_data.py `
  --input "C:\path\to\chinese-dictionary\word\word.json" `
  --output src/mobian/data/word_dictionary.json.gz `
  --source-version "2021" `
  --source-url "https://github.com/mapull/chinese-dictionary" `
  --generated-at "2021-01-01T00:00:00Z"
```

升级任一数据版本时，请同步更新 `src/mobian/data/README.md` 中的版本、URL 和生成命令。

## 生词本列

最终保存为 8 列 TSV：字、拼音、同音字、现代义项、文言语境例句、异体通假、专名读音、更新时间。字库命中时，字/拼音来自字库事实，现代义项来自字库释义，其余解释列留空；本地生词本记录沿用原有 8 列字段。

## 打包

在安装中文手写语言包的 Windows 上构建：

```powershell
powershell -ExecutionPolicy Bypass -File scripts/build.ps1
```

脚本通过 `--collect-data mobian` 收集 `src/mobian/data` 下的三套离线数据（Unihan、单字释义、词语库）与许可证，并收集 WinRT 投影模块。依赖中不再包含 `httpx` 或 `keyring`。构建后请运行 `dist/mobian/mobian.exe`，确认无需任何模型配置即可启动并完成本地查询；设置页只有生词本路径；查询 `车`（中文字典释义）、`㺷`（仅 Unihan 英文兜底）和 `U+20003`（只有读音、无释义），确认来源/版本、英文兜底标注、本地未收录提示和数据读取正常；再手写两字（如“动脉”）确认词语卡命中，或写一个未收录组合确认“词语未收录”。
