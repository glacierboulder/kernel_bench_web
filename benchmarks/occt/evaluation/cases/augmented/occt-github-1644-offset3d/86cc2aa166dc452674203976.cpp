#include <Geom_Line.hxx>
#include <Geom_TrimmedCurve.hxx>
#include <GeomAdaptor_Curve.hxx>
#include <GeomFill_SimpleBound.hxx>
#include <GeomFill_CoonsAlgPatch.hxx>
#include <gp_Pnt.hxx>
#include <gp_Vec.hxx>
#include <dlfcn.h>
#include <cmath>
#include <cstdio>

namespace {
void emit(const char* name, double value)
{
  if (std::abs(value) < 1e-15)
  {
    value = 0.0;
  }
  std::printf("KF_CPP_OBSERVATION %s %.17g\n", name, value);
}

struct PatchApi
{
  void* lib = nullptr;
  void (*ctor)(void*, const void*, const void*, const void*, const void*) = nullptr;
  void (*value)(gp_Pnt*, const void*, double, double) = nullptr;
  void (*boundCtor)(void*, const void*, double, double) = nullptr;

  bool load()
  {
    lib = dlopen("libTKGeomAlgo.so", RTLD_LAZY | RTLD_GLOBAL);
    if (!lib)
    {
      lib = dlopen("libTKGeomAlgo.so.8.0", RTLD_LAZY | RTLD_GLOBAL);
    }
    if (!lib)
    {
      return false;
    }
    ctor = reinterpret_cast<void (*)(void*, const void*, const void*, const void*, const void*)>(
      dlsym(lib,
            "_ZN22GeomFill_CoonsAlgPatchC1ERKN11opencascade6handleI17GeomFill_BoundaryEES5_S5_S5_"));
    value = reinterpret_cast<void (*)(gp_Pnt*, const void*, double, double)>(
      dlsym(lib, "_ZNK22GeomFill_CoonsAlgPatch5ValueEdd"));
    boundCtor = reinterpret_cast<void (*)(void*, const void*, double, double)>(
      dlsym(lib, "_ZN20GeomFill_SimpleBoundC1ERKN11opencascade6handleI15Adaptor3d_CurveEEdd"));
    return ctor && value && boundCtor;
  }

  void* makeBound(const occ::handle<Geom_Curve>& curve)
  {
    occ::handle<Adaptor3d_Curve> adaptor = new GeomAdaptor_Curve(curve);
    void* memory = ::operator new(sizeof(GeomFill_SimpleBound));
    boundCtor(memory, &adaptor, 1e-7, 1e-7);
    reinterpret_cast<Standard_Transient*>(memory)->IncrementRefCounter();
    return memory;
  }

  void* makePatch(const occ::handle<Geom_Curve>& b1,
                  const occ::handle<Geom_Curve>& b2,
                  const occ::handle<Geom_Curve>& b3,
                  const occ::handle<Geom_Curve>& b4)
  {
    void* bounds[4] = {makeBound(b1), makeBound(b2), makeBound(b3), makeBound(b4)};
    void* patch = ::operator new(sizeof(GeomFill_CoonsAlgPatch));
    ctor(patch, &bounds[0], &bounds[1], &bounds[2], &bounds[3]);
    return patch;
  }
};

occ::handle<Geom_Curve> linearBoundary(double x0, double y0,
                                       double x1, double y1)
{
  gp_Lin line(gp_Pnt(x0, y0, 0.0), gp_Dir(x1 - x0, y1 - y0, 0.0));
  return occ::handle<Geom_Curve>(new Geom_TrimmedCurve(new Geom_Line(line), 0.0, 1.0));
}
}

int main(int argc, char** argv)
{
  (void)argc;
  (void)argv;
  PatchApi api;
  if (!api.load())
  {
    std::fprintf(stderr, "failed to load Coons patch symbols\n");
    return 2;
  }

  // Unit square planar patch: B1(U)=(U,0,0), B2(V)=(1,V,0),
  // B3(U)=(U,1,0), B4(V)=(0,V,0).  Correct Coons Value is (U,V,0).
  occ::handle<Geom_Curve> b1 = linearBoundary(0.0, 0.0, 1.0, 0.0);
  occ::handle<Geom_Curve> b2 = linearBoundary(1.0, 0.0, 1.0, 1.0);
  occ::handle<Geom_Curve> b3 = linearBoundary(0.0, 1.0, 1.0, 1.0);
  occ::handle<Geom_Curve> b4 = linearBoundary(0.0, 0.0, 0.0, 1.0);
  if (b1.IsNull() || b2.IsNull() || b3.IsNull() || b4.IsNull())
  {
    return 3;
  }
  std::printf("KF_CPP_INPUT_VALID true\n");
  void* patch = api.makePatch(b1, b2, b3, b4);

  const double points[4][2] = {{0.125, 0.875}, {0.25, 0.75}, {0.75, 0.25}, {0.875, 0.125}};
  for (int i = 0; i < 4; ++i)
  {
    gp_Pnt p;
    api.value(&p, patch, points[i][0], points[i][1]);
    char name[64];
    std::snprintf(name, sizeof(name), "p%d_x", i);
    emit(name, p.X());
    std::snprintf(name, sizeof(name), "p%d_y", i);
    emit(name, p.Y());
    std::snprintf(name, sizeof(name), "p%d_z", i);
    emit(name, p.Z());
  }
  std::puts("KF_CPP_COMPLETE");
  return 0;
}
