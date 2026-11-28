# 内置字库数据

本目录随程序分发三套离线数据快照：Unihan（读音、总笔画、结构）、汉语拼音辞典
单字释义，以及词语/成语释义。运行时都通过 `importlib.resources` 读取，不需要
网络，也不会访问 GitHub。

## Unihan

`unihan.json.gz` 是 mobian 离线查询生僻字时使用的权威字库快照，由 Unicode 官方
Unihan 数据生成。运行时由 `mobian.infra.unihan.UnihanDictionary` 通过
`importlib.resources` 读取，不需要网络。

### 数据来源

| 项目 | 值 |
|---|---|
| 数据源 | Unicode Unihan Database |
| 版本 | Unicode 18.0.0 |
| 下载 URL | https://www.unicode.org/Public/18.0.0/ucd/Unihan.zip |
| 许可证 | Unicode License V3 |
| 许可证链接 | https://www.unicode.org/license.txt |
| 许可证文本 | `src/mobian/data/LICENSE-Unicode.txt` |
| 生成文件 | `src/mobian/data/unihan.json.gz` |

本仓库内置的数据以 `kMandarin`（读音）为必需字段、`kDefinition`（释义）为可选
字段：字符只要至少有一条读音就会收录，没有释义时 `definitions` 为空数组。共
44,355 条，其中 U+20000–U+2FFFF 段（扩展 B 区及以后的主要生僻字区）16,289
条；仅有释义而没有读音的 1,141 条记录会被跳过。数据文件本身受 Unicode License
V3 约束；使用、复制或分发该数据时请遵守许可证条款。完整许可证文本随包保存在
`src/mobian/data/LICENSE-Unicode.txt`，PyInstaller 构建通过 `--collect-data mobian`
一并收集 `src/mobian/data` 下的数据文件。

### 字段映射

构建脚本从 Unihan 压缩包中的 `Unihan_Readings.txt` 和
`Unihan_IRGSources.txt` 读取以下字段：

| Unihan 字段 | JSON 字段 | 说明 |
|---|---|---|
| `kMandarin` | `readings` | 必需；普通话拼音列表，同一行内的多个空格分隔值会拆分 |
| `kDefinition` | `definitions` | 可选；英文释义列表，每个 `kDefinition` 行对应一条，缺失时为空数组 |
| `kTotalStrokes` | `total_strokes` | 可选；总笔画数（正整数），无效值会被跳过 |
| `kRSUnicode` | `radical_stroke` | 可选；部首与笔画信息，保留原始字符串（如 `96.5`） |

输出结构：

```json
{
  "meta": {
    "source": "Unihan",
    "source_version": "18.0.0",
    "source_url": "https://www.unicode.org/Public/18.0.0/ucd/Unihan.zip",
    "license": "Unicode License V3",
    "license_url": "https://www.unicode.org/license.txt",
    "generated_at": "YYYY-MM-DDTHH:MM:SSZ"
  },
  "entries": {
    "㺷": {
      "char": "㺷",
      "readings": ["xù"],
      "definitions": ["(same as 珬) a kind of jade (jade decorative article for a horse)"],
      "total_strokes": 9,
      "radical_stroke": "96.5"
    }
  }
}
```

### 重新生成

1. 下载固定版本的官方压缩包：

   ```powershell
   curl.exe -L --fail -o Unihan.zip "https://www.unicode.org/Public/18.0.0/ucd/Unihan.zip"
   ```

2. 运行构建脚本（使用项目环境，避免 `uv sync` 改动）：

   ```powershell
   uv run --no-sync python scripts/build_unihan_data.py `
     --input Unihan.zip `
     --output src/mobian/data/unihan.json.gz `
     --source-version "18.0.0" `
     --source-url "https://www.unicode.org/Public/18.0.0/ucd/Unihan.zip"
   ```

3. 运行回归测试：

   ```powershell
   uv run --no-sync pytest tests/infra/test_unihan_data.py tests/infra/test_unihan.py -q
   ```

升级 Unicode 版本时，必须同时更新本 README 中的版本、URL、生成命令和上方
`meta.source_version`，然后重新生成并提交 `unihan.json.gz`。构建过程会跳过
格式错误的行并输出 warning；缺少 `kMandarin` 读音的记录（包括仅有释义的记录）
不会写入数据文件。

## 汉语拼音辞典

`chinese_dictionary.json.gz` 提供中文释义，数据来自社区项目
[`mapull/chinese-dictionary`](https://github.com/mapull/chinese-dictionary)（汉语拼音
辞典）。本仓库分别导入其中的单字数据（`character/`）和词语数据
（`word/word.json`）；源项目的 `word.json` 已包含全部成语，因此不单独导入
`idiom.json`。数据未经严格校勘，仅供参考；释义准确性以原始项目为准。

### 数据来源

| 项目 | 值 |
|---|---|
| 数据源 | 汉语拼音辞典（mapull/chinese-dictionary） |
| 版本 | 2021 |
| 来源 URL | https://github.com/mapull/chinese-dictionary |
| 许可证 | MIT |
| 许可证链接 | https://github.com/mapull/chinese-dictionary/blob/master/LICENSE |
| 许可证文本 | `src/mobian/data/LICENSE-chinese-dictionary.txt` |
| 生成文件 | `src/mobian/data/chinese_dictionary.json.gz` |

源文件是“一行一个 JSON 对象、行尾逗号”的 JSONL 变体。`char_base.json` 共 21,056
条，`char_detail.json` 共 21,041 条；`char_detail` 中有 4,820 条只有
`simplified`/`modern`/`same`/`variant` 而没有 `content`，按释义缺失处理并跳过。
最终收录 16,221 条。每条记录至少有一条读音和一条中文释义。数据文件受 MIT 许可证
约束；使用、复制或分发时请遵守 `LICENSE-chinese-dictionary.txt` 中的条款。

### 字段映射

| 源字段 | JSON 字段 | 说明 |
|---|---|---|
| `char_base.char` | `char` / 条目键 | 单个码位汉字；空字符或多码位字符跳过 |
| `char_base.pinyin` | `readings` | 去重后的拼音列表；缺失或为空的记录跳过 |
| `char_base.strokes` | `total_strokes` | 总笔画数（正整数）；无效值跳过 |
| `char_detail.pronunciations[].explanations[].content` | `definitions` | 每条转为 `"{pinyin}：{content}"`，按字符串去重；无 `content` 的释义不计入 |

只有 `simplified`/`modern` 等字段而没有 `content` 的条目不算释义；没有释义的字符
不会写入数据文件。

输出结构：

```json
{
  "meta": {
    "source": "汉语拼音辞典",
    "source_version": "2021",
    "source_url": "https://github.com/mapull/chinese-dictionary",
    "license": "MIT",
    "license_url": "https://github.com/mapull/chinese-dictionary/blob/master/LICENSE",
    "generated_at": "YYYY-MM-DDTHH:MM:SSZ"
  },
  "entries": {
    "车": {
      "char": "车",
      "readings": ["chē", "jū"],
      "definitions": ["chē：...", "jū：..."],
      "total_strokes": 4
    }
  }
}
```

### 重新生成

1. 获取固定版本的 `mapull/chinese-dictionary` 本地副本，保留
   `character/char_base.json` 与 `character/char_detail.json`。

2. 运行构建脚本（使用项目环境，避免 `uv sync` 改动）：

   ```powershell
   uv run --no-sync python scripts/build_chinese_dictionary_data.py `
     --input-dir "C:\path\to\chinese-dictionary" `
     --output src/mobian/data/chinese_dictionary.json.gz `
     --source-version "2021" `
     --source-url "https://github.com/mapull/chinese-dictionary"
   ```

3. 运行转换测试：

   ```powershell
   uv run --no-sync pytest tests/scripts/test_build_chinese_dictionary_data.py -q
   ```

升级数据版本时，必须同时更新本 README 中的版本、来源 URL、生成命令和
`meta.source_version`，然后重新生成并提交 `chinese_dictionary.json.gz`。构建过程
会跳过格式错误的行并输出 warning。

## 词语库（word.json）

`word_dictionary.json.gz` 提供多字词语和成语的拼音与中文释义，与单字库分开存放。
运行时按完整词精确查询，不做分词、拼音搜索或模糊匹配。数据同样来自
[`mapull/chinese-dictionary`](https://github.com/mapull/chinese-dictionary) 的
`word/word.json`。源项目说明该文件已包含全部成语，因此不重复导入 `idiom.json`。

### 数据来源

| 项目 | 值 |
|---|---|
| 数据源 | 汉语拼音辞典（mapull/chinese-dictionary）`word/word.json` |
| 版本 | 2021 |
| 来源 URL | https://github.com/mapull/chinese-dictionary |
| 许可证 | MIT |
| 许可证链接 | https://github.com/mapull/chinese-dictionary/blob/master/LICENSE |
| 许可证文本 | `src/mobian/data/LICENSE-chinese-dictionary.txt` |
| 生成文件 | `src/mobian/data/word_dictionary.json.gz` |

源文件约 63.8 MB，共 320,349 条记录，未经严格校勘，释义仅供参考，准确性以原始
项目为准。构建时跳过单字词语 3 条、缺少拼音或释义的记录 16,120 条、规范化后少于
2 个字符的损坏词条 4 条（如 `朱]`），以及含 `…` 的重复格式词 17 条（如
`东…西…`）；剩余 304,205 条有效记录按规范化键去重后得到 304,130 条（75 条键冲突
按下方规则择一）。压缩后 13,241,186 字节（约 12.6 MiB）。数据文件受 MIT 许可证
约束；使用、复制或分发时请遵守 `LICENSE-chinese-dictionary.txt` 中的条款。

### 词语键规范化

词语卡按当前选中的字直接拼接组词，不会包含标点。构建时使用
`mobian.core.word_keys.normalize_word_key` 去掉 Unicode 标点（`P*` 类）和空白，
保留汉字、拉丁字母、数字及其他符号。例如 `一不做，二不休` 的条目键为
`一不做二不休`，`word` 字段仍保留原词用于展示。

含 `…` 的重复格式词（如 `东…西…`、`一…一…`）无法由字组拼出，规范化后还会与
`东西`、`一一` 等真实词冲突，因此构建时整体排除。规范化后少于 2 个字符的损坏
词条（如 `朱]`）也会跳过；这两类跳过都会在构建 warning 中输出计数。

运行时查询必须复用同一个 `normalize_word_key`，先规范化再查表。原始 `word` 先去掉
首尾空白，再校验长度。同一键出现多个候选时，按以下顺序确定唯一记录：

1. 原始 `word` 与规范化键完全相同的记录优先（无标点、无空白）；
2. 否则保留 `explanation` 最长（去首尾空白后）的记录；
3. 仍相同时按源文件顺序取第一条。

### 字段映射

| 源字段 | JSON 字段 | 说明 |
|---|---|---|
| `word` | `word` / 条目键 | 去首尾空白后至少 2 个字符；条目键为 `normalize_word_key(word)` 且长度至少 2；`word` 保留原词 |
| `pinyin` | `pinyin` | 去首尾空白；缺失或为空的记录跳过 |
| `explanation` | `definitions` | 去首尾空白后作为唯一释义（单元素数组）；缺失或为空的记录跳过 |

`explanation` 原文可能包含 `|` 分隔的多段文字，本仓库原样保留为一条释义，不拆分。
源记录中的 `abbr`、`source`、`similar`、`opposite`、`usage`、`quote` 等字段不写入
数据文件。

输出结构：

```json
{
  "meta": {
    "source": "汉语拼音辞典",
    "source_version": "2021",
    "source_url": "https://github.com/mapull/chinese-dictionary",
    "license": "MIT",
    "license_url": "https://github.com/mapull/chinese-dictionary/blob/master/LICENSE",
    "generated_at": "YYYY-MM-DDTHH:MM:SSZ"
  },
  "entries": {
    "一不做二不休": {
      "word": "一不做，二不休",
      "pinyin": "yī bù zuò，èr bù xiū",
      "definitions": ["..."]
    }
  }
}
```

### 运行时加载

`WordDictionary` 在首次查询时惰性加载并缓存全部词条。开发机（Windows 11、
Python 3.12）实测首次加载约 2.7 秒，命中缓存后查询约 1 µs。内存测量如下：

- `tracemalloc` 加载后存活约 114 MiB，峰值约 276 MiB；
- 仅加载词语库后，进程工作集总计约 243 MiB，相对加载前增量约 224 MiB；
- 单字库已加载时再加载词语库，进程工作集总计约 277 MiB，峰值约 342 MiB
  （尚未创建 Qt UI）。

`WordEntry` 使用 `slots`，无标点词条复用规范化键字符串，减少重复词形的内存占用。
打包后的 `dist/mobian/mobian.exe` 空闲启动（尚未触发词语查询，词语库未加载）实测工作集
约 216 MiB、私有内存约 378 MiB；打包应用中交互查询词语后的内存尚未测量。如果产品
内存预算不足，应考虑改用 SQLite。数值会随硬件和 Python 版本变化。

### 重新生成

1. 获取固定版本的 `mapull/chinese-dictionary` 本地副本，保留 `word/word.json`。

2. 运行构建脚本（使用项目环境，避免 `uv sync` 改动）：

   ```powershell
   uv run --no-sync python scripts/build_word_dictionary_data.py `
     --input "C:\path\to\chinese-dictionary\word\word.json" `
     --output src/mobian/data/word_dictionary.json.gz `
     --source-version "2021" `
     --source-url "https://github.com/mapull/chinese-dictionary" `
     --generated-at "2021-01-01T00:00:00Z"
   ```

   `--generated-at` 固定 `meta.generated_at`；gzip 使用 `mtime=0` 和排序键，因此
   相同输入和参数会生成完全相同的字节。省略该参数时使用当前 UTC 时间。

3. 运行转换测试：

   ```powershell
   uv run --no-sync pytest tests/scripts/test_build_word_dictionary_data.py `
     tests/core/test_word_keys.py -q
   ```

升级数据版本时，必须同时更新本 README 中的版本、来源 URL、生成命令和
`meta.source_version`，然后重新生成并提交 `word_dictionary.json.gz`。原始
`word.json` 不提交到仓库，只提交精简压缩后的数据文件。
