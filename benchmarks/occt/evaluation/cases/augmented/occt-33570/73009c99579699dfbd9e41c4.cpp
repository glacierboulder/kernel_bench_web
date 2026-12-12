#include <BRepAlgoAPI_Cut.hxx>
#include <BRepPrimAPI_MakeSphere.hxx>
#include <BRepCheck_Analyzer.hxx>
#include <BRepGProp.hxx>
#include <GProp_GProps.hxx>
#include <BRepAdaptor_Surface.hxx>
#include <TopoDS.hxx>
#include <TopExp.hxx>
#include <TopExp_Explorer.hxx>
#include <NCollection_IndexedMap.hxx>
#include <TopTools_ShapeMapHasher.hxx>
#include <GeomAbs_SurfaceType.hxx>
#include <cmath>
#include <cstdio>
#include <string>
#include <vector>
struct Case { const char* name; double x1,y1,z1,r1,x2,y2,z2,r2; };
static void emit(const std::string& n, double v) { std::printf("KF_CPP_OBSERVATION %s %.15g\n", n.c_str(), v); }
static void emitb(const std::string& n, bool v) { std::printf("KF_CPP_OBSERVATION %s %s\n", n.c_str(), v ? "true" : "false"); }
static void run_case(const Case& c) {
  const gp_Pnt p1(c.x1,c.y1,c.z1), p2(c.x2,c.y2,c.z2);
  auto a = BRepPrimAPI_MakeSphere(p1,c.r1).Shape(); auto b = BRepPrimAPI_MakeSphere(p2,c.r2).Shape();
  BRepAlgoAPI_Cut cut(a,b); const std::string pre = std::string(c.name) + "_";
  emitb(pre+"done", cut.IsDone()); if (!cut.IsDone()) return; const TopoDS_Shape& s = cut.Shape();
  emitb(pre+"valid", BRepCheck_Analyzer(s).IsValid()); GProp_GProps props; BRepGProp::VolumeProperties(s,props); emit(pre+"volume", props.Mass());
  TopAbs_ShapeEnum types[] = {TopAbs_VERTEX,TopAbs_EDGE,TopAbs_WIRE,TopAbs_FACE,TopAbs_SHELL,TopAbs_SOLID};
  const char* names[] = {"vertices","edges","wires","faces","shells","solids"};
  for (int i=0;i<6;++i) { NCollection_IndexedMap<TopoDS_Shape, TopTools_ShapeMapHasher> map; TopExp::MapShapes(s,types[i],map); emit(pre+names[i], map.Extent()); }
  int spheres=0; double area=0.; for (TopExp_Explorer ex(s,TopAbs_FACE); ex.More(); ex.Next()) { BRepAdaptor_Surface surf(TopoDS::Face(ex.Current())); if (surf.GetType()==GeomAbs_Sphere) { spheres++; GProp_GProps fp; BRepGProp::SurfaceProperties(ex.Current(),fp); area+=fp.Mass(); } }
  emit(pre+"sphere_faces", spheres); emit(pre+"sphere_area", area);
}
int main(int argc, char** argv) {
  (void)argc; (void)argv;
  // The public original checkpoint supplies no input files; all geometry is intrinsic.
  std::printf("KF_CPP_INPUT_VALID true\n");
  const double s3=std::sqrt(3.0), s075=std::sqrt(0.75);
  std::vector<Case> cases = {
    {"translated", 13,-7,25,4, 13,-8,21,1},
    {"control_axial", 0,0,0,4, 0,0,-4,1},
  };
  for (const auto& c: cases) run_case(c);
  std::printf("KF_CPP_COMPLETE\n"); return 0;
}
