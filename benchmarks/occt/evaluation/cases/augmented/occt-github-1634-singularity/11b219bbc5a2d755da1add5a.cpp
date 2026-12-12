#include <Geom_BSplineCurve.hxx>
#include <GeomAdaptor_Curve.hxx>
#include <GeomFill_SimpleBound.hxx>
#include <GeomFill_CoonsAlgPatch.hxx>
#include <NCollection_Array1.hxx>
#include <gp_Pnt.hxx>
#include <algorithm>
#include <cmath>
#include <cstdio>

static occ::handle<GeomFill_SimpleBound> lineBound(const gp_Pnt& p0, const gp_Pnt& p1)
{
  NCollection_Array1<gp_Pnt> poles(1, 2);
  poles.SetValue(1, p0);
  poles.SetValue(2, p1);
  NCollection_Array1<double> knots(1, 2);
  knots.SetValue(1, 0.0);
  knots.SetValue(2, 1.0);
  NCollection_Array1<int> mult(1, 2);
  mult.Init(2);
  occ::handle<Geom_Curve> line = new Geom_BSplineCurve(poles, knots, mult, 1);
  occ::handle<GeomAdaptor_Curve> adapt = new GeomAdaptor_Curve(line, 0., 1.);
  return new GeomFill_SimpleBound(adapt, 1e-7, 1e-7);
}

static gp_Pnt bilinear(const gp_Pnt& p00, const gp_Pnt& p10,
                       const gp_Pnt& p11, const gp_Pnt& p01,
                       double u, double v)
{
  const double w00 = (1.0 - u) * (1.0 - v);
  const double w10 = u * (1.0 - v);
  const double w11 = u * v;
  const double w01 = (1.0 - u) * v;
  return gp_Pnt(w00 * p00.X() + w10 * p10.X() + w11 * p11.X() + w01 * p01.X(),
                w00 * p00.Y() + w10 * p10.Y() + w11 * p11.Y() + w01 * p01.Y(),
                w00 * p00.Z() + w10 * p10.Z() + w11 * p11.Z() + w01 * p01.Z());
}

int main(int argc, char** argv)
{
  (void)argc; (void)argv;
  // Non-planar bilinear patch. B1/B3 are U-parameterized edges; B2/B4 are
  // V-parameterized edges.  A Coons patch with linear edges is the bilinear
  // interpolation of its four corners.
  const gp_Pnt p00(1,2,3), p10(4,2,5), p11(5,6,8), p01(2,5,4);
  occ::handle<GeomFill_SimpleBound> b1 = lineBound(p00, p10);
  occ::handle<GeomFill_SimpleBound> b2 = lineBound(p10, p11);
  occ::handle<GeomFill_SimpleBound> b3 = lineBound(p01, p11);
  occ::handle<GeomFill_SimpleBound> b4 = lineBound(p00, p01);
  occ::handle<GeomFill_CoonsAlgPatch> patch = new GeomFill_CoonsAlgPatch(b1, b2, b3, b4);

  std::printf("KF_CPP_INPUT_VALID true\n");
  const double uv1[2] = {0.30, 0.80};
  const double uv2[2] = {0.85, 0.15};
  const double eval[2][2] = {{uv1[0],uv1[1]},{uv2[0],uv2[1]}};
  const char* tags[2] = {"a","b"};
  for (int i = 0; i < 2; ++i)
  {
    gp_Pnt p = patch->Value(eval[i][0], eval[i][1]);
    gp_Pnt q = bilinear(p00,p10,p11,p01,eval[i][0],eval[i][1]);
    std::printf("KF_CPP_OBSERVATION interior_%s_x %.17g\n", tags[i], p.X());
    std::printf("KF_CPP_OBSERVATION interior_%s_y %.17g\n", tags[i], p.Y());
    std::printf("KF_CPP_OBSERVATION interior_%s_z %.17g\n", tags[i], p.Z());
    std::printf("KF_CPP_OBSERVATION interior_%s_residual %.17g\n", tags[i], p.Distance(q));
  }
  double rv0 = 0, rv1 = 0, ru0 = 0, ru1 = 0;
  for (int i = 1; i <= 3; ++i)
  {
    const double t = 0.25 * i;
    rv0 = std::max(rv0, patch->Value(t, 0.0).Distance(bilinear(p00,p10,p11,p01,t,0.0)));
    rv1 = std::max(rv1, patch->Value(t, 1.0).Distance(bilinear(p00,p10,p11,p01,t,1.0)));
    ru0 = std::max(ru0, patch->Value(0.0, t).Distance(bilinear(p00,p10,p11,p01,0.0,t)));
    ru1 = std::max(ru1, patch->Value(1.0, t).Distance(bilinear(p00,p10,p11,p01,1.0,t)));
  }
  std::printf("KF_CPP_OBSERVATION edge_v0_residual %.17g\n", rv0);
  std::printf("KF_CPP_OBSERVATION edge_v1_residual %.17g\n", rv1);
  std::printf("KF_CPP_OBSERVATION edge_u0_residual %.17g\n", ru0);
  std::printf("KF_CPP_OBSERVATION edge_u1_residual %.17g\n", ru1);
  std::printf("KF_CPP_COMPLETE\n");
  return 0;
}
