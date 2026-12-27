"""Frozen-input D308 branch oracle. Lengths in BREP units."""

import collections
import hashlib
import math
import os
import re
import tempfile
from bisect import bisect_right
from fractions import Fraction as Q
from math import cos, dist, hypot, sin, sqrt
from pathlib import Path


def require(ok):
    if not ok:
        raise ValueError("Invalid or unsupported D308 probe data")


# Units and support definition are fixed from B55 inputs, not fitted to candidate endpoints.
AX, AY, Z = -31.35044670105, 11.99999904633, 38.50001144409
BX, BY, R = -32.0184173584, -4.768371582031e-7, 13.999999523167158
AXIS = (-8.5830688473388464e-06, 0.99999999996316546)
T = 0.003
EPS = 1.0e-9
REFPAD = 5.0e-7
END = 1.0e-4
SUPPORT = 1.0e-4
TUBE = T / 6
EXPAND = 4 * T
XHI = BX + 0.66795349121 + EXPAND - AX


def deficit(t, r):
    return t * t / (r + sqrt(r * r - t * t))


def shift(d, r):
    return sqrt(max(0.0, d * (2 * r - d)))


SOUTH = -shift(deficit(XHI, 2.0), R)
NORTH = EXPAND
SLIVER = shift(deficit(2 * AXIS[0], 2.0), R)
require(abs(AY + 2 - (BY + R)) < 1.0e-14 and hypot(2 * AXIS[0], SLIVER) + REFPAD < END)


def ref(z):
    d = deficit(z, R)
    return AX + shift(d, 2.0), AY + 2 - d, Z + z


def uv1(u, v):
    a, b = AXIS
    return (
        AX + 2 * (a * cos(u) + b * sin(u)),
        AY + 2 * (b * cos(u) - a * sin(u)),
        Z + v,
    )


def uv2(u, v):
    return (BX + v, BY + R * cos(u), Z + R * sin(u))


def parse(text):
    lines = iter(text.splitlines())
    for gold in (
        [
            0,
            1.04720550492415,
            -11.5,
            0,
            T,
            2,
            AX,
            AY,
            Z,
            *AXIS,
            0,
            AXIS[1],
            -AXIS[0],
            0,
            0,
            0,
            1,
        ],
        [0, 2 * math.pi, 0, 0.66795349121, T, R, BX, BY, Z, 0, 1, 0, 0, 0, 1, 1, 0, 0],
    ):
        tok = next(lines).split()
        require(tok[0] == "face")
        p = list(map(float, tok[1:]))
        require(len(p) == len(gold) and dist(gold, p) < 1e-12)
    tag, n, tol = next(lines).split()
    branches = []
    require(tag == "result" and 1 <= int(n) <= 128)
    for _ in range(int(n)):
        fields = []
        basis = None
        for dim in (3, 2, 2):
            c, p, m, k = next(lines).split()
            require(c == "curve")
            p, m, k = map(int, (p, m, k))
            knots = []
            require(1 <= p <= 12 and p < m <= 1024 and 2 <= k <= m)
            for j in range(k):
                u, mult = next(lines).split()
                require(1 <= int(mult) <= p + 1)
                knots.extend([Q(float(u))] * int(mult))
            require(len(knots) == p + m + 1 and knots == sorted(knots))
            require(knots.count(knots[0]) == knots.count(knots[-1]) == p + 1)
            require(knots[0] == 0 and knots[-1] == 1)
            if basis is not None:
                require(basis == (p, m, knots))
            basis = p, m, knots
            data = [tuple(map(float, next(lines).split())) for j in range(m)]
            require(
                all(
                    len(row) == dim and all(math.isfinite(v) for v in row)
                    for row in data
                )
            )
            fields.append(data)
        pol = [tuple(Q(v) for f in row for v in f) for row in zip(*fields)]
        # Boehm knot insertion in exact rational arithmetic on binary64 poles/knots.
        for u in sorted(set(knots))[1:-1]:
            while knots.count(u) < p:
                span = bisect_right(knots, u) - 1
                s = knots.count(u)

                def insert(i, u=u, knots=knots, p=p, pol=pol):
                    t = (u - knots[i]) / (knots[i + p] - knots[i])
                    return tuple(
                        (1 - t) * a + t * b for a, b in zip(pol[i - 1], pol[i])
                    )

                pol = (
                    pol[: span - p + 1]
                    + [insert(i) for i in range(span - p + 1, span - s + 1)]
                    + pol[span - s :]
                )
                knots.insert(span + 1, u)
        require(
            (len(pol) - 1) % p == 0
            and all(knots.count(u) == p for u in sorted(set(knots))[1:-1])
        )
        branches.append(
            [
                [tuple(map(float, v)) for v in pol[i : i + p + 1]]
                for i in range(0, len(pol) - 1, p)
            ]
        )
    require(not list(lines))
    return float(tol), branches


def bisect(seg):
    a, b = [], []
    while seg:
        a.append(seg[0])
        b.append(seg[-1])
        seg = [tuple((x + y) / 2 for x, y in zip(u, v)) for u, v in zip(seg, seg[1:])]
    return a, b[::-1]


class Reject(ValueError):
    pass


def need(ok, why):
    if not ok:
        raise Reject(why)


def certify(tol, branches):
    need(math.isfinite(tol) and tol >= 0, "reported tolerance")
    stats = collections.Counter()

    def track(k, v):
        stats[k] = max(stats[k], v)

    def check(seg, dep=0):
        stats["nodes"] += 1
        require(stats["nodes"] <= 100000)
        # A convex hull and global derivative bounds enclose the whole parameter interval.
        mid = tuple((a + b) / 2 for a, b in zip(seg[0], seg[-1]))
        x, y, z, u, v, w, q = mid
        z -= Z
        radius = max(dist(mid[:3], a[:3]) for a in seg)
        d1 = max(hypot(2 * (u - a[3]), v - a[4]) for a in seg)
        d2 = max(hypot(R * (w - a[5]), q - a[6]) for a in seg)
        p = mid[:3]
        mapping = max(dist(p, uv1(u, v)) + d1, dist(p, uv2(w, q)) + d2) + radius + EPS
        support = (
            max(abs(hypot(x - AX, y - AY) - 2), abs(hypot(y - BY, z) - R))
            + radius
            + EPS
        )
        # The independent positive-X graph is Lipschitz with constant <1.1 on |z|<=0.04.
        need(abs(z) < 0.04, "clipped z range")
        transverse = dist(p, ref(z)) + 2.1 * radius + REFPAD
        mono = all(a[2] + 1e-10 < b[2] for a, b in zip(seg, seg[1:]))
        if dep < 20 and (
            not mono
            or radius > 2e-5
            or support > SUPPORT
            or mapping > SUPPORT
            or transverse > TUBE
        ):
            for s in bisect(seg):
                check(s, dep + 1)
            return
        need(mono, "nonmonotone branch")
        need(mapping <= SUPPORT, "pcurve envelope")
        need(support <= SUPPORT, "radial envelope")
        need(transverse <= TUBE, "transverse tube")
        for k, val in [
            ("radial_upper", support),
            ("mapping_upper", mapping),
            ("tube_upper", transverse),
            ("max_depth", dep),
        ]:
            track(k, val)
        stats["certified_spans"] += 1

    spans = []
    for branch in branches:
        need(branch, "empty branch")
        for seg in branch:
            if seg[0][2] > seg[-1][2]:
                seg = seg[::-1]
            spans.append((seg[0][2] - Z, seg[-1][2] - Z, seg))
    spans.sort(key=lambda s: s[0])
    need(spans, "empty")
    for end, goal in ((spans[0][2][0], SOUTH), (spans[-1][2][-1], NORTH)):
        d = dist(end[:3], ref(goal)) + REFPAD
        track("outer_endpoint_upper", d)
        need(d <= END, "end event")
    for l, r in zip(spans, spans[1:]):
        need(
            abs(l[1] - r[0]) <= 1.0e-7 and dist(l[2][-1][:3], r[2][0][:3]) <= 1.0e-7,
            "interior gap or overlap",
        )
    seam = []
    for lo, hi, seg in spans:
        if lo <= 0 <= hi:
            for _ in range(32):
                a, b = bisect(seg)
                seg = a if a[-1][2] >= Z else b
            seam.append(max(dist(p[:3], ref(0)) for p in seg) + REFPAD)
        else:
            seam.extend(dist(p[:3], ref(0)) + REFPAD for p in (seg[0], seg[-1]))
    track("seam_upper", min(seam))
    need(min(seam) <= END, "missing seam event")
    # Match clipped ends and the unresolved sub-budget negative-X stub to explicit events.
    for _, _, seg in spans:
        check(seg)
    pad = max(stats["outer_endpoint_upper"] - REFPAD, 1.0e-7)
    # For z just beyond the clipped endpoint the pointwise target is extended by <=1.1*pad.
    stats["coverage_upper"] = max(
        stats["tube_upper"] + 1.1 * pad,
        stats["seam_upper"] + hypot(2 * AXIS[0], SLIVER) + REFPAD,
        stats["outer_endpoint_upper"] + 1.1 * pad,
    )
    need(stats["coverage_upper"] <= TUBE, "coverage envelope")
    stats["curve_count"] = len(branches)
    stats["reported"] = tol
    return dict(stats)


PENDING = ["independent_endpoint_and_complete_intersection_coverage_reference"]
ASSERTIONS = [
    "reported_value_valid",
    "nonempty_measurements",
    "surface_residual",
    "pcurve_mapping",
]
CASE = "3f5e08cc99ed785654362cec8e8139b70946049c77ef79eb3273b872bf1f4368"
INPUTS = {
    "OCC496a.brep": "30ca1434011fba9bfd35692c07719a9d4fcb4aa2606c739e8359fe504204cdc5",
    "OCC496b.brep": "34dca030b3713fad191dee6f3675680c4b87f7f2624ec5ffb1e8bc661525b08c",
}


def measure(case_root, build, work, run):
    inputs = []
    for name, digest in INPUTS.items():
        path = case_root / "issues/occt-27310/1/public/inputs" / name
        require(hashlib.sha256(path.read_bytes()).hexdigest() == digest)
        inputs.append(str(path))
    lib = build / "lin64/gcc/lib"
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        exe = Path(tmp) / "d308"
        compile_cmd = [
            os.environ.get("BENCH_CXX", "g++"),
            "-std=c++11",
            "-O0",
            "-DNDEBUG",
            "-DNo_Exception",
            "-DOCC_CONVERT_SIGNALS",
            "-I" + str(build / "inc"),
            "-I" + str(build / "compat-include"),
            str(Path(__file__).with_name("d308_probe.cxx")),
            "-L" + str(lib),
            "-Wl,-rpath-link," + str(lib),
            "-lTKBO",
            "-lTKTopAlgo",
            "-lTKGeomAlgo",
            "-lTKBRep",
            "-lTKGeomBase",
            "-lTKG3d",
            "-lTKG2d",
            "-lTKMath",
            "-lTKernel",
            "-o",
            str(exe),
        ]
        compiled = run(compile_cmd, cwd=work, timeout=120, cpu=110, memory_gib=4)
        if compiled["return_code"] != 0:
            raise ValueError(
                "probe compilation failed: " + compiled["output_tail"][-500:]
            )
        env = dict(
            os.environ,
            LD_LIBRARY_PATH=os.pathsep.join(
                filter(None, [str(lib), os.environ.get("LD_LIBRARY_PATH")])
            ),
        )
        result = run(
            [str(exe), *inputs],
            cwd=work,
            timeout=60,
            cpu=57,
            memory_gib=2,
            env=env,
            output_limit=2**20,
        )
        require(result["return_code"] == 0 and not result["timed_out"])
        return result["output_tail"]


def resolve(detail, case_root, build, work, run):
    """Discharge only D308's missing coverage proof. A failed certificate is not a geometry verdict."""
    raw = detail.get("raw_result") or {}
    if not (
        detail.get("protocol") == "occt-checkpoint-v1"
        and detail.get("checkpoint_id") == "M27310_2_d308"
        and detail.get("case_sha256") == CASE
        and detail.get("status") == raw.get("status") == "inconclusive"
        and detail.get("pending_requirements")
        == raw.get("pending_requirements")
        == PENDING
        and detail.get("driver_process_return_code") == detail.get("return_code") == 1
        and detail.get("runner_process_return_code") == 0
        and detail.get("timed_out") is False
        and not detail.get("runner_stderr_tail")
        and not detail.get("error")
        and detail.get("passed") is False
        and detail.get("oracle_ran") is False
        and [
            (a.get("id"), a.get("status"))
            for a in raw.get("observed_assertion_events", [])
        ]
        == [(k, "PASS") for k in ASSERTIONS]
    ):
        return detail
    try:
        stdout = raw["base_runner"]["stdout_tail"]
        replay = measure(case_root, build, work, run)
        tol, branches = parse(replay)
        (reported,) = re.findall(r"^D308_REPORTED_TOLERANCE=(\S+)$", stdout, re.M)
        rows = re.findall(
            r"^D308_BRANCH=(\d+) range=(\S+) start=([^\n]+?) end=([^\n]+)$",
            stdout,
            re.M,
        )
        require(float(reported) == tol and len(rows) == len(branches))
        for i, ((nr, span, a, z), segs) in enumerate(zip(rows, branches), 1):
            require(int(nr) == i and span == "0,1")
            for pt, data in [(segs[0][0], a), (segs[-1][-1], z)]:
                require(dist(pt[:3], list(map(float, data.split()))) < 1.0e-10)
        bounds = certify(tol, branches)
    except (
        ArithmeticError,
        IndexError,
        KeyError,
        StopIteration,
        TypeError,
        ValueError,
        OSError,
    ) as exc:
        return dict(detail, coverage_error=str(exc) or type(exc).__name__)
    return dict(
        detail,
        status="geometry_pass",
        passed=True,
        oracle_ran=True,
        return_code=0,
        test_done_marker=True,
        pending_requirements=[],
        coverage_bounds=bounds,
        draw_status=detail["status"],
        coverage_probe_sha256=hashlib.sha256(replay.encode()).hexdigest(),
    )
