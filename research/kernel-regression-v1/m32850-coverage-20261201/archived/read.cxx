#include <BRepAdaptor_Surface.hxx>
#include <BRepTools.hxx>
#include <BRep_Builder.hxx>
#include <Geom_BSplineCurve.hxx>
#include <Geom_BezierCurve.hxx>
#include <Geom_Curve.hxx>
#include <Geom_TrimmedCurve.hxx>
#include <GeomConvert.hxx>
#include <GeomConvert_BSplineCurveToBezierCurve.hxx>
#include <GeomTools_CurveSet.hxx>
#include <TopoDS.hxx>
#include <TopoDS_Face.hxx>
#include <gp_Cylinder.hxx>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <stdexcept>
#include <string>

namespace
{
void point(const gp_XYZ& p) { std::cout << ' ' << p.X() << ' ' << p.Y() << ' ' << p.Z(); }

void face(int i)
{
  TopoDS_Shape shape;
  BRep_Builder builder;
  const std::string path="f"+std::to_string(i)+".brep";
  if (!BRepTools::Read(shape,path.c_str(),builder) || shape.IsNull())
    throw std::runtime_error("cannot read cylinder face");
  const auto face=TopoDS::Face(shape);
  const BRepAdaptor_Surface surface(face);
  if (surface.GetType()!=GeomAbs_Cylinder)
    throw std::runtime_error("input is not cylindrical");
  const auto cylinder=surface.Cylinder();
  const auto axes=cylinder.Position();
  std::cout << "FACE " << i << ' ' << cylinder.Radius();
  point(axes.Location().XYZ());
  point(axes.XDirection().XYZ());
  point(axes.YDirection().XYZ());
  point(axes.Direction().XYZ());
  std::cout << ' ' << surface.FirstUParameter() << ' ' << surface.LastUParameter()
            << ' ' << surface.FirstVParameter() << ' ' << surface.LastVParameter() << '\n';
}

void curve(const std::string& name)
{
  std::ifstream stream(name+".draw");
  std::string kind;
  std::getline(stream,kind);
  const auto curve=GeomTools_CurveSet::ReadCurve(stream);
  if (curve.IsNull()) throw std::runtime_error("cannot read "+name);
  const double lo=curve->FirstParameter(), hi=curve->LastParameter();
  if (!std::isfinite(lo) || !std::isfinite(hi) || !(lo < hi))
    throw std::runtime_error("invalid bounded curve "+name);
  std::cout << "CURVE " << name << ' ' << lo << ' ' << hi << '\n';
  for (int i=0;i<=32;++i)
  {
    const double u=lo+(hi-lo)*i/32;
    std::cout << "POINT " << i << ' ' << u;
    point(curve->Value(u).XYZ());
    std::cout << '\n';
  }
  auto spline=Handle(Geom_BSplineCurve)::DownCast(curve);
  if (spline.IsNull()) spline=GeomConvert::CurveToBSplineCurve(curve);
  GeomConvert_BSplineCurveToBezierCurve beziers(spline);
  for (int i=1;i<=beziers.NbArcs();++i)
  {
    const auto bezier=beziers.Arc(i);
    std::cout << "ARC " << i << '\n';
    for (int j=1;j<=bezier->NbPoles();++j)
    {
      std::cout << "POLE " << bezier->Weight(j);
      point(bezier->Pole(j).XYZ());
      std::cout << '\n';
    }
  }
}
}

int main()
{
  try
  {
    std::cout << std::setprecision(17);
    face(1);
    face(2);
    std::ifstream input("curves.txt");
    for (std::string name; input >> name; )
    {
      double lo=0, hi=0;
      if (!(input >> lo >> hi)) throw std::runtime_error("invalid exported curve record");
      curve(name);
    }
  }
  catch(const std::exception& failure)
  {
    std::cerr << failure.what() << '\n';
    return 1;
  }
}
