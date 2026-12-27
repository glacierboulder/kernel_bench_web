#include <TopTools_IndexedMapOfShape.hxx>
#include <TopExp.hxx>
#include <TopoDS.hxx>
#include <TopoDS_Face.hxx>
#include <BRep_Builder.hxx>
#include <BRepTools.hxx>
#include <BRep_Tool.hxx>
#include <BRepAdaptor_Surface.hxx>
#include <gp_Cylinder.hxx>
#include <IntTools_FaceFace.hxx>
#include <IntTools_Curve.hxx>
#include <Geom_BSplineCurve.hxx>
#include <Geom2d_BSplineCurve.hxx>
#include <iomanip>
#include <iostream>
using namespace std;
template<class T> void print(const T& q){cout<<" "<<q.X()<<" "<<q.Y()<<" "<<q.Z();}
void print(const gp_Pnt2d& q){cout<<" "<<q.X()<<" "<<q.Y();}
template<class T> void spline(const T& s){
 if(s.IsNull()||s->IsRational()||s->IsPeriodic())exit(6);
 cout<<"curve "<<s->Degree()<<" "<<s->NbPoles()<<" "<<s->NbKnots()<<"\n";
 for(int i=1;i<=s->NbKnots();i++)cout<<s->Knot(i)<<" "<<s->Multiplicity(i)<<"\n";
 for(int i=1;i<=s->NbPoles();i++){print(s->Pole(i)); cout<<"\n";}
}
TopoDS_Face getface(const char *file,int n){
 BRep_Builder bb;TopoDS_Shape s;if(!BRepTools::Read(s,file,bb))exit(2);
 TopTools_IndexedMapOfShape m;TopExp::MapShapes(s,TopAbs_FACE,m);
 TopoDS_Face f=TopoDS::Face(m(n));BRepAdaptor_Surface surf(f);if(surf.GetType()!=GeomAbs_Cylinder)exit(3);
 gp_Cylinder c=surf.Cylinder();double u,v,U,V;BRepTools::UVBounds(f,u,U,v,V);
 cout<<"face "<<u<<" "<<U<<" "<<v<<" "<<V<<" "<<BRep_Tool::Tolerance(f)<<" "<<c.Radius();
 print(c.Location());print(c.Position().XDirection());print(c.Position().YDirection());print(c.Position().Direction());cout<<endl;
 return f;
}
int main(int argc,char **argv){
 if(argc!=3)return 1;
 cout<<setprecision(17);
 auto a=getface(argv[1],10),b=getface(argv[2],4);
 IntTools_FaceFace ff;IntSurf_ListOfPntOn2S l;ff.SetParameters(true,true,true,1e-7);ff.SetList(l);ff.Perform(a,b);if(!ff.IsDone())return 5;
 ff.PrepareLines3D(false);const auto &cs=ff.Lines();cout<<"result "<<cs.Length()<<" "<<ff.TolReached3d()<<endl;
 for(int i=1;i<=cs.Length();i++){auto &c=cs(i);
 spline(Handle(Geom_BSplineCurve)::DownCast(c.Curve()));
 spline(Handle(Geom2d_BSplineCurve)::DownCast(c.FirstCurve2d()));
 spline(Handle(Geom2d_BSplineCurve)::DownCast(c.SecondCurve2d()));}
 return 0;
}
