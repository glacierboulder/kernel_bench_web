#include <BRep_Builder.hxx>
#include <BRepTools.hxx>
#include <BRepBuilderAPI_Transform.hxx>
#include <BRepCheck_Analyzer.hxx>
#include <BRepGProp.hxx>
#include <GProp_GProps.hxx>
#include <gp_Trsf.hxx>
#include <gp_Ax1.hxx>
#include <gp_Dir.hxx>
#include <gp_Pnt.hxx>
#include <gp_Vec.hxx>
#include <TopExp.hxx>
#include <TopTools_IndexedMapOfShape.hxx>
#include <BRepAlgoAPI_Section.hxx>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <string>

static int count(const TopoDS_Shape& s, TopAbs_ShapeEnum kind) {
    TopTools_IndexedMapOfShape all;
    TopExp::MapShapes(s, kind, all);
    return all.Extent();
}

int main(int argc, char** argv) {
    if (argc != 3) return 2;
    TopoDS_Shape a, b;
    BRep_Builder builder;
    if (!BRepTools::Read(a, argv[1], builder) ||
        !BRepTools::Read(b, argv[2], builder)) return 2;
    const bool inputs_valid = !a.IsNull() && !b.IsNull() &&
                              BRepCheck_Analyzer(a).IsValid() &&
                              BRepCheck_Analyzer(b).IsValid();
    if (!inputs_valid) return 2;
    std::cout << "KF_CPP_INPUT_VALID true" << std::endl;

    gp_Trsf t;
    t.SetRotation(gp_Ax1(gp_Pnt(0,0,0), gp_Dir(1,2,3)), 0.73);
    gp_Trsf tr;
    tr.SetTranslation(gp_Vec(-5,2,7));
    t.Multiply(tr);
    a = BRepBuilderAPI_Transform(a, t, false).Shape();
    b = BRepBuilderAPI_Transform(b, t, false).Shape();

    BRepAlgoAPI_Section op(a, b, false);
    op.Approximation(true);
    op.ComputePCurveOn1(true);
    op.ComputePCurveOn2(true);
    op.SetFuzzyValue(0);
    op.SetRunParallel(false);
    op.Build();
    if (!op.IsDone() || op.Shape().IsNull()) return 2;
    const TopoDS_Shape result = op.Shape();
    GProp_GProps props;
    BRepGProp::LinearProperties(result, props);
    const bool valid = BRepCheck_Analyzer(result).IsValid();
    const bool finite = std::isfinite(props.Mass());
    TopTools_IndexedMapOfShape faceMap;
    TopExp::MapShapes(result, TopAbs_FACE, faceMap);
    std::cout << std::setprecision(15);
    std::cout << "KF_CPP_OBSERVATION length " << props.Mass() << std::endl;
    std::cout << "KF_CPP_OBSERVATION edges " << count(result, TopAbs_EDGE) << std::endl;
    std::cout << "KF_CPP_OBSERVATION vertices " << count(result, TopAbs_VERTEX) << std::endl;
    std::cout << "KF_CPP_OBSERVATION faces " << faceMap.Extent() << std::endl;
    std::cout << "KF_CPP_OBSERVATION valid " << (valid ? "true" : "false") << std::endl;
    std::cout << "KF_CPP_OBSERVATION finite " << (finite ? "true" : "false") << std::endl;
    std::cout << "KF_CPP_COMPLETE" << std::endl;
    return 0;
}
