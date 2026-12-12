#include <BRep_Builder.hxx>
#include <BRepTools.hxx>
#include <BRepCheck_Analyzer.hxx>
#include <BRepGProp.hxx>
#include <GProp_GProps.hxx>
#include <BRepAlgoAPI_Cut.hxx>
#include <BOPAlgo_PaveFiller.hxx>
#include <NCollection_IncAllocator.hxx>
#include <BRepPrimAPI_MakeBox.hxx>
#include <BRepBuilderAPI_Transform.hxx>
#include <gp_Trsf.hxx>
#include <gp_Ax1.hxx>
#include <gp_Pnt.hxx>
#include <gp_Dir.hxx>
#include <gp_Vec.hxx>
#include <TopExp.hxx>
#include <TopTools_IndexedMapOfShape.hxx>
#include <TopoDS_Compound.hxx>
#include <TopoDS_Shape.hxx>
#include <TopAbs_ShapeEnum.hxx>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <string>

static int count(const TopoDS_Shape& s, TopAbs_ShapeEnum kind) {
    TopTools_IndexedMapOfShape all;
    TopExp::MapShapes(s, kind, all);
    return all.Extent();
}

static void observe(const char* name, double value) {
    std::cout << std::setprecision(17) << "KF_CPP_OBSERVATION " << name << " " << value << "\n";
}

static void observeBool(const char* name, bool value) {
    std::cout << "KF_CPP_OBSERVATION " << name << " " << (value ? "true" : "false") << "\n";
}

static void measure(const char* prefix, const TopoDS_Shape& s) {
    GProp_GProps sprops;
    BRepGProp::SurfaceProperties(s, sprops);
    observe((std::string(prefix) + "_area").c_str(), sprops.Mass());
    GProp_GProps vprops;
    BRepGProp::VolumeProperties(s, vprops);
    observe((std::string(prefix) + "_volume").c_str(), vprops.Mass());
    observe((std::string(prefix) + "_vertices").c_str(), count(s, TopAbs_VERTEX));
    observe((std::string(prefix) + "_edges").c_str(), count(s, TopAbs_EDGE));
    observe((std::string(prefix) + "_faces").c_str(), count(s, TopAbs_FACE));
    observe((std::string(prefix) + "_shells").c_str(), count(s, TopAbs_SHELL));
    observe((std::string(prefix) + "_solids").c_str(), count(s, TopAbs_SOLID));
    observeBool((std::string(prefix) + "_valid").c_str(), BRepCheck_Analyzer(s).IsValid());
}

int main(int argc, char** argv) {
    if (argc != 3) return 2;
    TopoDS_Shape a, b;
    BRep_Builder builder;
    if (!BRepTools::Read(a, argv[1], builder) ||
        !BRepTools::Read(b, argv[2], builder)) return 2;

    // Nest both operands inside one-child compounds without changing their geometry.
    TopoDS_Compound ai;
    builder.MakeCompound(ai);
    builder.Add(ai, a);
    TopoDS_Compound ao;
    builder.MakeCompound(ao);
    builder.Add(ao, ai);
    a = ao;
    TopoDS_Compound bi;
    builder.MakeCompound(bi);
    builder.Add(bi, b);
    TopoDS_Compound bo;
    builder.MakeCompound(bo);
    builder.Add(bo, bi);
    b = bo;

    const bool inputValid = !a.IsNull() && !b.IsNull() &&
        BRepCheck_Analyzer(a).IsValid() && BRepCheck_Analyzer(b).IsValid();
    std::cout << "KF_CPP_INPUT_VALID " << (inputValid ? "true" : "false") << "\n";
    if (!inputValid) {
        std::cout << "KF_CPP_COMPLETE\n";
        return 0;
    }

    BOPCol_ListOfShape args;
    args.Append(a);
    args.Append(b);
    Handle(NCollection_BaseAllocator) mem = new NCollection_IncAllocator;
    BOPAlgo_PaveFiller pf(mem);
    pf.SetArguments(args);
    pf.Perform();
    if (pf.ErrorStatus()) {
        observeBool("result_available", false);
        std::cout << "KF_CPP_COMPLETE\n";
        return 0;
    }
    BRepAlgoAPI_Cut op(a, b, pf);
    if (!op.IsDone() || op.Shape().IsNull()) {
        observeBool("result_available", false);
        std::cout << "KF_CPP_COMPLETE\n";
        return 0;
    }
    const TopoDS_Shape result = op.Shape();
    observeBool("result_available", true);
    measure("result", result);
    std::cout << "KF_CPP_COMPLETE\n";
    return 0;
}
