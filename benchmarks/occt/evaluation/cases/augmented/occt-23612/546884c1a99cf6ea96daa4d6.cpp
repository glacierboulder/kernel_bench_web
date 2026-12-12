// Neighborhood checks for BRepPrimAPI_MakeTorus with a partial meridian range.
// The seed uses v in [pi/2, 3pi/2]: the meridian height at VMin is above the
// height at VMax, i.e. the endpoint heights are reversed.  The checks also
// cover nearby valid constructions: other radii, sweep angles, inverted
// meridian sub-ranges, a rotated frame, and non-inverted controls.

#include <BRepPrimAPI_MakeTorus.hxx>
#include <BRepCheck_Analyzer.hxx>
#include <BRepAdaptor_Surface.hxx>
#include <TopExp_Explorer.hxx>
#include <TopoDS.hxx>
#include <gp_Ax2.hxx>
#include <gp_Pnt.hxx>
#include <gp_Dir.hxx>
#include <cmath>
#include <cstdio>
#include <string>

namespace
{
void emitNumber(const std::string& theName, double theValue)
{
  std::printf("KF_CPP_OBSERVATION %s %.17g\n", theName.c_str(), theValue);
}

void emitBool(const std::string& theName, bool theValue)
{
  std::printf("KF_CPP_OBSERVATION %s %s\n", theName.c_str(), theValue ? "true" : "false");
}

void emitReadings(const std::string& theId,
                  bool               theValid,
                  int                theFaces,
                  int                theLateral,
                  double             theUSpan,
                  double             theVSpan)
{
  emitBool(theId + "_valid", theValid);
  emitNumber(theId + "_faces", double(theFaces));
  emitNumber(theId + "_lateral", double(theLateral));
  emitNumber(theId + "_u_span", theUSpan);
  emitNumber(theId + "_v_span", theVSpan);
}

void runCase(const std::string& theId,
             const gp_Ax2&      theAxes,
             double             theMajor,
             double             theMinor,
             double             theVMin,
             double             theVMax,
             double             theSweep)
{
  bool   aValid = false;
  int    aFaceCount = 0;
  int    aLateralCount = 0;
  double aUSpan = 0.0;
  double aVSpan = 0.0;
  try
  {
    BRepPrimAPI_MakeTorus aTorus(theAxes, theMajor, theMinor, theVMin, theVMax, theSweep);
    const TopoDS_Shape aShape = aTorus.Shape();
    if (!aShape.IsNull())
    {
      aValid = BRepCheck_Analyzer(aShape).IsValid();
      for (TopExp_Explorer anExp(aShape, TopAbs_FACE); anExp.More(); anExp.Next())
      {
        ++aFaceCount;
        BRepAdaptor_Surface aSurface(TopoDS::Face(anExp.Current()));
        if (aSurface.GetType() != GeomAbs_Torus)
        {
          continue;
        }
        ++aLateralCount;
        aUSpan = aSurface.LastUParameter() - aSurface.FirstUParameter();
        aVSpan = aSurface.LastVParameter() - aSurface.FirstVParameter();
      }
    }
  }
  catch (const std::exception& theError)
  {
    std::fprintf(stderr, "%s threw: %s\n", theId.c_str(), theError.what());
  }
  catch (...)
  {
    std::fprintf(stderr, "%s threw an unknown exception\n", theId.c_str());
  }
  emitReadings(theId, aValid, aFaceCount, aLateralCount, aUSpan, aVSpan);
}
} // namespace

int main()
{
  const double aPi = std::acos(-1.0);
  std::printf("KF_CPP_INPUT_VALID true\n");

  const gp_Ax2 aZAxes(gp_Pnt(0.0, 0.0, 0.0), gp_Dir(0.0, 0.0, 1.0));

  // Seed and ordinary radius / sweep neighbourhood.
  runCase("orig",    aZAxes, 10.0, 2.0, 0.5 * aPi, 1.5 * aPi, 0.25 * aPi);
  runCase("radii",   aZAxes, 15.0, 3.0, 0.5 * aPi, 1.5 * aPi, 0.25 * aPi);
  runCase("thin",    aZAxes,  5.0, 4.9, 0.5 * aPi, 1.5 * aPi, 0.25 * aPi);
  runCase("large",   aZAxes, 100.0, 0.5, 0.5 * aPi, 1.5 * aPi, 0.25 * aPi);
  runCase("sweep_n", aZAxes, 10.0, 2.0, 0.5 * aPi, 1.5 * aPi, 0.05 * aPi);
  runCase("sweep_w", aZAxes, 10.0, 2.0, 0.5 * aPi, 1.5 * aPi, 1.50 * aPi);

  // Inverted endpoint heights away from the seed's symmetrical meridian range.
  runCase("range_mid",    aZAxes, 10.0, 2.0, 0.6 * aPi, 1.4 * aPi, 0.25 * aPi);
  runCase("range_narrow", aZAxes, 10.0, 2.0, 0.9 * aPi, 1.1 * aPi, 0.75 * aPi);

  // Same reversed-height meridian in a general (non-canonical) frame.
  const gp_Ax2 aRotatedAxes(gp_Pnt(3.0, -2.0, 5.0),
                            gp_Dir(1.0, 2.0, 3.0),
                            gp_Dir(2.0, -1.0, 0.0));
  runCase("rotated", aRotatedAxes, 10.0, 2.0, 0.5 * aPi, 1.5 * aPi, 0.25 * aPi);

  // Controls: a full revolution with the same meridian range (no start/end
  // faces) and a non-inverted partial torus.
  runCase("full_ring", aZAxes, 10.0, 2.0, 0.5 * aPi, 1.5 * aPi, 2.0 * aPi);
  runCase("regular",   aZAxes, 10.0, 2.0, -0.25 * aPi, 0.25 * aPi, 0.25 * aPi);

  std::printf("KF_CPP_COMPLETE\n");
  return 0;
}
