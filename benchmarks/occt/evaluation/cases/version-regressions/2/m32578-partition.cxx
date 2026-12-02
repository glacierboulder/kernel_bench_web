#include "case-evidence.hxx"
#include <BRepAdaptor_Curve.hxx>
#include <BRepAdaptor_Surface.hxx>
#include <BRepAlgoAPI_Splitter.hxx>
#include <BRepBuilderAPI_MakeEdge.hxx>
#include <BRepBuilderAPI_MakeFace.hxx>
#include <BRepBuilderAPI_MakeVertex.hxx>
#include <BRepBuilderAPI_MakeWire.hxx>
#include <BRepCheck_Analyzer.hxx>
#include <BRepGProp.hxx>
#include <GProp_GProps.hxx>
#include <TopoDS_Face.hxx>
#include <BRep_Tool.hxx>
#include <TopExp.hxx>
#include <TopTools_IndexedMapOfShape.hxx>
#include <TopTools_ListOfShape.hxx>
#include <TopoDS.hxx>
#include <TopoDS_Compound.hxx>
#include <TopoDS_Edge.hxx>
#include <TopoDS_Vertex.hxx>
#include <gp_Pln.hxx>
#include <algorithm>
#include <array>
#include <cmath>

namespace {
constexpr double eps = 1e-6;

TopoDS_Shape split()
{
    const gp_Pln plane(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1));
    TopTools_ListOfShape objects, tools;
    objects.Append(BRepBuilderAPI_MakeFace(plane, 0, 10, 0, 10).Face());
    tools.Append(BRepBuilderAPI_MakeEdge(gp_Pnt(-1, 4, 0), gp_Pnt(11, 4, 0)).Edge());
    BRepAlgoAPI_Splitter operation;
    operation.SetArguments(objects);
    operation.SetTools(tools);
    operation.SetFuzzyValue(0.01);
    operation.Build();
    if (!operation.IsDone() || operation.HasErrors()) throw std::runtime_error("Splitter failed");
    return operation.Shape();
}

TopoDS_Shape analytic(double cut, double z)
{
    const std::array<gp_Pnt, 6> points = {
        gp_Pnt(0, 0, z), gp_Pnt(10, 0, z), gp_Pnt(10, cut, z),
        gp_Pnt(0, cut, z), gp_Pnt(10, 10, z), gp_Pnt(0, 10, z)
    };
    std::array<TopoDS_Vertex, 6> vertices;
    for (std::size_t i = 0; i < points.size(); ++i)
        vertices[i] = BRepBuilderAPI_MakeVertex(points[i]).Vertex();
    const auto edge = [&](int a, int b) { return BRepBuilderAPI_MakeEdge(vertices[a], vertices[b]).Edge(); };
    const auto seam = edge(2, 3);
    BRepBuilderAPI_MakeWire lower;
    lower.Add(edge(0, 1)); lower.Add(edge(1, 2)); lower.Add(seam); lower.Add(edge(3, 0));
    // Use the same underlying edge for both faces, with opposite orientation.
    BRepBuilderAPI_MakeWire joined;
    joined.Add(TopoDS::Edge(seam.Reversed()));
    joined.Add(edge(2, 4)); joined.Add(edge(4, 5)); joined.Add(edge(5, 3));
    const gp_Pln plane(gp_Pnt(0, 0, z), gp_Dir(0, 0, 1));
    TopoDS_Compound result;
    BRep_Builder builder;
    builder.MakeCompound(result);
    builder.Add(result, BRepBuilderAPI_MakeFace(plane, lower.Wire()).Face());
    builder.Add(result, BRepBuilderAPI_MakeFace(plane, joined.Wire()).Face());
    return result;
}

bool sameEnds(const gp_Pnt& a, const gp_Pnt& b, const gp_Pnt& c, const gp_Pnt& d)
{
    return (a.Distance(c) <= eps && b.Distance(d) <= eps)
        || (a.Distance(d) <= eps && b.Distance(c) <= eps);
}

unsigned rectangle(const TopoDS_Face& face, double lo, double hi)
{
    const std::array<gp_Pnt, 4> corners = {
        gp_Pnt(0, lo, 0), gp_Pnt(10, lo, 0), gp_Pnt(10, hi, 0), gp_Pnt(0, hi, 0)
    };
    TopTools_IndexedMapOfShape edges;
    TopExp::MapShapes(face, TopAbs_EDGE, edges);
    if (edges.Extent() != 4) return 0;
    unsigned seen = 0;
    for (int i = 1; i <= edges.Extent(); ++i) {
        const auto edge = TopoDS::Edge(edges(i));
        const BRepAdaptor_Curve curve(edge);
        if (curve.GetType() != GeomAbs_Line) return 0;
        const auto a = curve.Value(curve.FirstParameter());
        const auto b = curve.Value(curve.LastParameter());
        TopoDS_Vertex first, last;
        TopExp::Vertices(edge, first, last);
        if (first.IsNull() || last.IsNull()
            || !sameEnds(a, b, BRep_Tool::Pnt(first), BRep_Tool::Pnt(last))) return 0;
        for (unsigned k = 0; k < corners.size(); ++k)
            if (sameEnds(a, b, corners[k], corners[(k + 1) % corners.size()])) seen |= 1U << k;
    }
    return seen;
}

std::string assess(const TopoDS_Shape& shape)
{
    if (!BRepCheck_Analyzer(shape).IsValid()) return "invalid";
    TopTools_IndexedMapOfShape faces, edges, vertices;
    TopExp::MapShapes(shape, TopAbs_FACE, faces);
    TopExp::MapShapes(shape, TopAbs_EDGE, edges);
    TopExp::MapShapes(shape, TopAbs_VERTEX, vertices);
    std::cout << "topology faces=" << faces.Extent() << " edges=" << edges.Extent() << " vertices=" << vertices.Extent() << '\n';
    if (faces.Extent() != 2 || edges.Extent() != 7 || vertices.Extent() != 6) return "wrong_topology";
    GProp_GProps whole;
    BRepGProp::SurfaceProperties(shape, whole);
    std::cout << "total_area=" << whole.Mass() << '\n';
    unsigned regions = 0;
    for (int i = 1; i <= faces.Extent(); ++i) {
        const auto face = TopoDS::Face(faces(i));
        const BRepAdaptor_Surface surface(face);
        if (surface.GetType() != GeomAbs_Plane) return "wrong_plane";
        GProp_GProps part;
        BRepGProp::SurfaceProperties(face, part);
        std::cout << "face " << i << " area=" << part.Mass() << '\n';
        const auto plane = surface.Plane();
        if (!(plane.Distance(gp_Pnt(0, 0, 0)) <= eps
            && std::abs(plane.Axis().Direction().Z()) >= 1 - eps)) return "wrong_plane";
        const auto lower = rectangle(face, 0, 4);
        const auto upper = rectangle(face, 4, 10);
        std::cout << "face " << i << " lower_boundary_mask=" << lower << " upper_boundary_mask=" << upper << '\n';
        const unsigned region = lower == 15 ? 1 : (upper == 15 ? 2 : 0);
        if (!region || (regions & region)) return "wrong_partition_position";
        regions |= region;
    }
    return regions == 3 ? "pass" : "wrong_partition_position";
}
} // namespace

int main()
{
    try {
        const auto live = preserve("M32578", "native", split(), assess);
        const auto healthy = preserve("M32578", "healthy", analytic(4, 0), assess);
        const auto wrong = preserve("M32578", "wrong-cut", analytic(6, 0), assess);
        const auto shifted = preserve("M32578", "shifted", analytic(4, 0.125), assess);
        if (live != "pass" || healthy != "pass" || wrong != "wrong_partition_position"
            || shifted != "wrong_plane") return 1;
        std::cout << "TEST_DONE\n";
        return 0;
    } catch (const Standard_Failure& error) {
        std::cerr << error.GetMessageString() << '\n';
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
    }
    return 2;
}
