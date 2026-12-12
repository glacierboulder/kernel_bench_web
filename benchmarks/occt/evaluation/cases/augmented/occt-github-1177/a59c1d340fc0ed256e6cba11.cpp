
#include <BRepPrimAPI_MakeBox.hxx>
#include <BRepFilletAPI_MakeFillet.hxx>
#include <BRepCheck_Analyzer.hxx>
#include <BRepAdaptor_Surface.hxx>
#include <BRepGProp.hxx>
#include <GProp_GProps.hxx>
#include <TopExp_Explorer.hxx>
#include <TopoDS.hxx>
#include <NCollection_IndexedMap.hxx>
#include <TopTools_ShapeMapHasher.hxx>
#include <Standard_Failure.hxx>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <iostream>

struct Metrics
{
  bool   Done = false;
  bool   Valid = false;
  int    Solids = 0;
  int    Cylinders = 0;
  int    Y0Planes = 0;
  int    Faces = 0;
  int    Edges = 0;
  double Volume = 0.0;
};

static Metrics measure(double theA, double theB)
{
  Metrics aMetrics;
  const TopoDS_Shape aBox = BRepPrimAPI_MakeBox(10, 10, 10).Shape();
  NCollection_IndexedMap<TopoDS_Shape, TopTools_ShapeMapHasher> anEdges;
  for (TopExp_Explorer anEdgeIt(aBox, TopAbs_EDGE); anEdgeIt.More(); anEdgeIt.Next())
  {
    anEdges.Add(anEdgeIt.Current());
  }
  BRepFilletAPI_MakeFillet aFillet(aBox);
  aFillet.Add(theA, TopoDS::Edge(anEdges(10)));
  aFillet.Add(theB, TopoDS::Edge(anEdges(9)));
  try
  {
    aFillet.Build();
    aMetrics.Done = aFillet.IsDone();
  }
  catch (const Standard_Failure&)
  {
    aMetrics.Done = false;
  }
  if (!aMetrics.Done)
  {
    return aMetrics;
  }
  const TopoDS_Shape aResult = aFillet.Shape();
  GProp_GProps aProps;
  BRepGProp::VolumeProperties(aResult, aProps);
  aMetrics.Volume = aProps.Mass();
  for (TopExp_Explorer aSolidIt(aResult, TopAbs_SOLID); aSolidIt.More(); aSolidIt.Next())
  {
    ++aMetrics.Solids;
  }
  for (TopExp_Explorer anEdgeIt(aResult, TopAbs_EDGE); anEdgeIt.More(); anEdgeIt.Next())
  {
    ++aMetrics.Edges;
  }
  for (TopExp_Explorer aFaceIt(aResult, TopAbs_FACE); aFaceIt.More(); aFaceIt.Next())
  {
    ++aMetrics.Faces;
    BRepAdaptor_Surface aSurface(TopoDS::Face(aFaceIt.Current()));
    if (aSurface.GetType() == GeomAbs_Cylinder)
    {
      ++aMetrics.Cylinders;
    }
    if (aSurface.GetType() == GeomAbs_Plane)
    {
      const gp_Pln aPlane = aSurface.Plane();
      if (std::abs(aPlane.Axis().Direction().Y()) > 1.0 - 1e-8
          && std::abs(aPlane.Location().Y()) < 1e-8)
      {
        ++aMetrics.Y0Planes;
      }
    }
  }
  aMetrics.Valid = BRepCheck_Analyzer(aResult).IsValid();
  return aMetrics;
}

static void emitBool(const char* theName, bool theValue)
{
  std::cout << "KF_CPP_OBSERVATION " << theName << " " << (theValue ? "true" : "false") << "\n";
}

static void emitNumber(const char* theName, double theValue)
{
  std::cout << "KF_CPP_OBSERVATION " << theName << " " << theValue << "\n";
}

int main(int argc, char** argv)
{
  std::cout << std::setprecision(17);
  if (argc < 2)
  {
    return 2;
  }
  std::ifstream anInput(argv[1]);
  double a = 0.0, b = 0.0;
  if (!(anInput >> a >> b))
  {
    return 2;
  }
  if (!std::isfinite(a) || !std::isfinite(b) || a <= 0.0 || b <= 0.0 || a > 10.0 || b > 10.0)
  {
    return 2;
  }
  std::cout << "KF_CPP_INPUT_VALID true\n";
  const double aRadius = a - 2.0;
  const double bRadius = b + 2.0;
  const Metrics aMetrics = measure(aRadius, bRadius);
  emitBool("novel37_done", aMetrics.Done);
  emitBool("novel37_valid", aMetrics.Valid);
  emitNumber("novel37_solids", aMetrics.Solids);
  emitNumber("novel37_cylinders", aMetrics.Cylinders);
  emitNumber("novel37_y0planes", aMetrics.Y0Planes);
  emitNumber("novel37_faces", aMetrics.Faces);
  emitNumber("novel37_edges", aMetrics.Edges);
  emitNumber("novel37_volume", aMetrics.Volume);
  std::cout << "KF_CPP_COMPLETE\n";
  return 0;
}
