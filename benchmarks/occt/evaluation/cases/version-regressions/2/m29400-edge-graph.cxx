#include "case-evidence.hxx"
#include <BOPAlgo_Builder.hxx>
#include <BRepAdaptor_Curve.hxx>
#include <BRepBuilderAPI_MakeEdge.hxx>
#include <BRepBuilderAPI_MakeVertex.hxx>
#include <BRepCheck_Analyzer.hxx>
#include <BRep_Tool.hxx>
#include <TopExp.hxx>
#include <TopTools_IndexedMapOfShape.hxx>
#include <TopoDS.hxx>
#include <TopoDS_Compound.hxx>
#include <TopoDS_Edge.hxx>
#include <TopoDS_Vertex.hxx>
#include <algorithm>
#include <array>
#include <cmath>
#include <vector>

namespace {
constexpr double eps = 1e-7;
const gp_Pnt origin(0, 0, 0);
const std::array<gp_Pnt, 4> tips = {
    gp_Pnt(-1, 0, 0), gp_Pnt(1, 0, 0), gp_Pnt(0, -1, 0), gp_Pnt(0, 1, 0)
};

TopoDS_Shape generalFuse()
{
    BOPAlgo_Builder operation;
    operation.AddArgument(BRepBuilderAPI_MakeEdge(tips[0], tips[1]).Edge());
    operation.AddArgument(BRepBuilderAPI_MakeEdge(tips[2], tips[3]).Edge());
    operation.Perform();
    if (operation.HasErrors()) throw std::runtime_error("General Fuse failed");
    return operation.Shape();
}

enum class Fixture { Healthy, Unsplit, DuplicateCentre, ExtraVertex, Overlap };

TopoDS_Shape analytic(Fixture fixture)
{
    TopoDS_Compound shape;
    BRep_Builder builder;
    builder.MakeCompound(shape);
    const auto vertex = [](const gp_Pnt& p) { return BRepBuilderAPI_MakeVertex(p).Vertex(); };
    const auto add = [&](const TopoDS_Vertex& a, const TopoDS_Vertex& b) {
        builder.Add(shape, BRepBuilderAPI_MakeEdge(a, b).Edge());
    };
    if (fixture == Fixture::Unsplit) {
        add(vertex(tips[0]), vertex(tips[1]));
        add(vertex(tips[2]), vertex(tips[3]));
        return shape;
    }
    const auto centre = vertex(origin);
    const auto other = fixture == Fixture::DuplicateCentre ? vertex(origin) : centre;
    add(vertex(tips[0]), centre);
    if (fixture == Fixture::ExtraVertex) {
        const auto redundant = vertex(gp_Pnt(0.5, 0, 0));
        add(centre, redundant);
        add(redundant, vertex(tips[1]));
    } else {
        add(centre, vertex(tips[1]));
    }
    add(vertex(tips[2]), other);
    add(other, vertex(tips[3]));
    if (fixture == Fixture::Overlap) {
        add(vertex(gp_Pnt(0.25, 0, 0)), vertex(gp_Pnt(0.75, 0, 0)));
    }
    return shape;
}

struct Segment {
    unsigned axis;
    double lo, hi;
    TopoDS_Vertex low, high;
    bool covers(double t) const { return lo <= t + eps && hi >= t - eps; }
    TopoDS_Vertex endpoint(double t) const
    {
        if (std::abs(lo - t) <= eps) return low;
        if (std::abs(hi - t) <= eps) return high;
        return {};
    }
};

std::string intersection(const Segment& a, const Segment& b)
{
    double point = 0;
    if (a.axis == b.axis) {
        point = std::max(a.lo, b.lo);
        const double limit = std::min(a.hi, b.hi);
        if (point > limit + eps) return {};
        if (point < limit - eps) return "overlapping_segments";
    } else if (!a.covers(0) || !b.covers(0)) {
        return {};
    }
    // Perpendicular analytic axes intersect only at t=0.
    // Collinear intervals meet at the overlap endpoint computed above.
    const auto va = a.endpoint(point), vb = b.endpoint(point);
    if (va.IsNull() || vb.IsNull()) return "interior_crossing";
    return va.IsSame(vb) ? "" : "unshared_intersection";
}

std::string assess(const TopoDS_Shape& shape)
{
    if (!BRepCheck_Analyzer(shape).IsValid()) return "invalid";
    TopTools_IndexedMapOfShape edges, vertices, faces;
    TopExp::MapShapes(shape, TopAbs_EDGE, edges);
    TopExp::MapShapes(shape, TopAbs_VERTEX, vertices);
    TopExp::MapShapes(shape, TopAbs_FACE, faces);
    if (faces.Extent() != 0) return "wrong_topology";
    std::vector<Segment> segments;
    double total = 0;
    for (int i = 1; i <= edges.Extent(); ++i) {
        const auto edge = TopoDS::Edge(edges(i));
        const BRepAdaptor_Curve curve(edge);
        if (curve.GetType() != GeomAbs_Line) return "wrong_support";
        const auto a = curve.Value(curve.FirstParameter()), b = curve.Value(curve.LastParameter());
        if (std::abs(a.Z()) > eps || std::abs(b.Z()) > eps) return "wrong_support";
        const bool onX = std::max(std::abs(a.Y()), std::abs(b.Y())) <= eps;
        const bool onY = std::max(std::abs(a.X()), std::abs(b.X())) <= eps;
        if (onX == onY) return "wrong_support";
        TopoDS_Vertex first, last;
        TopExp::Vertices(TopoDS::Edge(edge.Oriented(TopAbs_FORWARD)), first, last);
        if (first.IsNull() || last.IsNull() || BRep_Tool::Pnt(first).Distance(a) > eps
            || BRep_Tool::Pnt(last).Distance(b) > eps) return "wrong_endpoints";
        double lo = onX ? a.X() : a.Y(), hi = onX ? b.X() : b.Y();
        if (lo > hi) {
            std::swap(lo, hi);
            std::swap(first, last);
        }
        if (!(lo >= -1 - eps && hi <= 1 + eps && hi - lo > eps)) return "wrong_interval";
        segments.push_back({onX ? 0U : 1U, lo, hi, first, last});
        total += hi - lo;
        std::cout << "edge " << i << " axis=" << (onX ? 'X' : 'Y') << " interval=" << lo << ',' << hi << '\n';
    }
    std::cout << "geometry edges=" << edges.Extent() << " vertices=" << vertices.Extent()
              << " length=" << total << '\n';
    for (std::size_t i = 0; i < segments.size(); ++i) {
        for (std::size_t j = i + 1; j < segments.size(); ++j) {
            const auto hit = intersection(segments[i], segments[j]);
            if (!hit.empty()) {
                std::cout << "unexpected_contact edges=" << i + 1 << ',' << j + 1 << " reason=" << hit << '\n';
                return hit;
            }
        }
    }
    unsigned seen = 0;
    for (int i = 1; i <= vertices.Extent(); ++i) {
        const auto point = BRep_Tool::Pnt(TopoDS::Vertex(vertices(i)));
        unsigned label = point.Distance(origin) <= eps ? 16 : 0;
        for (unsigned t = 0; t < tips.size(); ++t) {
            if (point.Distance(tips[t]) <= eps) label = 1U << t;
        }
        if (!label || (seen & label)) return "unexpected_vertex";
        seen |= label;
    }
    if (seen != 31 || segments.size() != 4) return "incomplete_cross";
    unsigned covered = 0;
    for (const auto& line : segments) {
        if (std::abs(line.lo + 1) <= eps && std::abs(line.hi) <= eps)
            covered |= 1U << (2 * line.axis);
        else if (std::abs(line.lo) <= eps && std::abs(line.hi - 1) <= eps)
            covered |= 1U << (2 * line.axis + 1);
        else
            return "incomplete_cross";
    }
    return covered == 15 ? "pass" : "incomplete_cross";
}
} // namespace

int main()
{
    try {
        const auto live = preserve("M29400", "native", generalFuse(), assess);
        const auto healthy = preserve("M29400", "healthy", analytic(Fixture::Healthy), assess);
        const auto unsplit = preserve("M29400", "unsplit", analytic(Fixture::Unsplit), assess);
        const auto duplicate = preserve("M29400", "duplicate-centre", analytic(Fixture::DuplicateCentre), assess);
        const auto extra = preserve("M29400", "extra-vertex", analytic(Fixture::ExtraVertex), assess);
        const auto overlap = preserve("M29400", "overlap", analytic(Fixture::Overlap), assess);
        if (live != "pass" || healthy != "pass" || unsplit != "interior_crossing" ||
            duplicate != "unshared_intersection" || extra != "unexpected_vertex" ||
            overlap != "overlapping_segments") return 1;
        std::cout << "TEST_DONE\n";
        return 0;
    } catch (const Standard_Failure& error) {
        std::cerr << error.GetMessageString() << '\n';
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
    }
    return 2;
}
