#include "../2/case-evidence.hxx"
#include <Bnd_Box.hxx>
#include <BOPAlgo_BOP.hxx>
#include <BOPAlgo_PaveFiller.hxx>
#include <BOPAlgo_Section.hxx>
#include <BRepAdaptor_Curve.hxx>
#include <BRepAdaptor_Surface.hxx>
#include <BRepBndLib.hxx>
#include <BRepBuilderAPI_MakeEdge.hxx>
#include <BRepBuilderAPI_MakeFace.hxx>
#include <BRepBuilderAPI_MakeWire.hxx>
#include <BRepCheck_Analyzer.hxx>
#include <BRepClass3d_SolidClassifier.hxx>
#include <BRepGProp.hxx>
#include <BRepPrimAPI_MakeCylinder.hxx>
#include <BRepPrimAPI_MakePrism.hxx>
#include <GProp_GProps.hxx>
#include <TopExp.hxx>
#include <TopTools_IndexedMapOfShape.hxx>
#include <TopTools_ListOfShape.hxx>
#include <TopoDS.hxx>
#include <TopoDS_Face.hxx>
#include <TopoDS_Wire.hxx>
#include <gp_Circ.hxx>
#include <gp_Cylinder.hxx>
#include <gp_Pln.hxx>
#include <gp_Trsf.hxx>
#include <algorithm>
#include <array>
#include <cmath>

namespace {
const double pi = std::acos(-1.0);
constexpr double eps = 1e-6;
constexpr double outer = 75, inner = 65, length = 1000;
const double capArea = pi * (outer * outer - inner * inner);
const gp_Dir axis(0, 1, 0);

TopoDS_Wire ring(double x, double y, double radius)
{
    const gp_Circ circle(gp_Ax2(gp_Pnt(x, y, 0), axis), radius);
    return BRepBuilderAPI_MakeWire(BRepBuilderAPI_MakeEdge(circle).Edge()).Wire();
}

TopoDS_Shape tube(double boreX = 0, double baseY = 0, bool withBore = true)
{
    BRepBuilderAPI_MakeFace face(gp_Pln(gp_Pnt(0, baseY, 0), axis), ring(0, baseY, outer), true);
    if (withBore) face.Add(TopoDS::Wire(ring(boreX, baseY, inner).Reversed()));
    return BRepPrimAPI_MakePrism(face.Face(), gp_Vec(0, -length, 0), true, true).Shape();
}

TopoDS_Shape displacedCutter()
{
    gp_Trsf tilt, turn;
    tilt.SetRotation(gp_Ax1(gp_Pnt(0, 500, 0), gp_Dir(1, 0, 0)), -77 * pi / 180);
    turn.SetRotation(gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), pi);
    gp_Pnt root = gp_Pnt(50, 500, -2000).Transformed(tilt).Transformed(turn);
    root.Translate(gp_Vec(500, 0, 0));
    const gp_Dir direction = gp_Dir(0, 0, 1).Transformed(tilt).Transformed(turn);
    const double x1 = root.X() + 4000 * direction.X();
    const double xLower = std::min(root.X(), x1) - 50;
    std::cout << "analytic_cutter_x_lower=" << xLower << " gap=" << xLower - outer << '\n';
    if (std::abs(xLower - 400) > eps || xLower <= outer)
        throw std::runtime_error("cutter separation does not match the registered control");
    return BRepPrimAPI_MakeCylinder(gp_Ax2(root, direction), 50, 4000).Shape();
}

std::string cutterBounds(const TopoDS_Shape& shape)
{
    Bnd_Box bounds;
    BRepBndLib::Add(shape, bounds, false);
    double loX, loY, loZ, hiX, hiY, hiZ;
    bounds.Get(loX, loY, loZ, hiX, hiY, hiZ);
    std::cout << "brep_cutter_x_lower=" << loX << " upper=" << hiX << '\n';
    return loX > outer + eps ? "pass" : "cutter_not_separated";
}

std::string noSection(const TopoDS_Shape& shape)
{
    TopTools_IndexedMapOfShape edges, vertices, faces;
    TopExp::MapShapes(shape, TopAbs_EDGE, edges);
    TopExp::MapShapes(shape, TopAbs_VERTEX, vertices);
    TopExp::MapShapes(shape, TopAbs_FACE, faces);
    std::cout << "section edges=" << edges.Extent() << " vertices=" << vertices.Extent()
              << " faces=" << faces.Extent() << '\n';
    return edges.IsEmpty() && vertices.IsEmpty() && faces.IsEmpty() ? "pass" : "unexpected_section";
}

double area(const TopoDS_Face& face)
{
    GProp_GProps props;
    BRepGProp::SurfaceProperties(face, props);
    return props.Mass();
}

bool aligned(const gp_Dir& direction)
{
    return std::hypot(direction.X(), direction.Z()) <= eps;
}

unsigned radiusKind(double radius)
{
    if (std::abs(radius - outer) <= eps) return 1;
    if (std::abs(radius - inner) <= eps) return 2;
    return 0;
}

bool checkCap(const TopoDS_Face& face, double y)
{
    TopTools_IndexedMapOfShape edges;
    TopExp::MapShapes(face, TopAbs_EDGE, edges);
    if (edges.Extent() != 2 || std::abs(area(face) - capArea) > 1e-3) return false;
    unsigned seen = 0;
    for (int i = 1; i <= edges.Extent(); ++i) {
        const BRepAdaptor_Curve curve(TopoDS::Edge(edges(i)));
        if (curve.GetType() != GeomAbs_Circle
            || std::abs(curve.LastParameter() - curve.FirstParameter() - 2 * pi) > eps) return false;
        const auto circle = curve.Circle();
        if (circle.Location().Distance(gp_Pnt(0, y, 0)) > eps || !aligned(circle.Axis().Direction())) return false;
        seen |= radiusKind(circle.Radius());
    }
    return seen == 3;
}

bool material(const TopoDS_Shape& shape)
{
    BRepClass3d_SolidClassifier test(shape);
    for (const auto& p : std::array<gp_Pnt, 4>{
           gp_Pnt(70,-500,0),gp_Pnt(-70,-500,0),gp_Pnt(0,-500,70),gp_Pnt(0,-500,-70)}) {
        test.Perform(p, eps);
        if (test.State() != TopAbs_IN) return false;
    }
    for (const auto& p : std::array<gp_Pnt, 9>{
           gp_Pnt(0,-500,0),gp_Pnt(64,-500,0),gp_Pnt(-64,-500,0),gp_Pnt(0,-500,64),
           gp_Pnt(0,-500,-64),gp_Pnt(76,-500,0),gp_Pnt(0,-500,76),gp_Pnt(70,1,0),gp_Pnt(70,-1001,0)}) {
        test.Perform(p, eps);
        if (test.State() != TopAbs_OUT) return false;
    }
    return true;
}

std::string assess(const TopoDS_Shape& shape)
{
    if (!BRepCheck_Analyzer(shape).IsValid()) return "invalid";
    TopTools_IndexedMapOfShape solids, faces, allSolidsFaces;
    TopExp::MapShapes(shape, TopAbs_SOLID, solids);
    TopExp::MapShapes(shape, TopAbs_FACE, faces);
    GProp_GProps props;
    BRepGProp::VolumeProperties(shape, props);
    std::cout << "tube solids=" << solids.Extent() << " faces=" << faces.Extent()
              << " volume=" << props.Mass() << '\n';
    if (solids.Extent() != 1 || faces.Extent() != 4) return "wrong_inventory";
    TopExp::MapShapes(solids(1), TopAbs_FACE, allSolidsFaces);
    if (allSolidsFaces.Extent() != faces.Extent()) return "wrong_inventory";
    unsigned walls = 0, caps = 0;
    // Check the sidewalls before caps so a shifted bore reports its axis.
    for (int i = 1; i <= faces.Extent(); ++i) {
        const auto face = TopoDS::Face(faces(i));
        const BRepAdaptor_Surface surface(face);
        if (surface.GetType() == GeomAbs_Plane) continue;
        if (surface.GetType() != GeomAbs_Cylinder) return "wrong_wall_support";
        const auto cylinder = surface.Cylinder();
        const auto centre = cylinder.Location();
        std::cout << "wall radius=" << cylinder.Radius() << " x=" << centre.X()
                  << " z=" << centre.Z() << '\n';
        if (std::hypot(centre.X(), centre.Z()) > eps || !aligned(cylinder.Axis().Direction()))
            return "wrong_wall_axis";
        const unsigned type = radiusKind(cylinder.Radius());
        if (!type || (walls & type)) return "wrong_wall_radius";
        walls |= type;
        const double u = surface.FirstUParameter();
        const double y1 = surface.Value(u, surface.FirstVParameter()).Y();
        const double y2 = surface.Value(u, surface.LastVParameter()).Y();
        std::cout << "wall_span=" << std::min(y1,y2) << ',' << std::max(y1,y2) << '\n';
        if (std::abs(std::min(y1,y2)+length) > eps || std::abs(std::max(y1,y2)) > eps
            || std::abs(surface.LastUParameter() - u - 2*pi) > eps
            || std::abs(area(face) - 2*pi*cylinder.Radius()*length) > 1e-3)
            return "wrong_wall_span";
    }
    for (int i = 1; i <= faces.Extent(); ++i) {
        const auto face = TopoDS::Face(faces(i));
        const BRepAdaptor_Surface surface(face);
        if (surface.GetType() != GeomAbs_Plane) continue;
        const auto plane = surface.Plane();
        const double y = plane.Location().Y();
        const unsigned end = std::abs(y) <= eps ? 1 : (std::abs(y + length) <= eps ? 2 : 0);
        if (!end || (caps & end) || !aligned(plane.Axis().Direction()) || !checkCap(face, y))
            return "wrong_cap";
        caps |= end;
    }
    if (walls != 3 || caps != 3 || std::abs(props.Mass() - capArea * length) > 50) return "wrong_material";
    const bool witnesses = material(solids(1));
    std::cout << "material_witnesses=" << (witnesses ? "pass" : "fail") << '\n';
    return witnesses ? "pass" : "wrong_material";
}
} // namespace

int main()
{
    try {
        const auto input = tube(), tool = displacedCutter();
        const auto clearance = preserve("M24905", "cutter", tool, cutterBounds);
        if (clearance != "pass") return 1;
        TopTools_ListOfShape arguments;
        arguments.Append(input);
        arguments.Append(tool);
        BOPAlgo_PaveFiller filler;
        filler.SetArguments(arguments);
        filler.Perform();
        if (filler.HasErrors()) throw std::runtime_error("pave filler failed");
        BOPAlgo_BOP cut;
        cut.AddArgument(input);
        cut.AddTool(tool);
        cut.SetOperation(BOPAlgo_CUT);
        cut.PerformWithFiller(filler);
        BOPAlgo_Section section;
        section.SetArguments(arguments);
        section.PerformWithFiller(filler);
        if (cut.HasErrors() || section.HasErrors()) throw std::runtime_error("Cut or Section failed");
        const auto native = preserve("M24905", "native", cut.Shape(), assess);
        const auto healthy = preserve("M24905", "healthy", input, assess);
        const auto empty = preserve("M24905", "section", section.Shape(), noSection);
        const auto bore = preserve("M24905", "eccentric-bore", tube(2), assess);
        const auto shifted = preserve("M24905", "axial-shift", tube(0,25), assess);
        const auto filled = preserve("M24905", "filled-bore", tube(0,0,false), assess);
        if (native != "pass" || healthy != "pass" || empty != "pass" || bore != "wrong_wall_axis"
            || shifted != "wrong_wall_span" || filled != "wrong_inventory") return 1;
        std::cout << "TEST_DONE\n";
        return 0;
    } catch (const Standard_Failure& error) {
        std::cerr << error.GetMessageString() << '\n';
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
    }
    return 2;
}
