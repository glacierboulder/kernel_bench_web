#define HAVE_IOSTREAM
#define HAVE_FSTREAM
#define HAVE_LIMITS_H
#define HAVE_IOMANIP
#define CSFDB
#include <cmath>
#include <BRepAlgoAPI_Section.hxx>
#include <BRepCheck_Analyzer.hxx>
#include <BRepGProp.hxx>
#include <BRepTools.hxx>
#include <BRep_Builder.hxx>
#include <BRep_Tool.hxx>
#include <GProp_GProps.hxx>
#include <TopExp.hxx>
#include <TopTools_IndexedMapOfShape.hxx>
#include <TopoDS.hxx>
#include <iomanip>
#include <iostream>
#include <string>

static TopoDS_Shape loadShape(const char* name) {
  TopoDS_Shape s; BRep_Builder builder;
  if (!BRepTools::Read(s, name, builder)) throw "read error";
  return s;
}

static TopoDS_Face loadFace(const TopoDS_Shape& s, int index) {
  TopTools_IndexedMapOfShape faces;
  TopExp::MapShapes(s, TopAbs_FACE, faces);
  if (index < 1 || index > faces.Extent()) throw "face index out of range";
  return TopoDS::Face(faces(index));
}

static void obs(const char* name, double value) {
  std::cout << "KF_CPP_OBSERVATION " << name << " " << value << "\n";
}
static void obs(const char* name, int value) {
  std::cout << "KF_CPP_OBSERVATION " << name << " " << value << "\n";
}
static void obs(const char* name, bool value) {
  std::cout << "KF_CPP_OBSERVATION " << name << " " << (value ? "true" : "false") << "\n";
}

int main(int argc, char** argv) {
  if (argc != 3) return 2;
  TopoDS_Shape s1, s2;
  TopoDS_Face a, b;
  try {
    s1 = loadShape(argv[1]);
    s2 = loadShape(argv[2]);
    a = loadFace(s1, 4);
    b = loadFace(s2, 2);
  } catch (...) {
    std::cout << "load failure\n";
    return 1;
  }
  std::cout << "KF_CPP_INPUT_VALID true\n";
  std::cout << std::setprecision(14);

  BRepAlgoAPI_Section op(s1, b, false);
  op.Approximation(true);
  op.Build();
  const bool done = op.IsDone() && !op.Shape().IsNull();
  obs("done", done);
  if (!done) {
    std::cout << "KF_CPP_COMPLETE\n";
    return 0;
  }
  TopoDS_Shape result = op.Shape();
  TopTools_IndexedMapOfShape edges, vertices;
  TopExp::MapShapes(result, TopAbs_EDGE, edges);
  TopExp::MapShapes(result, TopAbs_VERTEX, vertices);
  GProp_GProps length;
  BRepGProp::LinearProperties(result, length);
  const bool valid = BRepCheck_Analyzer(result).IsValid();
  obs("edges", edges.Extent());
  obs("vertices", vertices.Extent());
  obs("length", length.Mass());
  obs("valid", valid);
  obs("edge_nonzero", edges.Extent() == 1 && length.Mass() > 0.0);

  double edgeLength = 0.0;
  if (edges.Extent() == 1) {
    GProp_GProps edgeProps;
    BRepGProp::LinearProperties(edges(1), edgeProps);
    edgeLength = edgeProps.Mass();
  }
  obs("edge_length", edgeLength);

  double vertexDistance = 0.0;
  if (vertices.Extent() >= 2) {
    const gp_Pnt p1 = BRep_Tool::Pnt(TopoDS::Vertex(vertices(1)));
    const gp_Pnt p2 = BRep_Tool::Pnt(TopoDS::Vertex(vertices(2)));
    vertexDistance = p1.Distance(p2);
  }
  obs("vertex_distance", vertexDistance);
  std::cout << "KF_CPP_COMPLETE\n";
  return 0;
}
