// SPDX-License-Identifier: LGPL-2.1-or-later

#pragma once

#include <memory>
#include <string>
#include <vector>

#include <App/DocumentObject.h>
#include <App/GroupExtension.h>
#include <App/PropertyFile.h>
#include <App/PropertyGeo.h>
#include <App/PropertyLinks.h>
#include <App/PropertyStandard.h>
#include <App/PropertyUnits.h>

#include <Mod/Fluid/FluidGlobal.h>

#include "ParticleSurface.h"
#include "ResultsArchive.h"
#include "Solver/Backend.h"

namespace Fluid
{

/// A fluid study (docs/FluidSimulation.md secs 5.2, 11): the parts that are
/// its walls, in Walls; the fluid at the start, the parts the fluid moves
/// and the monitors, in Group; the run and its kept results.
class FluidExport Study: public App::DocumentObject, public App::GroupExtension
{
    PROPERTY_HEADER_WITH_OVERRIDE(Fluid::Study);

public:
    Study();
    ~Study() override;

    /// The parts the fluid cannot pass, each as its shape where it stands
    /// (a Link or a sub-assembly as the shape it shows)
    App::PropertyLinkListGlobal Walls;
    /// What kind of flow the study is of: a liquid under the air from how
    /// it stands at the start; or one fluid filling the closed space inside
    /// the walls, from its inlets to its outlets, as it settles to; or that
    /// fluid in that space from rest, through time
    App::PropertyEnumeration Analysis;
    /// Of a fluid that fills its space: the faces of the walls it slides
    /// along, held by nothing, and does not pass -- a plane the flow is the
    /// same on both sides of, or a wall too far off to slow it
    App::PropertyLinkSubListGlobal Slides;
    /// A steady flow's: how many steps it is given to settle in, at most
    App::PropertyInteger Iterations;
    /// A steady flow's: in layers, or turbulent with its eddies modelled
    App::PropertyEnumeration Turbulence;
    App::PropertyBool WallLayers;
    App::PropertyTime TimeEnd;
    /// A flow through time's: the run goes on past TimeEnd while a monitor
    /// still changes, to this time at most. 0: ends at TimeEnd
    App::PropertyTime TimeMost;
    App::PropertyTime OutputInterval;
    /// Of a fluid that fills its space: whether its heat is followed -- its
    /// temperature carried by the flow and conducted, the flow not changed
    /// by it (docs/FluidSimulation.md sec 14.27) -- what it has at the
    /// start, how well it conducts and what a kilogram takes to warm
    App::PropertyBool Heat;
    App::PropertyTemperature Temperature;
    App::PropertyThermalConductivity Conductivity;
    App::PropertySpecificHeat SpecificHeat;
    /// Of a study that follows the fluid's heat: whether its warmth changes
    /// its weight -- warm fluid rises against Gravity, cool sinks
    /// (docs/FluidSimulation.md sec 14.30) -- and the share of its volume
    /// a kelvin swells it by
    App::PropertyBool Buoyancy;
    App::PropertyVolumetricThermalExpansionCoefficient Expansion;
    /// The fluid's, of a study with neither an inlet nor a moving wall to
    /// say them: one whose fluid is moved by its warmth alone
    App::PropertyDensity Density;
    App::PropertyDynamicViscosity Viscosity;
    /// Gravity, in the document's coordinates, mm/s^2
    App::PropertyVector Gravity;
    /// The size of what is to be resolved: a particle backend's spacing, a
    /// mesh backend's base cell. 0: a twentieth of the fluid's smallest side
    App::PropertyLength Resolution;
    /// Whether the space's side against gravity is open to the air: the
    /// fluid that leaves through it is gone. The other sides are closed.
    App::PropertyBool OpenTop;
    /// Whether the space's other sides are open too, the one gravity points
    /// to with them: what a jet in the open needs
    App::PropertyBool OpenSides;
    /// An Assembly's simulation the study runs together with: the parts of
    /// the study that the fluid moves (its FreeBody children) are then that
    /// mechanism's, moved by it with its joints under the fluid's push
    App::PropertyLinkGlobal Mechanism;
    /// The backend the study runs on, by name; empty: the first that can
    /// run here
    App::PropertyString Backend;
    /// The last run's results, an archive (ResultsArchive.h)
    App::PropertyFileIncluded Results;
    /// How the last run ended, in words
    App::PropertyString Status;

    /// The study as a backend is given it. Throws Base::ValueError naming
    /// what cannot be taken: a wall or a fluid without a solid shape.
    Solver::Model buildModel() const;

    /// Starts a run in a thread of its own; why says what is wrong when the
    /// answer is not Ok. One run at a time.
    Solver::Status start(std::string& why);
    struct Progress
    {
        bool running = false;  // a run was started and not finished
        bool done = false;     // its thread is through: finish() will not wait
        double time = 0.0;     // of the last frame, s
        std::size_t frames = 0;
    };
    Progress progress() const;
    /// A steady flow's residuals (docs/FluidSimulation.md sec 14.17): the
    /// fields its solver settles by, their marks, and from the row 'from'
    /// on a row a step -- the step, then each field's. Of the run going on
    /// as it goes, else of the kept results; none of a flow that keeps none.
    struct Residuals
    {
        std::vector<std::string> fields;
        std::vector<double> marks;
        std::vector<double> rows;
    };
    Residuals residuals(std::size_t from) const;
    void cancel();
    /// Waits for the run and keeps its results in Results; a run cancelled
    /// or failed keeps none and leaves the ones before. why as start()'s.
    Solver::Status finish(std::string& why);
    /// start() and finish().
    Solver::Status run(std::string& why);

    /// The kept results, opened when first asked for; nullptr when there
    /// are none. Throws as ArchiveReader does.
    const ArchiveReader* results() const;
    /// Whether the kept results are of another model than the study is now.
    bool isStale() const;
    /// The walls as a frame's particle surface is told of them
    /// (ParticleSurface.h): points on each half the spacing apart, in mm,
    /// the ones the fluid moved where the frame's motions put them. Taken
    /// from the study as it is when first asked -- the parts where they
    /// were modelled, which the playback puts back before it shows a run's
    /// first frame -- and kept until the results or the spacing change.
    /// None when the study's walls cannot be taken.
    std::vector<WallPoint> wallPointsAt(const std::vector<Solver::Motion>& bodies,
                                        double spacing) const;

    static const char* AnalysisEnums[];
    static const char* TurbulenceEnums[];

    const char* getViewProviderName() const override
    {
        return "Gui::ViewProviderDocumentObjectGroup";
    }
    PyObject* getPyObject() override;

protected:
    void onChanged(const App::Property* prop) override;
    void unsetupObject() override;

private:
    struct Run;
    std::unique_ptr<Run> active;
    mutable std::unique_ptr<ArchiveReader> reader;
    mutable std::string readerPath;
    struct WallCache;
    mutable std::shared_ptr<WallCache> wallCache;
};

/// A volume full of fluid when the run starts: the solid of Volume, where it
/// stands. A child of a Study.
class FluidExport InitialFluid: public App::DocumentObject
{
    PROPERTY_HEADER_WITH_OVERRIDE(Fluid::InitialFluid);

public:
    InitialFluid();

    App::PropertyLinkGlobal Volume;
    App::PropertyDensity Density;
    App::PropertyDynamicViscosity Viscosity;

    const char* getViewProviderName() const override
    {
        return "Gui::ViewProviderDocumentObject";
    }
};

/// A part the fluid moves (docs/FluidSimulation.md sec 12 S4): the solid of
/// Part, a wall to the fluid, free of everything but the fluid's push and
/// its own weight from where it stands when the run starts. A child of a
/// Study.
class FluidExport FreeBody: public App::DocumentObject
{
    PROPERTY_HEADER_WITH_OVERRIDE(Fluid::FreeBody);

public:
    FreeBody();

    App::PropertyLinkGlobal Part;
    /// Of the part's solid, the same all through
    App::PropertyDensity Density;

    const char* getViewProviderName() const override
    {
        return "Gui::ViewProviderDocumentObject";
    }
};

/// A flat face the fluid comes in through (docs/FluidSimulation.md sec 12
/// S5), at one speed all over it, square to it: out of the solid the face
/// is of, or the other way when Reversed. A child of a Study.
class FluidExport Inlet: public App::DocumentObject
{
    PROPERTY_HEADER_WITH_OVERRIDE(Fluid::Inlet);

public:
    Inlet();

    App::PropertyLinkSubGlobal Face;
    /// What the fluid comes in by (docs/FluidSimulation.md sec 14.18): its
    /// Velocity, its FlowRate, or of a fluid that fills its space the total
    /// Pressure at the face
    App::PropertyEnumeration Given;
    App::PropertySpeed Velocity;
    App::PropertyVolumeFlowRate FlowRate;
    App::PropertyPressure Pressure;
    App::PropertyBool Reversed;
    App::PropertyDensity Density;
    App::PropertyDynamicViscosity Viscosity;
    /// From when the fluid comes, and until when: an end not after the
    /// start is the run's
    App::PropertyTime StartTime;
    App::PropertyTime EndTime;
    /// What the fluid comes in at, of a study that follows its heat
    App::PropertyTemperature Temperature;

    static const char* GivenEnums[];

    const char* getViewProviderName() const override
    {
        return "Gui::ViewProviderDocumentObject";
    }
};

/// A flat face a steady flow's fluid leaves through (docs/FluidSimulation.md
/// sec 6 F1), held at one pressure. A child of a Study.
class FluidExport Outlet: public App::DocumentObject
{
    PROPERTY_HEADER_WITH_OVERRIDE(Fluid::Outlet);

public:
    Outlet();

    App::PropertyLinkSubGlobal Face;
    /// Over the surroundings'
    App::PropertyPressure Pressure;

    const char* getViewProviderName() const override
    {
        return "Gui::ViewProviderDocumentObject";
    }
};

/// The fluid streaming past the study's walls from far off
/// (docs/FluidSimulation.md sec 14.20): the study makes a box around them,
/// the stream coming in at the box's face upstream at Speed along
/// Direction, leaving at the face downstream, and sliding along its sides;
/// leaning across an axis, it comes in by the face on that side too and
/// leaves by the one opposite (sec 14.25). Upstream, Downstream and Across are how far the
/// box reaches from the walls, in the walls' size; FarCell how large the
/// cells far from them are (0: eight times the resolution). A child of a
/// Study of a fluid that fills its space, which then has no other openings.
class FluidExport FreeStream: public App::DocumentObject
{
    PROPERTY_HEADER_WITH_OVERRIDE(Fluid::FreeStream);

public:
    FreeStream();

    App::PropertyVector Direction;
    App::PropertySpeed Speed;
    App::PropertyDensity Density;
    App::PropertyDynamicViscosity Viscosity;
    /// What the stream comes at, of a study that follows the fluid's heat
    App::PropertyTemperature Temperature;
    App::PropertyFloat Upstream;
    App::PropertyFloat Downstream;
    App::PropertyFloat Across;
    App::PropertyLength FarCell;
    /// How far downstream of the walls the cells stay finer than far from
    /// them, in the walls' size (0: no further than the walls' own cells
    /// reach), and how large those cells are (0: twice the resolution)
    App::PropertyFloat Wake;
    App::PropertyLength WakeCell;
    /// A flow in a plane: the axis the box is only as thick along as the
    /// walls are
    App::PropertyEnumeration Flat;

    static const char* FlatEnums[];

    const char* getViewProviderName() const override
    {
        return "Gui::ViewProviderDocumentObject";
    }
};

/// A flat face of one of a filled space's walls that moves along itself,
/// as a belt or a cavity's lid does (docs/FluidSimulation.md sec 14.16):
/// the fluid at it goes with it. The wall stays where it is. Its velocity is
/// Speed along Direction, the part of it across the face left out. Density
/// and Viscosity are the fluid's where the study has no inlet to say them.
/// A child of a Study.
class FluidExport MovingWall: public App::DocumentObject
{
    PROPERTY_HEADER_WITH_OVERRIDE(Fluid::MovingWall);

public:
    MovingWall();

    App::PropertyLinkSubGlobal Face;
    App::PropertySpeed Speed;
    App::PropertyVector Direction;
    App::PropertyDensity Density;
    App::PropertyDynamicViscosity Viscosity;
    /// The face turns in itself instead (docs/FluidSimulation.md sec
    /// 14.34), as a shaft's or a disc's: about the line through Centre along
    /// Axis, Revolutions a minute, right-handed about the axis. Speed and
    /// Direction are then not read.
    App::PropertyBool Turns;
    App::PropertyVector Axis;
    App::PropertyVector Centre;
    App::PropertyFloat Revolutions;
    /// A revolute joint of an assembly, or the motion giving its speed: a
    /// face that turns turns as the joint does, and Revolutions is not read
    App::PropertyLinkGlobal Joint;

    const char* getViewProviderName() const override
    {
        return "Gui::ViewProviderDocumentObject";
    }
};

/// A round region of a filled space that turns about its own axis, as the
/// space a fan's or a stirrer's blades sweep does (docs/FluidSimulation.md
/// sec 14.36). Region is a part drawn as a cylinder, which says where the
/// region is and what it turns about; it is no wall. The walls in it -- the
/// blades -- turn with it, Revolutions a minute, right-handed about the
/// cylinder's axis as the part has it. Nothing moves in the picture: the
/// flow is the one seen at one moment of the turn. Density and Viscosity
/// are the fluid's where the study has no inlet to say them. A child of a
/// Study.
class FluidExport TurningRegion: public App::DocumentObject
{
    PROPERTY_HEADER_WITH_OVERRIDE(Fluid::TurningRegion);

public:
    TurningRegion();

    App::PropertyLinkGlobal Region;
    App::PropertyFloat Revolutions;
    /// A revolute joint of an assembly, or the motion giving its speed: the
    /// region turns as the joint does, and Revolutions is not read
    App::PropertyLinkGlobal Joint;
    App::PropertyDensity Density;
    App::PropertyDynamicViscosity Viscosity;

    const char* getViewProviderName() const override
    {
        return "Gui::ViewProviderDocumentObject";
    }
};

/// Faces of one of a filled space's walls that are held at a temperature,
/// or give the fluid so much heat an area (docs/FluidSimulation.md sec
/// 14.27): the faces Faces names, or with none named all of the part's. The
/// study's other walls let no heat through. A child of a Study that follows
/// the fluid's heat.
class FluidExport HeatedWall: public App::DocumentObject
{
    PROPERTY_HEADER_WITH_OVERRIDE(Fluid::HeatedWall);

public:
    HeatedWall();

    App::PropertyLinkSubGlobal Faces;
    App::PropertyEnumeration Given;
    App::PropertyTemperature Temperature;
    /// Into the fluid; less than nothing takes heat from it
    App::PropertyHeatFlux HeatFlux;

    static const char* GivenEnums[];

    const char* getViewProviderName() const override
    {
        return "Gui::ViewProviderDocumentObject";
    }
};

/// One of a filled space's walls as a solid part that conducts heat
/// (docs/FluidSimulation.md sec 14.55): the heat goes through it, to and
/// from the fluid at the faces the fluid touches. A heated wall of the
/// same part is then of its other faces. A child of a Study that follows
/// the fluid's heat.
class FluidExport SolidPart: public App::DocumentObject
{
    PROPERTY_HEADER_WITH_OVERRIDE(Fluid::SolidPart);

public:
    SolidPart();

    App::PropertyLinkGlobal Part;
    App::PropertyThermalConductivity Conductivity;

    const char* getViewProviderName() const override
    {
        return "Gui::ViewProviderDocumentObject";
    }
};

/// What a run reports at each frame and keeps: the height of the fluid's
/// surface above Point, the pressure or the temperature at it, or the
/// fluid's force on Part along Direction. A child of a Study.
class FluidExport Monitor: public App::DocumentObject
{
    PROPERTY_HEADER_WITH_OVERRIDE(Fluid::Monitor);

public:
    Monitor();

    App::PropertyEnumeration Kind;
    /// In the document's coordinates
    App::PropertyPosition Point;
    /// Force: the wall the force is on, and the way it is taken along
    App::PropertyLinkGlobal Part;
    App::PropertyVector Direction;
    /// Force, in a free stream: the area its coefficient is taken over; 0:
    /// the part's as the stream sees it
    App::PropertyArea Area;

    static const char* KindEnums[];

    const char* getViewProviderName() const override
    {
        return "Gui::ViewProviderDocumentObject";
    }
};

}  // namespace Fluid
