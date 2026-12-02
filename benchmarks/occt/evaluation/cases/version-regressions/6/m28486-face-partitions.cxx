#include "../2/case-evidence.hxx"
#include <BOPAlgo_Builder.hxx>
#include <BRepAdaptor_Curve.hxx>
#include <BRepAdaptor_Surface.hxx>
#include <BRepBuilderAPI_MakeEdge.hxx>
#include <BRepBuilderAPI_MakeFace.hxx>
#include <BRepCheck_Analyzer.hxx>
#include <BRepGProp.hxx>
#include <BRep_Tool.hxx>
#include <GProp_GProps.hxx>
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
#include <array>
#include <cmath>

namespace {
constexpr double eps=1e-6;
const double rad=std::acos(-1.0)/180;

gp_Pln plane(unsigned index)
{
    const double angle=index*20*rad;
    return gp_Pln(gp_Ax3(gp_Pnt(0,0,0),gp_Dir(0,-std::sin(angle),std::cos(angle)),gp_Dir(1,0,0)));
}

gp_Pnt onFace(unsigned index,double u,double v)
{
    const double angle=index*20*rad;
    return {u,v*std::cos(angle),v*std::sin(angle)};
}

const gp_Dir detachedDirection(0,std::cos(10*rad),std::sin(10*rad));
const gp_Pnt detachedOrigin(0,0,30);

TopoDS_Edge detached(double offset=0,double maxStation=8)
{
    const auto point=[&](double t) {
        return detachedOrigin.Translated(gp_Vec(detachedDirection)*t + gp_Vec(0,0,offset));
    };
    auto edge=BRepBuilderAPI_MakeEdge(point(-8),point(maxStation)).Edge();
    BRep_Builder().UpdateEdge(edge,1.5);
    return edge;
}

enum class Fixture { Healthy, WrongRegion, MovedEdge, ShortenedEdge, MissingEdge };

TopoDS_Shape reference(Fixture fixture)
{
    TopoDS_Compound shape;
    BRep_Builder builder;
    builder.MakeCompound(shape);
    for (unsigned index=0; index<2; ++index) {
        for (unsigned half=0; half<2; ++half) {
            const double dx=fixture==Fixture::WrongRegion && index==1 && half==1 ? 1 : 0;
            builder.Add(shape,BRepBuilderAPI_MakeFace(plane(index),-10+dx,10+dx,
                        half ? 0 : -10,half ? 10 : 0).Face());
        }
    }
    if (fixture!=Fixture::MissingEdge)
        builder.Add(shape,detached(fixture==Fixture::MovedEdge ? 2 : 0,fixture==Fixture::ShortenedEdge ? 6 : 8));
    return shape;
}

bool sameEnds(const gp_Pnt& a,const gp_Pnt& b,const gp_Pnt& c,const gp_Pnt& d)
{
    return (a.Distance(c)<=eps && b.Distance(d)<=eps) || (a.Distance(d)<=eps && b.Distance(c)<=eps);
}

double area(const TopoDS_Face& face)
{
    GProp_GProps props;
    BRepGProp::SurfaceProperties(face,props);
    return props.Mass();
}

bool rectangle(const TopoDS_Face& face,unsigned index,unsigned half)
{
    const BRepAdaptor_Surface surface(face);
    if (surface.GetType()!=GeomAbs_Plane || std::abs(area(face)-200)>eps) return false;
    const auto actual=surface.Plane(), expected=plane(index);
    if (actual.Distance(gp_Pnt(0,0,0))>eps ||
        gp_Vec(actual.Axis().Direction()).Crossed(gp_Vec(expected.Axis().Direction())).Magnitude()>eps) return false;
    const double lo=half ? 0 : -10, hi=half ? 10 : 0;
    const std::array<gp_Pnt,4> corners={onFace(index,-10,lo),onFace(index,10,lo),
                                     onFace(index,10,hi),onFace(index,-10,hi)};
    TopTools_IndexedMapOfShape edges,wires;
    TopExp::MapShapes(face,TopAbs_EDGE,edges);
    TopExp::MapShapes(face,TopAbs_WIRE,wires);
    if (edges.Extent()!=4 || wires.Extent()!=1) return false;
    unsigned seen=0;
    for (int i=1; i<=edges.Extent(); ++i) {
        const auto edge=TopoDS::Edge(edges(i));
        const BRepAdaptor_Curve curve(edge);
        if (curve.GetType()!=GeomAbs_Line) return false;
        const auto a=curve.Value(curve.FirstParameter()), b=curve.Value(curve.LastParameter());
        TopoDS_Vertex first,last;
        TopExp::Vertices(edge,first,last);
        if (first.IsNull() || last.IsNull() || !sameEnds(a,b,BRep_Tool::Pnt(first),BRep_Tool::Pnt(last))) return false;
        for (unsigned k=0; k<corners.size(); ++k)
            if (sameEnds(a,b,corners[k],corners[(k+1)%corners.size()])) seen|=1U<<k;
    }
    return seen==15;
}

std::string checkFreeEdge(const TopoDS_Edge& edge)
{
    const BRepAdaptor_Curve curve(edge);
    if (curve.GetType()!=GeomAbs_Line) return "wrong_free_edge_location";
    const auto a=curve.Value(curve.FirstParameter()), b=curve.Value(curve.LastParameter());
    const gp_Vec da(detachedOrigin,a), db(detachedOrigin,b), direction(detachedDirection);
    const double supportError=std::max(da.Crossed(direction).Magnitude(),db.Crossed(direction).Magnitude());
    const double low=std::min(da.Dot(direction),db.Dot(direction));
    const double high=std::max(da.Dot(direction),db.Dot(direction));
    std::cout << "free_edge interval=" << low << ',' << high << " support_error=" << supportError
              << " length=" << a.Distance(b) << '\n';
    if (supportError>eps) return "wrong_free_edge_location";
    if (std::abs(low+8)>eps || std::abs(high-8)>eps) return "wrong_free_edge_span";
    TopoDS_Vertex first,last;
    TopExp::Vertices(edge,first,last);
    return !first.IsNull() && !last.IsNull() && sameEnds(a,b,BRep_Tool::Pnt(first),BRep_Tool::Pnt(last))
         ? "pass" : "wrong_free_edge_endpoints";
}

std::string assess(const TopoDS_Shape& shape)
{
    if (!BRepCheck_Analyzer(shape).IsValid()) return "invalid";
    TopTools_IndexedMapOfShape faces, edges, owned, solids;
    TopExp::MapShapes(shape,TopAbs_FACE,faces);
    TopExp::MapShapes(shape,TopAbs_EDGE,edges);
    TopExp::MapShapes(shape,TopAbs_SOLID,solids);
    if (faces.Extent()!=4 || !solids.IsEmpty()) return "wrong_face_inventory";
    unsigned seen=0;
    double totalArea=0;
    for (int i=1; i<=faces.Extent(); ++i) {
        const auto face=TopoDS::Face(faces(i));
        totalArea+=area(face);
        TopExp::MapShapes(face,TopAbs_EDGE,owned);
        unsigned bit=0;
        for (unsigned index=0; index<2; ++index) {
            for (unsigned half=0; half<2; ++half)
                if (rectangle(face,index,half)) bit|=1U<<(2*index+half);
        }
        if (!(bit&seen)) seen|=bit;
    }
    const int freeCount=edges.Extent()-owned.Extent();
    std::cout << "partition faces=" << faces.Extent() << " area=" << totalArea
              << " region_mask=" << seen << " free_edges=" << freeCount << '\n';
    if (seen!=15) return "wrong_face_partition";
    if (freeCount!=1) return "wrong_free_edge_count";
    for (int i=1; i<=edges.Extent(); ++i)
        if (!owned.Contains(edges(i))) return checkFreeEdge(TopoDS::Edge(edges(i)));
    return "wrong_free_edge_count";
}
} // namespace

int main()
{
    try {
        const auto a=BRepBuilderAPI_MakeFace(plane(0),-10,10,-10,10).Face();
        const auto b=BRepBuilderAPI_MakeFace(plane(1),-10,10,-10,10).Face();
        const auto edge=detached();
        const double clearance=30-8*std::sin(10*rad)-10*std::sin(20*rad)-1.5;
        if (clearance<=0) throw std::runtime_error("detached edge not separated");
        std::cout << std::setprecision(17) << "z_clearance_after_edge_tolerance=" << clearance << '\n';
        BOPAlgo_Builder operation;
        operation.AddArgument(a);
        operation.AddArgument(b);
        operation.AddArgument(edge);
        operation.Perform();
        if (operation.ErrorStatus()!=0) throw std::runtime_error("General Fuse failed");
        const auto native=preserve("M28486","native",operation.Shape(),assess);
        const auto gold=preserve("M28486","healthy",reference(Fixture::Healthy),assess);
        const auto region=preserve("M28486","wrong-region",reference(Fixture::WrongRegion),assess);
        const auto moved=preserve("M28486","moved-edge",reference(Fixture::MovedEdge),assess);
        const auto truncated=preserve("M28486","shortened-edge",reference(Fixture::ShortenedEdge),assess);
        const auto missing=preserve("M28486","missing-edge",reference(Fixture::MissingEdge),assess);
        if (native!="pass" || gold!="pass" || region!="wrong_face_partition" ||
            moved!="wrong_free_edge_location" || truncated!="wrong_free_edge_span" || missing!="wrong_free_edge_count")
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
