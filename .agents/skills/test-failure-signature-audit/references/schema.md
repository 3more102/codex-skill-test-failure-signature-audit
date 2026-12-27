# Normalized failure-only inventory

Both files follow the same schema:
```json
{
 "schema":"failure-signatures-v1",
 "context":{"project":"demo","suite":"unit","configuration":"local","signature_method":"manual-v1"},
 "runs":["baseline-run-1","baseline-run-2"],
 "failures":[{"run_id":"baseline-run-1","test_id":"parse_empty","failure_class":"assertion","signature":"unexpected-empty"}]
}
```

All fields required; unknown fields and duplicate JSON fields rejected. IDs and signatures are exact, case-sensitive opaque nonwhitespace tokens, 1–160 Unicode characters (test IDs/signatures ≤300), no control characters. A cohort has ≥1 unique declared run ID; baseline/current IDs must be disjoint and all four context fields exactly equal. Each failure row references one declared run. Each (run_id,test_id) pair appears at most once, including identical duplicates. Resolve retries/parameterized cases through explicit stable IDs before exporting. This schema does not model passes, skips, executions, multiple concurrent failures within one test or test inventory completeness. A declared run without an event is not a known passing run.

Limits per file: 4,000,000 bytes UTF-8, 5,000 runs, 20,000 failure rows, 5,000 distinct signature groups. Caller-selected regular non-symlink files only; parent symlinks and concurrent changes are not adversarially sandboxed. Exact grouping is by (failure_class, signature). Group order is first baseline occurrence then first current-only occurrence. Witness arrays contain first five event positions on each side, 1-based, with omitted count. Names, signatures, raw logs and paths are not emitted; the first witness on either side lets the caller locate the group's labels. Distinct failing tests and runs are counted per group; group-level distinct tests may overlap and cannot be summed to get totals.

Statuses:
- OBSERVED_CHANGES/1: newly observed or absent-current signatures, or changed affected-test set in a shared signature.
- SAME_SIGNATURE_AND_TEST_SETS/0: nonempty exact signature and per-signature affected-test sets match, even if event or run counts differ.
- INVALID/2: malformed, ambiguous or incomparable input; no partial result.
- REVIEW_EMPTY/3: no failure events in either supplied inventory, not a passing test campaign claim.

No scoring of causality, severity, failure rates, stability or execution completeness. A group not observed in current is only absent from the supplied events, not proven resolved. Same extraction method and context labels are caller declarations, not independently verified equivalence.
