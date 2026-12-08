"""Execute an isolated registered checkpoint with the repository runner."""
import hashlib
import json
from pathlib import Path
import runpy
import subprocess

WORK = Path("/workspace")
OUTPUT = WORK / "output"
BUILD = WORK / "build"
LIB = BUILD / "lin64/gcc/lib"
BUILD_PROOF = Path("/build-proof")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    manifest = Path("/case-input/suite.json")
    suite = json.loads(manifest.read_text())
    source = json.loads(Path("/identity.json").read_text())
    if suite["source_ids"] != [source["source_id"]] or source["verification_status"] != "verified_git":
        raise ValueError("suite source does not match verified build source")
    checkpoint, = suite["checkpoints"]
    executor = Path("/suite_driver.py")
    driver = runpy.run_path(str(executor))
    work = Path("/tmp")
    result = driver["_execute"](checkpoint, case_root=Path("/case-input"), build=BUILD, source=Path("/source"),
                                work=work, draw_runner=Path("/unused"))
    status = driver["checkpoint_status"](result)
    executable = work / (checkpoint["id"] + ".exe")
    dependencies = {}
    if executable.exists():
        linked = subprocess.run(["ldd", str(executable)], check=True, text=True, capture_output=True)
        for line in linked.stdout.splitlines():
            fields = line.split()
            if fields and fields[0].startswith("libTK"):
                if len(fields) < 3 or not fields[2].startswith(str(LIB) + "/"):
                    raise ValueError("checkpoint linked an unlocked kernel library")
                dependencies[fields[0]] = digest(Path(fields[2]))
        if not dependencies:
            raise ValueError("checkpoint linked no locked kernel libraries")
    artifacts = {file.name: digest(file) for file in sorted(OUTPUT.glob("M28492-*.brep"))}
    receipt = {
        "protocol": "registered-cpp-checkpoint-existing-build-v1",
        "source": source,
        "toolchain_id": "occt71-28492-gcc13-o0-tcl86",
        "suite": {"id": suite["id"], "version": suite["version"]},
        "suite_sha256": digest(manifest),
        "checkpoint": {"id": checkpoint["id"], "case": checkpoint["case"], "status": status, **result},
        "case_sha256": digest(Path("/case-input") / checkpoint["case"]),
        "runner_sha256": digest(executor),
        "build_files_sha256": digest(BUILD_PROOF / "build-files.sha256"),
        "build_receipt_sha256": digest(BUILD_PROOF / "build-receipt.json"),
        "linked_libraries_sha256": dependencies,
        "artifacts_sha256": artifacts,
        "model_called": False,
        "authored_inputs_only": True,
    }
    with (OUTPUT / "specialist.json").open("x", encoding="utf-8") as output:
        json.dump(receipt, output, indent=2)
        output.write("\n")
    print(checkpoint["id"], status)
    return 0 if status == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
