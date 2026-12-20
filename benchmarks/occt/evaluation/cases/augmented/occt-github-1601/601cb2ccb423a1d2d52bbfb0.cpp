#include <BRepGProp_VinertGK.hxx>
#include <BRepBuilderAPI_MakeFace.hxx>
#include <BRepGProp_Domain.hxx>
#include <BRepGProp_Face.hxx>
#include <gp_Ax3.hxx>
#include <gp_Pln.hxx>
#include <gp_Pnt.hxx>
#include <gp_Dir.hxx>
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
  const gp_Pnt P0(0.5, -1.25, 2.0);
  const gp_Dir N(1.0, 2.0, 2.0);
  const gp_Dir U(2.0, -1.0, 0.0);
  const double w = 3.0, d = 2.0, h = 1.25;
  const gp_Pln plane(gp_Ax3(P0, N, U));
  const gp_Pnt faceOrigin(P0.X() + N.X() * h, P0.Y() + N.Y() * h, P0.Z() + N.Z() * h);
  BRepBuilderAPI_MakeFace make(gp_Pln(gp_Ax3(faceOrigin, N, U)), 0.0, w, 0.0, d);
  if (!make.IsDone() || make.Face().IsNull())
    return 3;
  const TopoDS_Face face = make.Face();
  std::printf("KF_CPP_INPUT_VALID true\n");

  BRepGProp_Face surface(face);
  BRepGProp_Domain domain(face);
  BRepGProp_VinertGK gk(surface, domain, plane, gp_Pnt(1.1, -0.3, 2.7), 1e-8, true, true);
  const gp_Mat I = gk.MatrixOfInertia();
  emit("mass", gk.Mass());
  emit("cmx", gk.CentreOfMass().X());
  emit("cmy", gk.CentreOfMass().Y());
  emit("cmz", gk.CentreOfMass().Z());
  emit("Ixx", I.Value(1, 1));
  emit("Iyy", I.Value(2, 2));
  emit("Izz", I.Value(3, 3));
  emit("Ixy", I.Value(1, 2));
  emit("Ixz", I.Value(1, 3));
  emit("Iyz", I.Value(2, 3));

  BRepGProp_Face naturalSurface(face);
  BRepGProp_VinertGK naturalGk(naturalSurface, plane, gp_Pnt(1.1, -0.3, 2.7), 1e-8, true, true);
  emit("natural_mass", naturalGk.Mass());
  emit("natural_Ixx", naturalGk.MatrixOfInertia().Value(1, 1));

  std::printf("KF_CPP_COMPLETE\n");
  return 0;
}
