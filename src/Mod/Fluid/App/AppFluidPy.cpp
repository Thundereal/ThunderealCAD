// SPDX-License-Identifier: LGPL-2.1-or-later

#include <Base/Interpreter.h>
#include <CXX/Extensions.hxx>
#include <CXX/Objects.hxx>

#include "Solver/OpenFoamBackend.h"
#include "Solver/SplishBackend.h"
#include "Solver/Registry.h"

namespace Fluid
{
class Module: public Py::ExtensionModule<Module>
{
public:
    Module()
        : Py::ExtensionModule<Module>("FluidApp")
    {
        add_varargs_method(
            "getBackends",
            &Module::getBackends,
            "getBackends() -> list of dict\n\n"
            "The registered fluid solver backends, in registration order. Each: Name\n"
            "(what a study's Backend property takes), Label, Available and, when it\n"
            "is not, Reason; Version; Results ('Particles', 'Surface', 'Fields');\n"
            "FreeSurface, Inlets, MovingWalls, FreeBodies, Mechanisms, Heat, Steady,\n"
            "Unsteady, Repeatable, InProcess; TestData (test data, never chosen for a study by itself)."
        );
        add_varargs_method(
            "refreshBackends",
            &Module::refreshBackends,
            "refreshBackends() -> None\n\n"
            "Looks again for the programs the backends run on (OpenFOAM, FluidSplish):\n"
            "after one was installed, or the preference Mod/Fluid/OpenFoamPath or\n"
            "Mod/Fluid/SplishPath changed."
        );
        add_varargs_method(
            "checkOpenFoam",
            &Module::checkOpenFoam,
            "checkOpenFoam(folder) -> str\n\n"
            "What is wrong with the way the OpenFOAM in that folder (or made callable\n"
            "by that etc/bashrc) computes a viscous flow: the same duct is run along x\n"
            "and along y, and must lose the same pressure. Empty when it is right, when\n"
            "there is no OpenFOAM there, and when the ducts could not be run. An\n"
            "install with the fault is not used by the backend."
        );
        add_varargs_method(
            "cycleChanges",
            &Module::cycleChanges,
            "cycleChanges(series, kinds) -> list of float or None\n\n"
            "How far each of several monitors' values through time were from their\n"
            "cycle, or from rest, at their end: what the highest and the lowest of the\n"
            "last eighth moved by from those of the eighth before, the larger of the\n"
            "two, over the largest value the monitors of the same kind (kinds: an int\n"
            "each) reach in their second half. None with too few values to say, or\n"
            "nothing to scale by. Over CycleWithin a run through time is not held to\n"
            "have come to its cycle; a run going on past its end stops under\n"
            "CycleReached."
        );
        initialize("The fluid simulation workbench's application module.");
        Py::Dict(moduleDictionary()).setItem("CycleWithin", Py::Float(Solver::cycleWithin));
        Py::Dict(moduleDictionary()).setItem("CycleReached", Py::Float(Solver::cycleReached));
        Py::Dict(moduleDictionary())
            .setItem("CycleSamples", Py::Long(static_cast<long>(Solver::cycleSamples)));
    }

private:
    Py::Object refreshBackends(const Py::Tuple& args)
    {
        if (!PyArg_ParseTuple(args.ptr(), "")) {
            throw Py::Exception();
        }
        Solver::OpenFoamBackend::refresh();
        Solver::SplishBackend::refresh();
        return Py::None();
    }

    Py::Object cycleChanges(const Py::Tuple& args)
    {
        PyObject* given = nullptr;
        PyObject* kindsGiven = nullptr;
        if (!PyArg_ParseTuple(args.ptr(), "OO", &given, &kindsGiven)) {
            throw Py::Exception();
        }
        std::vector<std::vector<double>> series;
        for (const auto& one : Py::Sequence(given)) {
            std::vector<double> values;
            for (const auto& value : Py::Sequence(one)) {
                values.push_back(static_cast<double>(Py::Float(value)));
            }
            series.push_back(std::move(values));
        }
        std::vector<int> kinds;
        for (const auto& kind : Py::Sequence(kindsGiven)) {
            kinds.push_back(static_cast<int>(static_cast<long>(Py::Long(kind))));
        }
        Py::List changes;
        for (double change : Solver::cycleChanges(series, kinds)) {
            changes.append(change < 0.0 ? Py::Object(Py::None()) : Py::Object(Py::Float(change)));
        }
        return changes;
    }

    Py::Object checkOpenFoam(const Py::Tuple& args)
    {
        char* folder = nullptr;
        if (!PyArg_ParseTuple(args.ptr(), "et", "utf-8", &folder)) {
            throw Py::Exception();
        }
        const std::string place(folder);
        PyMem_Free(folder);
        return Py::String(Solver::OpenFoamBackend::faultAt(place));
    }

    Py::Object getBackends(const Py::Tuple& args)
    {
        if (!PyArg_ParseTuple(args.ptr(), "")) {
            throw Py::Exception();
        }
        Py::List list;
        const auto& registry = Solver::Registry::instance();
        for (const auto& name : registry.names()) {
            const auto* backend = registry.find(name);
            const auto can = backend->capabilities();
            const auto availability = backend->availability();
            Py::Dict entry;
            entry.setItem("Name", Py::String(name));
            entry.setItem("Label", Py::String(backend->label()));
            entry.setItem("Available", Py::Boolean(availability.available));
            entry.setItem("Reason", Py::String(availability.reason));
            entry.setItem("Version", Py::String(availability.version));
            entry.setItem("Results",
                          Py::String(can.results == Solver::ResultKind::Surface  ? "Surface"
                                     : can.results == Solver::ResultKind::Fields ? "Fields"
                                                                                 : "Particles"));
            entry.setItem("FreeSurface", Py::Boolean(can.freeSurface));
            entry.setItem("Inlets", Py::Boolean(can.inlets));
            entry.setItem("MovingWalls", Py::Boolean(can.movingWalls));
            entry.setItem("FreeBodies", Py::Boolean(can.freeBodies));
            entry.setItem("Inlets", Py::Boolean(can.inlets));
            entry.setItem("Forces", Py::Boolean(can.forces));
            entry.setItem("Heat", Py::Boolean(can.heat));
            entry.setItem("Buoyancy", Py::Boolean(can.buoyancy));
            entry.setItem("Steady", Py::Boolean(can.steady));
            entry.setItem("Unsteady", Py::Boolean(can.unsteady));
            entry.setItem("Mechanisms", Py::Boolean(can.drivenWalls));
            entry.setItem("Repeatable", Py::Boolean(can.repeatable));
            entry.setItem("InProcess", Py::Boolean(can.inProcess));
            entry.setItem("TestData", Py::Boolean(can.testData));
            list.append(entry);
        }
        return list;
    }
};

PyObject* initModule()
{
    return Base::Interpreter().addModule(new Module);
}

}  // namespace Fluid
