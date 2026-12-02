#include <BRepAdaptor_Curve.hxx>
#include <BRepAdaptor_Surface.hxx>
#include <BRepAlgoAPI_Section.hxx>
#include <BRepBuilderAPI_MakeEdge.hxx>
#include <BRepBuilderAPI_MakeFace.hxx>
#include <BRepBuilderAPI_MakeVertex.hxx>
#include <BRepBuilderAPI_MakeWire.hxx>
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
#include <fstream>
#include <iomanip>
#include <iostream>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

namespace {
constexpr double epsilon = 1e-7;
const gp_Dir xDirection(1, 0, 0);
const gp_Ax3 xyFrame(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1), xDirection);
const gp_Ax3 xzFrame(gp_Pnt(0, 0, 0), gp_Dir(0, -1, 0), xDirection);

bool same(double observed, double expected)
{
    return std::abs(observed - expected) <= epsilon;
}

void expectedFace(const char* role, const TopoDS_Face& face, const gp_Ax3& frame,
                  double u0, double u1, double v0, double v1)
{
    const BRepAdaptor_Surface surface(face);
    if (surface.GetType() != GeomAbs_Plane || !BRepCheck_Analyzer(face).IsValid()) {
        throw std::runtime_error("invalid synthetic planar face");
    }
    const auto axes = surface.Plane().Position();
    std::cout << "input " << role << " uv=" << surface.FirstUParameter() << ',' << surface.LastUParameter()
              << ',' << surface.FirstVParameter() << ',' << surface.LastVParameter() << '\n';
    if (axes.Location().Distance(frame.Location()) > epsilon
        || !axes.XDirection().IsEqual(frame.XDirection(), epsilon)
        || !axes.YDirection().IsEqual(frame.YDirection(), epsilon)
        || !same(surface.FirstUParameter(), u0) || !same(surface.LastUParameter(), u1)
        || !same(surface.FirstVParameter(), v0) || !same(surface.LastVParameter(), v1)) {
        throw std::runtime_error("synthetic face differs from independent reference");
    }
}

TopoDS_Compound compound(const std::vector<TopoDS_Shape>& shapes)
{
    BRep_Builder builder;
    TopoDS_Compound result;
    builder.MakeCompound(result);
    for (const auto& shape : shapes) builder.Add(result, shape);
    return result;
}

TopoDS_Vertex vertex(double x, double y = 0)
{
    return BRepBuilderAPI_MakeVertex(gp_Pnt(x, y, 0)).Vertex();
}

TopoDS_Edge edge(const TopoDS_Vertex& a, const TopoDS_Vertex& b)
{
    return BRepBuilderAPI_MakeEdge(a,b).Edge();
}

TopoDS_Face xyWithSharedOrigin(double x0, double x1, double y0, double y1, const TopoDS_Vertex& joint)
{
    const auto corner = [&](double x, double y) { return x == 0 && y == 0 ? joint : vertex(x,y); };
    const auto a=corner(x0,y0), b=corner(x1,y0), c=corner(x1,y1), d=corner(x0,y1);
    const auto boundary=BRepBuilderAPI_MakeWire(edge(a,b),edge(b,c),edge(c,d),edge(d,a)).Wire();
    return BRepBuilderAPI_MakeFace(gp_Pln(xyFrame),boundary,Standard_True).Face();
}

void checkJoint(const TopoDS_Face& a, const TopoDS_Face& b, const TopoDS_Vertex& joint)
{
    TopTools_IndexedMapOfShape first, second;
    TopExp::MapShapes(a,TopAbs_VERTEX,first);
    TopExp::MapShapes(b,TopAbs_VERTEX,second);
    int shared=0;
    for (int i=1;i<=first.Extent();++i) if (second.Contains(first(i))) ++shared;
    if (shared!=1 || !first.Contains(joint) || !second.Contains(joint)
        || BRep_Tool::Pnt(joint).Distance(gp_Pnt(0,0,0))>epsilon) {
        throw std::runtime_error("input faces do not share just the origin vertex");
    }
    std::cout << "shared_origin_vertices=1\n";
}

TopoDS_Shape section(const TopoDS_Shape& a,const TopoDS_Shape& b)
{
    BRepAlgoAPI_Section operation(a,b,Standard_False);
    operation.Approximation(Standard_False);
    operation.Build();
    if (!operation.IsDone()) throw std::runtime_error("ordinary synthetic Section failed");
    return operation.Shape();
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
        wrongSupport |= std::hypot(a.Y(), a.Z()) > epsilon
            || std::hypot(b.Y(), b.Z()) > epsilon || same(a.X(), b.X());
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
        return p.low < -1-epsilon || p.high > 2+epsilon;
    })) return "outside_trim";
    std::sort(pieces.begin(), pieces.end(), [](const Piece& a, const Piece& b) { return a.low < b.low; });
    double end = -1;
    TopoDS_Vertex previous;
    for (const auto& piece : pieces) {
        if (piece.low > end+epsilon) return "incomplete_coverage";
        if (piece.low < end-epsilon) return "overlapping_coverage";
        if (!previous.IsNull() && !previous.IsSame(piece.first)) return "disconnected";
        end = piece.high;
        previous = piece.last;
    }
    if (!same(end, 2)) return "incomplete_coverage";
    if (vertices.Extent() != static_cast<int>(pieces.size()+1)) return "disconnected";
    return "pass";
}

std::string preserve(const std::string& issue,const char* role,const TopoDS_Shape& shape)
{
    const std::string path = "/workspace/output/M" + issue + "-" + role + ".brep";
    BRep_Builder builder;
    TopoDS_Shape readback;
    if (shape.IsNull() || !BRepTools::Write(shape,path.c_str())
        || !BRepTools::Read(readback,path.c_str(),builder) || readback.IsNull()) {
        throw std::runtime_error("synthetic BREP round trip failed");
    }
    std::cout << "role " << role << '\n';
    const auto verdict=assess(readback);
    std::cout << "verdict " << role << ' ' << verdict << '\n';
    return verdict;
}

bool checkExtraEdge(const std::string& issue)
{
    const auto xy=BRepBuilderAPI_MakeFace(gp_Pln(xyFrame),-2,3,-1,1).Face();
    const auto crossing=BRepBuilderAPI_MakeFace(gp_Pln(xzFrame),-1,2,-1,1).Face();
    const auto separate=BRepBuilderAPI_MakeFace(gp_Pln(xzFrame),-1,2,2,3).Face();
    expectedFace("xy",xy,xyFrame,-2,3,-1,1);
    expectedFace("crossing",crossing,xzFrame,-1,2,-1,1);
    expectedFace("separated",separate,xzFrame,-1,2,2,3);
    const auto l=vertex(-1), joint=vertex(-.99), r=vertex(2);
    const auto native=preserve(issue,"native",section(xy,compound({crossing,separate})));
    const auto whole=preserve(issue,"whole",compound({edge(l,r)}));
    const auto split=preserve(issue,"short-valid-division",compound({edge(l,joint),edge(joint,r)}));
    const auto wrong=preserve(issue,"extra-off-support-edge",compound({edge(l,r),edge(vertex(-1,.125),vertex(-.99,.125))}));
    return native=="pass" && whole=="pass" && split=="pass" && wrong=="wrong_support";
}

bool checkSharedVertex(const std::string& issue)
{
    const auto joint=vertex(0);
    const auto left=xyWithSharedOrigin(-2,0,-2,0,joint), right=xyWithSharedOrigin(0,3,0,2,joint);
    const auto xz=BRepBuilderAPI_MakeFace(gp_Pln(xzFrame),-1,2,-1,1).Face();
    expectedFace("left",left,xyFrame,-2,0,-2,0);
    expectedFace("right",right,xyFrame,0,3,0,2);
    expectedFace("xz",xz,xzFrame,-1,2,-1,1);
    checkJoint(left,right,joint);
    const auto l=vertex(-1), r=vertex(2);
    const auto native=preserve(issue,"native",section(compound({left,right}),xz));
    const auto whole=preserve(issue,"whole",compound({edge(l,r)}));
    const auto split=preserve(issue,"division-at-shared-vertex",compound({edge(l,joint),edge(joint,r)}));
    const auto shifted=preserve(issue,"equal-length-shift",compound({edge(vertex(-1,.125),vertex(2,.125))}));
    const auto shortEnd=preserve(issue,"shortened-end",compound({edge(l,vertex(1.75))}));
    return native=="pass" && whole=="pass" && split=="pass" && shifted=="wrong_support"
        && shortEnd=="incomplete_coverage";
}
} // namespace

int main(int argc,char** argv)
{
    try {
        std::string issue;
        if (argc!=2 || !(std::ifstream(argv[1]) >> issue) || (issue!="28690" && issue!="30092")) {
            throw std::runtime_error("invalid synthetic case selector");
        }
        std::filesystem::create_directories("/workspace/output");
        std::cout << std::setprecision(17);
        if (!(issue=="28690" ? checkExtraEdge(issue) : checkSharedVertex(issue))) return 1;
        std::cout << "TEST_DONE\n";
        return 0;
    } catch (const Standard_Failure& error) {
        std::cerr << error.GetMessageString() << '\n';
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
    }
    return 2;
}
