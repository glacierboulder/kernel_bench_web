#define HAVE_IOSTREAM
#define HAVE_FSTREAM
#define HAVE_LIMITS_H
#define HAVE_IOMANIP
#define CSFDB
#include <BRepAlgoAPI_Common.hxx>
#include <BRepCheck_Analyzer.hxx>
#include <BRepGProp.hxx>
#include <BRepTools.hxx>
#include <BRep_Builder.hxx>
#include <BRepBuilderAPI_Transform.hxx>
#include <GProp_GProps.hxx>
#include <TopExp.hxx>
#include <TopTools_IndexedMapOfShape.hxx>
#include <TopoDS.hxx>
#include <gp_Ax1.hxx>
#include <gp_Dir.hxx>
#include <gp_Pnt.hxx>
#include <gp_Trsf.hxx>
#include <gp_Vec.hxx>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <utility>

static void emit(const char* name, double value) {
  std::cout << std::setprecision(15) << "KF_CPP_OBSERVATION " << name << " " << value << "\n";
}
static void emitBool(const char* name, bool value) {
  std::cout << "KF_CPP_OBSERVATION " << name << " " << (value ? "true" : "false") << "\n";
}

int main(int argc, char** argv) {
  if (argc < 2) return 2;
  TopoDS_Shape a, b;
  {
    BRep_Builder reader;
    TopoDS_Shape input;
    if (!BRepTools::Read(input, argv[1], reader)) return 2;
    TopTools_IndexedMapOfShape faces;
    TopExp::MapShapes(input, TopAbs_FACE, faces);
    if (faces.Extent() != 2) return 2;
    if (!BRepCheck_Analyzer(faces(1)).IsValid() || !BRepCheck_Analyzer(faces(2)).IsValid()) return 2;
    a = faces(1);
    b = faces(2);
  }
  gp_Trsf rot; rot.SetRotation(gp_Ax1(gp_Pnt(1,-2,3),gp_Dir(2,-1,3)),1.1); gp_Trsf tr; tr.SetTranslation(gp_Vec(-8,4,6)); gp_Trsf total = tr * rot; a=BRepBuilderAPI_Transform(a,total,Standard_True).Shape(); b=BRepBuilderAPI_Transform(b,total,Standard_True).Shape();
  std::cout << "KF_CPP_INPUT_VALID true\n";

  BRepAlgoAPI_Common op(a, b);
  TopoDS_Shape r = op.Shape();
  TopTools_IndexedMapOfShape faces, edges, vertices, shells;
  if (!r.IsNull()) {
    TopExp::MapShapes(r, TopAbs_FACE, faces);
    TopExp::MapShapes(r, TopAbs_EDGE, edges);
    TopExp::MapShapes(r, TopAbs_VERTEX, vertices);
    TopExp::MapShapes(r, TopAbs_SHELL, shells);
  }
  GProp_GProps area;
  if (!r.IsNull()) BRepGProp::SurfaceProperties(r, area);
  const bool valid = !r.IsNull() && !faces.IsEmpty() && BRepCheck_Analyzer(r).IsValid();
  emit("vertices", vertices.Extent());
  emit("edges", edges.Extent());
  emit("faces", faces.Extent());
  emit("shells", shells.Extent());
  emit("area", area.Mass());
  emitBool("valid", valid);
  std::cout << "KF_CPP_COMPLETE\n";
  return 0;
}
