#define HAVE_IOSTREAM
#define HAVE_FSTREAM
#define HAVE_IOMANIP
#define HAVE_LIMITS_H
#define CSFDB
#include <BRepAlgoAPI_Section.hxx>
#include <BRepCheck_Analyzer.hxx>
#include <BRepTools.hxx>
#include <BRep_Builder.hxx>
#include <BRepGProp.hxx>
#include <GProp_GProps.hxx>
#include <TopoDS_Iterator.hxx>
#include <TopExp.hxx>
#include <TopTools_IndexedMapOfShape.hxx>
#include <gp_Ax1.hxx>
#include <gp_Dir.hxx>
#include <gp_Pnt.hxx>
#include <gp_Trsf.hxx>
#include <gp_Vec.hxx>
#include <iomanip>
#include <iostream>
#include <string>

static bool loadPair(const char* path, TopoDS_Shape& a, TopoDS_Shape& b)
{
  TopoDS_Shape input;
  BRep_Builder builder;
  if (!BRepTools::Read(input, path, builder)) return false;
  TopoDS_Iterator it(input);
  if (!it.More()) return false;
  a = it.Value();
  it.Next();
  if (!it.More()) return false;
  b = it.Value();
  return true;
}

static bool section(const TopoDS_Shape& a, const TopoDS_Shape& b, TopoDS_Shape& result)
{
  BRepAlgoAPI_Section cut(a, b, Standard_False);
  cut.Approximation(Standard_True);
  cut.ComputePCurveOn1(Standard_True);
  cut.ComputePCurveOn2(Standard_True);
  cut.Build();
  if (!cut.IsDone() || cut.Shape().IsNull()) return false;
  result = cut.Shape();
  return true;
}

int main(int argc, char** argv)
{
  if (argc < 2) return 2;
  TopoDS_Shape a, b;
  if (!loadPair(argv[1], a, b)) return 2;
  std::cout << "KF_CPP_INPUT_VALID true\n";

  gp_Trsf t;
  t.SetRotation(gp_Ax1(gp_Pnt(5, -4, 2), gp_Dir(1, 2, 3)), 0.63);
  t.SetTranslationPart(gp_Vec(3, -2, 1));
  a = a.Moved(TopLoc_Location(t));
  b = b.Moved(TopLoc_Location(t));

  TopoDS_Shape result;
  if (!section(a, b, result)) return 2;

  TopTools_IndexedMapOfShape e, v;
  TopExp::MapShapes(result, TopAbs_EDGE, e);
  TopExp::MapShapes(result, TopAbs_VERTEX, v);
  GProp_GProps p;
  BRepGProp::LinearProperties(result, p);
  bool valid = BRepCheck_Analyzer(result).IsValid();

  std::cout << std::setprecision(14)
            << "KF_CPP_OBSERVATION edges " << e.Extent() << "\n"
            << "KF_CPP_OBSERVATION vertices " << v.Extent() << "\n"
            << "KF_CPP_OBSERVATION length " << p.Mass() << "\n"
            << "KF_CPP_OBSERVATION valid " << (valid ? "true" : "false") << "\n"
            << "KF_CPP_COMPLETE\n";
  return 0;
}
