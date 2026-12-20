#include <BRep_Builder.hxx>
#include <BRepTools.hxx>
#include <BRepFilletAPI_MakeFillet.hxx>
#include <BRepCheck_Analyzer.hxx>
#include <TopExp.hxx>
#include <TopoDS.hxx>
#include <NCollection_IndexedMap.hxx>
#include <TopTools_ShapeMapHasher.hxx>
#include <iostream>
#include <fstream>
#include <string>

using ShapeMap = NCollection_IndexedMap<TopoDS_Shape, TopTools_ShapeMapHasher>;

static void emitBool(const char* name, bool value)
{
  std::cout << "KF_CPP_OBSERVATION " << name << " " << (value ? "true" : "false") << "\n";
}

int main(int argc, char** argv)
{
  if (argc != 3) return 2;
  std::ifstream args(argv[2]);
  std::string mode, role;
  double radius;
  int a = 0, b = 0;
  if (!(args >> mode >> role >> radius >> a >> b)) return 2;

  TopoDS_Shape shape;
  BRep_Builder builder;
  if (!BRepTools::Read(shape, argv[1], builder) || shape.IsNull()
      || !BRepCheck_Analyzer(shape).IsValid()) return 3;

  ShapeMap edges;
  TopExp::MapShapes(shape, TopAbs_EDGE, edges);
  if (a < 1 || a > edges.Extent() || b < 1 || b > edges.Extent()) return 4;

  std::cout << "KF_CPP_INPUT_VALID true\n";

  BRepFilletAPI_MakeFillet maker(shape);
  maker.Add(radius, TopoDS::Edge(edges(a)));
  maker.Add(radius, TopoDS::Edge(edges(b)));
  maker.Build();

  const bool done = maker.IsDone();
  bool publishesInvalid = false;
  if (done)
  {
    const TopoDS_Shape result = maker.Shape();
    publishesInvalid = result.IsNull() || !BRepCheck_Analyzer(result).IsValid();
  }
  const bool acceptable = !done || !publishesInvalid;

  emitBool("bug_done", done);
  emitBool("bug_acceptable", acceptable);
  emitBool("bug_publishes_invalid", publishesInvalid);

  std::cout << "KF_CPP_COMPLETE\n";
  return 0;
}
