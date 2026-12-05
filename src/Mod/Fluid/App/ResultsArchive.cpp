// SPDX-License-Identifier: LGPL-2.1-or-later

#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <limits>
#include <memory>
#include <regex>
#include <sstream>

#include <zipios++/zipios-config.h>
#include <zipios++/zipfile.h>
#include <zipios++/zipoutputstream.h>
#include <zipios++/meta-iostreams.h>

#include <Base/Exception.h>
#include <Base/FileInfo.h>
#include <Base/Stream.h>

#include "json.hpp"

#include "ResultsArchive.h"

using namespace Fluid;
using json = nlohmann::json;

namespace
{
constexpr int schema = 1;
constexpr const char* format = "ThunderealCAD fluid results";

static_assert(std::endian::native == std::endian::little,
              "the archive's blocks are written as the machine holds them, little endian");

void writeNpy(std::ostream& out,
              const char* descr,
              const std::vector<std::size_t>& shape,
              const void* data,
              std::size_t bytes)
{
    std::string dict = std::string("{'descr': '") + descr + "', 'fortran_order': False, 'shape': (";
    for (std::size_t i = 0; i < shape.size(); ++i) {
        dict += std::to_string(shape[i]);
        if (shape.size() == 1 || i + 1 < shape.size()) {
            dict += shape.size() == 1 ? "," : ", ";
        }
    }
    dict += "), }";
    const std::size_t total = 10 + dict.size() + 1;
    dict.append((64 - total % 64) % 64, ' ');
    dict += '\n';
    out.write("\x93NUMPY\x01\x00", 8);
    const auto length = static_cast<std::uint16_t>(dict.size());
    out.put(static_cast<char>(length & 0xff));
    out.put(static_cast<char>(length >> 8));
    out.write(dict.data(), static_cast<std::streamsize>(dict.size()));
    out.write(static_cast<const char*>(data), static_cast<std::streamsize>(bytes));
}

// Reads a block of that element type: its shape, and its bytes into data.
template<typename T>
std::vector<T> readNpy(std::istream& in, const char* descr, std::vector<std::size_t>& shape)
{
    char magic[8];
    if (!in.read(magic, 8) || std::string(magic, 6) != "\x93NUMPY") {
        THROWM(Base::RuntimeError, "a block of the fluid results is not a .npy");
    }
    std::size_t length = 0;
    const int lengthBytes = magic[6] == 1 ? 2 : 4;
    for (int i = 0; i < lengthBytes; ++i) {
        length |= static_cast<std::size_t>(static_cast<unsigned char>(in.get())) << (8 * i);
    }
    std::string header(length, '\0');
    if (!in.read(header.data(), static_cast<std::streamsize>(length))) {
        THROWM(Base::RuntimeError, "a block of the fluid results is cut short");
    }
    std::smatch m;
    if (header.find(std::string("'") + descr + "'") == std::string::npos
        || header.find("'fortran_order': False") == std::string::npos
        || !std::regex_search(header, m, std::regex("'shape': \\(([0-9, ]*)\\)"))) {
        THROWM(Base::RuntimeError, "a block of the fluid results is not of its type in C order");
    }
    shape.clear();
    std::size_t count = 1;
    std::istringstream dims(m[1].str());
    for (std::string dim; std::getline(dims, dim, ',');) {
        if (dim.find_first_not_of(' ') == std::string::npos) {
            continue;
        }
        shape.push_back(std::stoull(dim));
        count *= shape.back();
    }
    std::vector<T> data(count);
    if (count > 0
        && !in.read(reinterpret_cast<char*>(data.data()),
                    static_cast<std::streamsize>(count * sizeof(T)))) {
        THROWM(Base::RuntimeError, "a block of the fluid results is cut short");
    }
    return data;
}

std::string frameName(std::size_t at, const char* what)
{
    char name[64];
    std::snprintf(name, sizeof(name), "frames/%06zu.%s.npy", at, what);
    return name;
}

const char* kindName(Solver::ResultKind kind)
{
    switch (kind) {
        case Solver::ResultKind::Surface:
            return "Surface";
        case Solver::ResultKind::Fields:
            return "Fields";
        default:
            return "Particles";
    }
}

const char* monitorName(Solver::MonitorKind kind)
{
    return kind == Solver::MonitorKind::Force         ? "Force"
           : kind == Solver::MonitorKind::Torque      ? "Torque"
           : kind == Solver::MonitorKind::Pressure    ? "Pressure"
           : kind == Solver::MonitorKind::Temperature ? "Temperature"
                                                      : "Height";
}
}  // namespace

const char* Fluid::unitOf(Solver::MonitorKind kind)
{
    return kind == Solver::MonitorKind::Force         ? "N"
           : kind == Solver::MonitorKind::Torque      ? "N m"
           : kind == Solver::MonitorKind::Pressure    ? "Pa"
           : kind == Solver::MonitorKind::Temperature ? "K"
                                                      : "mm";
}

EnergyVerdict Fluid::judge(const ResultsIndex& index)
{
    EnergyVerdict verdict;
    const auto& energy = index.energy;
    if (energy.size() < 4) {
        return verdict;
    }
    // past the start: the first record at or after a quarter of the time
    const double from = energy.front().time + 0.25 * (energy.back().time - energy.front().time);
    std::size_t first = 0;
    while (first + 1 < energy.size() && energy[first].time < from) {
        ++first;
    }
    if (first + 1 >= energy.size()) {
        return verdict;
    }
    verdict.kept = true;
    double fastest = 0.0;
    for (const auto& at : energy) {
        fastest = std::max(fastest, at.kinetic);
    }
    verdict.budget = !index.fed;
    if (verdict.budget && fastest > 0.0) {
        double lowest = std::numeric_limits<double>::max();
        double rise = 0.0;
        for (std::size_t k = first; k < energy.size(); ++k) {
            const double all = energy[k].kinetic + energy[k].potential + energy[k].work;
            lowest = std::min(lowest, all);
            rise = std::max(rise, all - lowest);
        }
        verdict.rise = rise / fastest;
        verdict.rose = verdict.rise > EnergyVerdict::riseLimit;
    }
    const double over = energy.back().exchanged - energy[first].exchanged;
    const double created = energy.back().created - energy[first].created;
    // against the fluid's own motion: a mechanism that stands passes
    // nothing worth a share
    if (over > 0.01 * fastest) {
        verdict.handOver = true;
        verdict.made = created / over;
        verdict.lagged = verdict.made > EnergyVerdict::madeLimit;
    }
    return verdict;
}

struct ArchiveWriter::Private
{
    explicit Private(const std::string& path)
        : file(path)
        , out(file, std::ios::out | std::ios::binary | std::ios::trunc)
    {}

    Base::FileInfo file;
    Base::ofstream out;
    std::unique_ptr<zipios::ZipOutputStream> zip;
    std::vector<double> times;
    std::vector<double> samples;
    std::vector<double> values;
    std::vector<double> motions;
    std::vector<double> energy;
    std::vector<std::string> residualFields;
    std::vector<double> residualMarks;
    std::vector<double> residuals;
    std::size_t width = 0;
    std::size_t bodies = 0;  // a frame, as the first frame has them
    std::vector<double> flows;
    std::size_t openings = 0;  // a frame, as the first frame has them
    // each opening's temperature a frame, and whether any had one
    std::vector<double> openingTemperatures;
    bool openingsWarm = false;
    std::size_t heated = 0;  // the heated walls a frame, as the first has them
    // the coolest and the warmest of the frames' temperatures so far
    double coolest = std::numeric_limits<double>::infinity();
    double warmest = -std::numeric_limits<double>::infinity();
    std::vector<double> wallHeats;
    std::vector<std::size_t> inside;  // the frames written with the fluid inside
    std::array<double, 3> wallUnits {};  // the last frame's that had them
    // the cells' centres as last written whole: a frame of the same is
    // written without them
    std::vector<float> centres;
    // and the points and triangles, with the frames that left them out
    std::vector<float> points;
    std::vector<std::int32_t> triangles;
    std::vector<std::size_t> sameFaces;
    std::vector<double> steps;  // two a frame
    bool stepped = false;       // some frame had a step
    bool sampled = false;
};

ArchiveWriter::ArchiveWriter(const std::string& path)
    : d(std::make_unique<Private>(path))
{
    if (!d->out) {
        THROWM(Base::FileException, "cannot write the fluid results", d->file);
    }
    d->zip = std::make_unique<zipios::ZipOutputStream>(d->out);
    d->zip->setComment(format);
    // a frame's coordinates barely deflate, and a run has thousands
    d->zip->setLevel(1);
}

ArchiveWriter::~ArchiveWriter() = default;

void ArchiveWriter::frame(const Solver::Frame& frame)
{
    const std::size_t at = d->times.size();
    std::vector<float> points;
    points.reserve(frame.points.size() * 3);
    for (const auto& p : frame.points) {
        for (double v : p) {
            points.push_back(static_cast<float>(v * 1000.0));
        }
    }
    std::vector<std::int32_t> triangles;
    triangles.reserve(frame.triangles.size() * 3);
    for (const auto& t : frame.triangles) {
        triangles.insert(triangles.end(), t.begin(), t.end());
    }
    // the faces a flow is drawn on stay where they are: written with the
    // first frame of them, and not again while they are the same
    const bool same = at > 0 && !triangles.empty() && points == d->points
        && triangles == d->triangles;
    if (same) {
        d->sameFaces.push_back(at);
    }
    else {
        d->zip->putNextEntry(frameName(at, "points"));
        writeNpy(*d->zip,
                 "<f4",
                 {frame.points.size(), 3},
                 points.data(),
                 points.size() * sizeof(float));
    }
    if (!same && !triangles.empty()) {
        d->zip->putNextEntry(frameName(at, "triangles"));
        writeNpy(*d->zip,
                 "<i4",
                 {frame.triangles.size(), 3},
                 triangles.data(),
                 triangles.size() * sizeof(std::int32_t));
    }
    if (!same) {
        d->points = std::move(points);
        d->triangles = std::move(triangles);
    }
    if (!frame.values.empty()) {
        const std::vector<float> values(frame.values.begin(), frame.values.end());
        d->zip->putNextEntry(frameName(at, "values"));
        writeNpy(*d->zip, "<f4", {values.size()}, values.data(), values.size() * sizeof(float));
    }
    const auto warmthOf = [this](const std::vector<double>& kelvins) {
        for (double kelvin : kelvins) {
            if (std::isfinite(kelvin)) {
                d->coolest = std::min(d->coolest, kelvin);
                d->warmest = std::max(d->warmest, kelvin);
            }
        }
    };
    if (frame.temperatures.size() == frame.points.size() && !frame.temperatures.empty()) {
        warmthOf(frame.temperatures);
        const std::vector<float> warm(frame.temperatures.begin(), frame.temperatures.end());
        d->zip->putNextEntry(frameName(at, "temperatures"));
        writeNpy(*d->zip, "<f4", {warm.size()}, warm.data(), warm.size() * sizeof(float));
    }
    if (frame.heats.size() == frame.centres.size() && !frame.heats.empty()
        && frame.pressures.size() == frame.centres.size()) {
        warmthOf(frame.heats);
        const std::vector<float> warm(frame.heats.begin(), frame.heats.end());
        d->zip->putNextEntry(frameName(at, "heat"));
        writeNpy(*d->zip, "<f4", {warm.size()}, warm.data(), warm.size() * sizeof(float));
    }
    if (!frame.centres.empty() && frame.velocities.size() == frame.centres.size()
        && frame.pressures.size() == frame.centres.size()) {
        // a mesh does not move through a run: the cells' centres are
        // written with the first frame of them ("inside", seven a cell),
        // and the frames after it keep what changes ("flow", four a cell)
        const std::size_t cells = frame.centres.size();
        std::vector<float> centres;
        centres.reserve(cells * 3);
        for (const auto& centre : frame.centres) {
            for (double v : centre) {
                centres.push_back(static_cast<float>(v * 1000.0));
            }
        }
        const bool shared = centres == d->centres;
        const std::size_t width = shared ? 4 : 7;
        std::vector<float> inside;
        inside.reserve(cells * width);
        for (std::size_t c = 0; c < cells; ++c) {
            if (!shared) {
                inside.insert(inside.end(), centres.begin() + c * 3, centres.begin() + c * 3 + 3);
            }
            for (double v : frame.velocities[c]) {
                inside.push_back(static_cast<float>(v));
            }
            inside.push_back(static_cast<float>(frame.pressures[c]));
        }
        d->zip->putNextEntry(frameName(at, shared ? "flow" : "inside"));
        writeNpy(*d->zip, "<f4", {cells, width}, inside.data(), inside.size() * sizeof(float));
        d->inside.push_back(at);
        if (!shared) {
            d->centres = std::move(centres);
        }
    }
    d->steps.push_back(frame.step);
    d->steps.push_back(frame.stepOfEvenCells);
    d->stepped = d->stepped || frame.step > 0.0;
    if (frame.wallUnits[1] > 0.0) {
        d->wallUnits = frame.wallUnits;
    }
    if (at == 0) {
        d->bodies = frame.bodies.size();
        d->openings = frame.openings.size();
        d->heated = frame.wallHeats.size();
    }
    for (std::size_t k = 0; k < d->heated; ++k) {
        d->wallHeats.push_back(k < frame.wallHeats.size()
                                   ? frame.wallHeats[k]
                                   : std::numeric_limits<double>::quiet_NaN());
    }
    for (std::size_t k = 0; k < d->openings; ++k) {
        const Solver::OpeningFlow opening =
            k < frame.openings.size() ? frame.openings[k] : Solver::OpeningFlow();
        d->flows.push_back(opening.pressure);
        d->flows.push_back(opening.flow);
        d->openingTemperatures.push_back(opening.temperature);
        d->openingsWarm = d->openingsWarm || std::isfinite(opening.temperature);
    }
    for (std::size_t b = 0; b < d->bodies; ++b) {
        const Solver::Motion motion = b < frame.bodies.size() ? frame.bodies[b] : Solver::Motion();
        for (double v : motion.translation) {
            d->motions.push_back(v * 1000.0);
        }
        d->motions.insert(d->motions.end(), motion.rotation.begin(), motion.rotation.end());
    }
    d->times.push_back(frame.time);
}

void ArchiveWriter::sample(double time, const std::vector<double>& values)
{
    if (!d->sampled) {
        d->width = values.size();
        d->sampled = true;
    }
    d->samples.push_back(time);
    for (std::size_t i = 0; i < d->width; ++i) {
        d->values.push_back(i < values.size() ? values[i]
                                              : std::numeric_limits<double>::quiet_NaN());
    }
}

void ArchiveWriter::energy(const Solver::Energy& energy)
{
    d->energy.insert(d->energy.end(),
                     {energy.time,
                      energy.kinetic,
                      energy.potential,
                      energy.work,
                      energy.created,
                      energy.exchanged});
}

void ArchiveWriter::residualFields(const std::vector<std::string>& fields,
                                   const std::vector<double>& marks)
{
    d->residualFields = fields;
    d->residualMarks = marks;
    d->residualMarks.resize(fields.size(), std::numeric_limits<double>::quiet_NaN());
}

void ArchiveWriter::residuals(double step, const std::vector<double>& values)
{
    if (d->residualFields.empty()) {
        return;
    }
    d->residuals.push_back(step);
    for (std::size_t k = 0; k < d->residualFields.size(); ++k) {
        d->residuals.push_back(k < values.size() ? values[k]
                                                 : std::numeric_limits<double>::quiet_NaN());
    }
}

std::vector<Solver::OpeningFlow> ArchiveWriter::lastOpenings() const
{
    std::vector<Solver::OpeningFlow> last;
    if (d->openings == 0 || d->flows.size() < 2 * d->openings) {
        return last;
    }
    const std::size_t from = d->flows.size() - 2 * d->openings;
    for (std::size_t k = 0; k < d->openings; ++k) {
        last.push_back({d->flows[from + 2 * k],
                        d->flows[from + 2 * k + 1],
                        d->openingTemperatures[from / 2 + k]});
    }
    return last;
}

std::size_t ArchiveWriter::frames() const
{
    return d->times.size();
}

double ArchiveWriter::lastTime() const
{
    return d->times.empty() ? 0.0 : d->times.back();
}

void ArchiveWriter::close(ResultsIndex index)
{
    const std::size_t frames = d->times.size();
    const std::size_t samples = d->samples.size();
    // Height is kept in mm, as the points are
    for (std::size_t m = 0; m < d->width && m < index.monitors.size(); ++m) {
        if (index.monitors[m].kind == Solver::MonitorKind::Height) {
            for (std::size_t f = 0; f < samples; ++f) {
                d->values[f * d->width + m] *= 1000.0;
            }
        }
    }
    json out;
    out["format"] = format;
    out["schema"] = schema;
    out["units"] = {{"time", "s"}, {"length", "mm"}, {"pressure", "Pa"}, {"force", "N"}};
    out["backend"] = index.backend;
    out["version"] = index.version;
    out["kind"] = kindName(index.kind);
    out["signature"] = std::to_string(index.signature);
    out["spacing"] = index.spacing;
    if (index.farSpacing > 0.0) {
        out["farSpacing"] = index.farSpacing;
    }
    out["frames"] = frames;
    out["samples"] = samples;
    json monitors = json::array();
    for (const auto& monitor : index.monitors) {
        monitors.push_back({{"source", monitor.source},
                            {"kind", monitorName(monitor.kind)},
                            {"unit", unitOf(monitor.kind)}});
        if (monitor.reference > 0.0) {
            monitors.back()["reference"] = monitor.reference;
        }
    }
    out["monitors"] = monitors;
    // as many as the frames have: a run that failed before it named them
    // keeps none
    index.bodies.resize(d->bodies);
    out["bodies"] = index.bodies;
    out["fed"] = index.fed;
    if (index.steady) {
        out["steady"] = true;
        out["settled"] = index.settled;
    }
    if (index.heat) {
        out["heat"] = true;
        if (index.buoyancy) {
            out["buoyancy"] = true;
            out["expansion"] = index.expansion;
        }
        if (d->coolest <= d->warmest) {
            out["warmth"] = std::array<double, 2> {d->coolest, d->warmest};
        }
    }
    index.heatedWalls.resize(d->heated);
    if (d->heated > 0) {
        out["heatedWalls"] = index.heatedWalls;
    }
    index.openings.resize(d->openings);
    if (d->openings > 0) {
        json openings = json::array();
        for (const auto& opening : index.openings) {
            openings.push_back({{"source", opening.source},
                                {"kind", opening.outlet ? "Outlet" : "Inlet"}});
        }
        out["openings"] = openings;
    }

    if (!d->inside.empty()) {
        out["inside"] = d->inside;
    }
    if (!d->sameFaces.empty()) {
        out["sameFaces"] = d->sameFaces;
    }
    if (!index.turbulence.empty()) {
        out["turbulence"] = index.turbulence;
    }
    if (index.reynolds > 0.0) {
        out["reynolds"] = index.reynolds;
    }
    if (!d->residualFields.empty()) {
        out["residualFields"] = d->residualFields;
        // a mark no field was given is kept as none
        json marks = json::array();
        for (double mark : d->residualMarks) {
            marks.push_back(std::isnan(mark) ? json() : json(mark));
        }
        out["residualMarks"] = marks;
    }
    if (index.wallLayers > 0) {
        out["wallLayers"] = index.wallLayers;
        out["firstLayer"] = index.firstLayer;
    }
    index.wallUnits = d->wallUnits;
    if (index.wallUnits[1] > 0.0) {
        out["wallUnits"] = index.wallUnits;
    }
    if (d->stepped) {
        out["steps"] = d->steps;
    }

    d->zip->setLevel(6);
    d->zip->putNextEntry("times.npy");
    writeNpy(*d->zip, "<f8", {frames}, d->times.data(), frames * sizeof(double));
    d->zip->putNextEntry("samples.npy");
    writeNpy(*d->zip, "<f8", {samples}, d->samples.data(), samples * sizeof(double));
    d->zip->putNextEntry("monitors.npy");
    writeNpy(*d->zip,
             "<f8",
             {samples, d->width},
             d->values.data(),
             d->values.size() * sizeof(double));
    if (d->bodies > 0) {
        d->zip->putNextEntry("bodies.npy");
        writeNpy(*d->zip,
                 "<f8",
                 {frames, d->bodies, 7},
                 d->motions.data(),
                 d->motions.size() * sizeof(double));
    }
    if (d->openings > 0) {
        d->zip->putNextEntry("openings.npy");
        writeNpy(*d->zip,
                 "<f8",
                 {frames, d->openings, 2},
                 d->flows.data(),
                 d->flows.size() * sizeof(double));
        if (d->openingsWarm) {
            d->zip->putNextEntry("openingTemperatures.npy");
            writeNpy(*d->zip,
                     "<f8",
                     {frames, d->openings},
                     d->openingTemperatures.data(),
                     d->openingTemperatures.size() * sizeof(double));
        }
    }
    if (d->heated > 0) {
        d->zip->putNextEntry("wallHeats.npy");
        writeNpy(*d->zip,
                 "<f8",
                 {frames, d->heated},
                 d->wallHeats.data(),
                 d->wallHeats.size() * sizeof(double));
    }
    if (!d->residualFields.empty()) {
        d->zip->putNextEntry("residuals.npy");
        const std::size_t width = d->residualFields.size() + 1;
        writeNpy(*d->zip,
                 "<f8",
                 {d->residuals.size() / width, width},
                 d->residuals.data(),
                 d->residuals.size() * sizeof(double));
    }
    if (!d->energy.empty()) {
        d->zip->putNextEntry("energy.npy");
        writeNpy(*d->zip,
                 "<f8",
                 {d->energy.size() / 6, 6},
                 d->energy.data(),
                 d->energy.size() * sizeof(double));
    }
    d->zip->putNextEntry("index.json");
    *d->zip << out.dump(1);
    d->zip->close();
    d->zip.reset();
    d->out.close();
    if (!d->out) {
        THROWM(Base::FileException, "cannot write the fluid results", d->file);
    }
}

struct ArchiveReader::Private
{
    std::unique_ptr<zipios::ZipFile> zip;
    ResultsIndex index;
    // the cells' centres last read, three a cell, and the frame they were
    // written with: the frames after it share them
    std::vector<float> centres;
    std::size_t centresOf = std::numeric_limits<std::size_t>::max();

    std::vector<float> insideOf(std::size_t at, std::vector<std::size_t>& shape) const
    {
        std::unique_ptr<std::istream> in(zip->getInputStream(frameName(at, "inside")));
        return in ? readNpy<float>(*in, "<f4", shape) : std::vector<float>();
    }
};

ArchiveReader::ArchiveReader(const std::string& path)
    : d(std::make_unique<Private>())
{
    try {
        d->zip = std::make_unique<zipios::ZipFile>(path);
        auto entry = [&](const char* name) {
            return std::unique_ptr<std::istream>(d->zip->getInputStream(name));
        };
        auto indexIn = entry("index.json");
        if (!indexIn) {
            THROWM(Base::RuntimeError, "the fluid results have no index");
        }
        const json index = json::parse(*indexIn);
        if (index.value("format", std::string()) != format) {
            THROWM(Base::RuntimeError, "not fluid results");
        }
        if (index.value("schema", 0) > schema) {
            FC_THROWM(Base::RuntimeError,
                      "the fluid results are of a later version, schema "
                          << index.value("schema", 0));
        }
        d->index.backend = index.value("backend", std::string());
        d->index.version = index.value("version", std::string());
        const auto kind = index.value("kind", std::string("Particles"));
        d->index.kind = kind == "Surface"  ? Solver::ResultKind::Surface
                        : kind == "Fields" ? Solver::ResultKind::Fields
                                           : Solver::ResultKind::Particles;
        d->index.signature = std::stoull(index.value("signature", std::string("0")));
        d->index.spacing = index.value("spacing", 0.0);
        d->index.farSpacing = index.value("farSpacing", 0.0);
        d->index.inside = index.value("inside", std::vector<std::size_t>());
        d->index.sameFaces = index.value("sameFaces", std::vector<std::size_t>());
        for (const auto& monitor : index.at("monitors")) {
            d->index.monitors.push_back(
                {monitor.value("source", std::string()),
                 monitor.value("kind", std::string()) == "Force"
                     ? Solver::MonitorKind::Force
                     : monitor.value("kind", std::string()) == "Torque"
                           ? Solver::MonitorKind::Torque
                     : monitor.value("kind", std::string()) == "Pressure"
                           ? Solver::MonitorKind::Pressure
                           : monitor.value("kind", std::string()) == "Temperature"
                                 ? Solver::MonitorKind::Temperature
                                 : Solver::MonitorKind::Height,
                 monitor.value("reference", 0.0)});
        }
        std::vector<std::size_t> shape;
        auto timesIn = entry("times.npy");
        auto samplesIn = entry("samples.npy");
        auto valuesIn = entry("monitors.npy");
        if (!timesIn || !samplesIn || !valuesIn) {
            THROWM(Base::RuntimeError, "the fluid results have no times");
        }
        d->index.times = readNpy<double>(*timesIn, "<f8", shape);
        d->index.samples = readNpy<double>(*samplesIn, "<f8", shape);
        d->index.values = readNpy<double>(*valuesIn, "<f8", shape);
        if (d->index.values.size() != d->index.samples.size() * d->index.monitors.size()) {
            THROWM(Base::RuntimeError, "the fluid results' monitors do not match its samples");
        }
        if (index.contains("bodies")) {
            d->index.bodies = index.at("bodies").get<std::vector<std::string>>();
        }
        if (!d->index.bodies.empty()) {
            auto motionsIn = entry("bodies.npy");
            if (!motionsIn) {
                THROWM(Base::RuntimeError, "the fluid results have no place for the walls moved");
            }
            d->index.motions = readNpy<double>(*motionsIn, "<f8", shape);
            if (d->index.motions.size() != d->index.times.size() * d->index.bodies.size() * 7) {
                THROWM(Base::RuntimeError,
                       "the fluid results' moved walls do not match its frames");
            }
        }
        d->index.fed = index.value("fed", false);
        d->index.steady = index.value("steady", false);
        d->index.heat = index.value("heat", false);
        d->index.buoyancy = index.value("buoyancy", false);
        d->index.expansion = index.value("expansion", 0.0);
        d->index.warmth = index.value("warmth", std::array<double, 2> {});
        d->index.settled = index.value("settled", false);
        d->index.turbulence = index.value("turbulence", std::string());
        d->index.reynolds = index.value("reynolds", 0.0);
        d->index.wallLayers = index.value("wallLayers", 0);
        d->index.firstLayer = index.value("firstLayer", 0.0);
        if (index.contains("residualFields")) {
            d->index.residualFields = index["residualFields"].get<std::vector<std::string>>();
            for (const auto& mark : index.value("residualMarks", json::array())) {
                d->index.residualMarks.push_back(
                    mark.is_number() ? mark.get<double>()
                                     : std::numeric_limits<double>::quiet_NaN());
            }
            d->index.residualMarks.resize(d->index.residualFields.size(),
                                          std::numeric_limits<double>::quiet_NaN());
        }
        d->index.wallUnits = index.value("wallUnits", std::array<double, 3> {});
        d->index.steps = index.value("steps", std::vector<double>());
        if (!d->index.steps.empty() && d->index.steps.size() != d->index.times.size() * 2) {
            THROWM(Base::RuntimeError, "the fluid results' steps do not match its frames");
        }
        if (index.contains("openings")) {
            for (const auto& opening : index.at("openings")) {
                d->index.openings.push_back({opening.value("source", std::string()),
                                             opening.value("kind", std::string()) == "Outlet"});
            }
        }
        if (!d->index.openings.empty()) {
            auto flowsIn = entry("openings.npy");
            if (!flowsIn) {
                THROWM(Base::RuntimeError, "the fluid results have nothing of the openings");
            }
            d->index.flows = readNpy<double>(*flowsIn, "<f8", shape);
            if (d->index.flows.size() != d->index.times.size() * d->index.openings.size() * 2) {
                THROWM(Base::RuntimeError, "the fluid results' openings do not match its frames");
            }
            if (auto warmIn = entry("openingTemperatures.npy")) {
                d->index.openingTemperatures = readNpy<double>(*warmIn, "<f8", shape);
                if (d->index.openingTemperatures.size()
                    != d->index.times.size() * d->index.openings.size()) {
                    THROWM(Base::RuntimeError,
                           "the fluid results' openings' temperatures do not match its frames");
                }
            }
        }
        if (index.contains("heatedWalls")) {
            d->index.heatedWalls = index.at("heatedWalls").get<std::vector<std::string>>();
        }
        if (!d->index.heatedWalls.empty()) {
            auto heatsIn = entry("wallHeats.npy");
            if (!heatsIn) {
                THROWM(Base::RuntimeError, "the fluid results have nothing of the heated walls");
            }
            d->index.wallHeats = readNpy<double>(*heatsIn, "<f8", shape);
            if (d->index.wallHeats.size()
                != d->index.times.size() * d->index.heatedWalls.size()) {
                THROWM(Base::RuntimeError,
                       "the fluid results' heated walls do not match its frames");
            }
        }
        if (auto residualsIn = entry("residuals.npy")) {
            d->index.residuals = readNpy<double>(*residualsIn, "<f8", shape);
            if (shape.size() != 2 || shape[1] != d->index.residualFields.size() + 1) {
                THROWM(Base::RuntimeError,
                       "the fluid results' residuals do not match their fields");
            }
        }
        if (auto energyIn = entry("energy.npy")) {
            const auto kept = readNpy<double>(*energyIn, "<f8", shape);
            if (shape.size() != 2 || shape[1] != 6) {
                THROWM(Base::RuntimeError, "the fluid results' energy is not six to a time");
            }
            for (std::size_t k = 0; k + 5 < kept.size(); k += 6) {
                d->index.energy.push_back(
                    {kept[k], kept[k + 1], kept[k + 2], kept[k + 3], kept[k + 4], kept[k + 5]});
            }
        }
    }
    catch (const Base::Exception&) {
        throw;
    }
    catch (const std::exception& e) {
        FC_THROWM(Base::FileException, "cannot read the fluid results: " << e.what());
    }
}

ArchiveReader::~ArchiveReader() = default;

const ResultsIndex& ArchiveReader::index() const
{
    return d->index;
}

std::vector<Solver::Motion> ArchiveReader::bodies(std::size_t at) const
{
    if (at >= d->index.times.size()) {
        FC_THROWM(Base::IndexError,
                  "frame " << at << " of fluid results with " << d->index.times.size());
    }
    std::vector<Solver::Motion> found;
    const std::size_t count = d->index.bodies.size();
    for (std::size_t b = 0; b < count; ++b) {
        const double* kept = d->index.motions.data() + (at * count + b) * 7;
        found.push_back({{kept[0], kept[1], kept[2]}, {kept[3], kept[4], kept[5], kept[6]}});
    }
    return found;
}

ArchivedFrame ArchiveReader::frame(std::size_t at) const
{
    if (at >= d->index.times.size()) {
        FC_THROWM(Base::IndexError,
                  "frame " << at << " of fluid results with " << d->index.times.size());
    }
    ArchivedFrame frame;
    frame.time = d->index.times[at];
    frame.bodies = bodies(at);
    try {
        std::vector<std::size_t> shape;
        // its points and triangles are its own, or those of the last frame
        // before it that has its own
        std::size_t faces = at;
        while (faces > 0 && std::ranges::binary_search(d->index.sameFaces, faces)) {
            --faces;
        }
        std::unique_ptr<std::istream> in(d->zip->getInputStream(frameName(faces, "points")));
        if (!in) {
            THROWM(Base::RuntimeError, "a frame of the fluid results is missing");
        }
        frame.points = readNpy<float>(*in, "<f4", shape);
        if (d->index.kind != Solver::ResultKind::Particles) {
            std::unique_ptr<std::istream> tin(
                d->zip->getInputStream(frameName(faces, "triangles")));
            if (tin) {
                frame.triangles = readNpy<std::int32_t>(*tin, "<i4", shape);
            }
        }
        if (d->index.kind == Solver::ResultKind::Fields) {
            std::unique_ptr<std::istream> vin(d->zip->getInputStream(frameName(at, "values")));
            if (vin) {
                frame.values = readNpy<float>(*vin, "<f4", shape);
            }
            std::unique_ptr<std::istream> warmIn(
                d->zip->getInputStream(frameName(at, "temperatures")));
            if (warmIn) {
                frame.temperatures = readNpy<float>(*warmIn, "<f4", shape);
            }
            std::unique_ptr<std::istream> heatIn(d->zip->getInputStream(frameName(at, "heat")));
            if (heatIn) {
                frame.insideTemperatures = readNpy<float>(*heatIn, "<f4", shape);
            }
            if (std::ranges::find(d->index.inside, at) != d->index.inside.end()) {
                frame.inside = d->insideOf(at, shape);
                std::unique_ptr<std::istream> in4(d->zip->getInputStream(frameName(at, "flow")));
                if (frame.inside.empty() && in4) {
                    // what changed, of cells whose centres an earlier frame has
                    const std::vector<float> flow = readNpy<float>(*in4, "<f4", shape);
                    auto whole = std::ranges::lower_bound(d->index.inside, at);
                    while (whole != d->index.inside.begin()) {
                        --whole;
                        if (*whole == d->centresOf) {
                            break;
                        }
                        const std::vector<float> kept = d->insideOf(*whole, shape);
                        if (!kept.empty()) {
                            d->centres.clear();
                            for (std::size_t k = 0; k + 6 < kept.size(); k += 7) {
                                d->centres.insert(d->centres.end(),
                                                  kept.begin() + k,
                                                  kept.begin() + k + 3);
                            }
                            d->centresOf = *whole;
                            break;
                        }
                    }
                    if (d->centres.size() / 3 != flow.size() / 4 || d->centres.empty()) {
                        THROWM(Base::RuntimeError,
                               "a frame of the fluid results has no centres of its cells");
                    }
                    frame.inside.reserve(flow.size() / 4 * 7);
                    for (std::size_t c = 0; c < flow.size() / 4; ++c) {
                        frame.inside.insert(frame.inside.end(),
                                            d->centres.begin() + c * 3,
                                            d->centres.begin() + c * 3 + 3);
                        frame.inside.insert(frame.inside.end(),
                                            flow.begin() + c * 4,
                                            flow.begin() + c * 4 + 4);
                    }
                }
            }
        }
    }
    catch (const Base::Exception&) {
        throw;
    }
    catch (const std::exception& e) {
        FC_THROWM(Base::FileException, "cannot read the fluid results: " << e.what());
    }
    return frame;
}
