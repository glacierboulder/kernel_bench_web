#include <BRepAdaptor_Curve.hxx>
#include <BRepAlgoAPI_Common.hxx>
#include <BRepBuilderAPI_MakeEdge.hxx>
#include <BRepBuilderAPI_MakeVertex.hxx>
#include <BRepCheck_Analyzer.hxx>
#include <BRepGProp.hxx>
#include <BRep_Builder.hxx>
#include <BRep_Tool.hxx>
#include <GProp_GProps.hxx>
#include <TopExp_Explorer.hxx>
#include <TopoDS.hxx>
#include <TopoDS_Compound.hxx>
#include <TopoDS_Edge.hxx>
#include <TopoDS_Vertex.hxx>
#include <gp_Circ.hxx>
#include <gp_Elips.hxx>

#include <iostream>
#include <cmath>
#include <stdexcept>

namespace
{
constexpr double Radius = 4.0;
constexpr double Gap = 10.0;
constexpr double Tolerance = 1e-7;

void require(bool condition, const char* message)
{
  if (!condition)
    throw std::runtime_error(message);
}

TopoDS_Shape common(const TopoDS_Shape& first, const TopoDS_Shape& second)
{
  BRepAlgoAPI_Common operation(first, second);
  require(operation.IsDone() && !operation.HasErrors() && !operation.Shape().IsNull(),
          "Common did not return a result");
  return operation.Shape();
}

bool emptyCommon(const TopoDS_Shape& shape)
{
  return !shape.IsNull() && shape.ShapeType() == TopAbs_COMPOUND
         && !TopExp_Explorer(shape, TopAbs_VERTEX).More()
         && !TopExp_Explorer(shape, TopAbs_EDGE).More()
         && !TopExp_Explorer(shape, TopAbs_FACE).More()
         && !TopExp_Explorer(shape, TopAbs_SOLID).More();
}

void checkOverlap(const TopoDS_Shape& shape, const gp_Circ& carrier)
{
  TopExp_Explorer edges(shape, TopAbs_EDGE);
  require(edges.More() && BRepCheck_Analyzer(shape).IsValid(), "overlap output has no valid edge");
  const BRepAdaptor_Curve curve(TopoDS::Edge(edges.Current()));
  require(curve.GetType() == GeomAbs_Circle
          && curve.Circle().Location().Distance(carrier.Location()) <= Tolerance
          && std::abs(curve.Circle().Radius() - Radius) <= Tolerance
          && std::abs(std::abs(curve.Circle().Axis().Direction().X()) - 1) <= Tolerance,
          "incorrect overlap support");
  GProp_GProps measure;
  BRepGProp::LinearProperties(edges.Current(), measure);
  require(std::abs(measure.Mass() - Radius * 0.4) <= Tolerance, "incorrect overlap length");
  const gp_Pnt left = carrier.Location().Translated(
      gp_Vec(0, Radius * std::cos(0.6), Radius * std::sin(0.6)));
  const gp_Pnt right = carrier.Location().Translated(
      gp_Vec(0, Radius * std::cos(1.0), Radius * std::sin(1.0)));
  bool foundLeft = false, foundRight = false;
  for (TopExp_Explorer vertices(edges.Current(), TopAbs_VERTEX); vertices.More(); vertices.Next())
  {
    const gp_Pnt point = BRep_Tool::Pnt(TopoDS::Vertex(vertices.Current()));
    foundLeft |= point.Distance(left) <= Tolerance;
    foundRight |= point.Distance(right) <= Tolerance;
  }
  edges.Next();
  int vertexCount = 0;
  for (TopExp_Explorer vertices(shape, TopAbs_VERTEX); vertices.More(); vertices.Next())
    ++vertexCount;
  require(foundLeft && foundRight && !edges.More() && vertexCount == 2
          && !TopExp_Explorer(shape, TopAbs_FACE).More(), "overlap endpoints or component count differ");
}
}

int main()
{
  try
  {
    const gp_Ax2 nearPlane(gp_Pnt(2, 0, 0), gp_Dir(1, 0, 0), gp_Dir(0, 1, 0));
    const gp_Ax2 farPlane(gp_Pnt(2 + Gap, 0, 0), gp_Dir(1, 0, 0), gp_Dir(0, 1, 0));
    const gp_Circ circle(nearPlane, Radius);
    const gp_Elips ellipse(farPlane, 5, 3);
    const TopoDS_Edge first = BRepBuilderAPI_MakeEdge(circle, 0.2, 1.0);
    const TopoDS_Edge second = BRepBuilderAPI_MakeEdge(ellipse, 0.5, 1.2);
    const TopoDS_Edge overlapping = BRepBuilderAPI_MakeEdge(circle, 0.6, 1.3);
    require(BRepCheck_Analyzer(first).IsValid() && BRepCheck_Analyzer(second).IsValid()
            && BRepCheck_Analyzer(overlapping).IsValid(), "invalid synthetic conic");
    require(emptyCommon(common(first, second)) && emptyCommon(common(second, first)),
            "separated inputs produced geometry");
    std::cout << "DISJOINT both_orders=empty analytic_plane_gap=" << Gap << '\n';
    checkOverlap(common(first, overlapping), circle);
    std::cout << "OVERLAP endpoints=pass length=1.6\n";

    BRep_Builder builder;
    TopoDS_Compound extraEdge, extraVertex;
    builder.MakeCompound(extraEdge);
    builder.MakeCompound(extraVertex);
    builder.Add(extraEdge, first);
    builder.Add(extraVertex, BRepBuilderAPI_MakeVertex(gp_Pnt(2, 0, 0)).Vertex());
    require(BRepCheck_Analyzer(extraEdge).IsValid() && BRepCheck_Analyzer(extraVertex).IsValid()
            && !emptyCommon(extraEdge) && !emptyCommon(extraVertex), "false geometry was accepted");
    std::cout << "NEGATIVE extra_edge=rejected extra_vertex=rejected\nTEST_DONE\n";
    return 0;
  }
  catch (const std::exception& error)
  {
    std::cerr << error.what() << '\n';
    return 1;
  }
}
