# Design

## Context

`TextCandidateGroupWidget` currently nests a candidate layout with three `QPushButton` slots and then adds the manual input row to the same top-level vertical layout. Qt's default top-level spacing is 6 px, and the nested candidate layout also uses 6 px. The gap between the third slot and the manual row is therefore visually identical to the slot-to-slot gaps, so the manual row reads as a fourth candidate slot.

At 900x760 offscreen, the current panel height is 160 px and the canvas height is 504 px. `MIN_HEIGHT` is 80 px and `MAX_HEIGHT` is 260 px. The fixed panel height is stable across all states. See `proposal.md` - Why for the motivation.

## Goals / Non-Goals

**Goals:**

- Make the manual input read as a separate section through proximity.
- Keep slot-to-slot spacing at 6 px.
- Keep the group gap constant across idle, recognizing, ready, empty, and failed states.
- Preserve the existing fixed-height, `MAX_HEIGHT`, and 760 px / 400 px canvas constraints.

**Non-Goals:**

- No divider, "或" marker, new controls, typography, or color changes.
- No behavior, query-routing, status-text, or state-model changes.
- No change to the candidate maximum (3) or manual-input semantics.

## Decisions

### Decision 1: Pure whitespace with a 16 px group gap

Use a 16 px gap between the third candidate slot and the manual input row while keeping 6 px between candidate slots. Proximity alone creates the paragraph break without adding visual elements. Alternatives: a divider (stronger but form-like and theme-coupled), an "或" marker (explicit but noisy), or increasing all spacing (would also loosen the slot group).

### Decision 2: Keep the gap state-invariant

The gap is part of the persistent group layout and does not depend on candidate count or panel state. Every state receives the same gap, so the fixed-height tests remain meaningful. Showing the gap only when candidates exist would make the panel height jump between states and violate the fixed-height requirement.

### Decision 3: Targeted layout, not a blanket top-level spacing change

Do not simply set the top-level layout spacing to 16 px. In this Qt layout that can also change the nested candidate spacing; an exploratory `setSpacing(16)` increased the panel by 30 px rather than 10 px. Use a dedicated spacer or a manual-row container with a top margin so the candidate layout keeps its 6 px spacing and the group gap is predictable. A stylesheet margin is an alternative, but it is less explicit and theme-dependent.

### Decision 4: No spec delta

This is a visual-only refinement with no observable behavior-contract change. The change's `.openspec.yaml` sets `skip_specs: true`; design and tasks capture the work. Existing fixed-height and 760 px tests remain the guardrails, and a focused layout assertion can be added if it does not over-couple the test to private layout internals.

## Risks / Trade-offs

- [16 px may still feel subtle] -> Verify with a rendered screenshot at 100% scaling; increase to 20 px if needed while remaining under `MAX_HEIGHT`.
- [A top-level spacing change may also loosen slot gaps] -> Use a targeted spacer/top margin and verify the rendered gap.
- [Panel growth reduces canvas height at 760 px] -> Exploratory measurements leave the canvas around 474-488 px, above the 400 px floor; rerun fixed-height and 760 px tests.
- [Font metrics or theme changes shift actual height] -> The panel derives height from `sizeHint`; keep relative-equality and bounds assertions rather than hard-coded pixel totals.

## Migration Plan

No data or configuration migration. This is a visual-only change; rollback is removing the added gap.

## Open Questions

None.
