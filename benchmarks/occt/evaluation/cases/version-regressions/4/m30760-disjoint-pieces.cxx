#include "../2/case-evidence.hxx"
#include <BRepAdaptor_Curve.hxx>
#include <BRepAdaptor_Surface.hxx>
#include <BRepAlgoAPI_Common.hxx>
#include <BRepAlgoAPI_Fuse.hxx>
#include <BRepBuilderAPI_MakeVertex.hxx>
#include <BRepCheck_Analyzer.hxx>
#include <BRepClass3d_SolidClassifier.hxx>
#include <BRepGProp.hxx>
#include <BRepPrimAPI_MakeBox.hxx>
#include <BRep_Tool.hxx>
#include <GProp_GProps.hxx>
#include <TopExp.hxx>
#include <TopTools_IndexedMapOfShape.hxx>
#include <TopoDS.hxx>
#include <TopoDS_Compound.hxx>
#include <TopoDS_Face.hxx>
#include <TopoDS_Vertex.hxx>
#include <gp_Pln.hxx>
#include <array>
#include <cmath>

namespace {
constexpr double eps=1e-6;

struct Box {
    gp_Pnt low;
    std::array<double,3> size;
    gp_Pnt centre() const { return low.Translated(gp_Vec(size[0]/2,size[1]/2,size[2]/2)); }
    double volume() const { return size[0]*size[1]*size[2]; }
    TopoDS_Shape make() const { return BRepPrimAPI_MakeBox(low,size[0],size[1],size[2]).Shape(); }
};

const std::array<Box,2> reference = {
    Box{gp_Pnt(0,0,0),{10,8,6}},
    Box{gp_Pnt(30,3,1),{6,7,5}}
};

TopoDS_Shape pair(const TopoDS_Shape& a,const TopoDS_Shape& b)
{
    BRep_Builder builder;
    TopoDS_Compound result;
    builder.MakeCompound(result);
    builder.Add(result,a);
    builder.Add(result,b);
    return result;
}

std::string empty(const TopoDS_Shape& shape)
{
    TopTools_IndexedMapOfShape solids, faces, edges, vertices;
    TopExp::MapShapes(shape,TopAbs_SOLID,solids);
    TopExp::MapShapes(shape,TopAbs_FACE,faces);
    TopExp::MapShapes(shape,TopAbs_EDGE,edges);
    TopExp::MapShapes(shape,TopAbs_VERTEX,vertices);
    std::cout << "common solids=" << solids.Extent() << " faces=" << faces.Extent()
              << " edges=" << edges.Extent() << " vertices=" << vertices.Extent() << '\n';
    return solids.IsEmpty() && faces.IsEmpty() && edges.IsEmpty() && vertices.IsEmpty() ? "pass" : "nonempty_common";
}

int corner(const gp_Pnt& p,const Box& box)
{
    int bits=0;
    for (int i=0; i<3; ++i) {
        const double delta=p.Coord(i+1)-box.low.Coord(i+1);
        if (std::abs(delta-box.size[i])<=eps) bits|=1<<i;
        else if (std::abs(delta)>eps) return -1;
    }
    return bits;
}

unsigned faceBit(const TopoDS_Face& face,const Box& box)
{
    const BRepAdaptor_Surface surface(face);
    if (surface.GetType()!=GeomAbs_Plane) return 0;
    const auto plane=surface.Plane();
    const auto normal=plane.Axis().Direction();
    int axis=0;
    for (int i=1; i<=3; ++i) {
        if (std::abs(normal.Coord(i))>eps) {
            if (axis || std::abs(std::abs(normal.Coord(i))-1)>eps) return 0;
            axis=i;
        }
    }
    if (!axis) return 0;
    const double delta=plane.Location().Coord(axis)-box.low.Coord(axis);
    const unsigned position=std::abs(delta)<=eps ? 1U
                            : (std::abs(delta-box.size[axis-1])<=eps ? 2U : 0U);
    if (!position) return 0;
    GProp_GProps measure;
    BRepGProp::SurfaceProperties(face,measure);
    if (std::abs(measure.Mass()-box.volume()/box.size[axis-1])>eps) return 0;
    return position << (2*(axis-1));
}

bool preservesBox(const TopoDS_Shape& shape,const Box& ref)
{
    TopTools_IndexedMapOfShape edges, vertices, faces;
    TopExp::MapShapes(shape,TopAbs_EDGE,edges);
    TopExp::MapShapes(shape,TopAbs_VERTEX,vertices);
    TopExp::MapShapes(shape,TopAbs_FACE,faces);
    if (edges.Extent()!=12 || vertices.Extent()!=8 || faces.Extent()!=6) return false;
    unsigned corners=0, planes=0;
    for (int i=1; i<=vertices.Extent(); ++i) {
        const int k=corner(BRep_Tool::Pnt(TopoDS::Vertex(vertices(i))),ref);
        if (k<0) return false;
        corners|=1U<<k;
    }
    for (int i=1; i<=faces.Extent(); ++i) planes|=faceBit(TopoDS::Face(faces(i)),ref);
    if (corners!=255 || planes!=63) return false;
    for (int i=1; i<=edges.Extent(); ++i) {
        const BRepAdaptor_Curve curve(TopoDS::Edge(edges(i)));
        if (curve.GetType()!=GeomAbs_Line) return false;
        const int a=corner(curve.Value(curve.FirstParameter()),ref);
        const int b=corner(curve.Value(curve.LastParameter()),ref);
        if (a<0 || b<0 || ((a^b)!=1 && (a^b)!=2 && (a^b)!=4)) return false;
    }
    BRepClass3d_SolidClassifier classifier(shape);
    classifier.Perform(ref.centre(),eps);
    if (classifier.State()!=TopAbs_IN) return false;
    const gp_Pnt gap(20,4,3);
    classifier.Perform(gap,eps);
    return classifier.State()==TopAbs_OUT;
}

std::string assess(const TopoDS_Shape& shape)
{
    if (!BRepCheck_Analyzer(shape).IsValid()) return "invalid";
    TopTools_IndexedMapOfShape solids, faces, owned;
    TopExp::MapShapes(shape,TopAbs_SOLID,solids);
    TopExp::MapShapes(shape,TopAbs_FACE,faces);
    if (solids.Extent()!=2 || faces.Extent()!=12) return "wrong_inventory";
    std::array<TopoDS_Shape,2> pieces;
    std::array<double,2> volumes{};
    std::array<gp_Pnt,2> centres;
    for (int i=1; i<=solids.Extent(); ++i) {
        GProp_GProps props;
        BRepGProp::VolumeProperties(solids(i),props);
        const auto c=props.CentreOfMass();
        const unsigned k=c.X()<20 ? 0 : 1;
        if (!pieces[k].IsNull()) return "wrong_inventory";
        pieces[k]=solids(i);
        volumes[k]=props.Mass();
        centres[k]=c;
        TopExp::MapShapes(solids(i),TopAbs_FACE,owned);
    }
    if (owned.Extent()!=faces.Extent()) return "wrong_inventory";
    for (unsigned k=0; k<pieces.size(); ++k) {
        std::cout << "piece " << k << " volume=" << volumes[k] << " centre=" << centres[k].X()
                  << ',' << centres[k].Y() << ',' << centres[k].Z() << '\n';
    }
    for (unsigned k=0; k<pieces.size(); ++k) {
        if (std::abs(volumes[k]-reference[k].volume())>eps) return "wrong_piece_volume";
        if (centres[k].Distance(reference[k].centre())>eps) return "wrong_piece_location";
        if (!preservesBox(pieces[k],reference[k])) return "wrong_piece_geometry";
    }
    return "pass";
}
} // namespace

int main()
{
    try {
        std::cout << "analytic_gap=" << reference[1].low.X()-reference[0].size[0] << '\n';
        const auto a=reference[0].make(), b=reference[1].make();
        BRepAlgoAPI_Common forward(a,b), reverse(b,a);
        BRepAlgoAPI_Fuse fuse(a,b);
        if (!forward.IsDone() || !reverse.IsDone() || !fuse.IsDone()
            || forward.HasErrors() || reverse.HasErrors() || fuse.HasErrors())
            throw std::runtime_error("Common or Fuse failed");
        const auto ab=preserve("M30760","common-ab",forward.Shape(),empty);
        const auto ba=preserve("M30760","common-ba",reverse.Shape(),empty);
        const auto spurious=preserve("M30760","phantom-solid",Box{gp_Pnt(15,2,2),{1,1,1}}.make(),empty);
        const auto contact=preserve("M30760","phantom-vertex",BRepBuilderAPI_MakeVertex(gp_Pnt(15,2,2)).Vertex(),empty);
        const auto result=preserve("M30760","native",fuse.Shape(),assess);
        const auto healthy=preserve("M30760","healthy",pair(a,b),assess);
        const auto shifted=preserve("M30760","shifted",pair(a,Box{gp_Pnt(30,5,1),reference[1].size}.make()),assess);
        const auto redistributed=preserve("M30760","redistributed",
            pair(Box{reference[0].low,{11.25,8,6}}.make(),Box{reference[1].low,{30.0/7,7,5}}.make()),assess);
        if (ab!="pass" || ba!="pass" || spurious!="nonempty_common" || contact!="nonempty_common"
            || result!="pass" || healthy!="pass" || shifted!="wrong_piece_location"
            || redistributed!="wrong_piece_volume") return 1;
        std::cout << "TEST_DONE\n";
        return 0;
    } catch (const Standard_Failure& error) {
        std::cerr << error.GetMessageString() << '\n';
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
    }
    return 2;
}
