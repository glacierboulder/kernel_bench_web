#include <algorithm>
#include <cmath>
#include <cstdio>
#include <string>

#include <BRep_Tool.hxx>
#include <BRepAdaptor_Curve.hxx>
#include <BRepAdaptor_Surface.hxx>
#include <BRepBuilderAPI_MakeEdge.hxx>
#include <BRepBuilderAPI_MakePolygon.hxx>
#include <BRepCheck_Analyzer.hxx>
#include <BRepFilletAPI_MakeFillet.hxx>
#include <BRepOffsetAPI_ThruSections.hxx>
#include <BRepPrimAPI_MakeCone.hxx>
#include <BRepPrimAPI_MakeCylinder.hxx>
#include <ChFi3d_Builder_0.hxx>
#include <ChFi3d_FilletShape.hxx>
#include <ChFiDS_ElSpine.hxx>
#include <ChFiDS_Spine.hxx>
#include <GC_MakeArcOfCircle.hxx>
#include <GeomAbs_Shape.hxx>
#include <Geom_BSplineCurve.hxx>
#include <Geom_BSplineSurface.hxx>
#include <NCollection_IndexedMap.hxx>
#include <NCollection_LinearVector.hxx>
#include <Precision.hxx>
#include <TopAbs_ShapeEnum.hxx>
#include <TopExp.hxx>
#include <TopTools_ShapeMapHasher.hxx>
#include <TopoDS.hxx>
#include <TopoDS_Edge.hxx>
#include <TopoDS_Face.hxx>
#include <TopoDS_Shape.hxx>
#include <TopoDS_Vertex.hxx>
#include <TopoDS_Wire.hxx>
#include <gp_Ax2.hxx>
#include <gp_Circ.hxx>
#include <gp_Dir.hxx>
#include <gp_Elips.hxx>
#include <gp_Pnt.hxx>

static void obs(const char* name, double v)
{
  std::printf("KF_CPP_OBSERVATION %s %.12g\n", name, v);
}
static void obsb(const char* name, bool v)
{
  std::printf("KF_CPP_OBSERVATION %s %s\n", name, v ? "true" : "false");
}

TopoDS_Wire makeRectangle(const double theWidth, const double theDepth, const double theZ)
{
  BRepBuilderAPI_MakePolygon aPolygon;
  aPolygon.Add(gp_Pnt(-theWidth / 2.0, -theDepth / 2.0, theZ));
  aPolygon.Add(gp_Pnt(theWidth / 2.0, -theDepth / 2.0, theZ));
  aPolygon.Add(gp_Pnt(theWidth / 2.0, theDepth / 2.0, theZ));
  aPolygon.Add(gp_Pnt(-theWidth / 2.0, theDepth / 2.0, theZ));
  aPolygon.Close();
  return aPolygon.Wire();
}

void edgeZRange(const TopoDS_Edge& theEdge, double& theMinZ, double& theMaxZ)
{
  TopoDS_Vertex aFirstVertex, aLastVertex;
  TopExp::Vertices(theEdge, aFirstVertex, aLastVertex);
  const double aFirstZ = BRep_Tool::Pnt(aFirstVertex).Z();
  const double aLastZ  = BRep_Tool::Pnt(aLastVertex).Z();
  theMinZ              = std::min(aFirstZ, aLastZ);
  theMaxZ              = std::max(aFirstZ, aLastZ);
}

bool spansHeight(const TopoDS_Edge& theEdge, const double theHeight)
{
  double aMinZ = 0.0, aMaxZ = 0.0;
  edgeZRange(theEdge, aMinZ, aMaxZ);
  return aMinZ < Precision::Confusion() && aMaxZ > theHeight - Precision::Confusion();
}

bool liesOnBottom(const TopoDS_Edge& theEdge)
{
  double aMinZ = 0.0, aMaxZ = 0.0;
  edgeZRange(theEdge, aMinZ, aMaxZ);
  return std::abs(aMinZ) < Precision::Confusion() && std::abs(aMaxZ) < Precision::Confusion();
}

int countC0BSplineFaces(const TopoDS_Shape& theShape)
{
  int aC0FaceCount = 0;
  NCollection_IndexedMap<TopoDS_Shape, TopTools_ShapeMapHasher> aFaces;
  TopExp::MapShapes(theShape, TopAbs_FACE, aFaces);
  for (int aFaceIndex = 1; aFaceIndex <= aFaces.Extent(); ++aFaceIndex)
  {
    const occ::handle<Geom_BSplineSurface> aSurface =
      occ::down_cast<Geom_BSplineSurface>(BRep_Tool::Surface(TopoDS::Face(aFaces(aFaceIndex))));
    if (aSurface.IsNull())
    {
      continue;
    }
    bool hasC0Knot = false;
    for (int aKnotIndex = 2; aKnotIndex < aSurface->NbUKnots(); ++aKnotIndex)
    {
      if (aSurface->UMultiplicity(aKnotIndex) >= aSurface->UDegree())
      {
        hasC0Knot = true;
        break;
      }
    }
    for (int aKnotIndex = 2; !hasC0Knot && aKnotIndex < aSurface->NbVKnots(); ++aKnotIndex)
    {
      hasC0Knot = aSurface->VMultiplicity(aKnotIndex) >= aSurface->VDegree();
    }
    if (hasC0Knot)
    {
      ++aC0FaceCount;
    }
  }
  return aC0FaceCount;
}

occ::handle<Geom_BSplineCurve> performPeriodicSpine(
  const NCollection_LinearVector<TopoDS_Edge>& theEdges,
  const double theTolerance)
{
  occ::handle<ChFiDS_Spine> aSpine = new ChFiDS_Spine(theTolerance);
  for (const TopoDS_Edge& anEdge : theEdges)
  {
    aSpine->SetEdges(anEdge);
  }
  aSpine->SetFirstStatus(ChFiDS_Closed);
  aSpine->SetLastStatus(ChFiDS_Closed);
  aSpine->Load();

  occ::handle<ChFiDS_ElSpine> anElSpine = new ChFiDS_ElSpine();
  anElSpine->FirstParameter(aSpine->FirstParameter());
  anElSpine->LastParameter(aSpine->LastParameter());
  anElSpine->SetPeriodic(true);
  ChFi3d_PerformElSpine(anElSpine, aSpine, GeomAbs_C1, theTolerance);
  return anElSpine->BSpline();
}

NCollection_LinearVector<TopoDS_Edge> makeStadiumEdges(
  const double theScale,
  const double radiusFactor = 10.0,
  const double lengthFactor = 50.0)
{
  const double aRadius = radiusFactor * theScale;
  const double aLength = lengthFactor * theScale;
  const gp_Pnt aP1(0.0, aRadius, 0.0);
  const gp_Pnt aP2(aLength, aRadius, 0.0);
  const gp_Pnt aP3(aLength, -aRadius, 0.0);
  const gp_Pnt aP4(0.0, -aRadius, 0.0);
  NCollection_LinearVector<TopoDS_Edge> anEdges(4);
  anEdges.Append(BRepBuilderAPI_MakeEdge(aP1, aP2));
  anEdges.Append(BRepBuilderAPI_MakeEdge(
    GC_MakeArcOfCircle(aP2, gp_Pnt(aLength + aRadius, 0.0, 0.0), aP3).Value()));
  anEdges.Append(BRepBuilderAPI_MakeEdge(aP3, aP4));
  anEdges.Append(
    BRepBuilderAPI_MakeEdge(GC_MakeArcOfCircle(aP4, gp_Pnt(-aRadius, 0.0, 0.0), aP1).Value()));
  return anEdges;
}

NCollection_LinearVector<TopoDS_Edge> makeSplitCircleEdges(const int n)
{
  const gp_Circ aCircle(gp_Ax2(gp_Pnt(0.0, 0.0, 0.0), gp_Dir(0.0, 0.0, 1.0)), 20.0);
  NCollection_LinearVector<TopoDS_Edge> anEdges(n);
  for (int i = 0; i < n; ++i)
  {
    anEdges.Append(BRepBuilderAPI_MakeEdge(
      aCircle, 2.0 * M_PI * i / n, 2.0 * M_PI * (i + 1) / n));
  }
  return anEdges;
}

NCollection_LinearVector<TopoDS_Edge> makeUnevenCircleEdges(
  std::initializer_list<double> theFractions)
{
  const gp_Circ aCircle(gp_Ax2(gp_Pnt(0.0, 0.0, 0.0), gp_Dir(0.0, 0.0, 1.0)), 20.0);
  NCollection_LinearVector<TopoDS_Edge> anEdges(std::distance(theFractions.begin(), theFractions.end()));
  double aPrev = 0.0;
  for (const double aFraction : theFractions)
  {
    const double aNext = aFraction * 2.0 * M_PI;
    anEdges.Append(BRepBuilderAPI_MakeEdge(aCircle, aPrev, aNext));
    aPrev = aNext;
  }
  return anEdges;
}

NCollection_LinearVector<TopoDS_Edge> makeSplitEllipseEdges(const double theScale, const int n)
{
  const gp_Elips anEllipse(
    gp_Ax2(gp_Pnt(0.0, 0.0, 0.0), gp_Dir(0.0, 0.0, 1.0)), 30.0 * theScale, 20.0 * theScale);
  NCollection_LinearVector<TopoDS_Edge> anEdges(n);
  for (int i = 0; i < n; ++i)
  {
    anEdges.Append(BRepBuilderAPI_MakeEdge(
      anEllipse, 2.0 * M_PI * i / n, 2.0 * M_PI * (i + 1) / n));
  }
  return anEdges;
}

NCollection_LinearVector<TopoDS_Edge> makeUnevenEllipseEdges(
  const double theScale,
  std::initializer_list<double> theFractions)
{
  const gp_Elips anEllipse(
    gp_Ax2(gp_Pnt(0.0, 0.0, 0.0), gp_Dir(0.0, 0.0, 1.0)), 30.0 * theScale, 20.0 * theScale);
  NCollection_LinearVector<TopoDS_Edge> anEdges(std::distance(theFractions.begin(), theFractions.end()));
  double aPrev = 0.0;
  for (const double aFraction : theFractions)
  {
    const double aNext = aFraction * 2.0 * M_PI;
    anEdges.Append(BRepBuilderAPI_MakeEdge(anEllipse, aPrev, aNext));
    aPrev = aNext;
  }
  return anEdges;
}

NCollection_LinearVector<TopoDS_Edge> makeRoundedRectEdges(
  const double theWidth,
  const double theDepth,
  const double theRadius)
{
  const double hx = theWidth / 2.0, hy = theDepth / 2.0;
  const double s = theRadius / std::sqrt(2.0);
  NCollection_LinearVector<TopoDS_Edge> anEdges(8);
  const gp_Pnt p1(-hx + theRadius, -hy, 0), p2(hx - theRadius, -hy, 0);
  const gp_Pnt p3(hx, -hy + theRadius, 0), p4(hx, hy - theRadius, 0);
  const gp_Pnt p5(hx - theRadius, hy, 0), p6(-hx + theRadius, hy, 0);
  const gp_Pnt p7(-hx, hy - theRadius, 0), p8(-hx, -hy + theRadius, 0);
  anEdges.Append(BRepBuilderAPI_MakeEdge(p1, p2));
  anEdges.Append(BRepBuilderAPI_MakeEdge(
    GC_MakeArcOfCircle(p2, gp_Pnt(hx - theRadius + s, -hy + theRadius - s, 0), p3).Value()));
  anEdges.Append(BRepBuilderAPI_MakeEdge(p3, p4));
  anEdges.Append(BRepBuilderAPI_MakeEdge(
    GC_MakeArcOfCircle(p4, gp_Pnt(hx - theRadius + s, hy - theRadius + s, 0), p5).Value()));
  anEdges.Append(BRepBuilderAPI_MakeEdge(p5, p6));
  anEdges.Append(BRepBuilderAPI_MakeEdge(
    GC_MakeArcOfCircle(p6, gp_Pnt(-hx + theRadius - s, hy - theRadius + s, 0), p7).Value()));
  anEdges.Append(BRepBuilderAPI_MakeEdge(p7, p8));
  anEdges.Append(BRepBuilderAPI_MakeEdge(
    GC_MakeArcOfCircle(p8, gp_Pnt(-hx + theRadius - s, -hy + theRadius - s, 0), p1).Value()));
  return anEdges;
}
int main(int argc, char** argv)
{
  (void)argc; (void)argv;
  std::puts("KF_CPP_INPUT_VALID true");
  { const auto aCurve = performPeriodicSpine(makeStadiumEdges(0.01), 1.0e-4);
    obs("stadium_scale_0p01_mult1", aCurve.IsNull() ? -1.0 : aCurve->Multiplicity(1));
  }
  { const auto aCurve = performPeriodicSpine(makeStadiumEdges(0.1), 1.0e-4);
    obs("stadium_scale_0p1_mult1", aCurve.IsNull() ? -1.0 : aCurve->Multiplicity(1));
  }
  { const auto aCurve = performPeriodicSpine(makeStadiumEdges(1.0), 1.0e-4);
    obs("stadium_scale_1_mult1", aCurve.IsNull() ? -1.0 : aCurve->Multiplicity(1));
    obs("stadium_scale_1_degree", aCurve.IsNull() ? -1.0 : aCurve->Degree());
    obsb("stadium_scale_1_periodic", !aCurve.IsNull() && aCurve->IsPeriodic());
  }
  { const auto aCurve = performPeriodicSpine(makeStadiumEdges(1.0e4), 1.0e-4);
    obs("stadium_scale_1e4_mult1", aCurve.IsNull() ? -1.0 : aCurve->Multiplicity(1));
  }
  { const auto aCurve = performPeriodicSpine(makeStadiumEdges(1.0, 5.0, 50.0), 1.0e-4);
    obs("stadium_radius_5_mult1", aCurve.IsNull() ? -1.0 : aCurve->Multiplicity(1));
  }
  { const auto aCurve = performPeriodicSpine(makeStadiumEdges(1.0, 20.0, 50.0), 1.0e-4);
    obs("stadium_radius_20_mult1", aCurve.IsNull() ? -1.0 : aCurve->Multiplicity(1));
  }
  { const auto aCurve = performPeriodicSpine(makeStadiumEdges(1.0), 1.0e-2);
    obs("stadium_tol_1e_2_mult1", aCurve.IsNull() ? -1.0 : aCurve->Multiplicity(1));
  }
  { const auto aCurve = performPeriodicSpine(makeStadiumEdges(1.0), 1.0e-6);
    obs("stadium_tol_1e_6_mult1", aCurve.IsNull() ? -1.0 : aCurve->Multiplicity(1));
  }
  std::puts("KF_CPP_COMPLETE");
  return 0;
}
