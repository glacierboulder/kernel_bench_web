#include "../2/case-evidence.hxx"
#include <BOPAlgo_PaveFiller.hxx>
#include <BOPDS_DS.hxx>
#include <BOPDS_Interf.hxx>
#include <BRepBuilderAPI_MakeEdge.hxx>
#include <BRepBuilderAPI_MakeFace.hxx>
#include <BRepBuilderAPI_MakeVertex.hxx>
#include <BRep_Tool.hxx>
#include <Geom_BezierCurve.hxx>
#include <TColgp_Array1OfPnt.hxx>
#include <TopExp.hxx>
#include <TopTools_IndexedMapOfShape.hxx>
#include <TopTools_ListOfShape.hxx>
#include <TopoDS.hxx>
#include <TopoDS_Compound.hxx>
#include <TopoDS_Edge.hxx>
#include <TopoDS_Vertex.hxx>
#include <gp_Pln.hxx>
#include <cmath>
#include <initializer_list>

namespace {
constexpr double depth=.05, eps=1e-6;
const double root=10*std::sqrt(depth);

TopoDS_Shape measured()
{
    TColgp_Array1OfPnt poles(1,3);
    poles(1)=gp_Pnt(-10,0,1-depth);
    poles(2)=gp_Pnt(0,0,-1-depth);
    poles(3)=gp_Pnt(10,0,1-depth);
    const Handle(Geom_BezierCurve) curve=new Geom_BezierCurve(poles);
    const auto edge=BRepBuilderAPI_MakeEdge(curve).Edge();
    BRep_Builder builder;
    builder.UpdateEdge(edge,.01);
    const auto face=BRepBuilderAPI_MakeFace(gp_Pln(gp_Pnt(0,0,0),gp_Dir(0,0,1)),-20,20,-20,20).Face();
    TopTools_ListOfShape arguments;
    arguments.Append(edge);
    arguments.Append(face);
    BOPAlgo_PaveFiller filler;
    filler.SetArguments(arguments);
    filler.Perform();
    if (filler.HasErrors()) throw std::runtime_error("pave filler failed");
    auto& data=*filler.PDS();
    const int edgeIndex=data.Index(edge), faceIndex=data.Index(face);
    if (edgeIndex<0 || faceIndex<0) throw std::runtime_error("edge/face index missing");
    TopoDS_Compound roots;
    builder.MakeCompound(roots);
    unsigned records=0, pointRecords=0;
    const auto& interferences=data.InterfEF();
    for (int i=0; i<interferences.Size(); ++i) {
        const auto& record=interferences(i);
        if (!((record.Index1()==edgeIndex && record.Index2()==faceIndex) ||
              (record.Index1()==faceIndex && record.Index2()==edgeIndex))) continue;
        ++records;
        int index=-1;
        if (record.CommonPart().Type()!=TopAbs_VERTEX || !record.HasIndexNew(index)) continue;
        const auto point=data.Shape(index);
        if (point.ShapeType()!=TopAbs_VERTEX) throw std::runtime_error("new EF shape is not a point");
        ++pointRecords;
        builder.Add(roots,point);
    }
    std::cout << "ef_records=" << records << " new_point_records=" << pointRecords << '\n';
    if (records!=2 || pointRecords!=2) throw std::runtime_error("normal EF records differ from the analytic roots");
    return roots;
}

TopoDS_Shape points(std::initializer_list<gp_Pnt> coordinates)
{
    BRep_Builder builder;
    TopoDS_Compound shape;
    builder.MakeCompound(shape);
    for (const auto& p : coordinates) builder.Add(shape,BRepBuilderAPI_MakeVertex(p).Vertex());
    return shape;
}

std::string assess(const TopoDS_Shape& shape)
{
    TopTools_IndexedMapOfShape vertices, edges;
    TopExp::MapShapes(shape,TopAbs_VERTEX,vertices);
    TopExp::MapShapes(shape,TopAbs_EDGE,edges);
    if (!edges.IsEmpty()) return "unexpected_root_topology";
    std::cout << "root_vertices=" << vertices.Extent() << '\n';
    unsigned seen=0;
    bool misplaced=false, duplicate=false;
    for (int i=1; i<=vertices.Extent(); ++i) {
        const auto p=BRep_Tool::Pnt(TopoDS::Vertex(vertices(i)));
        const double residual=p.X()*p.X()/100-depth-p.Z();
        std::cout << "root x=" << p.X() << " y=" << p.Y() << " z=" << p.Z()
                  << " parabola_residual=" << residual << '\n';
        const unsigned bit=p.Distance(gp_Pnt(-root,0,0))<=eps ? 1U
                          : (p.Distance(gp_Pnt(root,0,0))<=eps ? 2U : 0U);
        if (!bit) misplaced=true;
        else if (seen&bit) duplicate=true;
        seen|=bit;
    }
    if (misplaced) return "wrong_point_position";
    if (duplicate) return "duplicate_root";
    return seen==3 && vertices.Extent()==2 ? "pass" : "missing_root";
}
} // namespace

int main()
{
    try {
        std::cout << std::setprecision(17) << "analytic_roots=" << -root << ',' << root << '\n';
        const auto native=preserve("M31655","native",measured(),assess);
        const auto healthy=preserve("M31655","healthy",points({gp_Pnt(-root,0,0),gp_Pnt(root,0,0)}),assess);
        const auto missing=preserve("M31655","missing-root",points({gp_Pnt(root,0,0)}),assess);
        const auto duplicate=preserve("M31655","duplicate-root",points({gp_Pnt(root,0,0),gp_Pnt(root,0,0)}),assess);
        const auto shifted=preserve("M31655","shifted-roots",points({gp_Pnt(-root+.125,0,0),gp_Pnt(root+.125,0,0)}),assess);
        const auto lifted=preserve("M31655","off-plane",points({gp_Pnt(-root,0,0),gp_Pnt(root,0,.125)}),assess);
        if (native!="pass" || healthy!="pass" || missing!="missing_root" || duplicate!="duplicate_root"
            || shifted!="wrong_point_position" || lifted!="wrong_point_position") return 1;
        std::cout << "TEST_DONE\n";
        return 0;
    } catch (const Standard_Failure& error) {
        std::cerr << error.GetMessageString() << '\n';
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
    }
    return 2;
}
