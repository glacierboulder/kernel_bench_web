#include <BRepBuilderAPI_MakeFace.hxx>
#include <BRepGProp_Domain.hxx>
#include <BRepGProp_Face.hxx>
#include <BRepGProp_Vinert.hxx>
#include <TopoDS_Face.hxx>
#include <gp_Ax3.hxx>
#include <gp_Dir.hxx>
#include <gp_Mat.hxx>
#include <gp_Pln.hxx>
#include <gp_Pnt.hxx>
#include <gp_Vec.hxx>
#include <cmath>
#include <cstdio>
#include <string>
#include <vector>

namespace
{
struct Case
{
  std::string Name;
  double      Width;
  double      Depth;
  double      Height;
  gp_Pnt      PlaneOrigin;
  gp_Dir      Normal;
  gp_Dir      U;
  gp_Pnt      Location;
};

bool IsFinite(const gp_Pnt& thePoint)
{
  return std::isfinite(thePoint.X()) && std::isfinite(thePoint.Y()) && std::isfinite(thePoint.Z());
}
} // namespace

int main()
{
  std::vector<Case> aCases;
  {
    const double anAngle = 0.52359877559829887308; // 30 degrees
    const gp_Dir aU(std::cos(anAngle), std::sin(anAngle), 0.0);
    aCases.push_back({"rotated", 2.5, 3.5, 1.75, gp_Pnt(0.0, 0.0, 0.0),
                      gp_Dir(0.0, 0.0, 1.0), aU, gp_Pnt(0.0, 0.0, 0.0)});
  }

  std::vector<TopoDS_Face> aFaces;
  aFaces.reserve(aCases.size());
  for (const Case& aCase : aCases)
  {
    const gp_Pnt aFaceOrigin =
      aCase.PlaneOrigin.Translated(gp_Vec(aCase.Normal) * aCase.Height);
    const gp_Ax3 aFaceAxes(aFaceOrigin, aCase.Normal, aCase.U);
    BRepBuilderAPI_MakeFace aMake(gp_Pln(aFaceAxes), 0.0, aCase.Width, 0.0, aCase.Depth);
    if (!aMake.IsDone() || aMake.Face().IsNull())
    {
      return 2;
    }
    aFaces.push_back(aMake.Face());
  }

  std::puts("KF_CPP_INPUT_VALID true");

  for (std::size_t aCaseIndex = 0; aCaseIndex < aCases.size(); ++aCaseIndex)
  {
    const Case& aCase = aCases[aCaseIndex];
    const gp_Pln aReferencePlane(aCase.PlaneOrigin, aCase.Normal);
    BRepGProp_Face aSurface(aFaces[aCaseIndex]);
    BRepGProp_Domain aDomain(aFaces[aCaseIndex]);
    BRepGProp_Vinert aProps(aSurface, aDomain, aReferencePlane, aCase.Location, 1e-8);

    const gp_Pnt aCenter = aProps.CentreOfMass();
    const gp_Mat anInertia = aProps.MatrixOfInertia();
    if (!IsFinite(aCenter) || !std::isfinite(aProps.Mass()))
    {
      return 3;
    }

    const std::string aPrefix = aCase.Name + "_";
    std::printf("KF_CPP_OBSERVATION %smass %.17g\n", aPrefix.c_str(), aProps.Mass());
    std::printf("KF_CPP_OBSERVATION %scx %.17g\n", aPrefix.c_str(), aCenter.X());
    std::printf("KF_CPP_OBSERVATION %scy %.17g\n", aPrefix.c_str(), aCenter.Y());
    std::printf("KF_CPP_OBSERVATION %scz %.17g\n", aPrefix.c_str(), aCenter.Z());
    std::printf("KF_CPP_OBSERVATION %sI11 %.17g\n", aPrefix.c_str(), anInertia.Value(1, 1));
    std::printf("KF_CPP_OBSERVATION %sI12 %.17g\n", aPrefix.c_str(), anInertia.Value(1, 2));
    std::printf("KF_CPP_OBSERVATION %sI13 %.17g\n", aPrefix.c_str(), anInertia.Value(1, 3));
    std::printf("KF_CPP_OBSERVATION %sI22 %.17g\n", aPrefix.c_str(), anInertia.Value(2, 2));
    std::printf("KF_CPP_OBSERVATION %sI23 %.17g\n", aPrefix.c_str(), anInertia.Value(2, 3));
    std::printf("KF_CPP_OBSERVATION %sI33 %.17g\n", aPrefix.c_str(), anInertia.Value(3, 3));
  }

  std::puts("KF_CPP_COMPLETE");
  return 0;
}
