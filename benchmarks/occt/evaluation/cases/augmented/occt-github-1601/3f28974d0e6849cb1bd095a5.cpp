#include <BRepGProp_Vinert.hxx>
#include <BRepBuilderAPI_MakeFace.hxx>
#include <BRepGProp_Domain.hxx>
#include <BRepGProp_Face.hxx>
#include <gp_Ax3.hxx>
#include <gp_Pln.hxx>
#include <gp_Pnt.hxx>
#include <gp_Dir.hxx>
#include <gp_Vec.hxx>
#include <gp_Mat.hxx>
#include <cstdio>

static void emit(const char* name, double value)
{
  std::printf("KF_CPP_OBSERVATION %s %.17g\n", name, value);
}

int main(int argc, char** argv)
{
  (void)argc;
  (void)argv;
  const gp_Pnt P0(1.0, 2.0, -0.5);
  const gp_Dir N(1.0, 1.0, 2.0);
  const gp_Dir U(1.0, -1.0, 0.0);
  const double w = 2.4, d = 1.6, h = 0.9;
  const gp_Ax3 planeAx(P0, N, U);
  const gp_Pln plane(planeAx);
  const gp_Pnt faceOrigin(P0.X() + N.X() * h, P0.Y() + N.Y() * h, P0.Z() + N.Z() * h);
  BRepBuilderAPI_MakeFace make(gp_Pln(gp_Ax3(faceOrigin, N, U)), 0.0, w, 0.0, d);
  if (!make.IsDone() || make.Face().IsNull())
    return 3;
  const TopoDS_Face face = make.Face();
  const gp_Vec ux(planeAx.XDirection());
  const gp_Vec uy(planeAx.YDirection());
  const gp_Vec un(planeAx.Direction());
  const gp_Pnt centroid(P0.X() + ux.X() * (w / 2.0) + uy.X() * (d / 2.0) + un.X() * (h / 2.0),
                        P0.Y() + ux.Y() * (w / 2.0) + uy.Y() * (d / 2.0) + un.Y() * (h / 2.0),
                        P0.Z() + ux.Z() * (w / 2.0) + uy.Z() * (d / 2.0) + un.Z() * (h / 2.0));
  std::printf("KF_CPP_INPUT_VALID true\n");

  {
    BRepGProp_Face surface(face);
    BRepGProp_Domain domain(face);
    BRepGProp_Vinert v(surface, domain, plane, centroid);
    const gp_Mat I = v.MatrixOfInertia();
    emit("domain_Ixx", I.Value(1, 1));
    emit("domain_Iyy", I.Value(2, 2));
    emit("domain_Izz", I.Value(3, 3));
    emit("domain_Ixy", I.Value(1, 2));
    emit("domain_Ixz", I.Value(1, 3));
    emit("domain_Iyz", I.Value(2, 3));
  }
  {
    BRepGProp_Face surface(face);
    BRepGProp_Vinert v(surface, plane, centroid);
    const gp_Mat I = v.MatrixOfInertia();
    emit("natural_Ixx", I.Value(1, 1));
    emit("natural_Iyy", I.Value(2, 2));
    emit("natural_Izz", I.Value(3, 3));
  }
  {
    BRepGProp_Face surface(face);
    BRepGProp_Domain domain(face);
    BRepGProp_Vinert v(surface, domain, plane, centroid, 1e-8);
    const gp_Mat I = v.MatrixOfInertia();
    emit("adaptive_Ixx", I.Value(1, 1));
    emit("adaptive_Iyy", I.Value(2, 2));
    emit("adaptive_Izz", I.Value(3, 3));
  }

  std::printf("KF_CPP_COMPLETE\n");
  return 0;
}
