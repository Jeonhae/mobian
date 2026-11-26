# 统一识别执行模型重构设计

日期：2026-11-26
状态：待确认
相关文档：`openspec/changes/unify-recognition-execution/`

## Intent

单字和多字已经共享 Windows Ink 与 `lookup_confirmed`，但执行编排仍分散在 `RecognitionWorker`、`LookupService.lookup_multi`、`LookupWorker` 和 `MainWindow`。这次只做内部重构：建立一个统一的识别计划/分组执行模型，同时保留单字与多字的交互策略。

**不做任何用户可见行为变更。**

## Goals

- 用 `RecognitionMode` 明确单字/多字策略。
- 用 `RecognitionPlan`/`RecognitionGroup` 统一分组、source PNG 和自动选择策略。
- 用 `GroupCandidates` 统一每组候选和 warning。
- `LookupService` 提供共享的计划构建和识别执行。
- 单字/多字 adapter 只负责各自的 UI 策略，不再重复底层识别编排。
- 现有测试作为行为回归基线。

## Non-Goals

- 不取消单字自动模型补充。
- 不改变 15 秒自动补充、60 秒手动补找、取消或候选确认。
- 不改变多字自动首候选、整批 VLM 回退或内容裁剪切分。
- 不改变来源、警告、事实/解释 UI 或 TSV。
- 不自动推断单字/多字模式。
- 不新增运行时依赖。

## Anti-Goals

- 用重构顺手改变行为。
- 把单字和多字的交互硬合并成一个 UI。
- 为了抽象而改变候选/信号顺序。
- 让多字出现本地/模型混合结果。

## Constraints

- Windows 10/11、PySide6、Python 3.10。
- 现有 `WindowsInkRecognizer`、`segment_strokes`、`lookup_confirmed` 保持不变。
- 现有 worker 信号和 UI 文案保持兼容。
- OpenSpec change 保持 `skip_specs: true`，无 spec delta。
- 全量测试、ruff、mypy 必须通过。

## Approaches

1. **RecognitionPlan 抽象（选用）**：统一 plan/group/candidates 数据模型，单字/多字保留策略 adapter。
2. **只抽 helper**：提取 `recognize_groups`/`lookup_groups`，不引入 plan 数据结构；改动小，但模式分支仍分散。
3. **合并 worker**：一个 worker 同时处理单字候选和多字结果；最彻底，但信号、取消、模型补充和批量结果回归风险最高。

选择 1。它在统一执行模型的同时保留现有边界和测试基线。

## Design

### 1. 核心数据结构

在 service/core 层定义：

```python
class RecognitionMode(str, Enum):
    SINGLE = "single"
    MULTI = "multi"

@dataclass(frozen=True)
class RecognitionGroup:
    strokes: tuple[Stroke, ...]
    source_png: bytes

@dataclass(frozen=True)
class RecognitionPlan:
    mode: RecognitionMode
    groups: tuple[RecognitionGroup, ...]
    auto_select: bool

@dataclass(frozen=True)
class GroupCandidates:
    group: RecognitionGroup
    candidates: tuple[Candidate, ...]
    warning: str | None = None
```

- `SINGLE`: 1 组，`auto_select=False`，source_png 为整张单字 PNG。
- `MULTI`: N 个内容裁剪切分 group，`auto_select=True`。
- group 保留 strokes 和 source PNG；不改变分组算法。

### 2. LookupService 计划和执行

```python
def build_recognition_plan(
    self,
    mode: RecognitionMode,
    png: bytes,
    strokes: Sequence[Stroke] | None,
    canvas_size: tuple[int, int] | None,
) -> RecognitionPlan | None:
    ...

def recognize_plan(
    self,
    plan: RecognitionPlan,
) -> list[GroupCandidates]:
    ...
```

- `SINGLE`：strokes 组成 1 组；没有 strokes/local 时返回 None，由单字 adapter 走现有模型路径。
- `MULTI`：调用现有 `segment_strokes`；不可靠/无分组返回 None，由多字 adapter 走现有 VLM 回退。
- `recognize_plan`：每组调用 `local_recognizer.recognize`，保留顺序和每组 warning。
- 不自动选择、不调用释义、不调用 VLM。

### 3. 单字 adapter

`RecognitionWorker` 的单字路径改为：

```text
plan = service.build_recognition_plan(SINGLE, png, strokes, None)
groups = service.recognize_plan(plan)
local = group[0]
```

然后继续现有：

- 本地唯一候选 → final；
- 多/空候选 → 现有 15 秒模型补充；
- `localCandidatesReady`、`modelStarted`、`candidatesReady` 顺序不变；
- 取消、deadline、warning 不变；
- 用户选择后照旧 `lookup_confirmed(selected char, png)`。

`build_recognition_plan` 失败时保持当前 `recognize_local` 的错误/空候选行为。

### 4. 多字 adapter

`LookupService.lookup_multi` 改为：

```text
plan = build_recognition_plan(MULTI, png, strokes, canvas_size)
if plan is None: existing VLM fallback
groups = recognize_plan(plan)
for group in groups:
    char = group.candidates[0]
    item = lookup_confirmed(char, group.source_png)
    merge group.warning
```

保持：

- 自动首候选；
- 多候选 warning；
- 任一组空/异常 → 整批 VLM；
- source PNG/顺序；
- VLM 回退 source/warning。

### 5. Worker/MainWindow

- `RecognitionWorker` 单字路径改用 plan；不改变构造参数/信号。
- `LookupWorker` 的 multi 调用保持 `lookup_multi`；不改变参数。
- `MainWindow` 模式分支保留；只依赖 adapter，不感知 plan 内部。
- 不合并 worker 类；纯重构只去掉识别编排重复。

## Risks / Trade-offs

- **抽象层增加**：新增 4 个内部类型；用测试锁定 plan 语义和现有行为。
- **信号时序回归**：单字本地→模型→最终顺序不能被抽象打乱；worker 测试覆盖。
- **多字回退边界**：plan 失败/任一组失败仍整批 VLM，不能部分本地。
- **错误语义**：`build_recognition_plan` 返回 None 与异常必须对应现有路径。
- **无 spec 保护**：纯重构没有新 spec delta；现有 specs 和回归测试是契约。

## Migration Plan

1. 增加核心类型和 `build_recognition_plan`/`recognize_plan`。
2. 多字 `lookup_multi` 切到 plan，跑服务/集成回归。
3. 单字 `RecognitionWorker` 切到 plan，跑单字信号/超时/取消回归。
4. 精简重复编排，保留 worker/UI 接口。
5. 全量门禁和 exe smoke。

## Open Questions

无阻塞问题。纯重构，行为契约不变。
