#include <BRepAdaptor_Curve.hxx>
#include <BRepAdaptor_Surface.hxx>
#include <BRepAlgoAPI_Section.hxx>
#include <BRepBuilderAPI_MakeEdge.hxx>
#include <BRepBuilderAPI_MakeFace.hxx>
#include <BRepCheck_Analyzer.hxx>
#include <BRepTools.hxx>
#include <BRep_Builder.hxx>
#include <BRep_Tool.hxx>
#include <Geom2dAdaptor_Curve.hxx>
#include <Geom2d_BSplineCurve.hxx>
#include <Geom2d_Line.hxx>
#include <Standard_Failure.hxx>
#include <TopExp.hxx>
#include <TopTools_IndexedMapOfShape.hxx>
#include <TopoDS.hxx>
#include <TopoDS_Compound.hxx>
#include <TopoDS_Edge.hxx>
#include <TopoDS_Face.hxx>
#include <TopoDS_Iterator.hxx>
#include <TopoDS_Vertex.hxx>
#include <gp_Ax2.hxx>
#include <gp_Ax3.hxx>
#include <gp_Circ.hxx>
#include <gp_Cylinder.hxx>
#include <gp_Sphere.hxx>

#include <algorithm>
#include <cmath>
#include <filesystem>
#include <iomanip>
#include <iostream>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

namespace {
const double turn = 2 * std::acos(-1.0);
const double latitude = std::atan2(4.0, 3.0);
const gp_Pnt center(0, 0, 4);
const gp_Dir zAxis(0, 0, 1);
const gp_Dir xAxis(1, 0, 0);
constexpr double radius = 3;
constexpr double positionLimit = 1e-6;
constexpr double angleLimit = 1e-8;

struct Surfaces {
    TopoDS_Face sphere;
    TopoDS_Face cylinder;
};

TopoDS_Shape nativeSection(const Surfaces& faces)
{
    BRepAlgoAPI_Section section(faces.sphere, faces.cylinder, Standard_False);
    section.ComputePCurveOn1(Standard_True);
    section.ComputePCurveOn2(Standard_True);
    section.Approximation(Standard_False);
    section.Build();
    if (!section.IsDone()) throw std::runtime_error("ordinary Section did not complete");
    return section.Shape();
}

TopoDS_Edge control(const Surfaces& faces, const gp_Pnt& origin = center, double span = turn,
                    double spherePhase = 0, double cylinderPhase = 0, double sphereV = latitude)
{
    const gp_Circ analytic(gp_Ax2(origin, zAxis, xAxis), radius);
    TopoDS_Edge edge = BRepBuilderAPI_MakeEdge(analytic, 0, span).Edge();
    const gp_Dir2d alongU(1, 0);
    const Handle(Geom2d_Line) sphereUV = new Geom2d_Line(gp_Pnt2d(spherePhase, sphereV), alongU);
    const Handle(Geom2d_Line) cylinderUV = new Geom2d_Line(gp_Pnt2d(cylinderPhase, 4), alongU);
    BRep_Builder builder;
    builder.UpdateEdge(edge, sphereUV, faces.sphere, 1e-7);
    builder.UpdateEdge(edge, cylinderUV, faces.cylinder, 1e-7);
    builder.Range(edge, faces.sphere, 0, span);
    builder.Range(edge, faces.cylinder, 0, span);
    builder.SameParameter(edge, Standard_True);
    builder.SameRange(edge, Standard_True);
    return edge;
}

bool correctFrame(const gp_Ax3& frame)
{
    return frame.Location().Distance(gp_Pnt(0, 0, 0)) <= positionLimit
        && frame.Direction().IsEqual(zAxis, angleLimit) && frame.XDirection().IsEqual(xAxis, angleLimit)
        && frame.YDirection().IsEqual(gp_Dir(0, 1, 0), angleLimit);
}

bool qualifiedFaces(const Surfaces& faces)
{
    const BRepAdaptor_Surface sphere(faces.sphere), cylinder(faces.cylinder);
    if (sphere.GetType() != GeomAbs_Sphere || cylinder.GetType() != GeomAbs_Cylinder) return false;
    const auto s = sphere.Sphere();
    const auto c = cylinder.Cylinder();
    std::cout << "faces sphere_radius=" << s.Radius() << " sphere_v=" << sphere.FirstVParameter()
              << ',' << sphere.LastVParameter() << " cylinder_radius=" << c.Radius()
              << " cylinder_v=" << cylinder.FirstVParameter() << ',' << cylinder.LastVParameter() << '\n';
    return correctFrame(s.Position()) && correctFrame(c.Position())
        && std::abs(s.Radius()-5) <= positionLimit && std::abs(c.Radius()-radius) <= positionLimit
        && latitude > sphere.FirstVParameter() && latitude < sphere.LastVParameter()
        && sphere.FirstVParameter() > -turn/4 && sphere.LastVParameter() < turn/4
        && std::abs(cylinder.FirstVParameter()-3) <= positionLimit
        && std::abs(cylinder.LastVParameter()-4.5) <= positionLimit
        && std::abs(sphere.LastUParameter()-sphere.FirstUParameter()-turn) <= angleLimit
        && std::abs(cylinder.LastUParameter()-cylinder.FirstUParameter()-turn) <= angleLimit;
}

struct UVResult {
    bool certified = false;
    double bound = 0;
    double first = 0;
    double last = 0;
    double middle = 0;
};

UVResult checkUV(const TopoDS_Edge& edge, const TopoDS_Face& face, const BRepAdaptor_Curve& curve,
                 double first, double last, double phase, double sign, double vExpected, double vLipschitz)
{
    double uvFirst = 0, uvLast = 0;
    const Handle(Geom2d_Curve) uv = BRep_Tool::CurveOnSurface(edge, face, uvFirst, uvLast);
    if (uv.IsNull() || std::abs(uvFirst-first) > angleLimit || std::abs(uvLast-last) > angleLimit) return {};
    const Geom2dAdaptor_Curve adaptor(uv, uvFirst, uvLast);
    std::vector<double> breaks{first, last};
    if (adaptor.GetType() == GeomAbs_BSplineCurve) {
        const auto spline = adaptor.BSpline();
        if (spline->Degree() != 1 || spline->IsRational()) return {};
        for (int i = 1; i <= spline->NbKnots(); ++i) {
            const double t = spline->Knot(i);
            if (t > first && t < last) breaks.push_back(t);
        }
    } else if (adaptor.GetType() != GeomAbs_Line) {
        return {};
    }

    // On each affine interval, both parameter errors are bounded at its ends.
    const double angleStart = phase + sign*first;
    const double wrap = std::round((uv->Value(first).X()-angleStart)/turn)*turn;
    double angularError = 0, vError = 0;
    for (const double t : breaks) {
        const auto p = uv->Value(t);
        angularError = std::max(angularError, std::abs(p.X()-wrap-angleStart-sign*(t-first)));
        vError = std::max(vError, std::abs(p.Y()-vExpected));
    }
    const auto surface = BRepAdaptor_Surface(face);
    const auto deviation = [&](double t) {
        const auto p = uv->Value(t);
        return curve.Value(t).Distance(surface.Value(p.X(), p.Y()));
    };
    const auto circle = curve.Circle();
    const gp_Vec idealX(std::cos(phase), std::sin(phase), 0);
    const gp_Vec idealY(-sign*std::sin(phase), sign*std::cos(phase), 0);
    const double frameError = (gp_Vec(circle.XAxis().Direction())-idealX).Magnitude()
        + (gp_Vec(circle.YAxis().Direction())-idealY).Magnitude();
    const double supportError = circle.Location().Distance(center) + std::abs(circle.Radius()-radius)
        + circle.Radius()*frameError;
    return {true, radius*angularError + vLipschitz*vError + supportError,
            deviation(first), deviation(last), deviation((first+last)/2)};
}

void describeUV(const char* side, const UVResult& measure)
{
    std::cout << "uv " << side << " certified=" << measure.certified << " bound=" << measure.bound
              << " first=" << measure.first << " last=" << measure.last << " middle=" << measure.middle << '\n';
}

std::string assess(const TopoDS_Shape& result, const Surfaces& faces)
{
    if (!qualifiedFaces(faces)) return "unqualified_input";
    TopTools_IndexedMapOfShape edges, vertices, outputFaces;
    TopExp::MapShapes(result, TopAbs_EDGE, edges);
    TopExp::MapShapes(result, TopAbs_VERTEX, vertices);
    TopExp::MapShapes(result, TopAbs_FACE, outputFaces);
    if (outputFaces.Extent() != 0) return "wrong_section_topology";
    std::vector<std::pair<double,double>> coverage;
    std::vector<int> degree(vertices.Extent(), 0);
    bool unsupportedUV = false, wrongSphere = false, wrongCylinder = false, wrongEndpoints = false;
    double rangeSum = 0;
    for (int i = 1; i <= edges.Extent(); ++i) {
        const auto edge = TopoDS::Edge(edges(i).Oriented(TopAbs_FORWARD));
        const BRepAdaptor_Curve curve(edge);
        if (curve.GetType() != GeomAbs_Circle) return "wrong_circle_support";
        const auto circle = curve.Circle();
        const auto normal = circle.Axis().Direction();
        const double first = curve.FirstParameter(), last = curve.LastParameter(), span = last-first;
        const double sign = normal.Z() > 0 ? 1 : -1;
        std::cout << "circle center=" << circle.Location().X() << ',' << circle.Location().Y()
                  << ',' << circle.Location().Z() << " radius=" << circle.Radius()
                  << " normal_z=" << normal.Z() << " span=" << span << '\n';
        if (circle.Location().Distance(center) > positionLimit || std::abs(circle.Radius()-radius) > positionLimit
            || normal.Angle(sign > 0 ? zAxis : zAxis.Reversed()) > angleLimit) return "wrong_circle_position";
        if (span <= angleLimit || span > turn+angleLimit) return "wrong_angle_range";
        rangeSum += span;
        const auto a = curve.Value(first), b = curve.Value(last);
        const auto x = circle.XAxis().Direction();
        const double phase = std::atan2(x.Y(), x.X());
        const double low = phase + (sign > 0 ? first : -last);
        double begin = low-turn*std::floor(low/turn);
        if (begin >= turn-angleLimit) begin = 0;
        const double end = begin+span;
        coverage.emplace_back(begin, std::min(end, turn));
        if (end > turn+angleLimit) coverage.emplace_back(0, end-turn);
        const auto sphere = checkUV(edge, faces.sphere, curve, first, last, phase, sign, latitude, 5);
        const auto cylinder = checkUV(edge, faces.cylinder, curve, first, last, phase, sign, 4, 1);
        describeUV("sphere", sphere);
        describeUV("cylinder", cylinder);
        unsupportedUV |= !sphere.certified || !cylinder.certified
            || sphere.bound > positionLimit || cylinder.bound > positionLimit;
        wrongSphere |= std::max({sphere.first, sphere.last, sphere.middle}) > positionLimit;
        wrongCylinder |= std::max({cylinder.first, cylinder.last, cylinder.middle}) > positionLimit;
        TopoDS_Vertex u, v;
        TopExp::Vertices(edge, u, v);
        if (u.IsNull() || v.IsNull() || BRep_Tool::Pnt(u).Distance(a) > positionLimit
            || BRep_Tool::Pnt(v).Distance(b) > positionLimit) {
            wrongEndpoints = true;
        } else {
            ++degree.at(vertices.FindIndex(u)-1);
            ++degree.at(vertices.FindIndex(v)-1);
        }
    }
    std::sort(coverage.begin(), coverage.end());
    std::cout << "coverage edges=" << edges.Extent() << " vertices=" << vertices.Extent()
              << " angle_sum=" << rangeSum << " length=" << radius*rangeSum << '\n';
    double end = 0;
    for (const auto& span : coverage) {
        if (span.first > end+angleLimit) return "incomplete_circle";
        if (span.first < end-angleLimit) return "overlapping_circle";
        end = span.second;
    }
    if (std::abs(end-turn) > angleLimit) return "incomplete_circle";
    if (wrongSphere) return "wrong_sphere_uv";
    if (wrongCylinder) return "wrong_cylinder_uv";
    if (unsupportedUV) return "uv_inconclusive";
    if (wrongEndpoints || std::any_of(degree.begin(), degree.end(), [](int count) { return count != 2; })) {
        return "disconnected_circle";
    }
    return BRepCheck_Analyzer(result).IsValid() ? "pass" : "invalid_section";
}

std::string preserve(const char* role, const Surfaces& original, const TopoDS_Shape& output)
{
    BRep_Builder builder;
    TopoDS_Compound package;
    builder.MakeCompound(package);
    builder.Add(package, original.sphere);
    builder.Add(package, original.cylinder);
    builder.Add(package, output);
    const auto path = std::string("/workspace/output/M27431-") + role + ".brep";
    TopoDS_Shape stored;
    if (!BRepTools::Write(package, path.c_str()) || !BRepTools::Read(stored, path.c_str(), builder)) {
        throw std::runtime_error("synthetic section BREP round trip failed");
    }
    TopoDS_Iterator children(stored);
    const auto sphere = TopoDS::Face(children.Value());
    children.Next();
    const auto cylinder = TopoDS::Face(children.Value());
    children.Next();
    std::cout << "role " << role << '\n';
    const auto verdict = assess(children.Value(), {sphere, cylinder});
    std::cout << "verdict " << role << ' ' << verdict << '\n';
    return verdict;
}
} // namespace

int main()
{
    try {
        std::filesystem::create_directories("/workspace/output");
        std::cout << std::setprecision(17);
        const gp_Ax3 frame(gp_Pnt(0,0,0), zAxis, xAxis);
        const Surfaces faces{
            BRepBuilderAPI_MakeFace(gp_Sphere(frame, 5), 0, turn, -1.2, 1.2).Face(),
            BRepBuilderAPI_MakeFace(gp_Cylinder(frame, radius), 0, turn, 3, 4.5).Face(),
        };
        const auto native = preserve("native", faces, nativeSection(faces));
        const auto exact = preserve("complete", faces, control(faces));
        const auto periodic = preserve("periodic-uv-equivalent", faces, control(faces, center, turn, turn, -turn));
        const auto shifted = preserve("offset-circle", faces, control(faces, gp_Pnt(.25, 0, 4)));
        const auto wrongSphere = preserve("wrong-sphere-latitude", faces,
                                          control(faces, center, turn, 0, 0, std::atan2(3.0, 4.0)));
        const auto wrongCylinder = preserve("wrong-cylinder-phase", faces, control(faces, center, turn, 0, turn/4));
        const auto missing = preserve("missing-quarter", faces, control(faces, center, 3*turn/4));
        if (native != "pass" || exact != "pass" || periodic != "pass" || shifted != "wrong_circle_position"
            || wrongSphere != "wrong_sphere_uv" || wrongCylinder != "wrong_cylinder_uv"
            || missing != "incomplete_circle") return 1;
        std::cout << "TEST_DONE\n";
        return 0;
    } catch (const Standard_Failure& error) {
        std::cerr << error.GetMessageString() << '\n';
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
    }
    return 2;
}
