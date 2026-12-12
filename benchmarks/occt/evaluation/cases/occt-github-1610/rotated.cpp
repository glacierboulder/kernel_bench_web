#define OCCT_HELIX_FUSE_NO_MAIN
#include "original.cpp"

int main() {
  gp_Trsf rotation;
  rotation.SetRotation(gp_Ax1(gp_Pnt(5, -3, 7), gp_Dir(1, 2, 3)), 37 * kDeg);
  return runHelixFuse(&rotation);
}
