#include "arc_v2.hxx"
#include <BRepBuilderAPI_Transform.hxx>
int main() {
  auto c = arc_v2::makeCase(false);
  gp_Trsf scale;
  scale.SetScale(gp_Pnt(10, 2, -1), 2.0);
  c.first = BRepBuilderAPI_Transform(c.first, scale, true).Shape();
  c.second = BRepBuilderAPI_Transform(c.second, scale, true).Shape();
  c.support.Transform(scale);
  bool pass = true;
  for (int swap = 0; swap < 2; ++swap) {
    BRepAlgoAPI_Common common(swap ? c.second : c.first, swap ? c.first : c.second);
    if (!common.IsDone() || common.HasErrors() || common.Shape().IsNull()) return 2;
    std::cout << "swap=" << swap << " ";
    if (!arc_v2::check(c, common.Shape())) pass = false;
  }
  if (pass) std::cout << "TEST_DONE\n";
  return pass ? 0 : 1;
}
