#define HAVE_IOSTREAM
#define HAVE_FSTREAM
#define HAVE_LIMITS_H
#define HAVE_IOMANIP
#define CSFDB
#include <BOPAlgo_Builder.hxx>
#include <BRepBuilderAPI_MakeFace.hxx>
#include <BRepBuilderAPI_MakePolygon.hxx>
#include <BRepBuilderAPI_MakeVertex.hxx>
#include <BRepCheck_Analyzer.hxx>
#include <BRepGProp.hxx>
#include <BRep_Tool.hxx>
#include <GProp_GProps.hxx>
#include <TopExp.hxx>
#include <TopTools_IndexedMapOfShape.hxx>
#include <TopoDS.hxx>
#include <gp_Pnt.hxx>
#include <iomanip>
#include <iostream>
#include <string>
#include <vector>
#include <cmath>

static void emitNumber(const std::string& name, double value) {
  std::cout << "KF_CPP_OBSERVATION " << name << " "
            << std::setprecision(15) << value << "\n";
}
static void emitBool(const std::string& name, bool value) {
  std::cout << "KF_CPP_OBSERVATION " << name << " "
            << (value ? "true" : "false") << "\n";
}

int main(int argc, char** argv) {
  (void)argc; (void)argv; // analytic construction, no supplied input files
  BRepBuilderAPI_MakePolygon polygon;
  polygon.Add(gp_Pnt(0, 0, 0));
  polygon.Add(gp_Pnt(0, 0, 1));
  polygon.Add(gp_Pnt(1, 0, 1));
  polygon.Add(gp_Pnt(1, 0, 0));
  polygon.Close();
  TopoDS_Shape face = BRepBuilderAPI_MakeFace(polygon.Wire()).Shape();
  TopoDS_Shape v0 = BRepBuilderAPI_MakeVertex(gp_Pnt(0, 0, 0)).Shape();
  TopoDS_Shape v1 = BRepBuilderAPI_MakeVertex(gp_Pnt(0, 0, 1)).Shape();
  TopoDS_Shape v2 = BRepBuilderAPI_MakeVertex(gp_Pnt(1, 0, 1)).Shape();
  TopoDS_Shape v3 = BRepBuilderAPI_MakeVertex(gp_Pnt(1, 0, 0)).Shape();
  bool inputs_ok = !face.IsNull() &&
                   BRepCheck_Analyzer(face).IsValid() &&
                   !v0.IsNull() &&
                   !v1.IsNull() &&
                   !v2.IsNull() &&
                   !v3.IsNull();
  if (!inputs_ok) { std::cout << "KF_CPP_INPUT_VALID false\n"; return 1; }
  std::cout << "KF_CPP_INPUT_VALID true\n";
  BOPAlgo_Builder builder;
  builder.AddArgument(v0);
  builder.AddArgument(v1);
  builder.AddArgument(v2);
  builder.AddArgument(v3);
  builder.AddArgument(face);
  builder.Perform();
  TopoDS_Shape result = builder.Shape();
  bool ok = !builder.ErrorStatus() && !result.IsNull();
  TopTools_IndexedMapOfShape result_vertices, result_edges, result_faces;
  if (ok) {
    TopExp::MapShapes(result, TopAbs_VERTEX, result_vertices);
    TopExp::MapShapes(result, TopAbs_EDGE, result_edges);
    TopExp::MapShapes(result, TopAbs_FACE, result_faces);
  }
  const gp_Pnt targets[] = {
    gp_Pnt(0, 0, 0), gp_Pnt(0, 0, 1), gp_Pnt(1, 0, 1), gp_Pnt(1, 0, 0)
  };
  int coincident = 0;
  for (int i = 1; i <= result_vertices.Extent(); ++i) {
    gp_Pnt point = BRep_Tool::Pnt(TopoDS::Vertex(result_vertices(i)));
    for (const gp_Pnt& target : targets) {
      if (point.Distance(target) < 1.e-8) { ++coincident; break; }
    }
  }
  GProp_GProps props;
  if (ok) BRepGProp::SurfaceProperties(result, props);
  bool valid = ok && BRepCheck_Analyzer(result).IsValid();
  emitBool("allcorners_ok", ok);
  emitBool("allcorners_valid", valid);
  emitNumber("allcorners_vertices", result_vertices.Extent());
  emitNumber("allcorners_edges", result_edges.Extent());
  emitNumber("allcorners_faces", result_faces.Extent());
  emitNumber("allcorners_coincident", coincident);
  emitNumber("allcorners_area", props.Mass());
  std::cout << "KF_CPP_COMPLETE\n";
  return 0;
}
