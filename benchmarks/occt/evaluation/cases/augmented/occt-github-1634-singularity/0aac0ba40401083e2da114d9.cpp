#include <Geom_Line.hxx>
#include <GeomAdaptor_Curve.hxx>
#include <GeomFill_SimpleBound.hxx>
#include <GeomFill_CoonsAlgPatch.hxx>
#include <gp_Pnt.hxx>
#include <gp_Dir.hxx>
#include <gp_Vec.hxx>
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
  occ::handle<GeomFill_SimpleBound> b1 = lineBound(gp_Pnt(0,0,0), gp_Dir(1,0,0));
  occ::handle<GeomFill_SimpleBound> b2 = lineBound(gp_Pnt(1,0,0), gp_Dir(0,1,0));
  occ::handle<GeomFill_SimpleBound> b3 = lineBound(gp_Pnt(0,1,0), gp_Dir(1,0,0));
  occ::handle<GeomFill_SimpleBound> b4 = lineBound(gp_Pnt(0,0,0), gp_Dir(0,1,0));
  occ::handle<GeomFill_CoonsAlgPatch> patch = new GeomFill_CoonsAlgPatch(b1, b2, b3, b4);

  std::printf("KF_CPP_INPUT_VALID true\n");
  const gp_Pnt e00 = patch->Value(0.0, 0.0);
  const gp_Pnt e10 = patch->Value(1.0, 0.0);
  const gp_Pnt e01 = patch->Value(0.0, 1.0);
  const gp_Pnt e11 = patch->Value(1.0, 1.0);
  std::printf("KF_CPP_OBSERVATION edge_v0_span %.17g\n", e10.Distance(e00));
  std::printf("KF_CPP_OBSERVATION edge_v1_span %.17g\n", e11.Distance(e01));
  std::printf("KF_CPP_OBSERVATION edge_u0_span %.17g\n", e01.Distance(e00));
  std::printf("KF_CPP_OBSERVATION edge_u1_span %.17g\n", e11.Distance(e10));

  const double U = 0.40, V = 0.70, h = 1e-6;
  gp_Vec dU = patch->D1U(U, V);
  gp_Vec dV = patch->D1V(U, V);
  gp_Pnt pu0 = patch->Value(U - h, V), pu1 = patch->Value(U + h, V);
  gp_Pnt pv0 = patch->Value(U, V - h), pv1 = patch->Value(U, V + h);
  gp_Vec fdU((pu1.X()-pu0.X())/(2*h), (pu1.Y()-pu0.Y())/(2*h), (pu1.Z()-pu0.Z())/(2*h));
  gp_Vec fdV((pv1.X()-pv0.X())/(2*h), (pv1.Y()-pv0.Y())/(2*h), (pv1.Z()-pv0.Z())/(2*h));
  std::printf("KF_CPP_OBSERVATION dU_fd_residual %.17g\n", (fdU - dU).Magnitude());
  std::printf("KF_CPP_OBSERVATION dV_fd_residual %.17g\n", (fdV - dV).Magnitude());
  std::printf("KF_CPP_OBSERVATION dU_x %.17g\n", dU.X());
  std::printf("KF_CPP_OBSERVATION dU_y %.17g\n", dU.Y());
  std::printf("KF_CPP_OBSERVATION dV_x %.17g\n", dV.X());
  std::printf("KF_CPP_OBSERVATION dV_y %.17g\n", dV.Y());
  std::printf("KF_CPP_COMPLETE\n");
  return 0;
}
