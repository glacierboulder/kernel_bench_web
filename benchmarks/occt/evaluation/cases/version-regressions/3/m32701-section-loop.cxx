#include "../2/case-evidence.hxx"
#include <BRepAdaptor_Curve.hxx>
#include <BRepAlgoAPI_Section.hxx>
#include <BRepBuilderAPI_MakeEdge.hxx>
#include <BRepBuilderAPI_MakeFace.hxx>
#include <BRepBuilderAPI_MakeVertex.hxx>
#include <BRepCheck_Analyzer.hxx>
#include <BRepPrimAPI_MakeBox.hxx>
#include <BRep_Tool.hxx>
#include <TopExp.hxx>
#include <TopTools_IndexedMapOfShape.hxx>
#include <TopoDS.hxx>
#include <TopoDS_Compound.hxx>
#include <TopoDS_Vertex.hxx>
#include <gp_Pln.hxx>
#include <algorithm>
#include <array>
#include <cmath>
#include <utility>
#include <vector>

namespace {
constexpr double eps = 1e-6;
constexpr double planeZ = 5.0;

TopoDS_Shape section()
{
    const auto box = BRepPrimAPI_MakeBox(10,10,10).Shape();
    const gp_Pln plane(gp_Pnt(0,0,planeZ), gp_Dir(0,0,1));
    const auto face = BRepBuilderAPI_MakeFace(plane, -20,20,-20,20).Face();
    BRepAlgoAPI_Section operation(box, face);
    if (!operation.IsDone() || operation.HasErrors()) throw std::runtime_error("Section failed");
    return operation.Shape();
}

enum class Fixture { Square, Subdivided, Shifted, Gap, Unjoined };

TopoDS_Shape analytic(Fixture fixture)
{
    const double z = fixture == Fixture::Shifted ? 6 : planeZ;
    const auto vertex = [z](double x, double y) { return BRepBuilderAPI_MakeVertex(gp_Pnt(x,y,z)).Vertex(); };
    const std::array<TopoDS_Vertex,4> v = {vertex(0,0),vertex(10,0),vertex(10,10),vertex(0,10)};
    TopoDS_Compound output;
    BRep_Builder builder;
    builder.MakeCompound(output);
    const auto edge = [&](const TopoDS_Vertex& a, const TopoDS_Vertex& b) {
        builder.Add(output, BRepBuilderAPI_MakeEdge(a,b).Edge());
    };
    if (fixture == Fixture::Unjoined) {
        for (unsigned i=0; i<v.size(); ++i) {
            const auto p = BRep_Tool::Pnt(v[i]), q = BRep_Tool::Pnt(v[(i+1)%v.size()]);
            edge(vertex(p.X(),p.Y()), vertex(q.X(),q.Y()));
        }
    } else {
        if (fixture == Fixture::Subdivided) {
            const auto mid = vertex(4,0);
            edge(v[0],mid);
            edge(mid,v[1]);
        } else if (fixture == Fixture::Gap) {
            edge(vertex(1,0),v[1]);
        } else {
            edge(v[0],v[1]);
        }
        edge(v[1],v[2]);
        edge(v[2],v[3]);
        edge(v[3],v[0]);
    }
    return output;
}

using Span = std::pair<double,double>;
using Sides = std::array<std::vector<Span>,4>;

int support(const gp_Pnt& p, const gp_Pnt& q)
{
    const auto on = [](double a, double b, double target) {
        return std::max(std::abs(a-target),std::abs(b-target)) <= eps;
    };
    if (on(p.Y(),q.Y(),0)) return 0;
    if (on(p.X(),q.X(),10)) return 1;
    if (on(p.Y(),q.Y(),10)) return 2;
    if (on(p.X(),q.X(),0)) return 3;
    return -1;
}

std::string checkCoverage(Sides sides)
{
    for (auto& side : sides) {
        std::sort(side.begin(),side.end());
        double end = 0;
        for (const auto& piece : side) {
            if (piece.first > end + eps) return "coverage_gap";
            if (piece.first < end - eps) return "overlapping_coverage";
            end = piece.second;
        }
        if (std::abs(end-10) > eps) return "coverage_gap";
    }
    return "pass";
}

bool closedConnected(const std::vector<std::vector<int>>& graph)
{
    if (graph.empty() || !std::all_of(graph.begin(),graph.end(),[](const auto& n){return n.size()==2;}))
        return false;
    std::vector<bool> visited(graph.size(), false);
    std::vector<int> pending{0};
    visited[0] = true;
    for (std::size_t i=0; i<pending.size(); ++i) {
        for (const int n : graph[pending[i]]) {
            if (!visited[n]) {
                visited[n] = true;
                pending.push_back(n);
            }
        }
    }
    return pending.size() == graph.size();
}

std::string assess(const TopoDS_Shape& shape)
{
    if (!BRepCheck_Analyzer(shape).IsValid()) return "invalid";
    TopTools_IndexedMapOfShape edges, vertices, faces;
    TopExp::MapShapes(shape, TopAbs_EDGE, edges);
    TopExp::MapShapes(shape, TopAbs_VERTEX, vertices);
    TopExp::MapShapes(shape, TopAbs_FACE, faces);
    if (!faces.IsEmpty()) return "wrong_topology";
    Sides sides;
    std::vector<std::vector<int>> graph(vertices.Extent());
    double total = 0, maxZError = 0;
    for (int i=1; i<=edges.Extent(); ++i) {
        const auto edge = TopoDS::Edge(edges(i));
        const BRepAdaptor_Curve curve(edge);
        if (curve.GetType() != GeomAbs_Line) return "wrong_curve";
        const auto a = curve.Value(curve.FirstParameter());
        const auto b = curve.Value(curve.LastParameter());
        total += a.Distance(b);
        maxZError = std::max({maxZError,std::abs(a.Z()-planeZ),std::abs(b.Z()-planeZ)});
        const int side = support(a,b);
        if (side < 0) return "wrong_square_support";
        const double t = side % 2 ? a.Y() : a.X(), u = side % 2 ? b.Y() : b.X();
        const auto ends = std::minmax(t,u);
        if (!(ends.first>=-eps && ends.second<=10+eps && ends.second-ends.first>eps))
            return "wrong_interval";
        sides[side].emplace_back(ends.first,ends.second);
        std::cout << "side " << side << " interval=" << ends.first << ',' << ends.second << '\n';
        TopoDS_Vertex first,last;
        TopExp::Vertices(TopoDS::Edge(edge.Oriented(TopAbs_FORWARD)),first,last);
        if (first.IsNull() || last.IsNull() || BRep_Tool::Pnt(first).Distance(a)>eps
            || BRep_Tool::Pnt(last).Distance(b)>eps) return "wrong_endpoints";
        const int uIndex = vertices.FindIndex(first)-1, vIndex = vertices.FindIndex(last)-1;
        if (uIndex<0 || vIndex<0 || uIndex==vIndex) return "wrong_endpoints";
        graph[uIndex].push_back(vIndex);
        graph[vIndex].push_back(uIndex);
    }
    std::cout << "section edges=" << edges.Extent() << " vertices=" << vertices.Extent()
              << " length=" << total << " z_error=" << maxZError << '\n';
    if (maxZError>eps) return "wrong_plane";
    const auto coverage = checkCoverage(sides);
    if (coverage!="pass") return coverage;
    return closedConnected(graph) ? "pass" : "open_topology";
}
} // namespace

int main()
{
    try {
        const auto native = preserve("M32701","native",section(),assess);
        const auto healthy = preserve("M32701","healthy",analytic(Fixture::Square),assess);
        const auto split = preserve("M32701","subdivided",analytic(Fixture::Subdivided),assess);
        const auto shifted = preserve("M32701","shifted-plane",analytic(Fixture::Shifted),assess);
        const auto gap = preserve("M32701","gap",analytic(Fixture::Gap),assess);
        const auto open = preserve("M32701","unjoined",analytic(Fixture::Unjoined),assess);
        if (native!="pass" || healthy!="pass" || split!="pass" || shifted!="wrong_plane"
            || gap!="coverage_gap" || open!="open_topology") return 1;
        std::cout << "TEST_DONE\n";
        return 0;
    } catch (const Standard_Failure& error) {
        std::cerr << error.GetMessageString() << '\n';
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
    }
    return 2;
}
