#include <Geom_Line.hxx>
#include <GeomAdaptor_Curve.hxx>
#include <GeomFill_SimpleBound.hxx>
#include <GeomFill_CoonsAlgPatch.hxx>
#include <gp_Pnt.hxx>
#include <gp_Dir.hxx>
#include <algorithm>
#include <cmath>
#include <cstdio>

static occ::handle<GeomFill_SimpleBound> lineBound(const gp_Pnt& p, const gp_Dir& d)
{
  occ::handle<Geom_Curve> line = new Geom_Line(p, d);
  occ::handle<GeomAdaptor_Curve> adapt = new GeomAdaptor_Curve(line, 0., 1.);
  return new GeomFill_SimpleBound(adapt, 1e-7, 1e-7);
}

int main(int argc, char** argv)
{
  (void)argc; (void)argv;
  // Unit square: B1/B3 are U-parameterized edges at V=0 and V=1;
  // B2/B4 are V-parameterized edges at U=1 and U=0.
  occ::handle<GeomFill_SimpleBound> b1 = lineBound(gp_Pnt(0,0,0), gp_Dir(1,0,0));
  occ::handle<GeomFill_SimpleBound> b2 = lineBound(gp_Pnt(1,0,0), gp_Dir(0,1,0));
  occ::handle<GeomFill_SimpleBound> b3 = lineBound(gp_Pnt(0,1,0), gp_Dir(1,0,0));
  occ::handle<GeomFill_SimpleBound> b4 = lineBound(gp_Pnt(0,0,0), gp_Dir(0,1,0));
  occ::handle<GeomFill_CoonsAlgPatch> patch = new GeomFill_CoonsAlgPatch(b1, b2, b3, b4);

  std::printf("KF_CPP_INPUT_VALID true\n");
  double rv0 = 0.0, rv1 = 0.0;
  for (int i = 1; i <= 3; ++i)
  {
    const double u = 0.25 * i;
    const gp_Pnt p0 = patch->Value(u, 0.0);
    const gp_Pnt p1 = patch->Value(u, 1.0);
    rv0 = std::max(rv0, p0.Distance(gp_Pnt(u, 0.0, 0.0)));
    rv1 = std::max(rv1, p1.Distance(gp_Pnt(u, 1.0, 0.0)));
    const int tag = 25 * i;
    std::printf("KF_CPP_OBSERVATION edge_v0_u%d_x %.17g\n", tag, p0.X());
    std::printf("KF_CPP_OBSERVATION edge_v1_u%d_x %.17g\n", tag, p1.X());
  }
  const gp_Pnt u0 = patch->Value(0.0, 0.5);
  const gp_Pnt u1 = patch->Value(1.0, 0.5);
  std::printf("KF_CPP_OBSERVATION edge_u0_mid_x %.17g\n", u0.X());
  std::printf("KF_CPP_OBSERVATION edge_u0_mid_y %.17g\n", u0.Y());
  std::printf("KF_CPP_OBSERVATION edge_u1_mid_x %.17g\n", u1.X());
  std::printf("KF_CPP_OBSERVATION edge_u1_mid_y %.17g\n", u1.Y());
  std::printf("KF_CPP_OBSERVATION edge_v0_max_residual %.17g\n", rv0);
  std::printf("KF_CPP_OBSERVATION edge_v1_max_residual %.17g\n", rv1);
  std::printf("KF_CPP_COMPLETE\n");
  return 0;
}
