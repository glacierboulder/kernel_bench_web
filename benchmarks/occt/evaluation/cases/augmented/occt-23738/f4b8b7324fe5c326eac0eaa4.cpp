#define HAVE_IOSTREAM
#define HAVE_FSTREAM
#define HAVE_LIMITS_H
#define HAVE_IOMANIP
#define CSFDB
#include <BOPTools_DSFiller.hxx>
#include <BRepAlgoAPI_Fuse.hxx>
#include <BRepCheck_Analyzer.hxx>
#include <BRepGProp.hxx>
#include <BRepTools.hxx>
#include <BRep_Builder.hxx>
#include <BRepBuilderAPI_Transform.hxx>
#include <GProp_GProps.hxx>
#include <TopExp.hxx>
#include <TopTools_IndexedMapOfShape.hxx>
#include <gp_Trsf.hxx>
#include <gp_Pnt.hxx>
#include <gp_Vec.hxx>
#include <cmath>
#include <iomanip>
#include <iostream>

static TopoDS_Shape Fuse(const TopoDS_Shape& a, const TopoDS_Shape& b) {
    BOPTools_DSFiller filler;
    filler.SetShapes(a, b);
    if (!filler.IsDone()) return TopoDS_Shape();
    filler.Perform();
    BRepAlgoAPI_Fuse op(a, b, filler);
    if (!op.IsDone()) return TopoDS_Shape();
    return op.Shape();
}

static void EmitMeasurements(const TopoDS_Shape& result) {
    const TopAbs_ShapeEnum kinds[] = {TopAbs_VERTEX, TopAbs_EDGE, TopAbs_WIRE, TopAbs_FACE,
                                      TopAbs_SHELL, TopAbs_SOLID, TopAbs_COMPOUND};
    const char* labels[] = {"vertices", "edges", "wires", "faces", "shells", "solids", "compounds"};
    for (int i = 0; i < 7; ++i) {
        TopTools_IndexedMapOfShape map;
        TopExp::MapShapes(result, kinds[i], map);
        std::cout << "KF_CPP_OBSERVATION " << labels[i] << " " << map.Extent() << "\n";
    }
    GProp_GProps prop;
    BRepGProp::SurfaceProperties(result, prop);
    std::cout << std::setprecision(15) << "KF_CPP_OBSERVATION area " << prop.Mass() << "\n";
    std::cout << "KF_CPP_OBSERVATION valid "
              << (BRepCheck_Analyzer(result).IsValid() ? "true" : "false") << "\n";
}

int main(int argc, char** argv) {
    if (argc != 3) return 2;
    TopoDS_Shape a, b;
    BRep_Builder reader;
    if (!BRepTools::Read(a, argv[1], reader) || !BRepTools::Read(b, argv[2], reader)) return 2;
    const bool inputValid = BRepCheck_Analyzer(a).IsValid() && BRepCheck_Analyzer(b).IsValid();
    std::cout << "KF_CPP_INPUT_VALID " << (inputValid ? "true" : "false") << "\n";
    if (!inputValid) return 0;

    TopoDS_Shape result;
    gp_Trsf t;
    t.SetTranslation(gp_Vec(0.5, 0.5, 0.5));
    TopoDS_Shape movedA = BRepBuilderAPI_Transform(a, t, Standard_True).Shape();
    TopoDS_Shape movedB = BRepBuilderAPI_Transform(b, t, Standard_True).Shape();
    result = Fuse(movedA, movedB);
    if (result.IsNull()) return 3;
    EmitMeasurements(result);
    std::cout << "KF_CPP_COMPLETE\n";
    return 0;
}
