"""Static geometry specifications for the 15 archived GitHub C++ suites.

The only input consumed here is text. Each anchor is a substring of the
checkpoint's own decision, never an instruction for running the case.
"""

import math
import re


CONFUSION = "Precision::Confusion()"
C1_PARAMS = [1e-2, 1e-4, 1e-5, 1e-4, 1e-5, 1e-3]


def _profile(parameters, checks, *notes):
    return {"parameters": parameters, "checks": checks, "notes": list(notes)}


def _check(key, label, expected, anchor, tolerance=None, when=None):
    out = {"id": key, "label": label, "expected": expected, "anchor": anchor}
    if tolerance is not None:
        out["tolerance"] = tolerance
    if when:
        out["when"] = when
    return out


def _tol(value, comparison="<", metric="absolute_error"):
    return {"metric": metric, "comparison": comparison, "value": value}


def _scalars(source, *variables):
    literal = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"
    values = []
    for var in variables:
        match = re.search(r"\b" + re.escape(var) + r"\s*=\s*(" + literal
                          + r")\s*[,;]", source)
        if not match:
            raise ValueError(f"No recorded literal for {var}")
        values.append(float(match[1]))
    return values


def _entry(source):
    main = re.search(r"int main\(\)\s*\{\s*(\w+)\(\);", source)
    if not main:
        raise ValueError("Missing selected test in main")
    return main[1]


def _sealed(cp):
    case = cp["id"].removeprefix("1163-")
    variant, allows_refusal = {
        "original": ("原例", True), "translate": ("整体平移", True),
        "rotate": ("整体旋转", True), "copy": ("拓扑副本", False), "box": ("普通盒体健康对照", False),
    }[case]
    params = {"输入": "沿用原封存样例", "变体": variant}
    if case == "box":
        params["实际被测形体"] = "先读入封存源文件，实际被测的是替换后的健康盒体。"
    outcome = "产生结果时" if allows_refusal else "必须产生结果"
    return _profile(
        params,
        [_check("controlled_refusal", "是否允许正常受控拒绝", allows_refusal,
                "CONTROLLED_FAILURE TEST_DONE" if allows_refusal else "control failed"),
         _check("result_present", "结果非空", True, "invalid result", when=outcome),
         _check("result_valid", "结果拓扑有效", True, "invalid result", when=outcome),
         _check("result_faces", "结果的不同面数", ">= 7", "too few faces", when=outcome)],
        "这是既有检查的验收分支，不是本次实测。输入无法读取或无效、异常退出均不算受控拒绝。",
        ("正常受控拒绝时无结果形体，面数和有效性不适用。" if allows_refusal else
         "健康回归必须有有效结果；未完成不是通过分支。"))


def _opposed_fillet(cp):
    role = cp["id"].removeprefix("1177-")
    a, b = {"original": (5, 5), "asymmetric": (4, 6), "reversed-radii": (6, 4),
            "gap": (4.99, 4.99)}[role]
    return _profile(
        {"立方体边长": 10, "边序号": [10, 9], "顺序对应半径": [a, b],
         "残留平面筛选": "abs(法向Y)>1-1e-8 且 abs(平面原点Y)<1e-8",
         "期望体积公式": "1000 - 10*(1-pi/4)*(a^2+b^2)"},
        [_check("fillet_done", "圆角构造完成", True, "if (!fillet.IsDone())"),
         _check("result_valid", "结果拓扑有效", True, "pass=valid &&"),
         _check("solids", "实体数", 1, "solids==1"),
         _check("cylinders", "圆柱面数", 2, "cylinders==2"),
         _check("remaining_planes", "筛选后的残留平面数", int(a+b < 10),
                "remaining==(a+b<10 ? 1:0)"),
         _check("volume", "结果体积", 1000-10*(1-math.pi/4)*(a*a+b*b),
                "std::abs(props.Mass()-expected)<1e-4", _tol(1e-4))],
        "读取场景文本中的一对半径，不是依次执行源文件里列出的全部半径。")


def _closed_rims(cp):
    radius = {"1371-radius-0.35": 0.35, "1371-radius-0.2": 0.2,
              "1371-radius-0.1": 0.1}[cp["id"]]
    return _profile(
        {"圆角半径": radius, "拉伸高度": 10, "输入半径范围": "0 < r <= 0.35",
         "目标边": "上下端均落在 z=10 的开区间 +/-1e-6 内的顶口边",
         "截面": ["圆", "单边闭合 B 样条", "周期 B 样条", "四条分段边"]},
        [_check("circle_outcome", "圆截面", "必须完成且通过有效性与干涉检查", "circle==1"),
         _check("periodic_outcome", "周期样条截面", "必须完成且通过有效性与干涉检查", "periodic==1"),
         _check("four_edge_outcome", "四边截面", "必须完成且通过有效性与干涉检查", "four==1"),
         _check("single_edge_outcome", "单边闭合样条截面",
                "完成且两项检查通过，或构造正常报告未完成", "spline==1 || spline==2"),
         _check("result_valid", "已完成结果的拓扑有效性", True,
                "analyzer.IsValid() && interference.IsValid()", when="各截面构造完成时"),
         _check("interference_valid", "已完成结果的干涉检查通过", True,
                "analyzer.IsValid() && interference.IsValid()", when="各截面构造完成时")],
        "三个半径均使用相同的四截面分支；单边样条返回无效形体仍然失败，不等于正常未完成。",
        "缺陷计数、自交/过小边/其他原因分类及无效面状态用于解释失败，没有独立数量阈值。")


def _shared_fillet(k, cp):
    mode, role = cp["id"].split("-", 1)
    if k != mode:
        raise ValueError(cp["id"])
    scenarios = {
        "1701": {"original": (1.3, [6]), "smaller": (1.299, [6]), "larger": (1.301, [6])},
        "1702": {"original": (1.3, [11, 21]), "line": (1.3, [11]),
                 "arc": (1.3, [21]), "near": (1.3, [11, 21])},
        "1738": {"original": (1, [12]), "second": (1, [6]), "control": (0.8, [12])},
    }
    radius, edges = scenarios[k][role]
    brep = next(n.rsplit("/", 1)[-1] for n in cp["runner_options"]["inputs"] if n.endswith(".brep"))
    params = {"输入形体": brep, "半径": radius, "索引边": edges}
    refusal = role == "original" and k in ("1701", "1702")
    when = "构造报告完成时" if refusal else None
    checks = [
        _check("input_valid", "输入非空且拓扑有效", True, "s.IsNull()||!BRepCheck_Analyzer(s).IsValid()"),
        _check("controlled_refusal", "是否允许构造正常报告未完成", refusal,
               'role=="original"&&(mode=="1701"||mode=="1702")' if refusal else "return 6;"),
        _check("result_present", "圆角结果非空", True, "if(t.IsNull()) return 5", when=when),
        _check("result_valid", "圆角结果拓扑有效", True,
               "bool pass=BRepCheck_Analyzer(t).IsValid()", when=when),
    ]
    notes = ["场景文件决定模式、半径、选边；共享源码中其他模式的判据不属于此检查点。",
             ("正常未完成可直接通过，后续几何量不适用；没有承认异常退出。"
              if refusal else "必须完成圆角，未完成和空形体都不是通过分支。")]
    if k == "1701":
        params["差集工具"] = {"箱体起点": [0, 0, 1], "尺寸": [10, 10, 1]}
        checks.extend([
            _check("max_vertex_tolerance", "圆角结果最大顶点容差", "< 0.01", "tol<0.01&&cut.IsDone()", when=when),
            _check("cut_done", "后续差集完成", True, "&&cut.IsDone()&&", when=when),
            _check("cut_present", "差集结果非空", True, "&&!cut.Shape().IsNull()&&", when=when),
            _check("cut_valid", "差集结果拓扑有效", True,
                   "&&BRepCheck_Analyzer(cut.Shape()).IsValid()&&", when=when),
            _check("cut_volume_removed", "差集移除体积", 100,
                   "std::abs(volume(t)-volume(cut.Shape())-100)<0.01", _tol(0.01), when),
        ])
        notes.append("圆角体积与最高点变化是诊断输出，没有各自的目标值。")
    else:
        params["干涉检查模式"] = ["SelfInterMode", "SmallEdgeMode"]
        if k == "1738":
            params.update({"SetParams": list(C1_PARAMS), "连续性": "C1", "连续性角度容差": 1e-2})
            checks.extend([
                _check("interference_empty", "干涉检查的故障列表为空", True,
                       "pass=pass&&check.GetCheckResult().IsEmpty()"),
                _check("max_vertex_tolerance", "圆角结果最大顶点容差", "< 0.01",
                       "check.GetCheckResult().IsEmpty()&&tol<0.01"),
            ])
            notes.append("最高点变化和体积只打印，不作单独验收。")
        else:
            notes.append("执行自交和小边分析但只打印 faults；没有空故障列表断言，也没有顶点容差、体积或高度阈值。")
    return _profile(params, checks, *notes)


def _periodic_spines(cp, source):
    case = cp["id"]
    entry = {
        "original-0": "PeriodicSpine_TangentCurvatureJump_DoesNotCreateC0Surface",
        "neighborhood-1": "TangentCurvatureJump_ScaledGuide_ReducesClosureMultiplicity",
        "neighborhood-2": "SingleSmallScale",
        "regression-3": "ExactMultiEdgeCircle_NoApproximation_KeepsClosureMultiplicity",
        "regression-4": "ExactMultiEdgeEllipse_NoApproximation_KeepsClosureMultiplicity",
        "regression-5": "PeriodicAnalyticSpineKeepsParticularSurface",
    }[case]
    if _entry(source) != entry:
        raise ValueError(f"{case}: main does not select {entry}")
    params = {"entrypoint": entry}
    if case == "original-0":
        params.update({"底矩形尺寸": [50, 70], "高度": 30, "外倾角（度）": 10,
                       "贯高边圆角半径": 10, "底口圆角半径": 5, "底口圆角": "Rational",
                       "SetParams": list(C1_PARAMS), "连续性": "C1", "连续性角度容差": 1e-2})
        checks = [
            _check("loft_done", "放样完成", True, "ASSERT_TRUE(aLoft.IsDone())"),
            _check("vertical_edges", "贯高边数", 4, "ASSERT_EQ(aVerticalEdgeCount, 4)"),
            _check("vertical_fillet_done", "贯高边圆角完成", True, "ASSERT_TRUE(aVerticalFillet.IsDone())"),
            _check("bottom_edges", "底口备选边数", 8, "ASSERT_EQ(aBottomEdges.Size(), 8U)"),
            _check("bottom_fillet_done", "底口圆角完成", True, "ASSERT_TRUE(aBottomFillet.IsDone())"),
            _check("result_present", "圆角结果非空", True, "ASSERT_FALSE(aResult.IsNull())"),
            _check("result_valid", "圆角结果拓扑有效", True, "EXPECT_TRUE(BRepCheck_Analyzer(aResult).IsValid())"),
            _check("distinct_faces", "结果的不同面数", 18, "EXPECT_EQ(aResultFaces.Extent(), 18)"),
            _check("distinct_edges", "结果的不同边数", 40, "EXPECT_EQ(aResultEdges.Extent(), 40)"),
            _check("c_zero_faces", "内部结点达到 C0 判据的样条面数", 0,
                   "EXPECT_EQ(countC0BSplineFaces(aResult), 0)"),
        ]
        return _profile(params, checks,
                        "逐一选取八条底口边为种子；每一份结果都要满足完成、有效性、计数和连续性判据。",
                        "只扫描 B 样条面的内部 U/V 结点；任一方向重数 >= 对应次数，即将该面计一次。")
    if case == "regression-5":
        params.update({"圆柱": {"半径": 20, "高度": 50},
                       "圆台": {"底半径": 25, "顶半径": 12, "高度": 50},
                       "圆角": "Rational", "圆角半径": 4})
        checks = [
            _check("input_circle_edges", "每个输入的圆边数", 2, "EXPECT_EQ(aCircularEdgeCount, 2)"),
            _check("fillet_done", "圆边圆角完成", True, "ASSERT_TRUE(aFillet.IsDone())"),
            _check("result_present", "结果非空", True, "ASSERT_FALSE(aResult.IsNull())"),
            _check("result_valid", "结果拓扑有效", True, "EXPECT_TRUE(BRepCheck_Analyzer(aResult).IsValid())"),
            _check("torus_faces", "每个结果中的环面数", 1, "EXPECT_EQ(aTorusCount, 1)"),
            _check("bspline_faces", "每个结果中的 B 样条面数", 0, "EXPECT_EQ(aBSplineCount, 0)"),
        ]
        return _profile(params, checks, "分别对每个解析实体的每条圆边做圆角，不沿用原例的面数、边数或 C0 面判据。")
    params.update({"脊线拟合容差": 1e-4, "连续性请求": "C1"})
    approximate = case.startswith("neighborhood")
    if approximate:
        params.update({"导线": "两直线与两半圆组成的闭合跑道", "基准半径": 10, "基准直线长": 50,
                       "缩放倍数": [1, 1e4] if case == "neighborhood-1" else [0.1]})
    elif case == "regression-3":
        params.update({"导线": "四条四分之一圆弧", "圆半径": 20})
    else:
        params.update({"导线": "两条半椭圆弧", "基准长短半轴": [30, 20], "缩放倍数": [1, 1e4]})
    return _profile(params, [
        _check("curve_present", "脊线 B 样条非空", True, "ASSERT_FALSE(aCurve.IsNull())"),
        _check("curve_periodic", "脊线 B 样条周期性", True, "ASSERT_TRUE(aCurve->IsPeriodic())"),
        _check("closure_multiplicity", "首结点重数",
               "<= 曲线次数 - 2" if approximate else "= 曲线次数",
               "EXPECT_LE(aCurve->Multiplicity(1), aCurve->Degree() - 2)" if approximate
               else "EXPECT_EQ(aCurve->Multiplicity(1), aCurve->Degree())"),
    ], "这里直接检查脊线曲线，不把原例的圆角成品拓扑计数用于该分支。")


def _coons(cp, source):
    case = cp["id"]
    entry = {"original-0": "ValueUsesUForTheUDirectionBoundaries",
             "neighborhood-1": "ValueUsesIndependentUAndVRanges",
             "neighborhood-2": "ValueAgreesWithPartialDerivatives",
             "regression-3": "DiagonalOnSquare"}[case]
    if _entry(source) != entry:
        raise ValueError(f"{case}: main does not select {entry}")
    params = {"entrypoint": entry}
    distance = _tol(CONFUSION, "<=", "euclidean_distance")
    if case in ("original-0", "regression-3"):
        params.update({"基面": "XY 平面，10 x 10 正方形", "U域": [0, 10], "V域": [0, 10]})
        if case == "regression-3":
            params["UV采样"] = [[3, 3]]
            checks = [_check("diagonal_point", "对角线采样点位置", [3, 3, 0],
                             "aPatch.Value(3., 3.).Distance(gp_Pnt(3., 3., 0.))", distance)]
        else:
            samples = [
                ("corner_min_min", "左下角位置", "aUMin, aVMin", "aP00", [0, 0, 0]),
                ("corner_max_min", "右下角位置", "aUMax, aVMin", "aP10", [10, 0, 0]),
                ("corner_max_max", "右上角位置", "aUMax, aVMax", "aP11", [10, 10, 0]),
                ("corner_min_max", "左上角位置", "aUMin, aVMax", "aP01", [0, 10, 0]),
                ("mid_right", "右边中点位置", "aUMax, aVMid", "gp_Pnt(10., 5., 0.)", [10, 5, 0]),
                ("mid_left", "左边中点位置", "aUMin, aVMid", "gp_Pnt(0., 5., 0.)", [0, 5, 0]),
                ("mid_bottom", "底边中点位置", "aUMid, aVMin", "gp_Pnt(5., 0., 0.)", [5, 0, 0]),
                ("mid_top", "顶边中点位置", "aUMid, aVMax", "gp_Pnt(5., 10., 0.)", [5, 10, 0]),
                ("interior_point", "非对角线内部点位置", "3., 7.", "gp_Pnt(3., 7., 0.)", [3, 7, 0]),
            ]
            checks = [_check(key, label, coords, f"aPatch.Value({uv}).Distance({target})", distance)
                      for key, label, uv, target, coords in samples]
        return _profile(params, checks, "边界使用原生弧长参数域，比较的是空间距离。")
    if case == "neighborhood-1":
        params.update({"U域": [2, 5], "V域": [-3, -1], "U采样": [2, 2.9, 5], "V采样": [-3, -1.6, -1],
                       "基面": "z=5，x 从 -3 到 7，y 从 2 到 6"})
        return _profile(params, [
            _check("domain_first", "各边界参数起点", {"U向边": 2, "V向边": -3}, "ASSERT_DOUBLE_EQ(aFirst, isU ? 2. : -3.)"),
            _check("domain_last", "各边界参数终点", {"U向边": 5, "V向边": -1}, "ASSERT_DOUBLE_EQ(aLast, isU ? 5. : -1.)"),
            _check("sample_position", "九个参数组合的曲面点",
                   ["-3+10*(u-2)/3", "2+4*(v+3)/2", 5],
                   "aPatch.Value(aU, aV).Distance(anExpected)", distance),
        ], "前两项在四条边上作精确相等比较；位置比较是含等号的距离容差。")
    params.update({"U域": [0, 1], "V域": [0, 1], "U采样": [0.2, 0.3, 0.8], "V采样": [0.1, 0.7, 0.9],
                   "中心差分步长": 1e-5, "角点高度（00,10,11,01）": [0, 2, 0, 1]})
    derivative = _tol(1e-7, "<=", "vector_difference_norm")
    return _profile(params, [
        _check("domain_first", "四条边的参数起点", 0, "ASSERT_DOUBLE_EQ(aFirst, 0.)"),
        _check("domain_last", "四条边的参数终点", 1, "ASSERT_DOUBLE_EQ(aLast, 1.)"),
        _check("sample_position", "九个参数组合的曲面点", ["10*u", "10*v", "2*u+v-3*u*v"],
               "aPatch.Value(aU, aV).Distance(anExpected)", distance),
        _check("du_finite_difference", "U 向偏导与中心差分之差", 0, "(aNumU - aD1U.XYZ()).Modulus()", derivative),
        _check("dv_finite_difference", "V 向偏导与中心差分之差", 0, "(aNumV - aD1V.XYZ()).Modulus()", derivative),
        _check("du_analytic", "U 向偏导的解析目标", [10, 0, "2-3*v"], "(aD1U - gp_Vec(10., 0., 2. - 3. * aV)).Magnitude()", derivative),
        _check("dv_analytic", "V 向偏导的解析目标", [0, 10, "1-3*u"], "(aD1V - gp_Vec(0., 10., 1. - 3. * aU)).Magnitude()", derivative),
    ], "边界端点作精确相等比较；曲面位置、数值差分和解析偏导各有自己的判据。")


def _inertia(k, cp, source):
    width, depth, height, offset = _scalars(source, "width", "depth", "height", "offset")
    mass = width*depth*height
    diag = [mass*(depth**2 + height**2)/12, mass*(width**2 + height**2)/12,
            mass*(width**2 + depth**2)/12]
    params = {"宽": width, "深": depth, "高": height, "参考平面Z": offset,
              "表面Z": offset+height,
              "惯性对角解析式": ["m*(d^2+h^2)/12", "m*(w^2+h^2)/12", "m*(w^2+d^2)/12"]}
    checks = [_check("face_done", "平面面片构造成功", True, "if (!make.IsDone()) return 2;")]
    center = [width/2, depth/2, offset+height/2]
    if k == "1587":
        solid = cp["id"] == "regression-3"
        params["积分路径"] = ("长方体 BRepGProp::VolumeProperties" if solid else
                              "BRepGProp_Vinert 平面参考、自适应重载")
        if not solid:
            params.update({"积分位置点": [0, 0, 0], "积分精度请求": 1e-8})
        checks.append(_check("mass", "质量", mass, "std::abs(props.Mass()-mass)<1e-9", _tol(1e-9)))
        note = ("此对照使用实体质量属性，不把平面自适应积分视为已测试。" if solid else
                "积分精度请求与结果的绝对误差上限不同；没有额外的质心位置断言。")
    else:
        params.update({"惯性路径": "BRepGProp_Vinert 的矩阵", "惯性积分位置点": center,
                       "质量及质心路径": "BRepGProp_VinertGK", "GK位置点": [0, 0, 0],
                       "GK精度请求": 1e-8, "GK最后一参": True})
        checks.extend([
            _check("gk_mass", "GK 质量", mass, "std::abs(gk.Mass()-mass)<1e-9", _tol(1e-9)),
            _check("gk_centroid", "GK 质心位置", center, "gk.CentreOfMass().Distance(gp_Pnt(",
                   _tol(1e-9, "<", "euclidean_distance")),
        ])
        note = "质量和质心读自 GK 积分；六个矩阵分量取自另一 Vinert 对象，不是 GK 惯性矩阵。"
    for i, axis in enumerate("xyz"):
        for j in range(i, 3):
            term = axis+"xyz"[j]
            checks.append(_check("i_"+term, "质心惯性矩阵分量 I"+term, diag[i] if i == j else 0,
                                 "std::abs(value-target)<1e-9", _tol(1e-9)))
    return _profile(params, checks, note, "只验上三角的六个独立分量，没有对称位置的重复读数。")


def _helices(cp, source):
    case = cp["id"]
    if case == "thick_solid":
        return _profile(
            {"几何": "圆形截面与正八边形截面放样后加厚",
             "圆截面": {"中心": [0, 0, 0], "半径": 50},
             "八边形截面": {"中心": [0, 0, 100], "外接半径": 55, "边数": 8},
             "加厚距离": 2, "加厚构造容差": 1e-3, "连接": "GeomAbs_Intersection"},
            [_check("circle_wire_present", "圆截面线框非空", True, "if (aCircleWire.IsNull()) return 2;"),
             _check("octagon_wire_present", "八边形截面线框非空", True, "if (anOctWire.IsNull()) return 2;"),
             _check("loft_done", "放样完成", True, "if (!aLoftMaker.IsDone()) return 3;"),
             _check("thick_solid_done", "加厚构造完成", True, "aThickMaker.IsDone() ? 0 : 4")],
            "此健康回归以 done=1 验收加厚完成；没有螺旋管融合，也没有检查体积、实体数或成品有效性。")
    scenario = {"original": 0, "swapped": 1, "translated": 2, "separate": 3}[case]
    if f"const int scenario = {scenario};" not in source:
        raise ValueError(f"{case}: scenario disagrees with source")
    params = {"场景": scenario, "螺旋半径": 50, "管半径": 6, "圈数": [1, 6],
              "第一管螺旋角（度）": 2.278524728621996, "第二管螺旋角增量（度）": 5.724061592216415,
              "扫掠模式": "Frenet", "扫掠容差": [1e-5, 1e-5, 1e-2],
              "体积积分精度请求": 1e-6,
              "操作数顺序": ["B", "A"] if scenario == 1 else ["A", "B"],
              "平移": ({"A及B": [40, -25, 15]} if scenario == 2 else
                       {"仅B": [500, 0, 0]} if scenario == 3 else "无")}
    return _profile(params, [
        _check("sweep_done", "两根管的扫掠均完成", True, "!sweep.IsDone() || !sweep.MakeSolid()"),
        _check("sweep_solid", "两根管的扫掠结果均能固化", True, "!sweep.IsDone() || !sweep.MakeSolid()"),
        _check("fuse_done", "融合完成", True, "!fuse.IsDone() || fuse.HasErrors()"),
        _check("fuse_errors", "融合错误标志", False, "!fuse.IsDone() || fuse.HasErrors()"),
        _check("result_valid", "融合结果拓扑有效", True, "const bool ok = valid &&"),
        _check("result_solids", "结果的不同实体数", 2 if scenario == 3 else 1,
               "countSolids(fuse.Shape()) == expectedSolids"),
        _check("overlap_removed", "融合移除的重叠体积", 0 if scenario == 3 else 14.398121,
               "std::abs(removed - expectedOverlap) <= 0.01", _tol(0.01, "<=")),
    ], "重叠量 = 两原管体积之和 - 融合体积；第一条打印语句中的固定 expected 字样不是判据。")


def _uv_hint(source):
    u, v, scale, dx = _scalars(source, "hintU", "hintV", "scale", "displacement")
    return _profile(
        {"UV提示": [u, v], "模型缩放倍数": scale, "X向位移": dx, "U和V次数": [1, 1],
         "塌缩边": "v=0", "位置求解精度": CONFUSION, "采样位置": "塌缩边" if v == 0 else "内部点"},
        [_check("uv_hint", "返回的参数位置", [u, v], "result.Distance(hint)<1e-12",
                _tol(1e-12, "<", "euclidean_distance")),
         _check("space_residual", "重新求值得到的空间残差", 0, "residual<Precision::Confusion()",
                _tol(CONFUSION, "<", "euclidean_distance"))],
        "UV 距离是二维范数；空间残差是曲面求值点到目标点的三维距离，不能相互代替。")


def _offset_plane(source):
    distance, u, v = _scalars(source, "distance", "u", "v")
    flip = re.search(r"reverseU=(true|false), reverseV=(true|false)", source)
    orient = re.search(r"orientation\((\d+),(\d+),(\d+)\)", source)
    params = {"平面基点": [1, 2, 3], "轴向定义向量": [int(v) for v in orient.groups()],
              "反转U": flip[1] == "true", "反转V": flip[2] == "true", "偏置距离": distance,
              "采样UV": [u, v], "目标点": "P(u,v) + distance * normalize(dP/du × dP/dv)"}
    tol = _tol(1e-12, "<", "euclidean_distance")
    return _profile(params, [
        _check("native_offset_error", "原生偏移面点到目标点的距离", 0, "nativeError<1e-12", tol),
        _check("equivalent_present", "等效曲面存在（误差非负）", True, "equivalentError>=0"),
        _check("equivalent_offset_error", "等效曲面点到目标点的距离", 0,
               "equivalentError<1e-12", tol, "等效面存在时"),
    ], "目标使用反转后曲面的有向 UV 法线；等效面缺失时误差记为 -1，不算通过。")


def _offset_2d(source):
    shift, radius, offset = _scalars(source, "shift", "radius", "offset")
    lo, hi = shift+0.25, shift+1.75
    return _profile(
        {"参数平移": shift, "基圆半径": radius, "偏置": offset, "裁剪域": [lo, hi],
         "参数采样": "在原裁剪域内等分为 12 段，含首尾共 13 点"},
        [_check("domain_first", "偏置曲线起始参数", lo, "std::abs(low-first)<1e-12", _tol(1e-12)),
         _check("domain_last", "偏置曲线结束参数", hi, "std::abs(high-last)<1e-12", _tol(1e-12)),
         _check("offset_position", "十三个参数位置的二维点", [f"{radius+offset:g}*cos(u)", f"{radius+offset:g}*sin(u)"],
                "curve.EvalD0(u).Distance(expected)<1e-11", _tol(1e-11, "<", "euclidean_distance"))],
        "比较的是原始数值参数域，不把首尾参数折回一个周期；点坐标另作欧氏距离判定。")


def _offset_3d(source):
    major, minor, offset = _scalars(source, "major", "minor", "offset")
    target = -major-offset*(major/minor)**2
    return _profile(
        {"长半轴": major, "短半轴": minor, "偏置": offset, "法线": [0, 0, 1], "采样参数": 0,
         "解析D2.X": "-major - offset*(major/minor)^2"},
        [_check("third_call_d_two_x", "三阶求值返回的二阶导数 X 分量", target,
                "std::abs(actual-expected)<1e-12", _tol(1e-12)),
         _check("second_call_d_two_x", "二阶求值返回的二阶导数 X 分量", target,
                "std::abs(lower-expected)<1e-12", _tol(1e-12))],
        "两次调用分别与解析目标比较；没有直接断言两次结果之差，也没有对 D3 或其他分量评分。")


def describe(issue, cp, source):
    """Return a JSON-serializable profile without loading or running an OCCT case."""
    if not issue.startswith("occt-github-") or cp.get("issue_id", issue) != issue:
        raise ValueError(f"Unexpected issue: {issue}")
    k = issue.removeprefix("occt-github-")
    if k == "1163":
        return _sealed(cp)
    if k == "1177":
        return _opposed_fillet(cp)
    if k == "1371":
        return _closed_rims(cp)
    if k == "1501":
        return _periodic_spines(cp, source)
    if k == "1550":
        return _coons(cp, source)
    if k in ("1587", "1601"):
        return _inertia(k, cp, source)
    if k == "1610":
        return _helices(cp, source)
    if k in ("1701", "1702", "1738"):
        return _shared_fillet(k, cp)
    return {"1634-singularity": _uv_hint, "1644-offset-plane": _offset_plane,
            "1644-offset2d": _offset_2d, "1644-offset3d": _offset_3d}[k](source)
