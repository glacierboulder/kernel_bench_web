"""Static specifications for the 15 numbered C++ geometry suites. No kernel calls."""

from pathlib import PurePosixPath


_TOPOLOGY = {
    "vertex": "顶点数", "edge": "边数", "wire": "线框数", "face": "面数",
    "shell": "壳数", "solid": "实体数", "compsolid": "复合实体数", "compound": "复合形体数",
}


class _Spec:
    def __init__(self, variant, cp):
        self.v = variant
        self.cp = cp
        self.params = {"variant": variant}
        self.checks = []
        self.notes = []

    def fixture(self):
        self.params["model_inputs"] = [
            PurePosixPath(path).name for path in self.cp["runner_options"]["inputs"]
        ]

    def check(self, key, label, expected, anchor, *, tolerance=None, when=None):
        row = dict(id=key, label=label, expected=expected, anchor=anchor)
        if tolerance is not None:
            row["tolerance"] = tolerance
        if when is not None:
            row["when"] = when
        self.checks.append(row)

    def valid(self, anchor):
        self.check("shape_valid", "结果形体有效", True, anchor)

    def measure(self, key, label, expected, anchor, op, tol, *, kind="absolute", when=None):
        self.check(key, label, expected, anchor,
                   tolerance={"kind": kind, "operator": op, "value": tol}, when=when)

    def counts(self, names, values, anchors):
        if isinstance(anchors, str):
            anchors = [anchors] * len(names)
        if len(names) != len(values) or len(names) != len(anchors):
            raise ValueError("topology table length mismatch")
        for kind, n, anchor in zip(names, values, anchors):
            self.check(kind + "_count", _TOPOLOGY[kind], n, anchor)

    def pair(self, left, right, translation):
        self.fixture()
        self.params["operand_order"] = [right, left] if self.v == "swapped" else [left, right]
        if self.v == "translated":
            self.params["translation_both"] = translation


def _23214(p):
    normal = p.v == "normal"
    original = p.v == "original"
    p.params["operation"] = "BRepAlgoAPI_Section / BOPTools_DSFiller"
    if normal:
        p.params.update(xy_face_uv=[[-2, 1], [-1, 1]], xz_face_uv=[[-5, 5], [-1, 1]],
                        common_origin=[0, 0, 0], common_u_direction=[1, 0, 0])
    else:
        p.pair("argv[1] 面", "argv[2] 壳", [17, -11, 3])
    kinds = ("vertex", "edge", "wire", "face", "compound")
    values = (2, 1, 0, 0, 1) if normal else (4, 2, 0, 0, 1)
    if original:
        p.counts(kinds, values, ["vertices.Extent()==4", "edges.Extent()==2", "wires.Extent()==0",
                                "faces.Extent()==0", "compounds.Extent()==1"])
        p.valid("bool pass=valid &&")
        p.measure("total_length", "交边总长", 2.94086, "std::abs(props.Mass()-2.94086)<0.0001", "<", 1e-4)
    else:
        p.counts(kinds, values, "map.Extent()==expected[i]")
        p.valid("bool ok = valid &&")
        p.measure("total_length", "交边总长", 3 if normal else 2.94086,
                  "abs(length-(normal ? 3.0 : 2.94086))<=0.0001", "<=", 1e-4)
    p.notes.append("拓扑按 IndexedMap 去重。filler 未就绪或截交未完成时，不产生正式几何判据值。")


def _23612(p):
    major, minor, v0, v1, sweep, span = {
        "original-0": (10, 2, "0.5*pi", "1.5*pi", "0.25*pi", "pi"),
        "neighborhood-1": (15, 3, "0.5*pi", "1.5*pi", "0.25*pi", "pi"),
        "neighborhood-2": (10, 2, "0.5*pi", "1.5*pi", "0.5*pi", "pi"),
        "regression-3": (10, 2, "-0.25*pi", "0.25*pi", "0.25*pi", "0.5*pi"),
    }[p.v]
    p.params.update(operation="BRepPrimAPI_MakeTorus", origin=[0, 0, 0], axis=[0, 0, 1],
                    major_radius=major, minor_radius=minor, v_start_rad=v0, v_end_rad=v1, sweep_rad=sweep)
    p.valid("const bool pass=valid &&")
    p.check("torus_face_count", "环面侧面数", 1, "lateral==1")
    p.measure("u_span", "环面侧面 U 参数跨度", sweep,
              "std::abs(surface.LastUParameter()-surface.FirstUParameter()-sweep)<1e-10",
              "<", 1e-10, when="对每个类型为 GeomAbs_Torus 的面")
    p.measure("v_span", "环面侧面 V 参数跨度", span,
              "std::abs(surface.LastVParameter()-surface.FirstVParameter()-(v1-v0))<1e-10",
              "<", 1e-10, when="对每个类型为 GeomAbs_Torus 的面")
    p.notes.append("比较的是参数区间长度，未断言起止参数的绝对值；构造异常不能记为跨度不合格。")


def _23738(p):
    normal = p.v == "normal"
    original = p.v == "original"
    p.params["operation"] = "BRepAlgoAPI_Fuse / BOPTools_DSFiller"
    if normal:
        p.params.update(cylinders=[{"origin": [0, 0, -2], "axis": [0, 0, 1], "x_dir": [1, 0, 0]},
                                   {"origin": [-2, 0, 0], "axis": [1, 0, 0], "x_dir": [0, 1, 0]}],
                        radius_both=1, height_both=4,
                        rotation_both={"origin": [0, 0, 0], "axis": [0, 1, 0], "degrees": 13})
    else:
        p.pair("argv[1]", "argv[2]", [17, -11, 3])
    p.valid("ok=valid;")
    if normal:
        p.counts(("solid",), (1,), "normal ? i!=5 || map.Extent()==1")
        p.measure("volume", "融合体积", "8*pi - 16/3",
                  "std::abs(prop.Mass()-target)<=(normal ? .001 : 1)", "<=", 0.001)
        p.notes.append("健康例仅约束实体数；其余六类拓扑虽然输出，但不参与此分支的验收。")
    else:
        p.counts(("vertex", "edge", "wire", "face", "shell", "solid", "compound"),
                 (8, 12, 8, 6, 1, 0, 1), "map.Extent()==expected[i]")
        anchor = "std::abs(prop.Mass()-225009)<1" if original else "std::abs(prop.Mass()-target)<=(normal ? .001 : 1)"
        p.measure("surface_area", "融合结果面积", 225009, anchor, "<" if original else "<=", 1)
    p.notes.append("filler 未就绪或融合未完成不是已完成结果的几何误差；含 done=0 的输出亦应单独归类。")


def _24060(p):
    x = 3.5 if p.v == "translated" else 0
    away = p.v == "normal"
    p.params.update(operation="BOPAlgo_Builder", face_corners=[[x, 0, 0], [x, 0, 1], [x+1, 0, 1], [x+1, 0, 0]],
                    added_point=[x, 2 if away else 0, 1],
                    operand_order=["顶点", "面"] if p.v == "swapped" else ["面", "顶点"],
                    coincident_selection={"distance_to": "added_point", "operator": "<", "value": 1e-8})
    n = 5 if away else 4
    p.counts(("vertex", "edge", "face"), (n, 4, 1),
             [f"vertices.Extent()=={n}", "edges.Extent()==4", "faces.Extent()==1"])
    p.check("coincident_vertex_count", "新增点位置处不同拓扑顶点数", 1, "coincident==1")
    p.measure("surface_area", "结果面积", 1, "std::abs(surf.Mass()-1.)<1.e-7", "<", 1e-7)
    p.valid("&& valid;")
    p.notes.append("按拓扑身份去重后，以距新增点严格小于 1e-8 计数。builder 报错或返回空句柄时虽写 FAIL，未测共点数。")


def _24286(p):
    normal = p.v == "normal"
    p.params.update(operation="BRepAlgoAPI_Section", approximation=True, pcurve_on_first=True, pcurve_on_second=True)
    if normal:
        p.params.update(plane_normals=[[0, 0, 1], [1, 0, 0]], common_origin=[0, 0, 0],
                        face_uv=[[[-4, 4], [-4, 4]], [[-3, 3], [-3, 3]]])
    else:
        p.pair("输入第 1 个直接子形体", "输入第 2 个直接子形体", [3, -2, 1])
    e, v = (1, 2) if normal else (2, 3)
    p.counts(("edge", "vertex"), (e, v), [f"e.Extent()=={e}", f"v.Extent()=={v}"])
    p.valid("bool ok=valid &&")
    p.measure("total_length", "截交总长（毫米）", 6 if normal else 72.4222,
              "std::abs(p.Mass()-6) <= 1e-06" if normal else "std::abs(p.Mass()-72.4222) <= 0.01",
              "<=", 1e-6 if normal else 0.01)
    p.notes.append("只有截交完成且有非空形体句柄才计量；读取或选择操作数的失败也不产生几何判据值。")


def _25163(p):
    normal = p.v == "normal"
    p.params["operation"] = "BRepAlgoAPI_Common"
    if normal:
        p.params.update(plane_origin=[0, 0, 0], plane_normal=[0, 0, 1],
                        face_uv=[[[0, 4], [0, 4]], [[2, 6], [0, 4]]])
    else:
        p.pair("输入第 1 个唯一面", "输入第 2 个唯一面", [2, 0, 0])
        p.params["required_input_face_count"] = 2
    p.check("result_present", "公共部分结果句柄非空", True, "if(!op.IsDone()||op.Shape().IsNull())",
            when="公共运算已完成")
    p.counts(("vertex", "edge", "face"), (4, 4, 1),
             ["vertices.Extent()==4", "edges.Extent()==4", "faces.Extent()==1"])
    p.valid("&& valid &&")
    p.measure("surface_area", "公共区域面积", 8 if normal else 3417.71,
              "std::abs(area.Mass()-8.0)<1.e-6" if normal else "std::abs(area.Mass()-3417.71)<.1",
              "<", 1e-6 if normal else .1)
    p.notes.append("原输出 empty=1 合并了未完成与空句柄，不能凭该文字断定几何失败；已完成的无面复合形体不满足面数。壳数仅打印。")


def _25199(p):
    normal = p.v == "normal"
    original = p.v == "original"
    p.params.update(operation="BRepFilletAPI_MakeFillet", fillet_type="ChFi3d_Rational",
                    fillet_parameters=[.01, 1e-4, 1e-5, 1e-4, 1e-5, .001],
                    continuity="GeomAbs_C1", continuity_tolerance=.01, fillet_radius=9,
                    input_edge_index=1 if normal else 15, edge_indexing="TopExp::MapShapes / IndexedMap，从 1 起")
    if normal:
        p.params["box_dimensions"] = [100, 100, 100]
    else:
        p.fixture()
        if p.v == "rotated":
            p.params["rotation"] = {"origin": [0, 0, 0], "axis": [1, 2, 3], "degrees": 15}
        elif p.v == "translated":
            p.params["translation"] = [10, 0, 0]
    if original:
        p.check("minimum_edge_count", "可索引的结果边数", ">= 21", "if(edges.Extent()<21) return 1;")
        p.notes.append("仅原例要求存在第 21 条结果边并打印其容差，未对该边的读数单独设置数值阈值。")
    p.check("maximum_tolerance", "整个结果的最大容差（毫米）", "0 <= maximum <= 0.001",
            "maximum>=0. && maximum<=.001")
    n = 7 if normal else 14
    p.counts(("face",), (n,), f"faces.Extent()=={n}")
    p.valid("const bool ok=valid &&")
    p.measure("surface_area", "圆角结果面积（平方毫米）",
              "60000 - 1800 + 450*pi - 162*(1-pi/4)" if normal else 197055.036,
              "std::abs(p.Mass()-(60000-1800+450*acos(-1.)-162*(1-acos(-1.)/4)))<.2" if normal
              else "std::abs(p.Mass()-(197055.036))<.2", "<", .2)
    p.notes.append("最大容差从整个结果的 GlobalTolerance(1) 取得。输入、圆角未完成或构造异常不应记作容差超限。")


def _25237(p):
    scenario = {"original": 0, "translation": 1, "rotation": 2, "disjoint": 3}[p.v]
    disjoint = scenario == 3
    p.params.update(operation="BRepAlgoAPI_Common", scenario=scenario,
                    model_inputs=["bug25237_b26.brep", "bug25237_b5.brep"],
                    operand_orders=[["x", "y"], ["y", "x"]])
    if scenario == 1:
        p.params["translation_both"] = [17, -13, 9]
    elif scenario == 2:
        p.params["rotation_both"] = {"origin": [0, 0, 0], "axis": [0, 0, 1], "degrees": 37}
    elif disjoint:
        p.params["translation_second_only"] = [0, 10, 0]
    else:
        p.params["transform"] = "恒等变换"
    if not disjoint:
        p.params.update(reference_radius=9.8729, reference_arc_parameters=[4.52772714604059, 4.53785605518526])
    for swap, order in enumerate(("x, y", "y, x")):
        when = f"swap={swap}：Common({order}) 已完成、无错误且结果句柄非空"
        p.check(f"swap_{swap}_edge_count", f"顺序 {swap} 的交叠边数", 0 if disjoint else 1,
                "edges == (scenario == 3 ? 0 : 1)", when=when)
        p.measure(f"swap_{swap}_length", f"顺序 {swap} 的交叠总长",
                  0 if disjoint else "9.8729 * (4.53785605518526 - 4.52772714604059)",
                  "std::abs(props.Mass() - expected) < 1e-6", "<", 1e-6, when=when)
    p.notes.append("两个方向都须通过。分离时有效的空公共部分可为零边、零长；空句柄、未完成或 HasErrors 均在计量前退出。边数用 Explorer 逐项计数。")


def _25450(p):
    control = p.v == "control"
    p.params.update(operation="BRepAlgoAPI_Cut / BOPAlgo_PaveFiller", subtraction="a - b")
    if control:
        p.params.update(object_box_dimensions=[10, 10, 10], tool_box_corners=[[5, -1, -1], [12, 11, 11]])
    else:
        p.fixture()
        p.params["operand_order"] = ["argv[1] 被减形体", "argv[2] 工具"]
        if p.v in ("tool_box", "object_box"):
            p.params["additional_box"] = {"target": "b" if p.v == "tool_box" else "a",
                                          "origin": [1000, 1000, 1000], "dimensions": [2, 3, 4]}
    p.check("area_finite", "面积为有限数", True, "std::isfinite(props.Mass())")
    p.measure("surface_area", "差集面积", 400 if control else 2523.48 if p.v == "object_box" else 2471.48,
              "std::abs(props.Mass()-expected) < (control?1.e-6:0.1)", "<", 1e-6 if control else .1)
    if control:
        p.valid("!control || (valid &&")
        p.counts(("face", "solid"), (6, 1), ["faces==6", "solids==1"])
        p.notes.append("健康例额外检验有效性、面数及实体数；顶点和边数仅打印。")
    else:
        p.notes.append("顶点、边、面、实体数及有效性均仅打印，未参与本例的最终布尔判断。")
    p.notes.append("pave filler 出错、差集未完成或空句柄均在面积判定之前退出。")


def _25715(p):
    control = p.v == "control"
    p.params.update(operation="BOPAlgo_CUT / PerformWithFiller", subtraction="a - b",
                    cylinder_a={"radius": .069, "height": .6, "rotation_degrees": [["Z", 90]]},
                    cylinder_b={"radius": .024, "height": .4, "rotation_degrees": [["Y", 90], ["X", -45]],
                                "translation_after_rotation": [-.2, 0, .48]},
                    rotation_origin=[0, 0, 0], filler_fuzzy_value=0, filler_and_cut_parallel=False)
    if p.v == "translated":
        p.params["translation_both"] = [2, 3, 1]
    elif p.v == "rotated":
        p.params["rotation_both"] = {"origin": [0, 0, 0], "axis": [0, 0, 1], "degrees": 20}
    elif control:
        p.params["additional_tool_translation"] = [0, 0, 2]
    p.counts(("vertex", "edge", "wire", "face", "shell", "solid", "compsolid", "compound"),
             (2, 3, 3, 3, 1, 1, 0, 1) if control else (4, 6, 6, 4, 1, 1, 0, 1),
             "m.Extent()==expected[i]")
    p.valid("ok=ok && valid &&")
    p.measure("volume", "差集体积", .0089742735742446 if control else .0087283,
              "std::abs(vp.Mass()-0.0087283)<0.000002" if p.v == "original" else
              'std::abs(vp.Mass()-(mode=="control"?0.0089742735742446:0.0087283))<0.000002',
              "<", 2e-6)
    p.notes.append("每类拓扑用独立 IndexedMap 计数；各类总和只打印。filler 或差集出错不等于计数或体积不合格。")


def _25820(p):
    normal = p.v == "normal"
    p.params.update(operation="BRepAlgoAPI_Section", approximation=True)
    if normal:
        p.params.update(common_origin=[0, 0, 0], plane_normals=[[0, 0, 1], [0, 1, 0]],
                        face_uv=[[[-2, 2], [-2, 2]], [[-3, 3], [-3, 3]]])
        target, literal = 4, "4."
    else:
        p.fixture()
        p.params["face_indices"] = [4, {"original": 2, "plane2": 4, "plane3": 3}[p.v]]
        target, literal = (2.5e-5, "2.5e-5") if p.v == "original" else (2.5348669440044e-5, "2.5348669440044e-5")
    p.valid("const bool good=valid &&")
    p.counts(("edge", "vertex"), (1, 2), ["edges.Extent()==1", "vertices.Extent()==2"])
    p.measure("total_length", "截交总长", target, f"std::abs(length.Mass()-{literal})<1.e-8", "<", 1e-8)
    p.notes.append("done=0 同时覆盖未完成和空句柄，两者均未产生边数或长度读数；读模或选面异常也不是长度超差。")


def _25828(p):
    control = p.v == "control"
    p.params.update(operation="BRepAlgoAPI_Section", approximation=True, pcurve_on_first=True, pcurve_on_second=True,
                    fuzzy_value=0, run_parallel=False)
    if control:
        p.params.update(vertical_planes_x=[2, 5], vertical_face_uv=[[0, 10], [-1, 1]],
                        vertical_normal=[1, 0, 0], vertical_u_direction=[0, 1, 0],
                        horizontal_z=0, horizontal_face_uv=[[-1, 7], [-1, 11]],
                        horizontal_normal=[0, 0, 1], horizontal_u_direction=[1, 0, 0])
    else:
        p.fixture()
        if p.v == "rotated":
            p.params["rotation_both"] = {"origin": [0, 0, 0], "axis": [0, 0, 1], "radians": .13}
        elif p.v == "translated":
            p.params["translation_both"] = [1, 3, -2]
    p.valid("const bool ok = valid &&")
    p.check("length_finite", "截交长度为有限数", True, "std::isfinite(props.Mass())")
    p.measure("total_length", "截交总长", 20 if control else 264.314,
              "std::abs(props.Mass()-expected) <= (control?1.e-6:0.01*expected)", "<=", 1e-6 if control else .01,
              kind="absolute" if control else "relative_to_expected")
    if control:
        p.counts(("edge", "face"), (2, 0), ["edges==2", "faces==0"])
        p.notes.append("两处交段共有 2 条边、0 个面；仅诊断输出顶点和实体数。")
    else:
        p.notes.append("总长容差为参考值的 1%，含边界；顶点、边、面和实体数仅打印，不是本例判据。")
    p.notes.append("截交未完成或空句柄时不会进入几何判定。")


def _25982(p):
    normal = p.v == "normal"
    original = p.v == "original"
    p.params["operation"] = "BOPAlgo_Builder / BOPAlgo_PaveFiller"
    if normal:
        p.params.update(plane_origin=[0, 0, 0], plane_normal=[0, 0, 1],
                        face_uv=[[[-2, -1], [-1, 1]], [[1, 2], [-1, 1]]])
    else:
        p.pair("原形体的第 4 个面", "镜像副本的第 4 个面", [.125, -.25, .5])
        p.params.update(mirror_plane={"origin": [0, 0, 0], "normal": [1, 0, 0]}, face_index=4)
    if not original:
        p.params["filler_and_builder_parallel"] = False
        p.check("area_finite", "结果面积为有限数", True, "std::isfinite(surf.Mass())")
    p.counts(("vertex", "edge", "wire", "face", "shell", "solid"),
             (8, 8, 2, 2, 0, 0) if normal else (6, 11, 4, 2, 0, 0),
             "entries.Extent() == expected[i]" if original else "map.Extent() == expected[i]")
    p.measure("surface_area", "总体面积", 4 if normal else 306.285,
              "std::abs(area-306.285) <= 306.285*0.01" if original else
              "std::abs(surf.Mass()-reference) <= 0.01*reference", "<=", .01, kind="relative_to_expected")
    p.notes.append("判据是结果整体的拓扑计数和面积；未单独断言哪侧被分割，也未检查 BRepCheck 有效性。filler 或 builder 异常不计为几何误差。")


def _28366(p):
    p.params.update(operation="BRepAlgoAPI_Common", adaptive_integration_epsilon=1e-8)
    if p.v == "box":
        p.params.update(box_dimensions=[10, 20, 30], plane_z=[15, 40], plane_normal=[0, 0, 1],
                        operand_order=["平面", "方体"])
        for z, target in [(15, 200), (40, 0)]:
            when = f"z={z}，Common 已完成"
            p.check(f"z_{z}_no_warnings", f"z={z} 公共运算无警告", True, "common.HasWarnings()", when=when)
            p.measure(f"z_{z}_area", f"z={z} 的自适应积分面积", target,
                      "std::abs(p.Mass() - (z == 15 ? 200. : 0.)) > 1e-8", "reject_if_gt", 1e-8, when=when+"且无警告")
        p.notes.append("z=40 时平面在方体外，零面积是正确结果。此例仅在误差 > 1e-8 时拒绝，未另断言有限性、面数或有效性。")
        return
    angles = {"original": [0], "rotate37": [0, 37], "rotate90": [0, 90]}[p.v]
    p.params.update(model_inputs=["fuselage-derived.brep"], angles_degrees=angles, operand_order=["平面", "机身"],
                    plane_origin=[0, 0, 0], plane_normal=[0, 0, 1],
                    plane_x_direction=["cos(angle_rad)", "sin(angle_rad)", 0],
                    reference="当前程序在 0 度时求得的 adaptive.Mass()")
    for angle in angles:
        key = f"angle_{angle}_"
        when = f"angle={angle} 度，Common 已完成且结果句柄非空"
        p.check(key+"face_count", f"{angle} 度的面数", 1, "faces != 1", when=when)
        p.check(key+"no_warnings", f"{angle} 度公共运算无警告", True,
                "faces != 1 || common.HasWarnings()", when=when)
        p.check(key+"shape_valid", f"{angle} 度的结果有效", True, "!BRepCheck_Analyzer(result).IsValid()", when=when)
        p.check(key+"area_finite", f"{angle} 度自适应积分面积有限", True, "!std::isfinite(adaptive.Mass())", when=when)
        p.check(key+"area_positive", f"{angle} 度自适应积分面积为正", "> 0", "adaptive.Mass() <= 0", when=when)
        p.measure(key+"reference_area", f"{angle} 度自适应面积与零度基准的一致性", "adaptive_area_at_0_degrees",
                  "std::abs(adaptive.Mass()-reference) > reference*1e-4", "<=", 1e-4,
                  kind="relative_to_expected", when=when)
    p.notes.append("零度先将自身自适应面积赋给 reference；并非已知的固定面积。默认积分面积只打印，不与自适应值作差。面数为 Explorer 遍历次数。")
    p.notes.append("读模失败、未完成或空句柄时无有效面积读数。")


def _33570(p):
    p1, p2, r1, r2 = {
        "original-0": ([0, 5.5, 18], [0, 4.5, 14], 4, 1),
        "neighborhood-1": ([7, -2.5, 30], [7, -3.5, 26], 4, 1),
        "neighborhood-2": ([0, 11, 36], [0, 9, 28], 8, 2),
        "regression-3": ([0, 5.5, 18], [0, 4.5, 10], 4, 1),
    }[p.v]
    disjoint = p.v == "regression-3"
    scaled = p.v == "neighborhood-2"
    p.params.update(operation="BRepAlgoAPI_Cut", subtraction="sphere_1 - sphere_2",
                    center_1=p1, center_2=p2, r1=r1, r2=r2,
                    d="distance(center_1, center_2)", sum="r1+r2", gap="r1-r2",
                    lens="0 if d>=sum else pi*(sum-d)^2*(d^2+2*d*sum-3*gap^2)/(12*d)",
                    lens_branch="d >= sum" if disjoint else "d < sum")
    p.valid("bool pass=BRepCheck_Analyzer(cut.Shape()).IsValid();")
    p.measure("volume", "差集相对球交叠解析式的体积", "4*pi*r1^3/3 - lens",
              "std::abs(props.Mass()-expected)<8e-5" if scaled else "std::abs(props.Mass()-expected)<1e-5",
              "<", 8e-5 if scaled else 1e-5)
    p.counts(("vertex", "edge", "wire", "face"), (2, 3, 1, 1) if disjoint else (4, 7, 2, 2),
             "map.Extent()==topology[i]")
    p.notes.append("分离分支的交叠体积为零，差集保留第一球的完整体积；缩放分支按原代码使用 8e-5 的绝对体积容差。差集未完成时没有几何测量值。")


_PAIR_VARIANTS = ("original", "swapped", "translated", "normal")
_NUMBERED_VARIANTS = ("original-0", "neighborhood-1", "neighborhood-2", "regression-3")
_REGISTRY = {
    "occt-23214": (_23214, _PAIR_VARIANTS),
    "occt-23612": (_23612, _NUMBERED_VARIANTS),
    "occt-23738": (_23738, _PAIR_VARIANTS),
    "occt-24060": (_24060, _PAIR_VARIANTS),
    "occt-24286": (_24286, _PAIR_VARIANTS),
    "occt-25163": (_25163, _PAIR_VARIANTS),
    "occt-25199": (_25199, ("original", "rotated", "translated", "normal")),
    "occt-25237": (_25237, ("original", "translation", "rotation", "disjoint")),
    "occt-25450": (_25450, ("original", "tool_box", "object_box", "control")),
    "occt-25715": (_25715, ("original", "rotated", "translated", "control")),
    "occt-25820": (_25820, ("original", "plane2", "plane3", "normal")),
    "occt-25828": (_25828, ("original", "rotated", "translated", "control")),
    "occt-25982": (_25982, _PAIR_VARIANTS),
    "occt-28366": (_28366, ("original", "rotate37", "rotate90", "box")),
    "occt-33570": (_33570, _NUMBERED_VARIANTS),
}


def describe(issue, cp, source):
    """Describe only checks actually asserted by the selected checkpoint source."""
    describe_case, variants = _REGISTRY[issue]
    prefix = issue.split("-", 1)[1] + "-"
    cp_id = cp["id"]
    variant = cp_id[len(prefix):] if cp_id.startswith(prefix) else cp_id
    if cp.get("issue_id", issue) != issue or variant not in variants:
        raise ValueError(f"{issue}/{cp_id}: unknown checkpoint")
    spec = _Spec(variant, cp)
    describe_case(spec)
    for row in spec.checks:
        anchor = row["anchor"]
        if not anchor or "\n" in anchor or anchor not in source:
            raise ValueError(f"{issue}/{cp_id}/{row['id']}: missing source assertion {anchor!r}")
    spec.notes.append("编译、依赖、输入或构造错误不是已完成结果的几何失败；本记录仅描述源码断言，不是运行回执。")
    return {"parameters": spec.params, "checks": spec.checks, "notes": spec.notes}
