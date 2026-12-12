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
  TopoDS_Shape a, b;
  try {
    a = loadShape(argv[1]);
    b = loadShape(argv[2]);
  } catch (...) {
    std::cout << "load failure\n";
    return 1;
  }
  if (a.IsNull() || b.IsNull()) {
    std::cout << "load failure\n";
    return 1;
  }
  std::cout << "KF_CPP_INPUT_VALID true\n";
  std::cout << std::setprecision(14);

  BRepAlgoAPI_Section op(a, b, false);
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
  obs("edge_nonzero", edges.Extent() > 0 && length.Mass() > 0.0);
  std::cout << "KF_CPP_COMPLETE\n";
  return 0;
}
