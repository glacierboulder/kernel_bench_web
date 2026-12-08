"""Verify the separated-shape tests and reconcile identity and checkpoint coverage."""
import argparse
from collections import Counter
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
BUNDLE = REPO / "benchmarks/occt"
PREVIOUS = HERE.parent / "rollout-v36/ledger.json"
FROZEN = HERE.parent / "rollout-v33/ledger.json"
CASE_PREFIX = "evaluation/cases/version-regressions"
SUPPORT = f"{CASE_PREFIX}/2/case-evidence.hxx"
SPECS = {
    "27274": {
        "source": "occt70-27274-b-66d914e8ea22",
        "case_paths": [f"{CASE_PREFIX}/4/m27274-cylinder-pieces.cxx", SUPPORT],
        "specialist": "cylinder-pieces",
        "verdicts": {"native": "pass", "healthy": "pass", "shifted": "wrong_axis",
                     "wrong-dimensions": "wrong_radius", "missing-material": "wrong_span"},
    },
    "30760": {
        "source": "occt73-30760-b-9324aa2d0db7",
        "case_paths": [f"{CASE_PREFIX}/4/m30760-disjoint-pieces.cxx", SUPPORT],
        "specialist": "disjoint-pieces",
        "verdicts": {"common-ab": "pass", "common-ba": "pass", "phantom-solid": "nonempty_common",
                     "phantom-vertex": "nonempty_common", "native": "pass", "healthy": "pass",
                     "shifted": "wrong_piece_location", "redistributed": "wrong_piece_volume"},
    },
}

_base_spec = importlib.util.spec_from_file_location(
    "coverage_v35", HERE.parent / "rollout-v35/verify_coverage.py")
framework = importlib.util.module_from_spec(_base_spec)
_base_spec.loader.exec_module(framework)
require, read, record = framework.require, framework.read, framework.record


def close(actual, expected, tol=1e-6):
    return math.isclose(actual, expected, rel_tol=0, abs_tol=tol)


def measurements(trace):
    items = re.findall(r"^piece ([01]) volume=(\S+) centre=(\S+),(\S+),(\S+)$", trace, re.M)
    require([k for k, *_ in items] == ["0", "1"], "missing per-solid geometry measurement")
    return [{"volume": float(v), "centre": [float(x), float(y), float(z)]} for _, v, x, y, z in items]


def cylinders(output, traces):
    require(re.search(r"^analytic_gap=200$", output, re.M), "unexpected cylinder separation")
    expected = math.pi * 50**2 * 145
    target_centres = [(0, 0, 72.5), (300, -72.5 / math.sqrt(2), 72.5 / math.sqrt(2))]
    metrics = {"input_analytic_gap": 200}
    for role, trace in traces.items():
        require("inventory solids=2 faces=6" in trace, f"{role}: incorrect topology of control")
        pieces = measurements(trace)
        require(close(pieces[0]["volume"], expected, 1e-3), f"{role}: wrong unchanged first cylinder")
        v2 = math.pi * 50**2 * 100 if role == "missing-material" else expected
        require(close(pieces[1]["volume"], v2, 1e-3), f"{role}: incorrect material of second cylinder")
        dims = [tuple(map(float, r)) for r in re.findall(
            r"^cylinder radius=(\S+) axis_error=(\S+) axial=(\S+),(\S+)$", trace, re.M)]
        require(len(dims) == 2, f"{role}: missing dimensions")
        r, offset, a, b = dims[1]
        if role in {"native", "healthy"}:
            require(all(all(close(m, n) for m, n in zip(item["centre"], centre))
                        for item, centre in zip(pieces, target_centres)), f"{role}: wrong centres")
            require(trace.count("material_caps_and_witnesses=pass") == 2
                    and all(close(u, v) for piece in dims for u, v in zip(piece, (50, 0, 0, 145))),
                    f"{role}: incomplete cylinder proof")
        elif role == "shifted":
            require(close(offset, 25) and close(r, 50) and close(b - a, 145), "shifted cylinder did not form")
        elif role == "wrong-dimensions":
            require(close(r, 55) and close(offset, 0) and close(b - a, 145 * (50/55)**2),
                    "dimensional control did not form")
        else:
            require(close(b - a, 100) and close(r, 50) and close(offset, 0), "short cylinder did not form")
        metrics[role] = {"pieces": pieces, "dimensions": [
            {"radius": p[0], "axis_error": p[1], "axial_range": list(p[2:])} for p in dims]}
    return metrics


def boxes(output, traces):
    require(re.search(r"^analytic_gap=20$", output, re.M), "unexpected box separation")
    targets = {"common-ab": (0, 0, 0, 0), "common-ba": (0, 0, 0, 0),
               "phantom-solid": (1, 6, 12, 8), "phantom-vertex": (0, 0, 0, 1)}
    metrics = {"input_analytic_gap": 20}
    for role, target in targets.items():
        values = re.search(r"^common solids=(\d+) faces=(\d+) edges=(\d+) vertices=(\d+)$",
                           traces[role], re.M)
        require(values is not None and tuple(map(int, values.groups())) == target,
                f"{role}: Common control did not form as intended")
        metrics[role] = dict(zip(("solids", "faces", "edges", "vertices"), target))
    true_centres = [(5, 4, 3), (33, 6.5, 3.5)]
    for role in ("native", "healthy", "shifted", "redistributed"):
        pieces = measurements(traces[role])
        volumes = (540, 150) if role == "redistributed" else (480, 210)
        require(all(close(m["volume"], v) for m, v in zip(pieces, volumes)), f"{role}: wrong piece volumes")
        if role != "redistributed":
            centres = [(5, 4, 3), (33, 8.5, 3.5)] if role == "shifted" else true_centres
            require(all(all(close(x, y) for x, y in zip(m["centre"], p)) for m, p in zip(pieces, centres)),
                    f"{role}: geometry did not form at intended positions")
        metrics[role] = {"pieces": pieces}
    return metrics


def verify_geometry(checkpoint, issue, spec):
    result = checkpoint["result"]
    require(result["compile"]["return_code"] == result["result"]["return_code"] == 0, "probe did not finish")
    output = result["result"]["output_tail"]
    verdicts, traces = framework.parse_trace(output, spec)
    return verdicts, cylinders(output, traces) if issue == "27274" else boxes(output, traces)


def registered_inventory(ledger, *, scope=None):
    frozen = read(FROZEN)
    historical_status = {
        (row["source_id"], suite["suite"], checkpoint): status
        for row in frozen["rows"] for suite in row["registered_suites"]
        for checkpoint, status in suite["rollout_status_by_checkpoint"].items()
    }
    previous_checks = record(FROZEN)
    bundle = framework.validate_bundle(BUNDLE)
    rows = {row["source_id"]: row for row in ledger["rows"]}
    defaults = {
        (row["source_id"], ref["default_suite"]["id"] + "@" + ref["default_suite"]["version"])
        for row in rows.values() for ref in row["groups"]
    }
    archived = {}
    active = {}
    for source, row in rows.items():
        attempt = row["evidence"]
        if isinstance(attempt, dict) and "suite" in attempt:
            active[source, attempt["suite"]] = attempt
        for old in row.get("archived_reference_results", []):
            receipt = REPO / old["receipt"]["path"]
            require(record(receipt) == old["receipt"], f"{source}: archived reference receipt hash")
            old_suite = read(receipt)["suite"]
            ref = old_suite["id"] + "@" + old_suite["version"]
            require((source, ref) in defaults, f"{source}: archived receipt no longer identifies a default suite")
            for name, status in old["regressions"].items():
                archived[source, ref, name] = {"status": status, "receipt": old["receipt"]}
    items = []
    keys = set()
    for key, suite in sorted(bundle["suites"].items()):
        ref = "@".join(key)
        regressions = [check for check in suite["checkpoints"] if check["category"] == "regression"]
        if not regressions:
            continue
        source, = suite["source_ids"]
        attempt = active.get((source, ref))
        if attempt:
            require(len(regressions) == 1, f"{ref}: ambiguous optional acknowledgement")
        for check in regressions:
            k = (source, ref, check["id"])
            require(k not in keys, f"{ref}: duplicate checkpoint identity")
            keys.add(k)
            row = {"source_id": source, "suite": ref, "checkpoint": check["id"],
                   "default_suite": (source, ref) in defaults, "status": "NOT_RUN"}
            if k in historical_status:
                row.update(status=historical_status[k], evidence=previous_checks)
            if attempt:
                require(k not in historical_status, f"{ref}: overlaps a frozen calibration")
                row.update(status=attempt["qualification"], evidence=attempt["formal"])
            if k in archived:
                row["archived_reference"] = archived[k]
            items.append(row)
    require((set(historical_status) | set(archived)) <= keys
            and set(active) <= {k[:2] for k in keys}, "registered entries lost their qualification history")
    if scope is not None:
        require(scope <= keys, "a frozen registration is absent from the current catalog")
        items = [item for item in items if registration_key(item) in scope]
    counts = Counter(item["status"] for item in items)
    return {"schema_version": 1, "frozen_previous": previous_checks, "registered": len(items),
            "counts": dict(counts), "rows": items}


def registration_key(row):
    return row["source_id"], row["suite"], row["checkpoint"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    ledger = framework.build_ledger(previous_path=PREVIOUS, specs=SPECS, evidence_root=HERE, measure=verify_geometry)
    frozen_items = HERE / "registered-items.json"
    # Recheck this batch's immutable scope when later batches append suites.
    scope = {registration_key(r) for r in read(frozen_items)["rows"]} if frozen_items.exists() else None
    items = registered_inventory(ledger, scope=scope)
    serialized = json.dumps(items, indent=2, ensure_ascii=False) + "\n"
    ledger["registered_items"] = {
        "path": (HERE / "registered-items.json").relative_to(REPO).as_posix(),
        "sha256": hashlib.sha256(serialized.encode("utf-8")).hexdigest(),
        "registered": items["registered"], "counts": items["counts"],
    }
    documents = {"registered-items.json": serialized,
                 "ledger.json": json.dumps(ledger, indent=2, ensure_ascii=False) + "\n"}
    for name, content in documents.items():
        destination = HERE / name
        if args.write:
            destination.write_text(content, encoding="utf-8")
        else:
            require(destination.read_bytes() == content.encode("utf-8"), f"{name} differs from bound evidence")
    print(ledger["counts"])
    print("Registered regression items:", items["registered"], items["counts"])


if __name__ == "__main__":
    main()
