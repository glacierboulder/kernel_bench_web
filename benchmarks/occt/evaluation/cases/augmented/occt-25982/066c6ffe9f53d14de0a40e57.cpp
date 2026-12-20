#include <BOPAlgo_Builder.hxx>
#include <BOPAlgo_PaveFiller.hxx>
#include <BOPCol_ListOfShape.hxx>
#include <BRepBuilderAPI_Copy.hxx>
#include <BRepBuilderAPI_Transform.hxx>
#include <BRepGProp.hxx>
#include <BRepTools.hxx>
#include <BRep_Builder.hxx>
#include <GProp_GProps.hxx>
#include <TopExp.hxx>
#include <TopTools_IndexedMapOfShape.hxx>
#include <gp_Ax1.hxx>
#include <gp_Ax2.hxx>
#include <gp_Pnt.hxx>
#include <gp_Trsf.hxx>
#include <gp_Vec.hxx>
#include <cmath>
#include <iomanip>
#include <iostream>

static TopoDS_Shape fourthFace(const TopoDS_Shape& source) {
    TopTools_IndexedMapOfShape faces;
    TopExp::MapShapes(source, TopAbs_FACE, faces);
    if (faces.Extent() < 4) throw std::runtime_error("model has fewer than four faces");
    return faces(4);
}

int main(int argc, char** argv) {
    if (argc != 2) return 2;
    TopoDS_Shape source;
    BRep_Builder reader;
    if (!BRepTools::Read(source, argv[1], reader)) return 2;
    TopTools_IndexedMapOfShape inputFaces;
    TopExp::MapShapes(source, TopAbs_FACE, inputFaces);
    if (inputFaces.Extent() < 4) return 2;
    std::cout << "KF_CPP_INPUT_VALID true\n";

    BRepBuilderAPI_Copy copy(source);
    gp_Trsf mirror;
    mirror.SetMirror(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(1, 0, 0)));
    TopoDS_Shape mirrored = BRepBuilderAPI_Transform(copy.Shape(), mirror).Shape();

    gp_Trsf rotation;
    rotation.SetRotation(gp_Ax1(gp_Pnt(4, -1, 2), gp_Dir(1, 2, 3)), 0.7);
    TopoDS_Shape left = BRepBuilderAPI_Transform(fourthFace(source), rotation).Shape();
    TopoDS_Shape right = BRepBuilderAPI_Transform(fourthFace(mirrored), rotation).Shape();

    BOPCol_ListOfShape args;
    args.Append(left);
    args.Append(right);
    BOPAlgo_PaveFiller filler;
    filler.SetArguments(args);
    filler.SetRunParallel(Standard_False);
    filler.Perform();
    if (filler.ErrorStatus()) return 2;
    BOPAlgo_Builder builder;
    builder.AddArgument(left);
    builder.AddArgument(right);
    builder.SetRunParallel(Standard_False);
    builder.PerformWithFiller(filler);
    if (builder.ErrorStatus()) return 2;
    TopoDS_Shape result = builder.Shape();

    const TopAbs_ShapeEnum types[] = {TopAbs_VERTEX, TopAbs_EDGE, TopAbs_WIRE,
                                      TopAbs_FACE, TopAbs_SHELL, TopAbs_SOLID};
    const char* suffixes[] = {"v", "e", "w", "f", "shells", "solids"};
    for (int i = 0; i < 6; ++i) {
        TopTools_IndexedMapOfShape map;
        TopExp::MapShapes(result, types[i], map);
        std::cout << "KF_CPP_OBSERVATION rot_" << suffixes[i] << " " << map.Extent() << "\n";
    }
    GProp_GProps props;
    BRepGProp::SurfaceProperties(result, props);
    std::cout << std::setprecision(15)
              << "KF_CPP_OBSERVATION rot_area " << props.Mass() << "\n";
    std::cout << "KF_CPP_COMPLETE\n";
    return 0;
}
