// Test Coons algorithmic patch evaluation on a translated, non-square
// rectangle.  The four boundary curves are the rectangle edges, so the exact
// Coons patch is (1 + 2*U, -2 + 3*V, 0).  The patch implementation is loaded
// from the build under test; only this test's boundary interface is local.
#include <GeomFill_Boundary.hxx>
#include <GeomFill_CoonsAlgPatch.hxx>
#include <Standard_Transient.hxx>
#include <Standard_Type.hxx>
#include <gp_Pnt.hxx>
#include <gp_Vec.hxx>
#include <dlfcn.h>
#include <cstdio>
#include <new>

GeomFill_Boundary::GeomFill_Boundary(const double theTol3d, const double theTolAng)
    : myT3d(theTol3d), myTang(theTolAng)
{
}

IMPLEMENT_STANDARD_RTTIEXT(GeomFill_Boundary, Standard_Transient)

bool GeomFill_Boundary::HasNormals() const
{
  return false;
}

gp_Vec GeomFill_Boundary::Norm(const double) const
{
  return gp_Vec(0.0, 0.0, 1.0);
}

void GeomFill_Boundary::D1Norm(const double, gp_Vec&, gp_Vec&) const
{
}

namespace
{
class LinearBound : public GeomFill_Boundary
{
public:
  LinearBound(const gp_Pnt& theStart, const gp_Pnt& theEnd)
      : GeomFill_Boundary(1.0e-7, 1.0e-7), myStart(theStart), myEnd(theEnd)
  {
  }

  gp_Pnt Value(const double theU) const override
  {
    return gp_Pnt(myStart.X() + theU * (myEnd.X() - myStart.X()),
                  myStart.Y() + theU * (myEnd.Y() - myStart.Y()),
                  myStart.Z() + theU * (myEnd.Z() - myStart.Z()));
  }

  void D1(const double, gp_Pnt& theP, gp_Vec& theV) const override
  {
    theP = myStart;
    theV = gp_Vec(myEnd.X() - myStart.X(), myEnd.Y() - myStart.Y(), myEnd.Z() - myStart.Z());
  }

  bool HasNormals() const override { return false; }
  gp_Vec Norm(const double) const override { return gp_Vec(0.0, 0.0, 1.0); }
  void D1Norm(const double, gp_Vec&, gp_Vec&) const override {}
  void Reparametrize(const double, const double, const bool, const bool,
                     const double, const double, const bool) override {}
  void Bounds(double& theFirst, double& theLast) const override
  {
    theFirst = 0.0;
    theLast  = 1.0;
  }
  bool IsDegenerated() const override { return false; }

  const opencascade::handle<Standard_Type>& DynamicType() const override
  {
    return Standard_Transient::get_type_descriptor();
  }

private:
  gp_Pnt myStart;
  gp_Pnt myEnd;
};

void obs(const char* theName, double theValue)
{
  std::printf("KF_CPP_OBSERVATION %s %.17g\n", theName, theValue);
}

typedef void (*CtorFn)(void*, const occ::handle<GeomFill_Boundary>&,
                       const occ::handle<GeomFill_Boundary>&,
                       const occ::handle<GeomFill_Boundary>&,
                       const occ::handle<GeomFill_Boundary>&);
typedef gp_Pnt (*ValueFn)(const void*, double, double);
} // namespace

int main()
{
  std::puts("KF_CPP_INPUT_VALID true");

  void* aLib = dlopen("libTKGeomAlgo.so.8.0", RTLD_NOW | RTLD_GLOBAL);
  if (aLib == nullptr)
  {
    aLib = dlopen("libTKGeomAlgo.so", RTLD_NOW | RTLD_GLOBAL);
  }
  if (aLib == nullptr)
  {
    std::fprintf(stderr, "cannot load libTKGeomAlgo: %s\n", dlerror());
    std::puts("KF_CPP_COMPLETE");
    return 0;
  }

  void* aCtorSym = dlsym(
    aLib,
    "_ZN22GeomFill_CoonsAlgPatchC1ERKN11opencascade6handleI17GeomFill_BoundaryEES5_S5_S5_");
  if (aCtorSym == nullptr)
  {
    aCtorSym = dlsym(
      aLib,
      "_ZN22GeomFill_CoonsAlgPatchC2ERKN11opencascade6handleI17GeomFill_BoundaryEES5_S5_S5_");
  }
  ValueFn aValue = reinterpret_cast<ValueFn>(
    dlsym(aLib, "_ZNK22GeomFill_CoonsAlgPatch5ValueEdd"));
  if (aCtorSym == nullptr || aValue == nullptr)
  {
    std::fprintf(stderr, "cannot resolve GeomFill_CoonsAlgPatch::Value\n");
    std::puts("KF_CPP_COMPLETE");
    return 0;
  }
  CtorFn aCtor = reinterpret_cast<CtorFn>(aCtorSym);

  occ::handle<GeomFill_Boundary> aBottom = new LinearBound(gp_Pnt(1, -2, 0), gp_Pnt(3, -2, 0));
  occ::handle<GeomFill_Boundary> aRight  = new LinearBound(gp_Pnt(3, -2, 0), gp_Pnt(3, 1, 0));
  occ::handle<GeomFill_Boundary> aTop    = new LinearBound(gp_Pnt(1, 1, 0), gp_Pnt(3, 1, 0));
  occ::handle<GeomFill_Boundary> aLeft   = new LinearBound(gp_Pnt(1, -2, 0), gp_Pnt(1, 1, 0));

  alignas(GeomFill_CoonsAlgPatch) unsigned char aStorage[sizeof(GeomFill_CoonsAlgPatch)];
  aCtor(aStorage, aBottom, aRight, aTop, aLeft);
  const void* aPatch = aStorage;

  obs("value_015_085_x", aValue(aPatch, 0.15, 0.85).X());
  obs("value_015_085_y", aValue(aPatch, 0.15, 0.85).Y());
  obs("value_085_015_x", aValue(aPatch, 0.85, 0.15).X());
  obs("value_085_015_y", aValue(aPatch, 0.85, 0.15).Y());
  obs("value_04_04_x", aValue(aPatch, 0.4, 0.4).X());
  obs("value_04_04_y", aValue(aPatch, 0.4, 0.4).Y());
  obs("value_00_05_x", aValue(aPatch, 0.0, 0.5).X());
  obs("value_00_05_y", aValue(aPatch, 0.0, 0.5).Y());
  obs("value_10_05_x", aValue(aPatch, 1.0, 0.5).X());
  obs("value_10_05_y", aValue(aPatch, 1.0, 0.5).Y());
  obs("value_06_00_x", aValue(aPatch, 0.6, 0.0).X());
  obs("value_06_00_y", aValue(aPatch, 0.6, 0.0).Y());

  std::puts("KF_CPP_COMPLETE");
  return 0;
}
