#include "../2/case-evidence.hxx"
#include "straight-section.hxx"

#include <BRepAdaptor_Surface.hxx>
#include <BRepBuilderAPI_MakeFace.hxx>
#include <TopoDS_Compound.hxx>
#include <TopoDS_Face.hxx>
#include <gp_Ax3.hxx>
#include <gp_Cylinder.hxx>

namespace {
using straight_section::Span;

TopoDS_Face cylinder(double x, double low, double high)
{
    const gp_Ax3 axis(gp_Pnt(x, 0, 0), gp_Dir(0, 0, 1), gp_Dir(0, 1, 0));
    return BRepBuilderAPI_MakeFace(gp_Cylinder(axis, 2), 0, 2 * std::acos(-1.0), low, high).Face();
}

void describe(const char* name, const TopoDS_Face& face)
{
    const BRepAdaptor_Surface surface(face);
    if (surface.GetType() != GeomAbs_Cylinder) throw std::runtime_error("input is not cylindrical");
    const auto cylinder = surface.Cylinder();
    const auto origin = cylinder.Location();
    const auto direction = cylinder.Axis().Direction();
    double u0, u1, v0, v1;
    BRepTools::UVBounds(face, u0, u1, v0, v1);
    std::cout << "cylinder " << name << " origin=" << origin.X() << ',' << origin.Y() << ',' << origin.Z()
              << " axis=" << direction.X() << ',' << direction.Y() << ',' << direction.Z()
              << " radius=" << cylinder.Radius() << " uv=" << u0 << ',' << u1 << ',' << v0 << ',' << v1
              << " tolerance=" << BRep_Tool::Tolerance(face) << '\n';
}

TopoDS_Shape segments(const std::vector<Span>& spans)
{
    BRep_Builder builder;
    TopoDS_Compound shape;
    builder.MakeCompound(shape);
    for (const auto& span : spans) {
        builder.Add(shape, BRepBuilderAPI_MakeEdge(span.begin, span.end).Edge());
    }
    return shape;
}
} // namespace

int main()
{
    try {
        const double y = std::sqrt(3.0);
        const std::vector<Span> original{{gp_Pnt(1, -y, 1), gp_Pnt(1, -y, 4)},
                                         {gp_Pnt(1, y, 1), gp_Pnt(1, y, 4)}};
        const auto first = cylinder(0, 0, 4);
        const auto separated = cylinder(2, 7, 10);
        const auto intersecting = cylinder(2, 1, 6);
        std::cout << std::setprecision(17);
        describe("first", first);
        describe("separated", separated);
        describe("intersecting", intersecting);
        const auto expectEmpty = [](const TopoDS_Shape& shape) { return straight_section::assess(shape, {}); };
        const auto expectBranches = [&](const TopoDS_Shape& shape) { return straight_section::assess(shape, original); };
        const auto separatedCheck = preserve("M23178", "native-separated",
                                            straight_section::section(first, separated), expectEmpty);
        const auto crossingCheck = preserve("M23178", "native-intersecting",
                                           straight_section::section(first, intersecting), expectBranches);
        const auto healthCheck = preserve("M23178", "analytic-intersecting", segments(original), expectBranches);
        const auto ghostCheck = preserve("M23178", "false-intersection", segments({{gp_Pnt(1, -y, 4), gp_Pnt(1, -y, 7)}}), expectEmpty);
        const auto missingCheck = preserve("M23178", "missing-branch", segments({original[0]}), expectBranches);
        const auto shortCheck = preserve("M23178", "truncated", segments({original[0], {original[1].begin,
                                          gp_Pnt(1, y, 3.75)}}), expectBranches);
        if (separatedCheck != "pass" || crossingCheck != "pass" || healthCheck != "pass"
            || ghostCheck != "unexpected_intersection" || missingCheck != "incomplete_coverage"
            || shortCheck != "incomplete_coverage") return 1;
        std::cout << "TEST_DONE\n";
        return 0;
    } catch (const Standard_Failure& error) {
        std::cerr << error.GetMessageString() << '\n';
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
    }
    return 2;
}
