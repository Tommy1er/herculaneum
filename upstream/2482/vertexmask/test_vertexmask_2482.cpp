// T26 (herculaneum) — diagnostic for ScrollPrize/villa#2482: which mask.tif values does VC3D keep,
// through its loader (load_quad_from_tifxyz, which reads through vc_reader) and through
// QuadSurface::vertexMask() (GrowPatch resume / downsampling / rotation / flips)?
//
// Drop-in doctest for volume-cartographer/core/test/, registered with
//     vc_add_test(NAME test_vertexmask_2482)
// Written against villa main f182f60. It changes no villa code and asserts no rule: the A/B choice
// (A: valid iff >= 255, B: valid iff non-zero) is the maintainers'. It prints one line per probe and
// counts, without failing, where the loader and vertexMask() disagree on validity (VC's in-tree
// vc_test.hpp prints MESSAGE to stderr; it has no may_fail decorator).
// Run it on main and on daskaersan/villa@mask-255 (e6fde23a) and compare the printed tables.

#define DOCTEST_CONFIG_IMPLEMENT_WITH_MAIN
#include <doctest/doctest.h>

#include "vc/core/util/QuadSurface.hpp"

#include <vc_reader/image_write.hpp>

#include <opencv2/core.hpp>

#include <cmath>
#include <filesystem>
#include <limits>
#include <random>
#include <string>
#include <vector>

namespace fs = std::filesystem;

namespace {

constexpr int kGrid = 16;

fs::path tmpDir(const std::string& tag)
{
    std::mt19937_64 rng(std::random_device{}());
    auto p = fs::temp_directory_path() / ("vc_t26_" + tag + "_" + std::to_string(rng()));
    fs::create_directories(p);
    return p;
}

cv::Mat_<cv::Vec3f> planarGrid(int rows, int cols)
{
    cv::Mat_<cv::Vec3f> m(rows, cols);
    for (int r = 0; r < rows; ++r)
        for (int c = 0; c < cols; ++c) m(r, c) = cv::Vec3f(float(c), float(r), 5.f); // z > 0: valid point
    return m;
}

struct Case {
    const char* dtype; // vc_reader dtype string
    int cvType;
    std::vector<double> probes;
};

// One mask per (dtype, grid factor). Every mask pixel is the dtype's "keep" value (255) except one
// covered pixel of probe vertex (i+1, i+1), which carries probes[i].
void runCase(const Case& k, int factor)
{
    auto root = tmpDir("vm");
    auto seg = root / "seg";
    {
        QuadSurface seed(planarGrid(kGrid, kGrid), cv::Vec2f(1.f, 1.f));
        seed.save(seg);
    }
    cv::Mat mask(kGrid * factor, kGrid * factor, k.cvType, cv::Scalar(255));
    REQUIRE(k.probes.size() + 1 < size_t(kGrid));
    for (size_t i = 0; i < k.probes.size(); ++i) {
        const int at = int(i + 1) * factor;
        switch (k.cvType) {
        case CV_8UC1: mask.at<uint8_t>(at, at) = uint8_t(k.probes[i]); break;
        case CV_16UC1: mask.at<uint16_t>(at, at) = uint16_t(k.probes[i]); break;
        case CV_32FC1: mask.at<float>(at, at) = float(k.probes[i]); break;
        default: FAIL("unsupported type");
        }
    }
    vcr::sources::writeTiff(seg / "mask.tif", mask.data, k.dtype, mask.rows, mask.cols);

    auto surf = load_quad_from_tifxyz(seg);
    REQUIRE(surf);
    const auto* pts = surf->rawPointsPtr();
    const auto vm = surf->vertexMask();
    REQUIRE_FALSE(vm.empty());
    int disagreements = 0;
    for (size_t i = 0; i < k.probes.size(); ++i) {
        const int v = int(i + 1);
        const bool loaded = (*pts)(v, v)[0] != -1.f;
        const int raw = int(vm(v, v));
        const bool maskValid = raw != 0; // every vertexMask() caller tests != 0 / !mask(cell)
        MESSAGE("dtype " << k.dtype << ", mask " << factor << "x grid, value " << k.probes[i]
                << ": loader valid=" << loaded << ", vertexMask=" << raw
                << (loaded == maskValid ? "" : "   <-- DISAGREE"));
        if (loaded != maskValid) ++disagreements;
    }
    MESSAGE("dtype " << k.dtype << ", mask " << factor << "x grid: " << disagreements << " disagreement(s)");
    // A vertex with no probe stays valid on both sides.
    CHECK((*pts)(kGrid - 1, kGrid - 1)[0] != -1.f);
    CHECK(vm(kGrid - 1, kGrid - 1) != 0);
    fs::remove_all(root);
}

const std::vector<Case>& cases()
{
    static const std::vector<Case> all{
        {"|u1", CV_8UC1, {0, 1, 128, 254, 255}},
        {"<u2", CV_16UC1, {0, 1, 128, 254, 255, 256, 1000, 65535}},
        {"<f4", CV_32FC1, {0, 0.4, 0.5, 1, 128, 254, 254.4, 254.5, 254.6, 254.9, 255, 1000,
                           std::numeric_limits<double>::quiet_NaN()}},
    };
    return all;
}

} // namespace

TEST_CASE("T26 #2482: loader vs vertexMask(), mask at grid size")
{
    for (const auto& k : cases()) runCase(k, 1);
}

TEST_CASE("T26 #2482: loader vs vertexMask(), mask at twice the grid")
{
    for (const auto& k : cases()) runCase(k, 2);
}
