# mobian

Windows 单机生僻字查询工具：数位板手写 → OpenAI 兼容视觉模型 → TSV 生词本。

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

## 使用

### 单字

1. 用数位板在画布上写一个字。
2. 点“查询”，模型返回“识别候选”。
3. 点选候选字；都不是时选择“手动输入”，输入一个字后点“查释义”。
4. 查看结果：命中本地生词本时标注“来源：本地生词本”，直接显示且不调用模型；未命中时标注“来源：模型”，并发起文本释义请求。
5. 确认后点“保存全部成功项”。

### 多字

多字模式保持不变：切到“多字”，一次写出多个字，点一次“查询”后按切分结果分别显示各字。

## 生词本列

字、拼音、同音字、现代义项、文言语境例句、异体通假、专名读音、更新时间。

## 打包

```powershell
powershell -ExecutionPolicy Bypass -File scripts/build.ps1
```
