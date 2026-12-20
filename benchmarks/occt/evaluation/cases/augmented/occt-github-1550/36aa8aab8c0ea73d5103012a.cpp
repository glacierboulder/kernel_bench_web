// Neighborhood case: planar 3D rectangle with independent, strongly unequal
// explicit U/V parameter ranges.  The linear Coons patch must sample B1/B3 at
// U and B2/B4 at V, giving the exact planar interpolation at corners, edges
// and interior points.
#include <GeomAdaptor_Curve.hxx>
#include <GeomFill_Boundary.hxx>
#include <GeomFill_CoonsAlgPatch.hxx>
#include <GeomFill_SimpleBound.hxx>
#include <Geom_TrimmedCurve.hxx>
#include <GC_MakeSegment.hxx>
#include <Precision.hxx>
#include <gp_Pnt.hxx>
#include <gp_Vec.hxx>

#include <cmath>
#include <cstdio>

namespace
{
occ::handle<GeomFill_SimpleBound> Bound(const gp_Pnt& theP1, const gp_Pnt& theP2)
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
  // P(u,v) = P00 + s*Uvec + t*Vvec, with perpendicular Uvec and Vvec.
  const gp_Pnt aP00(1., -2., 4.);
  const gp_Vec aUvec(5., 1., -2.);
  const gp_Vec aVvec(1., -1., 2.);
  const gp_Pnt aP10 = aP00.Translated(aUvec);
  const gp_Pnt aP11 = aP10.Translated(aVvec);
  const gp_Pnt aP01 = aP00.Translated(aVvec);

  const occ::handle<GeomFill_Boundary> aB1 = Bound(aP00, aP10);
  const occ::handle<GeomFill_Boundary> aB2 = Bound(aP10, aP11);
  const occ::handle<GeomFill_Boundary> aB3 = Bound(aP01, aP11);
  const occ::handle<GeomFill_Boundary> aB4 = Bound(aP00, aP01);

  const double uMin = -2., uMax = 7.;
  const double vMin = 4., vMax = 5.;
  aB1->Reparametrize(uMin, uMax, false, false, 1., 1., false);
  aB3->Reparametrize(uMin, uMax, false, false, 1., 1., false);
  aB2->Reparametrize(vMin, vMax, false, false, 1., 1., false);
  aB4->Reparametrize(vMin, vMax, false, false, 1., 1., false);

  double b1Min = 0., b1Max = 0., b2Min = 0., b2Max = 0.;
  double b3Min = 0., b3Max = 0., b4Min = 0., b4Max = 0.;
  aB1->Bounds(b1Min, b1Max);
  aB2->Bounds(b2Min, b2Max);
  aB3->Bounds(b3Min, b3Max);
  aB4->Bounds(b4Min, b4Max);

  const double aTol = 1.e-7;
  const bool aValid = std::abs(b1Min - uMin) <= aTol && std::abs(b1Max - uMax) <= aTol
      && std::abs(b3Min - uMin) <= aTol && std::abs(b3Max - uMax) <= aTol
      && std::abs(b2Min - vMin) <= aTol && std::abs(b2Max - vMax) <= aTol
      && std::abs(b4Min - vMin) <= aTol && std::abs(b4Max - vMax) <= aTol;
  std::printf("KF_CPP_INPUT_VALID %s\n", aValid ? "true" : "false");
  if (!aValid)
  {
    return 1;
  }

  const GeomFill_CoonsAlgPatch aPatch(aB1, aB2, aB3, aB4);
  const auto expected = [&](double U, double V)
  {
    const double s = (U - uMin) / (uMax - uMin);
    const double t = (V - vMin) / (vMax - vMin);
    return aP00.Translated(gp_Vec(aUvec.XYZ() * s + aVvec.XYZ() * t));
  };
  const auto emitPoint = [&](const char* theName, double U, double V)
  {
    Emit(theName, aPatch.Value(U, V).Distance(expected(U, V)));
  };

  const double aUMid = 0.5 * (uMin + uMax);
  const double aVMid = 0.5 * (vMin + vMax);
  emitPoint("corner_p00", uMin, vMin);
  emitPoint("corner_p10", uMax, vMin);
  emitPoint("corner_p11", uMax, vMax);
  emitPoint("corner_p01", uMin, vMax);
  emitPoint("edge_b1_mid", aUMid, vMin);
  emitPoint("edge_b3_mid", aUMid, vMax);
  emitPoint("edge_b2_mid", uMax, aVMid);
  emitPoint("edge_b4_mid", uMin, aVMid);
  emitPoint("interior_a", -1., 4.25);
  emitPoint("interior_b", -1., 4.75);
  emitPoint("interior_c", 5., 4.25);
  emitPoint("interior_d", 5., 4.75);

  std::printf("KF_CPP_COMPLETE\n");
  return 0;
}
