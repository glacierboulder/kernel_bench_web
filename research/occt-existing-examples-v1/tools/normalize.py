"""Describe existing OCCT examples. This tool reads data; it never runs the examples."""
import argparse
import hashlib
import json
import re
import sys
import zipfile
from collections import Counter
from pathlib import Path, PurePosixPath


ROOT = Path(__file__).resolve().parents[1]
FORMAT = "occt-existing-examples/v1"
GEOMETRY_FILES = {".brep", ".brp", ".draw", ".rle", ".step", ".stp", ".iges", ".igs"}


def serialized(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def rel(name):
    if not isinstance(name, str) or not name or "\\" in name or ":" in name or name.startswith("/"):
        raise ValueError(f"not a bundle-relative filename: {name!r}")
    if any(p in {"", ".", ".."} for p in name.split("/")):
        raise ValueError(f"not a normalized bundle path: {name}")
    return name


class Bundle:
    def __init__(self, path):
        self.path = Path(path).resolve()
        self.cache = {}
        self.zip = None
        if self.path.is_dir():
            choices = [d for d in (self.path, self.path / "benchmarks/occt") if (d / "catalog.json").is_file()]
            if len(choices) != 1:
                raise ValueError("supply the repository root or its benchmarks/occt directory")
            self.path = choices[0]
        else:
            self.zip = zipfile.ZipFile(self.path)
            roots = [n for n in self.zip.namelist() if re.fullmatch(r"(?:[^/]+/)?benchmarks/occt/catalog\.json", n)]
            if len(roots) != 1:
                self.zip.close()
                raise ValueError("cannot identify the top-level OCCT catalog in the ZIP")
            self.prefix = roots[0].removesuffix("catalog.json")

    def __enter__(self):
        return self

    def __exit__(self, *_):
        if self.zip:
            self.zip.close()

    def open(self, name):
        name = rel(name)
        if self.zip:
            try:
                return self.zip.open(self.prefix + name)
            except KeyError as e:
                raise ValueError(f"missing original asset: {name}") from e
        resolved = (self.path / name).resolve()
        if not resolved.is_relative_to(self.path) or not resolved.is_file():
            raise ValueError(f"missing or out-of-bundle asset: {name}")
        return resolved.open("rb")

    def read(self, name):
        with self.open(name) as f:
            return f.read()

    def json(self, name):
        return json.loads(self.read(name))

    def ref(self, name):
        if name not in self.cache:
            h = hashlib.sha256()
            size = 0
            with self.open(name) as f:
                for block in iter(lambda: f.read(1024 * 1024), b""):
                    h.update(block)
                    size += len(block)
            self.cache[name] = {"path": name, "sha256": h.hexdigest(), "bytes": size}
        return self.cache[name]


def collect_inputs(bundle, cp, support, source):
    """Keep ordered argv separate from files read relative to an existing case."""
    opts = cp["runner_options"]
    args = [bundle.ref(x) for x in opts.get("inputs", [])]
    fixtures = {f["path"]: f for f in args if PurePosixPath(f["path"]).suffix.lower() in GEOMETRY_FILES}
    if cp["runner"] == "draw_case_v1":
        # All file-based DRAW inputs in this locked set use one of these two literal joins.
        restore = re.compile(r"^\s*restore\s+\[file join (?:\[file dirname \[info script\]\]|\$here) ([^\]]+)\]")
        for line in source.splitlines():
            if not re.match(r"^\s*restore\s", line):
                continue
            match = restore.search(line)
            if not match:
                raise ValueError(f"unmapped file operand in {cp['case']}: {line}")
            parts = match[1].split()
            if not all(re.fullmatch(r"[\w.\-]+", part) for part in parts):
                raise ValueError(f"nonliteral fixture in {cp['case']}")
            path = str(PurePosixPath(cp["case"]).parent.joinpath(*parts))
            fixtures[path] = bundle.ref(path)
    else:
        for path in support:
            p = PurePosixPath(path)
            if p.suffix.lower() in GEOMETRY_FILES and f'"{p.name}"' in source:
                fixtures[path] = bundle.ref(path)
    return args, list(fixtures.values())


def canonical_tolerance(t):
    if t is None:
        return None
    if type(t) in (float, int):
        # The scalar tolerances in the reviewed DRAW profiles reject abs(error) > t.
        return {"metric": "absolute_error", "comparison": "<=", "value": t}
    if set(t) == {"kind", "operator", "value"}:
        metric = "absolute_error" if t["kind"] == "absolute" else t["kind"]
        t = {"metric": metric, "comparison": t["operator"], "value": t["value"]}
    if set(t) != {"metric", "comparison", "value"} or t["comparison"] not in {"<", "<=", "reject_if_gt"}:
        raise ValueError(f"unknown tolerance contract: {t}")
    return t


def anchored_checks(checks, source, entrypoint=None):
    result = []
    seen = set()
    lines = source.splitlines()
    window = None
    if isinstance(entrypoint, str):
        start = next((i for i, t in enumerate(lines) if re.search(
            r"^\s*TEST\s*\([^,]+,\s*" + re.escape(entrypoint) + r"\s*\)", t)), None)
        if start is not None:
            end = next((i for i in range(start + 1, len(lines))
                        if re.match(r"^\s*(TEST\s*\(|int main\s*\()", lines[i])), len(lines))
            window = (start + 1, end)
    for spec in checks:
        key = spec["id"]
        anchors = (spec["anchor"], *spec.get("extra_anchors", ()))
        if not re.fullmatch(r"[a-z][a-z0-9_]*", key) or key in seen:
            raise ValueError(f"invalid or duplicated check id: {key}")
        if not all(a and "\n" not in a for a in anchors) or not spec["label"] or spec["expected"] is None:
            raise ValueError(f"missing check definition: {key}")
        seen.add(key)
        numbers = set()
        for anchor in anchors:
            hits = [i for i, line in enumerate(lines, 1) if anchor in line]
            if not hits:
                raise ValueError(f"source evidence not found for {key}: {anchor!r}")
            if window:
                hits = [i for i in hits if window[0] <= i <= window[1]] or hits
            numbers.update(hits)
        result.append({"id": key, "label": spec["label"], "expected": spec["expected"],
                       "tolerance": canonical_tolerance(spec.get("tolerance")), "when": spec.get("when"),
                       "evidence_lines": sorted(numbers), "actual": None})
    return result


def profile(issue, cp, source):
    if cp["runner"] == "draw_case_v1":
        from profiles_draw import describe
    elif cp["runner"] == "cpp_case_v1":
        if issue.startswith("occt-github-"):
            from profiles_github import describe
        else:
            from profiles_numeric import describe
    else:
        raise ValueError(f"unrecognized runner: {cp['runner']}")
    return describe(issue, cp, source)


def convert(bundle, spec, catalog, groups, locks):
    suitepath, iid = spec["suite"], spec["issue"]
    s = bundle.json(suitepath)
    if (s["id"], s["version"], suitepath) not in catalog["suites"]:
        raise ValueError(f"{iid}: selected suite not registered")
    group_set = groups[(s["id"], s["version"])]
    if len(group_set) != 1:
        raise ValueError(f"{iid}: ambiguous task reference")
    gp, g = group_set[0]
    if g["kind"] != "single" or len(g["members"]) != 1 or g["members"][0]["issue_id"] != iid:
        raise ValueError(f"{iid}: not a matching single issue task")
    iv = g["members"][0]["issue_version"]
    ip = catalog["issues"][(iid, iv)]
    issue = bundle.json(ip)
    lock = locks[g["source_id"]]
    if (issue["id"], issue["version"], issue["source_id"]) != (iid, iv, g["source_id"]):
        raise ValueError(f"{iid}: issue/source lock mismatch")
    if g["source_id"] not in s["source_ids"] or g["id"] not in s["group_ids"]:
        raise ValueError(f"{iid}: suite/task mismatch")
    support = s.get("support_files", [])
    output = {"format": FORMAT, "audience": "evaluator_only",
              "issue": {"id": iid, "version": iv, "title": issue["title"], "manifest": bundle.ref(ip)},
              "task": {"id": g["id"], "version": g["version"], "manifest": bundle.ref(gp)},
              "source": {"id": lock["source_id"], "commit": lock["commit"],
                         "tree_sha256": lock["materialized_tree_sha256"], "toolchain_id": lock["toolchain"],
                         "toolchain_manifest": bundle.ref(f"toolchains/{lock['toolchain']}.json")},
              "suite": {"id": s["id"], "version": s["version"], "manifest": bundle.ref(suitepath),
                        "support_files": [bundle.ref(p) for p in support]}, "examples": []}
    old = s["checkpoints"]
    if len({x["id"] for x in old}) != len(old) or any(x["issue_id"] != iid for x in old):
        raise ValueError(f"{iid}: ambiguous checkpoint identity")
    counts = Counter(x["category"] for x in old)
    if counts != Counter(spec["counts"]):
        raise ValueError(f"{iid}: category distribution changed: {counts}")
    originals = [x["case"] for x in old if x["category"] == "original"]
    if originals != [spec["original"]]:
        raise ValueError(f"{iid}: original entrypoint mismatch")
    for cp in old:
        try:
            source = bundle.read(cp["case"]).decode("utf-8-sig")
            data = profile(iid, cp, source)
            args, fixtures = collect_inputs(bundle, cp, support, source)
            checks = anchored_checks(data["checks"], source, data["parameters"].get("entrypoint"))
            if (not checks) != (iid == "occt-544"):
                raise ValueError("missing or invented checks; examine case")
            ex = {"id": cp["id"], "category": cp["category"], "visibility": cp["visibility"],
                  "required": cp["required"], "input": {"program": bundle.ref(cp["case"]),
                  "argument_files": args, "fixtures": fixtures, "parameters": data["parameters"]},
                  "runner": {"id": cp["runner"], "oracle": cp["oracle"],
                             "timeout_seconds": cp["timeout_seconds"], "options": cp["runner_options"]},
                  "spec_status": "documented" if checks else "no_geometry_oracle",
                  "checks": checks, "notes": data["notes"], "run_status": "not_run"}
            output["examples"].append(ex)
        except (ValueError, KeyError, TypeError) as e:
            raise ValueError(f"{iid}/{cp['id']}: {e}") from e
    return output


def review_list(packs):
    content = ["# 40 道 OCCT 题现有样例核验清单", "",
               "本表是评测端核验材料，不记录实验成绩。点击题号查看中文明细：输入文件、每条原判据、容差和源码行号。JSON 列供脚本读取。",
               "", "建议先看 [25242 的四种情形](样例明细.md#occt-25242)、[23214 的 C++ 判据](样例明细.md#occt-23214)、[544 的判据空缺](样例明细.md#occt-544)。", "",
               "| 题号 | 原运行方式 | 原例 | 邻域 | 对照 | 题目与例外 | 数据 |",
               "|---|---|---:|---:|---:|---|---|"]
    for path, data in packs.items():
        counts = Counter(e["category"] for e in data["examples"])
        runner = data["examples"][0]["runner"]["id"]
        label = "C++" if runner == "cpp_case_v1" else "DRAW"
        issue = data["issue"]
        comment = issue["title"].replace("|", "\\|")
        if issue["id"] == "occt-544":
            comment += "。仅有结束标记，没有几何判据；待确认。"
        content.append(f"| [{issue['id']}](样例明细.md#{issue['id']}) | {label} | {counts['original']} | "
                       f"{counts['neighborhood']} | {counts['regression']} | {comment} | [JSON]({path}) |")
    return "\n".join(content) + "\n"


def review_details(packs):
    kinds = {"original": "原例", "neighborhood": "邻域", "regression": "对照"}
    meters = {"absolute_error": "绝对误差", "relative_to_expected": "相对误差",
              "euclidean_distance": "点间距离", "vector_difference_norm": "向量差的模"}

    def show(v):
        if type(v) is bool:
            return "是" if v else "否"
        s = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
        return s.replace("|", "\\|").replace("\n", " ")

    lines = ["# 159 项样例核验明细", "", "评测端使用。下表均为原脚本要求，不是实测成绩。"
             "行号在该样例的入口文件内，从 1 起；输入的完整参数、文件指纹及运行器设置见各题 JSON。"]
    for path, p in packs.items():
        issue = p["issue"]
        lines += ["", f"## {issue['id']}", "", f"{issue['title']}　[统一数据]({path})"]
        for e in p["examples"]:
            inp = e["input"]
            lines += ["", f"### {kinds[e['category']]}：{e['id']}", "", f"原入口：`{inp['program']['path']}`。"]
            if inp["fixtures"]:
                lines.append("几何输入：" + "、".join("`" + f["path"] + "`" for f in inp["fixtures"]) + "。")
            if e["checks"]:
                lines += ["", "| 判什么 | 原预期 | 原容差 | 适用条件 | 源码行 |",
                          "|---|---|---|---|---:|"]
                for c in e["checks"]:
                    t = c["tolerance"]
                    if not t:
                        tol = "见原预期"
                    elif t["comparison"] == "reject_if_gt":
                        tol = f"仅在{meters[t['metric']]} > {show(t['value'])} 时拒绝"
                    else:
                        tol = f"{meters[t['metric']]} {t['comparison']} {show(t['value'])}"
                    rows = "、".join(map(str, c["evidence_lines"]))
                    lines.append(f"| {show(c['label'])} | {show(c['expected'])} | {tol} | "
                                 f"{show(c['when']) if c['when'] else ''} | {rows} |")
            else:
                lines += ["", "**没有原始几何判据；未补造预期。**"]
            if e["notes"]:
                lines += [""] + ["- " + n for n in e["notes"]]
    return "\n".join(lines) + "\n"


def pack(bundle, scope):
    if bundle.ref("catalog.json")["sha256"] != scope["catalog_sha256"]:
        raise ValueError("catalog differs from the frozen source specified in scope.json")
    cat = bundle.json("catalog.json")
    catalog = {"suites": {(x["id"], x["version"], x["path"]) for x in cat["evaluation_suites"]},
               "issues": {(x["id"], x["version"]): x["path"] for x in cat["issues"]}}
    wanted = {r["suite"] for r in scope["issues"]}
    wanted_keys = {(x["id"], x["version"]) for x in cat["evaluation_suites"] if x["path"] in wanted}
    groups = {}
    for row in cat["groups"]:
        g = bundle.json(row["path"])
        k = g["evaluation_suite"]
        if (k["id"], k["version"]) in wanted_keys:
            groups.setdefault((k["id"], k["version"]), []).append((row["path"], g))
    locks = {x["source_id"]: x for x in bundle.json("sources.lock.json")["sources"]}
    outputs = {}
    items = []
    total, runners = Counter(), Counter()
    for spec in scope["issues"]:
        p = convert(bundle, spec, catalog, groups, locks)
        file = f"cases/{p['issue']['id']}.json"
        if file in outputs:
            raise ValueError(f"duplicate issue in scope: {file}")
        outputs[file] = p
        count = Counter(x["category"] for x in p["examples"])
        total.update(count)
        runner = p["examples"][0]["runner"]["id"]
        runners[runner] += 1
        items.append({"id": p["issue"]["id"], "title": p["issue"]["title"], "file": file,
                      "counts": dict(count), "runner": runner, "manifest_sha256": sha(serialized(p))})
    review = review_list(outputs)
    outputs["样例明细.md"] = review_details(outputs)
    outputs["核验清单.md"] = review
    outputs["index.json"] = {"format": FORMAT, "audience": "evaluator_only", "run_status": "not_run",
                             "source_catalog": bundle.ref("catalog.json"), "source_lock": bundle.ref("sources.lock.json"),
                             "scope_sha256": sha(serialized(scope)), "issue_count": len(items),
                             "example_count": sum(total.values()), "by_category": dict(total),
                             "issues_by_runner": dict(runners), "issues": items}
    return outputs


def compare_outputs(dest, wanted):
    errors = []
    for path, content in wanted.items():
        target = dest / path
        if not target.is_file() or target.read_bytes() != content:
            errors.append(f"missing or changed: {path}")
    for path in (dest / "cases").glob("*.json"):
        if path.relative_to(dest).as_posix() not in wanted:
            errors.append(f"unexpected issue: {path.name}")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True, help="original ZIP or OCCT bundle directory")
    parser.add_argument("--write", action="store_true", help="regenerate files (default: compare only)")
    args = parser.parse_args()
    scope = json.loads((ROOT / "scope.json").read_text(encoding="utf-8"))
    if args.source.is_file():
        with args.source.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != scope["archive_sha256"]:
                raise ValueError("archive SHA-256 does not match the reviewed ZIP")
    with Bundle(args.source) as bundle:
        data = pack(bundle, scope)
    files = {path: v.encode("utf-8") if isinstance(v, str) else serialized(v) for path, v in data.items()}
    if args.write:
        (ROOT / "cases").mkdir(exist_ok=True)
        for path, content in files.items():
            (ROOT / path).write_bytes(content)
    errors = compare_outputs(ROOT, files)
    if errors:
        raise ValueError("; ".join(errors))
    idx = data["index.json"]
    print(f"Static format verification: {idx['issue_count']} issues, {idx['example_count']} examples. "
          "Original assets compared; no benchmark executed.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, FileNotFoundError, zipfile.BadZipFile) as exc:
        sys.exit(str(exc))
