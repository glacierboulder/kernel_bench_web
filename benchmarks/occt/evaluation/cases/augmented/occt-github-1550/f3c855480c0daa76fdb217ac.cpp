// Neighborhood case: circular-arc cylindrical patch with curved U boundaries.
// B1 and B3 are quarter-circle arcs at two heights, B2 and B4 are vertical
// straight segments.  The Coons patch must be the cylindrical surface, with
// the angular parameter taken from U for B1/B3 and the height from V.
#include <GeomAdaptor_Curve.hxx>
#include <GeomFill_Boundary.hxx>
#include <GeomFill_CoonsAlgPatch.hxx>
#include <GeomFill_SimpleBound.hxx>
#include <Geom_TrimmedCurve.hxx>
#include <Geom_Circle.hxx>
#include <GC_MakeSegment.hxx>
#include <Precision.hxx>
#include <gp_Ax2.hxx>
#include <gp_Dir.hxx>
#include <gp_Pnt.hxx>
#include <gp_Vec.hxx>

#include <cmath>
#include <cstdio>

namespace
{
occ::handle<GeomFill_SimpleBound> ArcBound(const gp_Ax2& theAxis,
                                           double theRadius,
                                           double theFirst,
                                           double theLast)
{
  const occ::handle<Geom_Circle> aCircle = new Geom_Circle(theAxis, theRadius);
  const occ::handle<Geom_TrimmedCurve> anArc =
    new Geom_TrimmedCurve(aCircle, theFirst, theLast);
  const occ::handle<GeomAdaptor_Curve> aCurve = new GeomAdaptor_Curve(anArc);
  return new GeomFill_SimpleBound(aCurve, Precision::Confusion(), Precision::Angular());
}

occ::handle<GeomFill_SimpleBound> LineBound(const gp_Pnt& theP1, const gp_Pnt& theP2)
{
  const occ::handle<Geom_TrimmedCurve> aSegment = GC_MakeSegment(theP1, theP2).Value();
  const occ::handle<GeomAdaptor_Curve> aCurve   = new GeomAdaptor_Curve(aSegment);
  return new GeomFill_SimpleBound(aCurve, Precision::Confusion(), Precision::Angular());
}

void Emit(const char* theName, double theValue)
{
  std::printf("KF_CPP_OBSERVATION %s %.17g\n", theName, theValue);
}
} // namespace

int main()
{
  const double aRadius = 4.;
  const double aTheta0 = 0.;
  const double aTheta1 = 0.5 * M_PI;
  const double aHeight = 1.2;
  const gp_Pnt aCenter(1., -2., 3.);
  const gp_Dir aNormal(0., 0., 1.);
  const gp_Dir aXDir(1., 0., 0.);
  const gp_Ax2 anAxisLow(aCenter, aNormal, aXDir);
  const gp_Ax2 anAxisHigh(gp_Pnt(aCenter.X(), aCenter.Y(), aCenter.Z() + aHeight),
                          aNormal,
                          aXDir);

  const gp_Pnt aP00(aCenter.X() + aRadius, aCenter.Y(), aCenter.Z());
  const gp_Pnt aP10(aCenter.X(), aCenter.Y() + aRadius, aCenter.Z());
  const gp_Pnt aP11(aCenter.X(), aCenter.Y() + aRadius, aCenter.Z() + aHeight);
  const gp_Pnt aP01(aCenter.X() + aRadius, aCenter.Y(), aCenter.Z() + aHeight);

  const occ::handle<GeomFill_Boundary> aB1 = ArcBound(anAxisLow, aRadius, aTheta0, aTheta1);
  const occ::handle<GeomFill_Boundary> aB2 = LineBound(aP10, aP11);
  const occ::handle<GeomFill_Boundary> aB3 = ArcBound(anAxisHigh, aRadius, aTheta0, aTheta1);
  const occ::handle<GeomFill_Boundary> aB4 = LineBound(aP00, aP01);

  double uMin = 0., uMax = 0., vMin = 0., vMax = 0.;
  aB1->Bounds(uMin, uMax);
  double b3Min = 0., b3Max = 0.;
  aB3->Bounds(b3Min, b3Max);
  aB2->Bounds(vMin, vMax);
  double b4Min = 0., b4Max = 0.;
  aB4->Bounds(b4Min, b4Max);

  const double aTol = 1.e-9;
  const bool aValid = std::abs(uMin - aTheta0) <= aTol
      && std::abs(uMax - aTheta1) <= aTol
      && std::abs(b3Min - aTheta0) <= aTol
      && std::abs(b3Max - aTheta1) <= aTol
      && std::abs(vMin) <= aTol && std::abs(vMax - aHeight) <= aTol
      && std::abs(b4Min) <= aTol && std::abs(b4Max - aHeight) <= aTol;
  std::printf("KF_CPP_INPUT_VALID %s\n", aValid ? "true" : "false");
  if (!aValid)
  {
    return 1;
  }

  const GeomFill_CoonsAlgPatch aPatch(aB1, aB2, aB3, aB4);
  const auto expected = [&](double U, double V)
  {
    return gp_Pnt(aCenter.X() + aRadius * std::cos(U),
                  aCenter.Y() + aRadius * std::sin(U),
                  aCenter.Z() + V);
  };
  const auto emitPoint = [&](const char* theName, double U, double V)
  {
    Emit(theName, aPatch.Value(U, V).Distance(expected(U, V)));
  };

  const double aUMid = 0.5 * (aTheta0 + aTheta1);
  const double aVMid = 0.5 * aHeight;
  emitPoint("corner_p00", aTheta0, 0.);
  emitPoint("corner_p10", aTheta1, 0.);
  emitPoint("corner_p11", aTheta1, aHeight);
  emitPoint("corner_p01", aTheta0, aHeight);
  emitPoint("arc_b1_mid", aUMid, 0.);
  emitPoint("arc_b3_mid", aUMid, aHeight);
  emitPoint("line_b2_mid", aTheta1, aVMid);
  emitPoint("line_b4_mid", aTheta0, aVMid);
  emitPoint("interior_a", 0.3 * aTheta1, 0.25 * aHeight);
  emitPoint("interior_b", 0.3 * aTheta1, 0.75 * aHeight);
  emitPoint("interior_c", 0.75 * aTheta1, 0.25 * aHeight);
  emitPoint("interior_d", 0.75 * aTheta1, 0.75 * aHeight);

  std::printf("KF_CPP_COMPLETE\n");
  return 0;
}
