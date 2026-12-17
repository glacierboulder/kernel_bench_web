"""Run a generated DRAW batch on the public baseline or paired builds."""

import argparse
import json
from pathlib import Path
import re
import socket


def diagnostic_readings(reading, declared):
    eligible = {item['name'] for item in reading.get('measurements', []) if item.get('eligible')}
    return {name: value for observation in reading.get("observations", [])
            for name, value in observation.items() if name not in declared and name not in eligible}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("strategy", type=Path, nargs="?", help="Python batch generator or declarative strategy JSON")
    parser.add_argument("--paired", action="store_true", help="Run the Python generator on BASE and PATCH")
    parser.add_argument("--submit", nargs="+", metavar="ID", help="Write the final report from a trial hash and optional sample IDs")
    parser.add_argument("--expect", type=json.loads, help='Assertions for submission, e.g. {"curves":2}')
    parser.add_argument("--basis", help="Independent reason for the expectation")
    parser.add_argument("--inspect", nargs=2, metavar=("TRIAL_SHA256", "SAMPLE_ID"))
    parser.add_argument("--side", choices=("baseline", "patched"), default="baseline")
    args = parser.parse_args()
    if args.submit:
        trial, *samples = args.submit
        test = {"id": "geometry", "trial_sha256": trial, "timeout_ms": 30000}
        if samples:
            test["selected_sample_ids"] = samples
        if args.expect is not None:
            if not isinstance(args.expect, dict) or not args.expect or not args.basis:
                parser.error("--expect requires named expected values and --basis")
            test.update(observations=[{"name": name, **(value if isinstance(value, dict) else {"expected": value})}
                                      for name, value in args.expect.items()],
                        expected_behavior=args.basis, oracle_rationale=args.basis)
        report = {"schema_version": "kernforge.exchange.v1", "role": "test_augmenter",
                  "status": "tests_proposed", "summary": args.basis or "Replay the selected measured samples.",
                  "tests": [test]}
        payload = {"submit": report}
    elif args.inspect:
        trial, sample = args.inspect
        payload = {"inspect": {"trial_sha256": trial, "sample_id": sample, "side": args.side}}
    elif args.strategy:
        folder = args.strategy.parent

        def read(name, limit):
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", name):
                raise ValueError("expected a sibling filename")
            with (folder / name).open(encoding="utf-8") as stream:
                text = stream.read(limit + 1)
            if len(text.encode()) > limit:
                raise ValueError("strategy file exceeds its byte limit")
            return text

        if args.strategy.suffix == ".py":
            strategy = {"schema_version": "kernforge.draw-strategy.v1", "kind": "tcl",
                        "mode": "paired" if args.paired else "baseline",
                        "generator": args.strategy.name, "sampling_seed": 0,
                        "relationship": "See generator and sample parameters.", "selection": "Generator output."}
        else:
            strategy = json.loads(read(args.strategy.name, 65536))
        payload = {"strategy": strategy}
        if strategy.get("kind") != "tcl":
            payload["seed"] = json.loads(read(strategy["seed_plan"], 65536))
        if "generator" in strategy:
            payload["generator"] = read(strategy["generator"], 32768)
    else:
        parser.error("provide a strategy file or --inspect")
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(45)
        client.connect("/workspace/draw-generator-preview.sock")
        client.settimeout(None)
        client.sendall(json.dumps(payload, ensure_ascii=False).encode() + b"\n")
        with client.makefile("r", encoding="utf-8") as reply:
            response = json.loads(reply.readline(4 * 1024 * 1024))
    if args.submit and "result" in response:
        Path("/workspace/output/result.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(response["result"], ensure_ascii=False))
        print("Saved /workspace/output/result.json; independent replay and oracle review still apply.")
    elif args.strategy and args.strategy.suffix == ".py" and "result" in response:
        result = response["result"]
        print("trial", result["trial_sha256"])
        for row in result["results"]:
            summary = {"id": row["test_id"], "parameters": row["parameters"]}
            for side in ("baseline", "patched"):
                if side not in row:
                    continue
                reading = row[side]
                summary[side] = {"input": reading["input_status"], "execution": reading["execution_status"],
                                 "geometry": reading.get("geometry_status", "unknown"),
                                 "readings": {a.get("name", a["kind"]): a["observed"] for a in reading.get("assertions", [])}}
                if "measurements" in reading:
                    summary[side]["measurements"] = reading["measurements"]
                diagnostic = diagnostic_readings(reading, summary[side]["readings"])
                if diagnostic:
                    summary[side]["diagnostic_only"] = diagnostic
                if reading.get("reason"):
                    summary[side]["reason"] = reading["reason"]
                if reading["input_status"] != "pass":
                    summary[side]["checks"] = reading.get("preconditions", [])
            summary["comparison"] = row.get("comparison", {})
            if "input_difference" in row:
                summary["input_difference"] = row["input_difference"]
            print(json.dumps(summary, ensure_ascii=False))
    else:
        print(json.dumps(response, ensure_ascii=False))
    return int("error" in response)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(json.dumps({"error": str(error)}))
        raise SystemExit(1)
