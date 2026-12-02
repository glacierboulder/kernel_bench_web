"""Verify the full trimmed ellipse intervals for the frozen M32850 swap case."""

from dataclasses import dataclass, replace
import hashlib
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
POSITION_LIMIT = 2e-7
ROUNDING = 1e-9
FRAME_LIMIT = 1e-12


def read(path):
    return json.loads(path.read_bytes())


def checked(ref):
    path = REPO / ref["path"]
    assert hashlib.sha256(path.read_bytes()).hexdigest() == ref["sha256"], path
    return path


def dot(left, right):
    return math.fsum(a * b for a, b in zip(left, right))


def cross(a, b):
    return (a[1]*b[2] - a[2]*b[1], a[2]*b[0] - a[0]*b[2], a[0]*b[1] - a[1]*b[0])


def scaled(k, vector):
    return tuple(k * v for v in vector)


def point(center, sine, cosine, theta):
    return tuple(c + a*math.sin(theta) + b*math.cos(theta) for c, a, b in zip(center, sine, cosine))


@dataclass(frozen=True)
class Face:
    radius: float
    center: tuple
    u_axis: tuple
    transverse: tuple
    axis: tuple
    uv: tuple


@dataclass(frozen=True)
class Arc:
    name: str
    diagonal: int
    domain: tuple
    center: tuple
    sine: tuple
    cosine: tuple


def split_fields(fields):
    values = tuple(float(value) for value in fields)
    assert all(math.isfinite(value) for value in values)
    return values


def read_measurements(path):
    faces, curves = [], {}
    for line in path.read_text().splitlines():
        kind, *fields = line.split()
        if kind == "FACE":
            i, radius, *data = split_fields(fields)
            assert i == len(faces) + 1 and len(data) == 16
            axes = tuple(tuple(data[j:j+3]) for j in range(3, 12, 3))
            assert all(abs(dot(v, w) - (a == b)) < FRAME_LIMIT
                       for a, v in enumerate(axes) for b, w in enumerate(axes))
            faces.append(Face(radius, tuple(data[:3]), *axes, tuple(data[12:])))
        elif kind == "CURVE":
            name, *domain = fields
            assert name not in curves
            curves[name] = {"domain": split_fields(domain), "stations": []}
        elif kind == "POINT":
            index, parameter, *measured = split_fields(fields)
            assert index == len(curves[name]["stations"])
            curves[name]["stations"].append((parameter, tuple(measured)))
        else:
            assert kind in ("ARC", "POLE")
    assert len(faces) == 2
    return faces, curves


def analytic_domain(faces):
    first, second = faces
    assert first.radius == second.radius > 0
    assert first.center[2] == second.center[2]
    assert first.axis == (0, 1, 0) and second.axis == (1, 0, 0)
    a, b, z = first.center[0], second.center[1], first.center[2]
    radius = first.radius
    offsets = (math.atan2(first.u_axis[0], first.u_axis[2]),
               math.atan2(second.u_axis[1], second.u_axis[2]))
    first_start, second_base = offsets
    assert math.dist(first.u_axis, (math.sin(first_start), 0, math.cos(first_start))) < FRAME_LIMIT
    assert math.dist(first.transverse, (math.cos(first_start), 0, -math.sin(first_start))) < FRAME_LIMIT
    assert math.dist(second.u_axis, (0, math.sin(second_base), math.cos(second_base))) < FRAME_LIMIT
    assert math.dist(second.transverse, (0, -math.cos(second_base), math.sin(second_base))) < FRAME_LIMIT
    first_angles = tuple(first_start + u for u in first.uv[:2])
    second_angles = tuple(second_base - u for u in reversed(second.uv[:2]))
    # Both trims lie above the common center and are monotone in sin(theta).
    assert all(abs(t) < math.pi/2 for t in (*first_angles, *second_angles))
    center = (a, b, z)
    expected = {}
    for sign in (-1, 1):
        mapped = sorted(sign * t for t in second_angles)
        low, high = max(first_angles[0], mapped[0]), min(first_angles[1], mapped[1])
        assert low < 0 < high
        # At the angular boundaries the axial coordinates still strictly fit.
        # Monotonicity makes endpoint bounds sufficient for both axial ranges.
        for t in (low, high):
            for face, axis_value, axis_index in (
                    (first, b + sign*radius*math.sin(t), 1), (second, a + radius*math.sin(t), 0)):
                axial = axis_value - face.center[axis_index]
                assert face.uv[2] + POSITION_LIMIT < axial < face.uv[3] - POSITION_LIMIT
        sine, cosine = (radius, sign*radius, 0), (0, 0, radius)
        for suffix, limits in (("negative_x", (low, 0.0)), ("positive_x", (0.0, high))):
            tag = ("opposite" if sign == -1 else "same") + "_" + suffix
            expected[tag] = Arc(tag, sign, limits, center, sine, cosine)
    return expected, radius, first_angles, second_angles


def draw_arc(path, reading):
    header, trim, ellipse, *trailer = path.read_text().splitlines()
    assert header == "DrawTrSurf_Curve" and all(line in ("", "0") for line in trailer)
    trim_type, lower, upper = split_fields(trim.split())
    ellipse_type, *data = split_fields(ellipse.split())
    assert trim_type == 8 and lower < upper and ellipse_type == 3 and len(data) == 14
    assert (lower, upper) == reading["domain"]
    center, normal, x_axis, y_axis = (tuple(data[i:i+3]) for i in range(0, 12, 3))
    major, minor = data[-2:]
    assert major > minor > 0 and math.dist(cross(x_axis, y_axis), normal) < FRAME_LIMIT
    assert all(abs(dot(v, w) - (a == b)) < FRAME_LIMIT
               for a, v in enumerate((x_axis, y_axis)) for b, w in enumerate((x_axis, y_axis)))
    assert x_axis[0] > 0 and abs(y_axis[2]) > 0.99
    orientation = 1 if y_axis[2] > 0 else -1
    crest = math.pi/2 if orientation == 1 else 3*math.pi/2

    def to_angle(parameter):
        return -orientation * (parameter - crest)

    domain = tuple(sorted((to_angle(lower), to_angle(upper))))
    assert all(abs(t) < math.pi/2 for t in domain)
    observed = Arc(path.stem, 1 if x_axis[1] > 0 else -1, domain, center,
                   scaled(major, x_axis), scaled(orientation*minor, y_axis))
    # These readings cross-check the file encoding, not the continuous comparison.
    assert len(reading["stations"]) == 33
    assert all(math.dist(point(center, observed.sine, observed.cosine, to_angle(t)), p) < ROUNDING
               for t, p in reading["stations"])
    return observed


def assess(arcs, expected, radius):
    matches = {name: [] for name in expected}
    for actual in arcs:
        side = "negative_x" if sum(actual.domain) < 0 else "positive_x"
        tag = ("opposite" if actual.diagonal == -1 else "same") + "_" + side
        ideal = expected[tag]
        endpoint_delta = [abs(t-u) for t, u in zip(actual.domain, ideal.domain)]
        ends = [point(actual.center, actual.sine, actual.cosine, t) for t in actual.domain]
        target = [point(ideal.center, ideal.sine, ideal.cosine, t) for t in ideal.domain]
        endpoint_errors = [math.dist(x, y) for x, y in zip(ends, target)]
        support_error = (math.dist(actual.center, ideal.center) + math.dist(actual.sine, ideal.sine)
                         + math.dist(actual.cosine, ideal.cosine))
        # Map the two closed intervals affinely. At equal fraction,
        # the parameter difference cannot exceed the larger endpoint delta.
        # The derivative norm of the ideal ellipse is at most sqrt(2)*radius.
        continuous_bound = support_error + math.sqrt(2)*radius*max(endpoint_delta) + ROUNDING
        matches[tag].append({
            "draw_curve": actual.name, "observed_domain_rad": actual.domain,
            "observed_endpoints": ends, "endpoint_errors": endpoint_errors,
            "support_bound": support_error + ROUNDING,
            "continuous_bidirectional_distance_bound": continuous_bound,
            "geometry_pass": continuous_bound <= POSITION_LIMIT,
        })
    result = {}
    for name, ideal in expected.items():
        candidates = matches[name]
        status = ("MISSING" if not candidates else "DUPLICATE" if len(candidates) != 1 else
                  "PASS" if candidates[0]["geometry_pass"] else "GEOMETRY_MISMATCH")
        result[name] = {"status": status, "expected_domain_rad": ideal.domain,
                        "expected_endpoints": [point(ideal.center, ideal.sine, ideal.cosine, t)
                                               for t in ideal.domain], "matches": candidates}
    return result


def main():
    manifest = read(HERE / "input-manifest.json")
    for part in ("case", "historical_results", "archived_reader"):
        checked(manifest[part])
    for entry in manifest["suite_manifests"].values():
        checked(entry)
    inputs, observations = {}, {}
    for role, data in manifest["roles"].items():
        files = {name: checked(ref) for name, ref in data["files"].items()}
        inputs[role], raw = read_measurements(files["geometry.txt"])
        observations[role] = [draw_arc(files[name + ".draw"], entry) for name, entry in raw.items()]
    assert inputs["baseline"] == inputs["reference"]
    expected, radius, first_trim, second_trim = analytic_domain(inputs["baseline"])
    counts = {role: len(arcs) for role, arcs in observations.items()}
    assert counts == {"baseline": 3, "reference": 4}
    results = {role: assess(arcs, expected, radius) for role, arcs in observations.items()}

    reference = observations["reference"]
    short, = [arc for arc in reference if arc.diagonal == 1 and max(arc.domain) < 1e-9]
    others = [arc for arc in reference if arc != short]
    controls = {
        "omitted_branch": others,
        "duplicated_branch_same_count": others + [replace(others[-1], name="duplicate")],
        "shortened_on_same_ellipse": others + [replace(short, domain=((short.domain[0]+short.domain[1])/2, short.domain[1]))],
        "translated_same_length": others + [replace(short, center=(short.center[0], short.center[1], short.center[2]+1e-4))],
    }
    negative_results = {name: assess(arcs, expected, radius) for name, arcs in controls.items()}
    assert all(result["status"] == "PASS" for result in results["reference"].values())
    missing, = [name for name, result in results["baseline"].items() if result["status"] != "PASS"]
    assert missing == "same_negative_x" and results["baseline"][missing]["status"] == "MISSING"
    assert all(any(branch["status"] != "PASS" for branch in checks.values())
               for checks in negative_results.values())

    ideal = expected[missing]
    witness = point(ideal.center, ideal.sine, ideal.cosine, ideal.domain[0]/2)
    x_offset = abs(witness[0] - ideal.center[0])
    # Opposite-diagonal ideal branches lie in the opposite plane. The
    # remaining same-diagonal ideal branch lies at x >= center.x and y >= center.y.
    baseline_geometric_bound = max(b["matches"][0]["continuous_bidirectional_distance_bound"]
                                   for key, b in results["baseline"].items() if key != missing)
    lower_bound = math.sqrt(2)*x_offset - baseline_geometric_bound - ROUNDING
    assert lower_bound > POSITION_LIMIT
    result = {
        "source_id": manifest["source_id"], "checkpoint": manifest["checkpoint"],
        "position_limit": POSITION_LIMIT, "arithmetic_allowance": ROUNDING,
        "reference_method": "equal-radius perpendicular cylinder equations intersected with both rectangular trims",
        "face_angular_domains_rad": [first_trim, second_trim],
        "scope": "Analytic checks for the archived trimmed ellipse outputs of this synthetic reversed-order call",
        "branch_counts": counts, "branches": results, "negative_geometry_controls": negative_results,
        "missing_branch_witness": {"branch": missing, "xyz": witness,
                                   "minimum_distance_to_any_baseline_arc_lower_bound": lower_bound},
        "reference_status": "PASS", "baseline_status": "BASELINE_GEOMETRY_FAILED",
        "existing_registration_states_changed": False,
        "new_kernel_runs": 0, "new_model_runs": 0, "new_group_entry_runs": 0,
    }
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
