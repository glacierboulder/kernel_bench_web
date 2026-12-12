#define HAVE_IOSTREAM
#define HAVE_FSTREAM
#define HAVE_IOMANIP
#define HAVE_LIMITS_H
#define CSFDB
#include <BRepFilletAPI_MakeFillet.hxx>
#include <BRepTools.hxx>
#include <BRep_Builder.hxx>
#include <BRepGProp.hxx>
#include <BRepCheck_Analyzer.hxx>
#include <ShapeAnalysis_ShapeTolerance.hxx>
#include <GProp_GProps.hxx>
#include <TopoDS.hxx>
#include <TopExp.hxx>
#include <TopTools_IndexedMapOfShape.hxx>
#include <gp_Trsf.hxx>
#include <gp_Ax1.hxx>
#include <gp_Pnt.hxx>
#include <gp_Dir.hxx>
#include <gp_Vec.hxx>
#include <cmath>
#include <iostream>
#include <iomanip>
#include <vector>

int main(int argc, char** argv)
{
  if (argc != 2) return 2;
  try
  {
    TopoDS_Shape s;
    BRep_Builder reader;
    if (!BRepTools::Read(s, argv[1], reader))
    {
      std::cout << "KF_CPP_INPUT_VALID false\n";
      return 2;
    }
    gp_Trsf trsf;
    bool has_trsf = false;
      trsf.SetRotation(gp_Ax1(gp_Pnt(0,0,0), gp_Dir(1,2,3)), 15.0*acos(-1.0)/180.0);
      has_trsf = true;
    if (has_trsf) s = s.Moved(TopLoc_Location(trsf));

    TopTools_IndexedMapOfShape in;
    TopExp::MapShapes(s, TopAbs_EDGE, in);
    const bool input_ok = !s.IsNull() && in.Extent() >= 18 && BRepCheck_Analyzer(s).IsValid();
    std::cout << "KF_CPP_INPUT_VALID " << (input_ok ? "true" : "false") << "\n";
    if (!input_ok) return 2;

    bool done = false, valid = false;
    int faces = -1, edges = -1;
    double area = -1.0, max_tol = -1.0, edge21_tol = -1.0;
    try
    {
      BRepFilletAPI_MakeFillet op(s, ChFi3d_Rational);
      op.SetParams(.01, 1.e-4, 1.e-5, 1.e-4, 1.e-5, .001);
      op.SetContinuity(GeomAbs_C1, .01);
      const int edge_ids[] = {15};
      for (int i = 0; i < (int)(sizeof(edge_ids)/sizeof(edge_ids[0])); ++i)
        op.Add(9.0, TopoDS::Edge(in(edge_ids[i])));
      op.Build();
      done = op.IsDone();
      if (done)
      {
        const TopoDS_Shape result = op.Shape();
        GProp_GProps p;
        BRepGProp::SurfaceProperties(result, p);
        area = p.Mass();
        TopTools_IndexedMapOfShape fm, em;
        TopExp::MapShapes(result, TopAbs_FACE, fm);
        TopExp::MapShapes(result, TopAbs_EDGE, em);
        faces = fm.Extent();
        edges = em.Extent();
        ShapeAnalysis_ShapeTolerance tol;
        tol.InitTolerance();
        tol.AddTolerance(result);
        max_tol = tol.GlobalTolerance(1);
        if (em.Extent() >= 21)
        {
          tol.InitTolerance();
          tol.AddTolerance(em(21));
          edge21_tol = tol.GlobalTolerance(1);
        }
        valid = BRepCheck_Analyzer(result).IsValid();
      }
    }
    catch (const Standard_Failure&)
    {
      done = false;
    }

    std::cout << std::setprecision(15)
              << "KF_CPP_OBSERVATION valid " << (valid ? "true" : "false") << "\n"
              << "KF_CPP_OBSERVATION faces " << faces << "\n"
              << "KF_CPP_OBSERVATION edges " << edges << "\n"
              << "KF_CPP_OBSERVATION area_mm2 " << area << "\n"
              << "KF_CPP_OBSERVATION max_tol_mm " << max_tol << "\n"
              << "KF_CPP_OBSERVATION edge21_tol_mm " << edge21_tol << "\n";
    std::cout << "KF_CPP_COMPLETE\n";
    return 0;
  }
  catch (const Standard_Failure&)
  {
    return 2;
  }
}
