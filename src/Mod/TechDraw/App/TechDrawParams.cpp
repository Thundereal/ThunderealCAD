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

/*[[[cog
import TechDrawParams
TechDrawParams.define()
]]]*/

// Auto generated code (Tools/params_utils.py:define)
#include <atomic>
#include <mutex>
#include <shared_mutex>
#include <unordered_map>
#include <App/Application.h>
#include <App/DynamicProperty.h>
#include <App/ParamRegistry.h>
#include <Base/ParameterSessionOnly.h>
#include "TechDrawParams.h"
using namespace TechDraw;

// Auto generated code (Tools/params_utils.py:define)
namespace {
class TechDrawParamsP: public ParameterGrp::ObserverType {
public:
    ParameterGrp::handle handle;
    std::unordered_map<const char *,void(*)(TechDrawParamsP*),App::CStringHasher,App::CStringHasher> funcs;
    std::vector<ParameterGrp::handle> subHandles;
    std::atomic<bool> AllowPageOverride;
    std::atomic<bool> AutoDist;
    std::atomic<double> DefaultScale;
    std::atomic<long> DefaultScaleType;
    std::atomic<double> DefaultViewScale;
    std::atomic<bool> DrawFaceEdges;
    std::atomic<double> EdgePickRadius;
    std::atomic<bool> FixColorAlphaOnLoad;
    std::atomic<double> FocusDistance;
    std::atomic<bool> GlobalUpdateDrawings;
    std::atomic<bool> HandleFaces;
    std::atomic<bool> HidePageScrollBars;
    std::atomic<long> KbPan;
    std::atomic<long> KbScroll;
    std::atomic<bool> KeepPagesUpToDate;
    std::atomic<double> MarkPickRadius;
    std::atomic<bool> PageActivatesWorkbench;
    std::atomic<bool> PickByKind;
    std::atomic<bool> NewFaceFinder;
    std::atomic<bool> PageRendererVg;
    std::atomic<bool> PageRendererVgComposite;
    std::atomic<bool> PageRendererVgVerify;
    std::atomic<bool> PageRendererVgRoundLineWidth;
    std::atomic<long> ProjectionAngle;
    std::atomic<bool> restoreCosmetic;
    std::atomic<long> ScrubCount;
    std::atomic<bool> SectionFuseFirst;
    std::atomic<bool> SectionUsePreviousCut;
    std::atomic<bool> ShadedUnderlayBackend;
    std::atomic<long> ShadedUnderlayMaxFaces;
    std::atomic<bool> ShowDetailHighlight;
    std::atomic<bool> ShowDetailMatting;
    std::atomic<bool> ShowSectionEdges;
    std::atomic<bool> StoreProjectedGeometry;
    std::atomic<double> SnapLimitFactor;
    std::atomic<bool> SnapViews;
    std::atomic<double> TemplateDotSize;
    std::atomic<double> VertexScale;
    std::atomic<double> gridSpacing;
    std::atomic<bool> multiSelection;
    std::atomic<bool> showGrid;
    std::atomic<long> BalloonArrow;
    std::atomic<long> BalloonShape;
    std::atomic<double> CenterMarkScale;
    std::atomic<double> CosmoCLExtend;
    std::atomic<long> CutSurfaceDisplay;
    std::atomic<long> MattingStyle;
    std::atomic<long> MaxSVGTile;
    std::atomic<bool> PrintCenterMarks;
    std::atomic<bool> PyramidOrtho;
    std::atomic<bool> SectionLineMarks;
    std::atomic<bool> ShowCenterMarks;
    std::atomic<double> SvgOverlapFactor;
    std::atomic<double> SymbolFactor;
    std::atomic<long> AltDecimals;
    std::atomic<long> ArrowStyle;
    std::atomic<bool> AutoCorrectRefs;
    std::atomic<double> BalloonKink;
    std::atomic<double> GapASME;
    std::atomic<double> GapISO;
    std::atomic<bool> ShowUnits;
    std::atomic<bool> SnapDimensions;
    std::atomic<double> SnapDimensionsChainFactor;
    std::atomic<double> SnapDimensionsTextFactor;
    std::atomic<double> SymbolSize;
    std::atomic<double> TileTextAdjust;
    std::atomic<double> TolSizeAdjust;
    std::atomic<bool> UseGlobalDecimals;
    std::string formatSpec;
    std::atomic<bool> SingleDimensioningTool;
    std::atomic<bool> SeparatedDimensioningTools;
    std::atomic<bool> DimensioningDiameter;
    std::atomic<bool> DimensioningRadius;
    std::atomic<bool> ContinuousCreationMode;
    std::atomic<bool> HardHid;
    std::atomic<bool> IsoHid;
    std::atomic<bool> IsoViz;
    std::atomic<bool> SeamHid;
    std::atomic<bool> SeamViz;
    std::atomic<bool> SmoothHid;
    std::atomic<bool> SmoothViz;
    std::atomic<double> GeomWeight;
    std::atomic<long> MaxSeg;
    std::string NamePattern;
    std::atomic<bool> ClearFace;
    std::atomic<bool> LightOnDark;
    std::atomic<bool> Monochrome;
    std::string LabelFont;
    std::atomic<double> LabelSize;
    std::atomic<bool> AutoHorizontal;
    std::atomic<double> Resolution;
    std::atomic<double> TrackerWeight;
    std::atomic<bool> allowCrazyEdge;
    std::atomic<bool> debugDetail;
    std::atomic<bool> debugSection;
    std::atomic<unsigned long> PreSelectColor;
    std::atomic<unsigned long> SelectColor;
    std::atomic<unsigned long> Background;
    std::atomic<bool> BackgroundAs3DView;
    std::atomic<unsigned long> CutSurfaceColor;
    std::atomic<unsigned long> FaceColor;
    std::atomic<unsigned long> GeomHatch;
    std::atomic<unsigned long> Hatch;
    std::atomic<unsigned long> DimensionErrorColor;
    std::atomic<unsigned long> HiddenColor;
    std::atomic<unsigned long> LightTextColor;
    std::atomic<unsigned long> NormalColor;
    std::atomic<unsigned long> PageColor;
    std::atomic<unsigned long> TemplateUnderlineColor;
    std::atomic<unsigned long> gridColor;
    std::atomic<unsigned long> BreaklineColor;
    std::atomic<unsigned long> CenterColor;
    std::atomic<unsigned long> HighlightColor;
    std::atomic<unsigned long> SectionColor;
    std::atomic<unsigned long> VertexColor;
    std::atomic<unsigned long> DimensionColor;
    std::atomic<unsigned long> LeaderLineColor;
    std::atomic<unsigned long> TrackerColor;
    std::atomic<long> LineGroup;
    std::atomic<long> LineStyleCenter;
    std::atomic<long> LineStyleHidden;
    std::atomic<long> LineStyleBreak;
    std::atomic<long> BreakType;
    std::atomic<long> LineStyleSection;
    std::atomic<long> HighlightStyle;
    std::atomic<long> CenterLine;
    std::atomic<long> CenterLineStyle;
    std::atomic<long> HiddenLine;
    std::atomic<long> EdgeCapStyle;
    std::atomic<long> LineStandard;
    std::atomic<long> SectionLineStandard;
    std::atomic<long> IsoCount;
    std::atomic<bool> CoarseView;
    std::atomic<double> LineSpacingFactorISO;
    std::atomic<long> SectionUpdateDelay;
    std::atomic<double> ArrowSize;
    std::atomic<double> FontSize;
    std::string DiameterSymbol;
    std::atomic<long> StandardAndStyle;
    std::string TemplateFile;
    std::string TemplateDir;
    std::string LineGroupFile;
    std::string FileHatch;
    std::string WeldingDir;
    std::string LineDefLocation;
    std::string LineElementLocation;
    std::string FilePattern;
    std::atomic<unsigned long> TileColor;
    std::atomic<bool> SectionLiveUpdate;
    mutable std::shared_mutex valueLock;

    // Auto generated code (Tools/params_utils.py:define)
    TechDrawParamsP() {
        handle = App::GetApplication().GetParameterGroupByPath("User parameter:BaseApp/Preferences/Mod/TechDraw");
        handle->Attach(this);

        subHandles.resize(14);
        subHandles[0] = handle->GetGroup("General");
        subHandles[0]->Attach(this);
        subHandles[1] = handle->GetGroup("Decorations");
        subHandles[1]->Attach(this);
        subHandles[2] = handle->GetGroup("Dimensions");
        subHandles[2]->Attach(this);
        subHandles[3] = handle->GetGroup("dimensioning");
        subHandles[3]->Attach(this);
        subHandles[4] = handle->GetGroup("HLR");
        subHandles[4]->Attach(this);
        subHandles[5] = handle->GetGroup("PAT");
        subHandles[5]->Attach(this);
        subHandles[6] = handle->GetGroup("Colors");
        subHandles[6]->Attach(this);
        subHandles[7] = handle->GetGroup("Labels");
        subHandles[7]->Attach(this);
        subHandles[8] = handle->GetGroup("LeaderLine");
        subHandles[8]->Attach(this);
        subHandles[9] = handle->GetGroup("Rez");
        subHandles[9]->Attach(this);
        subHandles[10] = handle->GetGroup("Tracker");
        subHandles[10]->Attach(this);
        subHandles[11] = handle->GetGroup("debug");
        subHandles[11]->Attach(this);
        subHandles[12] = handle->GetGroup("Standards");
        subHandles[12]->Attach(this);
        subHandles[13] = handle->GetGroup("Files");
        subHandles[13]->Attach(this);
        AllowPageOverride = this->subHandles[0]->GetBool("AllowPageOverride", true);
        funcs["AllowPageOverride"] = &TechDrawParamsP::updateAllowPageOverride;
        AutoDist = this->subHandles[0]->GetBool("AutoDist", true);
        funcs["AutoDist"] = &TechDrawParamsP::updateAutoDist;
        DefaultScale = this->subHandles[0]->GetFloat("DefaultScale", 1.0);
        funcs["DefaultScale"] = &TechDrawParamsP::updateDefaultScale;
        DefaultScaleType = this->subHandles[0]->GetInt("DefaultScaleType", 0);
        funcs["DefaultScaleType"] = &TechDrawParamsP::updateDefaultScaleType;
        DefaultViewScale = this->subHandles[0]->GetFloat("DefaultViewScale", 1.0);
        funcs["DefaultViewScale"] = &TechDrawParamsP::updateDefaultViewScale;
        DrawFaceEdges = this->subHandles[0]->GetBool("DrawFaceEdges", false);
        funcs["DrawFaceEdges"] = &TechDrawParamsP::updateDrawFaceEdges;
        EdgePickRadius = this->subHandles[0]->GetFloat("EdgePickRadius", 5.0);
        funcs["EdgePickRadius"] = &TechDrawParamsP::updateEdgePickRadius;
        FixColorAlphaOnLoad = this->subHandles[0]->GetBool("FixColorAlphaOnLoad", true);
        funcs["FixColorAlphaOnLoad"] = &TechDrawParamsP::updateFixColorAlphaOnLoad;
        FocusDistance = this->subHandles[0]->GetFloat("FocusDistance", 100.0);
        funcs["FocusDistance"] = &TechDrawParamsP::updateFocusDistance;
        GlobalUpdateDrawings = this->subHandles[0]->GetBool("GlobalUpdateDrawings", true);
        funcs["GlobalUpdateDrawings"] = &TechDrawParamsP::updateGlobalUpdateDrawings;
        HandleFaces = this->subHandles[0]->GetBool("HandleFaces", true);
        funcs["HandleFaces"] = &TechDrawParamsP::updateHandleFaces;
        HidePageScrollBars = this->subHandles[0]->GetBool("HidePageScrollBars", false);
        funcs["HidePageScrollBars"] = &TechDrawParamsP::updateHidePageScrollBars;
        KbPan = this->subHandles[0]->GetInt("KbPan", 1);
        funcs["KbPan"] = &TechDrawParamsP::updateKbPan;
        KbScroll = this->subHandles[0]->GetInt("KbScroll", 1);
        funcs["KbScroll"] = &TechDrawParamsP::updateKbScroll;
        KeepPagesUpToDate = this->subHandles[0]->GetBool("KeepPagesUpToDate", true);
        funcs["KeepPagesUpToDate"] = &TechDrawParamsP::updateKeepPagesUpToDate;
        MarkPickRadius = this->subHandles[0]->GetFloat("MarkPickRadius", 5.0);
        funcs["MarkPickRadius"] = &TechDrawParamsP::updateMarkPickRadius;
        PageActivatesWorkbench = this->subHandles[0]->GetBool("PageActivatesWorkbench", true);
        funcs["PageActivatesWorkbench"] = &TechDrawParamsP::updatePageActivatesWorkbench;
        PickByKind = this->subHandles[0]->GetBool("PickByKind", true);
        funcs["PickByKind"] = &TechDrawParamsP::updatePickByKind;
        NewFaceFinder = this->subHandles[0]->GetBool("NewFaceFinder", false);
        funcs["NewFaceFinder"] = &TechDrawParamsP::updateNewFaceFinder;
        PageRendererVg = this->subHandles[0]->GetBool("PageRendererVg", false);
        funcs["PageRendererVg"] = &TechDrawParamsP::updatePageRendererVg;
        PageRendererVgComposite = this->subHandles[0]->GetBool("PageRendererVgComposite", true);
        funcs["PageRendererVgComposite"] = &TechDrawParamsP::updatePageRendererVgComposite;
        PageRendererVgVerify = this->subHandles[0]->GetBool("PageRendererVgVerify", false);
        funcs["PageRendererVgVerify"] = &TechDrawParamsP::updatePageRendererVgVerify;
        PageRendererVgRoundLineWidth = this->subHandles[0]->GetBool("PageRendererVgRoundLineWidth", false);
        funcs["PageRendererVgRoundLineWidth"] = &TechDrawParamsP::updatePageRendererVgRoundLineWidth;
        ProjectionAngle = this->subHandles[0]->GetInt("ProjectionAngle", 0);
        funcs["ProjectionAngle"] = &TechDrawParamsP::updateProjectionAngle;
        restoreCosmetic = this->subHandles[0]->GetBool("restoreCosmetic", true);
        funcs["restoreCosmetic"] = &TechDrawParamsP::updaterestoreCosmetic;
        ScrubCount = this->subHandles[0]->GetInt("ScrubCount", 0);
        funcs["ScrubCount"] = &TechDrawParamsP::updateScrubCount;
        SectionFuseFirst = this->subHandles[0]->GetBool("SectionFuseFirst", false);
        funcs["SectionFuseFirst"] = &TechDrawParamsP::updateSectionFuseFirst;
        SectionUsePreviousCut = this->subHandles[0]->GetBool("SectionUsePreviousCut", false);
        funcs["SectionUsePreviousCut"] = &TechDrawParamsP::updateSectionUsePreviousCut;
        ShadedUnderlayBackend = this->subHandles[0]->GetBool("ShadedUnderlayBackend", true);
        funcs["ShadedUnderlayBackend"] = &TechDrawParamsP::updateShadedUnderlayBackend;
        ShadedUnderlayMaxFaces = this->subHandles[0]->GetInt("ShadedUnderlayMaxFaces", 5000);
        funcs["ShadedUnderlayMaxFaces"] = &TechDrawParamsP::updateShadedUnderlayMaxFaces;
        ShowDetailHighlight = this->subHandles[0]->GetBool("ShowDetailHighlight", true);
        funcs["ShowDetailHighlight"] = &TechDrawParamsP::updateShowDetailHighlight;
        ShowDetailMatting = this->subHandles[0]->GetBool("ShowDetailMatting", true);
        funcs["ShowDetailMatting"] = &TechDrawParamsP::updateShowDetailMatting;
        ShowSectionEdges = this->subHandles[0]->GetBool("ShowSectionEdges", true);
        funcs["ShowSectionEdges"] = &TechDrawParamsP::updateShowSectionEdges;
        StoreProjectedGeometry = this->subHandles[0]->GetBool("StoreProjectedGeometry", true);
        funcs["StoreProjectedGeometry"] = &TechDrawParamsP::updateStoreProjectedGeometry;
        SnapLimitFactor = this->subHandles[0]->GetFloat("SnapLimitFactor", 0.05);
        funcs["SnapLimitFactor"] = &TechDrawParamsP::updateSnapLimitFactor;
        SnapViews = this->subHandles[0]->GetBool("SnapViews", true);
        funcs["SnapViews"] = &TechDrawParamsP::updateSnapViews;
        TemplateDotSize = this->subHandles[0]->GetFloat("TemplateDotSize", 5.0);
        funcs["TemplateDotSize"] = &TechDrawParamsP::updateTemplateDotSize;
        VertexScale = this->subHandles[0]->GetFloat("VertexScale", 3.0);
        funcs["VertexScale"] = &TechDrawParamsP::updateVertexScale;
        gridSpacing = this->subHandles[0]->GetFloat("gridSpacing", 10.0);
        funcs["gridSpacing"] = &TechDrawParamsP::updategridSpacing;
        multiSelection = this->subHandles[0]->GetBool("multiSelection", false);
        funcs["multiSelection"] = &TechDrawParamsP::updatemultiSelection;
        showGrid = this->subHandles[0]->GetBool("showGrid", false);
        funcs["showGrid"] = &TechDrawParamsP::updateshowGrid;
        BalloonArrow = this->subHandles[1]->GetInt("BalloonArrow", 0);
        funcs["BalloonArrow"] = &TechDrawParamsP::updateBalloonArrow;
        BalloonShape = this->subHandles[1]->GetInt("BalloonShape", 0);
        funcs["BalloonShape"] = &TechDrawParamsP::updateBalloonShape;
        CenterMarkScale = this->subHandles[1]->GetFloat("CenterMarkScale", 0.5);
        funcs["CenterMarkScale"] = &TechDrawParamsP::updateCenterMarkScale;
        CosmoCLExtend = this->subHandles[1]->GetFloat("CosmoCLExtend", 3.0);
        funcs["CosmoCLExtend"] = &TechDrawParamsP::updateCosmoCLExtend;
        CutSurfaceDisplay = this->subHandles[1]->GetInt("CutSurfaceDisplay", 2);
        funcs["CutSurfaceDisplay"] = &TechDrawParamsP::updateCutSurfaceDisplay;
        MattingStyle = this->subHandles[1]->GetInt("MattingStyle", 0);
        funcs["MattingStyle"] = &TechDrawParamsP::updateMattingStyle;
        MaxSVGTile = this->subHandles[1]->GetInt("MaxSVGTile", 10000);
        funcs["MaxSVGTile"] = &TechDrawParamsP::updateMaxSVGTile;
        PrintCenterMarks = this->subHandles[1]->GetBool("PrintCenterMarks", false);
        funcs["PrintCenterMarks"] = &TechDrawParamsP::updatePrintCenterMarks;
        PyramidOrtho = this->subHandles[1]->GetBool("PyramidOrtho", true);
        funcs["PyramidOrtho"] = &TechDrawParamsP::updatePyramidOrtho;
        SectionLineMarks = this->subHandles[1]->GetBool("SectionLineMarks", true);
        funcs["SectionLineMarks"] = &TechDrawParamsP::updateSectionLineMarks;
        ShowCenterMarks = this->subHandles[1]->GetBool("ShowCenterMarks", false);
        funcs["ShowCenterMarks"] = &TechDrawParamsP::updateShowCenterMarks;
        SvgOverlapFactor = this->subHandles[1]->GetFloat("SvgOverlapFactor", 1.25);
        funcs["SvgOverlapFactor"] = &TechDrawParamsP::updateSvgOverlapFactor;
        SymbolFactor = this->subHandles[1]->GetFloat("SymbolFactor", 1.25);
        funcs["SymbolFactor"] = &TechDrawParamsP::updateSymbolFactor;
        AltDecimals = this->subHandles[2]->GetInt("AltDecimals", 2);
        funcs["AltDecimals"] = &TechDrawParamsP::updateAltDecimals;
        ArrowStyle = this->subHandles[2]->GetInt("ArrowStyle", 0);
        funcs["ArrowStyle"] = &TechDrawParamsP::updateArrowStyle;
        AutoCorrectRefs = this->subHandles[2]->GetBool("AutoCorrectRefs", true);
        funcs["AutoCorrectRefs"] = &TechDrawParamsP::updateAutoCorrectRefs;
        BalloonKink = this->subHandles[2]->GetFloat("BalloonKink", 5.0);
        funcs["BalloonKink"] = &TechDrawParamsP::updateBalloonKink;
        GapASME = this->subHandles[2]->GetFloat("GapASME", 0.0);
        funcs["GapASME"] = &TechDrawParamsP::updateGapASME;
        GapISO = this->subHandles[2]->GetFloat("GapISO", 0.0);
        funcs["GapISO"] = &TechDrawParamsP::updateGapISO;
        ShowUnits = this->subHandles[2]->GetBool("ShowUnits", false);
        funcs["ShowUnits"] = &TechDrawParamsP::updateShowUnits;
        SnapDimensions = this->subHandles[2]->GetBool("SnapDimensions", true);
        funcs["SnapDimensions"] = &TechDrawParamsP::updateSnapDimensions;
        SnapDimensionsChainFactor = this->subHandles[2]->GetFloat("SnapDimensionsChainFactor", 0.2);
        funcs["SnapDimensionsChainFactor"] = &TechDrawParamsP::updateSnapDimensionsChainFactor;
        SnapDimensionsTextFactor = this->subHandles[2]->GetFloat("SnapDimensionsTextFactor", 0.4);
        funcs["SnapDimensionsTextFactor"] = &TechDrawParamsP::updateSnapDimensionsTextFactor;
        SymbolSize = this->subHandles[2]->GetFloat("SymbolSize", 64.0);
        funcs["SymbolSize"] = &TechDrawParamsP::updateSymbolSize;
        TileTextAdjust = this->subHandles[2]->GetFloat("TileTextAdjust", 0.75);
        funcs["TileTextAdjust"] = &TechDrawParamsP::updateTileTextAdjust;
        TolSizeAdjust = this->subHandles[2]->GetFloat("TolSizeAdjust", 0.5);
        funcs["TolSizeAdjust"] = &TechDrawParamsP::updateTolSizeAdjust;
        UseGlobalDecimals = this->subHandles[2]->GetBool("UseGlobalDecimals", true);
        funcs["UseGlobalDecimals"] = &TechDrawParamsP::updateUseGlobalDecimals;
        formatSpec = this->subHandles[2]->GetASCII("formatSpec", "%.2w");
        funcs["formatSpec"] = &TechDrawParamsP::updateformatSpec;
        SingleDimensioningTool = this->subHandles[3]->GetBool("SingleDimensioningTool", true);
        funcs["SingleDimensioningTool"] = &TechDrawParamsP::updateSingleDimensioningTool;
        SeparatedDimensioningTools = this->subHandles[3]->GetBool("SeparatedDimensioningTools", false);
        funcs["SeparatedDimensioningTools"] = &TechDrawParamsP::updateSeparatedDimensioningTools;
        DimensioningDiameter = this->subHandles[3]->GetBool("DimensioningDiameter", true);
        funcs["DimensioningDiameter"] = &TechDrawParamsP::updateDimensioningDiameter;
        DimensioningRadius = this->subHandles[3]->GetBool("DimensioningRadius", true);
        funcs["DimensioningRadius"] = &TechDrawParamsP::updateDimensioningRadius;
        ContinuousCreationMode = this->handle->GetBool("ContinuousCreationMode", true);
        funcs["ContinuousCreationMode"] = &TechDrawParamsP::updateContinuousCreationMode;
        HardHid = this->subHandles[4]->GetBool("HardHid", false);
        funcs["HardHid"] = &TechDrawParamsP::updateHardHid;
        IsoHid = this->subHandles[4]->GetBool("IsoHid", false);
        funcs["IsoHid"] = &TechDrawParamsP::updateIsoHid;
        IsoViz = this->subHandles[4]->GetBool("IsoViz", false);
        funcs["IsoViz"] = &TechDrawParamsP::updateIsoViz;
        SeamHid = this->subHandles[4]->GetBool("SeamHid", false);
        funcs["SeamHid"] = &TechDrawParamsP::updateSeamHid;
        SeamViz = this->subHandles[4]->GetBool("SeamViz", false);
        funcs["SeamViz"] = &TechDrawParamsP::updateSeamViz;
        SmoothHid = this->subHandles[4]->GetBool("SmoothHid", false);
        funcs["SmoothHid"] = &TechDrawParamsP::updateSmoothHid;
        SmoothViz = this->subHandles[4]->GetBool("SmoothViz", true);
        funcs["SmoothViz"] = &TechDrawParamsP::updateSmoothViz;
        GeomWeight = this->subHandles[5]->GetFloat("GeomWeight", 0.1);
        funcs["GeomWeight"] = &TechDrawParamsP::updateGeomWeight;
        MaxSeg = this->subHandles[5]->GetInt("MaxSeg", 10000);
        funcs["MaxSeg"] = &TechDrawParamsP::updateMaxSeg;
        NamePattern = this->subHandles[5]->GetASCII("NamePattern", "Diamond");
        funcs["NamePattern"] = &TechDrawParamsP::updateNamePattern;
        ClearFace = this->subHandles[6]->GetBool("ClearFace", false);
        funcs["ClearFace"] = &TechDrawParamsP::updateClearFace;
        LightOnDark = this->subHandles[6]->GetBool("LightOnDark", false);
        funcs["LightOnDark"] = &TechDrawParamsP::updateLightOnDark;
        Monochrome = this->subHandles[6]->GetBool("Monochrome", false);
        funcs["Monochrome"] = &TechDrawParamsP::updateMonochrome;
        LabelFont = this->subHandles[7]->GetASCII("LabelFont", "osifont");
        funcs["LabelFont"] = &TechDrawParamsP::updateLabelFont;
        LabelSize = this->subHandles[7]->GetFloat("LabelSize", 2.5);
        funcs["LabelSize"] = &TechDrawParamsP::updateLabelSize;
        AutoHorizontal = this->subHandles[8]->GetBool("AutoHorizontal", true);
        funcs["AutoHorizontal"] = &TechDrawParamsP::updateAutoHorizontal;
        Resolution = this->subHandles[9]->GetFloat("Resolution", 10.0);
        funcs["Resolution"] = &TechDrawParamsP::updateResolution;
        TrackerWeight = this->subHandles[10]->GetFloat("TrackerWeight", 4.0);
        funcs["TrackerWeight"] = &TechDrawParamsP::updateTrackerWeight;
        allowCrazyEdge = this->subHandles[11]->GetBool("allowCrazyEdge", false);
        funcs["allowCrazyEdge"] = &TechDrawParamsP::updateallowCrazyEdge;
        debugDetail = this->subHandles[11]->GetBool("debugDetail", false);
        funcs["debugDetail"] = &TechDrawParamsP::updatedebugDetail;
        debugSection = this->subHandles[11]->GetBool("debugSection", false);
        funcs["debugSection"] = &TechDrawParamsP::updatedebugSection;
        PreSelectColor = this->subHandles[6]->GetUnsigned("PreSelectColor", 0x00000000);
        funcs["PreSelectColor"] = &TechDrawParamsP::updatePreSelectColor;
        SelectColor = this->subHandles[6]->GetUnsigned("SelectColor", 0x00000000);
        funcs["SelectColor"] = &TechDrawParamsP::updateSelectColor;
        Background = this->subHandles[6]->GetUnsigned("Background", 0x707070FF);
        funcs["Background"] = &TechDrawParamsP::updateBackground;
        BackgroundAs3DView = this->subHandles[6]->GetBool("BackgroundAs3DView", true);
        funcs["BackgroundAs3DView"] = &TechDrawParamsP::updateBackgroundAs3DView;
        CutSurfaceColor = this->subHandles[6]->GetUnsigned("CutSurfaceColor", 0xD3D3D3FF);
        funcs["CutSurfaceColor"] = &TechDrawParamsP::updateCutSurfaceColor;
        FaceColor = this->subHandles[6]->GetUnsigned("FaceColor", 0xFFFFFFFF);
        funcs["FaceColor"] = &TechDrawParamsP::updateFaceColor;
        GeomHatch = this->subHandles[6]->GetUnsigned("GeomHatch", 0x000000FF);
        funcs["GeomHatch"] = &TechDrawParamsP::updateGeomHatch;
        Hatch = this->subHandles[6]->GetUnsigned("Hatch", 0x000000FF);
        funcs["Hatch"] = &TechDrawParamsP::updateHatch;
        DimensionErrorColor = this->subHandles[6]->GetUnsigned("DimensionErrorColor", 0xE01B1BFF);
        funcs["DimensionErrorColor"] = &TechDrawParamsP::updateDimensionErrorColor;
        HiddenColor = this->subHandles[6]->GetUnsigned("HiddenColor", 0x000000FF);
        funcs["HiddenColor"] = &TechDrawParamsP::updateHiddenColor;
        LightTextColor = this->subHandles[6]->GetUnsigned("LightTextColor", 0xFFFFFFFF);
        funcs["LightTextColor"] = &TechDrawParamsP::updateLightTextColor;
        NormalColor = this->subHandles[6]->GetUnsigned("NormalColor", 0x000000FF);
        funcs["NormalColor"] = &TechDrawParamsP::updateNormalColor;
        PageColor = this->subHandles[6]->GetUnsigned("PageColor", 0xFFFFFFFF);
        funcs["PageColor"] = &TechDrawParamsP::updatePageColor;
        TemplateUnderlineColor = this->subHandles[6]->GetUnsigned("TemplateUnderlineColor", 0x0000FFFF);
        funcs["TemplateUnderlineColor"] = &TechDrawParamsP::updateTemplateUnderlineColor;
        gridColor = this->subHandles[6]->GetUnsigned("gridColor", 0x000000FF);
        funcs["gridColor"] = &TechDrawParamsP::updategridColor;
        BreaklineColor = this->subHandles[1]->GetUnsigned("BreaklineColor", 0x000000FF);
        funcs["BreaklineColor"] = &TechDrawParamsP::updateBreaklineColor;
        CenterColor = this->subHandles[1]->GetUnsigned("CenterColor", 0x000000FF);
        funcs["CenterColor"] = &TechDrawParamsP::updateCenterColor;
        HighlightColor = this->subHandles[1]->GetUnsigned("HighlightColor", 0x000000FF);
        funcs["HighlightColor"] = &TechDrawParamsP::updateHighlightColor;
        SectionColor = this->subHandles[1]->GetUnsigned("SectionColor", 0x000000FF);
        funcs["SectionColor"] = &TechDrawParamsP::updateSectionColor;
        VertexColor = this->subHandles[1]->GetUnsigned("VertexColor", 0x000000FF);
        funcs["VertexColor"] = &TechDrawParamsP::updateVertexColor;
        DimensionColor = this->subHandles[2]->GetUnsigned("Color", 0x000000FF);
        funcs["Color"] = &TechDrawParamsP::updateDimensionColor;
        LeaderLineColor = this->subHandles[8]->GetUnsigned("Color", 0x000000FF);
        funcs["Color"] = &TechDrawParamsP::updateLeaderLineColor;
        TrackerColor = this->subHandles[10]->GetUnsigned("TrackerColor", 0xFF0000FF);
        funcs["TrackerColor"] = &TechDrawParamsP::updateTrackerColor;
        LineGroup = this->subHandles[1]->GetInt("LineGroup", 2);
        funcs["LineGroup"] = &TechDrawParamsP::updateLineGroup;
        LineStyleCenter = this->subHandles[1]->GetInt("LineStyleCenter", 4);
        funcs["LineStyleCenter"] = &TechDrawParamsP::updateLineStyleCenter;
        LineStyleHidden = this->subHandles[1]->GetInt("LineStyleHidden", 1);
        funcs["LineStyleHidden"] = &TechDrawParamsP::updateLineStyleHidden;
        LineStyleBreak = this->subHandles[1]->GetInt("LineStyleBreak", 0);
        funcs["LineStyleBreak"] = &TechDrawParamsP::updateLineStyleBreak;
        BreakType = this->subHandles[1]->GetInt("BreakType", 2);
        funcs["BreakType"] = &TechDrawParamsP::updateBreakType;
        LineStyleSection = this->subHandles[1]->GetInt("LineStyleSection", 3);
        funcs["LineStyleSection"] = &TechDrawParamsP::updateLineStyleSection;
        HighlightStyle = this->subHandles[1]->GetInt("HighlightStyle", 2);
        funcs["HighlightStyle"] = &TechDrawParamsP::updateHighlightStyle;
        CenterLine = this->subHandles[1]->GetInt("CenterLine", 2);
        funcs["CenterLine"] = &TechDrawParamsP::updateCenterLine;
        CenterLineStyle = this->subHandles[1]->GetInt("CenterLineStyle", 2);
        funcs["CenterLineStyle"] = &TechDrawParamsP::updateCenterLineStyle;
        HiddenLine = this->subHandles[0]->GetInt("HiddenLine", 0);
        funcs["HiddenLine"] = &TechDrawParamsP::updateHiddenLine;
        EdgeCapStyle = this->subHandles[0]->GetInt("EdgeCapStyle", 0);
        funcs["EdgeCapStyle"] = &TechDrawParamsP::updateEdgeCapStyle;
        LineStandard = this->subHandles[12]->GetInt("LineStandard", 1);
        funcs["LineStandard"] = &TechDrawParamsP::updateLineStandard;
        SectionLineStandard = this->subHandles[12]->GetInt("SectionLineStandard", 1);
        funcs["SectionLineStandard"] = &TechDrawParamsP::updateSectionLineStandard;
        IsoCount = this->subHandles[4]->GetInt("IsoCount", 0);
        funcs["IsoCount"] = &TechDrawParamsP::updateIsoCount;
        CoarseView = this->subHandles[0]->GetBool("CoarseView", false);
        funcs["CoarseView"] = &TechDrawParamsP::updateCoarseView;
        LineSpacingFactorISO = this->subHandles[2]->GetFloat("LineSpacingFactorISO", 2.0);
        funcs["LineSpacingFactorISO"] = &TechDrawParamsP::updateLineSpacingFactorISO;
        SectionUpdateDelay = this->subHandles[0]->GetInt("SectionUpdateDelay", 300);
        funcs["SectionUpdateDelay"] = &TechDrawParamsP::updateSectionUpdateDelay;
        ArrowSize = this->subHandles[2]->GetFloat("ArrowSize", 1.5);
        funcs["ArrowSize"] = &TechDrawParamsP::updateArrowSize;
        FontSize = this->subHandles[2]->GetFloat("FontSize", 2.5);
        funcs["FontSize"] = &TechDrawParamsP::updateFontSize;
        DiameterSymbol = this->subHandles[2]->GetASCII("DiameterSymbol", "\342\214\200");
        funcs["DiameterSymbol"] = &TechDrawParamsP::updateDiameterSymbol;
        StandardAndStyle = this->subHandles[2]->GetInt("StandardAndStyle", 0);
        funcs["StandardAndStyle"] = &TechDrawParamsP::updateStandardAndStyle;
        TemplateFile = this->subHandles[13]->GetASCII("TemplateFile", "");
        funcs["TemplateFile"] = &TechDrawParamsP::updateTemplateFile;
        TemplateDir = this->subHandles[13]->GetASCII("TemplateDir", "");
        funcs["TemplateDir"] = &TechDrawParamsP::updateTemplateDir;
        LineGroupFile = this->subHandles[13]->GetASCII("LineGroupFile", "");
        funcs["LineGroupFile"] = &TechDrawParamsP::updateLineGroupFile;
        FileHatch = this->subHandles[13]->GetASCII("FileHatch", "");
        funcs["FileHatch"] = &TechDrawParamsP::updateFileHatch;
        WeldingDir = this->subHandles[13]->GetASCII("WeldingDir", "");
        funcs["WeldingDir"] = &TechDrawParamsP::updateWeldingDir;
        LineDefLocation = this->subHandles[13]->GetASCII("LineDefLocation", "");
        funcs["LineDefLocation"] = &TechDrawParamsP::updateLineDefLocation;
        LineElementLocation = this->subHandles[13]->GetASCII("LineElementLocation", "");
        funcs["LineElementLocation"] = &TechDrawParamsP::updateLineElementLocation;
        FilePattern = this->subHandles[5]->GetASCII("FilePattern", "");
        funcs["FilePattern"] = &TechDrawParamsP::updateFilePattern;
        TileColor = this->subHandles[6]->GetUnsigned("TileColor", 0x000000FF);
        funcs["TileColor"] = &TechDrawParamsP::updateTileColor;
        SectionLiveUpdate = this->subHandles[0]->GetBool("SectionLiveUpdate", true);
        funcs["SectionLiveUpdate"] = &TechDrawParamsP::updateSectionLiveUpdate;
    }

    // Auto generated code (Tools/params_utils.py:define)
    ~TechDrawParamsP() override = default;

    // Auto generated code (Tools/params_utils.py:define)
    void OnChange(Base::Subject<const char*> &, const char* sReason) override {
        if(!sReason)
            return;
        auto it = funcs.find(sReason);
        if(it == funcs.end())
            return;
        it->second(this);
    }


    // Auto generated code (Tools/params_utils.py:define)
    static void updateAllowPageOverride(TechDrawParamsP *self) {
        self->AllowPageOverride = self->subHandles[0]->GetBool("AllowPageOverride", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateAutoDist(TechDrawParamsP *self) {
        self->AutoDist = self->subHandles[0]->GetBool("AutoDist", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDefaultScale(TechDrawParamsP *self) {
        self->DefaultScale = self->subHandles[0]->GetFloat("DefaultScale", 1.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDefaultScaleType(TechDrawParamsP *self) {
        self->DefaultScaleType = self->subHandles[0]->GetInt("DefaultScaleType", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDefaultViewScale(TechDrawParamsP *self) {
        self->DefaultViewScale = self->subHandles[0]->GetFloat("DefaultViewScale", 1.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDrawFaceEdges(TechDrawParamsP *self) {
        self->DrawFaceEdges = self->subHandles[0]->GetBool("DrawFaceEdges", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateEdgePickRadius(TechDrawParamsP *self) {
        self->EdgePickRadius = self->subHandles[0]->GetFloat("EdgePickRadius", 5.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateFixColorAlphaOnLoad(TechDrawParamsP *self) {
        self->FixColorAlphaOnLoad = self->subHandles[0]->GetBool("FixColorAlphaOnLoad", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateFocusDistance(TechDrawParamsP *self) {
        self->FocusDistance = self->subHandles[0]->GetFloat("FocusDistance", 100.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateGlobalUpdateDrawings(TechDrawParamsP *self) {
        self->GlobalUpdateDrawings = self->subHandles[0]->GetBool("GlobalUpdateDrawings", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateHandleFaces(TechDrawParamsP *self) {
        self->HandleFaces = self->subHandles[0]->GetBool("HandleFaces", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateHidePageScrollBars(TechDrawParamsP *self) {
        self->HidePageScrollBars = self->subHandles[0]->GetBool("HidePageScrollBars", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateKbPan(TechDrawParamsP *self) {
        self->KbPan = self->subHandles[0]->GetInt("KbPan", 1);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateKbScroll(TechDrawParamsP *self) {
        self->KbScroll = self->subHandles[0]->GetInt("KbScroll", 1);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateKeepPagesUpToDate(TechDrawParamsP *self) {
        self->KeepPagesUpToDate = self->subHandles[0]->GetBool("KeepPagesUpToDate", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateMarkPickRadius(TechDrawParamsP *self) {
        self->MarkPickRadius = self->subHandles[0]->GetFloat("MarkPickRadius", 5.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePageActivatesWorkbench(TechDrawParamsP *self) {
        self->PageActivatesWorkbench = self->subHandles[0]->GetBool("PageActivatesWorkbench", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePickByKind(TechDrawParamsP *self) {
        self->PickByKind = self->subHandles[0]->GetBool("PickByKind", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateNewFaceFinder(TechDrawParamsP *self) {
        self->NewFaceFinder = self->subHandles[0]->GetBool("NewFaceFinder", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePageRendererVg(TechDrawParamsP *self) {
        self->PageRendererVg = self->subHandles[0]->GetBool("PageRendererVg", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePageRendererVgComposite(TechDrawParamsP *self) {
        self->PageRendererVgComposite = self->subHandles[0]->GetBool("PageRendererVgComposite", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePageRendererVgVerify(TechDrawParamsP *self) {
        self->PageRendererVgVerify = self->subHandles[0]->GetBool("PageRendererVgVerify", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePageRendererVgRoundLineWidth(TechDrawParamsP *self) {
        self->PageRendererVgRoundLineWidth = self->subHandles[0]->GetBool("PageRendererVgRoundLineWidth", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateProjectionAngle(TechDrawParamsP *self) {
        self->ProjectionAngle = self->subHandles[0]->GetInt("ProjectionAngle", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updaterestoreCosmetic(TechDrawParamsP *self) {
        self->restoreCosmetic = self->subHandles[0]->GetBool("restoreCosmetic", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateScrubCount(TechDrawParamsP *self) {
        self->ScrubCount = self->subHandles[0]->GetInt("ScrubCount", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSectionFuseFirst(TechDrawParamsP *self) {
        self->SectionFuseFirst = self->subHandles[0]->GetBool("SectionFuseFirst", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSectionUsePreviousCut(TechDrawParamsP *self) {
        self->SectionUsePreviousCut = self->subHandles[0]->GetBool("SectionUsePreviousCut", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShadedUnderlayBackend(TechDrawParamsP *self) {
        self->ShadedUnderlayBackend = self->subHandles[0]->GetBool("ShadedUnderlayBackend", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShadedUnderlayMaxFaces(TechDrawParamsP *self) {
        self->ShadedUnderlayMaxFaces = self->subHandles[0]->GetInt("ShadedUnderlayMaxFaces", 5000);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShowDetailHighlight(TechDrawParamsP *self) {
        self->ShowDetailHighlight = self->subHandles[0]->GetBool("ShowDetailHighlight", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShowDetailMatting(TechDrawParamsP *self) {
        self->ShowDetailMatting = self->subHandles[0]->GetBool("ShowDetailMatting", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShowSectionEdges(TechDrawParamsP *self) {
        self->ShowSectionEdges = self->subHandles[0]->GetBool("ShowSectionEdges", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateStoreProjectedGeometry(TechDrawParamsP *self) {
        self->StoreProjectedGeometry = self->subHandles[0]->GetBool("StoreProjectedGeometry", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSnapLimitFactor(TechDrawParamsP *self) {
        self->SnapLimitFactor = self->subHandles[0]->GetFloat("SnapLimitFactor", 0.05);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSnapViews(TechDrawParamsP *self) {
        self->SnapViews = self->subHandles[0]->GetBool("SnapViews", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateTemplateDotSize(TechDrawParamsP *self) {
        self->TemplateDotSize = self->subHandles[0]->GetFloat("TemplateDotSize", 5.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateVertexScale(TechDrawParamsP *self) {
        self->VertexScale = self->subHandles[0]->GetFloat("VertexScale", 3.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updategridSpacing(TechDrawParamsP *self) {
        self->gridSpacing = self->subHandles[0]->GetFloat("gridSpacing", 10.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatemultiSelection(TechDrawParamsP *self) {
        self->multiSelection = self->subHandles[0]->GetBool("multiSelection", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateshowGrid(TechDrawParamsP *self) {
        self->showGrid = self->subHandles[0]->GetBool("showGrid", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateBalloonArrow(TechDrawParamsP *self) {
        self->BalloonArrow = self->subHandles[1]->GetInt("BalloonArrow", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateBalloonShape(TechDrawParamsP *self) {
        self->BalloonShape = self->subHandles[1]->GetInt("BalloonShape", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateCenterMarkScale(TechDrawParamsP *self) {
        self->CenterMarkScale = self->subHandles[1]->GetFloat("CenterMarkScale", 0.5);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateCosmoCLExtend(TechDrawParamsP *self) {
        self->CosmoCLExtend = self->subHandles[1]->GetFloat("CosmoCLExtend", 3.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateCutSurfaceDisplay(TechDrawParamsP *self) {
        self->CutSurfaceDisplay = self->subHandles[1]->GetInt("CutSurfaceDisplay", 2);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateMattingStyle(TechDrawParamsP *self) {
        self->MattingStyle = self->subHandles[1]->GetInt("MattingStyle", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateMaxSVGTile(TechDrawParamsP *self) {
        self->MaxSVGTile = self->subHandles[1]->GetInt("MaxSVGTile", 10000);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePrintCenterMarks(TechDrawParamsP *self) {
        self->PrintCenterMarks = self->subHandles[1]->GetBool("PrintCenterMarks", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePyramidOrtho(TechDrawParamsP *self) {
        self->PyramidOrtho = self->subHandles[1]->GetBool("PyramidOrtho", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSectionLineMarks(TechDrawParamsP *self) {
        self->SectionLineMarks = self->subHandles[1]->GetBool("SectionLineMarks", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShowCenterMarks(TechDrawParamsP *self) {
        self->ShowCenterMarks = self->subHandles[1]->GetBool("ShowCenterMarks", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSvgOverlapFactor(TechDrawParamsP *self) {
        self->SvgOverlapFactor = self->subHandles[1]->GetFloat("SvgOverlapFactor", 1.25);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSymbolFactor(TechDrawParamsP *self) {
        self->SymbolFactor = self->subHandles[1]->GetFloat("SymbolFactor", 1.25);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateAltDecimals(TechDrawParamsP *self) {
        self->AltDecimals = self->subHandles[2]->GetInt("AltDecimals", 2);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateArrowStyle(TechDrawParamsP *self) {
        self->ArrowStyle = self->subHandles[2]->GetInt("ArrowStyle", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateAutoCorrectRefs(TechDrawParamsP *self) {
        self->AutoCorrectRefs = self->subHandles[2]->GetBool("AutoCorrectRefs", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateBalloonKink(TechDrawParamsP *self) {
        self->BalloonKink = self->subHandles[2]->GetFloat("BalloonKink", 5.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateGapASME(TechDrawParamsP *self) {
        self->GapASME = self->subHandles[2]->GetFloat("GapASME", 0.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateGapISO(TechDrawParamsP *self) {
        self->GapISO = self->subHandles[2]->GetFloat("GapISO", 0.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShowUnits(TechDrawParamsP *self) {
        self->ShowUnits = self->subHandles[2]->GetBool("ShowUnits", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSnapDimensions(TechDrawParamsP *self) {
        self->SnapDimensions = self->subHandles[2]->GetBool("SnapDimensions", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSnapDimensionsChainFactor(TechDrawParamsP *self) {
        self->SnapDimensionsChainFactor = self->subHandles[2]->GetFloat("SnapDimensionsChainFactor", 0.2);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSnapDimensionsTextFactor(TechDrawParamsP *self) {
        self->SnapDimensionsTextFactor = self->subHandles[2]->GetFloat("SnapDimensionsTextFactor", 0.4);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSymbolSize(TechDrawParamsP *self) {
        self->SymbolSize = self->subHandles[2]->GetFloat("SymbolSize", 64.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateTileTextAdjust(TechDrawParamsP *self) {
        self->TileTextAdjust = self->subHandles[2]->GetFloat("TileTextAdjust", 0.75);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateTolSizeAdjust(TechDrawParamsP *self) {
        self->TolSizeAdjust = self->subHandles[2]->GetFloat("TolSizeAdjust", 0.5);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateUseGlobalDecimals(TechDrawParamsP *self) {
        self->UseGlobalDecimals = self->subHandles[2]->GetBool("UseGlobalDecimals", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateformatSpec(TechDrawParamsP *self) {
        auto v = self->subHandles[2]->GetASCII("formatSpec", "%.2w");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->formatSpec = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSingleDimensioningTool(TechDrawParamsP *self) {
        self->SingleDimensioningTool = self->subHandles[3]->GetBool("SingleDimensioningTool", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSeparatedDimensioningTools(TechDrawParamsP *self) {
        self->SeparatedDimensioningTools = self->subHandles[3]->GetBool("SeparatedDimensioningTools", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDimensioningDiameter(TechDrawParamsP *self) {
        self->DimensioningDiameter = self->subHandles[3]->GetBool("DimensioningDiameter", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDimensioningRadius(TechDrawParamsP *self) {
        self->DimensioningRadius = self->subHandles[3]->GetBool("DimensioningRadius", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateContinuousCreationMode(TechDrawParamsP *self) {
        self->ContinuousCreationMode = self->handle->GetBool("ContinuousCreationMode", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateHardHid(TechDrawParamsP *self) {
        self->HardHid = self->subHandles[4]->GetBool("HardHid", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateIsoHid(TechDrawParamsP *self) {
        self->IsoHid = self->subHandles[4]->GetBool("IsoHid", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateIsoViz(TechDrawParamsP *self) {
        self->IsoViz = self->subHandles[4]->GetBool("IsoViz", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSeamHid(TechDrawParamsP *self) {
        self->SeamHid = self->subHandles[4]->GetBool("SeamHid", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSeamViz(TechDrawParamsP *self) {
        self->SeamViz = self->subHandles[4]->GetBool("SeamViz", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSmoothHid(TechDrawParamsP *self) {
        self->SmoothHid = self->subHandles[4]->GetBool("SmoothHid", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSmoothViz(TechDrawParamsP *self) {
        self->SmoothViz = self->subHandles[4]->GetBool("SmoothViz", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateGeomWeight(TechDrawParamsP *self) {
        self->GeomWeight = self->subHandles[5]->GetFloat("GeomWeight", 0.1);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateMaxSeg(TechDrawParamsP *self) {
        self->MaxSeg = self->subHandles[5]->GetInt("MaxSeg", 10000);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateNamePattern(TechDrawParamsP *self) {
        auto v = self->subHandles[5]->GetASCII("NamePattern", "Diamond");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->NamePattern = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateClearFace(TechDrawParamsP *self) {
        self->ClearFace = self->subHandles[6]->GetBool("ClearFace", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLightOnDark(TechDrawParamsP *self) {
        self->LightOnDark = self->subHandles[6]->GetBool("LightOnDark", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateMonochrome(TechDrawParamsP *self) {
        self->Monochrome = self->subHandles[6]->GetBool("Monochrome", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLabelFont(TechDrawParamsP *self) {
        auto v = self->subHandles[7]->GetASCII("LabelFont", "osifont");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->LabelFont = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLabelSize(TechDrawParamsP *self) {
        self->LabelSize = self->subHandles[7]->GetFloat("LabelSize", 2.5);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateAutoHorizontal(TechDrawParamsP *self) {
        self->AutoHorizontal = self->subHandles[8]->GetBool("AutoHorizontal", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateResolution(TechDrawParamsP *self) {
        self->Resolution = self->subHandles[9]->GetFloat("Resolution", 10.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateTrackerWeight(TechDrawParamsP *self) {
        self->TrackerWeight = self->subHandles[10]->GetFloat("TrackerWeight", 4.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateallowCrazyEdge(TechDrawParamsP *self) {
        self->allowCrazyEdge = self->subHandles[11]->GetBool("allowCrazyEdge", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatedebugDetail(TechDrawParamsP *self) {
        self->debugDetail = self->subHandles[11]->GetBool("debugDetail", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatedebugSection(TechDrawParamsP *self) {
        self->debugSection = self->subHandles[11]->GetBool("debugSection", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePreSelectColor(TechDrawParamsP *self) {
        self->PreSelectColor = self->subHandles[6]->GetUnsigned("PreSelectColor", 0x00000000);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSelectColor(TechDrawParamsP *self) {
        self->SelectColor = self->subHandles[6]->GetUnsigned("SelectColor", 0x00000000);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateBackground(TechDrawParamsP *self) {
        self->Background = self->subHandles[6]->GetUnsigned("Background", 0x707070FF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateBackgroundAs3DView(TechDrawParamsP *self) {
        self->BackgroundAs3DView = self->subHandles[6]->GetBool("BackgroundAs3DView", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateCutSurfaceColor(TechDrawParamsP *self) {
        self->CutSurfaceColor = self->subHandles[6]->GetUnsigned("CutSurfaceColor", 0xD3D3D3FF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateFaceColor(TechDrawParamsP *self) {
        self->FaceColor = self->subHandles[6]->GetUnsigned("FaceColor", 0xFFFFFFFF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateGeomHatch(TechDrawParamsP *self) {
        self->GeomHatch = self->subHandles[6]->GetUnsigned("GeomHatch", 0x000000FF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateHatch(TechDrawParamsP *self) {
        self->Hatch = self->subHandles[6]->GetUnsigned("Hatch", 0x000000FF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDimensionErrorColor(TechDrawParamsP *self) {
        self->DimensionErrorColor = self->subHandles[6]->GetUnsigned("DimensionErrorColor", 0xE01B1BFF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateHiddenColor(TechDrawParamsP *self) {
        self->HiddenColor = self->subHandles[6]->GetUnsigned("HiddenColor", 0x000000FF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLightTextColor(TechDrawParamsP *self) {
        self->LightTextColor = self->subHandles[6]->GetUnsigned("LightTextColor", 0xFFFFFFFF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateNormalColor(TechDrawParamsP *self) {
        self->NormalColor = self->subHandles[6]->GetUnsigned("NormalColor", 0x000000FF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePageColor(TechDrawParamsP *self) {
        self->PageColor = self->subHandles[6]->GetUnsigned("PageColor", 0xFFFFFFFF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateTemplateUnderlineColor(TechDrawParamsP *self) {
        self->TemplateUnderlineColor = self->subHandles[6]->GetUnsigned("TemplateUnderlineColor", 0x0000FFFF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updategridColor(TechDrawParamsP *self) {
        self->gridColor = self->subHandles[6]->GetUnsigned("gridColor", 0x000000FF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateBreaklineColor(TechDrawParamsP *self) {
        self->BreaklineColor = self->subHandles[1]->GetUnsigned("BreaklineColor", 0x000000FF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateCenterColor(TechDrawParamsP *self) {
        self->CenterColor = self->subHandles[1]->GetUnsigned("CenterColor", 0x000000FF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateHighlightColor(TechDrawParamsP *self) {
        self->HighlightColor = self->subHandles[1]->GetUnsigned("HighlightColor", 0x000000FF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSectionColor(TechDrawParamsP *self) {
        self->SectionColor = self->subHandles[1]->GetUnsigned("SectionColor", 0x000000FF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateVertexColor(TechDrawParamsP *self) {
        self->VertexColor = self->subHandles[1]->GetUnsigned("VertexColor", 0x000000FF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDimensionColor(TechDrawParamsP *self) {
        self->DimensionColor = self->subHandles[2]->GetUnsigned("Color", 0x000000FF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLeaderLineColor(TechDrawParamsP *self) {
        self->LeaderLineColor = self->subHandles[8]->GetUnsigned("Color", 0x000000FF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateTrackerColor(TechDrawParamsP *self) {
        self->TrackerColor = self->subHandles[10]->GetUnsigned("TrackerColor", 0xFF0000FF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLineGroup(TechDrawParamsP *self) {
        self->LineGroup = self->subHandles[1]->GetInt("LineGroup", 2);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLineStyleCenter(TechDrawParamsP *self) {
        self->LineStyleCenter = self->subHandles[1]->GetInt("LineStyleCenter", 4);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLineStyleHidden(TechDrawParamsP *self) {
        self->LineStyleHidden = self->subHandles[1]->GetInt("LineStyleHidden", 1);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLineStyleBreak(TechDrawParamsP *self) {
        self->LineStyleBreak = self->subHandles[1]->GetInt("LineStyleBreak", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateBreakType(TechDrawParamsP *self) {
        self->BreakType = self->subHandles[1]->GetInt("BreakType", 2);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLineStyleSection(TechDrawParamsP *self) {
        self->LineStyleSection = self->subHandles[1]->GetInt("LineStyleSection", 3);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateHighlightStyle(TechDrawParamsP *self) {
        self->HighlightStyle = self->subHandles[1]->GetInt("HighlightStyle", 2);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateCenterLine(TechDrawParamsP *self) {
        self->CenterLine = self->subHandles[1]->GetInt("CenterLine", 2);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateCenterLineStyle(TechDrawParamsP *self) {
        self->CenterLineStyle = self->subHandles[1]->GetInt("CenterLineStyle", 2);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateHiddenLine(TechDrawParamsP *self) {
        self->HiddenLine = self->subHandles[0]->GetInt("HiddenLine", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateEdgeCapStyle(TechDrawParamsP *self) {
        self->EdgeCapStyle = self->subHandles[0]->GetInt("EdgeCapStyle", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLineStandard(TechDrawParamsP *self) {
        self->LineStandard = self->subHandles[12]->GetInt("LineStandard", 1);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSectionLineStandard(TechDrawParamsP *self) {
        self->SectionLineStandard = self->subHandles[12]->GetInt("SectionLineStandard", 1);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateIsoCount(TechDrawParamsP *self) {
        self->IsoCount = self->subHandles[4]->GetInt("IsoCount", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateCoarseView(TechDrawParamsP *self) {
        self->CoarseView = self->subHandles[0]->GetBool("CoarseView", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLineSpacingFactorISO(TechDrawParamsP *self) {
        self->LineSpacingFactorISO = self->subHandles[2]->GetFloat("LineSpacingFactorISO", 2.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSectionUpdateDelay(TechDrawParamsP *self) {
        self->SectionUpdateDelay = self->subHandles[0]->GetInt("SectionUpdateDelay", 300);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateArrowSize(TechDrawParamsP *self) {
        self->ArrowSize = self->subHandles[2]->GetFloat("ArrowSize", 1.5);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateFontSize(TechDrawParamsP *self) {
        self->FontSize = self->subHandles[2]->GetFloat("FontSize", 2.5);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDiameterSymbol(TechDrawParamsP *self) {
        auto v = self->subHandles[2]->GetASCII("DiameterSymbol", "\342\214\200");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->DiameterSymbol = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateStandardAndStyle(TechDrawParamsP *self) {
        self->StandardAndStyle = self->subHandles[2]->GetInt("StandardAndStyle", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateTemplateFile(TechDrawParamsP *self) {
        auto v = self->subHandles[13]->GetASCII("TemplateFile", "");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->TemplateFile = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateTemplateDir(TechDrawParamsP *self) {
        auto v = self->subHandles[13]->GetASCII("TemplateDir", "");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->TemplateDir = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLineGroupFile(TechDrawParamsP *self) {
        auto v = self->subHandles[13]->GetASCII("LineGroupFile", "");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->LineGroupFile = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateFileHatch(TechDrawParamsP *self) {
        auto v = self->subHandles[13]->GetASCII("FileHatch", "");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->FileHatch = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateWeldingDir(TechDrawParamsP *self) {
        auto v = self->subHandles[13]->GetASCII("WeldingDir", "");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->WeldingDir = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLineDefLocation(TechDrawParamsP *self) {
        auto v = self->subHandles[13]->GetASCII("LineDefLocation", "");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->LineDefLocation = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLineElementLocation(TechDrawParamsP *self) {
        auto v = self->subHandles[13]->GetASCII("LineElementLocation", "");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->LineElementLocation = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateFilePattern(TechDrawParamsP *self) {
        auto v = self->subHandles[5]->GetASCII("FilePattern", "");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->FilePattern = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateTileColor(TechDrawParamsP *self) {
        self->TileColor = self->subHandles[6]->GetUnsigned("TileColor", 0x000000FF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSectionLiveUpdate(TechDrawParamsP *self) {
        self->SectionLiveUpdate = self->subHandles[0]->GetBool("SectionLiveUpdate", true);
    }
};

// Auto generated code (Tools/params_utils.py:define)
TechDrawParamsP *instance() {
    static TechDrawParamsP *inst = new TechDrawParamsP;
    return inst;
}

} // Anonymous namespace

// Auto generated code (Tools/params_utils.py:define)
static const App::ParamRegistry::Registrar _TechDrawParamsRegistrar({
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "AllowPageOverride", "AllowPageOverride", App::ParamInfo::Bool, true)
        .setTitle("Allow Page Override")
        .setDoc("When updating of drawings is switched off globally, let a page\n"
"whose Keep Updated property is on update anyway. Read each time a\n"
"page decides whether to update."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "AutoDist", "AutoDist", App::ParamInfo::Bool, true)
        .setTitle("Auto Dist")
        .setDoc("New projection groups position their secondary views\n"
"automatically. Applies to groups created afterwards; each group\n"
"has its own AutoDistribute property."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "DefaultScale", "DefaultScale", App::ParamInfo::Float, 1.0)
        .setTitle("Default Scale")
        .setDoc("Scale of a new drawing page. Applies to pages created afterwards."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "DefaultScaleType", "DefaultScaleType", App::ParamInfo::Int, 0)
        .setTitle("Default Scale Type")
        .setDoc("Scale type of a new view: 0 Page (follow the page scale), 1\n"
"Automatic (fit the page), 2 Custom. Applies to views created\n"
"afterwards."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "DefaultViewScale", "DefaultViewScale", App::ParamInfo::Float, 1.0)
        .setTitle("Default View Scale")
        .setDoc("Scale of a new view whose scale type is Custom. Applies to views\n"
"created afterwards."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "DrawFaceEdges", "DrawFaceEdges", App::ParamInfo::Bool, false)
        .setTitle("Draw Face Edges")
        .setDoc("Draw the outline of each detected face in addition to its fill.\n"
"Takes effect when a view is redrawn."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "EdgePickRadius", "EdgePickRadius", App::ParamInfo::Float, 5.0)
        .setTitle("Edge pick radius (px)")
        .setDoc("How far from an edge or a vertex of a drawing page, in screen pixels, the pointer still highlights and picks it. The same at any zoom: zoom in to tell apart edges that lie close together on the paper. Larger makes edges and vertices easier to hit but may catch a neighbouring one; 5 matches the 3D view's pick radius. Range 1 to 50. Applies to pages drawn afterwards. Replaces Edge Fuzz, which was a width on the paper: a stored Edge Fuzz is converted once."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "FixColorAlphaOnLoad", "FixColorAlphaOnLoad", App::ParamInfo::Bool, true)
        .setTitle("Fix Color Alpha On Load")
        .setDoc("When opening a document, read colours stored with zero opacity as\n"
"opaque; older files saved an unused transparency of 0. Applies to\n"
"documents opened afterwards."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "FocusDistance", "FocusDistance", App::ParamInfo::Float, 100.0)
        .setTitle("Focus Distance")
        .setDoc("Focus distance of a new perspective view. Applies to views created\n"
"afterwards."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "GlobalUpdateDrawings", "GlobalUpdateDrawings", App::ParamInfo::Bool, true)
        .setTitle("Global Update Drawings")
        .setDoc("Keep all drawing pages in step with the 3D model. Off stops pages\n"
"updating unless page override is allowed. Read each time a page\n"
"decides whether to update."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "HandleFaces", "HandleFaces", App::ParamInfo::Bool, true)
        .setTitle("Handle Faces")
        .setDoc("Find the faces of each view, needed for hatching and face colours.\n"
"Off is faster. Takes effect when a view is recomputed."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "HidePageScrollBars", "HidePageScrollBars", App::ParamInfo::Bool, false)
        .setTitle("Hide page view scroll bars")
        .setDoc("Hide the scroll bars of a page view. Off, the page shows thin bars\n"
"laid over it, clear of the overlay panels, while it scrolls or the\n"
"pointer is near them. The page still pans with the mouse, the wheel\n"
"and the keys. Applies at once to open pages."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "KbPan", "KbPan", App::ParamInfo::Int, 1)
        .setTitle("Kb Pan")
        .setDoc("Direction of horizontal movement of a drawing page with the arrow\n"
"keys: 1 normal, -1 reversed (used as a multiplier). Read when a\n"
"page view is opened."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "KbScroll", "KbScroll", App::ParamInfo::Int, 1)
        .setTitle("Kb Scroll")
        .setDoc("Direction of vertical movement of a drawing page with the arrow\n"
"keys: 1 normal, -1 reversed. Read when a page view is opened."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "KeepPagesUpToDate", "KeepPagesUpToDate", App::ParamInfo::Bool, true)
        .setTitle("Keep Pages Up To Date")
        .setDoc("New pages keep themselves in step with the model. Applies to pages\n"
"created afterwards; each page has its own Keep Updated property."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "MarkPickRadius", "MarkPickRadius", App::ParamInfo::Float, 5.0)
        .setTitle("Center mark pick radius (px)")
        .setDoc("How far from a centre mark's cross, in screen pixels, the pointer still highlights and picks it. The same at any zoom. Larger makes marks easier to hit but may cover what lies next to them. Range 1 to 50. Applies to pages drawn afterwards. Replaces Mark Fuzz, which was a width on the paper: a stored Mark Fuzz is converted once."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "PageActivatesWorkbench", "PageActivatesWorkbench", App::ParamInfo::Bool, true)
        .setTitle("Switch to TechDraw with a page")
        .setDoc("Working on a drawing page brings up the TechDraw workbench, and any\n"
"other view brings back the workbench used there before, also side by\n"
"side in one tab. Nothing changes during an edit, with a task panel\n"
"open or while a tool runs. Off, the workbench stays as you set it."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "PickByKind", "PickByKind", App::ParamInfo::Bool, true)
        .setTitle("Pick By Kind")
        .setDoc("When several things lie under the pointer on a page, highlights and picks a point first (vertex, cosmetic vertex or centre mark), then an edge, then a leader line or arrow, then a label (dimension text, balloon or annotation), then a face; the nearest of one kind. A label over an edge is then grabbed beside the edge, not on it. Turn off to pick what is drawn on top. Applies at once."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "NewFaceFinder", "NewFaceFinder", App::ParamInfo::Bool, false)
        .setTitle("New Face Finder")
        .setDoc("Use the newer algorithm to find the faces of a view. Takes effect\n"
"when a view is recomputed."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "PageRendererVg", "PageRendererVg", App::ParamInfo::Bool, false)
        .setTitle("Draw Pages with the 3D Renderer")
        .setDoc("Draws drawing pages with the 3D view's renderer. Pages with many views pan and zoom faster with this on. Turn it off if a page looks wrong with it on. Applies at once to open pages."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "PageRendererVgComposite", "PageRendererVgComposite", App::ParamInfo::Bool, true)
        .setTitle("Page Renderer: Show Directly")
        .setDoc("Shows pages drawn with 'Draw Pages with the 3D Renderer' straight in the page window. Off, each picture is copied into the window first, which is slower and looks the same. Turn it off only if such a page shows blank or garbled. Applies at once."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "PageRendererVgVerify", "PageRendererVgVerify", App::ParamInfo::Bool, false)
        .setTitle("Testing: page renderer drawn under the usual one")
        .setDoc("For testing the page renderer: also draws TechDraw pages the usual way, on top of it. Leave it off. On, while the 'Draw Pages with the 3D Renderer' setting is on, any difference between the two drawings shows on the page. Applies at once."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "PageRendererVgRoundLineWidth", "PageRendererVgRoundLineWidth", App::ParamInfo::Bool, false)
        .setTitle("Page Renderer: Round Line Widths")
        .setDoc("On pages drawn with 'Draw Pages with the 3D Renderer', rounds each line's width down to a whole tenth of a millimetre (0.35 mm is drawn 0.3 mm), the way older TechDraw versions drew lines. Turn it on only to match drawings made that way. Off, each line is drawn at its set width. Applies at once to open pages."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "ProjectionAngle", "ProjectionAngle", App::ParamInfo::Int, 0)
        .setTitle("Projection Angle")
        .setDoc("Projection convention of new pages and projection groups: 0 first\n"
"angle, 1 third angle, 2 Page: a new projection group follows its\n"
"page, and a new page is first angle."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "restoreCosmetic", "restoreCosmetic", App::ParamInfo::Bool, true)
        .setTitle("Restore Cosmetic")
        .setDoc("Read cosmetic vertices, edges and centre lines when a document is\n"
"opened. Off skips them, to open a file whose cosmetic data is\n"
"damaged."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "ScrubCount", "ScrubCount", App::ParamInfo::Int, 0)
        .setTitle("Scrub Count")
        .setDoc("Number of extra clean-up passes over the edges produced by hidden\n"
"line removal in a new view. Applies to views created afterwards."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "SectionFuseFirst", "SectionFuseFirst", App::ParamInfo::Bool, false)
        .setTitle("Section Fuse First")
        .setDoc("New section views fuse the source shapes into one before cutting.\n"
"Slower, but needed for some overlapping shapes. Applies to\n"
"sections created afterwards."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "SectionUsePreviousCut", "SectionUsePreviousCut", App::ParamInfo::Bool, false)
        .setTitle("Section Use Previous Cut")
        .setDoc("A new section whose base view is itself a section cuts the already\n"
"cut shape instead of the original. Applies to sections created\n"
"afterwards."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "ShadedUnderlayBackend", "ShadedUnderlayBackend", App::ParamInfo::Bool, true)
        .setTitle("Shaded Underlay Backend")
        .setDoc("Render the shaded picture under a view with the rendering backend;\n"
"off falls back to capturing it from the 3D view."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "ShadedUnderlayMaxFaces", "ShadedUnderlayMaxFaces", App::ParamInfo::Int, 5000)
        .setTitle("Shaded Underlay Max Faces")
        .setDoc("Largest number of faces of a shape for which the shaded underlay\n"
"works out a colour per face; above it the shape gets one colour."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "ShowDetailHighlight", "ShowDetailHighlight", App::ParamInfo::Bool, true)
        .setTitle("Show Detail Highlight")
        .setDoc("New detail views show the highlight outline in their source view.\n"
"Applies to detail views created afterwards."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "ShowDetailMatting", "ShowDetailMatting", App::ParamInfo::Bool, true)
        .setTitle("Show Detail Matting")
        .setDoc("New detail views show the matting, the frame around the detail.\n"
"Applies to detail views created afterwards."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "ShowSectionEdges", "ShowSectionEdges", App::ParamInfo::Bool, true)
        .setTitle("Show Section Edges")
        .setDoc("Draw the edges of the cut surface in section views. Takes effect\n"
"when a section is redrawn."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "StoreProjectedGeometry", "StoreProjectedGeometry", App::ParamInfo::Bool, true)
        .setTitle("Store Projected Geometry")
        .setDoc("Keep each view's projected geometry in the document so that\n"
"reopening it does not project again. Off makes pages rebuild when\n"
"opened and keeps files smaller."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "SnapLimitFactor", "SnapLimitFactor", App::ParamInfo::Float, 0.05)
        .setTitle("View Snapping Factor")
        .setDoc("How close a dragged view must come to lining up with another view before it snaps into line, as a fraction of the other view's size (0.05: within 5 percent of its width or height). 0 to 1; raise it to snap from farther away. Read during each drag."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "SnapViews", "SnapViews", App::ParamInfo::Bool, true)
        .setTitle("Snap View Alignment")
        .setDoc("A view dragged on the page snaps into line with another view, level or above it, and a section view onto the line from its base view. Hold Alt while dragging to place it freely. Read during each drag."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "TemplateDotSize", "TemplateDotSize", App::ParamInfo::Float, 5.0)
        .setTitle("Template Dot Size")
        .setDoc("Size in mm of the click boxes that mark the editable texts of a\n"
"page template. Takes effect when a template is loaded again."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "VertexScale", "VertexScale", App::ParamInfo::Float, 3.0)
        .setTitle("Vertex Scale")
        .setDoc("Size of vertex dots as a multiple of the visible line width.\n"
"Applies to views and cosmetic vertices created afterwards."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "gridSpacing", "gridSpacing", App::ParamInfo::Float, 10.0)
        .setTitle("Grid Spacing")
        .setDoc("Spacing in mm of the grid on a new drawing page. Applies to pages\n"
"created afterwards; each page has its own Grid Spacing property."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "multiSelection", "multiSelection", App::ParamInfo::Bool, false)
        .setTitle("Multi Selection")
        .setDoc("Clicking adds to the selection without holding Ctrl. Applies at\n"
"once."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "showGrid", "showGrid", App::ParamInfo::Bool, false)
        .setTitle("Show Grid")
        .setDoc("New drawing pages show a grid. Applies to pages created\n"
"afterwards; each page has its own Show Grid property."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Decorations", "BalloonArrow", "BalloonArrow", App::ParamInfo::Int, 0)
        .setTitle("Balloon Arrow")
        .setDoc("Arrowhead at the end of a new balloon's leader line, as an index\n"
"into the list of arrow styles. Applies to balloons created\n"
"afterwards."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Decorations", "BalloonShape", "BalloonShape", App::ParamInfo::Int, 0)
        .setTitle("Balloon Shape")
        .setDoc("Shape of a new balloon: 0 circular, 1 none, 2 triangle, 3\n"
"inspection, 4 hexagon, 5 square, 6 rectangle, 7 line. Applies to\n"
"balloons created afterwards."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Decorations", "CenterMarkScale", "CenterMarkScale", App::ParamInfo::Float, 0.5)
        .setTitle("Center Mark Scale")
        .setDoc("Size of the centre marks of arcs and circles in a new view, as a\n"
"factor. Applies to views created afterwards."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Decorations", "CosmoCLExtend", "CosmoCLExtend", App::ParamInfo::Float, 3.0)
        .setTitle("Cosmo CLExtend")
        .setDoc("Distance in mm by which a new cosmetic centre line extends beyond\n"
"the geometry it is drawn on."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Decorations", "CutSurfaceDisplay", "CutSurfaceDisplay", App::ParamInfo::Int, 2)
        .setTitle("Cut Surface Display")
        .setDoc("How a new section shows its cut surface: 0 hidden, 1 solid colour,\n"
"2 SVG hatch, 3 PAT hatch. Applies to sections created afterwards."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Decorations", "MattingStyle", "MattingStyle", App::ParamInfo::Int, 0)
        .setTitle("Matting Style")
        .setDoc("Outline of detail views and of their highlight in the source view:\n"
"0 circle, 1 square. Takes effect when detail views are recomputed."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Decorations", "MaxSVGTile", "MaxSVGTile", App::ParamInfo::Int, 10000)
        .setTitle("Max SVGTile")
        .setDoc("Largest number of SVG tiles used to hatch one face. 1 to 1000000.\n"
"A limit that keeps a very fine hatch from freezing the program."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Decorations", "PrintCenterMarks", "PrintCenterMarks", App::ParamInfo::Bool, false)
        .setTitle("Print Center Marks")
        .setDoc("Include centre marks when a page is printed or exported. Takes\n"
"effect at the next print or redraw."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Decorations", "PyramidOrtho", "PyramidOrtho", App::ParamInfo::Bool, true)
        .setTitle("Pyramid Ortho")
        .setDoc("Keep a filled-triangle balloon end symbol upright instead of\n"
"turning it with the leader line. Takes effect when balloons are\n"
"redrawn."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Decorations", "SectionLineMarks", "SectionLineMarks", App::ParamInfo::Bool, true)
        .setTitle("Section Line Marks")
        .setDoc("New views show marks where the section line of a complex section\n"
"changes direction. Applies to views created afterwards."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Decorations", "ShowCenterMarks", "ShowCenterMarks", App::ParamInfo::Bool, false)
        .setTitle("Show Center Marks")
        .setDoc("New views show centre marks on arcs and circles. Applies to views\n"
"created afterwards."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Decorations", "SvgOverlapFactor", "SvgOverlapFactor", App::ParamInfo::Float, 1.25)
        .setTitle("Svg Overlap Factor")
        .setDoc("How far the tiled SVG hatch reaches beyond the face it fills, as a\n"
"factor of the face size. Raise it if a hatch leaves gaps at the\n"
"edge of a face."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Decorations", "SymbolFactor", "SymbolFactor", App::ParamInfo::Float, 1.25)
        .setTitle("Symbol Factor")
        .setDoc("Size factor for welding symbols. Takes effect when welding symbols\n"
"are redrawn."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Dimensions", "AltDecimals", "AltDecimals", App::ParamInfo::Int, 2)
        .setTitle("Alt Decimals")
        .setDoc("Number of decimals in dimension values when Use Global Decimals is\n"
"off. Takes effect when dimensions are recomputed."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Dimensions", "ArrowStyle", "ArrowStyle", App::ParamInfo::Int, 0)
        .setTitle("Arrow Style")
        .setDoc("Arrowhead style for dimensions, as an index into the list of arrow\n"
"styles. Takes effect when dimensions are redrawn."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Dimensions", "AutoCorrectRefs", "AutoCorrectRefs", App::ParamInfo::Bool, true)
        .setTitle("Auto Correct Refs")
        .setDoc("When the geometry a dimension refers to has changed, try to find\n"
"the matching geometry again. Read each time a dimension is\n"
"recomputed."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Dimensions", "BalloonKink", "BalloonKink", App::ParamInfo::Float, 5.0)
        .setTitle("Balloon Kink")
        .setDoc("Length in mm of the short segment between a new balloon and the\n"
"bend of its leader line. Applies to balloons created afterwards."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Dimensions", "GapASME", "GapASME", App::ParamInfo::Float, 0.0)
        .setTitle("Gap ASME")
        .setDoc("Gap between the measured point and the start of the extension line\n"
"for ASME dimensions, as a factor. Applies to dimensions created\n"
"afterwards."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Dimensions", "GapISO", "GapISO", App::ParamInfo::Float, 0.0)
        .setTitle("Gap ISO")
        .setDoc("Gap between the measured point and the start of the extension line\n"
"for ISO dimensions, as a factor. Applies to dimensions created\n"
"afterwards."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Dimensions", "ShowUnits", "ShowUnits", App::ParamInfo::Bool, false)
        .setTitle("Show Units")
        .setDoc("Append the unit to dimension values. Takes effect when dimensions\n"
"are recomputed."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Dimensions", "SnapDimensions", "SnapDimensions", App::ParamInfo::Bool, true)
        .setTitle("Snap Dimensions")
        .setDoc("The text of a new straight dimension snaps, while dragged, to the middle of its line and into line with parallel dimensions. Sets each new dimension's Allow Snap; hold Alt while dragging to place the text freely."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Dimensions", "SnapDimensionsChainFactor", "SnapDimensionsChainFactor", App::ParamInfo::Float, 0.2)
        .setTitle("Dimension Chain Snapping Factor")
        .setDoc("How close a dragged dimension text must come to lining up with a parallel dimension, or to one stacking distance from it, before it snaps there, as a fraction of the stacking distance. 0 to 1; read during each drag."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Dimensions", "SnapDimensionsTextFactor", "SnapDimensionsTextFactor", App::ParamInfo::Float, 0.4)
        .setTitle("Dimension Text Snapping Factor")
        .setDoc("How close a dragged dimension text must come to the middle of its line before it snaps there, as a fraction of the stacking distance. 0 to 1; read during each drag."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Dimensions", "SymbolSize", "SymbolSize", App::ParamInfo::Float, 64.0)
        .setTitle("Symbol Size")
        .setDoc("Nominal size of the welding symbol pictures; the supplied symbols\n"
"are drawn at 64. Change only for a symbol set drawn at another\n"
"size."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Dimensions", "TileTextAdjust", "TileTextAdjust", App::ParamInfo::Float, 0.75)
        .setTitle("Tile Text Adjust")
        .setDoc("Text size of a new welding symbol relative to the dimension font\n"
"size. Applies to welding symbols created afterwards."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Dimensions", "TolSizeAdjust", "TolSizeAdjust", App::ParamInfo::Float, 0.5)
        .setTitle("Tol Size Adjust")
        .setDoc("Size of tolerance text relative to the dimension text. Takes\n"
"effect when dimensions are redrawn."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Dimensions", "UseGlobalDecimals", "UseGlobalDecimals", App::ParamInfo::Bool, true)
        .setTitle("Use Global Decimals")
        .setDoc("Show dimension values with the number of decimals set for the\n"
"whole program. Off uses the alternate decimals instead."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Dimensions", "formatSpec", "formatSpec", App::ParamInfo::String, "%.2w")
        .setTitle("Format Spec")
        .setDoc("Format of dimension values when global decimals are not used, in\n"
"printf style, for example %.2f; with w in place of f trailing\n"
"zeros are dropped."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/dimensioning", "SingleDimensioningTool", "SingleDimensioningTool", App::ParamInfo::Bool, true)
        .setTitle("Single Dimensioning Tool")
        .setDoc("Show the Dimension tool on the toolbar, which makes whichever dimension fits what you pick. Alone, it is one button that also holds every other dimension tool in its list, showing the last one used. With Separated Dimensioning Tools on too, it is a button of its own. Takes effect when the workbench is activated again."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/dimensioning", "SeparatedDimensioningTools", "SeparatedDimensioningTools", App::ParamInfo::Bool, false)
        .setTitle("Separated Dimensioning Tools")
        .setDoc("Show a button for each kind of dimension -- length, horizontal, radius and the others -- on the toolbar, rather than one button holding them all. Takes effect when the workbench is activated again."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/dimensioning", "DimensioningDiameter", "DimensioningDiameter", App::ParamInfo::Bool, true)
        .setTitle("Dimensioning Diameter")
        .setDoc("The Dimension tool may give a circle or an arc a diameter. With Dimensioning Radius also on, a circle gets a diameter and an arc a radius first, and M changes it."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/dimensioning", "DimensioningRadius", "DimensioningRadius", App::ParamInfo::Bool, true)
        .setTitle("Dimensioning Radius")
        .setDoc("The Dimension tool may give a circle or an arc a radius. With Dimensioning Diameter also on, a circle gets a diameter and an arc a radius first, and M changes it."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw", "ContinuousCreationMode", "ContinuousCreationMode", App::ParamInfo::Bool, true)
        .setTitle("Continuous Creation Mode")
        .setDoc("After the Dimension tool places a dimension it stays on for the next one, until Esc or the right button. Off, it ends after each."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/HLR", "HardHid", "HardHid", App::ParamInfo::Bool, false)
        .setTitle("Hard Hid")
        .setDoc("New views show hidden hard edges. Applies to views created\n"
"afterwards; each view has its own property."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/HLR", "IsoHid", "IsoHid", App::ParamInfo::Bool, false)
        .setTitle("Iso Hid")
        .setDoc("New views show hidden iso-parameter lines. Applies to views\n"
"created afterwards."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/HLR", "IsoViz", "IsoViz", App::ParamInfo::Bool, false)
        .setTitle("Iso Viz")
        .setDoc("New views show visible iso-parameter lines. Applies to views\n"
"created afterwards."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/HLR", "SeamHid", "SeamHid", App::ParamInfo::Bool, false)
        .setTitle("Seam Hid")
        .setDoc("New views show hidden seam lines. Applies to views created\n"
"afterwards."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/HLR", "SeamViz", "SeamViz", App::ParamInfo::Bool, false)
        .setTitle("Seam Viz")
        .setDoc("New views show visible seam lines. Applies to views created\n"
"afterwards."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/HLR", "SmoothHid", "SmoothHid", App::ParamInfo::Bool, false)
        .setTitle("Smooth Hid")
        .setDoc("New views show hidden smooth edges, where faces meet tangentially.\n"
"Applies to views created afterwards."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/HLR", "SmoothViz", "SmoothViz", App::ParamInfo::Bool, true)
        .setTitle("Smooth Viz")
        .setDoc("New views show visible smooth edges, where faces meet\n"
"tangentially. Applies to views created afterwards."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/PAT", "GeomWeight", "GeomWeight", App::ParamInfo::Float, 0.1)
        .setTitle("Geom Weight")
        .setDoc("Line width of the PAT hatch on the cut surface of a new section.\n"
"Applies to sections created afterwards."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/PAT", "MaxSeg", "MaxSeg", App::ParamInfo::Int, 10000)
        .setTitle("Max Seg")
        .setDoc("Largest number of line segments used to draw the PAT hatch of one\n"
"face. 1 to 1000000. A limit that keeps a very fine hatch from\n"
"freezing the program."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/PAT", "NamePattern", "NamePattern", App::ParamInfo::String, "Diamond")
        .setTitle("Name Pattern")
        .setDoc("Name of the pattern, within the PAT file, used for new geometric\n"
"hatches. Applies to hatches created afterwards."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Colors", "ClearFace", "ClearFace", App::ParamInfo::Bool, false)
        .setTitle("Clear Face")
        .setDoc("Faces of new views are transparent instead of filled with the face\n"
"colour. Applies to views created afterwards."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Colors", "LightOnDark", "LightOnDark", App::ParamInfo::Bool, false)
        .setTitle("Light On Dark")
        .setDoc("Draw pages in light colours for a dark page background. Printing\n"
"and export always use the normal colours. Takes effect when a page\n"
"is redrawn."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Colors", "Monochrome", "Monochrome", App::ParamInfo::Bool, false)
        .setTitle("Monochrome")
        .setDoc("With Light on dark, draw everything in the single light text\n"
"colour instead of lightened colours. Takes effect when a page is\n"
"redrawn."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Labels", "LabelFont", "LabelFont", App::ParamInfo::String, "osifont")
        .setTitle("Label font")
        .setDoc("Font of view labels, and the font new dimensions, balloons and\n"
"annotations start with."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Labels", "LabelSize", "LabelSize", App::ParamInfo::Float, 2.5)
        .setTitle("Label size")
        .setDoc("Text size of view labels in mm, and the size new annotations start\n"
"with."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/LeaderLine", "AutoHorizontal", "AutoHorizontal", App::ParamInfo::Bool, true)
        .setTitle("Leader line auto horizontal")
        .setDoc("New leader lines end in a horizontal segment."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Rez", "Resolution", "Resolution", App::ParamInfo::Float, 10.0)
        .setTitle("Scene resolution")
        .setDoc("Scene units per millimetre of a drawing page. Read once when the\n"
"TechDraw user interface is loaded."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Tracker", "TrackerWeight", "TrackerWeight", App::ParamInfo::Float, 4.0)
        .setTitle("Tracker line width")
        .setDoc("Line width of the rubber band lines drawn while a tool tracks the\n"
"mouse on a page."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/debug", "allowCrazyEdge", "allowCrazyEdge", App::ParamInfo::Bool, false)
        .setTitle("Diagnostic: keep implausible edges in views")
        .setDoc("For diagnosing TechDraw views: keeps projected edges that look broken, not dropping them. Leave it off. Dropped are edges shorter than 0.00001 mm or longer than 10 m on the page and very stretched curves; on, they are drawn, often as stray lines. Hatch lines too."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/debug", "debugDetail", "debugDetail", App::ParamInfo::Bool, false)
        .setTitle("Diagnostic: write detail view shapes to files")
        .setDoc("For developers: writes a detail view's intermediate shapes to files as it recomputes. Leave it off. On, each recompute of a detail view writes BREP files whose names start with DVD into the current working folder, replacing the last ones."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/debug", "debugSection", "debugSection", App::ParamInfo::Bool, false)
        .setTitle("Diagnostic: write section view shapes to files")
        .setDoc("For developers: writes a section view's intermediate shapes to files as it recomputes. Leave it off. On, each recompute of a section view writes BREP files whose names start with DVS (DCS for a complex section) into the current working folder, replacing the last ones."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Colors", "PreSelectColor", "PreSelectColor", App::ParamInfo::Hex, 0x00000000)
        .setTitle("Preselection colour")
        .setDoc("Colour of what the pointer is over in a page view. 0, the value\n"
"while it is not set, follows the preselection colour of the 3D\n"
"view. Read at each hover.")
        .setProxy("Color")
        .setTransparency(false),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Colors", "SelectColor", "SelectColor", App::ParamInfo::Hex, 0x00000000)
        .setTitle("Selection colour")
        .setDoc("Colour of what is selected in a page view. 0, the value while it\n"
"is not set, follows the selection colour of the 3D view. Read at\n"
"each selection.")
        .setProxy("Color")
        .setTransparency(false),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Colors", "Background", "Background", App::ParamInfo::Hex, 0x707070FF)
        .setTitle("Page view background")
        .setDoc("Colour of the area around the sheet in a page view, where it does\n"
"not follow the 3D view (BackgroundAs3DView). Applies at once.")
        .setProxy("Color")
        .setTransparency(false),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Colors", "BackgroundAs3DView", "BackgroundAs3DView", App::ParamInfo::Bool, true)
        .setTitle("Page view background as the 3D view's")
        .setDoc("Draw the area around the sheet in a page view as the background\n"
"of the 3D view is drawn: its colour or its gradient, following the\n"
"theme. Off, it has the page view's own background colour. Applies\n"
"at once."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Colors", "CutSurfaceColor", "CutSurfaceColor", App::ParamInfo::Hex, 0xD3D3D3FF)
        .setTitle("Cut surface colour")
        .setDoc("Colour of the cut surface of new sections that show it as a solid\n"
"colour. Applies to sections created afterwards.")
        .setProxy("Color")
        .setTransparency(false),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Colors", "FaceColor", "FaceColor", App::ParamInfo::Hex, 0xFFFFFFFF)
        .setTitle("Face colour")
        .setDoc("Fill colour of the faces of new views. Applies to views created\n"
"afterwards; each view has its own Face Color property.")
        .setProxy("Color")
        .setTransparency(false),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Colors", "GeomHatch", "GeomHatch", App::ParamInfo::Hex, 0x000000FF)
        .setTitle("Geometric hatch colour")
        .setDoc("Line colour of new geometric (PAT) hatches; black unless you choose another. Applies to hatches created afterwards.")
        .setProxy("Color")
        .setTransparency(false),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Colors", "Hatch", "Hatch", App::ParamInfo::Hex, 0x000000FF)
        .setTitle("Hatch colour")
        .setDoc("Colour of new SVG hatches, and of the hatching of new sections; black unless you choose another. Applies to hatches created afterwards.")
        .setProxy("Color")
        .setTransparency(false),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Colors", "DimensionErrorColor", "DimensionErrorColor", App::ParamInfo::Hex, 0xE01B1BFF)
        .setTitle("Dimension error colour")
        .setDoc("Colour a dimension in error is drawn in: its last good drawing,\n"
"kept on the page for the user to repair or delete. Lightened on a\n"
"dark page like any colour, but never turned into the monochrome\n"
"text colour. Takes effect when the dimension is redrawn.")
        .setProxy("Color")
        .setTransparency(false),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Colors", "HiddenColor", "HiddenColor", App::ParamInfo::Hex, 0x000000FF)
        .setTitle("Hidden line colour")
        .setDoc("Colour of hidden lines. Takes effect when a view is redrawn.")
        .setProxy("Color")
        .setTransparency(false),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Colors", "LightTextColor", "LightTextColor", App::ParamInfo::Hex, 0xFFFFFFFF)
        .setTitle("Light text colour")
        .setDoc("The one colour everything is drawn in while Light on dark and\n"
"Monochrome are both on.")
        .setProxy("Color")
        .setTransparency(false),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Colors", "NormalColor", "NormalColor", App::ParamInfo::Hex, 0x000000FF)
        .setTitle("Normal colour")
        .setDoc("Colour of lines and text that are not selected, and the colour new\n"
"cosmetic lines and annotations start with.")
        .setProxy("Color")
        .setTransparency(false),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Colors", "PageColor", "PageColor", App::ParamInfo::Hex, 0xFFFFFFFF)
        .setTitle("Sheet colour")
        .setDoc("Colour of the sheet in a page view.")
        .setProxy("Color")
        .setTransparency(false),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Colors", "TemplateUnderlineColor", "TemplateUnderlineColor", App::ParamInfo::Hex, 0x0000FFFF)
        .setTitle("Template click box colour")
        .setDoc("Colour of the click boxes on the editable texts of a template.\n"
"Read when a template is loaded.")
        .setProxy("Color")
        .setTransparency(false),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Colors", "gridColor", "gridColor", App::ParamInfo::Hex, 0x000000FF)
        .setTitle("Grid colour")
        .setDoc("Colour of the page grid.")
        .setProxy("Color")
        .setTransparency(false),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Decorations", "BreaklineColor", "BreaklineColor", App::ParamInfo::Hex, 0x000000FF)
        .setTitle("Break line colour")
        .setDoc("Colour of the break lines of broken views.")
        .setProxy("Color")
        .setTransparency(false),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Decorations", "CenterColor", "CenterColor", App::ParamInfo::Hex, 0x000000FF)
        .setTitle("Centre line colour")
        .setDoc("Colour of centre lines and centre marks.")
        .setProxy("Color")
        .setTransparency(false),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Decorations", "HighlightColor", "HighlightColor", App::ParamInfo::Hex, 0x000000FF)
        .setTitle("Detail highlight colour")
        .setDoc("Colour of the detail highlight in new views. Applies to views\n"
"created afterwards.")
        .setProxy("Color")
        .setTransparency(false),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Decorations", "SectionColor", "SectionColor", App::ParamInfo::Hex, 0x000000FF)
        .setTitle("Section line colour")
        .setDoc("Colour of section lines.")
        .setProxy("Color")
        .setTransparency(false),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Decorations", "VertexColor", "VertexColor", App::ParamInfo::Hex, 0x000000FF)
        .setTitle("Vertex colour")
        .setDoc("Colour of vertex dots, and the colour new cosmetic vertices start\n"
"with.")
        .setProxy("Color")
        .setTransparency(false),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Dimensions", "DimensionColor", "Color", App::ParamInfo::Hex, 0x000000FF)
        .setTitle("Dimension colour")
        .setDoc("Colour of dimensions and balloons.")
        .setProxy("Color")
        .setTransparency(false),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/LeaderLine", "LeaderLineColor", "Color", App::ParamInfo::Hex, 0x000000FF)
        .setTitle("Leader line colour")
        .setDoc("Colour of leader lines; new leaders and rich annotations start\n"
"with it.")
        .setProxy("Color")
        .setTransparency(false),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Tracker", "TrackerColor", "TrackerColor", App::ParamInfo::Hex, 0xFF0000FF)
        .setTitle("Tracker colour")
        .setDoc("Colour of the rubber band lines drawn while a tool tracks the\n"
"mouse on a page.")
        .setProxy("Color")
        .setTransparency(false),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Decorations", "LineGroup", "LineGroup", App::ParamInfo::Int, 2)
        .setTitle("Line group")
        .setDoc("The set of line widths new drawing objects start with, named by its thick line: FC 0.50mm (the default) draws visible edges 0.50, dimensions and hidden lines 0.25, text and symbols 0.35 mm. Pick a heavier group, FC 0.70mm, for A1 and A0 sheets. Drawings keep their widths."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Decorations", "LineStyleCenter", "LineStyleCenter", App::ParamInfo::Int, 4)
        .setTitle("Centre line style")
        .setDoc("Line style of centre lines, as an index into the lines of the\n"
"active line standard, counted from 0. Takes effect when views are\n"
"redrawn."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Decorations", "LineStyleHidden", "LineStyleHidden", App::ParamInfo::Int, 1)
        .setTitle("Hidden line style")
        .setDoc("Line style of hidden lines, as an index into the lines of the\n"
"active line standard, counted from 0. Takes effect when views are\n"
"redrawn."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Decorations", "LineStyleBreak", "LineStyleBreak", App::ParamInfo::Int, 0)
        .setTitle("Break line style")
        .setDoc("Line style of the break lines of new broken views, as an index\n"
"into the lines of the active line standard, counted from 0.\n"
"Applies to views created afterwards."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Decorations", "BreakType", "BreakType", App::ParamInfo::Int, 2)
        .setTitle("Break type")
        .setDoc("How breaks are drawn in new broken views: 0 not at all, 1 zig-zag,\n"
"2 simple. Applies to views created afterwards."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Decorations", "LineStyleSection", "LineStyleSection", App::ParamInfo::Int, 3)
        .setTitle("Section line style")
        .setDoc("Line style of the section line of new views, as an index into the\n"
"lines of the active line standard, counted from 0. Applies to\n"
"views created afterwards."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Decorations", "HighlightStyle", "HighlightStyle", App::ParamInfo::Int, 2)
        .setTitle("Detail highlight style")
        .setDoc("Line style of the detail highlight in new views: the number of a line of the active line standard, counted from 1. Applies to views created afterwards."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Decorations", "CenterLine", "CenterLine", App::ParamInfo::Int, 2)
        .setTitle("Centre line pen style")
        .setDoc("Pen style of centre line items: 1 solid, 2 dashed, 3 dotted, 4\n"
"dash-dot, 5 dash-dot-dot. Read as each centre line item is made."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "HiddenLine", "HiddenLine", App::ParamInfo::Int, 0)
        .setTitle("Hidden edge pen style")
        .setDoc("Pen style of an edge marked hidden: 0 solid, 1 dashed, 2 dotted, 3\n"
"dash-dot, 4 dash-dot-dot. Read when an edge is marked hidden."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "EdgeCapStyle", "EdgeCapStyle", App::ParamInfo::Int, 0)
        .setTitle("Line end shape")
        .setDoc("Shape of line ends: 0 round, 1 square, 2 flat. Flat or square ends\n"
"suit drawings printed 1:1 as cutting guides. Read as pens are\n"
"made."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Standards", "LineStandard", "LineStandard", App::ParamInfo::Int, 1)
        .setTitle("Line standard")
        .setDoc("Line standard in use, as an index into the standards found in the\n"
"line definition folder. Read each time line definitions are\n"
"loaded."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Standards", "SectionLineStandard", "SectionLineStandard", App::ParamInfo::Int, 1)
        .setTitle("Section line standard")
        .setDoc("Where the arrows and letters of a section line sit: 0 as ANSI and\n"
"ASME have them, 1 as ISO has them. Read each time a section line\n"
"is drawn."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/HLR", "IsoCount", "IsoCount", App::ParamInfo::Int, 0)
        .setTitle("Iso-parameter line count")
        .setDoc("Number of iso-parameter lines per face in new views. Applies to\n"
"views created afterwards."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "CoarseView", "CoarseView", App::ParamInfo::Bool, false)
        .setTitle("Use polygon approximation")
        .setDoc("New views use the fast polygon approximation for hidden lines:\n"
"quicker, but curves become short straight segments and faces are\n"
"not found. Applies to views created afterwards; each view has its\n"
"own Coarse View property."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Dimensions", "LineSpacingFactorISO", "LineSpacingFactorISO", App::ParamInfo::Float, 2.0)
        .setTitle("Line spacing, ISO")
        .setDoc("Space between the dimension line and the text of new ISO\n"
"dimensions, as a multiple of the line width. Applies to dimensions\n"
"created afterwards."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "SectionUpdateDelay", "SectionUpdateDelay", App::ParamInfo::Int, 300)
        .setTitle("Section update delay")
        .setDoc("Time in milliseconds between a change in the section view dialog\n"
"and the update of the section while live update is on. At least\n"
"100."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Dimensions", "ArrowSize", "ArrowSize", App::ParamInfo::Float, 1.5)
        .setTitle("Arrow size")
        .setDoc("Size in mm of dimension arrowheads. Applies to dimensions created\n"
"afterwards; each dimension has its own Arrow Size property."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Dimensions", "FontSize", "FontSize", App::ParamInfo::Float, 2.5)
        .setTitle("Dimension font size")
        .setDoc("Text size in mm of dimensions and of other annotation text that\n"
"follows it. Applies to dimensions created afterwards."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Dimensions", "DiameterSymbol", "DiameterSymbol", App::ParamInfo::String, "\342\214\200")
        .setTitle("Diameter symbol")
        .setDoc("Character placed in front of the value of new diameter dimensions, by default the diameter sign. It is written into a dimension's Format Spec when the dimension is made or its Type changes, so existing dimensions keep theirs."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Dimensions", "StandardAndStyle", "StandardAndStyle", App::ParamInfo::Int, 0)
        .setTitle("Dimension standard and style")
        .setDoc("Standard and text placement of new dimensions: 0 ISO oriented, 1\n"
"ISO referencing, 2 ASME inlined, 3 ASME referencing. Applies to\n"
"dimensions created afterwards."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Files", "TemplateFile", "TemplateFile", App::ParamInfo::String, "")
        .setTitle("Template file")
        .setDoc("Template of a new page. Empty uses A4_LandscapeTD.svg, supplied\n"
"with the program."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Files", "TemplateDir", "TemplateDir", App::ParamInfo::String, "")
        .setTitle("Template folder")
        .setDoc("Folder the template chooser opens in. Empty uses the one supplied\n"
"with the program."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Files", "LineGroupFile", "LineGroupFile", App::ParamInfo::String, "")
        .setTitle("Line group file")
        .setDoc("File of line groups -- sets of line widths. Empty uses the one\n"
"supplied with the program."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Files", "FileHatch", "FileHatch", App::ParamInfo::String, "")
        .setTitle("Hatch file")
        .setDoc("SVG file new hatches take their pattern from. Empty uses\n"
"simple.svg, supplied with the program."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Files", "WeldingDir", "WeldingDir", App::ParamInfo::String, "")
        .setTitle("Welding symbol folder")
        .setDoc("Folder of welding symbols. Empty uses the AWS symbols supplied\n"
"with the program."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Files", "LineDefLocation", "LineDefLocation", App::ParamInfo::String, "")
        .setTitle("Line definition folder")
        .setDoc("Folder of the line standard definitions. Empty uses the one\n"
"supplied with the program."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Files", "LineElementLocation", "LineElementLocation", App::ParamInfo::String, "")
        .setTitle("Line element folder")
        .setDoc("Folder of the line element definitions of the line standards.\n"
"Empty uses the one supplied with the program."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/PAT", "FilePattern", "FilePattern", App::ParamInfo::String, "")
        .setTitle("PAT file")
        .setDoc("PAT file new geometric hatches take their pattern from. Empty uses\n"
"FCPAT.pat, supplied with the program."),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/Colors", "TileColor", "TileColor", App::ParamInfo::Hex, 0x000000FF)
        .setTitle("Welding symbol tile colour")
        .setDoc("Colour the tiles of a welding symbol are drawn in. On no page.\n"
"Takes effect when a tile is next drawn.")
        .setProxy("Color")
        .setTransparency(false),
    App::ParamInfo("TechDraw", "TechDrawParams", "User parameter:BaseApp/Preferences/Mod/TechDraw/General", "SectionLiveUpdate", "SectionLiveUpdate", App::ParamInfo::Bool, true)
        .setTitle("Section task: live update")
        .setDoc("'Live update' of the section view task was last checked: the\n"
"section follows each change in the task at once. Stored when the\n"
"box is clicked."),
}, [] { (void)instance(); }, false);

// Auto generated code (Tools/params_utils.py:define)
static const Base::SessionOnlyParameter _TechDrawParamsSessionOnlyCenterLineStyle(
    "User parameter:BaseApp/Preferences/Mod/TechDraw/Decorations", "FCInt", "CenterLineStyle");

// Auto generated code (Tools/params_utils.py:define)
ParameterGrp::handle TechDrawParams::getHandle() {
    return instance()->handle;
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docAllowPageOverride() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"When updating of drawings is switched off globally, let a page\n"
"whose Keep Updated property is on update anyway. Read each time a\n"
"page decides whether to update.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getAllowPageOverride() {
    return instance()->AllowPageOverride.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultAllowPageOverride() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setAllowPageOverride(const bool &v) {
    instance()->subHandles[0]->SetBool("AllowPageOverride",v);
    instance()->AllowPageOverride = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeAllowPageOverride() {
    instance()->subHandles[0]->RemoveBool("AllowPageOverride");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docAutoDist() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"New projection groups position their secondary views\n"
"automatically. Applies to groups created afterwards; each group\n"
"has its own AutoDistribute property.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getAutoDist() {
    return instance()->AutoDist.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultAutoDist() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setAutoDist(const bool &v) {
    instance()->subHandles[0]->SetBool("AutoDist",v);
    instance()->AutoDist = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeAutoDist() {
    instance()->subHandles[0]->RemoveBool("AutoDist");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docDefaultScale() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Scale of a new drawing page. Applies to pages created afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
double TechDrawParams::getDefaultScale() {
    return instance()->DefaultScale.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & TechDrawParams::defaultDefaultScale() {
    const static double def = 1.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setDefaultScale(const double &v) {
    instance()->subHandles[0]->SetFloat("DefaultScale",v);
    instance()->DefaultScale = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeDefaultScale() {
    instance()->subHandles[0]->RemoveFloat("DefaultScale");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docDefaultScaleType() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Scale type of a new view: 0 Page (follow the page scale), 1\n"
"Automatic (fit the page), 2 Custom. Applies to views created\n"
"afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
long TechDrawParams::getDefaultScaleType() {
    return instance()->DefaultScaleType.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & TechDrawParams::defaultDefaultScaleType() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setDefaultScaleType(const long &v) {
    instance()->subHandles[0]->SetInt("DefaultScaleType",v);
    instance()->DefaultScaleType = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeDefaultScaleType() {
    instance()->subHandles[0]->RemoveInt("DefaultScaleType");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docDefaultViewScale() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Scale of a new view whose scale type is Custom. Applies to views\n"
"created afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
double TechDrawParams::getDefaultViewScale() {
    return instance()->DefaultViewScale.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & TechDrawParams::defaultDefaultViewScale() {
    const static double def = 1.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setDefaultViewScale(const double &v) {
    instance()->subHandles[0]->SetFloat("DefaultViewScale",v);
    instance()->DefaultViewScale = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeDefaultViewScale() {
    instance()->subHandles[0]->RemoveFloat("DefaultViewScale");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docDrawFaceEdges() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Draw the outline of each detected face in addition to its fill.\n"
"Takes effect when a view is redrawn.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getDrawFaceEdges() {
    return instance()->DrawFaceEdges.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultDrawFaceEdges() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setDrawFaceEdges(const bool &v) {
    instance()->subHandles[0]->SetBool("DrawFaceEdges",v);
    instance()->DrawFaceEdges = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeDrawFaceEdges() {
    instance()->subHandles[0]->RemoveBool("DrawFaceEdges");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docEdgePickRadius() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"How far from an edge or a vertex of a drawing page, in screen pixels, the pointer still highlights and picks it. The same at any zoom: zoom in to tell apart edges that lie close together on the paper. Larger makes edges and vertices easier to hit but may catch a neighbouring one; 5 matches the 3D view's pick radius. Range 1 to 50. Applies to pages drawn afterwards. Replaces Edge Fuzz, which was a width on the paper: a stored Edge Fuzz is converted once.");
}

// Auto generated code (Tools/params_utils.py:define)
double TechDrawParams::getEdgePickRadius() {
    return instance()->EdgePickRadius.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & TechDrawParams::defaultEdgePickRadius() {
    const static double def = 5.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setEdgePickRadius(const double &v) {
    instance()->subHandles[0]->SetFloat("EdgePickRadius",v);
    instance()->EdgePickRadius = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeEdgePickRadius() {
    instance()->subHandles[0]->RemoveFloat("EdgePickRadius");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docFixColorAlphaOnLoad() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"When opening a document, read colours stored with zero opacity as\n"
"opaque; older files saved an unused transparency of 0. Applies to\n"
"documents opened afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getFixColorAlphaOnLoad() {
    return instance()->FixColorAlphaOnLoad.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultFixColorAlphaOnLoad() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setFixColorAlphaOnLoad(const bool &v) {
    instance()->subHandles[0]->SetBool("FixColorAlphaOnLoad",v);
    instance()->FixColorAlphaOnLoad = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeFixColorAlphaOnLoad() {
    instance()->subHandles[0]->RemoveBool("FixColorAlphaOnLoad");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docFocusDistance() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Focus distance of a new perspective view. Applies to views created\n"
"afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
double TechDrawParams::getFocusDistance() {
    return instance()->FocusDistance.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & TechDrawParams::defaultFocusDistance() {
    const static double def = 100.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setFocusDistance(const double &v) {
    instance()->subHandles[0]->SetFloat("FocusDistance",v);
    instance()->FocusDistance = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeFocusDistance() {
    instance()->subHandles[0]->RemoveFloat("FocusDistance");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docGlobalUpdateDrawings() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Keep all drawing pages in step with the 3D model. Off stops pages\n"
"updating unless page override is allowed. Read each time a page\n"
"decides whether to update.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getGlobalUpdateDrawings() {
    return instance()->GlobalUpdateDrawings.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultGlobalUpdateDrawings() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setGlobalUpdateDrawings(const bool &v) {
    instance()->subHandles[0]->SetBool("GlobalUpdateDrawings",v);
    instance()->GlobalUpdateDrawings = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeGlobalUpdateDrawings() {
    instance()->subHandles[0]->RemoveBool("GlobalUpdateDrawings");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docHandleFaces() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Find the faces of each view, needed for hatching and face colours.\n"
"Off is faster. Takes effect when a view is recomputed.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getHandleFaces() {
    return instance()->HandleFaces.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultHandleFaces() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setHandleFaces(const bool &v) {
    instance()->subHandles[0]->SetBool("HandleFaces",v);
    instance()->HandleFaces = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeHandleFaces() {
    instance()->subHandles[0]->RemoveBool("HandleFaces");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docHidePageScrollBars() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Hide the scroll bars of a page view. Off, the page shows thin bars\n"
"laid over it, clear of the overlay panels, while it scrolls or the\n"
"pointer is near them. The page still pans with the mouse, the wheel\n"
"and the keys. Applies at once to open pages.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getHidePageScrollBars() {
    return instance()->HidePageScrollBars.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultHidePageScrollBars() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setHidePageScrollBars(const bool &v) {
    instance()->subHandles[0]->SetBool("HidePageScrollBars",v);
    instance()->HidePageScrollBars = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeHidePageScrollBars() {
    instance()->subHandles[0]->RemoveBool("HidePageScrollBars");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docKbPan() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Direction of horizontal movement of a drawing page with the arrow\n"
"keys: 1 normal, -1 reversed (used as a multiplier). Read when a\n"
"page view is opened.");
}

// Auto generated code (Tools/params_utils.py:define)
long TechDrawParams::getKbPan() {
    return instance()->KbPan.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & TechDrawParams::defaultKbPan() {
    const static long def = 1;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setKbPan(const long &v) {
    instance()->subHandles[0]->SetInt("KbPan",v);
    instance()->KbPan = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeKbPan() {
    instance()->subHandles[0]->RemoveInt("KbPan");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docKbScroll() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Direction of vertical movement of a drawing page with the arrow\n"
"keys: 1 normal, -1 reversed. Read when a page view is opened.");
}

// Auto generated code (Tools/params_utils.py:define)
long TechDrawParams::getKbScroll() {
    return instance()->KbScroll.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & TechDrawParams::defaultKbScroll() {
    const static long def = 1;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setKbScroll(const long &v) {
    instance()->subHandles[0]->SetInt("KbScroll",v);
    instance()->KbScroll = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeKbScroll() {
    instance()->subHandles[0]->RemoveInt("KbScroll");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docKeepPagesUpToDate() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"New pages keep themselves in step with the model. Applies to pages\n"
"created afterwards; each page has its own Keep Updated property.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getKeepPagesUpToDate() {
    return instance()->KeepPagesUpToDate.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultKeepPagesUpToDate() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setKeepPagesUpToDate(const bool &v) {
    instance()->subHandles[0]->SetBool("KeepPagesUpToDate",v);
    instance()->KeepPagesUpToDate = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeKeepPagesUpToDate() {
    instance()->subHandles[0]->RemoveBool("KeepPagesUpToDate");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docMarkPickRadius() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"How far from a centre mark's cross, in screen pixels, the pointer still highlights and picks it. The same at any zoom. Larger makes marks easier to hit but may cover what lies next to them. Range 1 to 50. Applies to pages drawn afterwards. Replaces Mark Fuzz, which was a width on the paper: a stored Mark Fuzz is converted once.");
}

// Auto generated code (Tools/params_utils.py:define)
double TechDrawParams::getMarkPickRadius() {
    return instance()->MarkPickRadius.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & TechDrawParams::defaultMarkPickRadius() {
    const static double def = 5.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setMarkPickRadius(const double &v) {
    instance()->subHandles[0]->SetFloat("MarkPickRadius",v);
    instance()->MarkPickRadius = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeMarkPickRadius() {
    instance()->subHandles[0]->RemoveFloat("MarkPickRadius");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docPageActivatesWorkbench() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Working on a drawing page brings up the TechDraw workbench, and any\n"
"other view brings back the workbench used there before, also side by\n"
"side in one tab. Nothing changes during an edit, with a task panel\n"
"open or while a tool runs. Off, the workbench stays as you set it.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getPageActivatesWorkbench() {
    return instance()->PageActivatesWorkbench.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultPageActivatesWorkbench() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setPageActivatesWorkbench(const bool &v) {
    instance()->subHandles[0]->SetBool("PageActivatesWorkbench",v);
    instance()->PageActivatesWorkbench = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removePageActivatesWorkbench() {
    instance()->subHandles[0]->RemoveBool("PageActivatesWorkbench");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docPickByKind() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"When several things lie under the pointer on a page, highlights and picks a point first (vertex, cosmetic vertex or centre mark), then an edge, then a leader line or arrow, then a label (dimension text, balloon or annotation), then a face; the nearest of one kind. A label over an edge is then grabbed beside the edge, not on it. Turn off to pick what is drawn on top. Applies at once.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getPickByKind() {
    return instance()->PickByKind.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultPickByKind() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setPickByKind(const bool &v) {
    instance()->subHandles[0]->SetBool("PickByKind",v);
    instance()->PickByKind = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removePickByKind() {
    instance()->subHandles[0]->RemoveBool("PickByKind");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docNewFaceFinder() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Use the newer algorithm to find the faces of a view. Takes effect\n"
"when a view is recomputed.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getNewFaceFinder() {
    return instance()->NewFaceFinder.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultNewFaceFinder() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setNewFaceFinder(const bool &v) {
    instance()->subHandles[0]->SetBool("NewFaceFinder",v);
    instance()->NewFaceFinder = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeNewFaceFinder() {
    instance()->subHandles[0]->RemoveBool("NewFaceFinder");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docPageRendererVg() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Draws drawing pages with the 3D view's renderer. Pages with many views pan and zoom faster with this on. Turn it off if a page looks wrong with it on. Applies at once to open pages.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getPageRendererVg() {
    return instance()->PageRendererVg.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultPageRendererVg() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setPageRendererVg(const bool &v) {
    instance()->subHandles[0]->SetBool("PageRendererVg",v);
    instance()->PageRendererVg = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removePageRendererVg() {
    instance()->subHandles[0]->RemoveBool("PageRendererVg");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docPageRendererVgComposite() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Shows pages drawn with 'Draw Pages with the 3D Renderer' straight in the page window. Off, each picture is copied into the window first, which is slower and looks the same. Turn it off only if such a page shows blank or garbled. Applies at once.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getPageRendererVgComposite() {
    return instance()->PageRendererVgComposite.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultPageRendererVgComposite() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setPageRendererVgComposite(const bool &v) {
    instance()->subHandles[0]->SetBool("PageRendererVgComposite",v);
    instance()->PageRendererVgComposite = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removePageRendererVgComposite() {
    instance()->subHandles[0]->RemoveBool("PageRendererVgComposite");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docPageRendererVgVerify() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"For testing the page renderer: also draws TechDraw pages the usual way, on top of it. Leave it off. On, while the 'Draw Pages with the 3D Renderer' setting is on, any difference between the two drawings shows on the page. Applies at once.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getPageRendererVgVerify() {
    return instance()->PageRendererVgVerify.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultPageRendererVgVerify() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setPageRendererVgVerify(const bool &v) {
    instance()->subHandles[0]->SetBool("PageRendererVgVerify",v);
    instance()->PageRendererVgVerify = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removePageRendererVgVerify() {
    instance()->subHandles[0]->RemoveBool("PageRendererVgVerify");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docPageRendererVgRoundLineWidth() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"On pages drawn with 'Draw Pages with the 3D Renderer', rounds each line's width down to a whole tenth of a millimetre (0.35 mm is drawn 0.3 mm), the way older TechDraw versions drew lines. Turn it on only to match drawings made that way. Off, each line is drawn at its set width. Applies at once to open pages.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getPageRendererVgRoundLineWidth() {
    return instance()->PageRendererVgRoundLineWidth.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultPageRendererVgRoundLineWidth() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setPageRendererVgRoundLineWidth(const bool &v) {
    instance()->subHandles[0]->SetBool("PageRendererVgRoundLineWidth",v);
    instance()->PageRendererVgRoundLineWidth = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removePageRendererVgRoundLineWidth() {
    instance()->subHandles[0]->RemoveBool("PageRendererVgRoundLineWidth");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docProjectionAngle() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Projection convention of new pages and projection groups: 0 first\n"
"angle, 1 third angle, 2 Page: a new projection group follows its\n"
"page, and a new page is first angle.");
}

// Auto generated code (Tools/params_utils.py:define)
long TechDrawParams::getProjectionAngle() {
    return instance()->ProjectionAngle.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & TechDrawParams::defaultProjectionAngle() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setProjectionAngle(const long &v) {
    instance()->subHandles[0]->SetInt("ProjectionAngle",v);
    instance()->ProjectionAngle = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeProjectionAngle() {
    instance()->subHandles[0]->RemoveInt("ProjectionAngle");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docrestoreCosmetic() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Read cosmetic vertices, edges and centre lines when a document is\n"
"opened. Off skips them, to open a file whose cosmetic data is\n"
"damaged.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getrestoreCosmetic() {
    return instance()->restoreCosmetic.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultrestoreCosmetic() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setrestoreCosmetic(const bool &v) {
    instance()->subHandles[0]->SetBool("restoreCosmetic",v);
    instance()->restoreCosmetic = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removerestoreCosmetic() {
    instance()->subHandles[0]->RemoveBool("restoreCosmetic");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docScrubCount() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Number of extra clean-up passes over the edges produced by hidden\n"
"line removal in a new view. Applies to views created afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
long TechDrawParams::getScrubCount() {
    return instance()->ScrubCount.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & TechDrawParams::defaultScrubCount() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setScrubCount(const long &v) {
    instance()->subHandles[0]->SetInt("ScrubCount",v);
    instance()->ScrubCount = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeScrubCount() {
    instance()->subHandles[0]->RemoveInt("ScrubCount");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docSectionFuseFirst() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"New section views fuse the source shapes into one before cutting.\n"
"Slower, but needed for some overlapping shapes. Applies to\n"
"sections created afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getSectionFuseFirst() {
    return instance()->SectionFuseFirst.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultSectionFuseFirst() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setSectionFuseFirst(const bool &v) {
    instance()->subHandles[0]->SetBool("SectionFuseFirst",v);
    instance()->SectionFuseFirst = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeSectionFuseFirst() {
    instance()->subHandles[0]->RemoveBool("SectionFuseFirst");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docSectionUsePreviousCut() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"A new section whose base view is itself a section cuts the already\n"
"cut shape instead of the original. Applies to sections created\n"
"afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getSectionUsePreviousCut() {
    return instance()->SectionUsePreviousCut.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultSectionUsePreviousCut() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setSectionUsePreviousCut(const bool &v) {
    instance()->subHandles[0]->SetBool("SectionUsePreviousCut",v);
    instance()->SectionUsePreviousCut = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeSectionUsePreviousCut() {
    instance()->subHandles[0]->RemoveBool("SectionUsePreviousCut");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docShadedUnderlayBackend() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Render the shaded picture under a view with the rendering backend;\n"
"off falls back to capturing it from the 3D view.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getShadedUnderlayBackend() {
    return instance()->ShadedUnderlayBackend.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultShadedUnderlayBackend() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setShadedUnderlayBackend(const bool &v) {
    instance()->subHandles[0]->SetBool("ShadedUnderlayBackend",v);
    instance()->ShadedUnderlayBackend = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeShadedUnderlayBackend() {
    instance()->subHandles[0]->RemoveBool("ShadedUnderlayBackend");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docShadedUnderlayMaxFaces() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Largest number of faces of a shape for which the shaded underlay\n"
"works out a colour per face; above it the shape gets one colour.");
}

// Auto generated code (Tools/params_utils.py:define)
long TechDrawParams::getShadedUnderlayMaxFaces() {
    return instance()->ShadedUnderlayMaxFaces.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & TechDrawParams::defaultShadedUnderlayMaxFaces() {
    const static long def = 5000;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setShadedUnderlayMaxFaces(const long &v) {
    instance()->subHandles[0]->SetInt("ShadedUnderlayMaxFaces",v);
    instance()->ShadedUnderlayMaxFaces = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeShadedUnderlayMaxFaces() {
    instance()->subHandles[0]->RemoveInt("ShadedUnderlayMaxFaces");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docShowDetailHighlight() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"New detail views show the highlight outline in their source view.\n"
"Applies to detail views created afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getShowDetailHighlight() {
    return instance()->ShowDetailHighlight.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultShowDetailHighlight() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setShowDetailHighlight(const bool &v) {
    instance()->subHandles[0]->SetBool("ShowDetailHighlight",v);
    instance()->ShowDetailHighlight = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeShowDetailHighlight() {
    instance()->subHandles[0]->RemoveBool("ShowDetailHighlight");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docShowDetailMatting() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"New detail views show the matting, the frame around the detail.\n"
"Applies to detail views created afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getShowDetailMatting() {
    return instance()->ShowDetailMatting.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultShowDetailMatting() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setShowDetailMatting(const bool &v) {
    instance()->subHandles[0]->SetBool("ShowDetailMatting",v);
    instance()->ShowDetailMatting = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeShowDetailMatting() {
    instance()->subHandles[0]->RemoveBool("ShowDetailMatting");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docShowSectionEdges() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Draw the edges of the cut surface in section views. Takes effect\n"
"when a section is redrawn.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getShowSectionEdges() {
    return instance()->ShowSectionEdges.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultShowSectionEdges() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setShowSectionEdges(const bool &v) {
    instance()->subHandles[0]->SetBool("ShowSectionEdges",v);
    instance()->ShowSectionEdges = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeShowSectionEdges() {
    instance()->subHandles[0]->RemoveBool("ShowSectionEdges");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docStoreProjectedGeometry() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Keep each view's projected geometry in the document so that\n"
"reopening it does not project again. Off makes pages rebuild when\n"
"opened and keeps files smaller.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getStoreProjectedGeometry() {
    return instance()->StoreProjectedGeometry.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultStoreProjectedGeometry() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setStoreProjectedGeometry(const bool &v) {
    instance()->subHandles[0]->SetBool("StoreProjectedGeometry",v);
    instance()->StoreProjectedGeometry = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeStoreProjectedGeometry() {
    instance()->subHandles[0]->RemoveBool("StoreProjectedGeometry");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docSnapLimitFactor() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"How close a dragged view must come to lining up with another view before it snaps into line, as a fraction of the other view's size (0.05: within 5 percent of its width or height). 0 to 1; raise it to snap from farther away. Read during each drag.");
}

// Auto generated code (Tools/params_utils.py:define)
double TechDrawParams::getSnapLimitFactor() {
    return instance()->SnapLimitFactor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & TechDrawParams::defaultSnapLimitFactor() {
    const static double def = 0.05;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setSnapLimitFactor(const double &v) {
    instance()->subHandles[0]->SetFloat("SnapLimitFactor",v);
    instance()->SnapLimitFactor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeSnapLimitFactor() {
    instance()->subHandles[0]->RemoveFloat("SnapLimitFactor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docSnapViews() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"A view dragged on the page snaps into line with another view, level or above it, and a section view onto the line from its base view. Hold Alt while dragging to place it freely. Read during each drag.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getSnapViews() {
    return instance()->SnapViews.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultSnapViews() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setSnapViews(const bool &v) {
    instance()->subHandles[0]->SetBool("SnapViews",v);
    instance()->SnapViews = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeSnapViews() {
    instance()->subHandles[0]->RemoveBool("SnapViews");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docTemplateDotSize() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Size in mm of the click boxes that mark the editable texts of a\n"
"page template. Takes effect when a template is loaded again.");
}

// Auto generated code (Tools/params_utils.py:define)
double TechDrawParams::getTemplateDotSize() {
    return instance()->TemplateDotSize.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & TechDrawParams::defaultTemplateDotSize() {
    const static double def = 5.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setTemplateDotSize(const double &v) {
    instance()->subHandles[0]->SetFloat("TemplateDotSize",v);
    instance()->TemplateDotSize = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeTemplateDotSize() {
    instance()->subHandles[0]->RemoveFloat("TemplateDotSize");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docVertexScale() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Size of vertex dots as a multiple of the visible line width.\n"
"Applies to views and cosmetic vertices created afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
double TechDrawParams::getVertexScale() {
    return instance()->VertexScale.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & TechDrawParams::defaultVertexScale() {
    const static double def = 3.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setVertexScale(const double &v) {
    instance()->subHandles[0]->SetFloat("VertexScale",v);
    instance()->VertexScale = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeVertexScale() {
    instance()->subHandles[0]->RemoveFloat("VertexScale");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docgridSpacing() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Spacing in mm of the grid on a new drawing page. Applies to pages\n"
"created afterwards; each page has its own Grid Spacing property.");
}

// Auto generated code (Tools/params_utils.py:define)
double TechDrawParams::getgridSpacing() {
    return instance()->gridSpacing.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & TechDrawParams::defaultgridSpacing() {
    const static double def = 10.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setgridSpacing(const double &v) {
    instance()->subHandles[0]->SetFloat("gridSpacing",v);
    instance()->gridSpacing = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removegridSpacing() {
    instance()->subHandles[0]->RemoveFloat("gridSpacing");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docmultiSelection() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Clicking adds to the selection without holding Ctrl. Applies at\n"
"once.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getmultiSelection() {
    return instance()->multiSelection.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultmultiSelection() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setmultiSelection(const bool &v) {
    instance()->subHandles[0]->SetBool("multiSelection",v);
    instance()->multiSelection = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removemultiSelection() {
    instance()->subHandles[0]->RemoveBool("multiSelection");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docshowGrid() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"New drawing pages show a grid. Applies to pages created\n"
"afterwards; each page has its own Show Grid property.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getshowGrid() {
    return instance()->showGrid.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultshowGrid() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setshowGrid(const bool &v) {
    instance()->subHandles[0]->SetBool("showGrid",v);
    instance()->showGrid = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeshowGrid() {
    instance()->subHandles[0]->RemoveBool("showGrid");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docBalloonArrow() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Arrowhead at the end of a new balloon's leader line, as an index\n"
"into the list of arrow styles. Applies to balloons created\n"
"afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
long TechDrawParams::getBalloonArrow() {
    return instance()->BalloonArrow.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & TechDrawParams::defaultBalloonArrow() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setBalloonArrow(const long &v) {
    instance()->subHandles[1]->SetInt("BalloonArrow",v);
    instance()->BalloonArrow = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeBalloonArrow() {
    instance()->subHandles[1]->RemoveInt("BalloonArrow");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docBalloonShape() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Shape of a new balloon: 0 circular, 1 none, 2 triangle, 3\n"
"inspection, 4 hexagon, 5 square, 6 rectangle, 7 line. Applies to\n"
"balloons created afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
long TechDrawParams::getBalloonShape() {
    return instance()->BalloonShape.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & TechDrawParams::defaultBalloonShape() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setBalloonShape(const long &v) {
    instance()->subHandles[1]->SetInt("BalloonShape",v);
    instance()->BalloonShape = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeBalloonShape() {
    instance()->subHandles[1]->RemoveInt("BalloonShape");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docCenterMarkScale() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Size of the centre marks of arcs and circles in a new view, as a\n"
"factor. Applies to views created afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
double TechDrawParams::getCenterMarkScale() {
    return instance()->CenterMarkScale.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & TechDrawParams::defaultCenterMarkScale() {
    const static double def = 0.5;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setCenterMarkScale(const double &v) {
    instance()->subHandles[1]->SetFloat("CenterMarkScale",v);
    instance()->CenterMarkScale = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeCenterMarkScale() {
    instance()->subHandles[1]->RemoveFloat("CenterMarkScale");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docCosmoCLExtend() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Distance in mm by which a new cosmetic centre line extends beyond\n"
"the geometry it is drawn on.");
}

// Auto generated code (Tools/params_utils.py:define)
double TechDrawParams::getCosmoCLExtend() {
    return instance()->CosmoCLExtend.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & TechDrawParams::defaultCosmoCLExtend() {
    const static double def = 3.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setCosmoCLExtend(const double &v) {
    instance()->subHandles[1]->SetFloat("CosmoCLExtend",v);
    instance()->CosmoCLExtend = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeCosmoCLExtend() {
    instance()->subHandles[1]->RemoveFloat("CosmoCLExtend");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docCutSurfaceDisplay() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"How a new section shows its cut surface: 0 hidden, 1 solid colour,\n"
"2 SVG hatch, 3 PAT hatch. Applies to sections created afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
long TechDrawParams::getCutSurfaceDisplay() {
    return instance()->CutSurfaceDisplay.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & TechDrawParams::defaultCutSurfaceDisplay() {
    const static long def = 2;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setCutSurfaceDisplay(const long &v) {
    instance()->subHandles[1]->SetInt("CutSurfaceDisplay",v);
    instance()->CutSurfaceDisplay = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeCutSurfaceDisplay() {
    instance()->subHandles[1]->RemoveInt("CutSurfaceDisplay");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docMattingStyle() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Outline of detail views and of their highlight in the source view:\n"
"0 circle, 1 square. Takes effect when detail views are recomputed.");
}

// Auto generated code (Tools/params_utils.py:define)
long TechDrawParams::getMattingStyle() {
    return instance()->MattingStyle.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & TechDrawParams::defaultMattingStyle() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setMattingStyle(const long &v) {
    instance()->subHandles[1]->SetInt("MattingStyle",v);
    instance()->MattingStyle = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeMattingStyle() {
    instance()->subHandles[1]->RemoveInt("MattingStyle");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docMaxSVGTile() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Largest number of SVG tiles used to hatch one face. 1 to 1000000.\n"
"A limit that keeps a very fine hatch from freezing the program.");
}

// Auto generated code (Tools/params_utils.py:define)
long TechDrawParams::getMaxSVGTile() {
    return instance()->MaxSVGTile.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & TechDrawParams::defaultMaxSVGTile() {
    const static long def = 10000;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setMaxSVGTile(const long &v) {
    instance()->subHandles[1]->SetInt("MaxSVGTile",v);
    instance()->MaxSVGTile = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeMaxSVGTile() {
    instance()->subHandles[1]->RemoveInt("MaxSVGTile");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docPrintCenterMarks() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Include centre marks when a page is printed or exported. Takes\n"
"effect at the next print or redraw.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getPrintCenterMarks() {
    return instance()->PrintCenterMarks.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultPrintCenterMarks() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setPrintCenterMarks(const bool &v) {
    instance()->subHandles[1]->SetBool("PrintCenterMarks",v);
    instance()->PrintCenterMarks = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removePrintCenterMarks() {
    instance()->subHandles[1]->RemoveBool("PrintCenterMarks");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docPyramidOrtho() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Keep a filled-triangle balloon end symbol upright instead of\n"
"turning it with the leader line. Takes effect when balloons are\n"
"redrawn.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getPyramidOrtho() {
    return instance()->PyramidOrtho.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultPyramidOrtho() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setPyramidOrtho(const bool &v) {
    instance()->subHandles[1]->SetBool("PyramidOrtho",v);
    instance()->PyramidOrtho = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removePyramidOrtho() {
    instance()->subHandles[1]->RemoveBool("PyramidOrtho");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docSectionLineMarks() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"New views show marks where the section line of a complex section\n"
"changes direction. Applies to views created afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getSectionLineMarks() {
    return instance()->SectionLineMarks.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultSectionLineMarks() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setSectionLineMarks(const bool &v) {
    instance()->subHandles[1]->SetBool("SectionLineMarks",v);
    instance()->SectionLineMarks = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeSectionLineMarks() {
    instance()->subHandles[1]->RemoveBool("SectionLineMarks");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docShowCenterMarks() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"New views show centre marks on arcs and circles. Applies to views\n"
"created afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getShowCenterMarks() {
    return instance()->ShowCenterMarks.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultShowCenterMarks() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setShowCenterMarks(const bool &v) {
    instance()->subHandles[1]->SetBool("ShowCenterMarks",v);
    instance()->ShowCenterMarks = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeShowCenterMarks() {
    instance()->subHandles[1]->RemoveBool("ShowCenterMarks");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docSvgOverlapFactor() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"How far the tiled SVG hatch reaches beyond the face it fills, as a\n"
"factor of the face size. Raise it if a hatch leaves gaps at the\n"
"edge of a face.");
}

// Auto generated code (Tools/params_utils.py:define)
double TechDrawParams::getSvgOverlapFactor() {
    return instance()->SvgOverlapFactor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & TechDrawParams::defaultSvgOverlapFactor() {
    const static double def = 1.25;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setSvgOverlapFactor(const double &v) {
    instance()->subHandles[1]->SetFloat("SvgOverlapFactor",v);
    instance()->SvgOverlapFactor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeSvgOverlapFactor() {
    instance()->subHandles[1]->RemoveFloat("SvgOverlapFactor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docSymbolFactor() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Size factor for welding symbols. Takes effect when welding symbols\n"
"are redrawn.");
}

// Auto generated code (Tools/params_utils.py:define)
double TechDrawParams::getSymbolFactor() {
    return instance()->SymbolFactor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & TechDrawParams::defaultSymbolFactor() {
    const static double def = 1.25;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setSymbolFactor(const double &v) {
    instance()->subHandles[1]->SetFloat("SymbolFactor",v);
    instance()->SymbolFactor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeSymbolFactor() {
    instance()->subHandles[1]->RemoveFloat("SymbolFactor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docAltDecimals() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Number of decimals in dimension values when Use Global Decimals is\n"
"off. Takes effect when dimensions are recomputed.");
}

// Auto generated code (Tools/params_utils.py:define)
long TechDrawParams::getAltDecimals() {
    return instance()->AltDecimals.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & TechDrawParams::defaultAltDecimals() {
    const static long def = 2;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setAltDecimals(const long &v) {
    instance()->subHandles[2]->SetInt("AltDecimals",v);
    instance()->AltDecimals = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeAltDecimals() {
    instance()->subHandles[2]->RemoveInt("AltDecimals");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docArrowStyle() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Arrowhead style for dimensions, as an index into the list of arrow\n"
"styles. Takes effect when dimensions are redrawn.");
}

// Auto generated code (Tools/params_utils.py:define)
long TechDrawParams::getArrowStyle() {
    return instance()->ArrowStyle.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & TechDrawParams::defaultArrowStyle() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setArrowStyle(const long &v) {
    instance()->subHandles[2]->SetInt("ArrowStyle",v);
    instance()->ArrowStyle = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeArrowStyle() {
    instance()->subHandles[2]->RemoveInt("ArrowStyle");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docAutoCorrectRefs() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"When the geometry a dimension refers to has changed, try to find\n"
"the matching geometry again. Read each time a dimension is\n"
"recomputed.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getAutoCorrectRefs() {
    return instance()->AutoCorrectRefs.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultAutoCorrectRefs() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setAutoCorrectRefs(const bool &v) {
    instance()->subHandles[2]->SetBool("AutoCorrectRefs",v);
    instance()->AutoCorrectRefs = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeAutoCorrectRefs() {
    instance()->subHandles[2]->RemoveBool("AutoCorrectRefs");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docBalloonKink() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Length in mm of the short segment between a new balloon and the\n"
"bend of its leader line. Applies to balloons created afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
double TechDrawParams::getBalloonKink() {
    return instance()->BalloonKink.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & TechDrawParams::defaultBalloonKink() {
    const static double def = 5.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setBalloonKink(const double &v) {
    instance()->subHandles[2]->SetFloat("BalloonKink",v);
    instance()->BalloonKink = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeBalloonKink() {
    instance()->subHandles[2]->RemoveFloat("BalloonKink");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docGapASME() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Gap between the measured point and the start of the extension line\n"
"for ASME dimensions, as a factor. Applies to dimensions created\n"
"afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
double TechDrawParams::getGapASME() {
    return instance()->GapASME.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & TechDrawParams::defaultGapASME() {
    const static double def = 0.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setGapASME(const double &v) {
    instance()->subHandles[2]->SetFloat("GapASME",v);
    instance()->GapASME = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeGapASME() {
    instance()->subHandles[2]->RemoveFloat("GapASME");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docGapISO() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Gap between the measured point and the start of the extension line\n"
"for ISO dimensions, as a factor. Applies to dimensions created\n"
"afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
double TechDrawParams::getGapISO() {
    return instance()->GapISO.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & TechDrawParams::defaultGapISO() {
    const static double def = 0.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setGapISO(const double &v) {
    instance()->subHandles[2]->SetFloat("GapISO",v);
    instance()->GapISO = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeGapISO() {
    instance()->subHandles[2]->RemoveFloat("GapISO");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docShowUnits() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Append the unit to dimension values. Takes effect when dimensions\n"
"are recomputed.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getShowUnits() {
    return instance()->ShowUnits.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultShowUnits() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setShowUnits(const bool &v) {
    instance()->subHandles[2]->SetBool("ShowUnits",v);
    instance()->ShowUnits = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeShowUnits() {
    instance()->subHandles[2]->RemoveBool("ShowUnits");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docSnapDimensions() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"The text of a new straight dimension snaps, while dragged, to the middle of its line and into line with parallel dimensions. Sets each new dimension's Allow Snap; hold Alt while dragging to place the text freely.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getSnapDimensions() {
    return instance()->SnapDimensions.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultSnapDimensions() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setSnapDimensions(const bool &v) {
    instance()->subHandles[2]->SetBool("SnapDimensions",v);
    instance()->SnapDimensions = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeSnapDimensions() {
    instance()->subHandles[2]->RemoveBool("SnapDimensions");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docSnapDimensionsChainFactor() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"How close a dragged dimension text must come to lining up with a parallel dimension, or to one stacking distance from it, before it snaps there, as a fraction of the stacking distance. 0 to 1; read during each drag.");
}

// Auto generated code (Tools/params_utils.py:define)
double TechDrawParams::getSnapDimensionsChainFactor() {
    return instance()->SnapDimensionsChainFactor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & TechDrawParams::defaultSnapDimensionsChainFactor() {
    const static double def = 0.2;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setSnapDimensionsChainFactor(const double &v) {
    instance()->subHandles[2]->SetFloat("SnapDimensionsChainFactor",v);
    instance()->SnapDimensionsChainFactor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeSnapDimensionsChainFactor() {
    instance()->subHandles[2]->RemoveFloat("SnapDimensionsChainFactor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docSnapDimensionsTextFactor() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"How close a dragged dimension text must come to the middle of its line before it snaps there, as a fraction of the stacking distance. 0 to 1; read during each drag.");
}

// Auto generated code (Tools/params_utils.py:define)
double TechDrawParams::getSnapDimensionsTextFactor() {
    return instance()->SnapDimensionsTextFactor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & TechDrawParams::defaultSnapDimensionsTextFactor() {
    const static double def = 0.4;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setSnapDimensionsTextFactor(const double &v) {
    instance()->subHandles[2]->SetFloat("SnapDimensionsTextFactor",v);
    instance()->SnapDimensionsTextFactor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeSnapDimensionsTextFactor() {
    instance()->subHandles[2]->RemoveFloat("SnapDimensionsTextFactor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docSymbolSize() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Nominal size of the welding symbol pictures; the supplied symbols\n"
"are drawn at 64. Change only for a symbol set drawn at another\n"
"size.");
}

// Auto generated code (Tools/params_utils.py:define)
double TechDrawParams::getSymbolSize() {
    return instance()->SymbolSize.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & TechDrawParams::defaultSymbolSize() {
    const static double def = 64.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setSymbolSize(const double &v) {
    instance()->subHandles[2]->SetFloat("SymbolSize",v);
    instance()->SymbolSize = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeSymbolSize() {
    instance()->subHandles[2]->RemoveFloat("SymbolSize");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docTileTextAdjust() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Text size of a new welding symbol relative to the dimension font\n"
"size. Applies to welding symbols created afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
double TechDrawParams::getTileTextAdjust() {
    return instance()->TileTextAdjust.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & TechDrawParams::defaultTileTextAdjust() {
    const static double def = 0.75;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setTileTextAdjust(const double &v) {
    instance()->subHandles[2]->SetFloat("TileTextAdjust",v);
    instance()->TileTextAdjust = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeTileTextAdjust() {
    instance()->subHandles[2]->RemoveFloat("TileTextAdjust");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docTolSizeAdjust() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Size of tolerance text relative to the dimension text. Takes\n"
"effect when dimensions are redrawn.");
}

// Auto generated code (Tools/params_utils.py:define)
double TechDrawParams::getTolSizeAdjust() {
    return instance()->TolSizeAdjust.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & TechDrawParams::defaultTolSizeAdjust() {
    const static double def = 0.5;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setTolSizeAdjust(const double &v) {
    instance()->subHandles[2]->SetFloat("TolSizeAdjust",v);
    instance()->TolSizeAdjust = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeTolSizeAdjust() {
    instance()->subHandles[2]->RemoveFloat("TolSizeAdjust");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docUseGlobalDecimals() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Show dimension values with the number of decimals set for the\n"
"whole program. Off uses the alternate decimals instead.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getUseGlobalDecimals() {
    return instance()->UseGlobalDecimals.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultUseGlobalDecimals() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setUseGlobalDecimals(const bool &v) {
    instance()->subHandles[2]->SetBool("UseGlobalDecimals",v);
    instance()->UseGlobalDecimals = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeUseGlobalDecimals() {
    instance()->subHandles[2]->RemoveBool("UseGlobalDecimals");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docformatSpec() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Format of dimension values when global decimals are not used, in\n"
"printf style, for example %.2f; with w in place of f trailing\n"
"zeros are dropped.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string TechDrawParams::getformatSpec() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->formatSpec;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & TechDrawParams::defaultformatSpec() {
    const static std::string def = "%.2w";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setformatSpec(const std::string &v) {
    instance()->subHandles[2]->SetASCII("formatSpec",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->formatSpec = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeformatSpec() {
    instance()->subHandles[2]->RemoveASCII("formatSpec");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docSingleDimensioningTool() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Show the Dimension tool on the toolbar, which makes whichever dimension fits what you pick. Alone, it is one button that also holds every other dimension tool in its list, showing the last one used. With Separated Dimensioning Tools on too, it is a button of its own. Takes effect when the workbench is activated again.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getSingleDimensioningTool() {
    return instance()->SingleDimensioningTool.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultSingleDimensioningTool() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setSingleDimensioningTool(const bool &v) {
    instance()->subHandles[3]->SetBool("SingleDimensioningTool",v);
    instance()->SingleDimensioningTool = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeSingleDimensioningTool() {
    instance()->subHandles[3]->RemoveBool("SingleDimensioningTool");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docSeparatedDimensioningTools() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Show a button for each kind of dimension -- length, horizontal, radius and the others -- on the toolbar, rather than one button holding them all. Takes effect when the workbench is activated again.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getSeparatedDimensioningTools() {
    return instance()->SeparatedDimensioningTools.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultSeparatedDimensioningTools() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setSeparatedDimensioningTools(const bool &v) {
    instance()->subHandles[3]->SetBool("SeparatedDimensioningTools",v);
    instance()->SeparatedDimensioningTools = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeSeparatedDimensioningTools() {
    instance()->subHandles[3]->RemoveBool("SeparatedDimensioningTools");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docDimensioningDiameter() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"The Dimension tool may give a circle or an arc a diameter. With Dimensioning Radius also on, a circle gets a diameter and an arc a radius first, and M changes it.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getDimensioningDiameter() {
    return instance()->DimensioningDiameter.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultDimensioningDiameter() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setDimensioningDiameter(const bool &v) {
    instance()->subHandles[3]->SetBool("DimensioningDiameter",v);
    instance()->DimensioningDiameter = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeDimensioningDiameter() {
    instance()->subHandles[3]->RemoveBool("DimensioningDiameter");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docDimensioningRadius() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"The Dimension tool may give a circle or an arc a radius. With Dimensioning Diameter also on, a circle gets a diameter and an arc a radius first, and M changes it.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getDimensioningRadius() {
    return instance()->DimensioningRadius.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultDimensioningRadius() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setDimensioningRadius(const bool &v) {
    instance()->subHandles[3]->SetBool("DimensioningRadius",v);
    instance()->DimensioningRadius = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeDimensioningRadius() {
    instance()->subHandles[3]->RemoveBool("DimensioningRadius");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docContinuousCreationMode() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"After the Dimension tool places a dimension it stays on for the next one, until Esc or the right button. Off, it ends after each.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getContinuousCreationMode() {
    return instance()->ContinuousCreationMode.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultContinuousCreationMode() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setContinuousCreationMode(const bool &v) {
    instance()->handle->SetBool("ContinuousCreationMode",v);
    instance()->ContinuousCreationMode = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeContinuousCreationMode() {
    instance()->handle->RemoveBool("ContinuousCreationMode");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docHardHid() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"New views show hidden hard edges. Applies to views created\n"
"afterwards; each view has its own property.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getHardHid() {
    return instance()->HardHid.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultHardHid() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setHardHid(const bool &v) {
    instance()->subHandles[4]->SetBool("HardHid",v);
    instance()->HardHid = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeHardHid() {
    instance()->subHandles[4]->RemoveBool("HardHid");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docIsoHid() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"New views show hidden iso-parameter lines. Applies to views\n"
"created afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getIsoHid() {
    return instance()->IsoHid.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultIsoHid() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setIsoHid(const bool &v) {
    instance()->subHandles[4]->SetBool("IsoHid",v);
    instance()->IsoHid = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeIsoHid() {
    instance()->subHandles[4]->RemoveBool("IsoHid");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docIsoViz() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"New views show visible iso-parameter lines. Applies to views\n"
"created afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getIsoViz() {
    return instance()->IsoViz.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultIsoViz() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setIsoViz(const bool &v) {
    instance()->subHandles[4]->SetBool("IsoViz",v);
    instance()->IsoViz = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeIsoViz() {
    instance()->subHandles[4]->RemoveBool("IsoViz");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docSeamHid() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"New views show hidden seam lines. Applies to views created\n"
"afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getSeamHid() {
    return instance()->SeamHid.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultSeamHid() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setSeamHid(const bool &v) {
    instance()->subHandles[4]->SetBool("SeamHid",v);
    instance()->SeamHid = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeSeamHid() {
    instance()->subHandles[4]->RemoveBool("SeamHid");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docSeamViz() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"New views show visible seam lines. Applies to views created\n"
"afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getSeamViz() {
    return instance()->SeamViz.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultSeamViz() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setSeamViz(const bool &v) {
    instance()->subHandles[4]->SetBool("SeamViz",v);
    instance()->SeamViz = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeSeamViz() {
    instance()->subHandles[4]->RemoveBool("SeamViz");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docSmoothHid() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"New views show hidden smooth edges, where faces meet tangentially.\n"
"Applies to views created afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getSmoothHid() {
    return instance()->SmoothHid.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultSmoothHid() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setSmoothHid(const bool &v) {
    instance()->subHandles[4]->SetBool("SmoothHid",v);
    instance()->SmoothHid = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeSmoothHid() {
    instance()->subHandles[4]->RemoveBool("SmoothHid");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docSmoothViz() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"New views show visible smooth edges, where faces meet\n"
"tangentially. Applies to views created afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getSmoothViz() {
    return instance()->SmoothViz.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultSmoothViz() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setSmoothViz(const bool &v) {
    instance()->subHandles[4]->SetBool("SmoothViz",v);
    instance()->SmoothViz = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeSmoothViz() {
    instance()->subHandles[4]->RemoveBool("SmoothViz");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docGeomWeight() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Line width of the PAT hatch on the cut surface of a new section.\n"
"Applies to sections created afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
double TechDrawParams::getGeomWeight() {
    return instance()->GeomWeight.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & TechDrawParams::defaultGeomWeight() {
    const static double def = 0.1;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setGeomWeight(const double &v) {
    instance()->subHandles[5]->SetFloat("GeomWeight",v);
    instance()->GeomWeight = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeGeomWeight() {
    instance()->subHandles[5]->RemoveFloat("GeomWeight");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docMaxSeg() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Largest number of line segments used to draw the PAT hatch of one\n"
"face. 1 to 1000000. A limit that keeps a very fine hatch from\n"
"freezing the program.");
}

// Auto generated code (Tools/params_utils.py:define)
long TechDrawParams::getMaxSeg() {
    return instance()->MaxSeg.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & TechDrawParams::defaultMaxSeg() {
    const static long def = 10000;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setMaxSeg(const long &v) {
    instance()->subHandles[5]->SetInt("MaxSeg",v);
    instance()->MaxSeg = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeMaxSeg() {
    instance()->subHandles[5]->RemoveInt("MaxSeg");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docNamePattern() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Name of the pattern, within the PAT file, used for new geometric\n"
"hatches. Applies to hatches created afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string TechDrawParams::getNamePattern() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->NamePattern;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & TechDrawParams::defaultNamePattern() {
    const static std::string def = "Diamond";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setNamePattern(const std::string &v) {
    instance()->subHandles[5]->SetASCII("NamePattern",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->NamePattern = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeNamePattern() {
    instance()->subHandles[5]->RemoveASCII("NamePattern");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docClearFace() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Faces of new views are transparent instead of filled with the face\n"
"colour. Applies to views created afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getClearFace() {
    return instance()->ClearFace.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultClearFace() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setClearFace(const bool &v) {
    instance()->subHandles[6]->SetBool("ClearFace",v);
    instance()->ClearFace = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeClearFace() {
    instance()->subHandles[6]->RemoveBool("ClearFace");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docLightOnDark() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Draw pages in light colours for a dark page background. Printing\n"
"and export always use the normal colours. Takes effect when a page\n"
"is redrawn.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getLightOnDark() {
    return instance()->LightOnDark.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultLightOnDark() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setLightOnDark(const bool &v) {
    instance()->subHandles[6]->SetBool("LightOnDark",v);
    instance()->LightOnDark = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeLightOnDark() {
    instance()->subHandles[6]->RemoveBool("LightOnDark");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docMonochrome() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"With Light on dark, draw everything in the single light text\n"
"colour instead of lightened colours. Takes effect when a page is\n"
"redrawn.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getMonochrome() {
    return instance()->Monochrome.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultMonochrome() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setMonochrome(const bool &v) {
    instance()->subHandles[6]->SetBool("Monochrome",v);
    instance()->Monochrome = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeMonochrome() {
    instance()->subHandles[6]->RemoveBool("Monochrome");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docLabelFont() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Font of view labels, and the font new dimensions, balloons and\n"
"annotations start with.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string TechDrawParams::getLabelFont() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->LabelFont;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & TechDrawParams::defaultLabelFont() {
    const static std::string def = "osifont";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setLabelFont(const std::string &v) {
    instance()->subHandles[7]->SetASCII("LabelFont",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->LabelFont = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeLabelFont() {
    instance()->subHandles[7]->RemoveASCII("LabelFont");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docLabelSize() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Text size of view labels in mm, and the size new annotations start\n"
"with.");
}

// Auto generated code (Tools/params_utils.py:define)
double TechDrawParams::getLabelSize() {
    return instance()->LabelSize.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & TechDrawParams::defaultLabelSize() {
    const static double def = 2.5;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setLabelSize(const double &v) {
    instance()->subHandles[7]->SetFloat("LabelSize",v);
    instance()->LabelSize = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeLabelSize() {
    instance()->subHandles[7]->RemoveFloat("LabelSize");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docAutoHorizontal() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"New leader lines end in a horizontal segment.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getAutoHorizontal() {
    return instance()->AutoHorizontal.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultAutoHorizontal() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setAutoHorizontal(const bool &v) {
    instance()->subHandles[8]->SetBool("AutoHorizontal",v);
    instance()->AutoHorizontal = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeAutoHorizontal() {
    instance()->subHandles[8]->RemoveBool("AutoHorizontal");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docResolution() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Scene units per millimetre of a drawing page. Read once when the\n"
"TechDraw user interface is loaded.");
}

// Auto generated code (Tools/params_utils.py:define)
double TechDrawParams::getResolution() {
    return instance()->Resolution.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & TechDrawParams::defaultResolution() {
    const static double def = 10.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setResolution(const double &v) {
    instance()->subHandles[9]->SetFloat("Resolution",v);
    instance()->Resolution = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeResolution() {
    instance()->subHandles[9]->RemoveFloat("Resolution");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docTrackerWeight() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Line width of the rubber band lines drawn while a tool tracks the\n"
"mouse on a page.");
}

// Auto generated code (Tools/params_utils.py:define)
double TechDrawParams::getTrackerWeight() {
    return instance()->TrackerWeight.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & TechDrawParams::defaultTrackerWeight() {
    const static double def = 4.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setTrackerWeight(const double &v) {
    instance()->subHandles[10]->SetFloat("TrackerWeight",v);
    instance()->TrackerWeight = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeTrackerWeight() {
    instance()->subHandles[10]->RemoveFloat("TrackerWeight");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docallowCrazyEdge() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"For diagnosing TechDraw views: keeps projected edges that look broken, not dropping them. Leave it off. Dropped are edges shorter than 0.00001 mm or longer than 10 m on the page and very stretched curves; on, they are drawn, often as stray lines. Hatch lines too.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getallowCrazyEdge() {
    return instance()->allowCrazyEdge.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultallowCrazyEdge() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setallowCrazyEdge(const bool &v) {
    instance()->subHandles[11]->SetBool("allowCrazyEdge",v);
    instance()->allowCrazyEdge = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeallowCrazyEdge() {
    instance()->subHandles[11]->RemoveBool("allowCrazyEdge");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docdebugDetail() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"For developers: writes a detail view's intermediate shapes to files as it recomputes. Leave it off. On, each recompute of a detail view writes BREP files whose names start with DVD into the current working folder, replacing the last ones.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getdebugDetail() {
    return instance()->debugDetail.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultdebugDetail() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setdebugDetail(const bool &v) {
    instance()->subHandles[11]->SetBool("debugDetail",v);
    instance()->debugDetail = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removedebugDetail() {
    instance()->subHandles[11]->RemoveBool("debugDetail");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docdebugSection() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"For developers: writes a section view's intermediate shapes to files as it recomputes. Leave it off. On, each recompute of a section view writes BREP files whose names start with DVS (DCS for a complex section) into the current working folder, replacing the last ones.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getdebugSection() {
    return instance()->debugSection.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultdebugSection() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setdebugSection(const bool &v) {
    instance()->subHandles[11]->SetBool("debugSection",v);
    instance()->debugSection = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removedebugSection() {
    instance()->subHandles[11]->RemoveBool("debugSection");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docPreSelectColor() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Colour of what the pointer is over in a page view. 0, the value\n"
"while it is not set, follows the preselection colour of the 3D\n"
"view. Read at each hover.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long TechDrawParams::getPreSelectColor() {
    return instance()->PreSelectColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & TechDrawParams::defaultPreSelectColor() {
    const static unsigned long def = 0x00000000;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setPreSelectColor(const unsigned long &v) {
    instance()->subHandles[6]->SetUnsigned("PreSelectColor",v);
    instance()->PreSelectColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removePreSelectColor() {
    instance()->subHandles[6]->RemoveUnsigned("PreSelectColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docSelectColor() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Colour of what is selected in a page view. 0, the value while it\n"
"is not set, follows the selection colour of the 3D view. Read at\n"
"each selection.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long TechDrawParams::getSelectColor() {
    return instance()->SelectColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & TechDrawParams::defaultSelectColor() {
    const static unsigned long def = 0x00000000;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setSelectColor(const unsigned long &v) {
    instance()->subHandles[6]->SetUnsigned("SelectColor",v);
    instance()->SelectColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeSelectColor() {
    instance()->subHandles[6]->RemoveUnsigned("SelectColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docBackground() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Colour of the area around the sheet in a page view, where it does\n"
"not follow the 3D view (BackgroundAs3DView). Applies at once.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long TechDrawParams::getBackground() {
    return instance()->Background.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & TechDrawParams::defaultBackground() {
    const static unsigned long def = 0x707070FF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setBackground(const unsigned long &v) {
    instance()->subHandles[6]->SetUnsigned("Background",v);
    instance()->Background = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeBackground() {
    instance()->subHandles[6]->RemoveUnsigned("Background");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docBackgroundAs3DView() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Draw the area around the sheet in a page view as the background\n"
"of the 3D view is drawn: its colour or its gradient, following the\n"
"theme. Off, it has the page view's own background colour. Applies\n"
"at once.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getBackgroundAs3DView() {
    return instance()->BackgroundAs3DView.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultBackgroundAs3DView() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setBackgroundAs3DView(const bool &v) {
    instance()->subHandles[6]->SetBool("BackgroundAs3DView",v);
    instance()->BackgroundAs3DView = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeBackgroundAs3DView() {
    instance()->subHandles[6]->RemoveBool("BackgroundAs3DView");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docCutSurfaceColor() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Colour of the cut surface of new sections that show it as a solid\n"
"colour. Applies to sections created afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long TechDrawParams::getCutSurfaceColor() {
    return instance()->CutSurfaceColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & TechDrawParams::defaultCutSurfaceColor() {
    const static unsigned long def = 0xD3D3D3FF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setCutSurfaceColor(const unsigned long &v) {
    instance()->subHandles[6]->SetUnsigned("CutSurfaceColor",v);
    instance()->CutSurfaceColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeCutSurfaceColor() {
    instance()->subHandles[6]->RemoveUnsigned("CutSurfaceColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docFaceColor() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Fill colour of the faces of new views. Applies to views created\n"
"afterwards; each view has its own Face Color property.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long TechDrawParams::getFaceColor() {
    return instance()->FaceColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & TechDrawParams::defaultFaceColor() {
    const static unsigned long def = 0xFFFFFFFF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setFaceColor(const unsigned long &v) {
    instance()->subHandles[6]->SetUnsigned("FaceColor",v);
    instance()->FaceColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeFaceColor() {
    instance()->subHandles[6]->RemoveUnsigned("FaceColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docGeomHatch() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Line colour of new geometric (PAT) hatches; black unless you choose another. Applies to hatches created afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long TechDrawParams::getGeomHatch() {
    return instance()->GeomHatch.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & TechDrawParams::defaultGeomHatch() {
    const static unsigned long def = 0x000000FF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setGeomHatch(const unsigned long &v) {
    instance()->subHandles[6]->SetUnsigned("GeomHatch",v);
    instance()->GeomHatch = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeGeomHatch() {
    instance()->subHandles[6]->RemoveUnsigned("GeomHatch");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docHatch() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Colour of new SVG hatches, and of the hatching of new sections; black unless you choose another. Applies to hatches created afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long TechDrawParams::getHatch() {
    return instance()->Hatch.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & TechDrawParams::defaultHatch() {
    const static unsigned long def = 0x000000FF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setHatch(const unsigned long &v) {
    instance()->subHandles[6]->SetUnsigned("Hatch",v);
    instance()->Hatch = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeHatch() {
    instance()->subHandles[6]->RemoveUnsigned("Hatch");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docDimensionErrorColor() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Colour a dimension in error is drawn in: its last good drawing,\n"
"kept on the page for the user to repair or delete. Lightened on a\n"
"dark page like any colour, but never turned into the monochrome\n"
"text colour. Takes effect when the dimension is redrawn.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long TechDrawParams::getDimensionErrorColor() {
    return instance()->DimensionErrorColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & TechDrawParams::defaultDimensionErrorColor() {
    const static unsigned long def = 0xE01B1BFF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setDimensionErrorColor(const unsigned long &v) {
    instance()->subHandles[6]->SetUnsigned("DimensionErrorColor",v);
    instance()->DimensionErrorColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeDimensionErrorColor() {
    instance()->subHandles[6]->RemoveUnsigned("DimensionErrorColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docHiddenColor() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Colour of hidden lines. Takes effect when a view is redrawn.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long TechDrawParams::getHiddenColor() {
    return instance()->HiddenColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & TechDrawParams::defaultHiddenColor() {
    const static unsigned long def = 0x000000FF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setHiddenColor(const unsigned long &v) {
    instance()->subHandles[6]->SetUnsigned("HiddenColor",v);
    instance()->HiddenColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeHiddenColor() {
    instance()->subHandles[6]->RemoveUnsigned("HiddenColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docLightTextColor() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"The one colour everything is drawn in while Light on dark and\n"
"Monochrome are both on.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long TechDrawParams::getLightTextColor() {
    return instance()->LightTextColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & TechDrawParams::defaultLightTextColor() {
    const static unsigned long def = 0xFFFFFFFF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setLightTextColor(const unsigned long &v) {
    instance()->subHandles[6]->SetUnsigned("LightTextColor",v);
    instance()->LightTextColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeLightTextColor() {
    instance()->subHandles[6]->RemoveUnsigned("LightTextColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docNormalColor() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Colour of lines and text that are not selected, and the colour new\n"
"cosmetic lines and annotations start with.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long TechDrawParams::getNormalColor() {
    return instance()->NormalColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & TechDrawParams::defaultNormalColor() {
    const static unsigned long def = 0x000000FF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setNormalColor(const unsigned long &v) {
    instance()->subHandles[6]->SetUnsigned("NormalColor",v);
    instance()->NormalColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeNormalColor() {
    instance()->subHandles[6]->RemoveUnsigned("NormalColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docPageColor() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Colour of the sheet in a page view.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long TechDrawParams::getPageColor() {
    return instance()->PageColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & TechDrawParams::defaultPageColor() {
    const static unsigned long def = 0xFFFFFFFF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setPageColor(const unsigned long &v) {
    instance()->subHandles[6]->SetUnsigned("PageColor",v);
    instance()->PageColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removePageColor() {
    instance()->subHandles[6]->RemoveUnsigned("PageColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docTemplateUnderlineColor() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Colour of the click boxes on the editable texts of a template.\n"
"Read when a template is loaded.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long TechDrawParams::getTemplateUnderlineColor() {
    return instance()->TemplateUnderlineColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & TechDrawParams::defaultTemplateUnderlineColor() {
    const static unsigned long def = 0x0000FFFF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setTemplateUnderlineColor(const unsigned long &v) {
    instance()->subHandles[6]->SetUnsigned("TemplateUnderlineColor",v);
    instance()->TemplateUnderlineColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeTemplateUnderlineColor() {
    instance()->subHandles[6]->RemoveUnsigned("TemplateUnderlineColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docgridColor() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Colour of the page grid.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long TechDrawParams::getgridColor() {
    return instance()->gridColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & TechDrawParams::defaultgridColor() {
    const static unsigned long def = 0x000000FF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setgridColor(const unsigned long &v) {
    instance()->subHandles[6]->SetUnsigned("gridColor",v);
    instance()->gridColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removegridColor() {
    instance()->subHandles[6]->RemoveUnsigned("gridColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docBreaklineColor() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Colour of the break lines of broken views.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long TechDrawParams::getBreaklineColor() {
    return instance()->BreaklineColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & TechDrawParams::defaultBreaklineColor() {
    const static unsigned long def = 0x000000FF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setBreaklineColor(const unsigned long &v) {
    instance()->subHandles[1]->SetUnsigned("BreaklineColor",v);
    instance()->BreaklineColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeBreaklineColor() {
    instance()->subHandles[1]->RemoveUnsigned("BreaklineColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docCenterColor() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Colour of centre lines and centre marks.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long TechDrawParams::getCenterColor() {
    return instance()->CenterColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & TechDrawParams::defaultCenterColor() {
    const static unsigned long def = 0x000000FF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setCenterColor(const unsigned long &v) {
    instance()->subHandles[1]->SetUnsigned("CenterColor",v);
    instance()->CenterColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeCenterColor() {
    instance()->subHandles[1]->RemoveUnsigned("CenterColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docHighlightColor() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Colour of the detail highlight in new views. Applies to views\n"
"created afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long TechDrawParams::getHighlightColor() {
    return instance()->HighlightColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & TechDrawParams::defaultHighlightColor() {
    const static unsigned long def = 0x000000FF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setHighlightColor(const unsigned long &v) {
    instance()->subHandles[1]->SetUnsigned("HighlightColor",v);
    instance()->HighlightColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeHighlightColor() {
    instance()->subHandles[1]->RemoveUnsigned("HighlightColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docSectionColor() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Colour of section lines.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long TechDrawParams::getSectionColor() {
    return instance()->SectionColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & TechDrawParams::defaultSectionColor() {
    const static unsigned long def = 0x000000FF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setSectionColor(const unsigned long &v) {
    instance()->subHandles[1]->SetUnsigned("SectionColor",v);
    instance()->SectionColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeSectionColor() {
    instance()->subHandles[1]->RemoveUnsigned("SectionColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docVertexColor() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Colour of vertex dots, and the colour new cosmetic vertices start\n"
"with.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long TechDrawParams::getVertexColor() {
    return instance()->VertexColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & TechDrawParams::defaultVertexColor() {
    const static unsigned long def = 0x000000FF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setVertexColor(const unsigned long &v) {
    instance()->subHandles[1]->SetUnsigned("VertexColor",v);
    instance()->VertexColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeVertexColor() {
    instance()->subHandles[1]->RemoveUnsigned("VertexColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docDimensionColor() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Colour of dimensions and balloons.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long TechDrawParams::getDimensionColor() {
    return instance()->DimensionColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & TechDrawParams::defaultDimensionColor() {
    const static unsigned long def = 0x000000FF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setDimensionColor(const unsigned long &v) {
    instance()->subHandles[2]->SetUnsigned("Color",v);
    instance()->DimensionColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeDimensionColor() {
    instance()->subHandles[2]->RemoveUnsigned("Color");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docLeaderLineColor() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Colour of leader lines; new leaders and rich annotations start\n"
"with it.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long TechDrawParams::getLeaderLineColor() {
    return instance()->LeaderLineColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & TechDrawParams::defaultLeaderLineColor() {
    const static unsigned long def = 0x000000FF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setLeaderLineColor(const unsigned long &v) {
    instance()->subHandles[8]->SetUnsigned("Color",v);
    instance()->LeaderLineColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeLeaderLineColor() {
    instance()->subHandles[8]->RemoveUnsigned("Color");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docTrackerColor() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Colour of the rubber band lines drawn while a tool tracks the\n"
"mouse on a page.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long TechDrawParams::getTrackerColor() {
    return instance()->TrackerColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & TechDrawParams::defaultTrackerColor() {
    const static unsigned long def = 0xFF0000FF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setTrackerColor(const unsigned long &v) {
    instance()->subHandles[10]->SetUnsigned("TrackerColor",v);
    instance()->TrackerColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeTrackerColor() {
    instance()->subHandles[10]->RemoveUnsigned("TrackerColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docLineGroup() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"The set of line widths new drawing objects start with, named by its thick line: FC 0.50mm (the default) draws visible edges 0.50, dimensions and hidden lines 0.25, text and symbols 0.35 mm. Pick a heavier group, FC 0.70mm, for A1 and A0 sheets. Drawings keep their widths.");
}

// Auto generated code (Tools/params_utils.py:define)
long TechDrawParams::getLineGroup() {
    return instance()->LineGroup.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & TechDrawParams::defaultLineGroup() {
    const static long def = 2;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setLineGroup(const long &v) {
    instance()->subHandles[1]->SetInt("LineGroup",v);
    instance()->LineGroup = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeLineGroup() {
    instance()->subHandles[1]->RemoveInt("LineGroup");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docLineStyleCenter() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Line style of centre lines, as an index into the lines of the\n"
"active line standard, counted from 0. Takes effect when views are\n"
"redrawn.");
}

// Auto generated code (Tools/params_utils.py:define)
long TechDrawParams::getLineStyleCenter() {
    return instance()->LineStyleCenter.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & TechDrawParams::defaultLineStyleCenter() {
    const static long def = 4;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setLineStyleCenter(const long &v) {
    instance()->subHandles[1]->SetInt("LineStyleCenter",v);
    instance()->LineStyleCenter = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeLineStyleCenter() {
    instance()->subHandles[1]->RemoveInt("LineStyleCenter");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docLineStyleHidden() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Line style of hidden lines, as an index into the lines of the\n"
"active line standard, counted from 0. Takes effect when views are\n"
"redrawn.");
}

// Auto generated code (Tools/params_utils.py:define)
long TechDrawParams::getLineStyleHidden() {
    return instance()->LineStyleHidden.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & TechDrawParams::defaultLineStyleHidden() {
    const static long def = 1;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setLineStyleHidden(const long &v) {
    instance()->subHandles[1]->SetInt("LineStyleHidden",v);
    instance()->LineStyleHidden = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeLineStyleHidden() {
    instance()->subHandles[1]->RemoveInt("LineStyleHidden");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docLineStyleBreak() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Line style of the break lines of new broken views, as an index\n"
"into the lines of the active line standard, counted from 0.\n"
"Applies to views created afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
long TechDrawParams::getLineStyleBreak() {
    return instance()->LineStyleBreak.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & TechDrawParams::defaultLineStyleBreak() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setLineStyleBreak(const long &v) {
    instance()->subHandles[1]->SetInt("LineStyleBreak",v);
    instance()->LineStyleBreak = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeLineStyleBreak() {
    instance()->subHandles[1]->RemoveInt("LineStyleBreak");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docBreakType() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"How breaks are drawn in new broken views: 0 not at all, 1 zig-zag,\n"
"2 simple. Applies to views created afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
long TechDrawParams::getBreakType() {
    return instance()->BreakType.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & TechDrawParams::defaultBreakType() {
    const static long def = 2;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setBreakType(const long &v) {
    instance()->subHandles[1]->SetInt("BreakType",v);
    instance()->BreakType = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeBreakType() {
    instance()->subHandles[1]->RemoveInt("BreakType");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docLineStyleSection() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Line style of the section line of new views, as an index into the\n"
"lines of the active line standard, counted from 0. Applies to\n"
"views created afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
long TechDrawParams::getLineStyleSection() {
    return instance()->LineStyleSection.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & TechDrawParams::defaultLineStyleSection() {
    const static long def = 3;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setLineStyleSection(const long &v) {
    instance()->subHandles[1]->SetInt("LineStyleSection",v);
    instance()->LineStyleSection = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeLineStyleSection() {
    instance()->subHandles[1]->RemoveInt("LineStyleSection");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docHighlightStyle() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Line style of the detail highlight in new views: the number of a line of the active line standard, counted from 1. Applies to views created afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
long TechDrawParams::getHighlightStyle() {
    return instance()->HighlightStyle.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & TechDrawParams::defaultHighlightStyle() {
    const static long def = 2;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setHighlightStyle(const long &v) {
    instance()->subHandles[1]->SetInt("HighlightStyle",v);
    instance()->HighlightStyle = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeHighlightStyle() {
    instance()->subHandles[1]->RemoveInt("HighlightStyle");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docCenterLine() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Pen style of centre line items: 1 solid, 2 dashed, 3 dotted, 4\n"
"dash-dot, 5 dash-dot-dot. Read as each centre line item is made.");
}

// Auto generated code (Tools/params_utils.py:define)
long TechDrawParams::getCenterLine() {
    return instance()->CenterLine.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & TechDrawParams::defaultCenterLine() {
    const static long def = 2;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setCenterLine(const long &v) {
    instance()->subHandles[1]->SetInt("CenterLine",v);
    instance()->CenterLine = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeCenterLine() {
    instance()->subHandles[1]->RemoveInt("CenterLine");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docCenterLineStyle() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Retired: nothing reads it. It was a pen style (2, dashed) every new\n"
"cosmetic line started with, read as the line standard's dashed\n"
"line -- Hidden -- and had no place in the preferences. A value an\n"
"older version saved is dropped at start and never saved again.\n"
"Centre lines take Centre line style (LineStyleCenter); new\n"
"cosmetic lines start dashed, by a constant.");
}

// Auto generated code (Tools/params_utils.py:define)
long TechDrawParams::getCenterLineStyle() {
    return instance()->CenterLineStyle.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & TechDrawParams::defaultCenterLineStyle() {
    const static long def = 2;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setCenterLineStyle(const long &v) {
    instance()->subHandles[1]->SetInt("CenterLineStyle",v);
    instance()->CenterLineStyle = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeCenterLineStyle() {
    instance()->subHandles[1]->RemoveInt("CenterLineStyle");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docHiddenLine() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Pen style of an edge marked hidden: 0 solid, 1 dashed, 2 dotted, 3\n"
"dash-dot, 4 dash-dot-dot. Read when an edge is marked hidden.");
}

// Auto generated code (Tools/params_utils.py:define)
long TechDrawParams::getHiddenLine() {
    return instance()->HiddenLine.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & TechDrawParams::defaultHiddenLine() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setHiddenLine(const long &v) {
    instance()->subHandles[0]->SetInt("HiddenLine",v);
    instance()->HiddenLine = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeHiddenLine() {
    instance()->subHandles[0]->RemoveInt("HiddenLine");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docEdgeCapStyle() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Shape of line ends: 0 round, 1 square, 2 flat. Flat or square ends\n"
"suit drawings printed 1:1 as cutting guides. Read as pens are\n"
"made.");
}

// Auto generated code (Tools/params_utils.py:define)
long TechDrawParams::getEdgeCapStyle() {
    return instance()->EdgeCapStyle.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & TechDrawParams::defaultEdgeCapStyle() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setEdgeCapStyle(const long &v) {
    instance()->subHandles[0]->SetInt("EdgeCapStyle",v);
    instance()->EdgeCapStyle = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeEdgeCapStyle() {
    instance()->subHandles[0]->RemoveInt("EdgeCapStyle");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docLineStandard() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Line standard in use, as an index into the standards found in the\n"
"line definition folder. Read each time line definitions are\n"
"loaded.");
}

// Auto generated code (Tools/params_utils.py:define)
long TechDrawParams::getLineStandard() {
    return instance()->LineStandard.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & TechDrawParams::defaultLineStandard() {
    const static long def = 1;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setLineStandard(const long &v) {
    instance()->subHandles[12]->SetInt("LineStandard",v);
    instance()->LineStandard = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeLineStandard() {
    instance()->subHandles[12]->RemoveInt("LineStandard");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docSectionLineStandard() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Where the arrows and letters of a section line sit: 0 as ANSI and\n"
"ASME have them, 1 as ISO has them. Read each time a section line\n"
"is drawn.");
}

// Auto generated code (Tools/params_utils.py:define)
long TechDrawParams::getSectionLineStandard() {
    return instance()->SectionLineStandard.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & TechDrawParams::defaultSectionLineStandard() {
    const static long def = 1;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setSectionLineStandard(const long &v) {
    instance()->subHandles[12]->SetInt("SectionLineStandard",v);
    instance()->SectionLineStandard = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeSectionLineStandard() {
    instance()->subHandles[12]->RemoveInt("SectionLineStandard");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docIsoCount() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Number of iso-parameter lines per face in new views. Applies to\n"
"views created afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
long TechDrawParams::getIsoCount() {
    return instance()->IsoCount.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & TechDrawParams::defaultIsoCount() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setIsoCount(const long &v) {
    instance()->subHandles[4]->SetInt("IsoCount",v);
    instance()->IsoCount = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeIsoCount() {
    instance()->subHandles[4]->RemoveInt("IsoCount");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docCoarseView() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"New views use the fast polygon approximation for hidden lines:\n"
"quicker, but curves become short straight segments and faces are\n"
"not found. Applies to views created afterwards; each view has its\n"
"own Coarse View property.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getCoarseView() {
    return instance()->CoarseView.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultCoarseView() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setCoarseView(const bool &v) {
    instance()->subHandles[0]->SetBool("CoarseView",v);
    instance()->CoarseView = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeCoarseView() {
    instance()->subHandles[0]->RemoveBool("CoarseView");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docLineSpacingFactorISO() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Space between the dimension line and the text of new ISO\n"
"dimensions, as a multiple of the line width. Applies to dimensions\n"
"created afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
double TechDrawParams::getLineSpacingFactorISO() {
    return instance()->LineSpacingFactorISO.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & TechDrawParams::defaultLineSpacingFactorISO() {
    const static double def = 2.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setLineSpacingFactorISO(const double &v) {
    instance()->subHandles[2]->SetFloat("LineSpacingFactorISO",v);
    instance()->LineSpacingFactorISO = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeLineSpacingFactorISO() {
    instance()->subHandles[2]->RemoveFloat("LineSpacingFactorISO");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docSectionUpdateDelay() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Time in milliseconds between a change in the section view dialog\n"
"and the update of the section while live update is on. At least\n"
"100.");
}

// Auto generated code (Tools/params_utils.py:define)
long TechDrawParams::getSectionUpdateDelay() {
    return instance()->SectionUpdateDelay.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & TechDrawParams::defaultSectionUpdateDelay() {
    const static long def = 300;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setSectionUpdateDelay(const long &v) {
    instance()->subHandles[0]->SetInt("SectionUpdateDelay",v);
    instance()->SectionUpdateDelay = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeSectionUpdateDelay() {
    instance()->subHandles[0]->RemoveInt("SectionUpdateDelay");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docArrowSize() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Size in mm of dimension arrowheads. Applies to dimensions created\n"
"afterwards; each dimension has its own Arrow Size property.");
}

// Auto generated code (Tools/params_utils.py:define)
double TechDrawParams::getArrowSize() {
    return instance()->ArrowSize.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & TechDrawParams::defaultArrowSize() {
    const static double def = 1.5;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setArrowSize(const double &v) {
    instance()->subHandles[2]->SetFloat("ArrowSize",v);
    instance()->ArrowSize = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeArrowSize() {
    instance()->subHandles[2]->RemoveFloat("ArrowSize");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docFontSize() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Text size in mm of dimensions and of other annotation text that\n"
"follows it. Applies to dimensions created afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
double TechDrawParams::getFontSize() {
    return instance()->FontSize.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & TechDrawParams::defaultFontSize() {
    const static double def = 2.5;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setFontSize(const double &v) {
    instance()->subHandles[2]->SetFloat("FontSize",v);
    instance()->FontSize = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeFontSize() {
    instance()->subHandles[2]->RemoveFloat("FontSize");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docDiameterSymbol() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Character placed in front of the value of new diameter dimensions, by default the diameter sign. It is written into a dimension's Format Spec when the dimension is made or its Type changes, so existing dimensions keep theirs.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string TechDrawParams::getDiameterSymbol() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->DiameterSymbol;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & TechDrawParams::defaultDiameterSymbol() {
    const static std::string def = "\342\214\200";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setDiameterSymbol(const std::string &v) {
    instance()->subHandles[2]->SetASCII("DiameterSymbol",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->DiameterSymbol = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeDiameterSymbol() {
    instance()->subHandles[2]->RemoveASCII("DiameterSymbol");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docStandardAndStyle() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Standard and text placement of new dimensions: 0 ISO oriented, 1\n"
"ISO referencing, 2 ASME inlined, 3 ASME referencing. Applies to\n"
"dimensions created afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
long TechDrawParams::getStandardAndStyle() {
    return instance()->StandardAndStyle.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & TechDrawParams::defaultStandardAndStyle() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setStandardAndStyle(const long &v) {
    instance()->subHandles[2]->SetInt("StandardAndStyle",v);
    instance()->StandardAndStyle = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeStandardAndStyle() {
    instance()->subHandles[2]->RemoveInt("StandardAndStyle");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docTemplateFile() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Template of a new page. Empty uses A4_LandscapeTD.svg, supplied\n"
"with the program.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string TechDrawParams::getTemplateFile() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->TemplateFile;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & TechDrawParams::defaultTemplateFile() {
    const static std::string def = "";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setTemplateFile(const std::string &v) {
    instance()->subHandles[13]->SetASCII("TemplateFile",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->TemplateFile = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeTemplateFile() {
    instance()->subHandles[13]->RemoveASCII("TemplateFile");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docTemplateDir() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Folder the template chooser opens in. Empty uses the one supplied\n"
"with the program.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string TechDrawParams::getTemplateDir() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->TemplateDir;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & TechDrawParams::defaultTemplateDir() {
    const static std::string def = "";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setTemplateDir(const std::string &v) {
    instance()->subHandles[13]->SetASCII("TemplateDir",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->TemplateDir = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeTemplateDir() {
    instance()->subHandles[13]->RemoveASCII("TemplateDir");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docLineGroupFile() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"File of line groups -- sets of line widths. Empty uses the one\n"
"supplied with the program.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string TechDrawParams::getLineGroupFile() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->LineGroupFile;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & TechDrawParams::defaultLineGroupFile() {
    const static std::string def = "";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setLineGroupFile(const std::string &v) {
    instance()->subHandles[13]->SetASCII("LineGroupFile",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->LineGroupFile = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeLineGroupFile() {
    instance()->subHandles[13]->RemoveASCII("LineGroupFile");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docFileHatch() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"SVG file new hatches take their pattern from. Empty uses\n"
"simple.svg, supplied with the program.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string TechDrawParams::getFileHatch() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->FileHatch;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & TechDrawParams::defaultFileHatch() {
    const static std::string def = "";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setFileHatch(const std::string &v) {
    instance()->subHandles[13]->SetASCII("FileHatch",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->FileHatch = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeFileHatch() {
    instance()->subHandles[13]->RemoveASCII("FileHatch");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docWeldingDir() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Folder of welding symbols. Empty uses the AWS symbols supplied\n"
"with the program.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string TechDrawParams::getWeldingDir() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->WeldingDir;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & TechDrawParams::defaultWeldingDir() {
    const static std::string def = "";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setWeldingDir(const std::string &v) {
    instance()->subHandles[13]->SetASCII("WeldingDir",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->WeldingDir = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeWeldingDir() {
    instance()->subHandles[13]->RemoveASCII("WeldingDir");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docLineDefLocation() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Folder of the line standard definitions. Empty uses the one\n"
"supplied with the program.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string TechDrawParams::getLineDefLocation() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->LineDefLocation;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & TechDrawParams::defaultLineDefLocation() {
    const static std::string def = "";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setLineDefLocation(const std::string &v) {
    instance()->subHandles[13]->SetASCII("LineDefLocation",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->LineDefLocation = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeLineDefLocation() {
    instance()->subHandles[13]->RemoveASCII("LineDefLocation");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docLineElementLocation() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Folder of the line element definitions of the line standards.\n"
"Empty uses the one supplied with the program.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string TechDrawParams::getLineElementLocation() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->LineElementLocation;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & TechDrawParams::defaultLineElementLocation() {
    const static std::string def = "";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setLineElementLocation(const std::string &v) {
    instance()->subHandles[13]->SetASCII("LineElementLocation",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->LineElementLocation = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeLineElementLocation() {
    instance()->subHandles[13]->RemoveASCII("LineElementLocation");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docFilePattern() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"PAT file new geometric hatches take their pattern from. Empty uses\n"
"FCPAT.pat, supplied with the program.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string TechDrawParams::getFilePattern() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->FilePattern;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & TechDrawParams::defaultFilePattern() {
    const static std::string def = "";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setFilePattern(const std::string &v) {
    instance()->subHandles[5]->SetASCII("FilePattern",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->FilePattern = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeFilePattern() {
    instance()->subHandles[5]->RemoveASCII("FilePattern");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docTileColor() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"Colour the tiles of a welding symbol are drawn in. On no page.\n"
"Takes effect when a tile is next drawn.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long TechDrawParams::getTileColor() {
    return instance()->TileColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & TechDrawParams::defaultTileColor() {
    const static unsigned long def = 0x000000FF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setTileColor(const unsigned long &v) {
    instance()->subHandles[6]->SetUnsigned("TileColor",v);
    instance()->TileColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeTileColor() {
    instance()->subHandles[6]->RemoveUnsigned("TileColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TechDrawParams::docSectionLiveUpdate() {
    return QT_TRANSLATE_NOOP("TechDrawParams",
"'Live update' of the section view task was last checked: the\n"
"section follows each change in the task at once. Stored when the\n"
"box is clicked.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TechDrawParams::getSectionLiveUpdate() {
    return instance()->SectionLiveUpdate.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TechDrawParams::defaultSectionLiveUpdate() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::setSectionLiveUpdate(const bool &v) {
    instance()->subHandles[0]->SetBool("SectionLiveUpdate",v);
    instance()->SectionLiveUpdate = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TechDrawParams::removeSectionLiveUpdate() {
    instance()->subHandles[0]->RemoveBool("SectionLiveUpdate");
}
//[[[end]]]
