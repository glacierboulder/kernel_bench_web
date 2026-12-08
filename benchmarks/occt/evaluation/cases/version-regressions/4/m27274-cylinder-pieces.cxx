#include "../2/case-evidence.hxx"
#include <BOPAlgo_Builder.hxx>
#include <BRepAdaptor_Curve.hxx>
#include <BRepAdaptor_Surface.hxx>
#include <BRepCheck_Analyzer.hxx>
#include <BRepClass3d_SolidClassifier.hxx>
#include <BRepGProp.hxx>
#include <BRepPrimAPI_MakeCylinder.hxx>
#include <GProp_GProps.hxx>
#include <TopExp.hxx>
#include <TopTools_IndexedMapOfShape.hxx>
#include <TopoDS.hxx>
#include <TopoDS_Compound.hxx>
#include <TopoDS_Face.hxx>
#include <gp_Circ.hxx>
#include <gp_Cylinder.hxx>
#include <gp_Lin.hxx>
#include <gp_Pln.hxx>
#include <algorithm>
#include <array>
#include <cmath>

namespace {
const double pi = std::acos(-1.0);
constexpr double eps = 1e-6;
constexpr double radius = 50, height = 145;

struct Cylinder {
    gp_Pnt base;
    gp_Dir axis;
    gp_Pnt axial(double h) const { return base.Translated(gp_Vec(axis)*h); }
    TopoDS_Shape make(double r=radius, double h=height) const
    {
        return BRepPrimAPI_MakeCylinder(gp_Ax2(base,axis), r,h).Shape();
    }
};

const std::array<Cylinder,2> reference = {
    Cylinder{gp_Pnt(0,0,0),gp_Dir(0,0,1)},
    Cylinder{gp_Pnt(300,0,0),gp_Dir(0,-1,1)}
};

TopoDS_Shape pair(const TopoDS_Shape& a, const TopoDS_Shape& b)
{
    BRep_Builder builder;
    TopoDS_Compound result;
    builder.MakeCompound(result);
    builder.Add(result,a);
    builder.Add(result,b);
    return result;
}

double area(const TopoDS_Face& face)
{
    GProp_GProps measures;
    BRepGProp::SurfaceProperties(face, measures);
    return measures.Mass();
}

bool parallel(const gp_Dir& a, const gp_Dir& b)
{
    return gp_Vec(a).Crossed(gp_Vec(b)).Magnitude() <= eps;
}

bool cap(const TopoDS_Face& face, const gp_Pnt& target, const gp_Dir& axis)
{
    TopTools_IndexedMapOfShape edges;
    TopExp::MapShapes(face, TopAbs_EDGE, edges);
    if (edges.Extent()!=1 || std::abs(area(face)-pi*radius*radius)>1e-3) return false;
    const BRepAdaptor_Curve curve(TopoDS::Edge(edges(1)));
    if (curve.GetType()!=GeomAbs_Circle
        || std::abs(curve.LastParameter()-curve.FirstParameter()-2*pi)>eps) return false;
    const auto round = curve.Circle();
    return round.Location().Distance(target)<=eps && parallel(round.Axis().Direction(),axis)
           && std::abs(round.Radius()-radius)<=eps;
}

bool witnesses(const TopoDS_Shape& solid, const Cylinder& expected)
{
    BRepClass3d_SolidClassifier classifier(solid);
    const gp_Vec radial(1,0,0);
    for (const double h : {1., height/2, height-1}) {
        for (const double offset : {-49., 0., 49.}) {
            classifier.Perform(expected.axial(h).Translated(radial*offset), eps);
            if (classifier.State()!=TopAbs_IN) return false;
        }
    }
    for (const auto& p : {expected.axial(-1), expected.axial(height+1),
                           expected.axial(height/2).Translated(radial*51),
                           expected.axial(height/2).Translated(radial*(-51))}) {
        classifier.Perform(p,eps);
        if (classifier.State()!=TopAbs_OUT) return false;
    }
    return true;
}

std::string solidGeometry(const TopoDS_Shape& solid, const Cylinder& expected)
{
    TopTools_IndexedMapOfShape faces;
    TopExp::MapShapes(solid, TopAbs_FACE, faces);
    if (faces.Extent()!=3) return "wrong_faces";
    int wall = 0;
    for (int i=1; i<=faces.Extent(); ++i) {
        if (BRepAdaptor_Surface(TopoDS::Face(faces(i))).GetType()!=GeomAbs_Cylinder) continue;
        if (wall) return "wrong_faces";
        wall=i;
    }
    if (!wall) return "wrong_faces";
    const auto face = TopoDS::Face(faces(wall));
    const BRepAdaptor_Surface surface(face);
    const auto actual = surface.Cylinder();
    const double axisError = gp_Lin(expected.base,expected.axis).Distance(actual.Location());
    const double u = surface.FirstUParameter();
    const auto axial = [&](double v) {
        return gp_Vec(expected.base,surface.Value(u,v)).Dot(gp_Vec(expected.axis));
    };
    const double a = axial(surface.FirstVParameter()), b = axial(surface.LastVParameter());
    std::cout << "cylinder radius=" << actual.Radius() << " axis_error=" << axisError
              << " axial=" << std::min(a,b) << ',' << std::max(a,b) << '\n';
    if (axisError>eps || !parallel(actual.Axis().Direction(),expected.axis)) return "wrong_axis";
    if (std::abs(actual.Radius()-radius)>eps) return "wrong_radius";
    if (std::abs(std::min(a,b))>eps || std::abs(std::max(a,b)-height)>eps
        || std::abs(surface.LastUParameter()-u-2*pi)>eps
        || std::abs(area(face)-2*pi*radius*height)>1e-3) return "wrong_span";
    unsigned ends = 0;
    for (int i=1; i<=faces.Extent(); ++i) {
        if (i==wall) continue;
        const auto endFace = TopoDS::Face(faces(i));
        const BRepAdaptor_Surface endSurface(endFace);
        if (endSurface.GetType()!=GeomAbs_Plane) return "wrong_caps";
        const auto plane = endSurface.Plane();
        if (!parallel(plane.Axis().Direction(),expected.axis)) return "wrong_caps";
        const unsigned end = plane.Distance(expected.base)<=eps ? 1U
                           : (plane.Distance(expected.axial(height))<=eps ? 2U : 0U);
        if (!end || (ends&end) || !cap(endFace,end==1 ? expected.base : expected.axial(height),expected.axis))
            return "wrong_caps";
        ends |= end;
    }
    const bool materials = ends==3 && witnesses(solid,expected);
    std::cout << "material_caps_and_witnesses=" << (materials ? "pass" : "fail") << '\n';
    return materials ? "pass" : "wrong_material";
}

std::string assess(const TopoDS_Shape& shape)
{
    if (!BRepCheck_Analyzer(shape).IsValid()) return "invalid";
    TopTools_IndexedMapOfShape solids, faces, owned;
    TopExp::MapShapes(shape,TopAbs_SOLID,solids);
    TopExp::MapShapes(shape,TopAbs_FACE,faces);
    std::cout << "inventory solids=" << solids.Extent() << " faces=" << faces.Extent() << '\n';
    if (solids.Extent()!=2 || faces.Extent()!=6) return "wrong_inventory";
    std::array<TopoDS_Shape,2> pieces;
    std::array<double,2> volumes{};
    std::array<gp_Pnt,2> centres;
    for (int i=1; i<=solids.Extent(); ++i) {
        GProp_GProps props;
        BRepGProp::VolumeProperties(solids(i),props);
        const auto c=props.CentreOfMass();
        const unsigned k=c.X()<150 ? 0 : 1;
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
        const auto verdict = solidGeometry(pieces[k],reference[k]);
        if (verdict!="pass") return verdict;
        if (std::abs(volumes[k]-pi*radius*radius*height)>1e-3
            || centres[k].Distance(reference[k].axial(height/2))>eps) return "wrong_material";
    }
    return "pass";
}
} // namespace

int main()
{
    try {
        // Both axes have zero x component. Their x envelopes are [-50,50] and [250,350].
        std::cout << "analytic_gap=200\n";
        const auto a=reference[0].make(), b=reference[1].make();
        BOPAlgo_Builder operation;
        operation.AddArgument(a);
        operation.AddArgument(b);
        operation.Perform();
        if (operation.ErrorStatus()!=0) throw std::runtime_error("General Fuse failed");
        const Cylinder displaced{gp_Pnt(325,0,0),reference[1].axis};
        const auto native = preserve("M27274","native",operation.Shape(),assess);
        const auto healthy = preserve("M27274","healthy",pair(a,b),assess);
        const auto moved = preserve("M27274","shifted",pair(a,displaced.make()),assess);
        const auto thick = preserve("M27274","wrong-dimensions",pair(a,reference[1].make(55,height*radius*radius/(55*55))),assess);
        const auto shortPiece = preserve("M27274","missing-material",pair(a,reference[1].make(radius,100)),assess);
        if (native!="pass" || healthy!="pass" || moved!="wrong_axis"
            || thick!="wrong_radius" || shortPiece!="wrong_span") return 1;
        std::cout << "TEST_DONE\n";
        return 0;
    } catch (const Standard_Failure& error) {
        std::cerr << error.GetMessageString() << '\n';
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
    }
    return 2;
}
