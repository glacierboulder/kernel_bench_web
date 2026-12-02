#include <BRepAdaptor_Curve.hxx>
#include <BRepAdaptor_Surface.hxx>
#include <BRepAlgoAPI_Section.hxx>
#include <BRepBuilderAPI_MakeEdge.hxx>
#include <BRepBuilderAPI_MakeFace.hxx>
#include <BRepBuilderAPI_MakeVertex.hxx>
#include <BRepCheck_Analyzer.hxx>
#include <BRepGProp.hxx>
#include <BRepTools.hxx>
#include <BRep_Builder.hxx>
#include <BRep_Tool.hxx>
#include <GProp_GProps.hxx>
#include <Standard_Failure.hxx>
#include <TopExp.hxx>
#include <TopTools_IndexedMapOfShape.hxx>
#include <TopoDS.hxx>
#include <TopoDS_Compound.hxx>
#include <TopoDS_Edge.hxx>
#include <TopoDS_Face.hxx>
#include <TopoDS_Vertex.hxx>
#include <gp_Ax3.hxx>
#include <gp_Pln.hxx>

#include <algorithm>
#include <cmath>
#include <filesystem>
#include <iomanip>
#include <iostream>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

namespace {
constexpr double epsilon = 1e-7;
const gp_Dir xDirection(1, 0, 0);
const gp_Ax3 xyFrame(gp_Pnt(0, 0, 1), gp_Dir(0, 0, 1), xDirection);
const gp_Ax3 xzFrame(gp_Pnt(0, -1, 0), gp_Dir(0, -1, 0), xDirection);

bool same(double observed, double expected)
{
    return std::abs(observed-expected) <= epsilon;
}

bool expectedPlane(const char* name, const TopoDS_Face& face, const gp_Ax3& reference,
                   double u0, double u1, double v0, double v1)
{
    const BRepAdaptor_Surface surface(face);
    if (surface.GetType() != GeomAbs_Plane || !BRepCheck_Analyzer(face).IsValid()) return false;
    const auto plane = surface.Plane();
    const auto axes = plane.Position();
    const auto p = axes.Location();
    std::cout << "input " << name << " origin=" << p.X() << ',' << p.Y() << ',' << p.Z()
              << " uv=" << surface.FirstUParameter() << ',' << surface.LastUParameter()
              << ',' << surface.FirstVParameter() << ',' << surface.LastVParameter() << '\n';
    return p.Distance(reference.Location()) <= epsilon
        && axes.XDirection().IsEqual(reference.XDirection(), epsilon)
        && axes.YDirection().IsEqual(reference.YDirection(), epsilon)
        && same(surface.FirstUParameter(), u0) && same(surface.LastUParameter(), u1)
        && same(surface.FirstVParameter(), v0) && same(surface.LastVParameter(), v1);
}

TopoDS_Vertex vertex(double x, double y = -1)
{
    return BRepBuilderAPI_MakeVertex(gp_Pnt(x, y, 1)).Vertex();
}

TopoDS_Shape compound(const std::vector<std::pair<TopoDS_Vertex, TopoDS_Vertex>>& pairs)
{
    BRep_Builder builder;
    TopoDS_Compound result;
    builder.MakeCompound(result);
    for (const auto& pair : pairs) {
        builder.Add(result, BRepBuilderAPI_MakeEdge(pair.first, pair.second).Edge());
    }
    return result;
}

struct Piece {
    double low;
    double high;
    TopoDS_Vertex first;
    TopoDS_Vertex last;
};

std::string assess(const TopoDS_Shape& shape)
{
    TopTools_IndexedMapOfShape edges, vertices, faces;
    TopExp::MapShapes(shape, TopAbs_EDGE, edges);
    TopExp::MapShapes(shape, TopAbs_VERTEX, vertices);
    TopExp::MapShapes(shape, TopAbs_FACE, faces);
    GProp_GProps length;
    BRepGProp::LinearProperties(shape, length);
    std::cout << "section faces=" << faces.Extent() << " edges=" << edges.Extent()
              << " vertices=" << vertices.Extent() << " length=" << length.Mass() << '\n';
    if (faces.Extent() != 0 || !BRepCheck_Analyzer(shape).IsValid()) return "invalid_section";

    std::vector<Piece> pieces;
    bool wrongSupport = false, wrongEndpoints = false;
    for (int i = 1; i <= edges.Extent(); ++i) {
        const auto edge = TopoDS::Edge(edges(i).Oriented(TopAbs_FORWARD));
        const BRepAdaptor_Curve curve(edge);
        if (curve.GetType() != GeomAbs_Line) return "wrong_support";
        const auto a = curve.Value(curve.FirstParameter()), b = curve.Value(curve.LastParameter());
        std::cout << "edge " << a.X() << ',' << a.Y() << ',' << a.Z()
                  << ' ' << b.X() << ',' << b.Y() << ',' << b.Z() << '\n';
        wrongSupport |= std::hypot(a.Y()+1, a.Z()-1) > epsilon
            || std::hypot(b.Y()+1, b.Z()-1) > epsilon || same(a.X(), b.X());
        TopoDS_Vertex u, v;
        TopExp::Vertices(edge, u, v);
        if (u.IsNull() || v.IsNull() || BRep_Tool::Pnt(u).Distance(a) > epsilon
            || BRep_Tool::Pnt(v).Distance(b) > epsilon) {
            wrongEndpoints = true;
            continue;
        }
        if (a.X() < b.X()) pieces.push_back({a.X(), b.X(), u, v});
        else pieces.push_back({b.X(), a.X(), v, u});
    }
    if (wrongSupport) return "wrong_support";
    if (wrongEndpoints) return "wrong_endpoints";
    if (std::any_of(pieces.begin(), pieces.end(), [](const Piece& p) {
        return p.low < -epsilon || p.high > 4+epsilon;
    })) return "outside_trim";
    std::sort(pieces.begin(), pieces.end(), [](const Piece& a, const Piece& b) { return a.low < b.low; });
    double end = 0;
    TopoDS_Vertex previous;
    for (const auto& piece : pieces) {
        if (piece.low > end+epsilon) return "incomplete_coverage";
        if (piece.low < end-epsilon) return "overlapping_coverage";
        if (!previous.IsNull() && !previous.IsSame(piece.first)) return "disconnected";
        end = piece.high;
        previous = piece.last;
    }
    if (!same(end, 4)) return "incomplete_coverage";
    if (vertices.Extent() != static_cast<int>(pieces.size()+1)) return "disconnected";
    return "pass";
}

std::string preserve(const char* role, const TopoDS_Shape& shape)
{
    const auto path = std::string("/workspace/output/M28492-") + role + ".brep";
    BRep_Builder builder;
    TopoDS_Shape copy;
    if (shape.IsNull() || !BRepTools::Write(shape, path.c_str())
        || !BRepTools::Read(copy, path.c_str(), builder) || copy.IsNull()) {
        throw std::runtime_error("synthetic BREP round trip failed");
    }
    std::cout << "role " << role << '\n';
    const auto verdict = assess(copy);
    std::cout << "verdict " << role << ' ' << verdict << '\n';
    return verdict;
}
} // namespace

int main()
{
    try {
        std::filesystem::create_directories("/workspace/output");
        std::cout << std::setprecision(17);
        const auto xy = BRepBuilderAPI_MakeFace(gp_Pln(xyFrame), -1, 5, -3, 2).Face();
        const auto xz = BRepBuilderAPI_MakeFace(gp_Pln(xzFrame), 0, 4, -2, 3).Face();
        if (!expectedPlane("xy", xy, xyFrame, -1, 5, -3, 2) || !expectedPlane("xz", xz, xzFrame, 0, 4, -2, 3)) {
            throw std::runtime_error("synthetic planar operands do not match the analytic reference");
        }
        BRepAlgoAPI_Section section(xy, xz, Standard_False);
        section.Approximation(Standard_False);
        section.Build();
        if (!section.IsDone()) throw std::runtime_error("ordinary plane Section failed");
        const auto l = vertex(0), m = vertex(1.75), r = vertex(4);
        const auto native = preserve("native", section.Shape());
        const auto complete = preserve("complete", compound({{l,r}}));
        const auto divided = preserve("valid-subdivision", compound({{r,m},{l,m}}));
        const auto extra = preserve("extra-beyond-end", compound({{l,r},{r,vertex(4.25)}}));
        const auto shifted = preserve("offset-support", compound({{vertex(0,-.75),vertex(4,-.75)}}));
        const auto duplicate = preserve("duplicate-coverage", compound({{l,r},{vertex(0),vertex(4)}}));
        if (native != "pass" || complete != "pass" || divided != "pass" || extra != "outside_trim"
            || shifted != "wrong_support" || duplicate != "overlapping_coverage") return 1;
        std::cout << "TEST_DONE\n";
        return 0;
    } catch (const Standard_Failure& error) {
        std::cerr << error.GetMessageString() << '\n';
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
    }
    return 2;
}
