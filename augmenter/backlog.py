"""Generate a research augmentation backlog from the checked-in manifests."""
import argparse
from collections import Counter
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "benchmarks/occt"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def build(root=ROOT):
    singles = read(root / "singles.lock.json")["singles"]
    entries = read(root / "evaluation/augmentations.json")["issues"]
    records = {row["issue_id"]: row for row in entries}
    if len(records) != len(entries):
        raise ValueError("duplicate augmentation issue_id")
    result = []
    for issue, lock in sorted(singles.items()):
        suite = read(root / lock["suite"])
        runners = sorted({c["runner"] for c in suite["checkpoints"] if c["category"] == "original"})
        row = records.get(issue)
        admitted = bool(row and (row.get("registered_checkpoints") or
                                 any(c.get("admission") == "registered" for c in row.get("candidates", []))))
        status = "augmentation" if row is None else "validation" if not admitted else "admitted"
        clues = []
        if lock.get("external_bundle"):
            clues.append({"kind": "external_baseline", "detail": lock["external_bundle"]})
        if issue == "occt-github-1738" and row is None:
            clues.append({"kind": "historical_reference_blocker",
                          "detail": "2026-12-17 预检未找到匹配的参考补丁或不同的已记录修复提交"})
        for candidate in (row or {}).get("candidates", []):
            replay = candidate.get("native_replay")
            if replay and "baseline" in replay and replay["baseline"] != candidate.get("baseline"):
                clues.append({"kind": "native_replay_discrepancy", "candidate_id": candidate["id"],
                              "archived_baseline": candidate.get("baseline"),
                              "native_baseline": replay["baseline"],
                              "detail": f"归档基线 {candidate.get('baseline')}，原生重放 {replay['baseline']}。{replay.get('diagnostic', '')}"})
        reasons = dict(sorted(Counter(c.get("admission", "missing") for c in (row or {}).get("candidates", [])).items())) if status == "validation" else {}
        result.append({"issue_id": issue, "status": status, "runners": runners,
                       "suite": lock["suite"], "admission_reasons": reasons, "clues": clues})
    return result


def arguments(parser):
    parser.add_argument("--status", choices=["augmentation", "validation", "admitted", "all"], default="all", help="筛选任务状态")
    parser.add_argument("--runner", choices=["draw_case_v1", "cpp_case_v1"], help="按原始检查点运行器筛选")
    parser.add_argument("--clue", choices=["any", "external_baseline", "historical_reference_blocker", "native_replay_discrepancy"], help="独立筛选问题线索")
    parser.add_argument("--format", choices=["ids", "json", "markdown"], default="markdown", help="选择 ids 时每行一个 ID")
    return parser


def show(args):
    rows = [r for r in build() if (args.status == "all" or r["status"] == args.status)
            and (not args.runner or args.runner in r["runners"])
            and (not args.clue or any(args.clue in ("any", c["kind"]) for c in r["clues"]))]
    if args.format == "ids":
        for row in rows:
            print(row["issue_id"])
    elif args.format == "json":
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    else:
        print("| 题目 | 状态 | 原始运行器 | 未准入原因（数量） | 线索 |\n| --- | --- | --- | --- | --- |")
        for r in rows:
            reasons = "、".join(f"{k}（{v}）" for k, v in r["admission_reasons"].items())
            clues = "。".join(c["detail"] for c in r["clues"]).replace("|", "\\|").replace("\n", " ")
            print(f"| {r['issue_id']} | {r['status']} | {', '.join(r['runners'])} | {reasons} | {clues} |")


def main(argv=None):
    parser = arguments(argparse.ArgumentParser(description="生成单题增强协作任务清单"))
    show(parser.parse_args(argv))


if __name__ == "__main__":
    main()
