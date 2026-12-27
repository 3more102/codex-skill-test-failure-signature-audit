# Test Failure Signature Audit — Codex skill

Offline deterministic triage of explicitly normalized failure-only inventories, using exact failure-class/signature pairs. Reports newly observed signatures, signatures not observed in current evidence, affected-test sets, recurrence counts and bounded row witnesses without printing labels or raw logs.

## Install

Copy the complete `.agents/skills/test-failure-signature-audit` folder into the target project's `.agents/skills/` directory. Choose `$test-failure-signature-audit` and provide the normalized baseline and current JSON. Python 3.9+ (standard library only).

```sh
python3 .agents/skills/test-failure-signature-audit/scripts/audit.py examples/baseline.json examples/current-same.json
python3 .agents/skills/test-failure-signature-audit/scripts/audit.py examples/baseline.json examples/current-changed.json
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```

The first exits 0 and the second 1. Invalid input exits 2; empty observations in both cohorts exit 3. See the [schema](.agents/skills/test-failure-signature-audit/references/schema.md) for precise semantics and limitations.

Examples are invented local test results. No raw stack/message parser, failure-rate or root-cause inference. No live Codex invocation tested; the executable is tested locally.
