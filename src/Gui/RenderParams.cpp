/****************************************************************************
 *   Copyright (c) 2026 Zheng Lei (realthunder) <realthunder.dev@gmail.com> *
 *                                                                          *
 *   This file is part of the FreeCAD CAx development system.               *
 *                                                                          *
 *   This library is free software; you can redistribute it and/or          *
 *   modify it under the terms of the GNU Library General Public            *
 *   License as published by the Free Software Foundation; either           *
 *   version 2 of the License, or (at your option) any later version.       *
 *                                                                          *
 *   This library  is distributed in the hope that it will be useful,       *
 *   but WITHOUT ANY WARRANTY; without even the implied warranty of         *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the          *
 *   GNU Library General Public License for more details.                   *
 *                                                                          *
 *   You should have received a copy of the GNU Library General Public      *
 *   License along with this library; see the file COPYING.LIB. If not,     *
 *   write to the Free Software Foundation, Inc., 59 Temple Place,          *
 *   Suite 330, Boston, MA  02111-1307, USA                                 *
 *                                                                          *
 ****************************************************************************/

#include "PreCompiled.h"
#ifndef _PreComp_
# include <algorithm>
# include <boost/algorithm/string/predicate.hpp>
#endif
#include <Inventor/SoRenderManager.h>
#include <Base/Console.h>
#include "Application.h"
#include "Document.h"
#include "Renderer/Renderer.h"
#include "Renderer/SceneServer.h"
#include "View3DInventor.h"
#include "View3DInventorViewer.h"
#include "ViewParams.h"
#include "PreferencePages/DlgSettingsRender.h"

/*[[[cog
import RenderParams
RenderParams.define()
]]]*/

// Auto generated code (Tools/params_utils.py:define)
#include <atomic>
#include <mutex>
#include <shared_mutex>
#include <unordered_map>
#include <App/Application.h>
#include <App/DynamicProperty.h>
#include <App/ParamRegistry.h>
#include "RenderParams.h"
using namespace Gui;

// Auto generated code (Tools/params_utils.py:define)
namespace {
class RenderParamsP: public ParameterGrp::ObserverType {
public:
    ParameterGrp::handle handle;
    std::unordered_map<const char *,void(*)(RenderParamsP*),App::CStringHasher,App::CStringHasher> funcs;
    std::string Type;
    std::atomic<long> OutputTransform;
    std::atomic<double> Exposure;
    std::atomic<long> MaxViewIds;
    std::atomic<long> ReadbackFrameMode;
    std::atomic<long> BackgroundReleaseDelay;
    std::atomic<long> CoarseTessellation;
    std::atomic<long> CoarseDeferFaces;
    std::atomic<bool> CoarseDeferAtLeisure;
    std::atomic<bool> PreMeshOnLoad;
    std::atomic<long> PendingRebuildClaimMs;
    std::atomic<long> PendingRebuildWashMs;
    std::atomic<bool> MeshSkipRedundant;
    std::atomic<bool> MeshSkipFinerResident;
    std::atomic<bool> MeshSkipInvariant;
    std::atomic<bool> ProgressiveLoad;
    std::atomic<long> ProgressiveLoadBudgetMS;
    std::atomic<long> LevelThreads;
    std::atomic<long> LevelMemoryFloorMB;
    std::atomic<bool> LevelDebug;
    std::atomic<long> LevelCeilingSimulateMB;
    std::atomic<long> GpuMemoryBudgetMB;
    std::atomic<double> LevelTolerance;
    std::atomic<double> LevelPressureRelease;
    std::atomic<bool> ClimbHardLimit;
    std::atomic<long> ClimbAdmitBatch;
    std::atomic<long> LevelLandBudgetMS;
    std::atomic<bool> MeshSkipLanded;
    std::atomic<bool> VisualFillOnPool;
    std::atomic<long> VisualFillMinFaces;
    std::atomic<long> WorkerVertexCache;
    std::atomic<long> CaptureBudgetMS;
    std::atomic<long> LevelSlowBuildMS;
    std::atomic<long> DescentOrderBatch;
    std::atomic<bool> DowngradeLedger;
    std::atomic<long> LevelCount;
    std::atomic<double> LevelScale;
    std::atomic<double> LevelBudgetDeadband;
    std::atomic<double> PerViewShownEvictWatermark;
    std::atomic<double> LevelScaleBoxError;
    std::atomic<bool> SimplifyExhausted;
    std::atomic<bool> SimplifyMergeParts;
    std::atomic<double> SimplifyMinReduction;
    std::atomic<bool> ShapeVertices;
    std::atomic<bool> PressureDropEdges;
    std::atomic<long> ElementGateStagger;
    std::atomic<long> TinyElementCutoff;
    std::atomic<bool> LoadDropElements;
    std::atomic<long> ElementTakeInSets;
    std::atomic<long> ElementTakeInKB;
    std::atomic<double> EffectResolution;
    std::atomic<bool> TemporalAccum;
    std::atomic<long> TemporalAccumSamples;
    std::atomic<bool> Occlusion;
    std::atomic<long> OcclusionVisibleTtl;
    std::atomic<long> OcclusionBudget;
    std::atomic<long> OcclusionMinSubtree;
    std::atomic<long> OcclusionMaxHidden;
    std::atomic<long> OcclusionDepthPad;
    std::atomic<long> OcclusionConfirm;
    std::atomic<bool> OcclusionSoftware;
    std::atomic<long> OcclusionOccluderTris;
    std::atomic<long> OcclusionMinOccluder;
    std::atomic<long> OcclusionThreads;
    std::atomic<bool> OcclusionSimd;
    std::atomic<long> OcclusionResolution;
    std::atomic<bool> OcclusionPerInstance;
    std::atomic<long> OcclusionDemoteStreak;
    std::atomic<bool> OcclusionCoarse;
    std::atomic<long> OcclusionCoarseLevel;
    std::atomic<long> OcclusionCoarseMinTris;
    std::atomic<long> OcclusionCoarseBuilds;
    std::atomic<long> OcclusionCoarseBias;
    std::atomic<long> OcclusionCoarseMemory;
    std::atomic<bool> OcclusionBenefitProbe;
    std::atomic<bool> EdgeLines;
    std::atomic<bool> AO;
    std::atomic<bool> Shadow;
    std::atomic<long> AOMethod;
    std::atomic<long> AOSlices;
    std::atomic<long> AOSteps;
    std::atomic<double> AORadius;
    std::atomic<double> AOIntensity;
    std::atomic<double> AOResolution;
    std::atomic<bool> Cavity;
    std::atomic<double> CavityRadius;
    std::atomic<double> CavityValley;
    std::atomic<double> CavityRidge;
    std::atomic<bool> Matcap;
    std::atomic<long> MatcapPreset;
    std::atomic<bool> MatcapFixed;
    std::atomic<long> MatcapCurvature;
    std::atomic<double> MatcapCurvatureRange;
    std::atomic<double> MatcapDraftAngle;
    std::atomic<long> MatcapStripes;
    std::atomic<double> MatcapTint;
    std::atomic<bool> PBR;
    std::atomic<double> PBRMetallic;
    std::atomic<double> PBRRoughness;
    std::string RealisticSetByUser;
    std::atomic<bool> PlainPartLook;
    std::atomic<double> PBRHighlightKnee;
    std::atomic<bool> PBRFromSpecular;
    std::atomic<long> ShininessMapping;
    std::atomic<long> PBREnvPreset;
    std::atomic<double> PBREnvIntensity;
    std::string PBREnvImage;
    std::atomic<bool> PBREnvEmbed;
    std::atomic<bool> PBREnvBackground;
    std::atomic<double> PBREnvBackgroundBrightness;
    std::atomic<double> PBREnvBlur;
    std::atomic<double> BumpScale;
    std::atomic<bool> Parallax;
    std::atomic<bool> Volumetric;
    std::atomic<double> VolumetricIntensity;
    std::atomic<double> VolumetricDensity;
    std::atomic<bool> Caustics;
    std::atomic<double> CausticsIntensity;
    std::atomic<double> CausticsScale;
    std::atomic<double> CausticsSpeed;
    std::atomic<bool> WaterSurface;
    std::atomic<double> WaterWaveStrength;
    std::atomic<double> WaterWaveScale;
    std::atomic<double> WaterWaveSpeed;
    std::atomic<double> WaterAbsorption;
    std::atomic<double> WaterInscatter;
    std::atomic<bool> WaterRefraction;
    std::atomic<bool> WaterReflection;
    std::atomic<bool> WaterPlanarReflection;
    std::atomic<bool> WaterShadow;
    std::atomic<long> WaterRippleType;
    std::atomic<double> WaterRippleDensity;
    std::atomic<double> WaterImpactStrength;
    std::atomic<double> WaterImpactLife;
    std::atomic<double> WaterShadowWobble;
    std::atomic<bool> Bloom;
    std::atomic<double> BloomThreshold;
    std::atomic<double> BloomIntensity;
    std::atomic<double> BloomRadius;
    std::atomic<bool> Light;
    std::atomic<double> LightIntensity;
    std::atomic<double> LightDirectionX;
    std::atomic<double> LightDirectionY;
    std::atomic<double> LightDirectionZ;
    std::atomic<unsigned long> LightColor;
    std::atomic<bool> LightSpot;
    std::atomic<double> LightPositionX;
    std::atomic<double> LightPositionY;
    std::atomic<double> LightPositionZ;
    std::atomic<double> LightCutOffAngle;
    std::atomic<double> LightDropOffRate;
    std::atomic<bool> SunDisc;
    std::atomic<double> SunDiscSize;
    std::atomic<bool> GroundReflection;
    std::atomic<double> GroundReflectionIntensity;
    std::atomic<double> GroundReflectionIntensityClassic;
    std::string CyclesDevice;
    std::atomic<long> CyclesSamples;
    std::atomic<double> CyclesTimeLimit;
    std::atomic<bool> CyclesDenoise;
    std::atomic<long> CyclesPixelSize;
    std::atomic<long> CyclesMaxStreams;
    std::atomic<long> DebugViewMode;
    std::atomic<bool> DebugFreezeFrame;
    std::atomic<bool> DebugLabel;
    std::atomic<bool> DebugTiming;
    std::atomic<bool> DebugDelta;
    std::atomic<bool> DebugCoverage;
    std::atomic<bool> DebugProxyCut;
    std::atomic<bool> DebugOcclusion;
    std::atomic<bool> DebugProxyGen;
    std::atomic<bool> DebugCullAudit;
    std::atomic<bool> DebugCullBounds;
    std::atomic<long> Sync;
    mutable std::shared_mutex valueLock;

    // Auto generated code (Tools/params_utils.py:define)
    RenderParamsP() {
        handle = App::GetApplication().GetParameterGroupByPath("User parameter:BaseApp/Preferences/View/Render");
        handle->Attach(this);

        Type = this->handle->GetASCII("Type", "Default");
        funcs["Type"] = &RenderParamsP::updateType;
        OutputTransform = this->handle->GetInt("OutputTransform", 1);
        funcs["OutputTransform"] = &RenderParamsP::updateOutputTransform;
        Exposure = this->handle->GetFloat("Exposure", 1.0);
        funcs["Exposure"] = &RenderParamsP::updateExposure;
        MaxViewIds = this->handle->GetInt("MaxViewIds", 1024);
        funcs["MaxViewIds"] = &RenderParamsP::updateMaxViewIds;
        ReadbackFrameMode = this->handle->GetInt("ReadbackFrameMode", 1);
        funcs["ReadbackFrameMode"] = &RenderParamsP::updateReadbackFrameMode;
        BackgroundReleaseDelay = this->handle->GetInt("BackgroundReleaseDelay", 1000);
        funcs["BackgroundReleaseDelay"] = &RenderParamsP::updateBackgroundReleaseDelay;
        CoarseTessellation = this->handle->GetInt("CoarseTessellation", 2);
        funcs["CoarseTessellation"] = &RenderParamsP::updateCoarseTessellation;
        CoarseDeferFaces = this->handle->GetInt("CoarseDeferFaces", 1000);
        funcs["CoarseDeferFaces"] = &RenderParamsP::updateCoarseDeferFaces;
        CoarseDeferAtLeisure = this->handle->GetBool("CoarseDeferAtLeisure", true);
        funcs["CoarseDeferAtLeisure"] = &RenderParamsP::updateCoarseDeferAtLeisure;
        PreMeshOnLoad = this->handle->GetBool("PreMeshOnLoad", true);
        funcs["PreMeshOnLoad"] = &RenderParamsP::updatePreMeshOnLoad;
        PendingRebuildClaimMs = this->handle->GetInt("PendingRebuildClaimMs", 100);
        funcs["PendingRebuildClaimMs"] = &RenderParamsP::updatePendingRebuildClaimMs;
        PendingRebuildWashMs = this->handle->GetInt("PendingRebuildWashMs", 250);
        funcs["PendingRebuildWashMs"] = &RenderParamsP::updatePendingRebuildWashMs;
        MeshSkipRedundant = this->handle->GetBool("MeshSkipRedundant", true);
        funcs["MeshSkipRedundant"] = &RenderParamsP::updateMeshSkipRedundant;
        MeshSkipFinerResident = this->handle->GetBool("MeshSkipFinerResident", false);
        funcs["MeshSkipFinerResident"] = &RenderParamsP::updateMeshSkipFinerResident;
        MeshSkipInvariant = this->handle->GetBool("MeshSkipInvariant", true);
        funcs["MeshSkipInvariant"] = &RenderParamsP::updateMeshSkipInvariant;
        ProgressiveLoad = this->handle->GetBool("ProgressiveLoad", true);
        funcs["ProgressiveLoad"] = &RenderParamsP::updateProgressiveLoad;
        ProgressiveLoadBudgetMS = this->handle->GetInt("ProgressiveLoadBudgetMS", 100);
        funcs["ProgressiveLoadBudgetMS"] = &RenderParamsP::updateProgressiveLoadBudgetMS;
        LevelThreads = this->handle->GetInt("LevelThreads", 0);
        funcs["LevelThreads"] = &RenderParamsP::updateLevelThreads;
        LevelMemoryFloorMB = this->handle->GetInt("LevelMemoryFloorMB", 0);
        funcs["LevelMemoryFloorMB"] = &RenderParamsP::updateLevelMemoryFloorMB;
        LevelDebug = this->handle->GetBool("LevelDebug", false);
        funcs["LevelDebug"] = &RenderParamsP::updateLevelDebug;
        LevelCeilingSimulateMB = this->handle->GetInt("LevelCeilingSimulateMB", 0);
        funcs["LevelCeilingSimulateMB"] = &RenderParamsP::updateLevelCeilingSimulateMB;
        GpuMemoryBudgetMB = this->handle->GetInt("GpuMemoryBudgetMB", 0);
        funcs["GpuMemoryBudgetMB"] = &RenderParamsP::updateGpuMemoryBudgetMB;
        LevelTolerance = this->handle->GetFloat("LevelTolerance", 2.0);
        funcs["LevelTolerance"] = &RenderParamsP::updateLevelTolerance;
        LevelPressureRelease = this->handle->GetFloat("LevelPressureRelease", 0.5);
        funcs["LevelPressureRelease"] = &RenderParamsP::updateLevelPressureRelease;
        ClimbHardLimit = this->handle->GetBool("ClimbHardLimit", true);
        funcs["ClimbHardLimit"] = &RenderParamsP::updateClimbHardLimit;
        ClimbAdmitBatch = this->handle->GetInt("ClimbAdmitBatch", 64);
        funcs["ClimbAdmitBatch"] = &RenderParamsP::updateClimbAdmitBatch;
        LevelLandBudgetMS = this->handle->GetInt("LevelLandBudgetMS", 50);
        funcs["LevelLandBudgetMS"] = &RenderParamsP::updateLevelLandBudgetMS;
        MeshSkipLanded = this->handle->GetBool("MeshSkipLanded", true);
        funcs["MeshSkipLanded"] = &RenderParamsP::updateMeshSkipLanded;
        VisualFillOnPool = this->handle->GetBool("VisualFillOnPool", true);
        funcs["VisualFillOnPool"] = &RenderParamsP::updateVisualFillOnPool;
        VisualFillMinFaces = this->handle->GetInt("VisualFillMinFaces", 500);
        funcs["VisualFillMinFaces"] = &RenderParamsP::updateVisualFillMinFaces;
        WorkerVertexCache = this->handle->GetInt("WorkerVertexCache", 1);
        funcs["WorkerVertexCache"] = &RenderParamsP::updateWorkerVertexCache;
        CaptureBudgetMS = this->handle->GetInt("CaptureBudgetMS", 50);
        funcs["CaptureBudgetMS"] = &RenderParamsP::updateCaptureBudgetMS;
        LevelSlowBuildMS = this->handle->GetInt("LevelSlowBuildMS", 200);
        funcs["LevelSlowBuildMS"] = &RenderParamsP::updateLevelSlowBuildMS;
        DescentOrderBatch = this->handle->GetInt("DescentOrderBatch", 64);
        funcs["DescentOrderBatch"] = &RenderParamsP::updateDescentOrderBatch;
        DowngradeLedger = this->handle->GetBool("DowngradeLedger", true);
        funcs["DowngradeLedger"] = &RenderParamsP::updateDowngradeLedger;
        LevelCount = this->handle->GetInt("LevelCount", 8);
        funcs["LevelCount"] = &RenderParamsP::updateLevelCount;
        LevelScale = this->handle->GetFloat("LevelScale", 2.0);
        funcs["LevelScale"] = &RenderParamsP::updateLevelScale;
        LevelBudgetDeadband = this->handle->GetFloat("LevelBudgetDeadband", 0.03);
        funcs["LevelBudgetDeadband"] = &RenderParamsP::updateLevelBudgetDeadband;
        PerViewShownEvictWatermark = this->handle->GetFloat("PerViewShownEvictWatermark", 0.9);
        funcs["PerViewShownEvictWatermark"] = &RenderParamsP::updatePerViewShownEvictWatermark;
        LevelScaleBoxError = this->handle->GetFloat("LevelScaleBoxError", 0.25);
        funcs["LevelScaleBoxError"] = &RenderParamsP::updateLevelScaleBoxError;
        SimplifyExhausted = this->handle->GetBool("SimplifyExhausted", true);
        funcs["SimplifyExhausted"] = &RenderParamsP::updateSimplifyExhausted;
        SimplifyMergeParts = this->handle->GetBool("SimplifyMergeParts", false);
        funcs["SimplifyMergeParts"] = &RenderParamsP::updateSimplifyMergeParts;
        SimplifyMinReduction = this->handle->GetFloat("SimplifyMinReduction", 20.0);
        funcs["SimplifyMinReduction"] = &RenderParamsP::updateSimplifyMinReduction;
        ShapeVertices = this->handle->GetBool("ShapeVertices", true);
        funcs["ShapeVertices"] = &RenderParamsP::updateShapeVertices;
        PressureDropEdges = this->handle->GetBool("PressureDropEdges", true);
        funcs["PressureDropEdges"] = &RenderParamsP::updatePressureDropEdges;
        ElementGateStagger = this->handle->GetInt("ElementGateStagger", 15);
        funcs["ElementGateStagger"] = &RenderParamsP::updateElementGateStagger;
        TinyElementCutoff = this->handle->GetInt("TinyElementCutoff", 0);
        funcs["TinyElementCutoff"] = &RenderParamsP::updateTinyElementCutoff;
        LoadDropElements = this->handle->GetBool("LoadDropElements", true);
        funcs["LoadDropElements"] = &RenderParamsP::updateLoadDropElements;
        ElementTakeInSets = this->handle->GetInt("ElementTakeInSets", 1000);
        funcs["ElementTakeInSets"] = &RenderParamsP::updateElementTakeInSets;
        ElementTakeInKB = this->handle->GetInt("ElementTakeInKB", 0);
        funcs["ElementTakeInKB"] = &RenderParamsP::updateElementTakeInKB;
        EffectResolution = this->handle->GetFloat("EffectResolution", 1.0);
        funcs["EffectResolution"] = &RenderParamsP::updateEffectResolution;
        TemporalAccum = this->handle->GetBool("TemporalAccum", false);
        funcs["TemporalAccum"] = &RenderParamsP::updateTemporalAccum;
        TemporalAccumSamples = this->handle->GetInt("TemporalAccumSamples", 32);
        funcs["TemporalAccumSamples"] = &RenderParamsP::updateTemporalAccumSamples;
        Occlusion = this->handle->GetBool("Occlusion", false);
        funcs["Occlusion"] = &RenderParamsP::updateOcclusion;
        OcclusionVisibleTtl = this->handle->GetInt("OcclusionVisibleTtl", 6);
        funcs["OcclusionVisibleTtl"] = &RenderParamsP::updateOcclusionVisibleTtl;
        OcclusionBudget = this->handle->GetInt("OcclusionBudget", 128);
        funcs["OcclusionBudget"] = &RenderParamsP::updateOcclusionBudget;
        OcclusionMinSubtree = this->handle->GetInt("OcclusionMinSubtree", 8);
        funcs["OcclusionMinSubtree"] = &RenderParamsP::updateOcclusionMinSubtree;
        OcclusionMaxHidden = this->handle->GetInt("OcclusionMaxHidden", 120);
        funcs["OcclusionMaxHidden"] = &RenderParamsP::updateOcclusionMaxHidden;
        OcclusionDepthPad = this->handle->GetInt("OcclusionDepthPad", 16);
        funcs["OcclusionDepthPad"] = &RenderParamsP::updateOcclusionDepthPad;
        OcclusionConfirm = this->handle->GetInt("OcclusionConfirm", 2);
        funcs["OcclusionConfirm"] = &RenderParamsP::updateOcclusionConfirm;
        OcclusionSoftware = this->handle->GetBool("OcclusionSoftware", true);
        funcs["OcclusionSoftware"] = &RenderParamsP::updateOcclusionSoftware;
        OcclusionOccluderTris = this->handle->GetInt("OcclusionOccluderTris", 250000);
        funcs["OcclusionOccluderTris"] = &RenderParamsP::updateOcclusionOccluderTris;
        OcclusionMinOccluder = this->handle->GetInt("OcclusionMinOccluder", 24);
        funcs["OcclusionMinOccluder"] = &RenderParamsP::updateOcclusionMinOccluder;
        OcclusionThreads = this->handle->GetInt("OcclusionThreads", 0);
        funcs["OcclusionThreads"] = &RenderParamsP::updateOcclusionThreads;
        OcclusionSimd = this->handle->GetBool("OcclusionSimd", true);
        funcs["OcclusionSimd"] = &RenderParamsP::updateOcclusionSimd;
        OcclusionResolution = this->handle->GetInt("OcclusionResolution", 1);
        funcs["OcclusionResolution"] = &RenderParamsP::updateOcclusionResolution;
        OcclusionPerInstance = this->handle->GetBool("OcclusionPerInstance", true);
        funcs["OcclusionPerInstance"] = &RenderParamsP::updateOcclusionPerInstance;
        OcclusionDemoteStreak = this->handle->GetInt("OcclusionDemoteStreak", 8);
        funcs["OcclusionDemoteStreak"] = &RenderParamsP::updateOcclusionDemoteStreak;
        OcclusionCoarse = this->handle->GetBool("OcclusionCoarse", false);
        funcs["OcclusionCoarse"] = &RenderParamsP::updateOcclusionCoarse;
        OcclusionCoarseLevel = this->handle->GetInt("OcclusionCoarseLevel", 2);
        funcs["OcclusionCoarseLevel"] = &RenderParamsP::updateOcclusionCoarseLevel;
        OcclusionCoarseMinTris = this->handle->GetInt("OcclusionCoarseMinTris", 512);
        funcs["OcclusionCoarseMinTris"] = &RenderParamsP::updateOcclusionCoarseMinTris;
        OcclusionCoarseBuilds = this->handle->GetInt("OcclusionCoarseBuilds", 8);
        funcs["OcclusionCoarseBuilds"] = &RenderParamsP::updateOcclusionCoarseBuilds;
        OcclusionCoarseBias = this->handle->GetInt("OcclusionCoarseBias", 100);
        funcs["OcclusionCoarseBias"] = &RenderParamsP::updateOcclusionCoarseBias;
        OcclusionCoarseMemory = this->handle->GetInt("OcclusionCoarseMemory", 64);
        funcs["OcclusionCoarseMemory"] = &RenderParamsP::updateOcclusionCoarseMemory;
        OcclusionBenefitProbe = this->handle->GetBool("OcclusionBenefitProbe", false);
        funcs["OcclusionBenefitProbe"] = &RenderParamsP::updateOcclusionBenefitProbe;
        EdgeLines = this->handle->GetBool("EdgeLines", true);
        funcs["EdgeLines"] = &RenderParamsP::updateEdgeLines;
        AO = this->handle->GetBool("AO", false);
        funcs["AO"] = &RenderParamsP::updateAO;
        Shadow = this->handle->GetBool("Shadow", true);
        funcs["Shadow"] = &RenderParamsP::updateShadow;
        AOMethod = this->handle->GetInt("AOMethod", 0);
        funcs["AOMethod"] = &RenderParamsP::updateAOMethod;
        AOSlices = this->handle->GetInt("AOSlices", 9);
        funcs["AOSlices"] = &RenderParamsP::updateAOSlices;
        AOSteps = this->handle->GetInt("AOSteps", 3);
        funcs["AOSteps"] = &RenderParamsP::updateAOSteps;
        AORadius = this->handle->GetFloat("AORadius", 0.0);
        funcs["AORadius"] = &RenderParamsP::updateAORadius;
        AOIntensity = this->handle->GetFloat("AOIntensity", 0.6);
        funcs["AOIntensity"] = &RenderParamsP::updateAOIntensity;
        AOResolution = this->handle->GetFloat("AOResolution", 1.0);
        funcs["AOResolution"] = &RenderParamsP::updateAOResolution;
        Cavity = this->handle->GetBool("Cavity", true);
        funcs["Cavity"] = &RenderParamsP::updateCavity;
        CavityRadius = this->handle->GetFloat("CavityRadius", 1.0);
        funcs["CavityRadius"] = &RenderParamsP::updateCavityRadius;
        CavityValley = this->handle->GetFloat("CavityValley", 1.0);
        funcs["CavityValley"] = &RenderParamsP::updateCavityValley;
        CavityRidge = this->handle->GetFloat("CavityRidge", 0.5);
        funcs["CavityRidge"] = &RenderParamsP::updateCavityRidge;
        Matcap = this->handle->GetBool("Matcap", false);
        funcs["Matcap"] = &RenderParamsP::updateMatcap;
        MatcapPreset = this->handle->GetInt("MatcapPreset", 0);
        funcs["MatcapPreset"] = &RenderParamsP::updateMatcapPreset;
        MatcapFixed = this->handle->GetBool("MatcapFixed", false);
        funcs["MatcapFixed"] = &RenderParamsP::updateMatcapFixed;
        MatcapCurvature = this->handle->GetInt("MatcapCurvature", 1);
        funcs["MatcapCurvature"] = &RenderParamsP::updateMatcapCurvature;
        MatcapCurvatureRange = this->handle->GetFloat("MatcapCurvatureRange", 0.1);
        funcs["MatcapCurvatureRange"] = &RenderParamsP::updateMatcapCurvatureRange;
        MatcapDraftAngle = this->handle->GetFloat("MatcapDraftAngle", 1.0);
        funcs["MatcapDraftAngle"] = &RenderParamsP::updateMatcapDraftAngle;
        MatcapStripes = this->handle->GetInt("MatcapStripes", 6);
        funcs["MatcapStripes"] = &RenderParamsP::updateMatcapStripes;
        MatcapTint = this->handle->GetFloat("MatcapTint", 1.0);
        funcs["MatcapTint"] = &RenderParamsP::updateMatcapTint;
        PBR = this->handle->GetBool("PBR", false);
        funcs["PBR"] = &RenderParamsP::updatePBR;
        PBRMetallic = this->handle->GetFloat("PBRMetallic", 0.0);
        funcs["PBRMetallic"] = &RenderParamsP::updatePBRMetallic;
        PBRRoughness = this->handle->GetFloat("PBRRoughness", 0.0);
        funcs["PBRRoughness"] = &RenderParamsP::updatePBRRoughness;
        RealisticSetByUser = this->handle->GetASCII("RealisticSetByUser", "");
        funcs["RealisticSetByUser"] = &RenderParamsP::updateRealisticSetByUser;
        PlainPartLook = this->handle->GetBool("PlainPartLook", false);
        funcs["PlainPartLook"] = &RenderParamsP::updatePlainPartLook;
        PBRHighlightKnee = this->handle->GetFloat("PBRHighlightKnee", 1.0);
        funcs["PBRHighlightKnee"] = &RenderParamsP::updatePBRHighlightKnee;
        PBRFromSpecular = this->handle->GetBool("PBRFromSpecular", true);
        funcs["PBRFromSpecular"] = &RenderParamsP::updatePBRFromSpecular;
        ShininessMapping = this->handle->GetInt("ShininessMapping", 1);
        funcs["ShininessMapping"] = &RenderParamsP::updateShininessMapping;
        PBREnvPreset = this->handle->GetInt("PBREnvPreset", 1);
        funcs["PBREnvPreset"] = &RenderParamsP::updatePBREnvPreset;
        PBREnvIntensity = this->handle->GetFloat("PBREnvIntensity", 1.0);
        funcs["PBREnvIntensity"] = &RenderParamsP::updatePBREnvIntensity;
        PBREnvImage = this->handle->GetASCII("PBREnvImage", "");
        funcs["PBREnvImage"] = &RenderParamsP::updatePBREnvImage;
        PBREnvEmbed = this->handle->GetBool("PBREnvEmbed", true);
        funcs["PBREnvEmbed"] = &RenderParamsP::updatePBREnvEmbed;
        PBREnvBackground = this->handle->GetBool("PBREnvBackground", true);
        funcs["PBREnvBackground"] = &RenderParamsP::updatePBREnvBackground;
        PBREnvBackgroundBrightness = this->handle->GetFloat("PBREnvBackgroundBrightness", 1.0);
        funcs["PBREnvBackgroundBrightness"] = &RenderParamsP::updatePBREnvBackgroundBrightness;
        PBREnvBlur = this->handle->GetFloat("PBREnvBlur", 0.25);
        funcs["PBREnvBlur"] = &RenderParamsP::updatePBREnvBlur;
        BumpScale = this->handle->GetFloat("BumpScale", 1.0);
        funcs["BumpScale"] = &RenderParamsP::updateBumpScale;
        Parallax = this->handle->GetBool("Parallax", true);
        funcs["Parallax"] = &RenderParamsP::updateParallax;
        Volumetric = this->handle->GetBool("Volumetric", false);
        funcs["Volumetric"] = &RenderParamsP::updateVolumetric;
        VolumetricIntensity = this->handle->GetFloat("VolumetricIntensity", 1.0);
        funcs["VolumetricIntensity"] = &RenderParamsP::updateVolumetricIntensity;
        VolumetricDensity = this->handle->GetFloat("VolumetricDensity", 0.0);
        funcs["VolumetricDensity"] = &RenderParamsP::updateVolumetricDensity;
        Caustics = this->handle->GetBool("Caustics", false);
        funcs["Caustics"] = &RenderParamsP::updateCaustics;
        CausticsIntensity = this->handle->GetFloat("CausticsIntensity", 1.0);
        funcs["CausticsIntensity"] = &RenderParamsP::updateCausticsIntensity;
        CausticsScale = this->handle->GetFloat("CausticsScale", 0.0);
        funcs["CausticsScale"] = &RenderParamsP::updateCausticsScale;
        CausticsSpeed = this->handle->GetFloat("CausticsSpeed", 1.0);
        funcs["CausticsSpeed"] = &RenderParamsP::updateCausticsSpeed;
        WaterSurface = this->handle->GetBool("WaterSurface", false);
        funcs["WaterSurface"] = &RenderParamsP::updateWaterSurface;
        WaterWaveStrength = this->handle->GetFloat("WaterWaveStrength", 0.3);
        funcs["WaterWaveStrength"] = &RenderParamsP::updateWaterWaveStrength;
        WaterWaveScale = this->handle->GetFloat("WaterWaveScale", 0.0);
        funcs["WaterWaveScale"] = &RenderParamsP::updateWaterWaveScale;
        WaterWaveSpeed = this->handle->GetFloat("WaterWaveSpeed", 1.0);
        funcs["WaterWaveSpeed"] = &RenderParamsP::updateWaterWaveSpeed;
        WaterAbsorption = this->handle->GetFloat("WaterAbsorption", 0.2);
        funcs["WaterAbsorption"] = &RenderParamsP::updateWaterAbsorption;
        WaterInscatter = this->handle->GetFloat("WaterInscatter", 0.5);
        funcs["WaterInscatter"] = &RenderParamsP::updateWaterInscatter;
        WaterRefraction = this->handle->GetBool("WaterRefraction", true);
        funcs["WaterRefraction"] = &RenderParamsP::updateWaterRefraction;
        WaterReflection = this->handle->GetBool("WaterReflection", true);
        funcs["WaterReflection"] = &RenderParamsP::updateWaterReflection;
        WaterPlanarReflection = this->handle->GetBool("WaterPlanarReflection", true);
        funcs["WaterPlanarReflection"] = &RenderParamsP::updateWaterPlanarReflection;
        WaterShadow = this->handle->GetBool("WaterShadow", true);
        funcs["WaterShadow"] = &RenderParamsP::updateWaterShadow;
        WaterRippleType = this->handle->GetInt("WaterRippleType", 0);
        funcs["WaterRippleType"] = &RenderParamsP::updateWaterRippleType;
        WaterRippleDensity = this->handle->GetFloat("WaterRippleDensity", 1.0);
        funcs["WaterRippleDensity"] = &RenderParamsP::updateWaterRippleDensity;
        WaterImpactStrength = this->handle->GetFloat("WaterImpactStrength", 1.0);
        funcs["WaterImpactStrength"] = &RenderParamsP::updateWaterImpactStrength;
        WaterImpactLife = this->handle->GetFloat("WaterImpactLife", 1.1);
        funcs["WaterImpactLife"] = &RenderParamsP::updateWaterImpactLife;
        WaterShadowWobble = this->handle->GetFloat("WaterShadowWobble", 1.0);
        funcs["WaterShadowWobble"] = &RenderParamsP::updateWaterShadowWobble;
        Bloom = this->handle->GetBool("Bloom", false);
        funcs["Bloom"] = &RenderParamsP::updateBloom;
        BloomThreshold = this->handle->GetFloat("BloomThreshold", 0.9);
        funcs["BloomThreshold"] = &RenderParamsP::updateBloomThreshold;
        BloomIntensity = this->handle->GetFloat("BloomIntensity", 1.0);
        funcs["BloomIntensity"] = &RenderParamsP::updateBloomIntensity;
        BloomRadius = this->handle->GetFloat("BloomRadius", 1.0);
        funcs["BloomRadius"] = &RenderParamsP::updateBloomRadius;
        Light = this->handle->GetBool("Light", false);
        funcs["Light"] = &RenderParamsP::updateLight;
        LightIntensity = this->handle->GetFloat("LightIntensity", 0.8);
        funcs["LightIntensity"] = &RenderParamsP::updateLightIntensity;
        LightDirectionX = this->handle->GetFloat("LightDirectionX", -1.0);
        funcs["LightDirectionX"] = &RenderParamsP::updateLightDirectionX;
        LightDirectionY = this->handle->GetFloat("LightDirectionY", -1.0);
        funcs["LightDirectionY"] = &RenderParamsP::updateLightDirectionY;
        LightDirectionZ = this->handle->GetFloat("LightDirectionZ", -1.0);
        funcs["LightDirectionZ"] = &RenderParamsP::updateLightDirectionZ;
        LightColor = this->handle->GetUnsigned("LightColor", 0xF0FDFFFF);
        funcs["LightColor"] = &RenderParamsP::updateLightColor;
        LightSpot = this->handle->GetBool("LightSpot", false);
        funcs["LightSpot"] = &RenderParamsP::updateLightSpot;
        LightPositionX = this->handle->GetFloat("LightPositionX", 0.0);
        funcs["LightPositionX"] = &RenderParamsP::updateLightPositionX;
        LightPositionY = this->handle->GetFloat("LightPositionY", 0.0);
        funcs["LightPositionY"] = &RenderParamsP::updateLightPositionY;
        LightPositionZ = this->handle->GetFloat("LightPositionZ", 0.0);
        funcs["LightPositionZ"] = &RenderParamsP::updateLightPositionZ;
        LightCutOffAngle = this->handle->GetFloat("LightCutOffAngle", 45.0);
        funcs["LightCutOffAngle"] = &RenderParamsP::updateLightCutOffAngle;
        LightDropOffRate = this->handle->GetFloat("LightDropOffRate", 0.0);
        funcs["LightDropOffRate"] = &RenderParamsP::updateLightDropOffRate;
        SunDisc = this->handle->GetBool("SunDisc", false);
        funcs["SunDisc"] = &RenderParamsP::updateSunDisc;
        SunDiscSize = this->handle->GetFloat("SunDiscSize", 1.5);
        funcs["SunDiscSize"] = &RenderParamsP::updateSunDiscSize;
        GroundReflection = this->handle->GetBool("GroundReflection", false);
        funcs["GroundReflection"] = &RenderParamsP::updateGroundReflection;
        GroundReflectionIntensity = this->handle->GetFloat("GroundReflectionIntensity", 0.4);
        funcs["GroundReflectionIntensity"] = &RenderParamsP::updateGroundReflectionIntensity;
        GroundReflectionIntensityClassic = this->handle->GetFloat("GroundReflectionIntensityClassic", 0.15);
        funcs["GroundReflectionIntensityClassic"] = &RenderParamsP::updateGroundReflectionIntensityClassic;
        CyclesDevice = this->handle->GetASCII("CyclesDevice", "CPU");
        funcs["CyclesDevice"] = &RenderParamsP::updateCyclesDevice;
        CyclesSamples = this->handle->GetInt("CyclesSamples", 256);
        funcs["CyclesSamples"] = &RenderParamsP::updateCyclesSamples;
        CyclesTimeLimit = this->handle->GetFloat("CyclesTimeLimit", 0.0);
        funcs["CyclesTimeLimit"] = &RenderParamsP::updateCyclesTimeLimit;
        CyclesDenoise = this->handle->GetBool("CyclesDenoise", true);
        funcs["CyclesDenoise"] = &RenderParamsP::updateCyclesDenoise;
        CyclesPixelSize = this->handle->GetInt("CyclesPixelSize", 1);
        funcs["CyclesPixelSize"] = &RenderParamsP::updateCyclesPixelSize;
        CyclesMaxStreams = this->handle->GetInt("CyclesMaxStreams", 4);
        funcs["CyclesMaxStreams"] = &RenderParamsP::updateCyclesMaxStreams;
        DebugViewMode = this->handle->GetInt("DebugViewMode", 0);
        funcs["DebugViewMode"] = &RenderParamsP::updateDebugViewMode;
        DebugFreezeFrame = this->handle->GetBool("DebugFreezeFrame", false);
        funcs["DebugFreezeFrame"] = &RenderParamsP::updateDebugFreezeFrame;
        DebugLabel = this->handle->GetBool("DebugLabel", false);
        funcs["DebugLabel"] = &RenderParamsP::updateDebugLabel;
        DebugTiming = this->handle->GetBool("DebugTiming", false);
        funcs["DebugTiming"] = &RenderParamsP::updateDebugTiming;
        DebugDelta = this->handle->GetBool("DebugDelta", false);
        funcs["DebugDelta"] = &RenderParamsP::updateDebugDelta;
        DebugCoverage = this->handle->GetBool("DebugCoverage", false);
        funcs["DebugCoverage"] = &RenderParamsP::updateDebugCoverage;
        DebugProxyCut = this->handle->GetBool("DebugProxyCut", false);
        funcs["DebugProxyCut"] = &RenderParamsP::updateDebugProxyCut;
        DebugOcclusion = this->handle->GetBool("DebugOcclusion", false);
        funcs["DebugOcclusion"] = &RenderParamsP::updateDebugOcclusion;
        DebugProxyGen = this->handle->GetBool("DebugProxyGen", false);
        funcs["DebugProxyGen"] = &RenderParamsP::updateDebugProxyGen;
        DebugCullAudit = this->handle->GetBool("DebugCullAudit", false);
        funcs["DebugCullAudit"] = &RenderParamsP::updateDebugCullAudit;
        DebugCullBounds = this->handle->GetBool("DebugCullBounds", false);
        funcs["DebugCullBounds"] = &RenderParamsP::updateDebugCullBounds;
        Sync = this->handle->GetInt("Sync", 2);
        funcs["Sync"] = &RenderParamsP::updateSync;
    }

    // Auto generated code (Tools/params_utils.py:define)
    ~RenderParamsP() override = default;

    // Auto generated code (Tools/params_utils.py:define)
    void OnChange(Base::Subject<const char*> &, const char* sReason) override {
        if(!sReason)
            return;
        auto it = funcs.find(sReason);
        if(it == funcs.end())
            return;
        it->second(this);
        RenderParams::onRenderParamChanged(sReason);
    }


    // Auto generated code (Tools/params_utils.py:define)
    static void updateType(RenderParamsP *self) {
        auto v = self->handle->GetASCII("Type", "Default");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->Type = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateOutputTransform(RenderParamsP *self) {
        self->OutputTransform = self->handle->GetInt("OutputTransform", 1);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateExposure(RenderParamsP *self) {
        self->Exposure = self->handle->GetFloat("Exposure", 1.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateMaxViewIds(RenderParamsP *self) {
        self->MaxViewIds = self->handle->GetInt("MaxViewIds", 1024);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateReadbackFrameMode(RenderParamsP *self) {
        self->ReadbackFrameMode = self->handle->GetInt("ReadbackFrameMode", 1);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateBackgroundReleaseDelay(RenderParamsP *self) {
        self->BackgroundReleaseDelay = self->handle->GetInt("BackgroundReleaseDelay", 1000);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateCoarseTessellation(RenderParamsP *self) {
        self->CoarseTessellation = self->handle->GetInt("CoarseTessellation", 2);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateCoarseDeferFaces(RenderParamsP *self) {
        self->CoarseDeferFaces = self->handle->GetInt("CoarseDeferFaces", 1000);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateCoarseDeferAtLeisure(RenderParamsP *self) {
        self->CoarseDeferAtLeisure = self->handle->GetBool("CoarseDeferAtLeisure", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePreMeshOnLoad(RenderParamsP *self) {
        self->PreMeshOnLoad = self->handle->GetBool("PreMeshOnLoad", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePendingRebuildClaimMs(RenderParamsP *self) {
        self->PendingRebuildClaimMs = self->handle->GetInt("PendingRebuildClaimMs", 100);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePendingRebuildWashMs(RenderParamsP *self) {
        self->PendingRebuildWashMs = self->handle->GetInt("PendingRebuildWashMs", 250);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateMeshSkipRedundant(RenderParamsP *self) {
        self->MeshSkipRedundant = self->handle->GetBool("MeshSkipRedundant", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateMeshSkipFinerResident(RenderParamsP *self) {
        self->MeshSkipFinerResident = self->handle->GetBool("MeshSkipFinerResident", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateMeshSkipInvariant(RenderParamsP *self) {
        self->MeshSkipInvariant = self->handle->GetBool("MeshSkipInvariant", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateProgressiveLoad(RenderParamsP *self) {
        self->ProgressiveLoad = self->handle->GetBool("ProgressiveLoad", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateProgressiveLoadBudgetMS(RenderParamsP *self) {
        self->ProgressiveLoadBudgetMS = self->handle->GetInt("ProgressiveLoadBudgetMS", 100);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLevelThreads(RenderParamsP *self) {
        self->LevelThreads = self->handle->GetInt("LevelThreads", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLevelMemoryFloorMB(RenderParamsP *self) {
        self->LevelMemoryFloorMB = self->handle->GetInt("LevelMemoryFloorMB", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLevelDebug(RenderParamsP *self) {
        self->LevelDebug = self->handle->GetBool("LevelDebug", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLevelCeilingSimulateMB(RenderParamsP *self) {
        self->LevelCeilingSimulateMB = self->handle->GetInt("LevelCeilingSimulateMB", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateGpuMemoryBudgetMB(RenderParamsP *self) {
        self->GpuMemoryBudgetMB = self->handle->GetInt("GpuMemoryBudgetMB", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLevelTolerance(RenderParamsP *self) {
        self->LevelTolerance = self->handle->GetFloat("LevelTolerance", 2.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLevelPressureRelease(RenderParamsP *self) {
        self->LevelPressureRelease = self->handle->GetFloat("LevelPressureRelease", 0.5);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateClimbHardLimit(RenderParamsP *self) {
        self->ClimbHardLimit = self->handle->GetBool("ClimbHardLimit", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateClimbAdmitBatch(RenderParamsP *self) {
        self->ClimbAdmitBatch = self->handle->GetInt("ClimbAdmitBatch", 64);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLevelLandBudgetMS(RenderParamsP *self) {
        self->LevelLandBudgetMS = self->handle->GetInt("LevelLandBudgetMS", 50);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateMeshSkipLanded(RenderParamsP *self) {
        self->MeshSkipLanded = self->handle->GetBool("MeshSkipLanded", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateVisualFillOnPool(RenderParamsP *self) {
        self->VisualFillOnPool = self->handle->GetBool("VisualFillOnPool", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateVisualFillMinFaces(RenderParamsP *self) {
        self->VisualFillMinFaces = self->handle->GetInt("VisualFillMinFaces", 500);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateWorkerVertexCache(RenderParamsP *self) {
        self->WorkerVertexCache = self->handle->GetInt("WorkerVertexCache", 1);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateCaptureBudgetMS(RenderParamsP *self) {
        self->CaptureBudgetMS = self->handle->GetInt("CaptureBudgetMS", 50);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLevelSlowBuildMS(RenderParamsP *self) {
        self->LevelSlowBuildMS = self->handle->GetInt("LevelSlowBuildMS", 200);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDescentOrderBatch(RenderParamsP *self) {
        self->DescentOrderBatch = self->handle->GetInt("DescentOrderBatch", 64);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDowngradeLedger(RenderParamsP *self) {
        self->DowngradeLedger = self->handle->GetBool("DowngradeLedger", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLevelCount(RenderParamsP *self) {
        self->LevelCount = self->handle->GetInt("LevelCount", 8);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLevelScale(RenderParamsP *self) {
        self->LevelScale = self->handle->GetFloat("LevelScale", 2.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLevelBudgetDeadband(RenderParamsP *self) {
        self->LevelBudgetDeadband = self->handle->GetFloat("LevelBudgetDeadband", 0.03);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePerViewShownEvictWatermark(RenderParamsP *self) {
        self->PerViewShownEvictWatermark = self->handle->GetFloat("PerViewShownEvictWatermark", 0.9);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLevelScaleBoxError(RenderParamsP *self) {
        self->LevelScaleBoxError = self->handle->GetFloat("LevelScaleBoxError", 0.25);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSimplifyExhausted(RenderParamsP *self) {
        self->SimplifyExhausted = self->handle->GetBool("SimplifyExhausted", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSimplifyMergeParts(RenderParamsP *self) {
        self->SimplifyMergeParts = self->handle->GetBool("SimplifyMergeParts", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSimplifyMinReduction(RenderParamsP *self) {
        self->SimplifyMinReduction = self->handle->GetFloat("SimplifyMinReduction", 20.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShapeVertices(RenderParamsP *self) {
        self->ShapeVertices = self->handle->GetBool("ShapeVertices", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePressureDropEdges(RenderParamsP *self) {
        self->PressureDropEdges = self->handle->GetBool("PressureDropEdges", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateElementGateStagger(RenderParamsP *self) {
        self->ElementGateStagger = self->handle->GetInt("ElementGateStagger", 15);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateTinyElementCutoff(RenderParamsP *self) {
        self->TinyElementCutoff = self->handle->GetInt("TinyElementCutoff", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLoadDropElements(RenderParamsP *self) {
        self->LoadDropElements = self->handle->GetBool("LoadDropElements", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateElementTakeInSets(RenderParamsP *self) {
        self->ElementTakeInSets = self->handle->GetInt("ElementTakeInSets", 1000);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateElementTakeInKB(RenderParamsP *self) {
        self->ElementTakeInKB = self->handle->GetInt("ElementTakeInKB", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateEffectResolution(RenderParamsP *self) {
        self->EffectResolution = self->handle->GetFloat("EffectResolution", 1.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateTemporalAccum(RenderParamsP *self) {
        self->TemporalAccum = self->handle->GetBool("TemporalAccum", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateTemporalAccumSamples(RenderParamsP *self) {
        self->TemporalAccumSamples = self->handle->GetInt("TemporalAccumSamples", 32);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateOcclusion(RenderParamsP *self) {
        self->Occlusion = self->handle->GetBool("Occlusion", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateOcclusionVisibleTtl(RenderParamsP *self) {
        self->OcclusionVisibleTtl = self->handle->GetInt("OcclusionVisibleTtl", 6);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateOcclusionBudget(RenderParamsP *self) {
        self->OcclusionBudget = self->handle->GetInt("OcclusionBudget", 128);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateOcclusionMinSubtree(RenderParamsP *self) {
        self->OcclusionMinSubtree = self->handle->GetInt("OcclusionMinSubtree", 8);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateOcclusionMaxHidden(RenderParamsP *self) {
        self->OcclusionMaxHidden = self->handle->GetInt("OcclusionMaxHidden", 120);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateOcclusionDepthPad(RenderParamsP *self) {
        self->OcclusionDepthPad = self->handle->GetInt("OcclusionDepthPad", 16);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateOcclusionConfirm(RenderParamsP *self) {
        self->OcclusionConfirm = self->handle->GetInt("OcclusionConfirm", 2);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateOcclusionSoftware(RenderParamsP *self) {
        self->OcclusionSoftware = self->handle->GetBool("OcclusionSoftware", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateOcclusionOccluderTris(RenderParamsP *self) {
        self->OcclusionOccluderTris = self->handle->GetInt("OcclusionOccluderTris", 250000);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateOcclusionMinOccluder(RenderParamsP *self) {
        self->OcclusionMinOccluder = self->handle->GetInt("OcclusionMinOccluder", 24);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateOcclusionThreads(RenderParamsP *self) {
        self->OcclusionThreads = self->handle->GetInt("OcclusionThreads", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateOcclusionSimd(RenderParamsP *self) {
        self->OcclusionSimd = self->handle->GetBool("OcclusionSimd", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateOcclusionResolution(RenderParamsP *self) {
        self->OcclusionResolution = self->handle->GetInt("OcclusionResolution", 1);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateOcclusionPerInstance(RenderParamsP *self) {
        self->OcclusionPerInstance = self->handle->GetBool("OcclusionPerInstance", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateOcclusionDemoteStreak(RenderParamsP *self) {
        self->OcclusionDemoteStreak = self->handle->GetInt("OcclusionDemoteStreak", 8);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateOcclusionCoarse(RenderParamsP *self) {
        self->OcclusionCoarse = self->handle->GetBool("OcclusionCoarse", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateOcclusionCoarseLevel(RenderParamsP *self) {
        self->OcclusionCoarseLevel = self->handle->GetInt("OcclusionCoarseLevel", 2);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateOcclusionCoarseMinTris(RenderParamsP *self) {
        self->OcclusionCoarseMinTris = self->handle->GetInt("OcclusionCoarseMinTris", 512);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateOcclusionCoarseBuilds(RenderParamsP *self) {
        self->OcclusionCoarseBuilds = self->handle->GetInt("OcclusionCoarseBuilds", 8);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateOcclusionCoarseBias(RenderParamsP *self) {
        self->OcclusionCoarseBias = self->handle->GetInt("OcclusionCoarseBias", 100);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateOcclusionCoarseMemory(RenderParamsP *self) {
        self->OcclusionCoarseMemory = self->handle->GetInt("OcclusionCoarseMemory", 64);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateOcclusionBenefitProbe(RenderParamsP *self) {
        self->OcclusionBenefitProbe = self->handle->GetBool("OcclusionBenefitProbe", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateEdgeLines(RenderParamsP *self) {
        self->EdgeLines = self->handle->GetBool("EdgeLines", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateAO(RenderParamsP *self) {
        self->AO = self->handle->GetBool("AO", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShadow(RenderParamsP *self) {
        self->Shadow = self->handle->GetBool("Shadow", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateAOMethod(RenderParamsP *self) {
        self->AOMethod = self->handle->GetInt("AOMethod", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateAOSlices(RenderParamsP *self) {
        self->AOSlices = self->handle->GetInt("AOSlices", 9);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateAOSteps(RenderParamsP *self) {
        self->AOSteps = self->handle->GetInt("AOSteps", 3);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateAORadius(RenderParamsP *self) {
        self->AORadius = self->handle->GetFloat("AORadius", 0.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateAOIntensity(RenderParamsP *self) {
        self->AOIntensity = self->handle->GetFloat("AOIntensity", 0.6);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateAOResolution(RenderParamsP *self) {
        self->AOResolution = self->handle->GetFloat("AOResolution", 1.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateCavity(RenderParamsP *self) {
        self->Cavity = self->handle->GetBool("Cavity", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateCavityRadius(RenderParamsP *self) {
        self->CavityRadius = self->handle->GetFloat("CavityRadius", 1.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateCavityValley(RenderParamsP *self) {
        self->CavityValley = self->handle->GetFloat("CavityValley", 1.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateCavityRidge(RenderParamsP *self) {
        self->CavityRidge = self->handle->GetFloat("CavityRidge", 0.5);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateMatcap(RenderParamsP *self) {
        self->Matcap = self->handle->GetBool("Matcap", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateMatcapPreset(RenderParamsP *self) {
        self->MatcapPreset = self->handle->GetInt("MatcapPreset", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateMatcapFixed(RenderParamsP *self) {
        self->MatcapFixed = self->handle->GetBool("MatcapFixed", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateMatcapCurvature(RenderParamsP *self) {
        self->MatcapCurvature = self->handle->GetInt("MatcapCurvature", 1);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateMatcapCurvatureRange(RenderParamsP *self) {
        self->MatcapCurvatureRange = self->handle->GetFloat("MatcapCurvatureRange", 0.1);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateMatcapDraftAngle(RenderParamsP *self) {
        self->MatcapDraftAngle = self->handle->GetFloat("MatcapDraftAngle", 1.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateMatcapStripes(RenderParamsP *self) {
        self->MatcapStripes = self->handle->GetInt("MatcapStripes", 6);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateMatcapTint(RenderParamsP *self) {
        self->MatcapTint = self->handle->GetFloat("MatcapTint", 1.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePBR(RenderParamsP *self) {
        self->PBR = self->handle->GetBool("PBR", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePBRMetallic(RenderParamsP *self) {
        self->PBRMetallic = self->handle->GetFloat("PBRMetallic", 0.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePBRRoughness(RenderParamsP *self) {
        self->PBRRoughness = self->handle->GetFloat("PBRRoughness", 0.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateRealisticSetByUser(RenderParamsP *self) {
        auto v = self->handle->GetASCII("RealisticSetByUser", "");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->RealisticSetByUser = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePlainPartLook(RenderParamsP *self) {
        self->PlainPartLook = self->handle->GetBool("PlainPartLook", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePBRHighlightKnee(RenderParamsP *self) {
        self->PBRHighlightKnee = self->handle->GetFloat("PBRHighlightKnee", 1.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePBRFromSpecular(RenderParamsP *self) {
        self->PBRFromSpecular = self->handle->GetBool("PBRFromSpecular", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShininessMapping(RenderParamsP *self) {
        self->ShininessMapping = self->handle->GetInt("ShininessMapping", 1);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePBREnvPreset(RenderParamsP *self) {
        self->PBREnvPreset = self->handle->GetInt("PBREnvPreset", 1);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePBREnvIntensity(RenderParamsP *self) {
        self->PBREnvIntensity = self->handle->GetFloat("PBREnvIntensity", 1.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePBREnvImage(RenderParamsP *self) {
        auto v = self->handle->GetASCII("PBREnvImage", "");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->PBREnvImage = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePBREnvEmbed(RenderParamsP *self) {
        self->PBREnvEmbed = self->handle->GetBool("PBREnvEmbed", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePBREnvBackground(RenderParamsP *self) {
        self->PBREnvBackground = self->handle->GetBool("PBREnvBackground", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePBREnvBackgroundBrightness(RenderParamsP *self) {
        self->PBREnvBackgroundBrightness = self->handle->GetFloat("PBREnvBackgroundBrightness", 1.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePBREnvBlur(RenderParamsP *self) {
        self->PBREnvBlur = self->handle->GetFloat("PBREnvBlur", 0.25);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateBumpScale(RenderParamsP *self) {
        self->BumpScale = self->handle->GetFloat("BumpScale", 1.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateParallax(RenderParamsP *self) {
        self->Parallax = self->handle->GetBool("Parallax", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateVolumetric(RenderParamsP *self) {
        self->Volumetric = self->handle->GetBool("Volumetric", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateVolumetricIntensity(RenderParamsP *self) {
        self->VolumetricIntensity = self->handle->GetFloat("VolumetricIntensity", 1.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateVolumetricDensity(RenderParamsP *self) {
        self->VolumetricDensity = self->handle->GetFloat("VolumetricDensity", 0.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateCaustics(RenderParamsP *self) {
        self->Caustics = self->handle->GetBool("Caustics", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateCausticsIntensity(RenderParamsP *self) {
        self->CausticsIntensity = self->handle->GetFloat("CausticsIntensity", 1.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateCausticsScale(RenderParamsP *self) {
        self->CausticsScale = self->handle->GetFloat("CausticsScale", 0.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateCausticsSpeed(RenderParamsP *self) {
        self->CausticsSpeed = self->handle->GetFloat("CausticsSpeed", 1.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateWaterSurface(RenderParamsP *self) {
        self->WaterSurface = self->handle->GetBool("WaterSurface", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateWaterWaveStrength(RenderParamsP *self) {
        self->WaterWaveStrength = self->handle->GetFloat("WaterWaveStrength", 0.3);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateWaterWaveScale(RenderParamsP *self) {
        self->WaterWaveScale = self->handle->GetFloat("WaterWaveScale", 0.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateWaterWaveSpeed(RenderParamsP *self) {
        self->WaterWaveSpeed = self->handle->GetFloat("WaterWaveSpeed", 1.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateWaterAbsorption(RenderParamsP *self) {
        self->WaterAbsorption = self->handle->GetFloat("WaterAbsorption", 0.2);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateWaterInscatter(RenderParamsP *self) {
        self->WaterInscatter = self->handle->GetFloat("WaterInscatter", 0.5);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateWaterRefraction(RenderParamsP *self) {
        self->WaterRefraction = self->handle->GetBool("WaterRefraction", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateWaterReflection(RenderParamsP *self) {
        self->WaterReflection = self->handle->GetBool("WaterReflection", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateWaterPlanarReflection(RenderParamsP *self) {
        self->WaterPlanarReflection = self->handle->GetBool("WaterPlanarReflection", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateWaterShadow(RenderParamsP *self) {
        self->WaterShadow = self->handle->GetBool("WaterShadow", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateWaterRippleType(RenderParamsP *self) {
        self->WaterRippleType = self->handle->GetInt("WaterRippleType", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateWaterRippleDensity(RenderParamsP *self) {
        self->WaterRippleDensity = self->handle->GetFloat("WaterRippleDensity", 1.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateWaterImpactStrength(RenderParamsP *self) {
        self->WaterImpactStrength = self->handle->GetFloat("WaterImpactStrength", 1.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateWaterImpactLife(RenderParamsP *self) {
        self->WaterImpactLife = self->handle->GetFloat("WaterImpactLife", 1.1);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateWaterShadowWobble(RenderParamsP *self) {
        self->WaterShadowWobble = self->handle->GetFloat("WaterShadowWobble", 1.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateBloom(RenderParamsP *self) {
        self->Bloom = self->handle->GetBool("Bloom", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateBloomThreshold(RenderParamsP *self) {
        self->BloomThreshold = self->handle->GetFloat("BloomThreshold", 0.9);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateBloomIntensity(RenderParamsP *self) {
        self->BloomIntensity = self->handle->GetFloat("BloomIntensity", 1.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateBloomRadius(RenderParamsP *self) {
        self->BloomRadius = self->handle->GetFloat("BloomRadius", 1.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLight(RenderParamsP *self) {
        self->Light = self->handle->GetBool("Light", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLightIntensity(RenderParamsP *self) {
        self->LightIntensity = self->handle->GetFloat("LightIntensity", 0.8);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLightDirectionX(RenderParamsP *self) {
        self->LightDirectionX = self->handle->GetFloat("LightDirectionX", -1.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLightDirectionY(RenderParamsP *self) {
        self->LightDirectionY = self->handle->GetFloat("LightDirectionY", -1.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLightDirectionZ(RenderParamsP *self) {
        self->LightDirectionZ = self->handle->GetFloat("LightDirectionZ", -1.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLightColor(RenderParamsP *self) {
        self->LightColor = self->handle->GetUnsigned("LightColor", 0xF0FDFFFF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLightSpot(RenderParamsP *self) {
        self->LightSpot = self->handle->GetBool("LightSpot", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLightPositionX(RenderParamsP *self) {
        self->LightPositionX = self->handle->GetFloat("LightPositionX", 0.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLightPositionY(RenderParamsP *self) {
        self->LightPositionY = self->handle->GetFloat("LightPositionY", 0.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLightPositionZ(RenderParamsP *self) {
        self->LightPositionZ = self->handle->GetFloat("LightPositionZ", 0.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLightCutOffAngle(RenderParamsP *self) {
        self->LightCutOffAngle = self->handle->GetFloat("LightCutOffAngle", 45.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLightDropOffRate(RenderParamsP *self) {
        self->LightDropOffRate = self->handle->GetFloat("LightDropOffRate", 0.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSunDisc(RenderParamsP *self) {
        self->SunDisc = self->handle->GetBool("SunDisc", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSunDiscSize(RenderParamsP *self) {
        self->SunDiscSize = self->handle->GetFloat("SunDiscSize", 1.5);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateGroundReflection(RenderParamsP *self) {
        self->GroundReflection = self->handle->GetBool("GroundReflection", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateGroundReflectionIntensity(RenderParamsP *self) {
        self->GroundReflectionIntensity = self->handle->GetFloat("GroundReflectionIntensity", 0.4);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateGroundReflectionIntensityClassic(RenderParamsP *self) {
        self->GroundReflectionIntensityClassic = self->handle->GetFloat("GroundReflectionIntensityClassic", 0.15);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateCyclesDevice(RenderParamsP *self) {
        auto v = self->handle->GetASCII("CyclesDevice", "CPU");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->CyclesDevice = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateCyclesSamples(RenderParamsP *self) {
        self->CyclesSamples = self->handle->GetInt("CyclesSamples", 256);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateCyclesTimeLimit(RenderParamsP *self) {
        self->CyclesTimeLimit = self->handle->GetFloat("CyclesTimeLimit", 0.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateCyclesDenoise(RenderParamsP *self) {
        self->CyclesDenoise = self->handle->GetBool("CyclesDenoise", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateCyclesPixelSize(RenderParamsP *self) {
        self->CyclesPixelSize = self->handle->GetInt("CyclesPixelSize", 1);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateCyclesMaxStreams(RenderParamsP *self) {
        self->CyclesMaxStreams = self->handle->GetInt("CyclesMaxStreams", 4);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDebugViewMode(RenderParamsP *self) {
        self->DebugViewMode = self->handle->GetInt("DebugViewMode", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDebugFreezeFrame(RenderParamsP *self) {
        self->DebugFreezeFrame = self->handle->GetBool("DebugFreezeFrame", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDebugLabel(RenderParamsP *self) {
        self->DebugLabel = self->handle->GetBool("DebugLabel", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDebugTiming(RenderParamsP *self) {
        self->DebugTiming = self->handle->GetBool("DebugTiming", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDebugDelta(RenderParamsP *self) {
        self->DebugDelta = self->handle->GetBool("DebugDelta", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDebugCoverage(RenderParamsP *self) {
        self->DebugCoverage = self->handle->GetBool("DebugCoverage", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDebugProxyCut(RenderParamsP *self) {
        self->DebugProxyCut = self->handle->GetBool("DebugProxyCut", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDebugOcclusion(RenderParamsP *self) {
        self->DebugOcclusion = self->handle->GetBool("DebugOcclusion", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDebugProxyGen(RenderParamsP *self) {
        self->DebugProxyGen = self->handle->GetBool("DebugProxyGen", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDebugCullAudit(RenderParamsP *self) {
        self->DebugCullAudit = self->handle->GetBool("DebugCullAudit", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDebugCullBounds(RenderParamsP *self) {
        self->DebugCullBounds = self->handle->GetBool("DebugCullBounds", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSync(RenderParamsP *self) {
        self->Sync = self->handle->GetInt("Sync", 2);
    }
};

// Auto generated code (Tools/params_utils.py:define)
RenderParamsP *instance() {
    static RenderParamsP *inst = new RenderParamsP;
    return inst;
}

} // Anonymous namespace

// Auto generated code (Tools/params_utils.py:define)
static const App::ParamRegistry::Registrar _RenderParamsRegistrar({
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "Type", "Type", App::ParamInfo::String, "Default")
        .setTitle("Renderer type")
        .setDoc("What draws a 3D view. 'Default': the render engine, on this platform's backend. 'Legacy': the old Coin rendering, without the engine. A backend can also be named, as 'bgfx - Direct3D11'.")
        .setProxy("ComboBox")
        .setItems({{"Default (the render engine)", "", "Default"}, {"Legacy (Coin, without the render engine)", "", "Legacy"}}, true, true),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "OutputTransform", "OutputTransform", App::ParamInfo::Int, 1)
        .setTitle("Output colour transform")
        .setDoc("Colour management of the engine. 'sRGB' decodes authored colours to\n"
"linear for shading and encodes the finished frame for the display,\n"
"which is the correct pipeline. 'Off' is the older one, which shades\n"
"display numbers and renders falloff and shadow too dark; documents\n"
"written before this setting existed use it.")
        .setProxy("ComboBox")
        .setItems({{"Off", "", nullptr}, {"sRGB", "", nullptr}}, false, true),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "Exposure", "Exposure", App::ParamInfo::Float, 1.0)
        .setTitle("Exposure")
        .setDoc("Brightness multiplier applied to the finished image before it is\n"
"encoded for the screen. 1 leaves it alone. Bright areas roll off\n"
"smoothly instead of clipping. Only used while the output colour\n"
"transform is on."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "MaxViewIds", "MaxViewIds", App::ParamInfo::Int, 1024)
        .setTitle("Backend view id budget")
        .setDoc("How many view ids the render backend may hand out, which limits how\n"
"many 3D views can draw with it at once (about 13 ids per view; a view\n"
"that finds none left falls back to plain GL). 0 asks for the build's\n"
"maximum. Read when the backend starts: a change needs a restart."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "ReadbackFrameMode", "ReadbackFrameMode", App::ParamInfo::Int, 1)
        .setTitle("Frame delivery through read-back")
        .setDoc("How a frame reaches the screen on Direct3D, Vulkan and Metal. 'Wait'\n"
"shows every frame as soon as it is drawn. 'Pipelined' shows it a frame\n"
"or two late and is faster. 'Pipelined while animating' waits except\n"
"while the view redraws by itself. Not used with OpenGL.")
        .setProxy("ComboBox")
        .setItems({{"Wait", "", nullptr}, {"Pipelined while animating", "", nullptr}, {"Pipelined", "", nullptr}}, false, true),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "BackgroundReleaseDelay", "BackgroundReleaseDelay", App::ParamInfo::Int, 1000)
        .setTitle("Background view release delay")
        .setDoc("Milliseconds a 3D view may stay in the background before it gives its\n"
"render targets back to free GPU memory. Returning to the view costs\n"
"one frame to rebuild them, with the same picture. 0 never releases."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "CoarseTessellation", "CoarseTessellation", App::ParamInfo::Int, 2)
        .setTitle("Coarse tessellation level")
        .setDoc("Ladder level a shape is first tessellated at: 0 is the coarsest, each\n"
"level halves the error, and the exact mesh is built on demand when a\n"
"camera needs it. -1 always tessellates exact up front. Used by a view\n"
"in render cache mode 3 and by a scene stream server; takes effect when\n"
"a shape is tessellated again."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "CoarseDeferFaces", "CoarseDeferFaces", App::ParamInfo::Int, 1000)
        .setTitle("Coarse defer face threshold")
        .setDoc("While a file is imported or opened, a shape with more faces than this is shown at once as its bounding box and meshed in the background, so one large part does not hold up the rest. -1 turns this off: every shape is meshed before it is shown. Needs the 'Coarse tessellation level' setting at 0 or more."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "CoarseDeferAtLeisure", "CoarseDeferAtLeisure", App::ParamInfo::Bool, true)
        .setTitle("Mesh a bounding-box stand-in out of view")
        .setDoc("A shape drawn as a bounding box (CoarseDeferFaces) gets its mesh in the\n"
"background also where the camera does not see it, so its picture is\n"
"there when the camera turns. Off, it stays a box until the camera turns\n"
"to it. Takes effect when a shape is tessellated again."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "PreMeshOnLoad", "PreMeshOnLoad", App::ParamInfo::Bool, true)
        .setTitle("Pre-mesh a restored document in parallel")
        .setDoc("Tessellate the shapes of a document being opened on worker threads,\n"
"before they are built for display one by one on the GUI thread. Opens\n"
"a document of many small parts sooner, with the same result. Shapes\n"
"that share faces or edges with another, and instancing candidates, are\n"
"left to the normal path."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "PendingRebuildClaimMs", "PendingRebuildClaimMs", App::ParamInfo::Int, 100)
        .setTitle("Pending rebuild claim")
        .setDoc("How long, in milliseconds, a shape's display mesh is expected to take before a rebuild after an edit hands it to the mesh workers. Until it is ready the old picture stays in the view; quicker meshes are made at once, as before."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "PendingRebuildWashMs", "PendingRebuildWashMs", App::ParamInfo::Int, 250)
        .setTitle("Pending rebuild cue delay")
        .setDoc("How long, in milliseconds, after an edit an old picture waiting for its new mesh keeps its usual look. After that it is drawn faded toward grey and see-through until the new mesh is ready. It cannot be picked in the view from the moment of the edit, whatever this delay; the tree still selects the object."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "MeshSkipRedundant", "MeshSkipRedundant", App::ParamInfo::Bool, true)
        .setTitle("Skip redundant tessellation")
        .setDoc("Check whether a shape is already tessellated the way a rebuild wants\n"
"it, and skip the tessellation call when it is. The check is strict: a\n"
"single face that would be re-tessellated and the call runs as before.\n"
"Off makes the call every time."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "MeshSkipFinerResident", "MeshSkipFinerResident", App::ParamInfo::Bool, false)
        .setTitle("Skip when the mesh is finer than asked")
        .setDoc("With redundant tessellation skipped, also count a mesh finer than the\n"
"one asked for as good enough, instead of re-tessellating to coarsen it.\n"
"Saves time on a descent, but can keep memory the level plan asked to\n"
"have back, which is why it is off by default."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "MeshSkipInvariant", "MeshSkipInvariant", App::ParamInfo::Bool, true)
        .setTitle("Skip deflection-invariant tessellation")
        .setDoc("Skip a tessellation call on a shape whose mesh cannot depend on the\n"
"deflection asked for: every face planar and every edge a straight\n"
"line. Such a shape gives the same mesh at any coarseness, so the call\n"
"would only rebuild what is there."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "ProgressiveLoad", "ProgressiveLoad", App::ParamInfo::Bool, true)
        .setTitle("Progressive document load")
        .setDoc("Build the display of a document after it has opened instead of during\n"
"the load. The window comes up first and the parts appear in slices,\n"
"with the view painting in between."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "ProgressiveLoadBudgetMS", "ProgressiveLoadBudgetMS", App::ParamInfo::Int, 100)
        .setTitle("Progressive load slice (ms)")
        .setDoc("With ProgressiveLoad: milliseconds one slice of building the display\n"
"may run before the window is updated. Larger finishes sooner, smaller\n"
"keeps the window more responsive."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "LevelThreads", "LevelThreads", App::ParamInfo::Int, 0)
        .setTitle("Level build threads")
        .setDoc("How many finer meshes may be built at once in the background, for the 3D view's levels of detail and for viewers of a shared scene. 0 chooses automatically: a quarter of the processor cores, from 1 to 4. At most 64. The FC_LEVEL_THREADS environment variable, when set, overrides it. Applies to builds not yet started."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "LevelMemoryFloorMB", "LevelMemoryFloorMB", App::ParamInfo::Int, 0)
        .setTitle("Level memory floor (MB)")
        .setDoc("Memory, in megabytes, that drawing shapes in more detail leaves free. With less free no such work is started, work that needs too much is stopped, and the shapes are shown in less detail. 0 chooses automatically (512 MB, or a sixteenth of the machine's memory if that is more)."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "LevelDebug", "LevelDebug", App::ParamInfo::Bool, false)
        .setTitle("Diagnostic: mesh detail log")
        .setDoc("For diagnosing the render engine: logs how it picks coarse or exact meshes for objects. Leave it off. On, the report view gets lines on the GPU memory budget and use, how many objects are coarse or exact, and what was refined or made coarser. The environment variable FC_LEVEL_DEBUG does the same."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "LevelCeilingSimulateMB", "LevelCeilingSimulateMB", App::ParamInfo::Int, 0)
        .setTitle("Simulate memory ceiling below (MB)")
        .setDoc("Testing aid. Pretend the system has less free memory than this many\n"
"megabytes, so the low-memory behaviour of the level plan can be tried\n"
"on a machine with memory to spare. 0 turns it off."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "GpuMemoryBudgetMB", "GpuMemoryBudgetMB", App::ParamInfo::Int, 0)
        .setTitle("GPU memory budget (MB)")
        .setDoc("GPU memory, in megabytes, the displayed geometry may use. Over it,\n"
"objects the camera would not miss are shown with their coarse mesh;\n"
"the exact one stays in main memory and returns at once on zooming in.\n"
"0 uses the limit the graphics API reports (OpenGL reports none, and\n"
"then no budget applies)."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "LevelTolerance", "LevelTolerance", App::ParamInfo::Float, 2.0)
        .setTitle("Level tolerance")
        .setDoc("Error in pixels on screen a coarse mesh may show before the exact one\n"
"is built. When the camera stops, only objects that exceed it are\n"
"refined. 0 or less refines everything at once; larger keeps more of\n"
"the scene coarse."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "LevelPressureRelease", "LevelPressureRelease", App::ParamInfo::Float, 0.5)
        .setTitle("Level pressure release")
        .setDoc("After the scene has been coarsened to fit the GPU budget: the fraction\n"
"of the raised tolerance kept each time a plan fits again, so quality\n"
"returns in steps instead of all at once and over the budget again.\n"
"Smaller returns quality faster. 0 or less returns it in one step."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "ClimbHardLimit", "ClimbHardLimit", App::ParamInfo::Bool, true)
        .setTitle("Hard GPU budget for climbs")
        .setDoc("Treat the GPU memory budget as a hard ceiling for refinement: at or\n"
"above it no object is refined and refinements under way are\n"
"cancelled; below it they are admitted in small batches\n"
"(ClimbAdmitBatch). Off refines without this check."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "ClimbAdmitBatch", "ClimbAdmitBatch", App::ParamInfo::Int, 64)
        .setTitle("Climb admission batch")
        .setDoc("How many refines one plan may admit while the hard climb\n"
"limit is on and the uploaded total is under budget. Small\n"
"keeps the possible overshoot small and lets the next plan\n"
"re-check the allocator-exact total before admitting more;\n"
"large climbs faster. The set is not ordered by need within a\n"
"plan, but every plan re-evaluates the whole scene, so nothing\n"
"starves across plans."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "LevelLandBudgetMS", "LevelLandBudgetMS", App::ParamInfo::Int, 50)
        .setTitle("Level landing budget (ms)")
        .setDoc("Milliseconds one turn of the event loop may spend installing finished\n"
"mesh level changes before it returns to painting and input. Smaller\n"
"keeps the window more responsive, larger finishes sooner."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "MeshSkipLanded", "MeshSkipLanded", App::ParamInfo::Bool, true)
        .setTitle("Skip mesh call on landing rebuilds")
        .setDoc("Skip the tessellation call in the rebuild that follows a mesh level\n"
"change, where the mesh just installed is the one to display and the\n"
"call could only confirm it."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "VisualFillOnPool", "VisualFillOnPool", App::ParamInfo::Bool, true)
        .setTitle("Fill landing rebuilds on the refine pool")
        .setDoc("Build the picture of a large object on a worker thread, when its mesh changes level and when an edit's slow rebuild arrives. The old picture stays until the new one is ready, so the window stays responsive. Applies to objects with at least 'Minimum faces for a pooled fill' faces. Turn it off only to compare with the old way, which held the window meanwhile."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "VisualFillMinFaces", "VisualFillMinFaces", App::ParamInfo::Int, 500)
        .setTitle("Minimum faces for a pooled fill")
        .setDoc("How many faces an object needs before its new picture is built in the background after an edit or a detail change. The old picture stays until the new one is ready, so the window keeps responding. Lower it if editing mid-sized objects makes the window stutter."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "WorkerVertexCache", "WorkerVertexCache", App::ParamInfo::Int, 1)
        .setTitle("Adopt worker-emitted vertex caches")
        .setDoc("Use the vertex arrays a worker thread already computed for a rebuilt\n"
"shape instead of capturing them again from the scene. 0 off, 1 on,\n"
"2 does both and logs any difference (slow, for checking). Shapes with\n"
"one colour only."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "CaptureBudgetMS", "CaptureBudgetMS", App::ParamInfo::Int, 50)
        .setTitle("Vertex capture budget per publish (ms)")
        .setDoc("Milliseconds one scene update may spend capturing changed shapes\n"
"before the rest wait for the next frame. Keeps frames short while many\n"
"objects change at once; a waiting shape shows its previous state for\n"
"a frame or two. 0 captures everything in one frame."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "LevelSlowBuildMS", "LevelSlowBuildMS", App::ParamInfo::Int, 200)
        .setTitle("Diagnostic: report slow display work (ms)")
        .setDoc("For diagnosing slow display: logs display work slower than this many milliseconds. Leave it at 200. Works only with the 'Diagnostic: mesh detail log' setting on: a display rebuild, an event or a paint that takes longer is reported in the report view with where its time went. 0 turns it off."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "DescentOrderBatch", "DescentOrderBatch", App::ParamInfo::Int, 64)
        .setTitle("Descent order batch")
        .setDoc("How many downgrades one plan may order at a time. The rest are found\n"
"again by the next plan, so nothing is lost, only paced. 0 removes the\n"
"limit."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "DowngradeLedger", "DowngradeLedger", App::ParamInfo::Bool, true)
        .setTitle("Downgrade ledger")
        .setDoc("Count the GPU memory that downgrades already ordered will free as\n"
"credit against the next plan's shortfall. Without it a plan made while\n"
"those are still in flight orders them again, and far more than needed.\n"
"Off is the older behaviour, kept for comparison."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "LevelCount", "LevelCount", App::ParamInfo::Int, 8)
        .setTitle("Ladder rung count")
        .setDoc("Number of levels of the mesh ladder. Level 0 is the coarsest and each\n"
"further level halves the error, so raising this adds finer levels."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "LevelScale", "LevelScale", App::ParamInfo::Float, 2.0)
        .setTitle("Dynamic coarseness scale")
        .setDoc("Factor by which an object is tessellated coarser again when GPU\n"
"memory is still short at the coarsest ladder level. Applied object by\n"
"object, least visible error first, until the scene fits. 1 or less\n"
"turns this off."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "LevelBudgetDeadband", "LevelBudgetDeadband", App::ParamInfo::Float, 0.03)
        .setTitle("GPU budget deadband")
        .setDoc("Band above the GPU memory budget, as a fraction of it, inside which no\n"
"downgrades are ordered. Keeps a scene that settles at the budget from\n"
"going back and forth across it. 0 removes the band."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "PerViewShownEvictWatermark", "PerViewShownEvictWatermark", App::ParamInfo::Float, 0.9)
        .setTitle("Per-view shown eviction watermark")
        .setDoc("GPU memory use, as a fraction of the budget, above which objects that\n"
"one view had shown on its own and no view shows any more are freed.\n"
"They go first, before anything that costs visible quality. 1 or more\n"
"waits for the budget itself."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "LevelScaleBoxError", "LevelScaleBoxError", App::ParamInfo::Float, 0.25)
        .setTitle("Level scale box error")
        .setDoc("Error, relative to its diagonal, at which an object is no longer\n"
"tessellated and is drawn as its bounding box. 0 or less never uses a\n"
"box."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "SimplifyExhausted", "SimplifyExhausted", App::ParamInfo::Bool, true)
        .setTitle("Decimate when tessellation is spent")
        .setDoc("When tessellating an object coarser no longer removes triangles,\n"
"decimate the mesh it has instead of going straight to its bounding\n"
"box. Display only: the shape and its exact mesh are untouched. Section\n"
"caps through a decimated object can be rough."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "SimplifyMergeParts", "SimplifyMergeParts", App::ParamInfo::Bool, false)
        .setTitle("Decimate across faces")
        .setDoc("Let decimation merge vertices across face boundaries. Removes far\n"
"more triangles on shapes made of flat faces, but rounds real creases.\n"
"Per-face colour and selection keep working either way."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "SimplifyMinReduction", "SimplifyMinReduction", App::ParamInfo::Float, 20.0)
        .setTitle("Decimation worth doing (%)")
        .setDoc("Percentage of an object's triangles a decimation has to remove for the\n"
"result to be kept. Below it the decimation is dropped and the object\n"
"goes on to its bounding box."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "ShapeVertices", "ShapeVertices", App::ParamInfo::Bool, true)
        .setTitle("Draw edge-attached vertices")
        .setDoc("Draw the vertex points at the ends of a shape's edges. They are the\n"
"first thing dropped when GPU memory is short and the last to return.\n"
"Off never draws them. Free vertices and point clouds are always drawn,\n"
"as is everything in Points mode; picking and highlighting are\n"
"unaffected."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "PressureDropEdges", "PressureDropEdges", App::ParamInfo::Bool, true)
        .setTitle("Drop face edges under pressure")
        .setDoc("Allow the edges that bound faces to stop being drawn when GPU memory\n"
"is short, after the vertices and before any face quality is given up.\n"
"Wires, sketches and other edges no face uses are never dropped, and\n"
"nothing is dropped in Wireframe mode. Picking and highlighting are\n"
"unaffected."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "ElementGateStagger", "ElementGateStagger", App::ParamInfo::Int, 15)
        .setTitle("Element gate stage frames")
        .setDoc("Frames to wait between the steps that drop vertices and then edges\n"
"when GPU memory is short, and between the steps that bring them back."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "TinyElementCutoff", "TinyElementCutoff", App::ParamInfo::Int, 0)
        .setTitle("Tiny element draw cutoff")
        .setDoc("Measuring tool, 0 = off. Stops drawing every line and point set of\n"
"this many primitives or fewer, to see what the number of draw calls\n"
"costs. Real edges disappear while it is on; not a display setting."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "LoadDropElements", "LoadDropElements", App::ParamInfo::Bool, true)
        .setTitle("Drop elements while loading")
        .setDoc("Stop drawing face edges and edge vertices while a document is still\n"
"loading, and draw them again once it has arrived. Wires, sketches,\n"
"datum lines and point clouds are always drawn. Applies only with\n"
"coarse-first tessellation (CoarseTessellation 0 or above)."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "ElementTakeInSets", "ElementTakeInSets", App::ParamInfo::Int, 1000)
        .setTitle("Element sets a frame takes in")
        .setDoc("How many edge and point sets not on the GPU yet one frame may take in;\n"
"the rest comes in the frames after. 0 = no bound. Keeps the frame after\n"
"a load, or a camera fitted to a large assembly, from uploading every\n"
"set in one long call. Never holds back a wire, a sketch, a point cloud\n"
"or a highlight."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "ElementTakeInKB", "ElementTakeInKB", App::ParamInfo::Int, 0)
        .setTitle("Element buffers a frame takes in (KB)")
        .setDoc("The same bound in kilobytes of GPU buffers (ElementTakeInSets):\n"
"whichever of the two is spent first ends what a frame takes in.\n"
"One set is always taken, whatever its size. 0 = no bound of\n"
"this kind, and the default: on the driver measured the bytes\n"
"were no cost beside the number of buffers. It is here for a\n"
"model of few and very large edge sets, which was not measured."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "EffectResolution", "EffectResolution", App::ParamInfo::Float, 1.0)
        .setTitle("Effect resolution")
        .setDoc("Resolution of the costly screen-space passes (ground reflection,\n"
"water depth, ambient occlusion) relative to the view, 0.25 to 1.\n"
"Lower is faster and softer; geometry, edges and text stay at full\n"
"resolution."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "TemporalAccum", "TemporalAccum", App::ParamInfo::Bool, false)
        .setTitle("Idle temporal accumulation")
        .setDoc("Keep refining the image while the camera holds still: each further\n"
"frame is shifted by a fraction of a pixel and averaged in, which\n"
"smooths what multisampling cannot (highlights, ambient occlusion,\n"
"outlines). Discarded on any change, so nothing ghosts. Costs GPU time\n"
"while idle, until TemporalAccumSamples frames have been added."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "TemporalAccumSamples", "TemporalAccumSamples", App::ParamInfo::Int, 32)
        .setTitle("Idle accumulation samples")
        .setDoc("How many frames idle accumulation adds up before the view goes quiet,\n"
"2 to 256. Most of the gain comes in the first few; more gives a\n"
"cleaner still image and takes longer."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "Occlusion", "Occlusion", App::ParamInfo::Bool, false)
        .setTitle("Occlusion culling")
        .setDoc("Skip drawing objects that are completely hidden behind others. The\n"
"image does not change; what is saved is the draw calls. Helps on\n"
"assemblies that hide their own insides, does little for a model that\n"
"is mostly outline. Shadows and reflections of hidden objects are kept."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "OcclusionVisibleTtl", "OcclusionVisibleTtl", App::ParamInfo::Int, 6)
        .setTitle("Occlusion visible lifetime")
        .setDoc("How many frames a node found visible is believed before it is\n"
"tested again. Higher spends fewer queries and keeps drawing\n"
"geometry that has since become hidden for a little longer; lower\n"
"tracks the camera more closely at the cost of more tests. Purely\n"
"a cost trade -- being late here draws too much, never too\n"
"little, so it cannot affect the image."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "OcclusionBudget", "OcclusionBudget", App::ParamInfo::Int, 128)
        .setTitle("Occlusion query budget")
        .setDoc("How many occlusion tests one frame may issue. The GPU offers\n"
"256 for the whole process and the RenderDebug_Occlusion\n"
"measurement is the other claimant, so the default leaves that\n"
"measurement room to run alongside. Asking for more tests than\n"
"the budget allows is not an error: hidden nodes are offered\n"
"first, since a test is the only way one can come back, and the\n"
"rest are offered again next frame."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "OcclusionMinSubtree", "OcclusionMinSubtree", App::ParamInfo::Int, 8)
        .setTitle("Occlusion minimum subtree")
        .setDoc("Do not test an index node standing for fewer drawn instances\n"
"than this. A test is itself a draw, so testing a node that could\n"
"save one draw loses whether it answers hidden or visible."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "OcclusionMaxHidden", "OcclusionMaxHidden", App::ParamInfo::Int, 120)
        .setTitle("Occlusion hidden lifetime")
        .setDoc("With GPU occlusion queries: frames a hidden object may go without a\n"
"new answer before it is drawn again. A safeguard for when answers\n"
"stop arriving."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "OcclusionDepthPad", "OcclusionDepthPad", App::ParamInfo::Int, 16)
        .setTitle("Occlusion depth padding")
        .setDoc("With GPU occlusion queries: how far a test box is moved towards the\n"
"viewer, in depth buffer steps, so that a part lying flat on a larger\n"
"one is not judged hidden. Too small hides visible parts, too large\n"
"hides less; err high."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "OcclusionConfirm", "OcclusionConfirm", App::ParamInfo::Int, 2)
        .setTitle("Occlusion confirmations")
        .setDoc("With GPU occlusion queries: how many answers of 'hidden' in a row an\n"
"object needs before it is skipped. More reduces flicker and does not\n"
"remove it. Not used when occlusion runs on the CPU, the default."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "OcclusionSoftware", "OcclusionSoftware", App::ParamInfo::Bool, true)
        .setTitle("Occlusion on the CPU")
        .setDoc("Decide what is hidden with a depth buffer drawn on the CPU instead of\n"
"GPU occlusion queries. The default: its answers belong to the frame\n"
"that asked, where a GPU query answers a frame or two late and can\n"
"flicker. Costs some CPU time per frame."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "OcclusionOccluderTris", "OcclusionOccluderTris", App::ParamInfo::Int, 250000)
        .setTitle("Occlusion occluder budget")
        .setDoc("How many triangles the CPU occlusion buffer may rasterize in one\n"
"frame. Only used when occlusion runs on the CPU.\n"
"\n"
"Occluders are spent largest-on-screen first, so what the budget\n"
"drops is what would have hidden least. Dropping them costs\n"
"culling and never pixels: an occluder that was not rasterized\n"
"simply hides nothing."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "OcclusionMinOccluder", "OcclusionMinOccluder", App::ParamInfo::Int, 24)
        .setTitle("Occlusion minimum occluder")
        .setDoc("How large a draw must appear on screen, in pixels across its\n"
"bounding box diagonal, before it is worth rasterizing into the\n"
"CPU occlusion buffer. Smaller draws can hide almost nothing and\n"
"spend budget that a larger one could use."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "OcclusionThreads", "OcclusionThreads", App::ParamInfo::Int, 0)
        .setTitle("Occlusion occluder threads")
        .setDoc("Worker threads the CPU occlusion buffer may draw its occluders on.\n"
"0 chooses automatically."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "OcclusionSimd", "OcclusionSimd", App::ParamInfo::Bool, true)
        .setTitle("Occlusion vector pre-pass")
        .setDoc("With CPU occlusion, discard triangles too small to cover a pixel four\n"
"at a time before the exact rasterizer sees them. Faster, and it cannot\n"
"hide anything visible. Turn off only to measure what it saves."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "OcclusionResolution", "OcclusionResolution", App::ParamInfo::Int, 1)
        .setTitle("Occlusion buffer divisor")
        .setDoc("Resolution of the CPU occlusion buffer, as a divisor of the view size.\n"
"1 matches the view. Above 1 it can hide visible geometry; change it\n"
"only to measure."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "OcclusionPerInstance", "OcclusionPerInstance", App::ParamInfo::Bool, true)
        .setTitle("Occlusion per instance")
        .setDoc("With CPU occlusion, test each object on its own and not only the group\n"
"it was sorted into, so one visible object no longer keeps its hidden\n"
"neighbours drawn. Hides more for little cost; on by default."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "OcclusionDemoteStreak", "OcclusionDemoteStreak", App::ParamInfo::Int, 8)
        .setTitle("Occlusion demote streak")
        .setDoc("With CPU occlusion: how many frames in a row an object must have been\n"
"completely hidden before its GPU memory may be given back at no\n"
"quality cost. It stays in main memory and returns when seen again.\n"
"0 never does this."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "OcclusionCoarse", "OcclusionCoarse", App::ParamInfo::Bool, false)
        .setTitle("Occlusion coarse occluders")
        .setDoc("With CPU occlusion, draw the occluders from simplified hulls instead\n"
"of their full meshes, so many more of them fit the triangle budget and\n"
"more gets hidden. A hull is moved back by its own error, so it cannot\n"
"hide what is visible."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "OcclusionCoarseLevel", "OcclusionCoarseLevel", App::ParamInfo::Int, 2)
        .setTitle("Occlusion hull level")
        .setDoc("Which rung of the decimation ladder an occluder hull is built\n"
"at, coarsest first: the clustering grid is an eighth of the\n"
"mesh's diagonal at 0 and halves per level, so 2 is a\n"
"thirty-second of it. Lower is cheaper to rasterize and further\n"
"from the surface; higher approaches the mesh itself."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "OcclusionCoarseMinTris", "OcclusionCoarseMinTris", App::ParamInfo::Int, 512)
        .setTitle("Occlusion hull minimum")
        .setDoc("How many triangles a draw must carry before it is worth a\n"
"hull. Below this it is rasterized from its mesh: a hull of a\n"
"small mesh saves triangles that were never what spent the\n"
"budget."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "OcclusionCoarseBuilds", "OcclusionCoarseBuilds", App::ParamInfo::Int, 8)
        .setTitle("Occlusion hull builds")
        .setDoc("How many occluder hulls may be built in one frame. Building is\n"
"parallel but not free, so a scene that has just come into view\n"
"acquires its hulls over several frames rather than stalling one.\n"
"0 freezes the cache at what it already holds."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "OcclusionCoarseBias", "OcclusionCoarseBias", App::ParamInfo::Int, 100)
        .setTitle("Occlusion hull bias")
        .setDoc("With coarse occluders: how far a hull is moved away from the camera,\n"
"as a percentage of its own error. 100 guarantees it hides nothing\n"
"visible; less hides more and may hide visible parts."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "OcclusionCoarseMemory", "OcclusionCoarseMemory", App::ParamInfo::Int, 64)
        .setTitle("Occlusion hull memory")
        .setDoc("What the occluder hull cache may hold, in megabytes, before\n"
"the least recently used hulls are dropped. A dropped hull costs a\n"
"rebuild when its occluder comes back into view, never\n"
"correctness."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "OcclusionBenefitProbe", "OcclusionBenefitProbe", App::ParamInfo::Bool, false)
        .setTitle("Diagnostic: measure occlusion culling gain")
        .setDoc("For diagnosing occlusion culling: measures whether it saves time on this model and view. Leave it off. With the 'Occlusion culling' setting on, it turns culling off and on for stretches of frames, which makes the frame rate uneven, and logs in the report view whether culling is worth it."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "EdgeLines", "EdgeLines", App::ParamInfo::Bool, true)
        .setTitle("Edge lines")
        .setDoc("Draw the edges and corner points of parts that have faces. Off shows the faces alone. Lines without faces, such as sketches, are drawn either way, and so are parts shown as wireframe. Edges can still be pointed at and selected."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "AO", "AO", App::ParamInfo::Bool, false)
        .setTitle("Ambient occlusion")
        .setDoc("Enable screen space ambient occlusion of the experimental render\n"
"engine (render cache mode 3 with a selected renderer type)."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "Shadow", "Shadow", App::ParamInfo::Bool, true)
        .setTitle("Shadow")
        .setDoc("Draw the shadows that the scene light casts. Off keeps the light itself, and also takes away light shafts and caustics, which are made from the shadows. Does nothing unless \"Shadows\" in the shading panel switches the light on."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "AOMethod", "AOMethod", App::ParamInfo::Int, 0)
        .setTitle("AO method")
        .setDoc("Ambient occlusion algorithm. 0 = classic hemisphere-kernel\n"
"SSAO (screen-space depth-difference sampling). 1 = GTAO\n"
"(ground-truth ambient occlusion, XeGTAO-style horizon-based\n"
"visibility integration): physically correct occlusion falloff,\n"
"tight contact shadows without the wide low-contrast wash of\n"
"classic SSAO at large radii.")
        .setProxy("ComboBox")
        .setItems({{"SSAO (hemisphere)", "", nullptr}, {"GTAO (horizon)", "", nullptr}}, false, true),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "AOSlices", "AOSlices", App::ParamInfo::Int, 9)
        .setTitle("GTAO slices")
        .setDoc("With the GTAO (horizon) ambient occlusion method only: how many directions each pixel looks in for nearby surfaces, 1 to 32; 0 means 9. The main quality versus speed setting: too few shows as blotchy grain, and the cost grows in step with the number."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "AOSteps", "AOSteps", App::ParamInfo::Int, 3)
        .setTitle("GTAO steps")
        .setDoc("GTAO only: horizon-march samples per slice side. More steps\n"
"resolve distant occluders more stably (less mid-frequency blotch\n"
"on grazing surfaces), at linear cost."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "AORadius", "AORadius", App::ParamInfo::Float, 0.0)
        .setTitle("Sample radius")
        .setDoc("Ambient occlusion sample radius in world units.\n"
"Zero means automatic (a fraction of the scene size)."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "AOIntensity", "AOIntensity", App::ParamInfo::Float, 0.6)
        .setTitle("Intensity")
        .setDoc("Ambient occlusion darkening strength."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "AOResolution", "AOResolution", App::ParamInfo::Float, 1.0)
        .setTitle("AO resolution")
        .setDoc("Resolution of ambient occlusion relative to the view, 0.25 to 1,\n"
"independent of EffectResolution. Lower is faster and less sharp."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "Cavity", "Cavity", App::ParamInfo::Bool, true)
        .setTitle("Cavity shading")
        .setDoc("Darken creases and ridges of the geometry in screen space, so the\n"
"shape reads without relying on the lighting. Works best with the\n"
"Shaded draw style, where no edges are drawn. Independent of ambient\n"
"occlusion. Needs render cache mode 3 with a renderer selected."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "CavityRadius", "CavityRadius", App::ParamInfo::Float, 1.0)
        .setTitle("Cavity radius")
        .setDoc("Distance in pixels over which cavity shading measures curvature. 1\n"
"sees only hard creases, sharply. Larger values bring in fillets and\n"
"broad curvature and widen the creases to a band of that width."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "CavityValley", "CavityValley", App::ParamInfo::Float, 1.0)
        .setTitle("Valley darkening")
        .setDoc("Cavity darkening strength in concave creases (inside corners,\n"
"fillets, pockets). Zero disables the valley term."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "CavityRidge", "CavityRidge", App::ParamInfo::Float, 0.5)
        .setTitle("Ridge darkening")
        .setDoc("Cavity darkening strength on convex ridges (outside corners,\n"
"chamfers). Reads as a soft contour along edges. Zero disables the\n"
"ridge term.\n"
"\n"
"Both terms darken: the pass multiplies the finished 8-bit scene\n"
"color, which cannot brighten past white, so the ridge highlight\n"
"some workbench renderers use is not available here."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "Matcap", "Matcap", App::ParamInfo::Bool, false)
        .setTitle("Matcap shading")
        .setDoc("Shade surfaces by the direction they face the viewer, with a fixed\n"
"studio lighting attached to the camera, so shape reads the same\n"
"wherever the scene light is. Overrides physically based shading.\n"
"Needs render cache mode 3 with a renderer selected."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "MatcapPreset", "MatcapPreset", App::ParamInfo::Int, 0)
        .setTitle("Matcap")
        .setDoc("Which matcap to shade with. Studio: a soft key light. Clay: matte,\n"
"form alone. Metal: banded, exaggerates curvature. Pearl: warm and cool,\n"
"shows undulation. Zebra: stripes that step at a crease, kink at a\n"
"tangent seam and run through where curvature is continuous. Draft:\n"
"green released, yellow too steep, red undercut along MatcapDirection.\n"
"Curvature: blue negative, green flat, red positive.")
        .setProxy("ComboBox")
        .setItems({{"Studio", "", nullptr}, {"Clay", "", nullptr}, {"Metal", "", nullptr}, {"Pearl", "", nullptr}, {"Zebra", "", nullptr}, {"Draft", "", nullptr}, {"Curvature", "", nullptr}}, false, true),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "MatcapFixed", "MatcapFixed", App::ParamInfo::Bool, false)
        .setTitle("Zebra fixed to the model")
        .setDoc("Zebra matcap only: the room of stripes looked at along the view's\n"
"MatcapDirection instead of the camera, so the stripes stay where they\n"
"are on the surface as the view turns -- follow one across an edge by\n"
"turning the model."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "MatcapCurvature", "MatcapCurvature", App::ParamInfo::Int, 1)
        .setTitle("Curvature")
        .setDoc("Curvature matcap only: which curvature it colours. Gaussian: the\n"
"product of the two principal ones, negative at a saddle. Mean: their\n"
"average. Least and Greatest: each of them.")
        .setProxy("ComboBox")
        .setItems({{"Gaussian", "", nullptr}, {"Mean", "", nullptr}, {"Least", "", nullptr}, {"Greatest", "", nullptr}}, false, true),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "MatcapCurvatureRange", "MatcapCurvatureRange", App::ParamInfo::Float, 0.1)
        .setTitle("Curvature range")
        .setDoc("Curvature matcap only: the curvature, in 1/mm, the colours saturate\n"
"at -- red at it, blue at its negative. 0.1 is a radius of 10 mm."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "MatcapDraftAngle", "MatcapDraftAngle", App::ParamInfo::Float, 1.0)
        .setTitle("Least draft")
        .setDoc("Draft matcap only: the least draft, in degrees. A face drafted more\n"
"than this along the pull is released (green), less than its negative\n"
"is an undercut (red), and between the two it is too steep (yellow)."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "MatcapStripes", "MatcapStripes", App::ParamInfo::Int, 6)
        .setTitle("Zebra stripes")
        .setDoc("Zebra matcap only: how many dark/light stripe pairs the\n"
"mirrored room has between its two poles. More stripes show a\n"
"smaller change of direction, until they are finer than the\n"
"view can draw -- zoom in rather than raise it without end. The\n"
"stripes are as true as the view mesh: lower the object's\n"
"Deviation before reading a fine pattern."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "MatcapTint", "MatcapTint", App::ParamInfo::Float, 1.0)
        .setTitle("Matcap object tint")
        .setDoc("How much each object's own color tints the matcap, 0 to 1.\n"
"One multiplies the matcap by the object color, so the matcap\n"
"supplies the shading and the assembly keeps its color coding.\n"
"Zero shades the whole scene as one uniform material instead,\n"
"which drops the color coding but makes shape directly\n"
"comparable across parts."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "PBR", "PBR", App::ParamInfo::Bool, false)
        .setTitle("Physically based shading")
        .setDoc("Enable physically based shading with image based lighting of\n"
"the experimental render engine (render cache mode 3 with a\n"
"selected renderer type). Replaces the Classic headlight shading\n"
"of lit surfaces with a metallic/roughness material lit by a\n"
"built-in studio environment."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "PBRMetallic", "PBRMetallic", App::ParamInfo::Float, 0.0)
        .setTitle("Metallic")
        .setDoc("Metalness of physically based shaded surfaces, 0 to 1."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "PBRRoughness", "PBRRoughness", App::ParamInfo::Float, 0.0)
        .setTitle("Roughness")
        .setDoc("Roughness of physically based shaded surfaces, 0 to 1.\n"
"Zero means automatic (derived from each material's shininess)."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "RealisticSetByUser", "RealisticSetByUser", App::ParamInfo::String, "")
        .setTitle("Settings kept in Realistic")
        .setDoc("The settings that were changed in the shading panel of a realistic view. New realistic views take them from the preferences."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "PlainPartLook", "PlainPartLook", App::ParamInfo::Bool, false)
        .setTitle("Look for parts without a material")
        .setDoc("Draw parts that have neither a material nor an appearance of their own as if they had one: grey parts as aluminium, colored, white and black parts as satin plastic. The part itself is not changed. Takes effect with physically based shading."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "PBRHighlightKnee", "PBRHighlightKnee", App::ParamInfo::Float, 1.0)
        .setTitle("Highlights softened from")
        .setDoc("The brightness from which lit surfaces are softened towards white, from 0 to 1, so that light parts stay apart where they mirror a lamp. 1 softens nothing. Takes effect with physically based shading."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "PBRFromSpecular", "PBRFromSpecular", App::ParamInfo::Bool, true)
        .setTitle("Specular to metallic")
        .setDoc("Read the specular colour of a classic appearance as metalness when\n"
"the material states none, so that presets such as Gold or Steel look\n"
"like metal under physically based shading. A stated metalness is\n"
"never changed."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "ShininessMapping", "ShininessMapping", App::ParamInfo::Int, 1)
        .setTitle("Shininess mapping")
        .setDoc("How the shininess of a classic appearance becomes a roughness when the\n"
"material states none. 'GL exponent' reads it as the OpenGL exponent,\n"
"where the shiniest material is still satin. 'Full range' reads it as\n"
"0 to 100%, matte to mirror. A stated roughness is never changed.")
        .setProxy("ComboBox")
        .setItems({{"GL exponent", "", nullptr}, {"Full range", "", nullptr}}, false, true),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "PBREnvPreset", "PBREnvPreset", App::ParamInfo::Int, 1)
        .setTitle("Environment")
        .setDoc("The room a part stands in and mirrors, where no environment image is set. Each comes with a lamp and a brightness of its own in the realistic shading. The ones marked as earlier are kept for files that have them.")
        .setProxy("ComboBox")
        .setItems({{"Studio", "", nullptr}, {"Gradient", "", nullptr}, {"Overcast (earlier)", "", nullptr}, {"Sunset (earlier)", "", nullptr}, {"Interior (earlier)", "", nullptr}, {"Light tent (earlier)", "", nullptr}, {"Photo studio", "", nullptr}, {"Light tent", "", nullptr}, {"Overcast", "", nullptr}, {"Interior", "", nullptr}, {"Sunset", "", nullptr}}, false, true),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "PBREnvIntensity", "PBREnvIntensity", App::ParamInfo::Float, 1.0)
        .setTitle("Environment brightness")
        .setDoc("Brightness of the image based lighting environment."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "PBREnvImage", "PBREnvImage", App::ParamInfo::String, "")
        .setTitle("Environment image")
        .setDoc("Image file used as the lighting environment instead of the built-in\n"
"one. A 2:1 image is read as a lat-long panorama, anything squarer as a\n"
"sphere map. Radiance files (.hdr, .pic) keep their real brightness and\n"
"are the format to use; OpenEXR is not read. 1K or 2K is plenty. Empty\n"
"uses the Texture mapping dialog's image, then the built-in environment."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "PBREnvEmbed", "PBREnvEmbed", App::ParamInfo::Bool, true)
        .setTitle("Embed environment image")
        .setDoc("Store a copy of the environment image in the document, so the lighting\n"
"travels with the file instead of depending on a path on one machine.\n"
"The copy takes precedence over the path."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "PBREnvBackground", "PBREnvBackground", App::ParamInfo::Bool, true)
        .setTitle("Environment background")
        .setDoc("Show the lighting environment as the view background while physically\n"
"based shading is active, so reflections have a visible source. Other\n"
"shading models keep the background gradient."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "PBREnvBackgroundBrightness", "PBREnvBackgroundBrightness", App::ParamInfo::Float, 1.0)
        .setTitle("Background brightness")
        .setDoc("How bright the environment is drawn as the background, 1 being as bright as it lights the model. Only the background is affected, so a lamp can show its shadows in a dim room with a bright background."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "PBREnvBlur", "PBREnvBlur", App::ParamInfo::Float, 0.25)
        .setTitle("Environment background blur")
        .setDoc("How far out of focus the environment is drawn as the background, 0 to\n"
"1. 0 is as sharp as it was baked. Only the background is affected:\n"
"lighting and reflections always read the sharp environment."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "BumpScale", "BumpScale", App::ParamInfo::Float, 1.0)
        .setTitle("Bump strength")
        .setDoc("Strength of bump/normal mapped surfaces (SoBumpMap) of the\n"
"experimental render engine: scales the slope of normal maps and\n"
"the height amplitude of grayscale bump maps."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "Parallax", "Parallax", App::ParamInfo::Bool, true)
        .setTitle("Parallax occlusion mapping")
        .setDoc("Parallax-occlusion map grayscale bump maps (SoBumpMap) of the\n"
"experimental render engine, shifting the texture with the view\n"
"angle for a strong relief impression."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "Volumetric", "Volumetric", App::ParamInfo::Bool, false)
        .setTitle("Light shafts")
        .setDoc("Show the scene light as shafts in the air, broken where the model casts a shadow. Needs \"Shadows\" in the shading panel on."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "VolumetricIntensity", "VolumetricIntensity", App::ParamInfo::Float, 1.0)
        .setTitle("Intensity")
        .setDoc("Brightness of the inscattered (light shaft) light."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "VolumetricDensity", "VolumetricDensity", App::ParamInfo::Float, 0.0)
        .setTitle("Medium density")
        .setDoc("Scattering medium density in inverse world units.\n"
"Zero means automatic (a fraction of the scene size)."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "Caustics", "Caustics", App::ParamInfo::Bool, false)
        .setTitle("Water caustics")
        .setDoc("Play a moving pattern of light on what lies below the water of a water body (an object with the Render_Water property). Needs \"Light shafts\", and \"Shadows\" in the shading panel on."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "CausticsIntensity", "CausticsIntensity", App::ParamInfo::Float, 1.0)
        .setTitle("Caustics intensity")
        .setDoc("Brightness of the projected caustic pattern."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "CausticsScale", "CausticsScale", App::ParamInfo::Float, 0.0)
        .setTitle("Caustics scale")
        .setDoc("Caustic pattern cell frequency in inverse world units.\n"
"Zero means automatic (a fraction of the water body size)."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "CausticsSpeed", "CausticsSpeed", App::ParamInfo::Float, 1.0)
        .setTitle("Caustics speed")
        .setDoc("Animation speed of the caustic pattern; zero freezes it."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "WaterSurface", "WaterSurface", App::ParamInfo::Bool, false)
        .setTitle("Water surface")
        .setDoc("Show water bodies (objects with the Render_Water property) with a moving water surface that refracts what lies behind it and reflects its surroundings. The sparkle of the light on it needs \"Shadows\" in the shading panel on."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "WaterWaveStrength", "WaterWaveStrength", App::ParamInfo::Float, 0.3)
        .setTitle("Wave strength")
        .setDoc("Amplitude of the animated wave perturbation of the water\n"
"surface normal; zero gives a flat mirror-like surface."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "WaterWaveScale", "WaterWaveScale", App::ParamInfo::Float, 0.0)
        .setTitle("Wave scale")
        .setDoc("Wave frequency in inverse world units.\n"
"Zero means automatic (a fraction of the water body size)."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "WaterWaveSpeed", "WaterWaveSpeed", App::ParamInfo::Float, 1.0)
        .setTitle("Wave speed")
        .setDoc("Animation speed of the water surface waves; zero freezes\n"
"them."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "WaterAbsorption", "WaterAbsorption", App::ParamInfo::Float, 0.2)
        .setTitle("Absorption")
        .setDoc("Beer-Lambert absorption strength of the water surface\n"
"refraction: the refracted scene is dimmed and tinted by the\n"
"water column it travels through (channels the water color lacks\n"
"are absorbed most), so the water gains body and the bottom\n"
"recedes with depth. Zero = crystal clear."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "WaterInscatter", "WaterInscatter", App::ParamInfo::Float, 0.5)
        .setTitle("In-scatter")
        .setDoc("How much the water's own color is added back into the\n"
"depth-absorbed refraction (in-scattering); zero leaves absorbed\n"
"regions dark, one fills them with the water color."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "WaterRefraction", "WaterRefraction", App::ParamInfo::Bool, true)
        .setTitle("Refraction")
        .setDoc("Screen-space refraction of the scene behind the water\n"
"surface. When off the surface shows a flat water colour instead\n"
"of the see-through refracted scene."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "WaterReflection", "WaterReflection", App::ParamInfo::Bool, true)
        .setTitle("Reflection")
        .setDoc("Reflection on the water surface (Fresnel-blended). When off\n"
"the surface only refracts. See WaterPlanarReflection for the\n"
"reflection method."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "WaterPlanarReflection", "WaterPlanarReflection", App::ParamInfo::Bool, true)
        .setTitle("Planar reflection")
        .setDoc("Reflection method when WaterReflection is on: planar (a\n"
"mirror-camera re-render of the scene about the water plane -\n"
"exact, no taper) when true, else screen-space reflection (a\n"
"cheaper per-pixel ray march that can only reflect on-screen\n"
"geometry and tapers past it). The environment cubemap is the\n"
"fallback for both."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "WaterShadow", "WaterShadow", App::ParamInfo::Bool, true)
        .setTitle("Water shadow")
        .setDoc("Let the model cast its shadow on the water surface, where the light's sparkle goes out too. Off leaves the surface fully lit; what lies below the water keeps its shadows either way. Needs \"Shadows\" in the shading panel on."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "WaterRippleType", "WaterRippleType", App::ParamInfo::Int, 0)
        .setTitle("Ripple type")
        .setDoc("Ripples the water surface has by itself: 0 wind waves, 1 rain rings,\n"
"2 none. Rings from fountains and from particles striking the water\n"
"show in every case.")
        .setProxy("ComboBox")
        .setItems({{"Waves (directional)", "", nullptr}, {"Rain (drops)", "", nullptr}, {"None (still)", "", nullptr}}, false, true),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "WaterRippleDensity", "WaterRippleDensity", App::ParamInfo::Float, 1.0)
        .setTitle("Ripple density")
        .setDoc("Drop density of the rain ripple type: how many drop cells\n"
"fit per wave-scale unit. Higher rains harder - more, smaller\n"
"rings; lower gives sparse large rings. The wave ripple type\n"
"ignores it."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "WaterImpactStrength", "WaterImpactStrength", App::ParamInfo::Float, 1.0)
        .setTitle("Impact ring strength")
        .setDoc("Height of the rings raised where particles actually strike\n"
"the water - a fountain's droplets landing in its own basin.\n"
"Unlike the rain ripple type these are not a pattern: nothing\n"
"appears unless something hits the surface, and it appears\n"
"where it hit. Zero turns them off. Needs a stateful emitter\n"
"whose step program reports its impacts."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "WaterImpactLife", "WaterImpactLife", App::ParamInfo::Float, 1.1)
        .setTitle("Impact ring life")
        .setDoc("How long an impact ring lives, in seconds - which is also\n"
"how far it travels, since a ring is sized to have crossed two\n"
"cells of the impact map when it dies. Longer makes slower,\n"
"wider-travelling rings out of the same hits."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "WaterShadowWobble", "WaterShadowWobble", App::ParamInfo::Float, 1.0)
        .setTitle("Shadow wobble")
        .setDoc("How much the shadow band on the water surface wobbles with\n"
"the wave field: the shadow is looked up at the wave-displaced\n"
"surface point scaled by this factor. Zero pins the shadow\n"
"boundary to the flat surface (a straight edge), one is the\n"
"physical wave height, larger values exaggerate the ripple."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "Bloom", "Bloom", App::ParamInfo::Bool, false)
        .setTitle("Bloom")
        .setDoc("Bleed a blurred glow halo from bright pixels and from\n"
"light-source bodies (objects with the Render_Light property)\n"
"over their surroundings."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "BloomThreshold", "BloomThreshold", App::ParamInfo::Float, 0.9)
        .setTitle("Bloom threshold")
        .setDoc("Scene brightness above which a pixel feeds the glow halo\n"
"(with a soft knee below it). Light-source bodies always feed\n"
"it regardless, scaled by their intensity."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "BloomIntensity", "BloomIntensity", App::ParamInfo::Float, 1.0)
        .setTitle("Bloom intensity")
        .setDoc("Brightness multiplier of the composited glow halo."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "BloomRadius", "BloomRadius", App::ParamInfo::Float, 1.0)
        .setTitle("Bloom radius")
        .setDoc("Radius scale of the glow halo. One is the default gaussian\n"
"footprint; larger blooms wider."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "Light", "Light", App::ParamInfo::Bool, false)
        .setTitle("Renderer scene light")
        .setDoc("Light the scene with one light that can cast shadows, described by the Light settings below: the same switch as \"Shadows\" in the shading panel. Shadows, light shafts and the sun disc need it. A spot light that the document itself contains is taken instead."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "LightIntensity", "LightIntensity", App::ParamInfo::Float, 0.8)
        .setTitle("Light intensity")
        .setDoc("Brightness of the renderer's own scene light."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "LightDirectionX", "LightDirectionX", App::ParamInfo::Float, -1.0)
        .setTitle("Light Direction X")
        .setDoc("X component of the direction the render engine's own scene light\n"
"shines along, in world coordinates. A direction of zero length\n"
"falls back to (-1, -1, -1)."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "LightDirectionY", "LightDirectionY", App::ParamInfo::Float, -1.0)
        .setTitle("Light Direction Y")
        .setDoc("Y component of the direction the render engine's own scene light\n"
"shines along, in world coordinates. A direction of zero length\n"
"falls back to (-1, -1, -1)."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "LightDirectionZ", "LightDirectionZ", App::ParamInfo::Float, -1.0)
        .setTitle("Light Direction Z")
        .setDoc("Z component of the direction the render engine's own scene light\n"
"shines along, in world coordinates. A direction of zero length\n"
"falls back to (-1, -1, -1)."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "LightColor", "LightColor", App::ParamInfo::Hex, 0xF0FDFFFF)
        .setTitle("Light color")
        .setDoc("Colour of the renderer's own scene light.")
        .setProxy("Color")
        .setTransparency(true),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "LightSpot", "LightSpot", App::ParamInfo::Bool, false)
        .setTitle("Use spot light")
        .setDoc("Make the renderer's own light a spot rather than a directional\n"
"one. A spot has a position and a cone; a directional light has\n"
"only a direction."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "LightPositionX", "LightPositionX", App::ParamInfo::Float, 0.0)
        .setTitle("Light Position X")
        .setDoc("X coordinate of the render engine's own scene light when it is a\n"
"spot light, in world coordinates. A directional light ignores it."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "LightPositionY", "LightPositionY", App::ParamInfo::Float, 0.0)
        .setTitle("Light Position Y")
        .setDoc("Y coordinate of the render engine's own scene light when it is a\n"
"spot light, in world coordinates. A directional light ignores it."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "LightPositionZ", "LightPositionZ", App::ParamInfo::Float, 0.0)
        .setTitle("Light Position Z")
        .setDoc("Z coordinate of the render engine's own scene light when it is a\n"
"spot light, in world coordinates. A directional light ignores it."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "LightCutOffAngle", "LightCutOffAngle", App::ParamInfo::Float, 45.0)
        .setTitle("Spot cut-off angle")
        .setDoc("Half angle of the spot cone, in degrees."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "LightDropOffRate", "LightDropOffRate", App::ParamInfo::Float, 0.0)
        .setTitle("Spot drop-off rate")
        .setDoc("How sharply a spot falls off from the cone axis. Zero is even\n"
"across the cone."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "SunDisc", "SunDisc", App::ParamInfo::Bool, false)
        .setTitle("Sun disc")
        .setDoc("Show the sun as a bright disc in the sky, where the scene light comes from. Needs \"Shadows\" in the shading panel on, a light that is not a spot light, and a perspective camera."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "SunDiscSize", "SunDiscSize", App::ParamInfo::Float, 1.5)
        .setTitle("Sun disc size")
        .setDoc("Angular radius of the sun disc in degrees (the real sun is\n"
"about 0.27; larger reads better in a CAD scene)."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "GroundReflection", "GroundReflection", App::ParamInfo::Bool, false)
        .setTitle("Ground reflection")
        .setDoc("Mirror the model in the ground below it. Works with \"Shadows\" on or off. The ground keeps its own color, size and texture, set with the shadow settings."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "GroundReflectionIntensity", "GroundReflectionIntensity", App::ParamInfo::Float, 0.4)
        .setTitle("Reflection intensity")
        .setDoc("How strong the mirrored model shows on the ground in Realistic shading, from 0 (not at all) to 1 (like the model itself)."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "GroundReflectionIntensityClassic", "GroundReflectionIntensityClassic", App::ParamInfo::Float, 0.15)
        .setTitle("Reflection intensity in Classic")
        .setDoc("How strong the mirrored model shows on the ground in Classic and Matcap shading, from 0 (not at all) to 1 (like the model itself)."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "CyclesDevice", "CyclesDevice", App::ParamInfo::String, "CPU")
        .setTitle("Cycles device")
        .setDoc("Device the path tracer runs on: 'CPU' always works; 'CUDA', 'OPTIX' or\n"
"'HIP' when the machine has the GPU and driver. A document saved with a\n"
"device this machine lacks uses the first one available."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "CyclesSamples", "CyclesSamples", App::ParamInfo::Int, 256)
        .setTitle("Cycles samples")
        .setDoc("Samples per pixel the External shading model refines to\n"
"before it rests. More is cleaner and slower to settle; the view\n"
"stays interactive either way, restarting from one sample on\n"
"every camera move."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "CyclesTimeLimit", "CyclesTimeLimit", App::ParamInfo::Float, 0.0)
        .setTitle("Cycles time limit")
        .setDoc("Seconds the External shading model may refine after each\n"
"change before it rests, whatever the sample budget still says.\n"
"0 means no limit: the sample count alone decides."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "CyclesDenoise", "CyclesDenoise", App::ParamInfo::Bool, true)
        .setTitle("Cycles denoise")
        .setDoc("Run OpenImageDenoise over the refining External shading\n"
"frame, trading the raw noise of the early samples for a smooth\n"
"image that sharpens as samples arrive."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "CyclesPixelSize", "CyclesPixelSize", App::ParamInfo::Int, 1)
        .setTitle("Cycles pixel size")
        .setDoc("Render the External shading model at 1/n resolution and\n"
"scale up -- Blender's preview pixel size. 2 or 4 keeps a large\n"
"view fluid on a weak device at the cost of a blockier preview."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "CyclesMaxStreams", "CyclesMaxStreams", App::ParamInfo::Int, 4)
        .setTitle("Cycles served sessions")
        .setDoc("How many path-traced views this process serves to browser viewers at\n"
"once. A request past the limit is refused and that viewer stays on its\n"
"raster view. 0 or less means no limit. Desktop views are not counted."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "DebugViewMode", "DebugViewMode", App::ParamInfo::Int, 0)
        .setTitle("Diagnostic: show an intermediate render picture")
        .setDoc("For diagnosing the render engine: shows an intermediate picture instead of the scene. Leave it at 0 (Off). 1 depth, 2 normals, 3 ambient occlusion, 4 shadow, 5 shadow map coverage, 6 overdraw, 7 shadow precision, 8 texture coordinates, 9 reflection target, 10 particle impact map.")
        .setProxy("ComboBox")
        .setItems({{"Off", "", nullptr}, {"Depth", "", nullptr}, {"Normal", "", nullptr}, {"AO", "", nullptr}, {"Shadow", "", nullptr}, {"ShadowTile", "", nullptr}, {"Overdraw", "", nullptr}, {"ShadowFilter", "", nullptr}, {"UV", "", nullptr}, {"Reflection", "", nullptr}, {"ImpactMap", "", nullptr}}, false, true),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "DebugFreezeFrame", "DebugFreezeFrame", App::ParamInfo::Bool, false)
        .setTitle("Testing: freeze animated rendering")
        .setDoc("For testing the render engine: stops everything that changes from frame to frame. Leave it off. On, water waves, fire and other animated effects stand still and smoothing over several frames is off, so the same scene and camera always give the same picture."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "DebugLabel", "DebugLabel", App::ParamInfo::Bool, false)
        .setTitle("Diagnostic: label the view with debug settings")
        .setDoc("For diagnosing the render engine: writes the debug settings in a corner of the 3D view. Leave it off. The label names the debug view mode, whether frames are frozen, and the values of any view properties named RenderDebug_..., so a screenshot records its own settings."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "DebugTiming", "DebugTiming", App::ParamInfo::Bool, false)
        .setTitle("Diagnostic: log render stage timing")
        .setDoc("For diagnosing render speed: logs once a second where the time of a frame goes. Leave it off. On, the report view gets the time of each rendering stage and what a frame costs the processor against the graphics card."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "DebugDelta", "DebugDelta", App::ParamInfo::Bool, false)
        .setTitle("Diagnostic: log scene rebuild reuse")
        .setDoc("For diagnosing render speed: logs how much of the scene each change makes it rebuild. Leave it off. On, the report view gets one line a second counting the parts of the scene reused, added, dropped or rebuilt, showing how much of the rebuilding could have been avoided."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "DebugCoverage", "DebugCoverage", App::ParamInfo::Bool, false)
        .setTitle("Diagnostic: log object sizes on screen")
        .setDoc("For diagnosing render speed: logs how much of the screen each drawn object covers. Leave it off. On, the report view gets a count of objects by their size in pixels, showing how much of a model is drawn only a few pixels large."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "DebugProxyCut", "DebugProxyCut", App::ParamInfo::Bool, false)
        .setTitle("Diagnostic: estimate far-part simplification")
        .setDoc("For diagnosing render speed: estimates the draw calls saved by simplifying distant parts. Leave it off. On, the report view gets, once a second, how many draw calls simple stand-ins for far-away parts would save in the current view; none is built."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "DebugOcclusion", "DebugOcclusion", App::ParamInfo::Bool, false)
        .setTitle("Diagnostic: log the hidden share of a frame")
        .setDoc("For diagnosing render speed: measures how much of each frame is drawn but hidden. Leave it off. On, the report view gets the share of what is drawn that ends up behind something else; a large model takes several frames per report."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "DebugProxyGen", "DebugProxyGen", App::ParamInfo::Bool, false)
        .setTitle("Diagnostic: build sample far-part stand-ins")
        .setDoc("For diagnosing render speed: builds simple stand-ins for a sample of distant parts. Leave it off. On, the report view gets their triangle count and how far they stray from the real shape, at most every five seconds. Slow: it builds meshes."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "DebugCullAudit", "DebugCullAudit", App::ParamInfo::Bool, false)
        .setTitle("Diagnostic: occlusion cull audit")
        .setDoc("For diagnosing occlusion culling: finds objects it hid by mistake. Leave it off. On, every object is drawn once more in a colour of its own and the picture read back once a second; objects culled though visible are logged in the report view. Not available in a web browser."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "DebugCullBounds", "DebugCullBounds", App::ParamInfo::Bool, false)
        .setTitle("Diagnostic: tighter bounds for occlusion culling")
        .setDoc("For diagnosing occlusion culling: measures whether tighter object bounds would hide more. Leave it off. Needs the 'Occlusion culling', 'Occlusion on the CPU' and 'Diagnostic: occlusion cull audit' settings on. It logs its findings and changes nothing on screen, but is far too slow to leave on."),
    App::ParamInfo("Gui", "RenderParams", "User parameter:BaseApp/Preferences/View/Render", "Sync", "Sync", App::ParamInfo::Int, 2)
        .setTitle("Synchronize")
        .setDoc("Specifies how a change on this page is applied to the views already open.\n"
"A new document always starts from these settings.")
        .setProxy("ComboBox")
        .setItems({{"None", "No change to opened document", nullptr}, {"Apply to active view", "Auto apply changed setting to the current active view", nullptr}, {"Apply to active document", "Auto apply changed setting to all views of the current active document", nullptr}, {"Apply to all open documents", "Auto apply changed setting to all opened documents", nullptr}}, false, true),
}, [] { (void)instance(); }, true);

// Auto generated code (Tools/params_utils.py:define)
ParameterGrp::handle RenderParams::getHandle() {
    return instance()->handle;
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docType() {
    return QT_TRANSLATE_NOOP("RenderParams",
"What draws a 3D view. 'Default': the render engine, on this platform's backend. 'Legacy': the old Coin rendering, without the engine. A backend can also be named, as 'bgfx - Direct3D11'.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string RenderParams::getType() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->Type;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & RenderParams::defaultType() {
    const static std::string def = "Default";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setType(const std::string &v) {
    instance()->handle->SetASCII("Type",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->Type = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeType() {
    instance()->handle->RemoveASCII("Type");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docOutputTransform() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Colour management of the engine. 'sRGB' decodes authored colours to\n"
"linear for shading and encodes the finished frame for the display,\n"
"which is the correct pipeline. 'Off' is the older one, which shades\n"
"display numbers and renders falloff and shadow too dark; documents\n"
"written before this setting existed use it.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getOutputTransform() {
    return instance()->OutputTransform.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultOutputTransform() {
    const static long def = 1;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setOutputTransform(const long &v) {
    instance()->handle->SetInt("OutputTransform",v);
    instance()->OutputTransform = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeOutputTransform() {
    instance()->handle->RemoveInt("OutputTransform");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docExposure() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Brightness multiplier applied to the finished image before it is\n"
"encoded for the screen. 1 leaves it alone. Bright areas roll off\n"
"smoothly instead of clipping. Only used while the output colour\n"
"transform is on.");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getExposure() {
    return instance()->Exposure.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultExposure() {
    const static double def = 1.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setExposure(const double &v) {
    instance()->handle->SetFloat("Exposure",v);
    instance()->Exposure = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeExposure() {
    instance()->handle->RemoveFloat("Exposure");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docMaxViewIds() {
    return QT_TRANSLATE_NOOP("RenderParams",
"How many view ids the render backend may hand out, which limits how\n"
"many 3D views can draw with it at once (about 13 ids per view; a view\n"
"that finds none left falls back to plain GL). 0 asks for the build's\n"
"maximum. Read when the backend starts: a change needs a restart.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getMaxViewIds() {
    return instance()->MaxViewIds.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultMaxViewIds() {
    const static long def = 1024;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setMaxViewIds(const long &v) {
    instance()->handle->SetInt("MaxViewIds",v);
    instance()->MaxViewIds = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeMaxViewIds() {
    instance()->handle->RemoveInt("MaxViewIds");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docReadbackFrameMode() {
    return QT_TRANSLATE_NOOP("RenderParams",
"How a frame reaches the screen on Direct3D, Vulkan and Metal. 'Wait'\n"
"shows every frame as soon as it is drawn. 'Pipelined' shows it a frame\n"
"or two late and is faster. 'Pipelined while animating' waits except\n"
"while the view redraws by itself. Not used with OpenGL.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getReadbackFrameMode() {
    return instance()->ReadbackFrameMode.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultReadbackFrameMode() {
    const static long def = 1;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setReadbackFrameMode(const long &v) {
    instance()->handle->SetInt("ReadbackFrameMode",v);
    instance()->ReadbackFrameMode = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeReadbackFrameMode() {
    instance()->handle->RemoveInt("ReadbackFrameMode");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docBackgroundReleaseDelay() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Milliseconds a 3D view may stay in the background before it gives its\n"
"render targets back to free GPU memory. Returning to the view costs\n"
"one frame to rebuild them, with the same picture. 0 never releases.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getBackgroundReleaseDelay() {
    return instance()->BackgroundReleaseDelay.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultBackgroundReleaseDelay() {
    const static long def = 1000;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setBackgroundReleaseDelay(const long &v) {
    instance()->handle->SetInt("BackgroundReleaseDelay",v);
    instance()->BackgroundReleaseDelay = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeBackgroundReleaseDelay() {
    instance()->handle->RemoveInt("BackgroundReleaseDelay");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docCoarseTessellation() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Ladder level a shape is first tessellated at: 0 is the coarsest, each\n"
"level halves the error, and the exact mesh is built on demand when a\n"
"camera needs it. -1 always tessellates exact up front. Used by a view\n"
"in render cache mode 3 and by a scene stream server; takes effect when\n"
"a shape is tessellated again.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getCoarseTessellation() {
    return instance()->CoarseTessellation.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultCoarseTessellation() {
    const static long def = 2;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setCoarseTessellation(const long &v) {
    instance()->handle->SetInt("CoarseTessellation",v);
    instance()->CoarseTessellation = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeCoarseTessellation() {
    instance()->handle->RemoveInt("CoarseTessellation");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docCoarseDeferFaces() {
    return QT_TRANSLATE_NOOP("RenderParams",
"While a file is imported or opened, a shape with more faces than this is shown at once as its bounding box and meshed in the background, so one large part does not hold up the rest. -1 turns this off: every shape is meshed before it is shown. Needs the 'Coarse tessellation level' setting at 0 or more.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getCoarseDeferFaces() {
    return instance()->CoarseDeferFaces.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultCoarseDeferFaces() {
    const static long def = 1000;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setCoarseDeferFaces(const long &v) {
    instance()->handle->SetInt("CoarseDeferFaces",v);
    instance()->CoarseDeferFaces = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeCoarseDeferFaces() {
    instance()->handle->RemoveInt("CoarseDeferFaces");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docCoarseDeferAtLeisure() {
    return QT_TRANSLATE_NOOP("RenderParams",
"A shape drawn as a bounding box (CoarseDeferFaces) gets its mesh in the\n"
"background also where the camera does not see it, so its picture is\n"
"there when the camera turns. Off, it stays a box until the camera turns\n"
"to it. Takes effect when a shape is tessellated again.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getCoarseDeferAtLeisure() {
    return instance()->CoarseDeferAtLeisure.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultCoarseDeferAtLeisure() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setCoarseDeferAtLeisure(const bool &v) {
    instance()->handle->SetBool("CoarseDeferAtLeisure",v);
    instance()->CoarseDeferAtLeisure = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeCoarseDeferAtLeisure() {
    instance()->handle->RemoveBool("CoarseDeferAtLeisure");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docPreMeshOnLoad() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Tessellate the shapes of a document being opened on worker threads,\n"
"before they are built for display one by one on the GUI thread. Opens\n"
"a document of many small parts sooner, with the same result. Shapes\n"
"that share faces or edges with another, and instancing candidates, are\n"
"left to the normal path.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getPreMeshOnLoad() {
    return instance()->PreMeshOnLoad.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultPreMeshOnLoad() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setPreMeshOnLoad(const bool &v) {
    instance()->handle->SetBool("PreMeshOnLoad",v);
    instance()->PreMeshOnLoad = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removePreMeshOnLoad() {
    instance()->handle->RemoveBool("PreMeshOnLoad");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docPendingRebuildClaimMs() {
    return QT_TRANSLATE_NOOP("RenderParams",
"How long, in milliseconds, a shape's display mesh is expected to take before a rebuild after an edit hands it to the mesh workers. Until it is ready the old picture stays in the view; quicker meshes are made at once, as before.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getPendingRebuildClaimMs() {
    return instance()->PendingRebuildClaimMs.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultPendingRebuildClaimMs() {
    const static long def = 100;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setPendingRebuildClaimMs(const long &v) {
    instance()->handle->SetInt("PendingRebuildClaimMs",v);
    instance()->PendingRebuildClaimMs = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removePendingRebuildClaimMs() {
    instance()->handle->RemoveInt("PendingRebuildClaimMs");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docPendingRebuildWashMs() {
    return QT_TRANSLATE_NOOP("RenderParams",
"How long, in milliseconds, after an edit an old picture waiting for its new mesh keeps its usual look. After that it is drawn faded toward grey and see-through until the new mesh is ready. It cannot be picked in the view from the moment of the edit, whatever this delay; the tree still selects the object.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getPendingRebuildWashMs() {
    return instance()->PendingRebuildWashMs.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultPendingRebuildWashMs() {
    const static long def = 250;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setPendingRebuildWashMs(const long &v) {
    instance()->handle->SetInt("PendingRebuildWashMs",v);
    instance()->PendingRebuildWashMs = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removePendingRebuildWashMs() {
    instance()->handle->RemoveInt("PendingRebuildWashMs");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docMeshSkipRedundant() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Check whether a shape is already tessellated the way a rebuild wants\n"
"it, and skip the tessellation call when it is. The check is strict: a\n"
"single face that would be re-tessellated and the call runs as before.\n"
"Off makes the call every time.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getMeshSkipRedundant() {
    return instance()->MeshSkipRedundant.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultMeshSkipRedundant() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setMeshSkipRedundant(const bool &v) {
    instance()->handle->SetBool("MeshSkipRedundant",v);
    instance()->MeshSkipRedundant = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeMeshSkipRedundant() {
    instance()->handle->RemoveBool("MeshSkipRedundant");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docMeshSkipFinerResident() {
    return QT_TRANSLATE_NOOP("RenderParams",
"With redundant tessellation skipped, also count a mesh finer than the\n"
"one asked for as good enough, instead of re-tessellating to coarsen it.\n"
"Saves time on a descent, but can keep memory the level plan asked to\n"
"have back, which is why it is off by default.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getMeshSkipFinerResident() {
    return instance()->MeshSkipFinerResident.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultMeshSkipFinerResident() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setMeshSkipFinerResident(const bool &v) {
    instance()->handle->SetBool("MeshSkipFinerResident",v);
    instance()->MeshSkipFinerResident = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeMeshSkipFinerResident() {
    instance()->handle->RemoveBool("MeshSkipFinerResident");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docMeshSkipInvariant() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Skip a tessellation call on a shape whose mesh cannot depend on the\n"
"deflection asked for: every face planar and every edge a straight\n"
"line. Such a shape gives the same mesh at any coarseness, so the call\n"
"would only rebuild what is there.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getMeshSkipInvariant() {
    return instance()->MeshSkipInvariant.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultMeshSkipInvariant() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setMeshSkipInvariant(const bool &v) {
    instance()->handle->SetBool("MeshSkipInvariant",v);
    instance()->MeshSkipInvariant = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeMeshSkipInvariant() {
    instance()->handle->RemoveBool("MeshSkipInvariant");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docProgressiveLoad() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Build the display of a document after it has opened instead of during\n"
"the load. The window comes up first and the parts appear in slices,\n"
"with the view painting in between.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getProgressiveLoad() {
    return instance()->ProgressiveLoad.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultProgressiveLoad() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setProgressiveLoad(const bool &v) {
    instance()->handle->SetBool("ProgressiveLoad",v);
    instance()->ProgressiveLoad = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeProgressiveLoad() {
    instance()->handle->RemoveBool("ProgressiveLoad");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docProgressiveLoadBudgetMS() {
    return QT_TRANSLATE_NOOP("RenderParams",
"With ProgressiveLoad: milliseconds one slice of building the display\n"
"may run before the window is updated. Larger finishes sooner, smaller\n"
"keeps the window more responsive.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getProgressiveLoadBudgetMS() {
    return instance()->ProgressiveLoadBudgetMS.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultProgressiveLoadBudgetMS() {
    const static long def = 100;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setProgressiveLoadBudgetMS(const long &v) {
    instance()->handle->SetInt("ProgressiveLoadBudgetMS",v);
    instance()->ProgressiveLoadBudgetMS = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeProgressiveLoadBudgetMS() {
    instance()->handle->RemoveInt("ProgressiveLoadBudgetMS");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docLevelThreads() {
    return QT_TRANSLATE_NOOP("RenderParams",
"How many finer meshes may be built at once in the background, for the 3D view's levels of detail and for viewers of a shared scene. 0 chooses automatically: a quarter of the processor cores, from 1 to 4. At most 64. The FC_LEVEL_THREADS environment variable, when set, overrides it. Applies to builds not yet started.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getLevelThreads() {
    return instance()->LevelThreads.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultLevelThreads() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setLevelThreads(const long &v) {
    instance()->handle->SetInt("LevelThreads",v);
    instance()->LevelThreads = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeLevelThreads() {
    instance()->handle->RemoveInt("LevelThreads");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docLevelMemoryFloorMB() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Memory, in megabytes, that drawing shapes in more detail leaves free. With less free no such work is started, work that needs too much is stopped, and the shapes are shown in less detail. 0 chooses automatically (512 MB, or a sixteenth of the machine's memory if that is more).");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getLevelMemoryFloorMB() {
    return instance()->LevelMemoryFloorMB.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultLevelMemoryFloorMB() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setLevelMemoryFloorMB(const long &v) {
    instance()->handle->SetInt("LevelMemoryFloorMB",v);
    instance()->LevelMemoryFloorMB = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeLevelMemoryFloorMB() {
    instance()->handle->RemoveInt("LevelMemoryFloorMB");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docLevelDebug() {
    return QT_TRANSLATE_NOOP("RenderParams",
"For diagnosing the render engine: logs how it picks coarse or exact meshes for objects. Leave it off. On, the report view gets lines on the GPU memory budget and use, how many objects are coarse or exact, and what was refined or made coarser. The environment variable FC_LEVEL_DEBUG does the same.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getLevelDebug() {
    return instance()->LevelDebug.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultLevelDebug() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setLevelDebug(const bool &v) {
    instance()->handle->SetBool("LevelDebug",v);
    instance()->LevelDebug = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeLevelDebug() {
    instance()->handle->RemoveBool("LevelDebug");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docLevelCeilingSimulateMB() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Testing aid. Pretend the system has less free memory than this many\n"
"megabytes, so the low-memory behaviour of the level plan can be tried\n"
"on a machine with memory to spare. 0 turns it off.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getLevelCeilingSimulateMB() {
    return instance()->LevelCeilingSimulateMB.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultLevelCeilingSimulateMB() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setLevelCeilingSimulateMB(const long &v) {
    instance()->handle->SetInt("LevelCeilingSimulateMB",v);
    instance()->LevelCeilingSimulateMB = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeLevelCeilingSimulateMB() {
    instance()->handle->RemoveInt("LevelCeilingSimulateMB");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docGpuMemoryBudgetMB() {
    return QT_TRANSLATE_NOOP("RenderParams",
"GPU memory, in megabytes, the displayed geometry may use. Over it,\n"
"objects the camera would not miss are shown with their coarse mesh;\n"
"the exact one stays in main memory and returns at once on zooming in.\n"
"0 uses the limit the graphics API reports (OpenGL reports none, and\n"
"then no budget applies).");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getGpuMemoryBudgetMB() {
    return instance()->GpuMemoryBudgetMB.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultGpuMemoryBudgetMB() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setGpuMemoryBudgetMB(const long &v) {
    instance()->handle->SetInt("GpuMemoryBudgetMB",v);
    instance()->GpuMemoryBudgetMB = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeGpuMemoryBudgetMB() {
    instance()->handle->RemoveInt("GpuMemoryBudgetMB");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docLevelTolerance() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Error in pixels on screen a coarse mesh may show before the exact one\n"
"is built. When the camera stops, only objects that exceed it are\n"
"refined. 0 or less refines everything at once; larger keeps more of\n"
"the scene coarse.");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getLevelTolerance() {
    return instance()->LevelTolerance.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultLevelTolerance() {
    const static double def = 2.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setLevelTolerance(const double &v) {
    instance()->handle->SetFloat("LevelTolerance",v);
    instance()->LevelTolerance = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeLevelTolerance() {
    instance()->handle->RemoveFloat("LevelTolerance");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docLevelPressureRelease() {
    return QT_TRANSLATE_NOOP("RenderParams",
"After the scene has been coarsened to fit the GPU budget: the fraction\n"
"of the raised tolerance kept each time a plan fits again, so quality\n"
"returns in steps instead of all at once and over the budget again.\n"
"Smaller returns quality faster. 0 or less returns it in one step.");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getLevelPressureRelease() {
    return instance()->LevelPressureRelease.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultLevelPressureRelease() {
    const static double def = 0.5;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setLevelPressureRelease(const double &v) {
    instance()->handle->SetFloat("LevelPressureRelease",v);
    instance()->LevelPressureRelease = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeLevelPressureRelease() {
    instance()->handle->RemoveFloat("LevelPressureRelease");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docClimbHardLimit() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Treat the GPU memory budget as a hard ceiling for refinement: at or\n"
"above it no object is refined and refinements under way are\n"
"cancelled; below it they are admitted in small batches\n"
"(ClimbAdmitBatch). Off refines without this check.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getClimbHardLimit() {
    return instance()->ClimbHardLimit.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultClimbHardLimit() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setClimbHardLimit(const bool &v) {
    instance()->handle->SetBool("ClimbHardLimit",v);
    instance()->ClimbHardLimit = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeClimbHardLimit() {
    instance()->handle->RemoveBool("ClimbHardLimit");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docClimbAdmitBatch() {
    return QT_TRANSLATE_NOOP("RenderParams",
"How many refines one plan may admit while the hard climb\n"
"limit is on and the uploaded total is under budget. Small\n"
"keeps the possible overshoot small and lets the next plan\n"
"re-check the allocator-exact total before admitting more;\n"
"large climbs faster. The set is not ordered by need within a\n"
"plan, but every plan re-evaluates the whole scene, so nothing\n"
"starves across plans.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getClimbAdmitBatch() {
    return instance()->ClimbAdmitBatch.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultClimbAdmitBatch() {
    const static long def = 64;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setClimbAdmitBatch(const long &v) {
    instance()->handle->SetInt("ClimbAdmitBatch",v);
    instance()->ClimbAdmitBatch = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeClimbAdmitBatch() {
    instance()->handle->RemoveInt("ClimbAdmitBatch");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docLevelLandBudgetMS() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Milliseconds one turn of the event loop may spend installing finished\n"
"mesh level changes before it returns to painting and input. Smaller\n"
"keeps the window more responsive, larger finishes sooner.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getLevelLandBudgetMS() {
    return instance()->LevelLandBudgetMS.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultLevelLandBudgetMS() {
    const static long def = 50;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setLevelLandBudgetMS(const long &v) {
    instance()->handle->SetInt("LevelLandBudgetMS",v);
    instance()->LevelLandBudgetMS = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeLevelLandBudgetMS() {
    instance()->handle->RemoveInt("LevelLandBudgetMS");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docMeshSkipLanded() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Skip the tessellation call in the rebuild that follows a mesh level\n"
"change, where the mesh just installed is the one to display and the\n"
"call could only confirm it.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getMeshSkipLanded() {
    return instance()->MeshSkipLanded.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultMeshSkipLanded() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setMeshSkipLanded(const bool &v) {
    instance()->handle->SetBool("MeshSkipLanded",v);
    instance()->MeshSkipLanded = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeMeshSkipLanded() {
    instance()->handle->RemoveBool("MeshSkipLanded");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docVisualFillOnPool() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Build the picture of a large object on a worker thread, when its mesh changes level and when an edit's slow rebuild arrives. The old picture stays until the new one is ready, so the window stays responsive. Applies to objects with at least 'Minimum faces for a pooled fill' faces. Turn it off only to compare with the old way, which held the window meanwhile.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getVisualFillOnPool() {
    return instance()->VisualFillOnPool.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultVisualFillOnPool() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setVisualFillOnPool(const bool &v) {
    instance()->handle->SetBool("VisualFillOnPool",v);
    instance()->VisualFillOnPool = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeVisualFillOnPool() {
    instance()->handle->RemoveBool("VisualFillOnPool");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docVisualFillMinFaces() {
    return QT_TRANSLATE_NOOP("RenderParams",
"How many faces an object needs before its new picture is built in the background after an edit or a detail change. The old picture stays until the new one is ready, so the window keeps responding. Lower it if editing mid-sized objects makes the window stutter.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getVisualFillMinFaces() {
    return instance()->VisualFillMinFaces.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultVisualFillMinFaces() {
    const static long def = 500;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setVisualFillMinFaces(const long &v) {
    instance()->handle->SetInt("VisualFillMinFaces",v);
    instance()->VisualFillMinFaces = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeVisualFillMinFaces() {
    instance()->handle->RemoveInt("VisualFillMinFaces");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docWorkerVertexCache() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Use the vertex arrays a worker thread already computed for a rebuilt\n"
"shape instead of capturing them again from the scene. 0 off, 1 on,\n"
"2 does both and logs any difference (slow, for checking). Shapes with\n"
"one colour only.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getWorkerVertexCache() {
    return instance()->WorkerVertexCache.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultWorkerVertexCache() {
    const static long def = 1;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setWorkerVertexCache(const long &v) {
    instance()->handle->SetInt("WorkerVertexCache",v);
    instance()->WorkerVertexCache = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeWorkerVertexCache() {
    instance()->handle->RemoveInt("WorkerVertexCache");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docCaptureBudgetMS() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Milliseconds one scene update may spend capturing changed shapes\n"
"before the rest wait for the next frame. Keeps frames short while many\n"
"objects change at once; a waiting shape shows its previous state for\n"
"a frame or two. 0 captures everything in one frame.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getCaptureBudgetMS() {
    return instance()->CaptureBudgetMS.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultCaptureBudgetMS() {
    const static long def = 50;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setCaptureBudgetMS(const long &v) {
    instance()->handle->SetInt("CaptureBudgetMS",v);
    instance()->CaptureBudgetMS = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeCaptureBudgetMS() {
    instance()->handle->RemoveInt("CaptureBudgetMS");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docLevelSlowBuildMS() {
    return QT_TRANSLATE_NOOP("RenderParams",
"For diagnosing slow display: logs display work slower than this many milliseconds. Leave it at 200. Works only with the 'Diagnostic: mesh detail log' setting on: a display rebuild, an event or a paint that takes longer is reported in the report view with where its time went. 0 turns it off.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getLevelSlowBuildMS() {
    return instance()->LevelSlowBuildMS.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultLevelSlowBuildMS() {
    const static long def = 200;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setLevelSlowBuildMS(const long &v) {
    instance()->handle->SetInt("LevelSlowBuildMS",v);
    instance()->LevelSlowBuildMS = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeLevelSlowBuildMS() {
    instance()->handle->RemoveInt("LevelSlowBuildMS");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docDescentOrderBatch() {
    return QT_TRANSLATE_NOOP("RenderParams",
"How many downgrades one plan may order at a time. The rest are found\n"
"again by the next plan, so nothing is lost, only paced. 0 removes the\n"
"limit.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getDescentOrderBatch() {
    return instance()->DescentOrderBatch.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultDescentOrderBatch() {
    const static long def = 64;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setDescentOrderBatch(const long &v) {
    instance()->handle->SetInt("DescentOrderBatch",v);
    instance()->DescentOrderBatch = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeDescentOrderBatch() {
    instance()->handle->RemoveInt("DescentOrderBatch");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docDowngradeLedger() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Count the GPU memory that downgrades already ordered will free as\n"
"credit against the next plan's shortfall. Without it a plan made while\n"
"those are still in flight orders them again, and far more than needed.\n"
"Off is the older behaviour, kept for comparison.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getDowngradeLedger() {
    return instance()->DowngradeLedger.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultDowngradeLedger() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setDowngradeLedger(const bool &v) {
    instance()->handle->SetBool("DowngradeLedger",v);
    instance()->DowngradeLedger = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeDowngradeLedger() {
    instance()->handle->RemoveBool("DowngradeLedger");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docLevelCount() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Number of levels of the mesh ladder. Level 0 is the coarsest and each\n"
"further level halves the error, so raising this adds finer levels.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getLevelCount() {
    return instance()->LevelCount.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultLevelCount() {
    const static long def = 8;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setLevelCount(const long &v) {
    instance()->handle->SetInt("LevelCount",v);
    instance()->LevelCount = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeLevelCount() {
    instance()->handle->RemoveInt("LevelCount");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docLevelScale() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Factor by which an object is tessellated coarser again when GPU\n"
"memory is still short at the coarsest ladder level. Applied object by\n"
"object, least visible error first, until the scene fits. 1 or less\n"
"turns this off.");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getLevelScale() {
    return instance()->LevelScale.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultLevelScale() {
    const static double def = 2.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setLevelScale(const double &v) {
    instance()->handle->SetFloat("LevelScale",v);
    instance()->LevelScale = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeLevelScale() {
    instance()->handle->RemoveFloat("LevelScale");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docLevelBudgetDeadband() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Band above the GPU memory budget, as a fraction of it, inside which no\n"
"downgrades are ordered. Keeps a scene that settles at the budget from\n"
"going back and forth across it. 0 removes the band.");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getLevelBudgetDeadband() {
    return instance()->LevelBudgetDeadband.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultLevelBudgetDeadband() {
    const static double def = 0.03;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setLevelBudgetDeadband(const double &v) {
    instance()->handle->SetFloat("LevelBudgetDeadband",v);
    instance()->LevelBudgetDeadband = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeLevelBudgetDeadband() {
    instance()->handle->RemoveFloat("LevelBudgetDeadband");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docPerViewShownEvictWatermark() {
    return QT_TRANSLATE_NOOP("RenderParams",
"GPU memory use, as a fraction of the budget, above which objects that\n"
"one view had shown on its own and no view shows any more are freed.\n"
"They go first, before anything that costs visible quality. 1 or more\n"
"waits for the budget itself.");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getPerViewShownEvictWatermark() {
    return instance()->PerViewShownEvictWatermark.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultPerViewShownEvictWatermark() {
    const static double def = 0.9;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setPerViewShownEvictWatermark(const double &v) {
    instance()->handle->SetFloat("PerViewShownEvictWatermark",v);
    instance()->PerViewShownEvictWatermark = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removePerViewShownEvictWatermark() {
    instance()->handle->RemoveFloat("PerViewShownEvictWatermark");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docLevelScaleBoxError() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Error, relative to its diagonal, at which an object is no longer\n"
"tessellated and is drawn as its bounding box. 0 or less never uses a\n"
"box.");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getLevelScaleBoxError() {
    return instance()->LevelScaleBoxError.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultLevelScaleBoxError() {
    const static double def = 0.25;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setLevelScaleBoxError(const double &v) {
    instance()->handle->SetFloat("LevelScaleBoxError",v);
    instance()->LevelScaleBoxError = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeLevelScaleBoxError() {
    instance()->handle->RemoveFloat("LevelScaleBoxError");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docSimplifyExhausted() {
    return QT_TRANSLATE_NOOP("RenderParams",
"When tessellating an object coarser no longer removes triangles,\n"
"decimate the mesh it has instead of going straight to its bounding\n"
"box. Display only: the shape and its exact mesh are untouched. Section\n"
"caps through a decimated object can be rough.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getSimplifyExhausted() {
    return instance()->SimplifyExhausted.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultSimplifyExhausted() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setSimplifyExhausted(const bool &v) {
    instance()->handle->SetBool("SimplifyExhausted",v);
    instance()->SimplifyExhausted = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeSimplifyExhausted() {
    instance()->handle->RemoveBool("SimplifyExhausted");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docSimplifyMergeParts() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Let decimation merge vertices across face boundaries. Removes far\n"
"more triangles on shapes made of flat faces, but rounds real creases.\n"
"Per-face colour and selection keep working either way.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getSimplifyMergeParts() {
    return instance()->SimplifyMergeParts.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultSimplifyMergeParts() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setSimplifyMergeParts(const bool &v) {
    instance()->handle->SetBool("SimplifyMergeParts",v);
    instance()->SimplifyMergeParts = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeSimplifyMergeParts() {
    instance()->handle->RemoveBool("SimplifyMergeParts");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docSimplifyMinReduction() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Percentage of an object's triangles a decimation has to remove for the\n"
"result to be kept. Below it the decimation is dropped and the object\n"
"goes on to its bounding box.");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getSimplifyMinReduction() {
    return instance()->SimplifyMinReduction.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultSimplifyMinReduction() {
    const static double def = 20.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setSimplifyMinReduction(const double &v) {
    instance()->handle->SetFloat("SimplifyMinReduction",v);
    instance()->SimplifyMinReduction = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeSimplifyMinReduction() {
    instance()->handle->RemoveFloat("SimplifyMinReduction");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docShapeVertices() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Draw the vertex points at the ends of a shape's edges. They are the\n"
"first thing dropped when GPU memory is short and the last to return.\n"
"Off never draws them. Free vertices and point clouds are always drawn,\n"
"as is everything in Points mode; picking and highlighting are\n"
"unaffected.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getShapeVertices() {
    return instance()->ShapeVertices.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultShapeVertices() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setShapeVertices(const bool &v) {
    instance()->handle->SetBool("ShapeVertices",v);
    instance()->ShapeVertices = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeShapeVertices() {
    instance()->handle->RemoveBool("ShapeVertices");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docPressureDropEdges() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Allow the edges that bound faces to stop being drawn when GPU memory\n"
"is short, after the vertices and before any face quality is given up.\n"
"Wires, sketches and other edges no face uses are never dropped, and\n"
"nothing is dropped in Wireframe mode. Picking and highlighting are\n"
"unaffected.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getPressureDropEdges() {
    return instance()->PressureDropEdges.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultPressureDropEdges() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setPressureDropEdges(const bool &v) {
    instance()->handle->SetBool("PressureDropEdges",v);
    instance()->PressureDropEdges = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removePressureDropEdges() {
    instance()->handle->RemoveBool("PressureDropEdges");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docElementGateStagger() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Frames to wait between the steps that drop vertices and then edges\n"
"when GPU memory is short, and between the steps that bring them back.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getElementGateStagger() {
    return instance()->ElementGateStagger.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultElementGateStagger() {
    const static long def = 15;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setElementGateStagger(const long &v) {
    instance()->handle->SetInt("ElementGateStagger",v);
    instance()->ElementGateStagger = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeElementGateStagger() {
    instance()->handle->RemoveInt("ElementGateStagger");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docTinyElementCutoff() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Measuring tool, 0 = off. Stops drawing every line and point set of\n"
"this many primitives or fewer, to see what the number of draw calls\n"
"costs. Real edges disappear while it is on; not a display setting.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getTinyElementCutoff() {
    return instance()->TinyElementCutoff.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultTinyElementCutoff() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setTinyElementCutoff(const long &v) {
    instance()->handle->SetInt("TinyElementCutoff",v);
    instance()->TinyElementCutoff = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeTinyElementCutoff() {
    instance()->handle->RemoveInt("TinyElementCutoff");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docLoadDropElements() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Stop drawing face edges and edge vertices while a document is still\n"
"loading, and draw them again once it has arrived. Wires, sketches,\n"
"datum lines and point clouds are always drawn. Applies only with\n"
"coarse-first tessellation (CoarseTessellation 0 or above).");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getLoadDropElements() {
    return instance()->LoadDropElements.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultLoadDropElements() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setLoadDropElements(const bool &v) {
    instance()->handle->SetBool("LoadDropElements",v);
    instance()->LoadDropElements = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeLoadDropElements() {
    instance()->handle->RemoveBool("LoadDropElements");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docElementTakeInSets() {
    return QT_TRANSLATE_NOOP("RenderParams",
"How many edge and point sets not on the GPU yet one frame may take in;\n"
"the rest comes in the frames after. 0 = no bound. Keeps the frame after\n"
"a load, or a camera fitted to a large assembly, from uploading every\n"
"set in one long call. Never holds back a wire, a sketch, a point cloud\n"
"or a highlight.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getElementTakeInSets() {
    return instance()->ElementTakeInSets.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultElementTakeInSets() {
    const static long def = 1000;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setElementTakeInSets(const long &v) {
    instance()->handle->SetInt("ElementTakeInSets",v);
    instance()->ElementTakeInSets = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeElementTakeInSets() {
    instance()->handle->RemoveInt("ElementTakeInSets");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docElementTakeInKB() {
    return QT_TRANSLATE_NOOP("RenderParams",
"The same bound in kilobytes of GPU buffers (ElementTakeInSets):\n"
"whichever of the two is spent first ends what a frame takes in.\n"
"One set is always taken, whatever its size. 0 = no bound of\n"
"this kind, and the default: on the driver measured the bytes\n"
"were no cost beside the number of buffers. It is here for a\n"
"model of few and very large edge sets, which was not measured.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getElementTakeInKB() {
    return instance()->ElementTakeInKB.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultElementTakeInKB() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setElementTakeInKB(const long &v) {
    instance()->handle->SetInt("ElementTakeInKB",v);
    instance()->ElementTakeInKB = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeElementTakeInKB() {
    instance()->handle->RemoveInt("ElementTakeInKB");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docEffectResolution() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Resolution of the costly screen-space passes (ground reflection,\n"
"water depth, ambient occlusion) relative to the view, 0.25 to 1.\n"
"Lower is faster and softer; geometry, edges and text stay at full\n"
"resolution.");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getEffectResolution() {
    return instance()->EffectResolution.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultEffectResolution() {
    const static double def = 1.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setEffectResolution(const double &v) {
    instance()->handle->SetFloat("EffectResolution",v);
    instance()->EffectResolution = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeEffectResolution() {
    instance()->handle->RemoveFloat("EffectResolution");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docTemporalAccum() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Keep refining the image while the camera holds still: each further\n"
"frame is shifted by a fraction of a pixel and averaged in, which\n"
"smooths what multisampling cannot (highlights, ambient occlusion,\n"
"outlines). Discarded on any change, so nothing ghosts. Costs GPU time\n"
"while idle, until TemporalAccumSamples frames have been added.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getTemporalAccum() {
    return instance()->TemporalAccum.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultTemporalAccum() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::realisticTemporalAccum() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setTemporalAccum(const bool &v) {
    instance()->handle->SetBool("TemporalAccum",v);
    instance()->TemporalAccum = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeTemporalAccum() {
    instance()->handle->RemoveBool("TemporalAccum");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docTemporalAccumSamples() {
    return QT_TRANSLATE_NOOP("RenderParams",
"How many frames idle accumulation adds up before the view goes quiet,\n"
"2 to 256. Most of the gain comes in the first few; more gives a\n"
"cleaner still image and takes longer.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getTemporalAccumSamples() {
    return instance()->TemporalAccumSamples.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultTemporalAccumSamples() {
    const static long def = 32;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setTemporalAccumSamples(const long &v) {
    instance()->handle->SetInt("TemporalAccumSamples",v);
    instance()->TemporalAccumSamples = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeTemporalAccumSamples() {
    instance()->handle->RemoveInt("TemporalAccumSamples");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docOcclusion() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Skip drawing objects that are completely hidden behind others. The\n"
"image does not change; what is saved is the draw calls. Helps on\n"
"assemblies that hide their own insides, does little for a model that\n"
"is mostly outline. Shadows and reflections of hidden objects are kept.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getOcclusion() {
    return instance()->Occlusion.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultOcclusion() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setOcclusion(const bool &v) {
    instance()->handle->SetBool("Occlusion",v);
    instance()->Occlusion = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeOcclusion() {
    instance()->handle->RemoveBool("Occlusion");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docOcclusionVisibleTtl() {
    return QT_TRANSLATE_NOOP("RenderParams",
"How many frames a node found visible is believed before it is\n"
"tested again. Higher spends fewer queries and keeps drawing\n"
"geometry that has since become hidden for a little longer; lower\n"
"tracks the camera more closely at the cost of more tests. Purely\n"
"a cost trade -- being late here draws too much, never too\n"
"little, so it cannot affect the image.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getOcclusionVisibleTtl() {
    return instance()->OcclusionVisibleTtl.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultOcclusionVisibleTtl() {
    const static long def = 6;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setOcclusionVisibleTtl(const long &v) {
    instance()->handle->SetInt("OcclusionVisibleTtl",v);
    instance()->OcclusionVisibleTtl = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeOcclusionVisibleTtl() {
    instance()->handle->RemoveInt("OcclusionVisibleTtl");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docOcclusionBudget() {
    return QT_TRANSLATE_NOOP("RenderParams",
"How many occlusion tests one frame may issue. The GPU offers\n"
"256 for the whole process and the RenderDebug_Occlusion\n"
"measurement is the other claimant, so the default leaves that\n"
"measurement room to run alongside. Asking for more tests than\n"
"the budget allows is not an error: hidden nodes are offered\n"
"first, since a test is the only way one can come back, and the\n"
"rest are offered again next frame.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getOcclusionBudget() {
    return instance()->OcclusionBudget.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultOcclusionBudget() {
    const static long def = 128;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setOcclusionBudget(const long &v) {
    instance()->handle->SetInt("OcclusionBudget",v);
    instance()->OcclusionBudget = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeOcclusionBudget() {
    instance()->handle->RemoveInt("OcclusionBudget");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docOcclusionMinSubtree() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Do not test an index node standing for fewer drawn instances\n"
"than this. A test is itself a draw, so testing a node that could\n"
"save one draw loses whether it answers hidden or visible.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getOcclusionMinSubtree() {
    return instance()->OcclusionMinSubtree.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultOcclusionMinSubtree() {
    const static long def = 8;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setOcclusionMinSubtree(const long &v) {
    instance()->handle->SetInt("OcclusionMinSubtree",v);
    instance()->OcclusionMinSubtree = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeOcclusionMinSubtree() {
    instance()->handle->RemoveInt("OcclusionMinSubtree");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docOcclusionMaxHidden() {
    return QT_TRANSLATE_NOOP("RenderParams",
"With GPU occlusion queries: frames a hidden object may go without a\n"
"new answer before it is drawn again. A safeguard for when answers\n"
"stop arriving.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getOcclusionMaxHidden() {
    return instance()->OcclusionMaxHidden.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultOcclusionMaxHidden() {
    const static long def = 120;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setOcclusionMaxHidden(const long &v) {
    instance()->handle->SetInt("OcclusionMaxHidden",v);
    instance()->OcclusionMaxHidden = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeOcclusionMaxHidden() {
    instance()->handle->RemoveInt("OcclusionMaxHidden");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docOcclusionDepthPad() {
    return QT_TRANSLATE_NOOP("RenderParams",
"With GPU occlusion queries: how far a test box is moved towards the\n"
"viewer, in depth buffer steps, so that a part lying flat on a larger\n"
"one is not judged hidden. Too small hides visible parts, too large\n"
"hides less; err high.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getOcclusionDepthPad() {
    return instance()->OcclusionDepthPad.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultOcclusionDepthPad() {
    const static long def = 16;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setOcclusionDepthPad(const long &v) {
    instance()->handle->SetInt("OcclusionDepthPad",v);
    instance()->OcclusionDepthPad = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeOcclusionDepthPad() {
    instance()->handle->RemoveInt("OcclusionDepthPad");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docOcclusionConfirm() {
    return QT_TRANSLATE_NOOP("RenderParams",
"With GPU occlusion queries: how many answers of 'hidden' in a row an\n"
"object needs before it is skipped. More reduces flicker and does not\n"
"remove it. Not used when occlusion runs on the CPU, the default.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getOcclusionConfirm() {
    return instance()->OcclusionConfirm.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultOcclusionConfirm() {
    const static long def = 2;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setOcclusionConfirm(const long &v) {
    instance()->handle->SetInt("OcclusionConfirm",v);
    instance()->OcclusionConfirm = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeOcclusionConfirm() {
    instance()->handle->RemoveInt("OcclusionConfirm");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docOcclusionSoftware() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Decide what is hidden with a depth buffer drawn on the CPU instead of\n"
"GPU occlusion queries. The default: its answers belong to the frame\n"
"that asked, where a GPU query answers a frame or two late and can\n"
"flicker. Costs some CPU time per frame.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getOcclusionSoftware() {
    return instance()->OcclusionSoftware.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultOcclusionSoftware() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setOcclusionSoftware(const bool &v) {
    instance()->handle->SetBool("OcclusionSoftware",v);
    instance()->OcclusionSoftware = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeOcclusionSoftware() {
    instance()->handle->RemoveBool("OcclusionSoftware");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docOcclusionOccluderTris() {
    return QT_TRANSLATE_NOOP("RenderParams",
"How many triangles the CPU occlusion buffer may rasterize in one\n"
"frame. Only used when occlusion runs on the CPU.\n"
"\n"
"Occluders are spent largest-on-screen first, so what the budget\n"
"drops is what would have hidden least. Dropping them costs\n"
"culling and never pixels: an occluder that was not rasterized\n"
"simply hides nothing.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getOcclusionOccluderTris() {
    return instance()->OcclusionOccluderTris.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultOcclusionOccluderTris() {
    const static long def = 250000;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setOcclusionOccluderTris(const long &v) {
    instance()->handle->SetInt("OcclusionOccluderTris",v);
    instance()->OcclusionOccluderTris = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeOcclusionOccluderTris() {
    instance()->handle->RemoveInt("OcclusionOccluderTris");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docOcclusionMinOccluder() {
    return QT_TRANSLATE_NOOP("RenderParams",
"How large a draw must appear on screen, in pixels across its\n"
"bounding box diagonal, before it is worth rasterizing into the\n"
"CPU occlusion buffer. Smaller draws can hide almost nothing and\n"
"spend budget that a larger one could use.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getOcclusionMinOccluder() {
    return instance()->OcclusionMinOccluder.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultOcclusionMinOccluder() {
    const static long def = 24;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setOcclusionMinOccluder(const long &v) {
    instance()->handle->SetInt("OcclusionMinOccluder",v);
    instance()->OcclusionMinOccluder = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeOcclusionMinOccluder() {
    instance()->handle->RemoveInt("OcclusionMinOccluder");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docOcclusionThreads() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Worker threads the CPU occlusion buffer may draw its occluders on.\n"
"0 chooses automatically.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getOcclusionThreads() {
    return instance()->OcclusionThreads.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultOcclusionThreads() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setOcclusionThreads(const long &v) {
    instance()->handle->SetInt("OcclusionThreads",v);
    instance()->OcclusionThreads = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeOcclusionThreads() {
    instance()->handle->RemoveInt("OcclusionThreads");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docOcclusionSimd() {
    return QT_TRANSLATE_NOOP("RenderParams",
"With CPU occlusion, discard triangles too small to cover a pixel four\n"
"at a time before the exact rasterizer sees them. Faster, and it cannot\n"
"hide anything visible. Turn off only to measure what it saves.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getOcclusionSimd() {
    return instance()->OcclusionSimd.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultOcclusionSimd() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setOcclusionSimd(const bool &v) {
    instance()->handle->SetBool("OcclusionSimd",v);
    instance()->OcclusionSimd = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeOcclusionSimd() {
    instance()->handle->RemoveBool("OcclusionSimd");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docOcclusionResolution() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Resolution of the CPU occlusion buffer, as a divisor of the view size.\n"
"1 matches the view. Above 1 it can hide visible geometry; change it\n"
"only to measure.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getOcclusionResolution() {
    return instance()->OcclusionResolution.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultOcclusionResolution() {
    const static long def = 1;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setOcclusionResolution(const long &v) {
    instance()->handle->SetInt("OcclusionResolution",v);
    instance()->OcclusionResolution = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeOcclusionResolution() {
    instance()->handle->RemoveInt("OcclusionResolution");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docOcclusionPerInstance() {
    return QT_TRANSLATE_NOOP("RenderParams",
"With CPU occlusion, test each object on its own and not only the group\n"
"it was sorted into, so one visible object no longer keeps its hidden\n"
"neighbours drawn. Hides more for little cost; on by default.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getOcclusionPerInstance() {
    return instance()->OcclusionPerInstance.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultOcclusionPerInstance() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setOcclusionPerInstance(const bool &v) {
    instance()->handle->SetBool("OcclusionPerInstance",v);
    instance()->OcclusionPerInstance = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeOcclusionPerInstance() {
    instance()->handle->RemoveBool("OcclusionPerInstance");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docOcclusionDemoteStreak() {
    return QT_TRANSLATE_NOOP("RenderParams",
"With CPU occlusion: how many frames in a row an object must have been\n"
"completely hidden before its GPU memory may be given back at no\n"
"quality cost. It stays in main memory and returns when seen again.\n"
"0 never does this.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getOcclusionDemoteStreak() {
    return instance()->OcclusionDemoteStreak.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultOcclusionDemoteStreak() {
    const static long def = 8;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setOcclusionDemoteStreak(const long &v) {
    instance()->handle->SetInt("OcclusionDemoteStreak",v);
    instance()->OcclusionDemoteStreak = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeOcclusionDemoteStreak() {
    instance()->handle->RemoveInt("OcclusionDemoteStreak");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docOcclusionCoarse() {
    return QT_TRANSLATE_NOOP("RenderParams",
"With CPU occlusion, draw the occluders from simplified hulls instead\n"
"of their full meshes, so many more of them fit the triangle budget and\n"
"more gets hidden. A hull is moved back by its own error, so it cannot\n"
"hide what is visible.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getOcclusionCoarse() {
    return instance()->OcclusionCoarse.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultOcclusionCoarse() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setOcclusionCoarse(const bool &v) {
    instance()->handle->SetBool("OcclusionCoarse",v);
    instance()->OcclusionCoarse = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeOcclusionCoarse() {
    instance()->handle->RemoveBool("OcclusionCoarse");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docOcclusionCoarseLevel() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Which rung of the decimation ladder an occluder hull is built\n"
"at, coarsest first: the clustering grid is an eighth of the\n"
"mesh's diagonal at 0 and halves per level, so 2 is a\n"
"thirty-second of it. Lower is cheaper to rasterize and further\n"
"from the surface; higher approaches the mesh itself.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getOcclusionCoarseLevel() {
    return instance()->OcclusionCoarseLevel.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultOcclusionCoarseLevel() {
    const static long def = 2;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setOcclusionCoarseLevel(const long &v) {
    instance()->handle->SetInt("OcclusionCoarseLevel",v);
    instance()->OcclusionCoarseLevel = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeOcclusionCoarseLevel() {
    instance()->handle->RemoveInt("OcclusionCoarseLevel");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docOcclusionCoarseMinTris() {
    return QT_TRANSLATE_NOOP("RenderParams",
"How many triangles a draw must carry before it is worth a\n"
"hull. Below this it is rasterized from its mesh: a hull of a\n"
"small mesh saves triangles that were never what spent the\n"
"budget.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getOcclusionCoarseMinTris() {
    return instance()->OcclusionCoarseMinTris.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultOcclusionCoarseMinTris() {
    const static long def = 512;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setOcclusionCoarseMinTris(const long &v) {
    instance()->handle->SetInt("OcclusionCoarseMinTris",v);
    instance()->OcclusionCoarseMinTris = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeOcclusionCoarseMinTris() {
    instance()->handle->RemoveInt("OcclusionCoarseMinTris");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docOcclusionCoarseBuilds() {
    return QT_TRANSLATE_NOOP("RenderParams",
"How many occluder hulls may be built in one frame. Building is\n"
"parallel but not free, so a scene that has just come into view\n"
"acquires its hulls over several frames rather than stalling one.\n"
"0 freezes the cache at what it already holds.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getOcclusionCoarseBuilds() {
    return instance()->OcclusionCoarseBuilds.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultOcclusionCoarseBuilds() {
    const static long def = 8;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setOcclusionCoarseBuilds(const long &v) {
    instance()->handle->SetInt("OcclusionCoarseBuilds",v);
    instance()->OcclusionCoarseBuilds = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeOcclusionCoarseBuilds() {
    instance()->handle->RemoveInt("OcclusionCoarseBuilds");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docOcclusionCoarseBias() {
    return QT_TRANSLATE_NOOP("RenderParams",
"With coarse occluders: how far a hull is moved away from the camera,\n"
"as a percentage of its own error. 100 guarantees it hides nothing\n"
"visible; less hides more and may hide visible parts.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getOcclusionCoarseBias() {
    return instance()->OcclusionCoarseBias.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultOcclusionCoarseBias() {
    const static long def = 100;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setOcclusionCoarseBias(const long &v) {
    instance()->handle->SetInt("OcclusionCoarseBias",v);
    instance()->OcclusionCoarseBias = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeOcclusionCoarseBias() {
    instance()->handle->RemoveInt("OcclusionCoarseBias");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docOcclusionCoarseMemory() {
    return QT_TRANSLATE_NOOP("RenderParams",
"What the occluder hull cache may hold, in megabytes, before\n"
"the least recently used hulls are dropped. A dropped hull costs a\n"
"rebuild when its occluder comes back into view, never\n"
"correctness.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getOcclusionCoarseMemory() {
    return instance()->OcclusionCoarseMemory.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultOcclusionCoarseMemory() {
    const static long def = 64;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setOcclusionCoarseMemory(const long &v) {
    instance()->handle->SetInt("OcclusionCoarseMemory",v);
    instance()->OcclusionCoarseMemory = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeOcclusionCoarseMemory() {
    instance()->handle->RemoveInt("OcclusionCoarseMemory");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docOcclusionBenefitProbe() {
    return QT_TRANSLATE_NOOP("RenderParams",
"For diagnosing occlusion culling: measures whether it saves time on this model and view. Leave it off. With the 'Occlusion culling' setting on, it turns culling off and on for stretches of frames, which makes the frame rate uneven, and logs in the report view whether culling is worth it.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getOcclusionBenefitProbe() {
    return instance()->OcclusionBenefitProbe.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultOcclusionBenefitProbe() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setOcclusionBenefitProbe(const bool &v) {
    instance()->handle->SetBool("OcclusionBenefitProbe",v);
    instance()->OcclusionBenefitProbe = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeOcclusionBenefitProbe() {
    instance()->handle->RemoveBool("OcclusionBenefitProbe");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docEdgeLines() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Draw the edges and corner points of parts that have faces. Off shows the faces alone. Lines without faces, such as sketches, are drawn either way, and so are parts shown as wireframe. Edges can still be pointed at and selected.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getEdgeLines() {
    return instance()->EdgeLines.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultEdgeLines() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::realisticEdgeLines() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setEdgeLines(const bool &v) {
    instance()->handle->SetBool("EdgeLines",v);
    instance()->EdgeLines = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeEdgeLines() {
    instance()->handle->RemoveBool("EdgeLines");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docAO() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Enable screen space ambient occlusion of the experimental render\n"
"engine (render cache mode 3 with a selected renderer type).");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getAO() {
    return instance()->AO.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultAO() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::realisticAO() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setAO(const bool &v) {
    instance()->handle->SetBool("AO",v);
    instance()->AO = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeAO() {
    instance()->handle->RemoveBool("AO");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docShadow() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Draw the shadows that the scene light casts. Off keeps the light itself, and also takes away light shafts and caustics, which are made from the shadows. Does nothing unless \"Shadows\" in the shading panel switches the light on.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getShadow() {
    return instance()->Shadow.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultShadow() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setShadow(const bool &v) {
    instance()->handle->SetBool("Shadow",v);
    instance()->Shadow = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeShadow() {
    instance()->handle->RemoveBool("Shadow");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docAOMethod() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Ambient occlusion algorithm. 0 = classic hemisphere-kernel\n"
"SSAO (screen-space depth-difference sampling). 1 = GTAO\n"
"(ground-truth ambient occlusion, XeGTAO-style horizon-based\n"
"visibility integration): physically correct occlusion falloff,\n"
"tight contact shadows without the wide low-contrast wash of\n"
"classic SSAO at large radii.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getAOMethod() {
    return instance()->AOMethod.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultAOMethod() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::realisticAOMethod() {
    const static long def = 1;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setAOMethod(const long &v) {
    instance()->handle->SetInt("AOMethod",v);
    instance()->AOMethod = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeAOMethod() {
    instance()->handle->RemoveInt("AOMethod");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docAOSlices() {
    return QT_TRANSLATE_NOOP("RenderParams",
"With the GTAO (horizon) ambient occlusion method only: how many directions each pixel looks in for nearby surfaces, 1 to 32; 0 means 9. The main quality versus speed setting: too few shows as blotchy grain, and the cost grows in step with the number.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getAOSlices() {
    return instance()->AOSlices.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultAOSlices() {
    const static long def = 9;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setAOSlices(const long &v) {
    instance()->handle->SetInt("AOSlices",v);
    instance()->AOSlices = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeAOSlices() {
    instance()->handle->RemoveInt("AOSlices");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docAOSteps() {
    return QT_TRANSLATE_NOOP("RenderParams",
"GTAO only: horizon-march samples per slice side. More steps\n"
"resolve distant occluders more stably (less mid-frequency blotch\n"
"on grazing surfaces), at linear cost.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getAOSteps() {
    return instance()->AOSteps.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultAOSteps() {
    const static long def = 3;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setAOSteps(const long &v) {
    instance()->handle->SetInt("AOSteps",v);
    instance()->AOSteps = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeAOSteps() {
    instance()->handle->RemoveInt("AOSteps");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docAORadius() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Ambient occlusion sample radius in world units.\n"
"Zero means automatic (a fraction of the scene size).");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getAORadius() {
    return instance()->AORadius.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultAORadius() {
    const static double def = 0.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setAORadius(const double &v) {
    instance()->handle->SetFloat("AORadius",v);
    instance()->AORadius = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeAORadius() {
    instance()->handle->RemoveFloat("AORadius");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docAOIntensity() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Ambient occlusion darkening strength.");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getAOIntensity() {
    return instance()->AOIntensity.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultAOIntensity() {
    const static double def = 0.6;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setAOIntensity(const double &v) {
    instance()->handle->SetFloat("AOIntensity",v);
    instance()->AOIntensity = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeAOIntensity() {
    instance()->handle->RemoveFloat("AOIntensity");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docAOResolution() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Resolution of ambient occlusion relative to the view, 0.25 to 1,\n"
"independent of EffectResolution. Lower is faster and less sharp.");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getAOResolution() {
    return instance()->AOResolution.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultAOResolution() {
    const static double def = 1.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setAOResolution(const double &v) {
    instance()->handle->SetFloat("AOResolution",v);
    instance()->AOResolution = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeAOResolution() {
    instance()->handle->RemoveFloat("AOResolution");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docCavity() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Darken creases and ridges of the geometry in screen space, so the\n"
"shape reads without relying on the lighting. Works best with the\n"
"Shaded draw style, where no edges are drawn. Independent of ambient\n"
"occlusion. Needs render cache mode 3 with a renderer selected.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getCavity() {
    return instance()->Cavity.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultCavity() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setCavity(const bool &v) {
    instance()->handle->SetBool("Cavity",v);
    instance()->Cavity = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeCavity() {
    instance()->handle->RemoveBool("Cavity");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docCavityRadius() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Distance in pixels over which cavity shading measures curvature. 1\n"
"sees only hard creases, sharply. Larger values bring in fillets and\n"
"broad curvature and widen the creases to a band of that width.");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getCavityRadius() {
    return instance()->CavityRadius.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultCavityRadius() {
    const static double def = 1.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setCavityRadius(const double &v) {
    instance()->handle->SetFloat("CavityRadius",v);
    instance()->CavityRadius = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeCavityRadius() {
    instance()->handle->RemoveFloat("CavityRadius");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docCavityValley() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Cavity darkening strength in concave creases (inside corners,\n"
"fillets, pockets). Zero disables the valley term.");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getCavityValley() {
    return instance()->CavityValley.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultCavityValley() {
    const static double def = 1.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setCavityValley(const double &v) {
    instance()->handle->SetFloat("CavityValley",v);
    instance()->CavityValley = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeCavityValley() {
    instance()->handle->RemoveFloat("CavityValley");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docCavityRidge() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Cavity darkening strength on convex ridges (outside corners,\n"
"chamfers). Reads as a soft contour along edges. Zero disables the\n"
"ridge term.\n"
"\n"
"Both terms darken: the pass multiplies the finished 8-bit scene\n"
"color, which cannot brighten past white, so the ridge highlight\n"
"some workbench renderers use is not available here.");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getCavityRidge() {
    return instance()->CavityRidge.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultCavityRidge() {
    const static double def = 0.5;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setCavityRidge(const double &v) {
    instance()->handle->SetFloat("CavityRidge",v);
    instance()->CavityRidge = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeCavityRidge() {
    instance()->handle->RemoveFloat("CavityRidge");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docMatcap() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Shade surfaces by the direction they face the viewer, with a fixed\n"
"studio lighting attached to the camera, so shape reads the same\n"
"wherever the scene light is. Overrides physically based shading.\n"
"Needs render cache mode 3 with a renderer selected.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getMatcap() {
    return instance()->Matcap.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultMatcap() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setMatcap(const bool &v) {
    instance()->handle->SetBool("Matcap",v);
    instance()->Matcap = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeMatcap() {
    instance()->handle->RemoveBool("Matcap");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docMatcapPreset() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Which matcap to shade with. Studio: a soft key light. Clay: matte,\n"
"form alone. Metal: banded, exaggerates curvature. Pearl: warm and cool,\n"
"shows undulation. Zebra: stripes that step at a crease, kink at a\n"
"tangent seam and run through where curvature is continuous. Draft:\n"
"green released, yellow too steep, red undercut along MatcapDirection.\n"
"Curvature: blue negative, green flat, red positive.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getMatcapPreset() {
    return instance()->MatcapPreset.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultMatcapPreset() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setMatcapPreset(const long &v) {
    instance()->handle->SetInt("MatcapPreset",v);
    instance()->MatcapPreset = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeMatcapPreset() {
    instance()->handle->RemoveInt("MatcapPreset");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docMatcapFixed() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Zebra matcap only: the room of stripes looked at along the view's\n"
"MatcapDirection instead of the camera, so the stripes stay where they\n"
"are on the surface as the view turns -- follow one across an edge by\n"
"turning the model.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getMatcapFixed() {
    return instance()->MatcapFixed.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultMatcapFixed() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setMatcapFixed(const bool &v) {
    instance()->handle->SetBool("MatcapFixed",v);
    instance()->MatcapFixed = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeMatcapFixed() {
    instance()->handle->RemoveBool("MatcapFixed");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docMatcapCurvature() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Curvature matcap only: which curvature it colours. Gaussian: the\n"
"product of the two principal ones, negative at a saddle. Mean: their\n"
"average. Least and Greatest: each of them.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getMatcapCurvature() {
    return instance()->MatcapCurvature.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultMatcapCurvature() {
    const static long def = 1;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setMatcapCurvature(const long &v) {
    instance()->handle->SetInt("MatcapCurvature",v);
    instance()->MatcapCurvature = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeMatcapCurvature() {
    instance()->handle->RemoveInt("MatcapCurvature");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docMatcapCurvatureRange() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Curvature matcap only: the curvature, in 1/mm, the colours saturate\n"
"at -- red at it, blue at its negative. 0.1 is a radius of 10 mm.");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getMatcapCurvatureRange() {
    return instance()->MatcapCurvatureRange.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultMatcapCurvatureRange() {
    const static double def = 0.1;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setMatcapCurvatureRange(const double &v) {
    instance()->handle->SetFloat("MatcapCurvatureRange",v);
    instance()->MatcapCurvatureRange = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeMatcapCurvatureRange() {
    instance()->handle->RemoveFloat("MatcapCurvatureRange");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docMatcapDraftAngle() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Draft matcap only: the least draft, in degrees. A face drafted more\n"
"than this along the pull is released (green), less than its negative\n"
"is an undercut (red), and between the two it is too steep (yellow).");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getMatcapDraftAngle() {
    return instance()->MatcapDraftAngle.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultMatcapDraftAngle() {
    const static double def = 1.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setMatcapDraftAngle(const double &v) {
    instance()->handle->SetFloat("MatcapDraftAngle",v);
    instance()->MatcapDraftAngle = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeMatcapDraftAngle() {
    instance()->handle->RemoveFloat("MatcapDraftAngle");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docMatcapStripes() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Zebra matcap only: how many dark/light stripe pairs the\n"
"mirrored room has between its two poles. More stripes show a\n"
"smaller change of direction, until they are finer than the\n"
"view can draw -- zoom in rather than raise it without end. The\n"
"stripes are as true as the view mesh: lower the object's\n"
"Deviation before reading a fine pattern.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getMatcapStripes() {
    return instance()->MatcapStripes.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultMatcapStripes() {
    const static long def = 6;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setMatcapStripes(const long &v) {
    instance()->handle->SetInt("MatcapStripes",v);
    instance()->MatcapStripes = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeMatcapStripes() {
    instance()->handle->RemoveInt("MatcapStripes");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docMatcapTint() {
    return QT_TRANSLATE_NOOP("RenderParams",
"How much each object's own color tints the matcap, 0 to 1.\n"
"One multiplies the matcap by the object color, so the matcap\n"
"supplies the shading and the assembly keeps its color coding.\n"
"Zero shades the whole scene as one uniform material instead,\n"
"which drops the color coding but makes shape directly\n"
"comparable across parts.");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getMatcapTint() {
    return instance()->MatcapTint.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultMatcapTint() {
    const static double def = 1.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setMatcapTint(const double &v) {
    instance()->handle->SetFloat("MatcapTint",v);
    instance()->MatcapTint = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeMatcapTint() {
    instance()->handle->RemoveFloat("MatcapTint");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docPBR() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Enable physically based shading with image based lighting of\n"
"the experimental render engine (render cache mode 3 with a\n"
"selected renderer type). Replaces the Classic headlight shading\n"
"of lit surfaces with a metallic/roughness material lit by a\n"
"built-in studio environment.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getPBR() {
    return instance()->PBR.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultPBR() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setPBR(const bool &v) {
    instance()->handle->SetBool("PBR",v);
    instance()->PBR = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removePBR() {
    instance()->handle->RemoveBool("PBR");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docPBRMetallic() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Metalness of physically based shaded surfaces, 0 to 1.");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getPBRMetallic() {
    return instance()->PBRMetallic.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultPBRMetallic() {
    const static double def = 0.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setPBRMetallic(const double &v) {
    instance()->handle->SetFloat("PBRMetallic",v);
    instance()->PBRMetallic = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removePBRMetallic() {
    instance()->handle->RemoveFloat("PBRMetallic");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docPBRRoughness() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Roughness of physically based shaded surfaces, 0 to 1.\n"
"Zero means automatic (derived from each material's shininess).");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getPBRRoughness() {
    return instance()->PBRRoughness.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultPBRRoughness() {
    const static double def = 0.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setPBRRoughness(const double &v) {
    instance()->handle->SetFloat("PBRRoughness",v);
    instance()->PBRRoughness = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removePBRRoughness() {
    instance()->handle->RemoveFloat("PBRRoughness");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docRealisticSetByUser() {
    return QT_TRANSLATE_NOOP("RenderParams",
"The settings that were changed in the shading panel of a realistic view. New realistic views take them from the preferences.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string RenderParams::getRealisticSetByUser() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->RealisticSetByUser;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & RenderParams::defaultRealisticSetByUser() {
    const static std::string def = "";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setRealisticSetByUser(const std::string &v) {
    instance()->handle->SetASCII("RealisticSetByUser",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->RealisticSetByUser = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeRealisticSetByUser() {
    instance()->handle->RemoveASCII("RealisticSetByUser");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docPlainPartLook() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Draw parts that have neither a material nor an appearance of their own as if they had one: grey parts as aluminium, colored, white and black parts as satin plastic. The part itself is not changed. Takes effect with physically based shading.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getPlainPartLook() {
    return instance()->PlainPartLook.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultPlainPartLook() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::realisticPlainPartLook() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setPlainPartLook(const bool &v) {
    instance()->handle->SetBool("PlainPartLook",v);
    instance()->PlainPartLook = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removePlainPartLook() {
    instance()->handle->RemoveBool("PlainPartLook");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docPBRHighlightKnee() {
    return QT_TRANSLATE_NOOP("RenderParams",
"The brightness from which lit surfaces are softened towards white, from 0 to 1, so that light parts stay apart where they mirror a lamp. 1 softens nothing. Takes effect with physically based shading.");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getPBRHighlightKnee() {
    return instance()->PBRHighlightKnee.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultPBRHighlightKnee() {
    const static double def = 1.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::realisticPBRHighlightKnee() {
    const static double def = 0.7;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setPBRHighlightKnee(const double &v) {
    instance()->handle->SetFloat("PBRHighlightKnee",v);
    instance()->PBRHighlightKnee = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removePBRHighlightKnee() {
    instance()->handle->RemoveFloat("PBRHighlightKnee");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docPBRFromSpecular() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Read the specular colour of a classic appearance as metalness when\n"
"the material states none, so that presets such as Gold or Steel look\n"
"like metal under physically based shading. A stated metalness is\n"
"never changed.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getPBRFromSpecular() {
    return instance()->PBRFromSpecular.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultPBRFromSpecular() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setPBRFromSpecular(const bool &v) {
    instance()->handle->SetBool("PBRFromSpecular",v);
    instance()->PBRFromSpecular = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removePBRFromSpecular() {
    instance()->handle->RemoveBool("PBRFromSpecular");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docShininessMapping() {
    return QT_TRANSLATE_NOOP("RenderParams",
"How the shininess of a classic appearance becomes a roughness when the\n"
"material states none. 'GL exponent' reads it as the OpenGL exponent,\n"
"where the shiniest material is still satin. 'Full range' reads it as\n"
"0 to 100%, matte to mirror. A stated roughness is never changed.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getShininessMapping() {
    return instance()->ShininessMapping.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultShininessMapping() {
    const static long def = 1;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setShininessMapping(const long &v) {
    instance()->handle->SetInt("ShininessMapping",v);
    instance()->ShininessMapping = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeShininessMapping() {
    instance()->handle->RemoveInt("ShininessMapping");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docPBREnvPreset() {
    return QT_TRANSLATE_NOOP("RenderParams",
"The room a part stands in and mirrors, where no environment image is set. Each comes with a lamp and a brightness of its own in the realistic shading. The ones marked as earlier are kept for files that have them.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getPBREnvPreset() {
    return instance()->PBREnvPreset.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultPBREnvPreset() {
    const static long def = 1;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::realisticPBREnvPreset() {
    const static long def = 6;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setPBREnvPreset(const long &v) {
    instance()->handle->SetInt("PBREnvPreset",v);
    instance()->PBREnvPreset = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removePBREnvPreset() {
    instance()->handle->RemoveInt("PBREnvPreset");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docPBREnvIntensity() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Brightness of the image based lighting environment.");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getPBREnvIntensity() {
    return instance()->PBREnvIntensity.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultPBREnvIntensity() {
    const static double def = 1.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::realisticPBREnvIntensity() {
    const static double def = 1.11;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setPBREnvIntensity(const double &v) {
    instance()->handle->SetFloat("PBREnvIntensity",v);
    instance()->PBREnvIntensity = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removePBREnvIntensity() {
    instance()->handle->RemoveFloat("PBREnvIntensity");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docPBREnvImage() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Image file used as the lighting environment instead of the built-in\n"
"one. A 2:1 image is read as a lat-long panorama, anything squarer as a\n"
"sphere map. Radiance files (.hdr, .pic) keep their real brightness and\n"
"are the format to use; OpenEXR is not read. 1K or 2K is plenty. Empty\n"
"uses the Texture mapping dialog's image, then the built-in environment.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string RenderParams::getPBREnvImage() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->PBREnvImage;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & RenderParams::defaultPBREnvImage() {
    const static std::string def = "";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setPBREnvImage(const std::string &v) {
    instance()->handle->SetASCII("PBREnvImage",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->PBREnvImage = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removePBREnvImage() {
    instance()->handle->RemoveASCII("PBREnvImage");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docPBREnvEmbed() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Store a copy of the environment image in the document, so the lighting\n"
"travels with the file instead of depending on a path on one machine.\n"
"The copy takes precedence over the path.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getPBREnvEmbed() {
    return instance()->PBREnvEmbed.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultPBREnvEmbed() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setPBREnvEmbed(const bool &v) {
    instance()->handle->SetBool("PBREnvEmbed",v);
    instance()->PBREnvEmbed = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removePBREnvEmbed() {
    instance()->handle->RemoveBool("PBREnvEmbed");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docPBREnvBackground() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Show the lighting environment as the view background while physically\n"
"based shading is active, so reflections have a visible source. Other\n"
"shading models keep the background gradient.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getPBREnvBackground() {
    return instance()->PBREnvBackground.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultPBREnvBackground() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::realisticPBREnvBackground() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setPBREnvBackground(const bool &v) {
    instance()->handle->SetBool("PBREnvBackground",v);
    instance()->PBREnvBackground = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removePBREnvBackground() {
    instance()->handle->RemoveBool("PBREnvBackground");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docPBREnvBackgroundBrightness() {
    return QT_TRANSLATE_NOOP("RenderParams",
"How bright the environment is drawn as the background, 1 being as bright as it lights the model. Only the background is affected, so a lamp can show its shadows in a dim room with a bright background.");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getPBREnvBackgroundBrightness() {
    return instance()->PBREnvBackgroundBrightness.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultPBREnvBackgroundBrightness() {
    const static double def = 1.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::realisticPBREnvBackgroundBrightness() {
    const static double def = 1.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setPBREnvBackgroundBrightness(const double &v) {
    instance()->handle->SetFloat("PBREnvBackgroundBrightness",v);
    instance()->PBREnvBackgroundBrightness = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removePBREnvBackgroundBrightness() {
    instance()->handle->RemoveFloat("PBREnvBackgroundBrightness");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docPBREnvBlur() {
    return QT_TRANSLATE_NOOP("RenderParams",
"How far out of focus the environment is drawn as the background, 0 to\n"
"1. 0 is as sharp as it was baked. Only the background is affected:\n"
"lighting and reflections always read the sharp environment.");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getPBREnvBlur() {
    return instance()->PBREnvBlur.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultPBREnvBlur() {
    const static double def = 0.25;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::realisticPBREnvBlur() {
    const static double def = 0.6;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setPBREnvBlur(const double &v) {
    instance()->handle->SetFloat("PBREnvBlur",v);
    instance()->PBREnvBlur = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removePBREnvBlur() {
    instance()->handle->RemoveFloat("PBREnvBlur");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docBumpScale() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Strength of bump/normal mapped surfaces (SoBumpMap) of the\n"
"experimental render engine: scales the slope of normal maps and\n"
"the height amplitude of grayscale bump maps.");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getBumpScale() {
    return instance()->BumpScale.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultBumpScale() {
    const static double def = 1.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setBumpScale(const double &v) {
    instance()->handle->SetFloat("BumpScale",v);
    instance()->BumpScale = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeBumpScale() {
    instance()->handle->RemoveFloat("BumpScale");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docParallax() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Parallax-occlusion map grayscale bump maps (SoBumpMap) of the\n"
"experimental render engine, shifting the texture with the view\n"
"angle for a strong relief impression.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getParallax() {
    return instance()->Parallax.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultParallax() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setParallax(const bool &v) {
    instance()->handle->SetBool("Parallax",v);
    instance()->Parallax = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeParallax() {
    instance()->handle->RemoveBool("Parallax");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docVolumetric() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Show the scene light as shafts in the air, broken where the model casts a shadow. Needs \"Shadows\" in the shading panel on.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getVolumetric() {
    return instance()->Volumetric.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultVolumetric() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setVolumetric(const bool &v) {
    instance()->handle->SetBool("Volumetric",v);
    instance()->Volumetric = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeVolumetric() {
    instance()->handle->RemoveBool("Volumetric");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docVolumetricIntensity() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Brightness of the inscattered (light shaft) light.");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getVolumetricIntensity() {
    return instance()->VolumetricIntensity.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultVolumetricIntensity() {
    const static double def = 1.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setVolumetricIntensity(const double &v) {
    instance()->handle->SetFloat("VolumetricIntensity",v);
    instance()->VolumetricIntensity = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeVolumetricIntensity() {
    instance()->handle->RemoveFloat("VolumetricIntensity");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docVolumetricDensity() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Scattering medium density in inverse world units.\n"
"Zero means automatic (a fraction of the scene size).");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getVolumetricDensity() {
    return instance()->VolumetricDensity.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultVolumetricDensity() {
    const static double def = 0.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setVolumetricDensity(const double &v) {
    instance()->handle->SetFloat("VolumetricDensity",v);
    instance()->VolumetricDensity = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeVolumetricDensity() {
    instance()->handle->RemoveFloat("VolumetricDensity");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docCaustics() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Play a moving pattern of light on what lies below the water of a water body (an object with the Render_Water property). Needs \"Light shafts\", and \"Shadows\" in the shading panel on.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getCaustics() {
    return instance()->Caustics.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultCaustics() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setCaustics(const bool &v) {
    instance()->handle->SetBool("Caustics",v);
    instance()->Caustics = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeCaustics() {
    instance()->handle->RemoveBool("Caustics");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docCausticsIntensity() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Brightness of the projected caustic pattern.");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getCausticsIntensity() {
    return instance()->CausticsIntensity.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultCausticsIntensity() {
    const static double def = 1.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setCausticsIntensity(const double &v) {
    instance()->handle->SetFloat("CausticsIntensity",v);
    instance()->CausticsIntensity = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeCausticsIntensity() {
    instance()->handle->RemoveFloat("CausticsIntensity");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docCausticsScale() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Caustic pattern cell frequency in inverse world units.\n"
"Zero means automatic (a fraction of the water body size).");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getCausticsScale() {
    return instance()->CausticsScale.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultCausticsScale() {
    const static double def = 0.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setCausticsScale(const double &v) {
    instance()->handle->SetFloat("CausticsScale",v);
    instance()->CausticsScale = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeCausticsScale() {
    instance()->handle->RemoveFloat("CausticsScale");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docCausticsSpeed() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Animation speed of the caustic pattern; zero freezes it.");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getCausticsSpeed() {
    return instance()->CausticsSpeed.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultCausticsSpeed() {
    const static double def = 1.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setCausticsSpeed(const double &v) {
    instance()->handle->SetFloat("CausticsSpeed",v);
    instance()->CausticsSpeed = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeCausticsSpeed() {
    instance()->handle->RemoveFloat("CausticsSpeed");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docWaterSurface() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Show water bodies (objects with the Render_Water property) with a moving water surface that refracts what lies behind it and reflects its surroundings. The sparkle of the light on it needs \"Shadows\" in the shading panel on.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getWaterSurface() {
    return instance()->WaterSurface.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultWaterSurface() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setWaterSurface(const bool &v) {
    instance()->handle->SetBool("WaterSurface",v);
    instance()->WaterSurface = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeWaterSurface() {
    instance()->handle->RemoveBool("WaterSurface");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docWaterWaveStrength() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Amplitude of the animated wave perturbation of the water\n"
"surface normal; zero gives a flat mirror-like surface.");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getWaterWaveStrength() {
    return instance()->WaterWaveStrength.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultWaterWaveStrength() {
    const static double def = 0.3;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setWaterWaveStrength(const double &v) {
    instance()->handle->SetFloat("WaterWaveStrength",v);
    instance()->WaterWaveStrength = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeWaterWaveStrength() {
    instance()->handle->RemoveFloat("WaterWaveStrength");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docWaterWaveScale() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Wave frequency in inverse world units.\n"
"Zero means automatic (a fraction of the water body size).");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getWaterWaveScale() {
    return instance()->WaterWaveScale.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultWaterWaveScale() {
    const static double def = 0.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setWaterWaveScale(const double &v) {
    instance()->handle->SetFloat("WaterWaveScale",v);
    instance()->WaterWaveScale = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeWaterWaveScale() {
    instance()->handle->RemoveFloat("WaterWaveScale");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docWaterWaveSpeed() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Animation speed of the water surface waves; zero freezes\n"
"them.");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getWaterWaveSpeed() {
    return instance()->WaterWaveSpeed.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultWaterWaveSpeed() {
    const static double def = 1.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setWaterWaveSpeed(const double &v) {
    instance()->handle->SetFloat("WaterWaveSpeed",v);
    instance()->WaterWaveSpeed = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeWaterWaveSpeed() {
    instance()->handle->RemoveFloat("WaterWaveSpeed");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docWaterAbsorption() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Beer-Lambert absorption strength of the water surface\n"
"refraction: the refracted scene is dimmed and tinted by the\n"
"water column it travels through (channels the water color lacks\n"
"are absorbed most), so the water gains body and the bottom\n"
"recedes with depth. Zero = crystal clear.");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getWaterAbsorption() {
    return instance()->WaterAbsorption.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultWaterAbsorption() {
    const static double def = 0.2;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setWaterAbsorption(const double &v) {
    instance()->handle->SetFloat("WaterAbsorption",v);
    instance()->WaterAbsorption = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeWaterAbsorption() {
    instance()->handle->RemoveFloat("WaterAbsorption");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docWaterInscatter() {
    return QT_TRANSLATE_NOOP("RenderParams",
"How much the water's own color is added back into the\n"
"depth-absorbed refraction (in-scattering); zero leaves absorbed\n"
"regions dark, one fills them with the water color.");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getWaterInscatter() {
    return instance()->WaterInscatter.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultWaterInscatter() {
    const static double def = 0.5;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setWaterInscatter(const double &v) {
    instance()->handle->SetFloat("WaterInscatter",v);
    instance()->WaterInscatter = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeWaterInscatter() {
    instance()->handle->RemoveFloat("WaterInscatter");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docWaterRefraction() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Screen-space refraction of the scene behind the water\n"
"surface. When off the surface shows a flat water colour instead\n"
"of the see-through refracted scene.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getWaterRefraction() {
    return instance()->WaterRefraction.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultWaterRefraction() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setWaterRefraction(const bool &v) {
    instance()->handle->SetBool("WaterRefraction",v);
    instance()->WaterRefraction = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeWaterRefraction() {
    instance()->handle->RemoveBool("WaterRefraction");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docWaterReflection() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Reflection on the water surface (Fresnel-blended). When off\n"
"the surface only refracts. See WaterPlanarReflection for the\n"
"reflection method.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getWaterReflection() {
    return instance()->WaterReflection.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultWaterReflection() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setWaterReflection(const bool &v) {
    instance()->handle->SetBool("WaterReflection",v);
    instance()->WaterReflection = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeWaterReflection() {
    instance()->handle->RemoveBool("WaterReflection");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docWaterPlanarReflection() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Reflection method when WaterReflection is on: planar (a\n"
"mirror-camera re-render of the scene about the water plane -\n"
"exact, no taper) when true, else screen-space reflection (a\n"
"cheaper per-pixel ray march that can only reflect on-screen\n"
"geometry and tapers past it). The environment cubemap is the\n"
"fallback for both.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getWaterPlanarReflection() {
    return instance()->WaterPlanarReflection.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultWaterPlanarReflection() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setWaterPlanarReflection(const bool &v) {
    instance()->handle->SetBool("WaterPlanarReflection",v);
    instance()->WaterPlanarReflection = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeWaterPlanarReflection() {
    instance()->handle->RemoveBool("WaterPlanarReflection");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docWaterShadow() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Let the model cast its shadow on the water surface, where the light's sparkle goes out too. Off leaves the surface fully lit; what lies below the water keeps its shadows either way. Needs \"Shadows\" in the shading panel on.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getWaterShadow() {
    return instance()->WaterShadow.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultWaterShadow() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setWaterShadow(const bool &v) {
    instance()->handle->SetBool("WaterShadow",v);
    instance()->WaterShadow = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeWaterShadow() {
    instance()->handle->RemoveBool("WaterShadow");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docWaterRippleType() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Ripples the water surface has by itself: 0 wind waves, 1 rain rings,\n"
"2 none. Rings from fountains and from particles striking the water\n"
"show in every case.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getWaterRippleType() {
    return instance()->WaterRippleType.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultWaterRippleType() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setWaterRippleType(const long &v) {
    instance()->handle->SetInt("WaterRippleType",v);
    instance()->WaterRippleType = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeWaterRippleType() {
    instance()->handle->RemoveInt("WaterRippleType");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docWaterRippleDensity() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Drop density of the rain ripple type: how many drop cells\n"
"fit per wave-scale unit. Higher rains harder - more, smaller\n"
"rings; lower gives sparse large rings. The wave ripple type\n"
"ignores it.");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getWaterRippleDensity() {
    return instance()->WaterRippleDensity.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultWaterRippleDensity() {
    const static double def = 1.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setWaterRippleDensity(const double &v) {
    instance()->handle->SetFloat("WaterRippleDensity",v);
    instance()->WaterRippleDensity = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeWaterRippleDensity() {
    instance()->handle->RemoveFloat("WaterRippleDensity");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docWaterImpactStrength() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Height of the rings raised where particles actually strike\n"
"the water - a fountain's droplets landing in its own basin.\n"
"Unlike the rain ripple type these are not a pattern: nothing\n"
"appears unless something hits the surface, and it appears\n"
"where it hit. Zero turns them off. Needs a stateful emitter\n"
"whose step program reports its impacts.");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getWaterImpactStrength() {
    return instance()->WaterImpactStrength.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultWaterImpactStrength() {
    const static double def = 1.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setWaterImpactStrength(const double &v) {
    instance()->handle->SetFloat("WaterImpactStrength",v);
    instance()->WaterImpactStrength = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeWaterImpactStrength() {
    instance()->handle->RemoveFloat("WaterImpactStrength");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docWaterImpactLife() {
    return QT_TRANSLATE_NOOP("RenderParams",
"How long an impact ring lives, in seconds - which is also\n"
"how far it travels, since a ring is sized to have crossed two\n"
"cells of the impact map when it dies. Longer makes slower,\n"
"wider-travelling rings out of the same hits.");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getWaterImpactLife() {
    return instance()->WaterImpactLife.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultWaterImpactLife() {
    const static double def = 1.1;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setWaterImpactLife(const double &v) {
    instance()->handle->SetFloat("WaterImpactLife",v);
    instance()->WaterImpactLife = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeWaterImpactLife() {
    instance()->handle->RemoveFloat("WaterImpactLife");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docWaterShadowWobble() {
    return QT_TRANSLATE_NOOP("RenderParams",
"How much the shadow band on the water surface wobbles with\n"
"the wave field: the shadow is looked up at the wave-displaced\n"
"surface point scaled by this factor. Zero pins the shadow\n"
"boundary to the flat surface (a straight edge), one is the\n"
"physical wave height, larger values exaggerate the ripple.");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getWaterShadowWobble() {
    return instance()->WaterShadowWobble.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultWaterShadowWobble() {
    const static double def = 1.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setWaterShadowWobble(const double &v) {
    instance()->handle->SetFloat("WaterShadowWobble",v);
    instance()->WaterShadowWobble = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeWaterShadowWobble() {
    instance()->handle->RemoveFloat("WaterShadowWobble");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docBloom() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Bleed a blurred glow halo from bright pixels and from\n"
"light-source bodies (objects with the Render_Light property)\n"
"over their surroundings.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getBloom() {
    return instance()->Bloom.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultBloom() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setBloom(const bool &v) {
    instance()->handle->SetBool("Bloom",v);
    instance()->Bloom = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeBloom() {
    instance()->handle->RemoveBool("Bloom");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docBloomThreshold() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Scene brightness above which a pixel feeds the glow halo\n"
"(with a soft knee below it). Light-source bodies always feed\n"
"it regardless, scaled by their intensity.");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getBloomThreshold() {
    return instance()->BloomThreshold.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultBloomThreshold() {
    const static double def = 0.9;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setBloomThreshold(const double &v) {
    instance()->handle->SetFloat("BloomThreshold",v);
    instance()->BloomThreshold = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeBloomThreshold() {
    instance()->handle->RemoveFloat("BloomThreshold");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docBloomIntensity() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Brightness multiplier of the composited glow halo.");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getBloomIntensity() {
    return instance()->BloomIntensity.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultBloomIntensity() {
    const static double def = 1.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setBloomIntensity(const double &v) {
    instance()->handle->SetFloat("BloomIntensity",v);
    instance()->BloomIntensity = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeBloomIntensity() {
    instance()->handle->RemoveFloat("BloomIntensity");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docBloomRadius() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Radius scale of the glow halo. One is the default gaussian\n"
"footprint; larger blooms wider.");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getBloomRadius() {
    return instance()->BloomRadius.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultBloomRadius() {
    const static double def = 1.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setBloomRadius(const double &v) {
    instance()->handle->SetFloat("BloomRadius",v);
    instance()->BloomRadius = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeBloomRadius() {
    instance()->handle->RemoveFloat("BloomRadius");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docLight() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Light the scene with one light that can cast shadows, described by the Light settings below: the same switch as \"Shadows\" in the shading panel. Shadows, light shafts and the sun disc need it. A spot light that the document itself contains is taken instead.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getLight() {
    return instance()->Light.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultLight() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::realisticLight() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setLight(const bool &v) {
    instance()->handle->SetBool("Light",v);
    instance()->Light = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeLight() {
    instance()->handle->RemoveBool("Light");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docLightIntensity() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Brightness of the renderer's own scene light.");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getLightIntensity() {
    return instance()->LightIntensity.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultLightIntensity() {
    const static double def = 0.8;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::realisticLightIntensity() {
    const static double def = 0.9;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setLightIntensity(const double &v) {
    instance()->handle->SetFloat("LightIntensity",v);
    instance()->LightIntensity = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeLightIntensity() {
    instance()->handle->RemoveFloat("LightIntensity");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docLightDirectionX() {
    return QT_TRANSLATE_NOOP("RenderParams",
"X component of the direction the render engine's own scene light\n"
"shines along, in world coordinates. A direction of zero length\n"
"falls back to (-1, -1, -1).");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getLightDirectionX() {
    return instance()->LightDirectionX.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultLightDirectionX() {
    const static double def = -1.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::realisticLightDirectionX() {
    const static double def = -0.1162;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setLightDirectionX(const double &v) {
    instance()->handle->SetFloat("LightDirectionX",v);
    instance()->LightDirectionX = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeLightDirectionX() {
    instance()->handle->RemoveFloat("LightDirectionX");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docLightDirectionY() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Y component of the direction the render engine's own scene light\n"
"shines along, in world coordinates. A direction of zero length\n"
"falls back to (-1, -1, -1).");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getLightDirectionY() {
    return instance()->LightDirectionY.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultLightDirectionY() {
    const static double def = -1.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::realisticLightDirectionY() {
    const static double def = 0.659;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setLightDirectionY(const double &v) {
    instance()->handle->SetFloat("LightDirectionY",v);
    instance()->LightDirectionY = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeLightDirectionY() {
    instance()->handle->RemoveFloat("LightDirectionY");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docLightDirectionZ() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Z component of the direction the render engine's own scene light\n"
"shines along, in world coordinates. A direction of zero length\n"
"falls back to (-1, -1, -1).");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getLightDirectionZ() {
    return instance()->LightDirectionZ.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultLightDirectionZ() {
    const static double def = -1.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::realisticLightDirectionZ() {
    const static double def = -0.7431;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setLightDirectionZ(const double &v) {
    instance()->handle->SetFloat("LightDirectionZ",v);
    instance()->LightDirectionZ = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeLightDirectionZ() {
    instance()->handle->RemoveFloat("LightDirectionZ");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docLightColor() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Colour of the renderer's own scene light.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long RenderParams::getLightColor() {
    return instance()->LightColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & RenderParams::defaultLightColor() {
    const static unsigned long def = 0xF0FDFFFF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & RenderParams::realisticLightColor() {
    const static unsigned long def = 0xFFFFFFFF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setLightColor(const unsigned long &v) {
    instance()->handle->SetUnsigned("LightColor",v);
    instance()->LightColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeLightColor() {
    instance()->handle->RemoveUnsigned("LightColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docLightSpot() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Make the renderer's own light a spot rather than a directional\n"
"one. A spot has a position and a cone; a directional light has\n"
"only a direction.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getLightSpot() {
    return instance()->LightSpot.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultLightSpot() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setLightSpot(const bool &v) {
    instance()->handle->SetBool("LightSpot",v);
    instance()->LightSpot = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeLightSpot() {
    instance()->handle->RemoveBool("LightSpot");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docLightPositionX() {
    return QT_TRANSLATE_NOOP("RenderParams",
"X coordinate of the render engine's own scene light when it is a\n"
"spot light, in world coordinates. A directional light ignores it.");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getLightPositionX() {
    return instance()->LightPositionX.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultLightPositionX() {
    const static double def = 0.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setLightPositionX(const double &v) {
    instance()->handle->SetFloat("LightPositionX",v);
    instance()->LightPositionX = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeLightPositionX() {
    instance()->handle->RemoveFloat("LightPositionX");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docLightPositionY() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Y coordinate of the render engine's own scene light when it is a\n"
"spot light, in world coordinates. A directional light ignores it.");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getLightPositionY() {
    return instance()->LightPositionY.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultLightPositionY() {
    const static double def = 0.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setLightPositionY(const double &v) {
    instance()->handle->SetFloat("LightPositionY",v);
    instance()->LightPositionY = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeLightPositionY() {
    instance()->handle->RemoveFloat("LightPositionY");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docLightPositionZ() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Z coordinate of the render engine's own scene light when it is a\n"
"spot light, in world coordinates. A directional light ignores it.");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getLightPositionZ() {
    return instance()->LightPositionZ.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultLightPositionZ() {
    const static double def = 0.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setLightPositionZ(const double &v) {
    instance()->handle->SetFloat("LightPositionZ",v);
    instance()->LightPositionZ = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeLightPositionZ() {
    instance()->handle->RemoveFloat("LightPositionZ");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docLightCutOffAngle() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Half angle of the spot cone, in degrees.");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getLightCutOffAngle() {
    return instance()->LightCutOffAngle.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultLightCutOffAngle() {
    const static double def = 45.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setLightCutOffAngle(const double &v) {
    instance()->handle->SetFloat("LightCutOffAngle",v);
    instance()->LightCutOffAngle = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeLightCutOffAngle() {
    instance()->handle->RemoveFloat("LightCutOffAngle");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docLightDropOffRate() {
    return QT_TRANSLATE_NOOP("RenderParams",
"How sharply a spot falls off from the cone axis. Zero is even\n"
"across the cone.");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getLightDropOffRate() {
    return instance()->LightDropOffRate.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultLightDropOffRate() {
    const static double def = 0.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setLightDropOffRate(const double &v) {
    instance()->handle->SetFloat("LightDropOffRate",v);
    instance()->LightDropOffRate = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeLightDropOffRate() {
    instance()->handle->RemoveFloat("LightDropOffRate");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docSunDisc() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Show the sun as a bright disc in the sky, where the scene light comes from. Needs \"Shadows\" in the shading panel on, a light that is not a spot light, and a perspective camera.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getSunDisc() {
    return instance()->SunDisc.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultSunDisc() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setSunDisc(const bool &v) {
    instance()->handle->SetBool("SunDisc",v);
    instance()->SunDisc = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeSunDisc() {
    instance()->handle->RemoveBool("SunDisc");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docSunDiscSize() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Angular radius of the sun disc in degrees (the real sun is\n"
"about 0.27; larger reads better in a CAD scene).");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getSunDiscSize() {
    return instance()->SunDiscSize.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultSunDiscSize() {
    const static double def = 1.5;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setSunDiscSize(const double &v) {
    instance()->handle->SetFloat("SunDiscSize",v);
    instance()->SunDiscSize = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeSunDiscSize() {
    instance()->handle->RemoveFloat("SunDiscSize");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docGroundReflection() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Mirror the model in the ground below it. Works with \"Shadows\" on or off. The ground keeps its own color, size and texture, set with the shadow settings.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getGroundReflection() {
    return instance()->GroundReflection.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultGroundReflection() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setGroundReflection(const bool &v) {
    instance()->handle->SetBool("GroundReflection",v);
    instance()->GroundReflection = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeGroundReflection() {
    instance()->handle->RemoveBool("GroundReflection");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docGroundReflectionIntensity() {
    return QT_TRANSLATE_NOOP("RenderParams",
"How strong the mirrored model shows on the ground in Realistic shading, from 0 (not at all) to 1 (like the model itself).");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getGroundReflectionIntensity() {
    return instance()->GroundReflectionIntensity.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultGroundReflectionIntensity() {
    const static double def = 0.4;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setGroundReflectionIntensity(const double &v) {
    instance()->handle->SetFloat("GroundReflectionIntensity",v);
    instance()->GroundReflectionIntensity = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeGroundReflectionIntensity() {
    instance()->handle->RemoveFloat("GroundReflectionIntensity");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docGroundReflectionIntensityClassic() {
    return QT_TRANSLATE_NOOP("RenderParams",
"How strong the mirrored model shows on the ground in Classic and Matcap shading, from 0 (not at all) to 1 (like the model itself).");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getGroundReflectionIntensityClassic() {
    return instance()->GroundReflectionIntensityClassic.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultGroundReflectionIntensityClassic() {
    const static double def = 0.15;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setGroundReflectionIntensityClassic(const double &v) {
    instance()->handle->SetFloat("GroundReflectionIntensityClassic",v);
    instance()->GroundReflectionIntensityClassic = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeGroundReflectionIntensityClassic() {
    instance()->handle->RemoveFloat("GroundReflectionIntensityClassic");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docCyclesDevice() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Device the path tracer runs on: 'CPU' always works; 'CUDA', 'OPTIX' or\n"
"'HIP' when the machine has the GPU and driver. A document saved with a\n"
"device this machine lacks uses the first one available.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string RenderParams::getCyclesDevice() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->CyclesDevice;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & RenderParams::defaultCyclesDevice() {
    const static std::string def = "CPU";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setCyclesDevice(const std::string &v) {
    instance()->handle->SetASCII("CyclesDevice",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->CyclesDevice = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeCyclesDevice() {
    instance()->handle->RemoveASCII("CyclesDevice");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docCyclesSamples() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Samples per pixel the External shading model refines to\n"
"before it rests. More is cleaner and slower to settle; the view\n"
"stays interactive either way, restarting from one sample on\n"
"every camera move.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getCyclesSamples() {
    return instance()->CyclesSamples.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultCyclesSamples() {
    const static long def = 256;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setCyclesSamples(const long &v) {
    instance()->handle->SetInt("CyclesSamples",v);
    instance()->CyclesSamples = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeCyclesSamples() {
    instance()->handle->RemoveInt("CyclesSamples");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docCyclesTimeLimit() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Seconds the External shading model may refine after each\n"
"change before it rests, whatever the sample budget still says.\n"
"0 means no limit: the sample count alone decides.");
}

// Auto generated code (Tools/params_utils.py:define)
double RenderParams::getCyclesTimeLimit() {
    return instance()->CyclesTimeLimit.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & RenderParams::defaultCyclesTimeLimit() {
    const static double def = 0.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setCyclesTimeLimit(const double &v) {
    instance()->handle->SetFloat("CyclesTimeLimit",v);
    instance()->CyclesTimeLimit = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeCyclesTimeLimit() {
    instance()->handle->RemoveFloat("CyclesTimeLimit");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docCyclesDenoise() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Run OpenImageDenoise over the refining External shading\n"
"frame, trading the raw noise of the early samples for a smooth\n"
"image that sharpens as samples arrive.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getCyclesDenoise() {
    return instance()->CyclesDenoise.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultCyclesDenoise() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setCyclesDenoise(const bool &v) {
    instance()->handle->SetBool("CyclesDenoise",v);
    instance()->CyclesDenoise = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeCyclesDenoise() {
    instance()->handle->RemoveBool("CyclesDenoise");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docCyclesPixelSize() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Render the External shading model at 1/n resolution and\n"
"scale up -- Blender's preview pixel size. 2 or 4 keeps a large\n"
"view fluid on a weak device at the cost of a blockier preview.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getCyclesPixelSize() {
    return instance()->CyclesPixelSize.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultCyclesPixelSize() {
    const static long def = 1;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setCyclesPixelSize(const long &v) {
    instance()->handle->SetInt("CyclesPixelSize",v);
    instance()->CyclesPixelSize = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeCyclesPixelSize() {
    instance()->handle->RemoveInt("CyclesPixelSize");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docCyclesMaxStreams() {
    return QT_TRANSLATE_NOOP("RenderParams",
"How many path-traced views this process serves to browser viewers at\n"
"once. A request past the limit is refused and that viewer stays on its\n"
"raster view. 0 or less means no limit. Desktop views are not counted.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getCyclesMaxStreams() {
    return instance()->CyclesMaxStreams.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultCyclesMaxStreams() {
    const static long def = 4;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setCyclesMaxStreams(const long &v) {
    instance()->handle->SetInt("CyclesMaxStreams",v);
    instance()->CyclesMaxStreams = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeCyclesMaxStreams() {
    instance()->handle->RemoveInt("CyclesMaxStreams");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docDebugViewMode() {
    return QT_TRANSLATE_NOOP("RenderParams",
"For diagnosing the render engine: shows an intermediate picture instead of the scene. Leave it at 0 (Off). 1 depth, 2 normals, 3 ambient occlusion, 4 shadow, 5 shadow map coverage, 6 overdraw, 7 shadow precision, 8 texture coordinates, 9 reflection target, 10 particle impact map.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getDebugViewMode() {
    return instance()->DebugViewMode.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultDebugViewMode() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setDebugViewMode(const long &v) {
    instance()->handle->SetInt("DebugViewMode",v);
    instance()->DebugViewMode = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeDebugViewMode() {
    instance()->handle->RemoveInt("DebugViewMode");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docDebugFreezeFrame() {
    return QT_TRANSLATE_NOOP("RenderParams",
"For testing the render engine: stops everything that changes from frame to frame. Leave it off. On, water waves, fire and other animated effects stand still and smoothing over several frames is off, so the same scene and camera always give the same picture.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getDebugFreezeFrame() {
    return instance()->DebugFreezeFrame.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultDebugFreezeFrame() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setDebugFreezeFrame(const bool &v) {
    instance()->handle->SetBool("DebugFreezeFrame",v);
    instance()->DebugFreezeFrame = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeDebugFreezeFrame() {
    instance()->handle->RemoveBool("DebugFreezeFrame");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docDebugLabel() {
    return QT_TRANSLATE_NOOP("RenderParams",
"For diagnosing the render engine: writes the debug settings in a corner of the 3D view. Leave it off. The label names the debug view mode, whether frames are frozen, and the values of any view properties named RenderDebug_..., so a screenshot records its own settings.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getDebugLabel() {
    return instance()->DebugLabel.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultDebugLabel() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setDebugLabel(const bool &v) {
    instance()->handle->SetBool("DebugLabel",v);
    instance()->DebugLabel = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeDebugLabel() {
    instance()->handle->RemoveBool("DebugLabel");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docDebugTiming() {
    return QT_TRANSLATE_NOOP("RenderParams",
"For diagnosing render speed: logs once a second where the time of a frame goes. Leave it off. On, the report view gets the time of each rendering stage and what a frame costs the processor against the graphics card.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getDebugTiming() {
    return instance()->DebugTiming.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultDebugTiming() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setDebugTiming(const bool &v) {
    instance()->handle->SetBool("DebugTiming",v);
    instance()->DebugTiming = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeDebugTiming() {
    instance()->handle->RemoveBool("DebugTiming");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docDebugDelta() {
    return QT_TRANSLATE_NOOP("RenderParams",
"For diagnosing render speed: logs how much of the scene each change makes it rebuild. Leave it off. On, the report view gets one line a second counting the parts of the scene reused, added, dropped or rebuilt, showing how much of the rebuilding could have been avoided.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getDebugDelta() {
    return instance()->DebugDelta.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultDebugDelta() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setDebugDelta(const bool &v) {
    instance()->handle->SetBool("DebugDelta",v);
    instance()->DebugDelta = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeDebugDelta() {
    instance()->handle->RemoveBool("DebugDelta");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docDebugCoverage() {
    return QT_TRANSLATE_NOOP("RenderParams",
"For diagnosing render speed: logs how much of the screen each drawn object covers. Leave it off. On, the report view gets a count of objects by their size in pixels, showing how much of a model is drawn only a few pixels large.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getDebugCoverage() {
    return instance()->DebugCoverage.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultDebugCoverage() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setDebugCoverage(const bool &v) {
    instance()->handle->SetBool("DebugCoverage",v);
    instance()->DebugCoverage = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeDebugCoverage() {
    instance()->handle->RemoveBool("DebugCoverage");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docDebugProxyCut() {
    return QT_TRANSLATE_NOOP("RenderParams",
"For diagnosing render speed: estimates the draw calls saved by simplifying distant parts. Leave it off. On, the report view gets, once a second, how many draw calls simple stand-ins for far-away parts would save in the current view; none is built.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getDebugProxyCut() {
    return instance()->DebugProxyCut.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultDebugProxyCut() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setDebugProxyCut(const bool &v) {
    instance()->handle->SetBool("DebugProxyCut",v);
    instance()->DebugProxyCut = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeDebugProxyCut() {
    instance()->handle->RemoveBool("DebugProxyCut");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docDebugOcclusion() {
    return QT_TRANSLATE_NOOP("RenderParams",
"For diagnosing render speed: measures how much of each frame is drawn but hidden. Leave it off. On, the report view gets the share of what is drawn that ends up behind something else; a large model takes several frames per report.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getDebugOcclusion() {
    return instance()->DebugOcclusion.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultDebugOcclusion() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setDebugOcclusion(const bool &v) {
    instance()->handle->SetBool("DebugOcclusion",v);
    instance()->DebugOcclusion = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeDebugOcclusion() {
    instance()->handle->RemoveBool("DebugOcclusion");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docDebugProxyGen() {
    return QT_TRANSLATE_NOOP("RenderParams",
"For diagnosing render speed: builds simple stand-ins for a sample of distant parts. Leave it off. On, the report view gets their triangle count and how far they stray from the real shape, at most every five seconds. Slow: it builds meshes.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getDebugProxyGen() {
    return instance()->DebugProxyGen.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultDebugProxyGen() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setDebugProxyGen(const bool &v) {
    instance()->handle->SetBool("DebugProxyGen",v);
    instance()->DebugProxyGen = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeDebugProxyGen() {
    instance()->handle->RemoveBool("DebugProxyGen");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docDebugCullAudit() {
    return QT_TRANSLATE_NOOP("RenderParams",
"For diagnosing occlusion culling: finds objects it hid by mistake. Leave it off. On, every object is drawn once more in a colour of its own and the picture read back once a second; objects culled though visible are logged in the report view. Not available in a web browser.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getDebugCullAudit() {
    return instance()->DebugCullAudit.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultDebugCullAudit() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setDebugCullAudit(const bool &v) {
    instance()->handle->SetBool("DebugCullAudit",v);
    instance()->DebugCullAudit = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeDebugCullAudit() {
    instance()->handle->RemoveBool("DebugCullAudit");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docDebugCullBounds() {
    return QT_TRANSLATE_NOOP("RenderParams",
"For diagnosing occlusion culling: measures whether tighter object bounds would hide more. Leave it off. Needs the 'Occlusion culling', 'Occlusion on the CPU' and 'Diagnostic: occlusion cull audit' settings on. It logs its findings and changes nothing on screen, but is far too slow to leave on.");
}

// Auto generated code (Tools/params_utils.py:define)
bool RenderParams::getDebugCullBounds() {
    return instance()->DebugCullBounds.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & RenderParams::defaultDebugCullBounds() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setDebugCullBounds(const bool &v) {
    instance()->handle->SetBool("DebugCullBounds",v);
    instance()->DebugCullBounds = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeDebugCullBounds() {
    instance()->handle->RemoveBool("DebugCullBounds");
}

// Auto generated code (Tools/params_utils.py:define)
const char *RenderParams::docSync() {
    return QT_TRANSLATE_NOOP("RenderParams",
"Specifies how a change on this page is applied to the views already open.\n"
"A new document always starts from these settings.");
}

// Auto generated code (Tools/params_utils.py:define)
long RenderParams::getSync() {
    return instance()->Sync.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & RenderParams::defaultSync() {
    const static long def = 2;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::setSync(const long &v) {
    instance()->handle->SetInt("Sync",v);
    instance()->Sync = v;
}

// Auto generated code (Tools/params_utils.py:define)
void RenderParams::removeSync() {
    instance()->handle->RemoveInt("Sync");
}
//[[[end]]]

namespace {

template<class FuncT>
void foreach3DViewer(FuncT func) {
    if (!Gui::Application::Instance)
        return;
    for (auto doc : App::GetApplication().getDocuments()) {
        if (auto gdoc = Gui::Application::Instance->getDocument(doc)) {
            gdoc->foreachView<Gui::View3DInventor>([&func](Gui::View3DInventor *view) {
                if (auto viewer = view->getViewer())
                    func(viewer);
            });
        }
    }
}

} // anonymous namespace

void RenderParams::onRenderParamChanged(const char *sReason)
{
    // The Render page's Synchronize: a setting changed there goes to the
    // open views it names, before what follows applies the parameter itself.
    Dialog::DlgSettingsRender::onParamChanged(sReason);
    if (boost::equals(sReason, "Type")) {
        // The type alone says whether the engine draws, and with it
        // which render cache mode the program goes by (renderCache()):
        // from "Legacy" with another mode stored to the engine, or back,
        // the mode in force changes though its setting did not. Those
        // who follow the mode are told as if it had; they ask
        // renderCache() for it.
        App::GetApplication().GetParameterGroupByPath(
                "User parameter:BaseApp/Preferences/View")->Notify("RenderCache");
        // Then the backend on every 3D view: what the type means, not
        // what it reads.
        const std::string type = renderCache() == 3 ? engineType() : std::string();
        foreach3DViewer([&type](Gui::View3DInventorViewer *viewer) {
            viewer->setRendererType(type);
        });
        return;
    }
    if (boost::equals(sReason, "BackgroundReleaseDelay")) {
        // Not a per-frame feed like the rest: it times a view that has
        // stopped drawing, so the views already in the background are
        // waiting on the old value and have to be re-armed here.
        foreach3DViewer([](Gui::View3DInventorViewer *viewer) {
            viewer->armBackgroundRelease();
        });
        return;
    }
    if (boost::equals(sReason, "LevelThreads")) {
        // The renderer layer cannot read Gui parameters — push the cap
        // down (applies to level workers not yet spawned).
        Render::SceneStreamServer::setLevelThreadCap(int(getLevelThreads()));
        return;
    }
    // Every other parameter is re-fed to the backend each frame; a redraw
    // is enough to make the change visible immediately.
    foreach3DViewer([](Gui::View3DInventorViewer *viewer) {
        viewer->getSoRenderManager()->scheduleRedraw();
    });
}

bool RenderParams::usesEngine()
{
    return getType() != legacyType();
}

std::string RenderParams::engineType()
{
    const std::string &type = getType();
    if (type == legacyType())
        return std::string();
    const bool named = !type.empty() && type != "Default";
    if (named) {
        for (const auto &t : backendTypes()) {
            if (t == type) {
                Render::RendererFactory::setDefaultChoice(std::string());
                return type;
            }
        }
    }
    const std::string preferred = preferredType();
    // A name of another build's, or another system's: said once, as every
    // view asks here
    static std::string said;
    if (named && said != type) {
        said = type;
        Base::Console().Warning("The renderer type '%s' of the settings is not available here; "
                                "the default is used, %s\n",
                                type.c_str(),
                                preferred == "Default" ? "without the render engine"
                                                       : preferred.c_str());
    }
    if (preferred == "Default") {
        Render::RendererFactory::setDefaultChoice(std::string());
        return std::string();
    }
    // Said to the backend, which may trade a backend chosen this way for
    // one that runs better here (RendererFactory::setDefaultChoice).
    Render::RendererFactory::setDefaultChoice(preferred);
    return preferred;
}

int RenderParams::renderCache()
{
    // Render cache 3 is what feeds the render engine, so with the engine
    // it is the path whether or not a backend comes up: with one, the
    // backend draws; without one, the cache's own GL renderer does, and
    // a failure at any stage falls back to that by itself (a backend
    // that cannot be created, a shader pack that will not load, and a
    // frame that returns false all leave canSkipInternal() false).
    const std::string type = App::GetApplication().GetParameterGroupByPath(
            "User parameter:BaseApp/Preferences/View/Render")
                ->GetASCII("Type", defaultType().c_str());
    if (type != legacyType())
        return 3;
    return int(App::GetApplication().GetParameterGroupByPath(
            "User parameter:BaseApp/Preferences/View")
                ->GetInt("RenderCache", ViewParams::defaultRenderCache()));
}

std::vector<std::string> RenderParams::backendTypes()
{
    std::vector<std::string> types = Render::RendererFactory::types();
#ifdef FC_OS_MACOSX
    // The engine cannot run on the OpenGL of macOS: Apple stops at 2.1 for
    // the profile the views need. Picked, it only turned the engine off, so
    // it is not offered beside Metal (register 951).
    if (std::find(types.begin(), types.end(), "bgfx - Metal") != types.end())
        types.erase(std::remove(types.begin(), types.end(), "bgfx - OpenGL"), types.end());
#endif
    return types;
}

std::string RenderParams::preferredType()
{
    // The backend: the engine's own where this build has it, and
    // whatever else registered if not. Resolved against what is
    // actually registered rather than named by a literal, so a build
    // without the engine says "Default" instead of asking for a type
    // nobody can create, and a stored name from another build cannot
    // survive into this one.
    //
    // Among the engine's own backends the list below decides, most
    // preferred first. It has to be said here because the registered
    // names arrive alphabetically -- RendererFactory::types() walks a
    // std::map -- and an alphabetical accident is not a choice.
    //
    // Windows leads with Direct3D 11, and on measurement rather than
    // taste: docs/RenderEngine.md 7.10 ("The composite priced") prices
    // the readback composite at +2.17 ms a frame on it against +7.09 on
    // Direct3D 12 and +7.61 on Vulkan, which puts it 8% ahead of both
    // while submission itself is a three-way tie -- and all three spend
    // about an eighth of what OpenGL spends to issue the same draws.
    //
    // macOS leads with Metal because nothing else can run this renderer
    // there at all (Apple caps the compatibility profile Coin needs at
    // GL 2.1).
    //
    // Linux leads with Vulkan since 2026-12-19, on measurement: with its
    // frame shared with the view's GL rather than copied
    // (docs/DeviceAdoption.md section 16) it matches OpenGL on a heavy
    // model and beats it by about 10% on a mid-size one, waiting for
    // nothing. Without the sharing it does not -- the copy costs a frame
    // wait or two frames of latency -- so a Vulkan chosen HERE, rather
    // than by name, is traded for OpenGL at startup wherever the sharing
    // does not work (BGFXRendererLibP::prepare). Elsewhere OpenGL leads.
    // See BGFXRendererLibP's constructor, which is where each backend's
    // availability is decided.
    //
    // A name that did not register is skipped, so this is a preference
    // and not a requirement: a benchmark leg that registers one backend
    // and names it through this group's Type key still gets it.
    static const char *const order[] = {
#if defined(FC_OS_WIN32)
        "bgfx - Direct3D11",
        "bgfx - Direct3D12",
        "bgfx - Vulkan",
        "bgfx - OpenGL",
#elif defined(FC_OS_MACOSX)
        "bgfx - Metal",
        "bgfx - OpenGL",
#elif defined(FC_OS_LINUX)
        "bgfx - Vulkan",
        "bgfx - OpenGL",
#else
        "bgfx - OpenGL",
        "bgfx - Vulkan",
#endif
    };
    const std::vector<std::string> types = Render::RendererFactory::types();
    for (const char *name : order) {
        for (const auto &t : types) {
            if (t == name)
                return t;
        }
    }
    // Anything the list does not name -- a backend added to the engine
    // and not to it, or another engine's type entirely.
    std::string type;
    for (const auto &t : types) {
        if (boost::starts_with(t, "bgfx")) {
            return t;
        }
        if (type.empty())
            type = t;
    }
    if (type.empty())
        type = "Default";
    return type;
}

void RenderParams::migrate()
{
    // One-time migration of the pre-split RendererType key: it lived in
    // the parent Preferences/View group (saved by the 3D view preference
    // page) before this child group existed. The other render engine
    // parameters never shipped outside this group, so only this one key
    // needs to move. It is copied to its new name and removed from the
    // old group, so the migration never repeats (and never overrides
    // later changes made here).
    auto hView = App::GetApplication().GetParameterGroupByPath(
            "User parameter:BaseApp/Preferences/View");
    for (const auto &v : hView->GetASCIIMap()) {
        if (v.first == "RendererType") {
            getHandle()->SetASCII("Type", v.second);
            hView->RemoveASCII("RendererType");
            break;
        }
    }
}
