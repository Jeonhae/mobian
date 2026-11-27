# Design

## Context

当前单字和多字已经共享 Windows Ink 与 `lookup_confirmed`，但执行编排仍分裂：

```text
single:
RecognitionWorker -> recognize_local -> model supplement -> candidate UI -> lookup_confirmed

multi:
LookupWorker -> lookup_multi -> segment_strokes -> per-group Ink -> lookup_confirmed batch
```

`RecognitionWorker`、`LookupWorker`、`LookupService` 和 `MainWindow` 各自包含模式分支，后续修改容易只覆盖一边。

## Goals

- 定义统一的识别计划和分组执行模型。
- 单字/多字共用分组、本地识别、候选/warning 生成和释义调用。
- 保留模式策略：单字需要候选确认和模型补充；多字自动首候选、整批结果。
- 不改变用户可见行为、信号语义、来源、warning、回退和 TSV。

## Non-Goals

- 不引入自动模式推断（仍由用户选择单字/多字）。
- 不改变多字内容裁剪、分组算法、VLM 回退或本地识别器。
- 不改变候选确认、15/60 秒超时、事实/解释 UI。
- 不新增依赖或新用户功能。

## Decisions

### 1. 统一数据结构

新增内部模型：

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

- `SINGLE`：1 个 group，`auto_select=False`，source_png 为单字 PNG。
- `MULTI`：多个内容裁剪切分 group，`auto_select=True`。
- group 内保留原始 strokes 和 source PNG。

### 2. 共享计划与识别方法

`LookupService` 增加：

```python
def build_recognition_plan(
    self,
    mode: RecognitionMode,
    png: bytes,
    strokes: Sequence[Stroke] | None,
    canvas_size: tuple[int, int] | None,
) -> RecognitionPlan:
    ...

def recognize_plan(self, plan: RecognitionPlan) -> list[GroupCandidates]:
    ...
```

行为：

- `SINGLE`：把全部 strokes 作为 1 组；无 strokes 或本地识别不可用时返回可识别失败，调用方按现有路径处理。
- `MULTI`：复用现有 `segment_strokes`；分组失败/空组按现有 VLM 回退或错误处理。
- `recognize_plan`：每组调用同一个 `local_recognizer.recognize`，保留候选顺序和 warning。
- `MULTI` 仍要求所有组先识别成功后才调用释义；任一组空/异常由调用方回退 VLM。

### 3. 模式策略

```text
SINGLE:
  plan -> recognize_plan (1 group) -> candidates -> UI confirmation
         -> lookup_confirmed(selected char, group.source_png)

MULTI:
  plan -> recognize_plan (N groups) -> auto top per group
         -> lookup_confirmed(char, group.source_png) in order
```

`auto_select` 只影响调用方策略，不进入识别器；这样单字/多字复用识别计划，但保留交互差异。

### 4. Worker/UI 适配

- `RecognitionWorker` 作为单字适配器：用 `build_recognition_plan(SINGLE)`/`recognize_plan` 替代直接调用 `recognize_local`；保留 `localCandidatesReady`、模型补充、15 秒 deadline、取消和最终结果。
- `LookupService.lookup_multi` 作为多字适配器：用 `build_recognition_plan(MULTI)`/`recognize_plan`，自动首候选并调用 `lookup_confirmed`。
- `LookupWorker`/`MainWindow` 只负责把 `mode` 映射为计划，不再复制分组/候选/释义调用逻辑。
- `MainWindow` 的 UI 分支、候选面板、多字结果卡片保持现状。

### 5. VLM 回退

- `MULTI` 计划失败时仍走 `_lookup_multi_vlm`，source=`model-unverified`、回退 warning 不变。
- `SINGLE` 本地失败仍走现有模型补充/未校验流程。
- 计划层不直接发起 VLM；VLM 只在适配器决定回退时调用。

## Risks / Trade-offs

- **抽象层变大**：为统一计划增加一层数据结构；如果只写一个方法会重复先前问题，需要测试锁定单字/多字行为。
- **模式仍存在**：`RecognitionMode` 仍是用户意图，不自动推断，避免单字字内间隙/多字粘连误判。
- **信号顺序**：单字 worker 的本地→模型→最终顺序必须保持；计划重构不能把模型补充提前/延后。
- **多字回退边界**：计划失败/任一组失败仍必须整批回退，不可混入本地结果。
- **测试迁移**：现有单字/多字测试是行为基线，新增测试只验证计划/策略映射。

## Migration Plan

1. 增加 `RecognitionMode`/`RecognitionGroup`/`RecognitionPlan`/`GroupCandidates` 和计划/识别方法。
2. 把 `lookup_multi` 切到计划执行，保持来源/warning/回退。
3. 把 `RecognitionWorker` 单字路径切到计划执行，保持信号/超时/取消。
4. 精简 `LookupWorker`/MainWindow 模式分支，保留 UI 行为。
5. 运行全量回归和打包 smoke。

## Open Questions

无阻塞问题。仅在内部统一执行模型，不改变单字/多字模式策略或用户可见行为。
