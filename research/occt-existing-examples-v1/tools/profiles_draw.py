"""Static specifications for the archived DRAW checkpoints. Never evaluate Tcl."""

import re


_NUMBER = r"[-+]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][-+]?[0-9]+)?"
_VARIANTS = {"original", "rotate", "shift", "regression"}
_INPUT_REF = "输入使用本检查点的原始封存材料；此处不展开构造。"
_NO_RETURN = "若运算挂起、超时或异常退出，记执行未完成；没有几何观测，不判作几何不符。"
_NO_DISTANCE = "距离初值为 -1。没有取得非负读数时缺少距离观测，不是测得了负的几何距离。"
_SAMPLED = "支持面距离是含两端点的离散采样最大值，不是整条曲线上的连续最大值。"


def _number(text):
    return int(text) if re.fullmatch(r"[-+]?\d+", text) else float(text)


def _check(key, label, expected, anchor, tolerance=None, when=None):
    row = {"id": key, "label": label, "expected": expected, "anchor": anchor}
    if tolerance is not None:
        row["tolerance"] = tolerance
    if when is not None:
        row["when"] = when
    return row


def _record(parameters, checks, *notes):
    return {"parameters": parameters, "checks": checks, "notes": list(notes)}


def _count(kind, n, key=None, label=None):
    names = {"SOLID": ("solid_count", "结果实体数"), "EDGE": ("edge_count", "结果边数")}
    default_key, default_label = names[kind]
    return _check(key or default_key, label or default_label, n, rf"{kind}\s*:\s*{n}\s*$")


def _valid(target, key="valid", label="结果形状有效", when=None):
    anchor = f'string match "*This shape seems to be valid*" {target}'
    return _check(key, label, True, anchor, when=when)


def _length(variable, target, tol, when=None):
    anchor = "abs($" + f"{variable}-{target})>{tol}"
    return _check("length", "结果边总长", _number(target), anchor, _number(tol), when)


def _transforms(source):
    """Only for ordinary geometric cases; preserve target and original line order."""
    rows = []
    for line in source.splitlines():
        fields = line.split()
        if not fields or fields[0] not in {"trotate", "ttranslate"}:
            continue
        verb, target, *args = fields
        v = [_number(a) for a in args]
        if verb == "trotate" and len(v) == 7:
            rows.append({"target": target, "rotation_center": v[:3], "axis": v[3:6], "degrees": v[6]})
        elif verb == "ttranslate" and len(v) == 3:
            rows.append({"target": target, "translation": v})
        else:
            raise ValueError(f"Unknown frozen transformation on {target}")
    return rows


def _boxes(source):
    boxes = {}
    for line in source.splitlines():
        fields = line.split()
        if fields[:1] == ["box"]:
            v = [_number(a) for a in fields[2:]]
            if len(v) not in (3, 6):
                raise ValueError("Unexpected frozen box declaration")
            boxes[fields[1]] = {"origin": v[:3] if len(v) == 6 else [0, 0, 0], "size": v[-3:]}
    return boxes


def _foreach_table(source, variables):
    """Read a fixed, flat literal list, without treating archive text as code."""
    m = re.search(r"(?m)^[ \t]*foreach \{" + re.escape(variables) + r"\} \{([^{}\r\n]+)\} \{", source)
    if not m:
        raise ValueError(f"Missing literal table: {variables}")
    cells = m[1].split()
    width = len(variables.split())
    if not cells or len(cells) % width:
        raise ValueError(f"Incomplete literal table: {variables}")
    return [cells[i:i + width] for i in range(0, len(cells), width)]


def _support(tol, when, sample_var="val"):
    row = _check("max_support_distance", "采样点到两输入的最大支持距离", f"0 <= distance <= {tol}",
                 f"$worst > {tol}", when=when)
    row["extra_anchors"] = [f"if {{${sample_var} < 0}} {{error "]
    return row


def _section_control(source):
    return _record(
        {"operation": "方盒与平面截交", "boxes": _boxes(source),
         "plane": {"origin": [0, 0, 5], "normal": [0, 0, 1]}},
        [_count("EDGE", 4), _length("value", "40", "1e-6")],
        "该回归只比较边数及总长，没有形状有效性或支持距离断言。",
    )


def _24161(key, source):
    v, t = ("1500", "0.001") if key == "regression" else ("2339180", "20")
    contexts = {"original": "镜像实体的融合结果", "rotate": "整体旋转的融合结果",
                "shift": "整体平移的融合结果", "regression": "常规方盒的融合结果"}
    return _record(
        {"case_geometry": contexts[key], "input_reference": _INPUT_REF},
        [_valid("$validity"), _count("SOLID", 1),
         _check("volume", "融合结果体积", _number(v), f"abs($volume - {v})}}] > {t}", _number(t),
                "运算已返回且体积属性可读取")],
        _NO_RETURN,
    )


def _24811(key, source):
    if key == "regression":
        return _record(
            {"operation": "两条交叉线段的有序差集",
             "segments": {"a": [[-2, 0, 0], [2, 0, 0]], "b": [[0, -2, 0], [0, 2, 0]]}},
            [_count("EDGE", 2), _length("value", "4", "1e-6")],
            "只比较分割后的边数及总长；无部件数、有效性或采样距离判据。",
        )
    points = [[_number(x), _number(y), 0] for x, y in _foreach_table(source, "x y")]
    checks = [
        _count("EDGE", 4), _valid("[checkshape result]"), _length("value", "3.28963", "0.001"),
        _check("part_count", "结果直接拆分的部件数", 4, "[llength [explode result]] != 4"),
        _check("curve_support_distance", "各结果边的采样点到第一输入曲线的距离",
               "每个采样点：0 <= distance <= 1e-6", "$val<0 || $val>1e-6",
               when="结果边存在并取得样点距离"),
    ]
    for i, _ in enumerate(points, start=1):
        checks.append(_check(f"intersection_point_{i}_gap", f"第 {i} 个指定交点到结果的距离",
                             "0 <= distance <= 1e-6", "$gap < 0 || $gap > 1e-6",
                             when=f"检查第 {i} 个参考点；对它应用与输入相同的变换"))
    return _record(
        {"operation": "两条曲线的有序差集", "inputs": ["bug24811_e1.brep", "bug24811_e2.brep"],
         "transforms": _transforms(source), "samples_per_edge": 11,
         "expected_points_before_transform": points},
        checks, _NO_DISTANCE,
        "分开检查边数与直接部件数。曲线贴合取每条边的 11 个样点（含两端点）；交点覆盖另查两个指定点。",
    )


def _25242(key, source):
    checks = [_count("SOLID", 1), _valid("$validity")]
    for variable, row_key, label in (("volume", "volume", "差集体积"), ("cx", "centroid_x", "差集质心 X")):
        m = re.search(rf"abs\([$]{variable} - ({_NUMBER})\) > ({_NUMBER})", source)
        if not m:
            raise ValueError(f"Missing {variable} comparison")
        checks.append(_check(row_key, label, _number(m[1]), m[0], _number(m[2]),
                             "体积和质心 X 均已解析"))
    return _record({"operation": "先融合 a、b，再从融合结果中减去 a", "boxes": _boxes(source)},
                   checks, "原脚本用一个或条件同时检查体积与质心 X；缺读数与超差分开记录。")


def _25385(key, source):
    if key == "regression":
        return _section_control(source)
    return _record(
        {"operation": "输入壳与平面截交", "shell": "bug25385_shell2.brep",
         "plane": {"origin": [28.5, 0, 0], "normal": [1, 0, 0], "x_direction": [0, 1, 0]},
         "transforms": _transforms(source), "samples_per_edge": 21,
         "tolerance_statistic": "输入壳 s 的 dump 中所有 Tolerance 值的最大值，在 bop 前后各读一次"},
        [_count("EDGE", 14), _valid("[checkshape result]"), _length("value", "36.2401", "0.001"),
         _support("0.000504", "已取得各边样点到壳和平面两者的距离"),
         _check("input_tolerance_before", "操作前输入壳最大容差", "before > 0", "$before <= 0"),
         _check("input_tolerance_after", "操作后输入壳最大容差", "after > 0", "$after <= 0"),
         _check("input_tolerance_growth", "输入壳最大容差增量",
                "after - before <= 0.0001 + 0.0001 * before", "$after - $before > 0.0001 + 0.0001 * $before",
                when="before 和 after 均已读出且严格大于 0")],
        _NO_DISTANCE, _SAMPLED,
        "容差限单向约束增长，容差下降不构成违反。未读到任何 Tolerance 时原脚本给 -1，不能据此计算增长。",
    )


def _25781(key, source):
    formula = "1000*acos(-1)*acos(-1)+1250*acos(-1)"
    return _record(
        {"operation": "圆柱与环面的融合", "cylinder": {"radius": 5, "height": 50, "sweep_deg": 360},
         "torus": {"major_radius": 20, "minor_radius": 5, "angles_deg": [-180, 180, 360]},
         "transforms_in_order": _transforms(source),
         "input_relation": "分离" if key == "regression" else "相切"},
        [_valid("[checkshape Fusion]"), _count("SOLID", 2),
         _check("volume", "融合结果体积", formula, f"abs($v-({formula}))>0.2", 0.2)],
        "保留解析表达式，不用近似小数替换。健康回归额外移开环面，但仍要求融合结果有效且包含两个实体。",
    )


def _25890(key, source):
    if key == "regression":
        return _record(
            {"case_geometry": "常规方盒与平面的截交", "input_reference": _INPUT_REF},
            [_count("EDGE", 4), _valid("[checkshape e]"), _length("len", "40", "0.001")], _NO_RETURN,
        )
    contexts = {"original": "原输入截交", "shift": "整体平移后的截交",
                "rotate": "整体旋转后的截交", "swap": "交换输入顺序后的截交"}
    distinct = "运算返回，且截交结果拆出恰好一条边"
    return _record(
        {"case_geometry": contexts[key], "input_reference": _INPUT_REF, "samples_per_edge": 21},
        [_check("edge_count", "截交结果拆出的边数", 1, "[llength $edges] != 1"),
         _support("1e-5", distinct + "，且已取得样点到两个输入面的距离"),
         _length("length", "5.03636", "0.0001", distinct),
         _valid("[checkshape e]", when=distinct)],
        _NO_RETURN, _NO_DISTANCE, _SAMPLED,
    )


def _25952(key, source):
    if key == "regression":
        rows = _foreach_table(source, "face1 face2 expected")
        pairs, checks = [], []
        for a, b, length in rows:
            pair = a.replace("_", "") + "_" + b.replace("_", "")
            label = f"{a} 与 {b}"
            pairs.append([a, b])
            checks.extend([
                _check(pair + "_curve_count", label + "的交线条数", 1, "[llength $curves] != 1",
                       when="轮到该面配对"),
                _check(pair + "_length", label + "的交线长度", _number(length), "abs($value-$expected)>1e-7",
                       1e-7, "该对面检出恰好一条交线，且长度可读取"),
            ])
        return _record(
            {"operation": "相交方盒逐对求面交线", "boxes": _boxes(source), "face_pairs": pairs,
             "curve_mode": "-2d"}, checks, "六个面配对分别检查去重后的交线数及长度，不设支持距离断言。",
        )
    distinct = "去重交线数恰为 1，且取得相应测量"
    return _record(
        {"operation": "两子形体求交线", "input": "bug25952_shape.brep", "faces": ["q_1", "q_2"],
         "curve_mode": "-2d", "transforms": _transforms(source), "samples_per_curve": 21},
        [_check("curve_count", "去重的交线条数", 1, "[llength $curves] != 1"),
         _check("length", "唯一交线的长度", 0.000686635914, "abs($length - 0.000686635914) > 1e-7", 1e-7, distinct),
         _support("1e-6", distinct, sample_var="distance")],
        _NO_DISTANCE, _SAMPLED,
        "冻结脚本先遍历实际交线采样，再检查去重条数；多条或零条时不采用最后一条或默认值代替唯一交线测量。",
    )


def _29028(key, source):
    if key == "regression":
        return _section_control(source)
    return _record(
        {"operation": "裁剪后的面与第二输入面截交", "surfaces": ["bug27079_s3.draw", "bug27079_s4.draw"],
         "first_surface_trim": {"u": ["pi-pi/30", "pi"], "v": [-5, -2]},
         "transforms": _transforms(source), "samples_per_edge": 21},
        [_count("EDGE", 2), _valid("[checkshape result]"), _length("value", "8.5688", "0.001"),
         _support("1e-5", "已取得所有结果边的样点到两个输入面的距离")],
        _NO_DISTANCE, _SAMPLED,
    )


def _31850(key, source):
    reg = key == "regression"
    names = {"r0": "公共部分", "r1": "并集", "r2": "A 减 B", "r3": "B 减 A", "r4": "截交",
             "rgf": "General Fuse", "overlap": "方盒公共部分", "union": "方盒并集", "remainder": "方盒 B 减 A"}
    rows = _foreach_table(source, "name expected")
    tol = "0.001" if reg else "0.2"
    checks = []
    for result, target in rows:
        kind, measure = ("length", "总长") if result == "r4" else ("volume", "体积")
        label = f"{names[result]}（{result}）"
        checks.extend([
            _valid("[checkshape $name]", result + "_valid", label + "的有效性", f"当前输出为 {result}"),
            _check(result + "_" + kind, label + "的" + measure, _number(target), f"abs($value-$expected)>{tol}",
                   _number(tol), f"当前输出为 {result}，且{measure}可读取"),
        ])
    if reg:
        parameters = {"operation": "相交方盒的三种布尔结果", "boxes": _boxes(source)}
    else:
        parameters = {"operation": "同一输入在默认布尔设置下的六个输出", "input": "inputs/bug31850.brep",
                      "operands_in_order": ["s_1", "s_2"], "transforms": _transforms(source),
                      "option_overrides": [], "operation_codes": {"r0": 0, "r1": 1, "r2": 2, "r3": 3, "r4": 4}}
        checks.append(_count("SOLID", 3, "rgf_solid_count", "General Fuse 实体数"))
    parameters["outputs_in_order"] = [name for name, _ in rows]
    return _record(parameters, checks,
                   "每个结果独立检查有效性和质量属性；长度与体积没有互换。组内先前失败可使后续输出未被检查。")


def _544(key, source):
    if 'puts "TEST_DONE issue=544"' not in source or re.search(r"(?m)^[ \t]*if\s", source):
        raise ValueError("Unexpected archived marker-only case")
    return _record({"input_reference": _INPUT_REF}, [],
                   "公开脚本执行建模后只输出 TEST_DONE issue=544，没有显式几何比较。",
                   "完成标记不能证明几何正确；缺少已批准判据，不借用其他 M544 套件的契约。")


_PROFILES = {
    "occt-24161": (_24161, _VARIANTS), "occt-24811": (_24811, _VARIANTS),
    "occt-25242": (_25242, {"original", "mirror", "overlap", "shift"}),
    "occt-25385": (_25385, _VARIANTS), "occt-25781": (_25781, _VARIANTS),
    "occt-25890-section": (_25890, _VARIANTS | {"swap"}),
    "occt-25952-bopcurves": (_25952, _VARIANTS), "occt-29028": (_29028, _VARIANTS),
    "occt-31850-default": (_31850, {"default-options", "shift", "rotate", "regression"}),
    "occt-544": (_544, {"visible_issue_544"}),
}


def describe(issue, cp, source):
    """Return JSON-compatible metadata; reject a missing frozen comparison."""
    func, known = _PROFILES[issue]
    key = cp["id"]
    if key not in known or cp.get("issue_id", issue) != issue:
        raise ValueError(f"Unexpected checkpoint: {issue}/{key}")
    record = func(key, source)
    comparisons = [line for line in source.splitlines() if line.strip().startswith("if ")]
    for row in record["checks"]:
        for anchor in (row["anchor"], *row.get("extra_anchors", ())):
            if not any(anchor in line for line in comparisons):
                raise ValueError(f"Missing comparison in {issue}/{key}: {row['id']} ({anchor!r})")
    return record
