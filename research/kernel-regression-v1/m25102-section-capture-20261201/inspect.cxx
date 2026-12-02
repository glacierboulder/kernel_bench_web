#include <BRepAdaptor_Curve.hxx>
#include <BRepCheck_Analyzer.hxx>
#include <BRepTools.hxx>
#include <BRep_Builder.hxx>
#include <BRep_Tool.hxx>
#include <TopExp.hxx>
#include <TopTools_IndexedMapOfShape.hxx>
#include <TopoDS.hxx>
#include <gp_Lin.hxx>

#include <cmath>
#include <iomanip>
#include <iostream>
#include <stdexcept>

static void jsonPoint(const gp_XYZ& p)
{
    std::cout << '[' << p.X() << ',' << p.Y() << ',' << p.Z() << ']';
}

int main(int argc, char** argv)
{
    try {
        if (argc != 2)
            throw std::runtime_error("expected one captured result BREP");
        BRep_Builder builder;
        TopoDS_Shape shape;
        if (!BRepTools::Read(shape, argv[1], builder) || shape.IsNull())
            throw std::runtime_error("cannot read the captured result");
        if (!BRepCheck_Analyzer(shape, true).IsValid())
            throw std::runtime_error("captured shape is invalid");
        TopTools_IndexedMapOfShape edges, vertices, faces, solids;
        TopExp::MapShapes(shape, TopAbs_EDGE, edges);
        TopExp::MapShapes(shape, TopAbs_VERTEX, vertices);
        TopExp::MapShapes(shape, TopAbs_FACE, faces);
        TopExp::MapShapes(shape, TopAbs_SOLID, solids);
        if (edges.Extent() != 1 || vertices.Extent() != 2 || faces.Extent() || solids.Extent())
            throw std::runtime_error("expected one edge and its two vertices");
        const TopoDS_Edge edge = TopoDS::Edge(edges(1));
        const BRepAdaptor_Curve curve(edge);
        if (curve.GetType() != GeomAbs_Line)
            throw std::runtime_error("the edge does not have straight-line support");
        const double first = curve.FirstParameter(), last = curve.LastParameter();
        if (!std::isfinite(first) || !std::isfinite(last) || first >= last)
            throw std::runtime_error("the edge lacks a finite positive interval");
        const gp_Lin line = curve.Line();
        std::cout << std::setprecision(17)
                  << "{\"valid\":true,\"edge_count\":1,\"vertex_count\":2,\"curve_type\":\"Line\","
                  << "\"parameter_range\":[" << first << ',' << last << "],\"support_origin\":";
        jsonPoint(line.Location().XYZ());
        std::cout << ",\"support_direction\":";
        jsonPoint(line.Direction().XYZ());
        std::cout << ",\"curve_endpoints\":[";
        jsonPoint(curve.Value(first).XYZ());
        std::cout << ',';
        jsonPoint(curve.Value(last).XYZ());
        std::cout << "],\"topological_vertices\":[";
        jsonPoint(BRep_Tool::Pnt(TopoDS::Vertex(vertices(1))).XYZ());
        std::cout << ',';
        jsonPoint(BRep_Tool::Pnt(TopoDS::Vertex(vertices(2))).XYZ());
        std::cout << "]}\n";
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
