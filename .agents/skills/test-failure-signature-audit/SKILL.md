---
name: test-failure-signature-audit
description: Cluster caller-normalized test failure events by exact failure class and signature, then compare comparable baseline and current cohorts for newly observed or absent signatures and affected-test changes. Use for failure triage, not automatic log parsing, root cause analysis, flakiness or failure-rate estimation.
---

# Test failure signature audit

Use two explicitly normalized, comparable failure-only inventories. Read [schema](references/schema.md) before preparing data. A caller or trusted exporter must supply the signature extraction method and stable test IDs. Preserve failure classes, do not silently merge distinct signatures, and treat multiple per-run/per-test observations as ambiguous until explicitly resolved.

From the project root containing the skill, run:

`python3 .agents/skills/test-failure-signature-audit/scripts/audit.py baseline.json current.json`

Exit 1 means observed signatures or affected-test sets changed; 0 means nonempty signature and affected-test sets match (counts may differ); 2 means invalid/incomparable evidence; 3 means empty failure evidence in both cohorts. Use 1-based failure row witnesses to locate individual examples. Counts and exact sets are observations, not pass rates or a severity score.

A signature absent from current evidence may be fixed, omitted, unexecuted or otherwise unobserved. Don't infer the reason, call an absent signature resolved, measure stability, or claim failures share a cause merely because signatures match. Report unknown scope explicitly.
