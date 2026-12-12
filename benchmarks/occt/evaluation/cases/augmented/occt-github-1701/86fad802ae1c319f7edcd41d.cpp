// Original trigger at radius 1.3: an explicit safe failure is allowed, but an
// invalid successful fillet is not.
#include <BRep_Builder.hxx>
#include <BRepTools.hxx>
#include <BRep_Tool.hxx>
#include <BRepFilletAPI_MakeFillet.hxx>
#include <BRepCheck_Analyzer.hxx>
#include <BRepGProp.hxx>
#include <BRepAlgoAPI_Cut.hxx>
#include <BRepPrimAPI_MakeBox.hxx>
#include <GProp_GProps.hxx>
#include <TopExp.hxx>
#include <TopoDS.hxx>
#include <TopExp_Explorer.hxx>
#include <NCollection_IndexedMap.hxx>
#include <TopTools_ShapeMapHasher.hxx>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <string>
using ShapeMap = NCollection_IndexedMap<TopoDS_Shape, TopTools_ShapeMapHasher>;
static double volume(const TopoDS_Shape& s) { GProp_GProps p; BRepGProp::VolumeProperties(s, p); return p.Mass(); }
static double maxVertexTolerance(const TopoDS_Shape& s) {
  double t = 0.0;
  for (TopExp_Explorer v(s, TopAbs_VERTEX); v.More(); v.Next())
    t = std::max(t, BRep_Tool::Tolerance(TopoDS::Vertex(v.Current())));
  return t;
}
int main(int argc, char** argv) {
  if (argc != 3) return 2;
  std::ifstream args(argv[2]);
  std::string mode, role; double baseRadius; int a, b;
  if (!(args >> mode >> role >> baseRadius >> a >> b)) return 2;
  TopoDS_Shape s; BRep_Builder builder;
  if (!BRepTools::Read(s, argv[1], builder) || s.IsNull() || !BRepCheck_Analyzer(s).IsValid()) return 3;
  ShapeMap edges; TopExp::MapShapes(s, TopAbs_EDGE, edges);
  if (a < 1 || a > edges.Extent() || b < 0 || b > edges.Extent()) return 4;
  std::cout << "KF_CPP_INPUT_VALID true\n";
  std::cout << std::setprecision(15);
  BRepFilletAPI_MakeFillet maker(s);
  maker.Add(baseRadius, TopoDS::Edge(edges(a)));
  if (b) maker.Add(baseRadius, TopoDS::Edge(edges(b)));
  maker.Build();
  const bool done = maker.IsDone();
  bool badSuccess = false;
  if (done) {
    TopoDS_Shape t = maker.Shape();
    const bool shapeValid = !t.IsNull() && BRepCheck_Analyzer(t).IsValid();
    const double tol = t.IsNull() ? -1.0 : maxVertexTolerance(t);
    bool cutValid = false; double removed = -1.0;
    if (!t.IsNull()) {
      BRepAlgoAPI_Cut cut(t, BRepPrimAPI_MakeBox(gp_Pnt(0, 0, 1), 10, 10, 1).Shape());
      if (cut.IsDone() && !cut.Shape().IsNull()) {
        cutValid = BRepCheck_Analyzer(cut.Shape()).IsValid();
        removed = volume(t) - volume(cut.Shape());
      }
    }
    badSuccess = !(shapeValid && tol < 0.01 && cutValid && std::fabs(removed - 100.0) < 0.01);
  }
  const bool safeOutcome = !badSuccess;
  std::cout << "KF_CPP_OBSERVATION r1300_bad_success " << (badSuccess ? "true" : "false") << "\n";
  std::cout << "KF_CPP_OBSERVATION r1300_safe_outcome " << (safeOutcome ? "true" : "false") << "\n";
  std::cout << "KF_CPP_COMPLETE\n";
  return 0;
}
