#define HAVE_IOSTREAM
#define HAVE_FSTREAM
#define HAVE_IOMANIP
#define HAVE_LIMITS_H
#define CSFDB
#include <BOPTools_DSFiller.hxx>
#include <BRepAlgoAPI_Section.hxx>
#include <BRepBuilderAPI_MakeFace.hxx>
#include <BRepCheck_Analyzer.hxx>
#include <BRepGProp.hxx>
#include <BRepTools.hxx>
#include <BRep_Builder.hxx>
#include <BRep_Tool.hxx>
#include <GProp_GProps.hxx>
#include <Geom_Surface.hxx>
#include <Precision.hxx>
#include <TopoDS.hxx>
#include <TopExp.hxx>
#include <TopTools_IndexedMapOfShape.hxx>
#include <iomanip>
#include <iostream>

static void obs(const char* n, double v) {
    std::cout << "KF_CPP_OBSERVATION " << n << " " << std::setprecision(17) << v << "\n";
}

static TopoDS_Face planar_face(const TopoDS_Shape& a, const TopoDS_Shape& b, TopoDS_Shape& shell) {
    TopTools_IndexedMapOfShape fa, fb;
    TopExp::MapShapes(a, TopAbs_FACE, fa);
    TopExp::MapShapes(b, TopAbs_FACE, fb);
    if (fa.Extent() == 1 && fb.Extent() != 1) { shell = b; return TopoDS::Face(fa(1)); }
    if (fb.Extent() == 1 && fa.Extent() != 1) { shell = a; return TopoDS::Face(fb(1)); }
    shell = b;
    return TopoDS::Face(a);
}

int main(int argc, char** argv) {
    if (argc != 3) return 2;
    TopoDS_Shape a, b;
    BRep_Builder reader;
    if (!BRepTools::Read(a, argv[1], reader) || !BRepTools::Read(b, argv[2], reader)) return 2;
    if (!BRepCheck_Analyzer(a).IsValid() || !BRepCheck_Analyzer(b).IsValid()) return 2;
    TopoDS_Shape shell;
    const TopoDS_Face face = planar_face(a, b, shell);
    if (!BRepCheck_Analyzer(face).IsValid() || !BRepCheck_Analyzer(shell).IsValid()) return 2;
    std::cout << "KF_CPP_INPUT_VALID true\n";

    // Shrink the face domain uniformly by 10% in parameter space, keeping its plane.
    Standard_Real u1, u2, v1, v2;
    BRepTools::UVBounds(face, u1, u2, v1, v2);
    const Standard_Real du = u2 - u1, dv = v2 - v1;
    Handle(Geom_Surface) surf = BRep_Tool::Surface(face);
    BRepBuilderAPI_MakeFace mk(surf, u1 + 0.10 * du, u2 - 0.10 * du,
                              v1 + 0.10 * dv, v2 - 0.10 * dv, Precision::Confusion());
    if (!mk.IsDone()) return 2;
    const TopoDS_Face trimmed = mk.Face();
    if (!BRepCheck_Analyzer(trimmed).IsValid()) return 2;

    BOPTools_DSFiller filler;
    filler.SetShapes(trimmed, shell);
    if (!filler.IsDone()) return 2;
    filler.Perform();
    BRepAlgoAPI_Section op(trimmed, shell, filler);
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
