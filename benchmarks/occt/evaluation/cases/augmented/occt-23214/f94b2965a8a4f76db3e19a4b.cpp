#define HAVE_IOSTREAM
#define HAVE_FSTREAM
#define HAVE_IOMANIP
#define HAVE_LIMITS_H
#define CSFDB
#include <BOPTools_DSFiller.hxx>
#include <BRepAlgoAPI_Section.hxx>
#include <BRepBuilderAPI_Transform.hxx>
#include <BRepCheck_Analyzer.hxx>
#include <BRepGProp.hxx>
#include <BRepTools.hxx>
#include <BRep_Builder.hxx>
#include <GProp_GProps.hxx>
#include <TopExp.hxx>
#include <TopTools_IndexedMapOfShape.hxx>
#include <gp_Trsf.hxx>
#include <gp_Vec.hxx>
#include <iomanip>
#include <iostream>

static void obs(const char* n, double v) {
    std::cout << "KF_CPP_OBSERVATION " << n << " " << std::setprecision(17) << v << "\n";
}

int main(int argc, char** argv) {
    if (argc != 3) return 2;
    TopoDS_Shape a, b;
    BRep_Builder reader;
    if (!BRepTools::Read(a, argv[1], reader) || !BRepTools::Read(b, argv[2], reader)) return 2;
    if (!BRepCheck_Analyzer(a).IsValid() || !BRepCheck_Analyzer(b).IsValid()) return 2;
    std::cout << "KF_CPP_INPUT_VALID true\n";

    // Rigid translation of the whole configuration preserves the section.
    gp_Trsf t;
    t.SetTranslation(gp_Vec(17.0, -11.0, 3.0));
    const TopoDS_Shape at = BRepBuilderAPI_Transform(a, t).Shape();
    const TopoDS_Shape bt = BRepBuilderAPI_Transform(b, t).Shape();
    if (!BRepCheck_Analyzer(at).IsValid() || !BRepCheck_Analyzer(bt).IsValid()) return 2;

    BOPTools_DSFiller filler;
    filler.SetShapes(at, bt);
    if (!filler.IsDone()) return 2;
    filler.Perform();
    BRepAlgoAPI_Section op(at, bt, filler);
    if (!op.IsDone()) return 2;
    const TopoDS_Shape result = op.Shape();

    TopTools_IndexedMapOfShape vertices, edges, wires, faces, compounds;
    TopExp::MapShapes(result, TopAbs_VERTEX, vertices);
    TopExp::MapShapes(result, TopAbs_EDGE, edges);
    TopExp::MapShapes(result, TopAbs_WIRE, wires);
    TopExp::MapShapes(result, TopAbs_FACE, faces);
    TopExp::MapShapes(result, TopAbs_COMPOUND, compounds);
    GProp_GProps props;
    BRepGProp::LinearProperties(result, props);
    obs("vertices", vertices.Extent());
    obs("edges", edges.Extent());
    obs("wires", wires.Extent());
    obs("faces", faces.Extent());
    obs("compounds", compounds.Extent());
    obs("length", props.Mass());
    obs("valid", BRepCheck_Analyzer(result).IsValid() ? 1 : 0);
    std::cout << "KF_CPP_COMPLETE\n";
    return 0;
}
