// Regression controls for a coplanar Common edge and separated General Fuse edges.
#include <BOPAlgo_Builder.hxx>
#include <BRepAdaptor_Curve.hxx>
#include <BRepAlgoAPI_Common.hxx>
#include <BRepBuilderAPI_MakeEdge.hxx>
#include <BRepBuilderAPI_MakeFace.hxx>
#include <BRepBuilderAPI_MakeVertex.hxx>
#include <BRepCheck_Analyzer.hxx>
#include <BRepTools.hxx>
#include <BRep_Tool.hxx>
#include <BRep_Builder.hxx>
#include <Geom_BSplineCurve.hxx>
#include <Geom_BezierCurve.hxx>
#include <Standard_Failure.hxx>
#include <TColgp_Array1OfPnt.hxx>
#include <TopExp.hxx>
#include <TopTools_IndexedMapOfShape.hxx>
#include <TopoDS.hxx>
#include <TopoDS_Compound.hxx>
#include <TopoDS_Edge.hxx>
#include <TopoDS_Vertex.hxx>
#include <gp_Pln.hxx>
#include <algorithm>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <stdexcept>
#include <string>

namespace {
constexpr double tolerance = 1.0e-6;

TopoDS_Edge segment(bool common, double transverse, double end) {
    if (common) return BRepBuilderAPI_MakeEdge(gp_Pnt(0, transverse, 0), gp_Pnt(end, transverse, 0));
    return BRepBuilderAPI_MakeEdge(gp_Pnt(0, transverse, 0), gp_Pnt(0, transverse, end));
}

TopoDS_Vertex witness(double z) {
    auto vertex = BRepBuilderAPI_MakeVertex(gp_Pnt(0, 1, z)).Vertex();
    BRep_Builder().UpdateVertex(vertex, 0.25);
    return vertex;
}

TopoDS_Shape commonControl() {
    // The original control has 25 uniformly spaced poles and h = 0:
    // B(t) = (24t, 0, 0), by the first moment of the Bernstein basis.
    TColgp_Array1OfPnt poles(1, 25);
    for (int i = 1; i <= poles.Length(); ++i) poles(i) = gp_Pnt(i - 1, 0, 0);
    const Handle(Geom_BezierCurve) curve = new Geom_BezierCurve(poles);
    const auto edge = BRepBuilderAPI_MakeEdge(curve).Edge();
    const auto plane = gp_Pln(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1));
    const auto face = BRepBuilderAPI_MakeFace(plane, -5, 30, -5, 5).Face();
    BRepAlgoAPI_Common op(edge, face);
    if (!op.IsDone() || op.HasErrors()) throw std::runtime_error("Common failed to build");
    return op.Shape();
}

TopoDS_Shape generalFuseControl() {
    // Both lines are 1 unit from the witnesses and 2 units from each other.
    // They remain separate for the registered 0.25 vertex tolerance.
    BOPAlgo_Builder op;
    op.AddArgument(segment(false, 0, 10));
    op.AddArgument(segment(false, 2, 10));
    op.AddArgument(witness(0));
    op.AddArgument(witness(10));
    op.Perform();
    if (op.HasErrors()) throw std::runtime_error("General Fuse failed to build");
    return op.Shape();
}

TopoDS_Shape alternative(bool common, bool displaced, bool truncated) {
    if (common) return segment(true, displaced ? 0.125 : 0, truncated ? 23 : 24);
    TopoDS_Compound shape;
    BRep_Builder builder;
    builder.MakeCompound(shape);
    builder.Add(shape, segment(false, 0, 10));
    // Two independent edges and unchanged total length for the duplicate control.
    builder.Add(shape, segment(false, displaced ? 0 : 2, truncated ? 9 : 10));
    builder.Add(shape, witness(0));
    builder.Add(shape, witness(10));
    return shape;
}

double along(const gp_Pnt& p, bool common) { return common ? p.X() : p.Z(); }
double across(const gp_Pnt& p, bool common, double y) {
    return std::hypot(p.Y() - y, common ? p.Z() : p.X());
}

template<class Curve>
bool supportsBranch(const Curve& curve, bool common, double y, double extent) {
    // A positive-weight spline stays within the convex hull of its poles.
    // Bound the entire support and the trimmed end positions, not a sample grid.
    for (int i = 1; i <= curve->NbPoles(); ++i) {
        const auto point = curve->Pole(i);
        const double coordinate = along(point, common);
        if (!(curve->Weight(i) > 0 && across(point, common, y) <= tolerance
            && coordinate >= -tolerance && coordinate <= extent + tolerance)) return false;
    }
    return true;
}

std::string assess(const TopoDS_Shape& shape, bool common) {
    if (!BRepCheck_Analyzer(shape).IsValid()) return "invalid";
    TopTools_IndexedMapOfShape edges, faces, vertices;
    TopExp::MapShapes(shape, TopAbs_EDGE, edges);
    TopExp::MapShapes(shape, TopAbs_FACE, faces);
    TopExp::MapShapes(shape, TopAbs_VERTEX, vertices);
    if (faces.Extent() != 0 || edges.Extent() != (common ? 1 : 2)) return "wrong_topology";
    const double extent = common ? 24 : 10;
    unsigned found = 0;
    for (int i = 1; i <= edges.Extent(); ++i) {
        const auto edge = TopoDS::Edge(edges(i));
        const BRepAdaptor_Curve curve(edge);
        const auto a = curve.Value(curve.FirstParameter());
        const auto b = curve.Value(curve.LastParameter());
        const double y = !common && a.Y() > 1 ? 2 : 0;
        const auto lo = std::min(along(a, common), along(b, common));
        const auto hi = std::max(along(a, common), along(b, common));
        const double offset = std::max(across(a, common, y), across(b, common, y));
        std::cout << "edge " << i << " y=" << y << " interval=" << lo << ',' << hi
                  << " end_offset=" << offset << '\n';
        if (!(offset <= tolerance)) return "wrong_position";
        if (!(std::abs(lo) <= tolerance && std::abs(hi - extent) <= tolerance)) return "incomplete_interval";
        TopoDS_Vertex first, last;
        TopExp::Vertices(edge, first, last);
        if (first.IsNull() || last.IsNull()) return "missing_endpoints";
        const auto p = BRep_Tool::Pnt(first);
        const auto q = BRep_Tool::Pnt(last);
        if (!(std::min(p.Distance(a) + q.Distance(b), p.Distance(b) + q.Distance(a))
            <= 2 * tolerance)) return "wrong_vertices";
        if (curve.GetType() == GeomAbs_BezierCurve) {
            if (!supportsBranch(curve.Bezier(), common, y, extent)) return "off_support";
        } else if (curve.GetType() == GeomAbs_BSplineCurve) {
            if (!supportsBranch(curve.BSpline(), common, y, extent)) return "off_support";
        } else if (curve.GetType() != GeomAbs_Line) {
            return "unsupported_geometry";
        }
        const unsigned bit = (y == 0) ? 1 : 2;
        if (found & bit) return "duplicate_branch";
        found |= bit;
    }
    if (found != (common ? 1U : 3U) || vertices.Extent() != (common ? 2 : 6)) return "wrong_topology";
    if (!common) {
        unsigned keep = 0;
        for (int i = 1; i <= vertices.Extent(); ++i) {
            const auto p = BRep_Tool::Pnt(TopoDS::Vertex(vertices(i)));
            const int targets[] = {0, 10};
            for (unsigned k = 0; k < 2; ++k)
                if (p.Distance(gp_Pnt(0, 1, targets[k])) <= tolerance) keep |= 1U << k;
        }
        if (keep != 3) return "missing_witness";
    }
    return "pass";
}

std::string storeAndAssess(const std::string& prefix, const char* role, const TopoDS_Shape& shape, bool common) {
    const auto file = "/workspace/" + prefix + "-" + role + ".brep";
    TopoDS_Shape readback;
    BRep_Builder builder;
    if (shape.IsNull() || !BRepTools::Write(shape, file.c_str())
        || !BRepTools::Read(readback, file.c_str(), builder) || readback.IsNull())
        throw std::runtime_error("could not persist and read back " + file);
    std::cout << "role " << role << '\n';
    const auto reason = assess(readback, common);
    std::cout << "verdict " << role << ' ' << reason << '\n';
    return reason;
}
} // namespace

int main(int argc, char** argv) {
    if (argc != 2) return 2;
    try {
        std::ifstream selector(argv[1]);
        std::string issue;
        if (!(selector >> issue) || (issue != "M27469" && issue != "M29322")) return 2;
        const bool common = issue == "M27469";
        std::cout << std::setprecision(17);
        const auto native = storeAndAssess(issue, "native", common ? commonControl() : generalFuseControl(), common);
        const auto healthy = storeAndAssess(issue, "healthy", alternative(common, false, false), common);
        const auto wrong = storeAndAssess(issue, "wrong", alternative(common, true, false), common);
        const auto shortEdge = storeAndAssess(issue, "truncated", alternative(common, false, true), common);
        if (native != "pass" || healthy != "pass" || shortEdge != "incomplete_interval"
            || wrong != (common ? "wrong_position" : "duplicate_branch")) return 1;
        std::cout << "TEST_DONE\n";
        return 0;
    } catch (const Standard_Failure& failure) {
        std::cerr << failure.GetMessageString() << '\n';
    } catch (const std::exception& failure) {
        std::cerr << failure.what() << '\n';
    }
    return 2;
}
