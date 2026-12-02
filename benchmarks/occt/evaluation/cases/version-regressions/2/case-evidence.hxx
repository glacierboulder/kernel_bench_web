#pragma once

#include <BRepTools.hxx>
#include <BRep_Builder.hxx>
#include <Standard_Failure.hxx>
#include <TopoDS_Shape.hxx>
#include <iomanip>
#include <iostream>
#include <stdexcept>
#include <string>

template<class Check>
std::string preserve(const char* issue, const char* role, const TopoDS_Shape& shape, Check check)
{
    const std::string path = std::string("/workspace/") + issue + "-" + role + ".brep";
    TopoDS_Shape readback;
    BRep_Builder builder;
    if (shape.IsNull() || !BRepTools::Write(shape, path.c_str())
        || !BRepTools::Read(readback, path.c_str(), builder) || readback.IsNull()) {
        throw std::runtime_error("Could not write and read " + path);
    }
    std::cout << std::setprecision(17) << "role " << role << '\n';
    const auto verdict = check(readback);
    std::cout << "verdict " << role << ' ' << verdict << '\n';
    return verdict;
}
