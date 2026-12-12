// Neighborhood check for GeomFill_CoonsAlgPatch::Value against the bilinear
// Coons construction defined by four straight boundaries.
//
// The public original checkpoint links only TKernel/TKMath/TKG3d, while the
// Coons patch lives in TKGeomAlgo.  The library is therefore loaded from the
// same locked build at run time; no kernel source is changed.
#include <Geom_Line.hxx>
#include <GeomAdaptor_Curve.hxx>
#include <GeomFill_SimpleBound.hxx>
#include <GeomFill_Boundary.hxx>
#include <GeomFill_CoonsAlgPatch.hxx>
#include <Adaptor3d_Curve.hxx>
#include <Standard_Handle.hxx>
#include <gp_Pnt.hxx>
#include <gp_Dir.hxx>
#include <gp_Vec.hxx>
#include <dlfcn.h>
#include <cstdio>
#include <fstream>
#include <string>
#include <new>
#include <cmath>

typedef occ::handle<GeomFill_Boundary> BoundHandle;

static std::string geomAlgoLibrary()
{
  std::ifstream in("/proc/self/maps");
  std::string line;
  while (std::getline(in, line))
  {
    const std::size_t key = line.find("libTKG3d.so");
    if (key == std::string::npos)
      continue;
    const std::size_t slash = line.rfind('/', key);
    if (slash == std::string::npos)
      continue;
    const std::size_t start = line.rfind(' ', slash);
    const std::size_t end = line.find(' ', key);
    if (start == std::string::npos || end == std::string::npos)
      continue;
    const std::string full = line.substr(start + 1, end - start - 1);
    const std::size_t last = full.rfind('/');
    if (last != std::string::npos)
      return full.substr(0, last + 1) + "libTKGeomAlgo.so.8.0";
  }
  return "libTKGeomAlgo.so.8.0";
}

static BoundHandle makeBound(void* lib,
                             const gp_Pnt& from,
                             const gp_Pnt& to,
                             double first,
                             double last)
{
  const gp_Vec delta(from, to);
  occ::handle<Geom_Line> line = new Geom_Line(from.Translated(-first * gp_Vec(from, to).Normalized()),
                                              gp_Dir(delta));
  occ::handle<GeomAdaptor_Curve> adapted = new GeomAdaptor_Curve(line, first, last);
  occ::handle<Adaptor3d_Curve> curve = adapted;

  typedef void (*Ctor)(GeomFill_SimpleBound*, const occ::handle<Adaptor3d_Curve>&, double, double);
  Ctor ctor = reinterpret_cast<Ctor>(
    dlsym(lib, "_ZN20GeomFill_SimpleBoundC1ERKN11opencascade6handleI15Adaptor3d_CurveEEdd"));
  if (ctor == nullptr)
    return BoundHandle();

  GeomFill_SimpleBound* bound =
    reinterpret_cast<GeomFill_SimpleBound*>(::operator new(sizeof(GeomFill_SimpleBound)));
  ctor(bound, curve, 1.e-7, 0.0);
  BoundHandle result;
  result = bound;
  return result;
}

static gp_Pnt bilinear(const gp_Pnt& a, const gp_Pnt& b, const gp_Pnt& c, const gp_Pnt& d,
                       double u, double v)
{
  const double x = (1.0 - u) * (1.0 - v) * a.X() + u * (1.0 - v) * b.X()
                   + u * v * c.X() + (1.0 - u) * v * d.X();
  const double y = (1.0 - u) * (1.0 - v) * a.Y() + u * (1.0 - v) * b.Y()
                   + u * v * c.Y() + (1.0 - u) * v * d.Y();
  const double z = (1.0 - u) * (1.0 - v) * a.Z() + u * (1.0 - v) * b.Z()
                   + u * v * c.Z() + (1.0 - u) * v * d.Z();
  return gp_Pnt(x, y, z);
}

int main(int argc, char** argv)
{
  (void)argc;
  (void)argv;
  std::printf("KF_CPP_INPUT_VALID true\n");

  void* lib = dlopen(geomAlgoLibrary().c_str(), RTLD_NOW | RTLD_GLOBAL);
  if (lib == nullptr)
  {
    std::fprintf(stderr, "cannot load TKGeomAlgo: {'a': '1, 2, 3', 'b': '3, 2, 3', 'c': '3, 5, 3 + std::sqrt(7.0)', 'd': '1, 5, 3 + std::sqrt(7.0)', 'u0': '1.0', 'u1': '3.0', 'v0': '2.0', 'v1': '6.0', 'samples': '{{1.4, 4.7}, {2.6, 2.6}, {1.9, 5.4}, {2.9, 3.1}}'}\n", dlerror());
    return 1;
  }

  const gp_Pnt a(1, 2, 3), b(3, 2, 3), c(3, 5, 3 + std::sqrt(7.0)), d(1, 5, 3 + std::sqrt(7.0));
  const double u0 = 1.0, u1 = 3.0, v0 = 2.0, v1 = 6.0;
  BoundHandle b1 = makeBound(lib, a, b, u0, u1);
  BoundHandle b2 = makeBound(lib, b, c, v0, v1);
  BoundHandle b3 = makeBound(lib, d, c, u0, u1);
  BoundHandle b4 = makeBound(lib, a, d, v0, v1);
  if (b1.IsNull() || b2.IsNull() || b3.IsNull() || b4.IsNull())
    return 1;

  typedef void (*Ctor)(GeomFill_CoonsAlgPatch*, const BoundHandle&, const BoundHandle&,
                       const BoundHandle&, const BoundHandle&);
  Ctor ctor = reinterpret_cast<Ctor>(
    dlsym(lib, "_ZN22GeomFill_CoonsAlgPatchC1ERKN11opencascade6handleI17GeomFill_BoundaryEES5_S5_S5_"));
  typedef gp_Pnt (*ValueFn)(const GeomFill_CoonsAlgPatch*, double, double);
  ValueFn value = reinterpret_cast<ValueFn>(dlsym(lib, "_ZNK22GeomFill_CoonsAlgPatch5ValueEdd"));
  if (ctor == nullptr || value == nullptr)
    return 1;

  GeomFill_CoonsAlgPatch* patch =
    reinterpret_cast<GeomFill_CoonsAlgPatch*>(::operator new(sizeof(GeomFill_CoonsAlgPatch)));
  ctor(patch, b1, b2, b3, b4);

  const double uv[4][2] = {{1.4, 4.7}, {2.6, 2.6}, {1.9, 5.4}, {2.9, 3.1}};
  for (int i = 0; i < 4; ++i)
  {
    const double u = (uv[i][0] - u0) / (u1 - u0);
    const double v = (uv[i][1] - v0) / (v1 - v0);
    const gp_Pnt observed = value(patch, uv[i][0], uv[i][1]);
    const gp_Pnt expected = bilinear(a, b, c, d, u, v);
    std::printf("KF_CPP_OBSERVATION interior_%d_error %.17g\n", i,
                observed.Distance(expected));
  }

  std::printf("KF_CPP_COMPLETE\n");
  return 0;
}
