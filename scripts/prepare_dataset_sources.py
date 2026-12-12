"""Materialize locked trees in one self-contained shallow repository for kf."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

PROJECT = Path(__file__).resolve().parents[1]
BUNDLE = PROJECT / "benchmarks/occt"
DEPS = PROJECT / "data/dependencies"


def git(repo, *args, **kwargs):
    return subprocess.check_output(["git", "--no-replace-objects", "-c", "protocol.allow=never",
                                    "-C", str(repo), *args], **kwargs)


def collect(repo, commits):
    objects = set()
    for commit in commits:
        tree = git(repo, "rev-list", "--objects", "--no-object-names", "--missing=print",
                   commit + "^{tree}").splitlines()
        if any(line.startswith(b"?") for line in tree):
            raise ValueError(f"incomplete source tree {commit}")
        objects.update(tree)
        objects.add(commit.encode())
    return objects


def prepare(upstream, cache):
    rows = json.loads((BUNDLE / "singles.lock.json").read_text())["singles"]
    sources = {row["source_id"]: row["commit"] for row in rows.values()}
    repositories = {}
    missing = []
    for sid, commit in sources.items():
        preferred = cache / sid
        repo = preferred if preferred.is_dir() else upstream
        try:
            git(repo, "cat-file", "-e", commit + "^{commit}", stderr=subprocess.DEVNULL)
        except subprocess.CalledProcessError:
            missing.append(sid)
            continue
        repositories.setdefault(repo, {})[sid] = commit
    target = DEPS / "occt.git"
    if target.exists():
        raise FileExistsError(target)
    DEPS.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=DEPS) as folder:
        stage = Path(folder)
        git(stage, "init", "--bare", "--quiet")
        refs = {}
        seen = set()
        for repo, mapping in repositories.items():
            objects = collect(repo, mapping.values()) - seen
            if objects:
                with tempfile.TemporaryFile(dir=stage) as pack:
                    subprocess.run(["git", "--no-replace-objects", "-c", "protocol.allow=never",
                                    "-C", str(repo), "pack-objects", "--threads=2", "--quiet", "--stdout"],
                                   input=b"\n".join(objects) + b"\n", stdout=pack, check=True)
                    pack.seek(0)
                    git(stage, "index-pack", "--stdin", stdin=pack)
            seen.update(objects)
            refs.update(mapping)
        (stage / "shallow").write_text("".join(c + "\n" for c in sorted(set(refs.values()))))
        for sid, commit in refs.items():
            git(stage, "update-ref", "refs/heads/" + sid, commit)
        git(stage, "symbolic-ref", "HEAD", "refs/heads/" + next(iter(refs)))
        git(stage, "fsck", "--connectivity-only", "--no-dangling")
        os.rename(stage, target)
    (DEPS / "bin").mkdir(exist_ok=True)
    for row in rows.values():
        issue = BUNDLE / row["issue"]
        profile = json.loads((BUNDLE / row["toolchain"]).read_text())
        for material in json.loads(issue.read_text())["public_materials"]:
            if Path(material).name in profile["executables"].values():
                shutil.copy2(issue.parent / material, DEPS / "bin")
    print(json.dumps({"repository": str(target), "sources": len(refs), "missing": missing}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("cache", type=Path, help="per-source repositories from reconstruction")
    args = parser.parse_args()
    prepare(args.upstream.resolve(), args.cache.resolve())
