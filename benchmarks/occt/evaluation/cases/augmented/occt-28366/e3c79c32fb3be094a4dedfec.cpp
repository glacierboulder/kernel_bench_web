#include <BRepAlgoAPI_Common.hxx>
#include <BRepGProp.hxx>
#include <GProp_GProps.hxx>
#include <BRepCheck_Analyzer.hxx>
#include <gp_Ax3.hxx>
#include <iomanip>
#include <cmath>
#include <BRepTools.hxx>
#include <BRep_Builder.hxx>
#include <BRepBuilderAPI_MakeFace.hxx>
#include <TopoDS.hxx>
#include <TopExp_Explorer.hxx>
#include <gp_Pln.hxx>
#include <fstream>
#include <filesystem>
#include <iostream>
#include <string>
#include <vector>

static int countFaces(const TopoDS_Shape& shape)
{
  int count = 0;
  for (TopExp_Explorer it(shape, TopAbs_FACE); it.More(); it.Next()) ++count;
  return count;
}

static void emit(const std::string& name, double value)
{
  std::cout << "KF_CPP_OBSERVATION " << name << " " << value << "\n";
}

static void emitBool(const std::string& name, bool value)
{
  std::cout << "KF_CPP_OBSERVATION " << name << " " << (value ? "true" : "false") << "\n";
}

static void measure(const TopoDS_Shape& solid, double angle)
{
  const double radians = angle * std::acos(-1.0) / 180.0;
  gp_Ax3 axes(gp_Pnt(0.0, 0.0, 0.0), gp_Dir(0.0, 0.0, 1.0),
              gp_Dir(std::cos(radians), std::sin(radians), 0.0));
  const TopoDS_Face plane = BRepBuilderAPI_MakeFace(gp_Pln(axes)).Face();
  BRepAlgoAPI_Common common(plane, solid);
  const TopoDS_Shape result = common.Shape();
  const std::string tag = "a" + std::to_string(static_cast<int>(std::llround(angle * 1000.0)));

  int faces = 0;
  double area = 0.0;
  bool valid = false;
  if (!result.IsNull())
  {
    faces = countFaces(result);
    GProp_GProps props;
    BRepGProp::SurfaceProperties(result, props);
    area = props.Mass();
    valid = BRepCheck_Analyzer(result).IsValid();
  }
  emit(tag + "_faces", faces);
  emit(tag + "_area", area);
  emitBool(tag + "_warn", common.HasWarnings());
  emitBool(tag + "_valid", valid);
}

int main(int argc, char** argv)
{
  std::vector<std::string> candidates;
  for (int i = 1; i < argc; ++i)
  {
    candidates.push_back(argv[i]);
    const std::filesystem::path given(argv[i]);
    if (given.has_parent_path())
      candidates.push_back((given.parent_path() / "fuselage-derived.brep").string());
  }
  candidates.push_back("fuselage-derived.brep");
  candidates.push_back("../input/assets/public-original/cases/evaluation/cases/occt-28366/fuselage-derived.brep");
  candidates.push_back("../input/assets/existing-neighborhood/evaluation/cases/occt-28366/fuselage-derived.brep");
  {
    std::error_code ec;
    const std::filesystem::path cwd = std::filesystem::current_path(ec);
    if (!ec)
    {
      for (std::filesystem::path dir = cwd; !dir.empty(); dir = dir.parent_path())
      {
        candidates.push_back((dir / "fuselage-derived.brep").string());
        candidates.push_back((dir / "tests" / "fuselage-derived.brep").string());
        if (dir == dir.root_path()) break;
      }
    }
  }

  TopoDS_Shape solid;
  for (const std::string& path : candidates)
  {
    std::ifstream in(path.c_str());
    if (!in.good()) continue;
    std::string header;
    std::getline(in, header);
    if (header.rfind("DBRep", 0) != 0) continue;
    TopoDS_Shape candidate;
    BRepTools::Read(candidate, in, BRep_Builder());
    if (!candidate.IsNull() && BRepCheck_Analyzer(candidate).IsValid())
    {
      solid = candidate;
      break;
    }
  }
  if (solid.IsNull())
  {
    std::cerr << "no valid fuselage B-Rep input\n";
    return 2;
  }

  std::cout << "KF_CPP_INPUT_VALID true\n";
  std::cout << std::setprecision(17);
  for (double angle : std::vector<double>{225.0, 270.0, 315.0}) measure(solid, angle);
  std::cout << "KF_CPP_COMPLETE\n";
  return 0;
}
