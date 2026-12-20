// Neighborhood case: non-planar saddle patch with unequal native U/V ranges.
// Four straight boundaries are chosen on S(u,v)=(u,v,u*v) so that opposite
// boundaries have equal parameter lengths.  The Coons patch must reproduce
// the bilinear saddle; in particular Value(U,V) must sample the U-direction
// boundaries B1 and B3 at U, not V.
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
  const double anULength = std::sqrt(32.0);
  const double aVLength  = std::sqrt(20.0);

  // Corners of S(u,v) = (u, v, u*v) on u in [-2,2], v in [-1,1].
  const gp_Pnt aP00(-2., -1.,  2.);
  const gp_Pnt aP10( 2., -1., -2.);
  const gp_Pnt aP11( 2.,  1.,  2.);
  const gp_Pnt aP01(-2.,  1., -2.);

  const occ::handle<GeomFill_Boundary> aB1 = Bound(aP00, aP10); // u increasing, v=-1
  const occ::handle<GeomFill_Boundary> aB2 = Bound(aP10, aP11); // v increasing, u=2
  const occ::handle<GeomFill_Boundary> aB3 = Bound(aP01, aP11); // u increasing, v=1
  const occ::handle<GeomFill_Boundary> aB4 = Bound(aP00, aP01); // v increasing, u=-2

  double uMin = 0., uMax = 0., vMin = 0., vMax = 0.;
  aB1->Bounds(uMin, uMax);
  aB3->Bounds(vMin, vMax); // temporarily reused for B3
  double b3Min = vMin, b3Max = vMax;
  aB2->Bounds(vMin, vMax);
  aB4->Bounds(uMin, uMax); // temporarily reused for B4
  double b4Min = uMin, b4Max = uMax;
  aB1->Bounds(uMin, uMax);

  const double aTol = 1.e-9;
  const bool aValid = std::abs(uMin) <= aTol && std::abs(uMax - anULength) <= aTol
      && std::abs(b3Min) <= aTol && std::abs(b3Max - anULength) <= aTol
      && std::abs(vMin) <= aTol && std::abs(vMax - aVLength) <= aTol
      && std::abs(b4Min) <= aTol && std::abs(b4Max - aVLength) <= aTol;
  std::printf("KF_CPP_INPUT_VALID %s\n", aValid ? "true" : "false");
  if (!aValid)
  {
    return 1;
  }

  const GeomFill_CoonsAlgPatch aPatch(aB1, aB2, aB3, aB4);

  const auto expected = [&](double U, double V)
  {
    const double s = U / anULength;
    const double t = V / aVLength;
    const double u = -2. + 4. * s;
    const double v = -1. + 2. * t;
    return gp_Pnt(u, v, u * v);
  };

  const auto emitPoint = [&](const char* theName, double U, double V)
  {
    Emit(theName, aPatch.Value(U, V).Distance(expected(U, V)));
  };

  // Four corners.
  emitPoint("corner_p00", 0., 0.);
  emitPoint("corner_p10", anULength, 0.);
  emitPoint("corner_p11", anULength, aVLength);
  emitPoint("corner_p01", 0., aVLength);
  // Four boundary midpoints.
  emitPoint("edge_b1_mid", 0.5 * anULength, 0.);
  emitPoint("edge_b3_mid", 0.5 * anULength, aVLength);
  emitPoint("edge_b2_mid", anULength, 0.5 * aVLength);
  emitPoint("edge_b4_mid", 0., 0.5 * aVLength);
  // Four interior points away from the U=V diagonal.
  emitPoint("interior_s025_t025", 0.25 * anULength, 0.25 * aVLength);
  emitPoint("interior_s025_t075", 0.25 * anULength, 0.75 * aVLength);
  emitPoint("interior_s075_t025", 0.75 * anULength, 0.25 * aVLength);
  emitPoint("interior_s075_t075", 0.75 * anULength, 0.75 * aVLength);

  std::printf("KF_CPP_COMPLETE\n");
  return 0;
}
