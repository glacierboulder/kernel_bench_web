#include "../2/case-evidence.hxx"
#include <BOPAlgo_PaveFiller.hxx>
#include <BOPAlgo_Section.hxx>
#include <BRepAdaptor_Curve.hxx>
#include <BRepBuilderAPI_MakeEdge.hxx>
#include <BRepBuilderAPI_MakeFace.hxx>
#include <BRepBuilderAPI_MakeVertex.hxx>
#include <BRepCheck_Analyzer.hxx>
#include <BRepGProp.hxx>
#include <BRep_Tool.hxx>
#include <GProp_GProps.hxx>
#include <TopExp.hxx>
#include <TopTools_IndexedMapOfShape.hxx>
#include <TopTools_ListOfShape.hxx>
#include <TopoDS.hxx>
#include <TopoDS_Compound.hxx>
#include <TopoDS_Vertex.hxx>
#include <gp_Pln.hxx>
#include <algorithm>
#include <cmath>
#include <utility>
#include <vector>

namespace {
constexpr double eps=1e-7;

TopoDS_Shape nativeSection()
{
    const auto a=BRepBuilderAPI_MakeFace(gp_Pln(gp_Pnt(0,0,0),gp_Dir(0,0,1)),-2,2,-2,2).Face();
    const auto b=BRepBuilderAPI_MakeFace(gp_Pln(gp_Pnt(0,0,0),gp_Dir(1,0,0)),-2,2,-2,2).Face();
    TopTools_ListOfShape arguments;
    arguments.Append(a);
    arguments.Append(b);
    BOPAlgo_PaveFiller filler;
    filler.SetArguments(arguments);
    filler.Perform();
    if (filler.HasErrors()) throw std::runtime_error("pave filler failed");
    BOPAlgo_Section section;
    section.SetArguments(arguments);
    section.PerformWithFiller(filler);
    if (section.HasErrors()) throw std::runtime_error("Section failed");
    return section.Shape();
}

TopoDS_Shape straight(double a,double b,double offset=0)
{
    return BRepBuilderAPI_MakeEdge(gp_Pnt(offset,a,0),gp_Pnt(offset,b,0)).Shape();
}

TopoDS_Shape twoPieces(bool joined)
{
    BRep_Builder builder;
    TopoDS_Compound result;
    builder.MakeCompound(result);
    const auto v=[](double t) {return BRepBuilderAPI_MakeVertex(gp_Pnt(0,t,0)).Vertex();};
    const auto first=v(-2), mid=v(0), last=v(2);
    builder.Add(result,BRepBuilderAPI_MakeEdge(first,mid).Edge());
    builder.Add(result,BRepBuilderAPI_MakeEdge(joined ? mid : v(0),last).Edge());
    return result;
}

bool oneChain(const std::vector<std::vector<int>>& graph,const TopTools_IndexedMapOfShape& vertices)
{
    int start=-1;
    unsigned endpointMask=0;
    for (std::size_t k=0; k<graph.size(); ++k) {
        const auto degree=graph[k].size();
        if (degree==2) continue;
        if (degree!=1) return false;
        const auto p=BRep_Tool::Pnt(TopoDS::Vertex(vertices(static_cast<int>(k)+1)));
        const unsigned bit=p.Distance(gp_Pnt(0,-2,0))<=eps ? 1U : (p.Distance(gp_Pnt(0,2,0))<=eps ? 2U : 0U);
        if (!bit || (endpointMask&bit)) return false;
        endpointMask|=bit;
        start=static_cast<int>(k);
    }
    if (endpointMask!=3) return false;
    std::vector<bool> visited(graph.size(),false);
    std::vector<int> open{start};
    visited[start]=true;
    for (std::size_t k=0; k<open.size(); ++k) {
        for (const int neighbour : graph[open[k]]) {
            if (!visited[neighbour]) {
                visited[neighbour]=true;
                open.push_back(neighbour);
            }
        }
    }
    return open.size()==graph.size();
}

std::string assess(const TopoDS_Shape& shape)
{
    if (!BRepCheck_Analyzer(shape).IsValid()) return "invalid";
    TopTools_IndexedMapOfShape faces,edges,vertices;
    TopExp::MapShapes(shape,TopAbs_FACE,faces);
    TopExp::MapShapes(shape,TopAbs_EDGE,edges);
    TopExp::MapShapes(shape,TopAbs_VERTEX,vertices);
    if (!faces.IsEmpty()) return "wrong_section_topology";
    GProp_GProps length;
    BRepGProp::LinearProperties(shape,length);
    std::cout << "section edges=" << edges.Extent() << " vertices=" << vertices.Extent()
              << " length=" << length.Mass() << '\n';
    std::vector<std::pair<double,double>> intervals;
    std::vector<std::vector<int>> graph(vertices.Extent());
    for (int i=1; i<=edges.Extent(); ++i) {
        const auto edge=TopoDS::Edge(edges(i));
        const BRepAdaptor_Curve curve(edge);
        if (curve.GetType()!=GeomAbs_Line) return "wrong_support";
        const auto a=curve.Value(curve.FirstParameter()), b=curve.Value(curve.LastParameter());
        const double l=std::min(a.Y(),b.Y()), h=std::max(a.Y(),b.Y());
        const double offset=std::max(std::hypot(a.X(),a.Z()),std::hypot(b.X(),b.Z()));
        std::cout << "trim=" << l << ',' << h << " support_error=" << offset << '\n';
        if (offset>eps) return "wrong_support";
        if (l<-2-eps || h>2+eps || h-l<=eps) return "outside_trim";
        intervals.emplace_back(l,h);
        TopoDS_Vertex first,last;
        TopExp::Vertices(TopoDS::Edge(edge.Oriented(TopAbs_FORWARD)),first,last);
        if (first.IsNull() || last.IsNull() || BRep_Tool::Pnt(first).Distance(a)>eps
            || BRep_Tool::Pnt(last).Distance(b)>eps) return "wrong_endpoints";
        const int u=vertices.FindIndex(first)-1, v=vertices.FindIndex(last)-1;
        if (u<0 || v<0 || u==v) return "wrong_endpoints";
        graph[u].push_back(v);
        graph[v].push_back(u);
    }
    std::sort(intervals.begin(),intervals.end());
    double end=-2;
    for (const auto& piece : intervals) {
        if (piece.first>end+eps) return "incomplete_coverage";
        if (piece.first<end-eps) return "overlapping_coverage";
        end=piece.second;
    }
    if (std::abs(end-2)>eps) return "incomplete_coverage";
    return oneChain(graph,vertices) ? "pass" : "open_topology";
}
} // namespace

int main()
{
    try {
        const auto live=preserve("M30354","native",nativeSection(),assess);
        const auto gold=preserve("M30354","healthy",straight(-2,2),assess);
        const auto split=preserve("M30354","subdivided",twoPieces(true),assess);
        const auto shifted=preserve("M30354","shifted",straight(-2,2,.25),assess);
        const auto shortened=preserve("M30354","omitted-end",straight(-2,1.75),assess);
        const auto excess=preserve("M30354","shifted-window",straight(-1.75,2.25),assess);
        const auto open=preserve("M30354","unjoined",twoPieces(false),assess);
        if (live!="pass" || gold!="pass" || split!="pass" || shifted!="wrong_support" ||
            shortened!="incomplete_coverage" || excess!="outside_trim" || open!="open_topology") return 1;
        std::cout << "TEST_DONE\n";
        return 0;
    } catch (const Standard_Failure& error) {
        std::cerr << error.GetMessageString() << '\n';
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
    }
    return 2;
}
