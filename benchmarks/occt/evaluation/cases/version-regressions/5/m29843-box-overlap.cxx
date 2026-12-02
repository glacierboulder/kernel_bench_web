#include "../2/case-evidence.hxx"
#include <BOPAlgo_BOP.hxx>
#include <BOPAlgo_PaveFiller.hxx>
#include <BOPAlgo_Section.hxx>
#include <BRepAdaptor_Curve.hxx>
#include <BRepAdaptor_Surface.hxx>
#include <BRepBuilderAPI_MakeEdge.hxx>
#include <BRepBuilderAPI_MakeVertex.hxx>
#include <BRepCheck_Analyzer.hxx>
#include <BRepClass3d_SolidClassifier.hxx>
#include <BRepGProp.hxx>
#include <BRepPrimAPI_MakeBox.hxx>
#include <BRep_Tool.hxx>
#include <GProp_GProps.hxx>
#include <TopExp.hxx>
#include <TopTools_IndexedMapOfShape.hxx>
#include <TopTools_ListOfShape.hxx>
#include <TopoDS.hxx>
#include <TopoDS_Compound.hxx>
#include <TopoDS_Face.hxx>
#include <TopoDS_Vertex.hxx>
#include <gp_Pln.hxx>
#include <algorithm>
#include <array>
#include <cmath>
#include <utility>
#include <vector>

namespace {
constexpr double eps=1e-6;
const gp_Pnt lo(3,1,1), hi(6,5,4), centre(4.5,3,2.5);

gp_Pnt corner(unsigned mask)
{
    return {mask&1 ? hi.X() : lo.X(), mask&2 ? hi.Y() : lo.Y(), mask&4 ? hi.Z() : lo.Z()};
}

int cornerId(const gp_Pnt& point)
{
    for (int k=0; k<8; ++k) if (point.Distance(corner(k))<=eps) return k;
    return -1;
}

std::string commonGeometry(const TopoDS_Shape& shape)
{
    if (!BRepCheck_Analyzer(shape).IsValid()) return "invalid";
    TopTools_IndexedMapOfShape solids, faces, edges, vertices;
    TopExp::MapShapes(shape,TopAbs_SOLID,solids);
    TopExp::MapShapes(shape,TopAbs_FACE,faces);
    TopExp::MapShapes(shape,TopAbs_EDGE,edges);
    TopExp::MapShapes(shape,TopAbs_VERTEX,vertices);
    GProp_GProps measures;
    BRepGProp::VolumeProperties(shape,measures);
    const auto c=measures.CentreOfMass();
    std::cout << "common solids=" << solids.Extent() << " volume=" << measures.Mass()
              << " centre=" << c.X() << ',' << c.Y() << ',' << c.Z() << '\n';
    if (solids.Extent()!=1 || faces.Extent()!=6 || edges.Extent()!=12 || vertices.Extent()!=8)
        return "wrong_common_topology";
    if (std::abs(measures.Mass()-36)>eps) return "wrong_common_material";
    if (c.Distance(centre)>eps) return "wrong_common_location";
    unsigned corners=0, planes=0;
    for (int i=1; i<=vertices.Extent(); ++i) {
        const int k=cornerId(BRep_Tool::Pnt(TopoDS::Vertex(vertices(i))));
        if (k<0) return "wrong_common_boundary";
        corners|=1U<<k;
    }
    for (int i=1; i<=faces.Extent(); ++i) {
        const auto face=TopoDS::Face(faces(i));
        const BRepAdaptor_Surface surface(face);
        if (surface.GetType()!=GeomAbs_Plane) return "wrong_common_boundary";
        const auto plane=surface.Plane();
        const auto normal=plane.Axis().Direction();
        unsigned faceBit=0;
        for (int d=1; d<=3; ++d) {
            if (std::abs(normal.Coord(d))<1-eps) continue;
            const double pos=plane.Location().Coord(d);
            if (std::abs(pos-lo.Coord(d))<=eps) faceBit=1U<<(2*(d-1));
            if (std::abs(pos-hi.Coord(d))<=eps) faceBit=2U<<(2*(d-1));
            GProp_GProps area;
            BRepGProp::SurfaceProperties(face,area);
            if (std::abs(area.Mass()-36/(hi.Coord(d)-lo.Coord(d)))>eps) return "wrong_common_boundary";
        }
        if (!faceBit || (planes&faceBit)) return "wrong_common_boundary";
        planes|=faceBit;
    }
    for (int i=1; i<=edges.Extent(); ++i) {
        const BRepAdaptor_Curve edge(TopoDS::Edge(edges(i)));
        if (edge.GetType()!=GeomAbs_Line) return "wrong_common_boundary";
        const int a=cornerId(edge.Value(edge.FirstParameter())), b=cornerId(edge.Value(edge.LastParameter()));
        if (a<0 || b<0 || ((a^b)!=1 && (a^b)!=2 && (a^b)!=4)) return "wrong_common_boundary";
    }
    if (corners!=255 || planes!=63) return "wrong_common_boundary";
    BRepClass3d_SolidClassifier material(solids(1));
    material.Perform(centre,eps);
    if (material.State()!=TopAbs_IN) return "wrong_common_material";
    // One witness inside each original box and outside their common box.
    for (const auto& point : {gp_Pnt(2,2,2),gp_Pnt(7,2,2)}) {
        material.Perform(point,eps);
        if (material.State()!=TopAbs_OUT) return "wrong_common_material";
    }
    return "pass";
}

struct Branch { int axis; unsigned low, high; };

std::array<Branch,6> branches()
{
    std::array<Branch,6> result;
    for (int d=0; d<3; ++d) {
        const unsigned a=1U<<d, b=1U<<((d+1)%3), c=1U<<((d+2)%3);
        result[2*d]={d+1,b,b|a};
        result[2*d+1]={d+1,c,c|a};
    }
    return result;
}

enum class Fixture { Correct, Shifted, Truncated, Duplicate, Unjoined };
TopoDS_Shape syntheticSection(Fixture fixture)
{
    BRep_Builder builder;
    TopoDS_Compound wire;
    builder.MakeCompound(wire);
    std::array<TopoDS_Vertex,8> vertices;
    const gp_Vec move=fixture==Fixture::Shifted ? gp_Vec(.25,.25,.25) : gp_Vec(0,0,0);
    for (unsigned k=0; k<vertices.size(); ++k)
        vertices[k]=BRepBuilderAPI_MakeVertex(corner(k).Translated(move)).Vertex();
    const auto target=branches();
    for (unsigned i=0; i<target.size(); ++i) {
        const auto line=target[fixture==Fixture::Duplicate && i==1 ? 0 : i];
        auto a=vertices[line.low], b=vertices[line.high];
        if (fixture==Fixture::Truncated && i==0) {
            auto p=corner(line.low);
            p.SetCoord(line.axis,p.Coord(line.axis)+1);
            a=BRepBuilderAPI_MakeVertex(p).Vertex();
        }
        if (fixture==Fixture::Unjoined) {
            a=BRepBuilderAPI_MakeVertex(corner(line.low)).Vertex();
            b=BRepBuilderAPI_MakeVertex(corner(line.high)).Vertex();
        }
        builder.Add(wire,BRepBuilderAPI_MakeEdge(a,b).Edge());
    }
    return wire;
}

bool oneCycle(const std::vector<std::vector<int>>& graph)
{
    if (graph.empty() || !std::all_of(graph.begin(),graph.end(),[](const auto& n){return n.size()==2;}))
        return false;
    std::vector<bool> visited(graph.size(),false);
    std::vector<int> open{0};
    visited[0]=true;
    for (std::size_t i=0; i<open.size(); ++i) {
        for (const int n : graph[open[i]]) {
            if (!visited[n]) {
                visited[n]=true;
                open.push_back(n);
            }
        }
    }
    return open.size()==graph.size();
}

std::string sectionGeometry(const TopoDS_Shape& shape)
{
    if (!BRepCheck_Analyzer(shape).IsValid()) return "invalid";
    TopTools_IndexedMapOfShape faces, edges, vertices;
    TopExp::MapShapes(shape,TopAbs_FACE,faces);
    TopExp::MapShapes(shape,TopAbs_EDGE,edges);
    TopExp::MapShapes(shape,TopAbs_VERTEX,vertices);
    if (!faces.IsEmpty()) return "wrong_section_topology";
    GProp_GProps length;
    BRepGProp::LinearProperties(shape,length);
    std::cout << "section edges=" << edges.Extent() << " vertices=" << vertices.Extent()
              << " length=" << length.Mass() << '\n';
    using Span=std::pair<double,double>;
    std::array<std::vector<Span>,6> intervals;
    std::vector<std::vector<int>> graph(vertices.Extent());
    const auto target=branches();
    for (int i=1; i<=edges.Extent(); ++i) {
        const auto edge=TopoDS::Edge(edges(i));
        const BRepAdaptor_Curve curve(edge);
        if (curve.GetType()!=GeomAbs_Line) return "wrong_section_support";
        const auto a=curve.Value(curve.FirstParameter()), b=curve.Value(curve.LastParameter());
        bool found=false;
        for (unsigned k=0; k<target.size(); ++k) {
            const auto expected=target[k];
            const auto on=corner(expected.low);
            bool fixed=true;
            for (int d=1; d<=3; ++d)
                if (d!=expected.axis &&
                    (std::abs(a.Coord(d)-on.Coord(d))>eps || std::abs(b.Coord(d)-on.Coord(d))>eps))
                    fixed=false;
            if (!fixed) continue;
            const double l=std::min(a.Coord(expected.axis),b.Coord(expected.axis));
            const double h=std::max(a.Coord(expected.axis),b.Coord(expected.axis));
            if (l<lo.Coord(expected.axis)-eps || h>hi.Coord(expected.axis)+eps || h-l<=eps) continue;
            intervals[k].emplace_back(l,h);
            std::cout << "branch " << k << " interval=" << l << ',' << h << '\n';
            found=true;
            break;
        }
        if (!found) return "wrong_section_support";
        TopoDS_Vertex v1,v2;
        TopExp::Vertices(TopoDS::Edge(edge.Oriented(TopAbs_FORWARD)),v1,v2);
        if (v1.IsNull() || v2.IsNull() || BRep_Tool::Pnt(v1).Distance(a)>eps || BRep_Tool::Pnt(v2).Distance(b)>eps)
            return "wrong_section_endpoints";
        const int v=vertices.FindIndex(v1)-1, w=vertices.FindIndex(v2)-1;
        if (v<0 || w<0 || v==w) return "wrong_section_endpoints";
        graph[v].push_back(w);
        graph[w].push_back(v);
    }
    bool gap=false;
    for (unsigned k=0; k<intervals.size(); ++k) {
        auto& line=intervals[k];
        std::sort(line.begin(),line.end());
        double end=lo.Coord(target[k].axis);
        for (const auto& interval : line) {
            if (interval.first>end+eps) gap=true;
            if (interval.first<end-eps) return "duplicate_section_coverage";
            end=interval.second;
        }
        gap|=end<hi.Coord(target[k].axis)-eps;
    }
    if (gap) return "incomplete_section_coverage";
    return oneCycle(graph) ? "pass" : "open_section_topology";
}
} // namespace

int main()
{
    try {
        const auto a=BRepPrimAPI_MakeBox(6,5,4).Shape(), b=BRepPrimAPI_MakeBox(lo,8,7,6).Shape();
        TopTools_ListOfShape args;
        args.Append(a);
        args.Append(b);
        BOPAlgo_PaveFiller filler;
        filler.SetArguments(args);
        filler.Perform();
        if (filler.HasErrors()) throw std::runtime_error("pave filler failed");
        BOPAlgo_BOP common;
        common.AddArgument(a);
        common.AddTool(b);
        common.SetOperation(BOPAlgo_COMMON);
        common.PerformWithFiller(filler);
        BOPAlgo_Section section;
        section.SetArguments(args);
        section.PerformWithFiller(filler);
        if (common.HasErrors() || section.HasErrors()) throw std::runtime_error("Common or Section failed");
        const auto solid=preserve("M29843","native-common",common.Shape(),commonGeometry);
        const auto gold=preserve("M29843","healthy-common",BRepPrimAPI_MakeBox(lo,hi).Shape(),commonGeometry);
        const auto offset=preserve("M29843","shifted-common",BRepPrimAPI_MakeBox(gp_Pnt(3.5,1,1),3,4,3).Shape(),commonGeometry);
        const auto reshaped=preserve("M29843","wrong-common-bounds",BRepPrimAPI_MakeBox(gp_Pnt(2.5,1.5,1),4,3,3).Shape(),commonGeometry);
        const auto wire=preserve("M29843","native-section",section.Shape(),sectionGeometry);
        const auto loop=preserve("M29843","healthy-section",syntheticSection(Fixture::Correct),sectionGeometry);
        const auto shifted=preserve("M29843","shifted-section",syntheticSection(Fixture::Shifted),sectionGeometry);
        const auto truncated=preserve("M29843","truncated-section",syntheticSection(Fixture::Truncated),sectionGeometry);
        const auto dup=preserve("M29843","duplicate-branch",syntheticSection(Fixture::Duplicate),sectionGeometry);
        const auto open=preserve("M29843","unjoined-section",syntheticSection(Fixture::Unjoined),sectionGeometry);
        if (solid!="pass" || gold!="pass" || offset!="wrong_common_location" || reshaped!="wrong_common_boundary" ||
            wire!="pass" || loop!="pass" || shifted!="wrong_section_support" ||
            truncated!="incomplete_section_coverage" || dup!="duplicate_section_coverage" || open!="open_section_topology")
            return 1;
        std::cout << "TEST_DONE\n";
        return 0;
    } catch (const Standard_Failure& error) {
        std::cerr << error.GetMessageString() << '\n';
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
    }
    return 2;
}
