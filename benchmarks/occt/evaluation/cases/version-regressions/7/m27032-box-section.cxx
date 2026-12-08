#include "../2/case-evidence.hxx"
#include "straight-section.hxx"

#include <BRepBuilderAPI_MakeVertex.hxx>
#include <BRepPrimAPI_MakeBox.hxx>
#include <TopoDS_Compound.hxx>

#include <array>
#include <limits>

namespace {
const std::array<gp_Pnt, 4> corners{gp_Pnt(4, -1, -2), gp_Pnt(4, 2, -2), gp_Pnt(4, 2, 1), gp_Pnt(4, -1, 1)};

enum class Control { Complete, Subdivided, Shifted, InteriorGap, MissingEnd, Unjoined };

TopoDS_Vertex vertex(double x, double y, double z)
{
    return BRepBuilderAPI_MakeVertex(gp_Pnt(x, y, z)).Vertex();
}

void describe(const char* name, const TopoDS_Shape& box)
{
    TopTools_IndexedMapOfShape vertices;
    TopExp::MapShapes(box, TopAbs_VERTEX, vertices);
    const double inf = std::numeric_limits<double>::infinity();
    std::array<double, 3> low{inf, inf, inf}, high{-inf, -inf, -inf};
    for (int i = 1; i <= vertices.Extent(); ++i) {
        const auto p = BRep_Tool::Pnt(TopoDS::Vertex(vertices(i)));
        for (int j = 0; j < 3; ++j) {
            low[j] = std::min(low[j], p.Coord(j + 1));
            high[j] = std::max(high[j], p.Coord(j + 1));
        }
    }
    std::cout << "box " << name << " vertices=" << vertices.Extent()
              << " low=" << low[0] << ',' << low[1] << ',' << low[2]
              << " high=" << high[0] << ',' << high[1] << ',' << high[2] << '\n';
}

TopoDS_Shape rectangle(Control control)
{
    BRep_Builder builder;
    TopoDS_Compound shape;
    builder.MakeCompound(shape);
    const double x = control == Control::Shifted ? 4.25 : 4;
    std::array<TopoDS_Vertex, 4> points;
    for (std::size_t i = 0; i < corners.size(); ++i) {
        points[i] = vertex(x, corners[i].Y(), corners[i].Z());
    }
    const auto add = [&](const TopoDS_Vertex& a, const TopoDS_Vertex& b) {
        builder.Add(shape, BRepBuilderAPI_MakeEdge(a, b).Edge());
    };
    if (control == Control::Subdivided || control == Control::Unjoined) {
        const auto midpoint = vertex(x, 0.5, -2);
        add(points[0], midpoint);
        add(control == Control::Unjoined ? vertex(x, 0.5, -2) : midpoint, points[1]);
    } else if (control == Control::InteriorGap) {
        add(points[0], vertex(x, 0, -2));
        add(vertex(x, 1, -2), points[1]);
    } else {
        add(points[0], control == Control::MissingEnd ? vertex(x, 1.75, -2) : points[1]);
    }
    for (std::size_t i = 1; i < points.size(); ++i) {
        add(points[i], points[(i + 1) % points.size()]);
    }
    return shape;
}
} // namespace

int main()
{
    try {
        const auto a = BRepPrimAPI_MakeBox(gp_Pnt(0, -3, -3), gp_Pnt(4, 3, 3)).Shape();
        const auto b = BRepPrimAPI_MakeBox(gp_Pnt(2, -1, -2), gp_Pnt(6, 2, 1)).Shape();
        std::cout << std::setprecision(17);
        describe("first", a);
        describe("second", b);
        std::vector<straight_section::Span> expected;
        for (std::size_t i = 0; i < corners.size(); ++i) {
            expected.push_back({corners[i], corners[(i + 1) % corners.size()]});
        }
        const auto assess = [&](const TopoDS_Shape& shape) { return straight_section::assess(shape, expected); };
        const auto live = preserve("M27032", "native", straight_section::section(a, b), assess);
        const auto healthy = preserve("M27032", "analytic", rectangle(Control::Complete), assess);
        const auto split = preserve("M27032", "subdivided", rectangle(Control::Subdivided), assess);
        const auto shifted = preserve("M27032", "shifted", rectangle(Control::Shifted), assess);
        const auto gap = preserve("M27032", "interior-gap", rectangle(Control::InteriorGap), assess);
        const auto missing = preserve("M27032", "missing-end", rectangle(Control::MissingEnd), assess);
        const auto unjoined = preserve("M27032", "unjoined", rectangle(Control::Unjoined), assess);
        if (live != "pass" || healthy != "pass" || split != "pass" || shifted != "wrong_support"
            || gap != "incomplete_coverage" || missing != "incomplete_coverage" || unjoined != "disconnected") return 1;
        std::cout << "TEST_DONE\n";
        return 0;
    } catch (const Standard_Failure& error) {
        std::cerr << error.GetMessageString() << '\n';
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
    }
    return 2;
}
