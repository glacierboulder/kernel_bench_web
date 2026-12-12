// Neighborhood case for occt-25715.
// Variables: AROT=120, GROT=45, BTILT=-30
// Expected values below are measured on the patched reference F.
#include <BOPAlgo_BOP.hxx>
#include <BOPAlgo_PaveFiller.hxx>
#include <BRepPrimAPI_MakeCylinder.hxx>
#include <BRepBuilderAPI_Transform.hxx>
#include <BRepCheck_Analyzer.hxx>
#include <BRepGProp.hxx>
#include <GProp_GProps.hxx>
#include <NCollection_IncAllocator.hxx>
#include <TopExp.hxx>
#include <TopTools_IndexedMapOfShape.hxx>
#include <gp_Ax1.hxx>
#include <gp_Trsf.hxx>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <string>

static TopoDS_Shape move(const TopoDS_Shape& s,const gp_Trsf& t) {
    BRepBuilderAPI_Transform tr(t); tr.Perform(s); return tr.Shape();
}
static TopoDS_Shape rot(const TopoDS_Shape& s,double x,double y,double z,double a) {
    gp_Trsf t; t.SetRotation(gp_Ax1(gp_Pnt(0,0,0),gp_Dir(x,y,z)),a*(M_PI/180)); return move(s,t);
}
static TopoDS_Shape rotp(const TopoDS_Shape& s,double px,double py,double pz,double x,double y,double z,double a) {
    gp_Trsf t; t.SetRotation(gp_Ax1(gp_Pnt(px,py,pz),gp_Dir(x,y,z)),a*(M_PI/180)); return move(s,t);
}
static TopoDS_Shape trans(const TopoDS_Shape& s,double x,double y,double z) {
    gp_Trsf t; t.SetTranslation(gp_Vec(x,y,z)); return move(s,t);
}
int main(int argc,char** argv) {
    (void)argc; (void)argv;
    const double RA=0.069, HA=0.6, RB=0.024, HB=0.4;
    const double AROT=120.0, BTILT=-30.0, BROTY=90.0;
    const double BX=-0.2, BY=0.0, BZ=0.48;
    const double GROT=45.0, GTX=0.0, GTY=0.0, GTZ=0.0;
    TopoDS_Shape a=BRepPrimAPI_MakeCylinder(RA,HA).Shape();
    TopoDS_Shape b=BRepPrimAPI_MakeCylinder(RB,HB).Shape();
    a=rot(a,0,0,1,AROT);
    b=rot(b,0,1,0,BROTY);
    b=rot(b,1,0,0,BTILT);
    b=trans(b,BX,BY,BZ);
    if (GROT!=0.0) { a=rot(a,0,0,1,GROT); b=rot(b,0,0,1,GROT); }
    if (GTX!=0.0 || GTY!=0.0 || GTZ!=0.0) { a=trans(a,GTX,GTY,GTZ); b=trans(b,GTX,GTY,GTZ); }
    BOPCol_ListOfShape args; args.Append(a); args.Append(b);
    Handle(NCollection_BaseAllocator) mem=new NCollection_IncAllocator;
    BOPAlgo_PaveFiller pf(mem); pf.SetArguments(args); pf.SetFuzzyValue(0);
    pf.SetRunParallel(false); pf.Perform();
    if (pf.ErrorStatus()) {std::cerr<<"filler="<<pf.ErrorStatus()<<std::endl; return 2;}
    BOPAlgo_BOP cut(mem); cut.AddArgument(a); cut.AddTool(b); cut.SetOperation(BOPAlgo_CUT);
    cut.SetRunParallel(false); cut.PerformWithFiller(pf);
    if (cut.ErrorStatus()||cut.Shape().IsNull()) {std::cerr<<"cut="<<cut.ErrorStatus()<<std::endl;return 2;}
    TopoDS_Shape r=cut.Shape();
    TopAbs_ShapeEnum types[]={TopAbs_VERTEX,TopAbs_EDGE,TopAbs_WIRE,TopAbs_FACE,TopAbs_SHELL,TopAbs_SOLID,TopAbs_COMPSOLID,TopAbs_COMPOUND};
    const char* names[]={"vertices","edges","wires","faces","shells","solids","compsolids","compounds"};
    std::cout<<"KF_CPP_INPUT_VALID true\n";
    for (int i=0;i<8;++i) {
        TopTools_IndexedMapOfShape m; TopExp::MapShapes(r,types[i],m);
        std::cout<<"KF_CPP_OBSERVATION "<<names[i]<<" "<<m.Extent()<<"\n";
    }
    GProp_GProps vp; BRepGProp::VolumeProperties(r,vp);
    bool valid=BRepCheck_Analyzer(r).IsValid();
    std::cout<<"KF_CPP_OBSERVATION volume "<<std::setprecision(15)<<vp.Mass()<<"\n";
    std::cout<<"KF_CPP_OBSERVATION valid "<<(valid?"true":"false")<<"\n";
    std::cout<<"KF_CPP_COMPLETE\n";
    return 0;
}
