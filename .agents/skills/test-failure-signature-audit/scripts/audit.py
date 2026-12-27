#!/usr/bin/env python3
"""Compare declared failure-only signature inventories without parsing logs."""
import argparse
import json
import os
from pathlib import Path
import stat
import sys
import unicodedata

MAX_BYTES = 4_000_000
MAX_ROWS = 20_000
MAX_RUNS = 5000
MAX_GROUPS = 5000
MAX_WITNESSES = 5


class Invalid(ValueError):
    pass


def unique_object(pairs):
    obj = {}
    for k, v in pairs:
        if k in obj:
            raise Invalid("duplicate JSON field")
        obj[k] = v
    return obj


def reject_constant(_):
    raise Invalid("nonfinite JSON constant")


def load(path):
    p = Path(path)
    if not p.is_file() or p.is_symlink():
        raise Invalid("expected regular non-symlink file")
    with p.open("rb") as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
            raise Invalid("expected regular file")
        data = f.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise Invalid("input too large")
    return json.loads(data.decode("utf-8"), object_pairs_hook=unique_object,
                      parse_constant=reject_constant)


def fields(obj, names):
    if not isinstance(obj, dict) or set(obj) != set(names):
        raise Invalid("unexpected or missing fields")


def token(s, limit=160):
    if (not isinstance(s, str) or not 1 <= len(s) <= limit or
        any(c.isspace() or unicodedata.category(c) in ("Cc", "Cs") for c in s)):
        raise Invalid("invalid token")
    return s


def array(value, bound, nonempty=False):
    if not isinstance(value, list) or len(value) > bound or (nonempty and not value):
        raise Invalid("invalid array")
    return value


def context(value):
    names = ("project", "suite", "configuration", "signature_method")
    fields(value, names)
    return tuple(token(value[k]) for k in names)


def read_inventory(doc):
    fields(doc, ("schema", "context", "runs", "failures"))
    if doc["schema"] != "failure-signatures-v1":
        raise Invalid("unknown schema")
    ctx = context(doc["context"])
    runs = {}
    for i, run in enumerate(array(doc["runs"], MAX_RUNS, True), 1):
        run = token(run)
        if run in runs:
            raise Invalid("duplicate run ID")
        runs[run] = i
    groups = {}
    observed = set()
    all_tests = set()
    for i, row in enumerate(array(doc["failures"], MAX_ROWS), 1):
        fields(row, ("run_id", "test_id", "failure_class", "signature"))
        run = token(row["run_id"])
        test = token(row["test_id"], 300)
        kind = token(row["failure_class"])
        signature = token(row["signature"], 300)
        if run not in runs:
            raise Invalid("unknown run ID")
        if (run, test) in observed:
            raise Invalid("ambiguous duplicate run/test result")
        observed.add((run, test))
        all_tests.add(test)
        group = groups.setdefault((kind, signature),
                                  {"rows": [], "tests": set(), "runs": set()})
        if len(groups) > MAX_GROUPS:
            raise Invalid("too many distinct signatures")
        group["rows"].append(i)
        group["tests"].add(test)
        group["runs"].add(run)
    return ctx, runs, groups, all_tests


def group_summary(group):
    if group is None:
        return {"events": 0, "distinct_tests": 0, "distinct_runs": 0,
                "first_failure_rows": [], "witness_rows_omitted": 0}
    return {"events": len(group["rows"]), "distinct_tests": len(group["tests"]),
            "distinct_runs": len(group["runs"]),
            "first_failure_rows": group["rows"][:MAX_WITNESSES],
            "witness_rows_omitted": max(0, len(group["rows"])-MAX_WITNESSES)}


def audit(baseline, current):
    bc, br, bg, bt = read_inventory(baseline)
    cc, cr, cg, ct = read_inventory(current)
    if bc != cc or br.keys() & cr.keys():
        raise Invalid("incomparable context or overlapping cohort run IDs")
    # Key order follows baseline first-seen groups, then current-only groups.
    keys = list(bg) + [k for k in cg if k not in bg]
    groups = []
    new_count = retired_count = shared_count = 0
    changed_test_count = 0
    for key in keys:
        b, c = bg.get(key), cg.get(key)
        if b is None:
            status = "newly_observed"
            new_count += 1
        elif c is None:
            status = "not_observed_current"
            retired_count += 1
        else:
            status = "observed_in_both"
            shared_count += 1
        btests = b["tests"] if b else set()
        ctests = c["tests"] if c else set()
        if b and c and btests != ctests:
            changed_test_count += 1
        groups.append({"status": status, "baseline": group_summary(b),
                       "current": group_summary(c),
                       "tests_observed_both": len(btests & ctests),
                       "tests_observed_baseline_only": len(btests-ctests),
                       "tests_observed_current_only": len(ctests-btests)})
    if not keys:
        status, code = "REVIEW_EMPTY", 3
    elif new_count or retired_count or changed_test_count:
        status, code = "OBSERVED_CHANGES", 1
    else:
        status, code = "SAME_SIGNATURE_AND_TEST_SETS", 0
    result = {
        "status": status, "cohorts": {
            "baseline": {"declared_runs": len(br), "failure_events": len(baseline["failures"]),
                         "distinct_failing_tests": len(bt), "distinct_signatures": len(bg)},
            "current": {"declared_runs": len(cr), "failure_events": len(current["failures"]),
                        "distinct_failing_tests": len(ct), "distinct_signatures": len(cg)}},
        "newly_observed_signatures": new_count, "not_observed_current_signatures": retired_count,
        "signatures_observed_in_both": shared_count,
        "shared_signatures_with_changed_affected_test_sets": changed_test_count,
        "distinct_failing_tests_observed_both": len(bt & ct),
        "distinct_failing_tests_baseline_only": len(bt-ct),
        "distinct_failing_tests_current_only": len(ct-bt),
        "groups": groups,
        "scope": "failure-only observation comparison, not failure rate or cause"
    }
    return result, code


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline")
    p.add_argument("current")
    args = p.parse_args()
    try:
        result, code = audit(load(args.baseline), load(args.current))
    except (OSError, ValueError, UnicodeError, RecursionError, OverflowError):
        result, code = {"status": "INVALID", "reason": "malformed, ambiguous, incomparable or unreadable inventories"}, 2
    print(json.dumps(result, sort_keys=True, indent=2, ensure_ascii=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
