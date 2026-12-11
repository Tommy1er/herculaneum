// vertexmask_matrix.cpp — counter-review test for daskaersan/villa@mask-255 (#2482).
//
// Builds synthetic tifxyz surfaces and records, for every (mask dtype x mask
// scale x probe value) combination:
//   1. loader verdict: is the probe vertex valid after load_quad_from_tifxyz()
//      (the reader actually used)?  Loader-invalidated vertices carry the
//      (-1,-1,-1) sentinel in the points grid.
//   2. QuadSurface::vertexMask() raw bytes for the same probe vertices.
//
// The point: on a mask whose resolution EQUALS the point grid, vertexMask()
// returns raw mask bytes (QuadSurface.cpp early-returns when sx==1 && sy==1
// and normalizeMaskChannel() never thresholds), while the loader applies the
// >=255 rule. Any caller doing truthiness on the mask (e.g. QuadSurface.cpp
// "!mask(cell)") therefore treats 1 and 128 as valid on base AND on mask-255.
// On a FINER mask (sx>1 or sy>1) validityFromMask() applies >=255 on both.
//
// Run it in two checkouts (base 2448d492..., branch mask-255 e6fde23a...) and
// diff the two JSON outputs. See EXPECTED.md for the expected matrix.
//
// Pinned refs under test (2026-12-11):
//  base   = ScrollPrize/villa:main     2448d492f88da02415791a8c689cc06309d0550d
//  branch = daskaersan/villa:mask-255  e6fde23a61c42647f173fd896dc38d7236ddd3bc

#include "vc/core/util/QuadSurface.hpp"

#include <vc_reader/tifxyz.hpp>

#include <opencv2/core.hpp>
#include <opencv2/imgcodecs.hpp>

#include <nlohmann/json.hpp>

#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

namespace fs = std::filesystem;

namespace {

constexpr int kRows = 6;  // probe grid: 6x6, probes on the diagonal
constexpr int kCols = 6;

void writeTiff(const fs::path& path, const cv::Mat& image)
{
    if (!cv::imwrite(path.string(), image))
        throw std::runtime_error("cv::imwrite failed: " + path.string());
}

// One tifxyz directory: all 36 vertices valid (Z > 0), mask.tif per variant.
void writeFixture(const fs::path& dir, const std::string& dtype, int maskScale, int probe,
                  std::vector<std::pair<int, int>>& probeCells)
{
    fs::create_directories(dir);

    cv::Mat X(kRows, kCols, CV_32FC1), Y(kRows, kCols, CV_32FC1), Z(kRows, kCols, CV_32FC1);
    for (int r = 0; r < kRows; ++r)
        for (int c = 0; c < kCols; ++c) {
            X.at<float>(r, c) = float(c);
            Y.at<float>(r, c) = float(r);
            Z.at<float>(r, c) = 10.f + 0.1f * float(r * kCols + c);  // all valid, Z > 0
        }
    writeTiff(dir / "x.tif", X);
    writeTiff(dir / "y.tif", Y);
    writeTiff(dir / "z.tif", Z);

    nlohmann::json meta = {
        {"uuid", "vertexmask-matrix"},
        {"format", "tifxyz"},
        {"type", "seg"},
        {"scale", {1, 1}},
        {"bbox", {{-1, -1, -1}, {-1, -1, -1}}},
    };
    std::ofstream(dir / "meta.json") << meta.dump();

    // mask.tif: background 255 ("keep"); probe values 0/1/128/254/255 on the
    // diagonal, each expanded to one maskScale x maskScale block.
    const int mh = kRows * maskScale, mw = kCols * maskScale;
    int type = CV_8UC1;
    cv::Scalar keep = cv::Scalar(255);
    if (dtype == "uint8") { type = CV_8UC1; }
    else if (dtype == "uint16") { type = CV_16UC1; }
    else if (dtype == "float32") { type = CV_32FC1; keep = cv::Scalar(255.f); }
    else throw std::runtime_error("unknown dtype " + dtype);
    cv::Mat mask(mh, mw, type, keep);

    const int probes[] = {0, 1, 128, 254, 255};
    probeCells.clear();
    for (int i = 0; i < 5; ++i) {
        const int pr = i, pc = i;  // diagonal vertices, distinct
        probeCells.emplace_back(pr, pc);
        for (int dy = 0; dy < maskScale; ++dy)
            for (int dx = 0; dx < maskScale; ++dx) {
                const int mr = pr * maskScale + dy, mc = pc * maskScale + dx;
                if (type == CV_8UC1) mask.at<std::uint8_t>(mr, mc) = std::uint8_t(probes[i]);
                else if (type == CV_16UC1) mask.at<std::uint16_t>(mr, mc) = std::uint16_t(probes[i]);
                else mask.at<float>(mr, mc) = float(probes[i]);
            }
    }
    writeTiff(dir / "mask.tif", mask);
}

}  // namespace

int main(int argc, char** argv)
{
    const fs::path outDir = argc > 1 ? fs::path(argv[1]) : fs::temp_directory_path() / "vertexmask_matrix";
    nlohmann::json report = nlohmann::json::array();

    for (const std::string dtype : {"uint8", "uint16", "float32"}) {
        for (const int maskScale : {1, 2}) {
            for (const int probe : {0, 1, 128, 254, 255}) {
                const std::string tag = dtype + "_x" + std::to_string(maskScale) + "_v" + std::to_string(probe);
                nlohmann::json entry = {{"dtype", dtype}, {"mask_scale", maskScale}, {"probe_value", probe}};
                try {
                    const fs::path dir = outDir / tag;
                    std::vector<std::pair<int, int>> cells;
                    writeFixture(dir, dtype, maskScale, probe, cells);

                    // 1) the reader actually used
                    std::unique_ptr<QuadSurface> surf;
                    std::string loadError;
                    try {
                        surf = load_quad_from_tifxyz(dir);
                    } catch (const std::exception& e) {
                        loadError = e.what();
                    }
                    if (!surf) {
                        entry["load_error"] = loadError;
                        report.push_back(entry);
                        continue;
                    }
                    const cv::Mat_<cv::Vec3f>* pts = surf->rawPointsPtr();
                    nlohmann::json loader = nlohmann::json::array();
                    for (const auto& cell : cells) {
                        const cv::Vec3f& p = (*pts)(cell.first, cell.second);
                        const bool valid = !(p[0] == -1.f && p[1] == -1.f && p[2] == -1.f);
                        loader.push_back({{"row", cell.first}, {"col", cell.second}, {"vertex_valid", valid}});
                    }
                    entry["loader"] = loader;

                    // 2) the C++ same-grid/finer mask path
                    const cv::Mat_<std::uint8_t> vm = surf->vertexMask();
                    nlohmann::json vmask = nlohmann::json::array();
                    for (const auto& cell : cells)
                        vmask.push_back({{"row", cell.first}, {"col", cell.second},
                                         {"byte", vm.empty() ? -1 : int(vm(cell.first, cell.second))}});
                    entry["vertexmask"] = vmask;
                } catch (const std::exception& e) {
                    entry["error"] = e.what();
                }
                report.push_back(entry);
            }
        }
    }

    std::cout << report.dump(1) << std::endl;
    return 0;
}
