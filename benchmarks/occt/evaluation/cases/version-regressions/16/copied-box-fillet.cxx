#include <BRepAdaptor_Curve.hxx>
#include <BRepAdaptor_Surface.hxx>
#include <BRepBndLib.hxx>
#include <BRepBuilderAPI_Copy.hxx>
#include <BRepCheck_Analyzer.hxx>
#include <BRepClass3d_SolidClassifier.hxx>
#include <BRepFilletAPI_MakeFillet.hxx>
#include <BRepGProp.hxx>
#include <BRepPrimAPI_MakeBox.hxx>
#include <Bnd_Box.hxx>
#include <GProp_GProps.hxx>
#include <NCollection_IndexedMap.hxx>
#include <TopExp.hxx>
#include <TopExp_Explorer.hxx>
#include <TopTools_ShapeMapHasher.hxx>
#include <TopoDS.hxx>
#include <TopoDS_Edge.hxx>
#include <TopoDS_Face.hxx>
#include <TopoDS_Iterator.hxx>
#include <TopoDS_Solid.hxx>
#include <gp_Cylinder.hxx>
#include <gp_Pln.hxx>

#include <algorithm>
#include <array>
#include <cmath>
#include <iostream>
#include <stdexcept>
#include <string>

namespace
{
constexpr double Side = 20.0;
constexpr double Radius = 1.0;
constexpr double Tolerance = 1e-7;
const double Pi = std::acos(-1.0);

void require(bool condition, const char* message)
{
  if (!condition)
    throw std::runtime_error(message);
}

bool near(double measured, double expected)
{
  return std::abs(measured - expected) <= Tolerance;
}

TopoDS_Solid singleSolid(TopoDS_Shape shape)
{
  while (!shape.IsNull() && shape.ShapeType() == TopAbs_COMPOUND)
  {
    TopoDS_Iterator children(shape);
    if (!children.More())
      return {};
    const TopoDS_Shape child = children.Value();
    children.Next();
    if (children.More())
      return {};
    shape = child;
  }
  return !shape.IsNull() && shape.ShapeType() == TopAbs_SOLID ? TopoDS::Solid(shape) : TopoDS_Solid{};
}

bool validSolid(const TopoDS_Shape& shape)
{
  return !singleSolid(shape).IsNull() && BRepCheck_Analyzer(shape).IsValid();
}

double volume(const TopoDS_Shape& shape)
{
  GProp_GProps properties;
  BRepGProp::VolumeProperties(shape, properties);
  return properties.Mass();
}

bool verticalEdgeAt(const TopoDS_Edge& edge, double corner)
{
  const BRepAdaptor_Curve line(edge);
  if (line.GetType() != GeomAbs_Line)
    return false;
  const gp_Pnt first = line.Value(line.FirstParameter()), last = line.Value(line.LastParameter());
  return near(first.X(), corner) && near(first.Y(), corner)
         && near(last.X(), corner) && near(last.Y(), corner)
         && near(std::min(first.Z(), last.Z()), 0) && near(std::max(first.Z(), last.Z()), Side);
}

TopoDS_Edge selectEdge(const TopoDS_Shape& original, double corner)
{
  NCollection_IndexedMap<TopoDS_Shape, TopTools_ShapeMapHasher> edges;
  TopExp::MapShapes(original, TopAbs_EDGE, edges);
  TopoDS_Edge selected;
  for (int i = 1; i <= edges.Extent(); ++i)
  {
    const TopoDS_Edge& edge = TopoDS::Edge(edges(i));
    if (!verticalEdgeAt(edge, corner))
      continue;
    require(selected.IsNull(), "selected box edge is ambiguous");
    selected = edge;
  }
  require(!selected.IsNull(), "selected box edge is absent");
  return selected;
}

bool insideAt(const TopoDS_Shape& shape, const gp_Pnt& point)
{
  const TopoDS_Solid solid = singleSolid(shape);
  require(!solid.IsNull(), "material witness requires one solid");
  const BRepClass3d_SolidClassifier classifier(solid, point, Tolerance);
  require(classifier.State() == TopAbs_IN || classifier.State() == TopAbs_OUT,
          "material witness is on an unclassified boundary");
  return classifier.State() == TopAbs_IN;
}

void checkBox(const TopoDS_Shape& shape)
{
  require(validSolid(shape) && near(volume(shape), Side * Side * Side), "box is invalid or changed");
  Bnd_Box bounds;
  BRepBndLib::AddOptimal(shape, bounds, false, false);
  require(!bounds.IsVoid() && !bounds.IsOpen()
          && bounds.CornerMin().Distance(gp_Pnt(0, 0, 0)) <= Tolerance
          && bounds.CornerMax().Distance(gp_Pnt(Side, Side, Side)) <= Tolerance
          && insideAt(shape, gp_Pnt(0.1, 0.1, Side / 2))
          && insideAt(shape, gp_Pnt(Side - 0.1, Side - 0.1, Side / 2)),
          "box bounds or corner material changed");
}

TopoDS_Shape roundCopy(const TopoDS_Shape& original, double corner)
{
  const TopoDS_Edge sourceEdge = selectEdge(original, corner);
  BRepBuilderAPI_Copy copying(original, true, false);
  require(copying.IsDone(), "box copy failed");
  const TopoDS_Shape copied = copying.Shape();
  checkBox(copied);
  require(!copied.IsPartner(original), "box copy reuses the input topology");
  const TopoDS_Edge copiedEdge = selectEdge(copied, corner);
  require(!copiedEdge.IsPartner(sourceEdge) && copying.ModifiedShape(sourceEdge).IsSame(copiedEdge),
          "copied edge mapping changed");
  BRepFilletAPI_MakeFillet fillet(copied);
  fillet.Add(Radius, copiedEdge);
  fillet.Build();
  require(fillet.IsDone(), "copy fillet failed");
  const TopoDS_Shape& output = fillet.Shape();
  if (!output.IsNull())
    std::cout << "RESULT corner=" << corner << " root_type=" << static_cast<int>(output.ShapeType()) << '\n';
  return output;
}

std::string verdict(const TopoDS_Shape& shape, double corner)
{
  require(validSolid(shape), "fillet output is not a valid solid");
  const double expectedVolume = Side * Side * Side - Side * Radius * Radius * (1 - Pi / 4);
  if (near(volume(shape), Side * Side * Side))
    return "no_fillet";
  require(std::abs(volume(shape) - expectedVolume) <= 1e-5, "fillet volume differs from analytic value");
  std::array<int, 6> planes{};
  int cylinders = 0;
  bool correctCylinder = false;
  for (TopExp_Explorer faces(shape, TopAbs_FACE); faces.More(); faces.Next())
  {
    const BRepAdaptor_Surface surface(TopoDS::Face(faces.Current()));
    if (surface.GetType() == GeomAbs_Plane)
    {
      const gp_Pln plane = surface.Plane();
      bool located = false;
      for (int axis = 1; axis <= 3; ++axis)
        for (int end = 0; end <= 1; ++end)
          if (near(std::abs(plane.Axis().Direction().Coord(axis)), 1)
              && near(plane.Location().Coord(axis), end * Side))
          {
            ++planes[2 * (axis - 1) + end];
            located = true;
          }
      require(located, "a box supporting plane changed");
      continue;
    }
    if (surface.GetType() != GeomAbs_Cylinder)
      throw std::runtime_error("unexpected fillet surface type");
    ++cylinders;
    const gp_Cylinder cyl = surface.Cylinder();
    const double center = corner == 0 ? Radius : Side - Radius;
    const double low = surface.FirstVParameter(), high = surface.LastVParameter();
    const double z0 = surface.Value(surface.FirstUParameter(), low).Z();
    const double z1 = surface.Value(surface.FirstUParameter(), high).Z();
    correctCylinder = near(cyl.Location().X(), center) && near(cyl.Location().Y(), center)
                      && near(cyl.Radius(), Radius) && near(std::abs(cyl.Axis().Direction().Z()), 1)
                      && near(surface.LastUParameter() - surface.FirstUParameter(), Pi / 2)
                      && near(std::min(z0, z1), 0) && near(std::max(z0, z1), Side);
  }
  require(planes == std::array<int, 6>{1, 1, 1, 1, 1, 1} && cylinders == 1, "unexpected fillet faces");
  if (!correctCylinder)
    return "wrong_location";
  for (double z : {2.0, 10.0, 18.0})
    for (double x : {0.1, 0.5, Side - 0.5, Side - 0.1})
      for (double y : {0.1, 0.5, Side - 0.5, Side - 0.1})
      {
        const double u = std::abs(x - corner), v = std::abs(y - corner);
        const bool material = u >= Radius || v >= Radius || std::hypot(Radius - u, Radius - v) < Radius;
        require(insideAt(shape, gp_Pnt(x, y, z)) == material, "wrong material at a corner");
      }
  require(insideAt(shape, gp_Pnt(10, 10, 10)) && !insideAt(shape, gp_Pnt(-2, 10, 10)),
          "remote material changed");
  return "pass";
}
}

int main()
{
  try
  {
    const TopoDS_Shape original = BRepPrimAPI_MakeBox(Side, Side, Side).Shape();
    checkBox(original);
    const TopoDS_Shape correct = roundCopy(original, 0);
    const TopoDS_Shape wrong = roundCopy(original, Side);
    checkBox(original);
    require(verdict(correct, 0) == "pass", "target copied-box fillet failed");
    require(verdict(wrong, Side) == "pass" && verdict(wrong, 0) == "wrong_location",
            "equal-volume wrong-edge output was accepted");
    require(verdict(original, 0) == "no_fillet", "unmodified output was accepted");
    std::cout << "COPY mapped_edge=pass source_preserved=pass\n"
              << "FILLET target=pass witness_points=50\n"
              << "NEGATIVE wrong_edge=rejected unmodified=rejected\nTEST_DONE\n";
    return 0;
  }
  catch (const std::exception& error)
  {
    std::cerr << error.what() << '\n';
    return 1;
  }
}
