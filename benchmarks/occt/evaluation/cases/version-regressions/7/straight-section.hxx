#pragma once

#include <BOPAlgo_PaveFiller.hxx>
#include <BOPAlgo_Section.hxx>
#include <BRepAdaptor_Curve.hxx>
#include <BRepBuilderAPI_MakeEdge.hxx>
#include <BRepCheck_Analyzer.hxx>
#include <BRepGProp.hxx>
#include <BRep_Tool.hxx>
#include <GProp_GProps.hxx>
#include <TopExp.hxx>
#include <TopTools_IndexedMapOfShape.hxx>
#include <TopTools_ListOfShape.hxx>
#include <TopoDS.hxx>
#include <TopoDS_Edge.hxx>
#include <TopoDS_Vertex.hxx>
#include <gp_Lin.hxx>
#include <gp_Vec.hxx>

#include <algorithm>
#include <cmath>
#include <iostream>
#include <set>
#include <stdexcept>
#include <utility>
#include <vector>

namespace straight_section {
constexpr double limit = 1e-7;

struct Span {
    gp_Pnt begin;
    gp_Pnt end;
};

inline TopoDS_Shape section(const TopoDS_Shape& first, const TopoDS_Shape& second)
{
    TopTools_ListOfShape arguments;
    arguments.Append(first);
    arguments.Append(second);
    BOPAlgo_PaveFiller filler;
    filler.SetArguments(arguments);
    filler.Perform();
    if (filler.ErrorStatus() != 0) throw std::runtime_error("PaveFiller returned an error");
    BOPAlgo_Section section;
    section.SetArguments(arguments);
    section.PerformWithFiller(filler);
    if (section.ErrorStatus() != 0) throw std::runtime_error("Section returned an error");
    return section.Shape();
}

struct Piece {
    double begin;
    double end;
    int first;
    int last;
};

inline double signedDistance(const gp_Pnt& origin, const gp_Dir& dir, const gp_Pnt& point)
{
    return gp_Vec(origin, point).Dot(gp_Vec(dir));
}

inline std::string assess(const TopoDS_Shape& shape, const std::vector<Span>& expected)
{
    TopTools_IndexedMapOfShape edges, vertices, faces;
    TopExp::MapShapes(shape, TopAbs_EDGE, edges);
    TopExp::MapShapes(shape, TopAbs_VERTEX, vertices);
    TopExp::MapShapes(shape, TopAbs_FACE, faces);
    GProp_GProps length;
    BRepGProp::LinearProperties(shape, length);
    std::cout << "section faces=" << faces.Extent() << " edges=" << edges.Extent()
              << " vertices=" << vertices.Extent() << " length=" << length.Mass() << '\n';
    if (!BRepCheck_Analyzer(shape).IsValid() || faces.Extent() != 0) return "invalid_section";
    if (expected.empty()) {
        return edges.Extent() == 0 && vertices.Extent() == 0 ? "pass" : "unexpected_intersection";
    }

    std::vector<std::vector<Piece>> pieces(expected.size());
    std::set<int> usedVertices;
    bool wrongSupport = false;
    bool wrongEndpoints = false;
    for (int i = 1; i <= edges.Extent(); ++i) {
        const auto edge = TopoDS::Edge(edges(i).Oriented(TopAbs_FORWARD));
        const BRepAdaptor_Curve curve(edge);
        const auto a = curve.Value(curve.FirstParameter());
        const auto b = curve.Value(curve.LastParameter());
        std::cout << "edge " << a.X() << ',' << a.Y() << ',' << a.Z()
                  << ' ' << b.X() << ',' << b.Y() << ',' << b.Z() << '\n';

        std::size_t j = 0;
        for (; j < expected.size(); ++j) {
            const auto& span = expected[j];
            const gp_Lin support(span.begin, gp_Dir(gp_Vec(span.begin, span.end)));
            if (curve.GetType() == GeomAbs_Line && a.Distance(b) > limit
                && support.Distance(a) <= limit && support.Distance(b) <= limit) {
                break;
            }
        }
        if (j == expected.size()) {
            wrongSupport = true;
            continue;
        }

        TopoDS_Vertex first, last;
        TopExp::Vertices(edge, first, last);
        if (first.IsNull() || last.IsNull() || BRep_Tool::Pnt(first).Distance(a) > limit
            || BRep_Tool::Pnt(last).Distance(b) > limit) {
            wrongEndpoints = true;
            continue;
        }
        const auto& span = expected[j];
        const gp_Dir direction(gp_Vec(span.begin, span.end));
        Piece piece{signedDistance(span.begin, direction, a), signedDistance(span.begin, direction, b),
                    vertices.FindIndex(first), vertices.FindIndex(last)};
        usedVertices.insert(piece.first);
        usedVertices.insert(piece.last);
        if (piece.begin > piece.end) {
            std::swap(piece.begin, piece.end);
            std::swap(piece.first, piece.last);
        }
        pieces[j].push_back(piece);
    }
    if (wrongSupport) return "wrong_support";
    if (wrongEndpoints) return "wrong_endpoints";
    if (usedVertices.size() != static_cast<std::size_t>(vertices.Extent())) return "disconnected";

    bool disconnected = false;
    std::vector<std::pair<gp_Pnt, int>> corners;
    for (std::size_t j = 0; j < expected.size(); ++j) {
        auto& parts = pieces[j];
        std::sort(parts.begin(), parts.end(), [](const Piece& a, const Piece& b) { return a.begin < b.begin; });
        const auto& span = expected[j];
        const double size = span.begin.Distance(span.end);
        double covered = 0;
        for (std::size_t i = 0; i < parts.size(); ++i) {
            const auto& part = parts[i];
            if (part.begin < -limit || part.end > size + limit) return "outside_trim";
            if (part.begin > covered + limit) return "incomplete_coverage";
            if (part.begin < covered - limit) return "overlapping_coverage";
            if (i != 0 && parts[i - 1].last != part.first) disconnected = true;
            covered = part.end;
        }
        if (std::abs(covered - size) > limit) return "incomplete_coverage";
        corners.emplace_back(span.begin, parts.front().first);
        corners.emplace_back(span.end, parts.back().last);
    }
    for (std::size_t i = 0; i < corners.size(); ++i) {
        for (std::size_t j = i + 1; j < corners.size(); ++j) {
            if (corners[i].first.Distance(corners[j].first) <= limit && corners[i].second != corners[j].second) {
                disconnected = true;
            }
        }
    }
    return disconnected ? "disconnected" : "pass";
}
} // namespace straight_section
