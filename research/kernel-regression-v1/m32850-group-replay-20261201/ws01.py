"""Check the retained NG-05T builds and launch the existing isolated runtime."""

import hashlib
import importlib.util
import json
from pathlib import Path
import re
import subprocess

WORK = Path(__file__).resolve().parent
PROJECT = WORK.parent
ARCHIVE = PROJECT.parent / "rollout17.hbEUflhU"
PYROOT = PROJECT.parent / "runtime/py311"
INPUTS = WORK / "inputs"
BIN = "/workspace/build/lin64/clang/bin/DRAWEXE"
LIB = "/workspace/build/lin64/clang/lib"
INC = "/workspace/build/include/opencascade"
PROJECTION = WORK / "projection.json"
REFERENCE_TREE = "d48e73eb8ad378ef637c25b2b69d7eed6324f4f23f8c02763770d706249ce8bc"
REFERENCE_PATCH = "e969460acfdd3e2fd9eba551bf6e4410e3b72615b60f2ad30956c348dce6423d"
IDENTITIES = {
    "baseline": ("uv", "bcd0cdbef9ff8ab2a45b270472afddd730b878f8418aec755048e36cfa49f1a9",
                 "3c1d80b60bc4dfbdb0863c59a0b78f83508c6a834d3c5250f9d06c199739e20a"),
    "reference": ("uv-reference", "6809358c8d1ca74f366d0c52864a1445adcb43e838069e99baac47fc5af68f11",
                  "db878022c75a086b855ddc21d0ba5f60510d8cb1a358ab9f1fed1f03cca1c2f2"),
}


def sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def save(path, record):
    with path.open("x") as stream:
        json.dump(record, stream, indent=2, allow_nan=False)
        stream.write("\n")


def checked(item):
    path = PROJECT / item["path"]
    assert path.resolve(strict=True).is_relative_to(PROJECT) and sha(path) == item["sha256"], path
    return path


def build_info(role, projection, tree_check=True):
    name, identity_sha, runtime_sha = IDENTITIES[role]
    record = ARCHIVE / "receipts" / name
    identity, runtime = record / "identity.json", record / "runtime.json"
    assert sha(identity) == identity_sha and sha(runtime) == runtime_sha
    data, manifest = load(identity), load(runtime)
    source, build = ARCHIVE / f"{name}-source", ARCHIVE / f"{name}-build"
    lock = projection["source_lock"]
    if role == "baseline":
        assert data["source_commit"] == lock["commit"]
        assert data["observed_tree"] == lock["materialized_tree_sha256"]
        assert data["source"] == str(source) and data["build"] == str(build)
        tree = data["observed_tree"]
    else:
        assert data["before"] == lock["materialized_tree_sha256"]
        assert data["after"] == REFERENCE_TREE and data["patch"] == REFERENCE_PATCH
        tree = data["after"]
    if tree_check:
        from backend.source_cache import tree_sha256
        assert tree_sha256(source) == tree
    assert manifest["toolchain"] == lock["toolchain"]
    assert sha(build / "CMakeCache.txt") == manifest["cache_sha256"]
    assert sha(build / "lin64/clang/bin/DRAWEXE") == manifest["drawexe"]
    installed = {path.name: sha(path) for path in sorted((build / "lin64/clang/lib").glob("libTK*.so"))}
    assert installed == manifest["libraries"]
    return {"role": role, "source": str(source), "tree_sha256": tree, "build": str(build),
            "identity_receipt_sha256": identity_sha, "runtime_receipt_sha256": runtime_sha,
            "toolkits": installed, "cache_sha256": manifest["cache_sha256"],
            "draw_sha256": manifest["drawexe"], "compiler": manifest["compiler"]}


def isolated(record, output, command):
    path = ARCHIVE / "sandbox_v3.py"
    assert sha(path) == "13993a66eab78dac44a74755dec6f92ed033d50cdb2d08caa059668b02622dd9"
    spec = importlib.util.spec_from_file_location("archived_sandbox", path)
    engine = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(engine)
    engine.D = WORK
    return engine.sandbox("uv", Path(record["source"]), Path(record["build"]), output, command)


def run(argv, output, label, timeout):
    result = subprocess.run(argv, text=True, capture_output=True, timeout=timeout)
    save(output / (label + ".process.json"), {"exit": result.returncode, "stdout": result.stdout,
                                             "stderr": result.stderr})
    return result


def actual_libs(record, output, trace_prefix, expected_binary):
    trace, = [path for path in output.glob(trace_prefix + ".*")
              if any(expected_binary in line for line in path.read_text().splitlines()
                     if "transferring control:" in line)]
    binaries = {}
    for path in set(re.findall(r"calling init:\s*(/\S+)", trace.read_text())):
        if path.startswith(LIB + "/"):
            name = Path(path).name
            real = Path(record["build"]) / "lin64/clang/lib" / name
            assert sha(real) == record["toolkits"][name.split(".so")[0] + ".so"], path
        elif path.startswith("/py/"):
            real = PYROOT / path.removeprefix("/py/")
        else:
            assert path.startswith(("/lib/", "/lib64/", "/usr/lib/", "/usr/lib64/")), path
            assert not Path(path).name.startswith("libTK"), path
            real = Path(path)
        binaries[path] = sha(real)
    assert any("libTKBRep.so" in path for path in binaries)
    return {"trace": trace.name, "trace_sha256": sha(trace), "libraries": dict(sorted(binaries.items()))}
