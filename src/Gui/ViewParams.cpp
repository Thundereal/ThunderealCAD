/****************************************************************************
 *   Copyright (c) 2018 Zheng Lei (realthunder) <realthunder.dev@gmail.com> *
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
# include <QApplication>
# include <QPointer>
# include <QStatusBar>
# include <QToolBar>
# include <QMenuBar>
#endif
#include "Application.h"
#include "PreferencePages/DlgSettingsDrawStyles.h"
#include "Document.h"
#include "ViewProvider.h"
#include "TreeParams.h"
#include "Selection.h"
#include "Control.h"
#include "OverlayWidgets.h"
#include "TaskView/TaskPanelHost.h"
#include "TaskView/TaskView.h"
#include "Widgets.h"
#include "MainWindow.h"
#include "ViewArea.h"
#include "View3DInventor.h"
#include "View3DInventorViewer.h"
#include "RenderParams.h"
#include "QSint/actionpanel/taskheader_p.h"

/*[[[cog
import ViewParams
ViewParams.define()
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
#include "ViewParams.h"
using namespace Gui;

// Auto generated code (Tools/params_utils.py:define)
namespace {
class ViewParamsP: public ParameterGrp::ObserverType {
public:
    ParameterGrp::handle handle;
    std::unordered_map<const char *,void(*)(ViewParamsP*),App::CStringHasher,App::CStringHasher> funcs;
    std::atomic<bool> UseViewArea;
    std::atomic<bool> UseNewSelection;
    std::atomic<bool> UseSelectionRoot;
    std::atomic<bool> EnableSelection;
    std::atomic<bool> EnablePreselection;
    std::atomic<long> RenderCache;
    std::atomic<bool> UnifiedCanvas;
    std::atomic<bool> RandomColor;
    std::atomic<unsigned long> BoundingBoxColor;
    std::atomic<unsigned long> AnnotationTextColor;
    std::atomic<unsigned long> CursorCrosshairColor;
    std::atomic<unsigned long> HighlightColor;
    std::atomic<unsigned long> SelectionColor;
    std::atomic<long> MarkerSize;
    std::atomic<unsigned long> DefaultLinkColor;
    std::atomic<unsigned long> DefaultShapeLineColor;
    std::atomic<unsigned long> DefaultShapeVertexColor;
    std::atomic<unsigned long> DefaultShapeColor;
    std::atomic<long> DefaultShapeTransparency;
    std::atomic<long> DefaultShapeLineWidth;
    std::atomic<long> DefaultShapePointSize;
    std::atomic<bool> CoinCycleCheck;
    std::atomic<bool> EnablePropertyViewForInactiveDocument;
    std::atomic<bool> ShowSelectionBoundingBox;
    std::atomic<long> ShowSelectionBoundingBoxThreshold;
    std::atomic<bool> UpdateSelectionVisual;
    std::atomic<bool> LinkChildrenDirect;
    std::atomic<bool> ShowSelectionOnTop;
    std::atomic<bool> ShowPreSelectedFaceOnTop;
    std::atomic<bool> ShowPreSelectedFaceOutline;
    std::atomic<bool> ShowSelectedFaceOutline;
    std::atomic<double> OutlineThicken;
    std::atomic<bool> NoSelFaceHighlightWithOutline;
    std::atomic<bool> NoPreSelFaceHighlightWithOutline;
    std::atomic<bool> AutoTransparentPick;
    std::atomic<bool> SelectElementOnTop;
    std::atomic<double> TransparencyOnTop;
    std::atomic<long> HiddenLineSync;
    std::atomic<bool> HiddenLineSelectionOnTop;
    std::atomic<bool> PartialHighlightOnFullSelect;
    std::atomic<double> SelectionLineThicken;
    std::atomic<double> SelectionLineMaxWidth;
    std::atomic<double> SelectionPointScale;
    std::atomic<double> SelectionPointMaxSize;
    std::atomic<double> PickRadius;
    std::atomic<double> TouchLoupeLift;
    std::atomic<double> SelectionTransparency;
    std::atomic<long> SelectionLinePattern;
    std::atomic<long> SelectionLinePatternScale;
    std::atomic<double> SelectionHiddenLineWidth;
    std::atomic<double> SelectionBBoxLineWidth;
    std::atomic<bool> ShowHighlightEdgeOnly;
    std::atomic<double> PreSelectionDelay;
    std::atomic<long> PickBackFaceDelay;
    std::atomic<bool> UseNewRayPick;
    std::atomic<double> ViewSelectionExtendFactor;
    std::atomic<bool> UseTightBoundingBox;
    std::atomic<bool> UseBoundingBoxCache;
    std::atomic<bool> RenderProjectedBBox;
    std::atomic<bool> SelectionFaceWire;
    std::atomic<double> NewDocumentCameraScale;
    std::atomic<long> MaxOnTopSelections;
    std::atomic<long> MaxViewSelections;
    std::atomic<long> MaxSelectionNotification;
    std::atomic<bool> MapChildrenPlacement;
    std::atomic<double> EditingTransparency;
    std::atomic<bool> PerViewEdit;
    std::atomic<bool> EditStepEachChange;
    std::atomic<bool> PerViewSelection;
    std::atomic<bool> TaskPanelInView;
    std::atomic<double> DraggerScale;
    std::atomic<double> HiddenLineTransparency;
    std::atomic<bool> HiddenLineOverrideTransparency;
    std::atomic<unsigned long> HiddenLineFaceColor;
    std::atomic<bool> HiddenLineOverrideFaceColor;
    std::atomic<unsigned long> HiddenLineColor;
    std::atomic<bool> HiddenLineOverrideColor;
    std::atomic<unsigned long> HiddenLineBackground;
    std::atomic<bool> HiddenLineOverrideBackground;
    std::atomic<bool> HiddenLineShaded;
    std::atomic<bool> HiddenLineShowOutline;
    std::atomic<bool> HiddenLinePerFaceOutline;
    std::atomic<bool> HiddenLineSceneOutline;
    std::atomic<double> HiddenLineOutlineWidth;
    std::atomic<double> HiddenLineWidth;
    std::atomic<double> HiddenLinePointSize;
    std::atomic<bool> HiddenLineHideSeam;
    std::atomic<bool> HiddenLineHideVertex;
    std::atomic<bool> HiddenLineHideFace;
    std::atomic<long> StatusMessageTimeout;
    std::atomic<long> ShadowSync;
    std::atomic<bool> ShadowFlatLines;
    std::atomic<long> ShadowDisplayMode;
    std::atomic<double> ShadowLightDirectionX;
    std::atomic<double> ShadowLightDirectionY;
    std::atomic<double> ShadowLightDirectionZ;
    std::atomic<bool> ShadowShowGround;
    std::atomic<bool> ShadowGroundBackFaceCull;
    std::atomic<double> ShadowGroundScale;
    std::atomic<unsigned long> ShadowGroundColor;
    std::string ShadowGroundBumpMap;
    std::string ShadowGroundTexture;
    std::atomic<double> ShadowGroundTextureSize;
    std::atomic<double> ShadowTransparency;
    std::atomic<double> ShadowGroundTransparency;
    std::atomic<bool> ShadowGroundShading;
    std::atomic<bool> ShadowExtraRedraw;
    std::atomic<long> ShadowSmoothBorder;
    std::atomic<long> ShadowSpreadSize;
    std::atomic<long> ShadowSpreadSampleSize;
    std::atomic<double> ShadowPrecision;
    std::atomic<double> ShadowEpsilon;
    std::atomic<double> ShadowEpsilonMinimum;
    std::atomic<double> ShadowThreshold;
    std::atomic<double> ShadowBoundBoxScale;
    std::atomic<double> ShadowMaxDistance;
    std::atomic<bool> ShadowTransparentShadow;
    std::atomic<bool> ShadowUpdateGround;
    std::atomic<unsigned long> PropertyViewTimer;
    std::atomic<bool> HierarchyAscend;
    std::atomic<long> CommandHistorySize;
    std::atomic<long> PieMenuIconSize;
    std::atomic<long> PieMenuRadius;
    std::atomic<long> PieMenuTriggerRadius;
    std::atomic<long> PieMenuFontSize;
    std::atomic<long> PieMenuTriggerDelay;
    std::atomic<bool> PieMenuTriggerAction;
    std::atomic<long> PieMenuAnimationDuration;
    std::atomic<long> PieMenuAnimationCurve;
    std::atomic<long> PieMenuCenterRadius;
    std::atomic<bool> PieMenuPopup;
    std::atomic<bool> StickyTaskControl;
    std::atomic<bool> ColorOnTop;
    std::atomic<bool> AutoSortWBList;
    std::atomic<long> MaxCameraAnimatePeriod;
    std::atomic<bool> TaskNoWheelFocus;
    std::atomic<bool> GestureLongPressRotationCenter;
    std::atomic<bool> CheckWidgetPlacementOnRestore;
    std::atomic<long> TextCursorWidth;
    std::atomic<long> PreselectionToolTipCorner;
    std::atomic<long> PreselectionToolTipOffsetX;
    std::atomic<long> PreselectionToolTipOffsetY;
    std::atomic<long> PreselectionToolTipFontSize;
    std::atomic<bool> SectionFill;
    std::atomic<bool> SectionFillInvert;
    std::atomic<bool> SectionConcave;
    std::atomic<bool> NoSectionOnTop;
    std::atomic<double> SectionHatchTextureScale;
    std::string SectionHatchTexture;
    std::atomic<bool> SectionHatchTextureEnable;
    std::atomic<bool> SectionFillGroup;
    std::atomic<bool> ShowClipPlane;
    std::atomic<double> ClipPlaneSize;
    std::string ClipPlaneColor;
    std::atomic<double> ClipPlaneLineWidth;
    std::atomic<bool> TransformOnTop;
    std::atomic<double> SelectionColorDifference;
    std::atomic<long> RenderCacheMergeCount;
    std::atomic<long> RenderCacheMergeCountMin;
    std::atomic<long> RenderCacheMergeCountMax;
    std::atomic<long> RenderCacheMergeDepthMax;
    std::atomic<long> RenderCacheMergeDepthMin;
    std::atomic<long> RenderCacheKeepMax;
    std::atomic<long> RenderCacheIncremental;
    std::atomic<long> RenderCacheMeshReuse;
    std::atomic<long> LiveImportRedrawInterval;
    std::atomic<long> LiveImportRedrawBudget;
    std::atomic<long> LiveImportPumpInterval;
    std::atomic<double> RenderHighlightPolygonOffsetFactor;
    std::atomic<double> RenderHighlightPolygonOffsetUnits;
    std::atomic<bool> ForceSolidSingleSideLighting;
    std::atomic<long> DefaultFontSize;
    std::atomic<bool> EnableTaskPanelKeyTranslate;
    std::atomic<bool> EscapeEndsEdit;
    std::atomic<bool> EnableMenuBarCheckBox;
    std::atomic<bool> EnableBacklight;
    std::atomic<unsigned long> BacklightColor;
    std::atomic<long> BacklightIntensity;
    std::atomic<bool> OverrideSelectability;
    std::atomic<unsigned long> SelectionStackSize;
    std::atomic<long> DefaultDrawStyle;
    std::atomic<long> ToolTipIconSize;
    std::atomic<bool> ToolTipDisable;
    std::atomic<unsigned long> AxisXColor;
    std::atomic<unsigned long> AxisYColor;
    std::atomic<unsigned long> AxisZColor;
    std::atomic<bool> DatumScreenSize;
    std::atomic<double> DatumScale;
    std::atomic<double> DatumPlaneSize;
    std::atomic<double> DatumLineSize;
    std::atomic<double> DatumTemporaryScaleFactor;
    std::atomic<bool> DatumShowThrough;
    std::atomic<double> EyeDistance;
    std::atomic<bool> CornerCoordSystem;
    std::atomic<long> CornerCoordSystemSize;
    std::atomic<bool> ShowAxisCross;
    std::atomic<bool> ShowFPS;
    std::atomic<bool> UseVBO;
    std::atomic<bool> Orthographic;
    std::atomic<bool> Perspective;
    std::atomic<bool> ApplyCameraTypeToAll;
    std::atomic<long> AntiAliasing;
    std::atomic<long> TransparentObjectRenderType;
    std::string InternalTextureFormat;
    std::atomic<bool> Gradient;
    std::atomic<bool> RadialGradient;
    std::atomic<bool> Simple;
    std::atomic<unsigned long> BackgroundColor;
    std::atomic<unsigned long> BackgroundColor2;
    std::atomic<unsigned long> BackgroundColor3;
    std::atomic<unsigned long> BackgroundColor4;
    std::atomic<bool> UseBackgroundColorMid;
    std::atomic<bool> EnableHeadlight;
    std::atomic<unsigned long> HeadlightColor;
    std::atomic<long> HeadlightIntensity;
    std::string HeadlightDirection;
    std::string BacklightDirection;
    std::atomic<bool> EnableFillLight;
    std::atomic<unsigned long> FillLightColor;
    std::atomic<long> FillLightIntensity;
    std::string FillLightDirection;
    std::atomic<unsigned long> AmbientLightColor;
    std::atomic<long> AmbientLightIntensity;
    std::string NavigationStyle;
    std::atomic<bool> SameStyleForAllViews;
    std::atomic<long> OrbitStyle;
    std::atomic<long> RotationMode;
    std::atomic<double> Sensitivity;
    std::atomic<bool> ResetCursorPosition;
    std::atomic<bool> InvertZoom;
    std::atomic<bool> ZoomAtCursor;
    std::atomic<double> ZoomStep;
    std::atomic<bool> UseNavigationAnimations;
    std::atomic<bool> UseSpinningAnimations;
    std::atomic<long> AnimationDuration;
    std::atomic<long> stopAnimatingIfDeactivated;
    std::atomic<bool> ShowRotationCenter;
    std::atomic<double> RotationCenterSize;
    std::atomic<unsigned long> RotationCenterColor;
    std::atomic<double> ViewDirectionStep;
    std::atomic<long> ViewDirectionCenter;
    std::string NewDocumentCameraOrientation;
    std::atomic<bool> AutoFitToView;
    std::atomic<bool> ShowNaviCube;
    std::atomic<bool> DisableTouchTilt;
    std::atomic<bool> NavigationDebug;
    std::string GestureRollFwdCommand;
    std::string GestureRollBackCommand;
    std::atomic<bool> SaveWBbyTab;
    std::atomic<unsigned long> CbLabelColor;
    std::atomic<long> CbLabelTextSize;
    std::atomic<double> BoundingBoxFontSize;
    std::atomic<double> DatumPointSize;
    std::atomic<double> LocalCoordinateSystemSize;
    std::atomic<long> DefaultShapeShininess;
    std::atomic<bool> DimensionsVisible;
    std::atomic<bool> Dimensions3dVisible;
    std::atomic<bool> DimensionsDeltaVisible;
    std::string SavePicture;
    std::atomic<double> HeadlightRotationX;
    std::atomic<double> HeadlightRotationY;
    std::atomic<double> HeadlightRotationZ;
    std::atomic<double> HeadlightRotationW;
    std::atomic<long> TestDrainHoldMS;
    mutable std::shared_mutex valueLock;

    // Auto generated code (Tools/params_utils.py:define)
    ViewParamsP() {
        handle = App::GetApplication().GetParameterGroupByPath("User parameter:BaseApp/Preferences/View");
        handle->Attach(this);

        UseViewArea = this->handle->GetBool("UseViewArea", true);
        funcs["UseViewArea"] = &ViewParamsP::updateUseViewArea;
        UseNewSelection = this->handle->GetBool("UseNewSelection", true);
        funcs["UseNewSelection"] = &ViewParamsP::updateUseNewSelection;
        UseSelectionRoot = this->handle->GetBool("UseSelectionRoot", true);
        funcs["UseSelectionRoot"] = &ViewParamsP::updateUseSelectionRoot;
        EnableSelection = this->handle->GetBool("EnableSelection", true);
        funcs["EnableSelection"] = &ViewParamsP::updateEnableSelection;
        EnablePreselection = this->handle->GetBool("EnablePreselection", true);
        funcs["EnablePreselection"] = &ViewParamsP::updateEnablePreselection;
        RenderCache = this->handle->GetInt("RenderCache", 3);
        funcs["RenderCache"] = &ViewParamsP::updateRenderCache;
        UnifiedCanvas = this->handle->GetBool("UnifiedCanvas", false);
        funcs["UnifiedCanvas"] = &ViewParamsP::updateUnifiedCanvas;
        RandomColor = this->handle->GetBool("RandomColor", false);
        funcs["RandomColor"] = &ViewParamsP::updateRandomColor;
        BoundingBoxColor = this->handle->GetUnsigned("BoundingBoxColor", 0xFFFFFFFF);
        funcs["BoundingBoxColor"] = &ViewParamsP::updateBoundingBoxColor;
        AnnotationTextColor = this->handle->GetUnsigned("AnnotationTextColor", 0xFFFFFFFF);
        funcs["AnnotationTextColor"] = &ViewParamsP::updateAnnotationTextColor;
        CursorCrosshairColor = this->handle->GetUnsigned("CursorCrosshairColor", 0xFFFFFFFF);
        funcs["CursorCrosshairColor"] = &ViewParamsP::updateCursorCrosshairColor;
        HighlightColor = this->handle->GetUnsigned("HighlightColor", 0xE1E114FF);
        funcs["HighlightColor"] = &ViewParamsP::updateHighlightColor;
        SelectionColor = this->handle->GetUnsigned("SelectionColor", 0x1CAD1CFF);
        funcs["SelectionColor"] = &ViewParamsP::updateSelectionColor;
        MarkerSize = this->handle->GetInt("MarkerSize", 7);
        funcs["MarkerSize"] = &ViewParamsP::updateMarkerSize;
        DefaultLinkColor = this->handle->GetUnsigned("DefaultLinkColor", 0x66FFFFFF);
        funcs["DefaultLinkColor"] = &ViewParamsP::updateDefaultLinkColor;
        DefaultShapeLineColor = this->handle->GetUnsigned("DefaultShapeLineColor", 0x191919FF);
        funcs["DefaultShapeLineColor"] = &ViewParamsP::updateDefaultShapeLineColor;
        DefaultShapeVertexColor = this->handle->GetUnsigned("DefaultShapeVertexColor", 0x191919FF);
        funcs["DefaultShapeVertexColor"] = &ViewParamsP::updateDefaultShapeVertexColor;
        DefaultShapeColor = this->handle->GetUnsigned("DefaultShapeColor", 0xCCCCE6FF);
        funcs["DefaultShapeColor"] = &ViewParamsP::updateDefaultShapeColor;
        DefaultShapeTransparency = this->handle->GetInt("DefaultShapeTransparency", 0);
        funcs["DefaultShapeTransparency"] = &ViewParamsP::updateDefaultShapeTransparency;
        DefaultShapeLineWidth = this->handle->GetInt("DefaultShapeLineWidth", 2);
        funcs["DefaultShapeLineWidth"] = &ViewParamsP::updateDefaultShapeLineWidth;
        DefaultShapePointSize = this->handle->GetInt("DefaultShapePointSize", 2);
        funcs["DefaultShapePointSize"] = &ViewParamsP::updateDefaultShapePointSize;
        CoinCycleCheck = this->handle->GetBool("CoinCycleCheck", true);
        funcs["CoinCycleCheck"] = &ViewParamsP::updateCoinCycleCheck;
        EnablePropertyViewForInactiveDocument = this->handle->GetBool("EnablePropertyViewForInactiveDocument", true);
        funcs["EnablePropertyViewForInactiveDocument"] = &ViewParamsP::updateEnablePropertyViewForInactiveDocument;
        ShowSelectionBoundingBox = this->handle->GetBool("ShowSelectionBoundingBox", false);
        funcs["ShowSelectionBoundingBox"] = &ViewParamsP::updateShowSelectionBoundingBox;
        ShowSelectionBoundingBoxThreshold = this->handle->GetInt("ShowSelectionBoundingBoxThreshold", 0);
        funcs["ShowSelectionBoundingBoxThreshold"] = &ViewParamsP::updateShowSelectionBoundingBoxThreshold;
        UpdateSelectionVisual = this->handle->GetBool("UpdateSelectionVisual", true);
        funcs["UpdateSelectionVisual"] = &ViewParamsP::updateUpdateSelectionVisual;
        LinkChildrenDirect = this->handle->GetBool("LinkChildrenDirect", true);
        funcs["LinkChildrenDirect"] = &ViewParamsP::updateLinkChildrenDirect;
        ShowSelectionOnTop = this->handle->GetBool("ShowSelectionOnTop", true);
        funcs["ShowSelectionOnTop"] = &ViewParamsP::updateShowSelectionOnTop;
        ShowPreSelectedFaceOnTop = this->handle->GetBool("ShowPreSelectedFaceOnTop", true);
        funcs["ShowPreSelectedFaceOnTop"] = &ViewParamsP::updateShowPreSelectedFaceOnTop;
        ShowPreSelectedFaceOutline = this->handle->GetBool("ShowPreSelectedFaceOutline", true);
        funcs["ShowPreSelectedFaceOutline"] = &ViewParamsP::updateShowPreSelectedFaceOutline;
        ShowSelectedFaceOutline = this->handle->GetBool("ShowSelectedFaceOutline", true);
        funcs["ShowSelectedFaceOutline"] = &ViewParamsP::updateShowSelectedFaceOutline;
        OutlineThicken = this->handle->GetFloat("OutlineThicken", 4);
        funcs["OutlineThicken"] = &ViewParamsP::updateOutlineThicken;
        NoSelFaceHighlightWithOutline = this->handle->GetBool("NoSelFaceHighlightWithOutline", false);
        funcs["NoSelFaceHighlightWithOutline"] = &ViewParamsP::updateNoSelFaceHighlightWithOutline;
        NoPreSelFaceHighlightWithOutline = this->handle->GetBool("NoPreSelFaceHighlightWithOutline", true);
        funcs["NoPreSelFaceHighlightWithOutline"] = &ViewParamsP::updateNoPreSelFaceHighlightWithOutline;
        AutoTransparentPick = this->handle->GetBool("AutoTransparentPick", false);
        funcs["AutoTransparentPick"] = &ViewParamsP::updateAutoTransparentPick;
        SelectElementOnTop = this->handle->GetBool("SelectElementOnTop", false);
        funcs["SelectElementOnTop"] = &ViewParamsP::updateSelectElementOnTop;
        TransparencyOnTop = this->handle->GetFloat("TransparencyOnTop", 0.5);
        funcs["TransparencyOnTop"] = &ViewParamsP::updateTransparencyOnTop;
        HiddenLineSync = this->handle->GetInt("HiddenLineSync", 1);
        funcs["HiddenLineSync"] = &ViewParamsP::updateHiddenLineSync;
        HiddenLineSelectionOnTop = this->handle->GetBool("HiddenLineSelectionOnTop", true);
        funcs["HiddenLineSelectionOnTop"] = &ViewParamsP::updateHiddenLineSelectionOnTop;
        PartialHighlightOnFullSelect = this->handle->GetBool("PartialHighlightOnFullSelect", false);
        funcs["PartialHighlightOnFullSelect"] = &ViewParamsP::updatePartialHighlightOnFullSelect;
        SelectionLineThicken = this->handle->GetFloat("SelectionLineThicken", 1.0);
        funcs["SelectionLineThicken"] = &ViewParamsP::updateSelectionLineThicken;
        SelectionLineMaxWidth = this->handle->GetFloat("SelectionLineMaxWidth", 4.0);
        funcs["SelectionLineMaxWidth"] = &ViewParamsP::updateSelectionLineMaxWidth;
        SelectionPointScale = this->handle->GetFloat("SelectionPointScale", 1.5);
        funcs["SelectionPointScale"] = &ViewParamsP::updateSelectionPointScale;
        SelectionPointMaxSize = this->handle->GetFloat("SelectionPointMaxSize", 6.0);
        funcs["SelectionPointMaxSize"] = &ViewParamsP::updateSelectionPointMaxSize;
        PickRadius = this->handle->GetFloat("PickRadius", 5.0);
        funcs["PickRadius"] = &ViewParamsP::updatePickRadius;
        TouchLoupeLift = this->handle->GetFloat("TouchLoupeLift", 28.0);
        funcs["TouchLoupeLift"] = &ViewParamsP::updateTouchLoupeLift;
        SelectionTransparency = this->handle->GetFloat("SelectionTransparency", 0.5);
        funcs["SelectionTransparency"] = &ViewParamsP::updateSelectionTransparency;
        SelectionLinePattern = this->handle->GetInt("SelectionLinePattern", 0);
        funcs["SelectionLinePattern"] = &ViewParamsP::updateSelectionLinePattern;
        SelectionLinePatternScale = this->handle->GetInt("SelectionLinePatternScale", 1);
        funcs["SelectionLinePatternScale"] = &ViewParamsP::updateSelectionLinePatternScale;
        SelectionHiddenLineWidth = this->handle->GetFloat("SelectionHiddenLineWidth", 1.0);
        funcs["SelectionHiddenLineWidth"] = &ViewParamsP::updateSelectionHiddenLineWidth;
        SelectionBBoxLineWidth = this->handle->GetFloat("SelectionBBoxLineWidth", 3.0);
        funcs["SelectionBBoxLineWidth"] = &ViewParamsP::updateSelectionBBoxLineWidth;
        ShowHighlightEdgeOnly = this->handle->GetBool("ShowHighlightEdgeOnly", false);
        funcs["ShowHighlightEdgeOnly"] = &ViewParamsP::updateShowHighlightEdgeOnly;
        PreSelectionDelay = this->handle->GetFloat("PreSelectionDelay", 0.1);
        funcs["PreSelectionDelay"] = &ViewParamsP::updatePreSelectionDelay;
        PickBackFaceDelay = this->handle->GetInt("PickBackFaceDelay", 2);
        funcs["PickBackFaceDelay"] = &ViewParamsP::updatePickBackFaceDelay;
        UseNewRayPick = this->handle->GetBool("UseNewRayPick", true);
        funcs["UseNewRayPick"] = &ViewParamsP::updateUseNewRayPick;
        ViewSelectionExtendFactor = this->handle->GetFloat("ViewSelectionExtendFactor", 0.5);
        funcs["ViewSelectionExtendFactor"] = &ViewParamsP::updateViewSelectionExtendFactor;
        UseTightBoundingBox = this->handle->GetBool("UseTightBoundingBox", true);
        funcs["UseTightBoundingBox"] = &ViewParamsP::updateUseTightBoundingBox;
        UseBoundingBoxCache = this->handle->GetBool("UseBoundingBoxCache", true);
        funcs["UseBoundingBoxCache"] = &ViewParamsP::updateUseBoundingBoxCache;
        RenderProjectedBBox = this->handle->GetBool("RenderProjectedBBox", true);
        funcs["RenderProjectedBBox"] = &ViewParamsP::updateRenderProjectedBBox;
        SelectionFaceWire = this->handle->GetBool("SelectionFaceWire", false);
        funcs["SelectionFaceWire"] = &ViewParamsP::updateSelectionFaceWire;
        NewDocumentCameraScale = this->handle->GetFloat("NewDocumentCameraScale", 100.0);
        funcs["NewDocumentCameraScale"] = &ViewParamsP::updateNewDocumentCameraScale;
        MaxOnTopSelections = this->handle->GetInt("MaxOnTopSelections", 100);
        funcs["MaxOnTopSelections"] = &ViewParamsP::updateMaxOnTopSelections;
        MaxViewSelections = this->handle->GetInt("MaxViewSelections", 100);
        funcs["MaxViewSelections"] = &ViewParamsP::updateMaxViewSelections;
        MaxSelectionNotification = this->handle->GetInt("MaxSelectionNotification", 100);
        funcs["MaxSelectionNotification"] = &ViewParamsP::updateMaxSelectionNotification;
        MapChildrenPlacement = this->handle->GetBool("MapChildrenPlacement", false);
        funcs["MapChildrenPlacement"] = &ViewParamsP::updateMapChildrenPlacement;
        EditingTransparency = this->handle->GetFloat("EditingTransparency", 0.5);
        funcs["EditingTransparency"] = &ViewParamsP::updateEditingTransparency;
        PerViewEdit = this->handle->GetBool("PerViewEdit", false);
        funcs["PerViewEdit"] = &ViewParamsP::updatePerViewEdit;
        EditStepEachChange = this->handle->GetBool("EditStepEachChange", true);
        funcs["EditStepEachChange"] = &ViewParamsP::updateEditStepEachChange;
        PerViewSelection = this->handle->GetBool("PerViewSelection", false);
        funcs["PerViewSelection"] = &ViewParamsP::updatePerViewSelection;
        TaskPanelInView = this->handle->GetBool("TaskPanelInView", false);
        funcs["TaskPanelInView"] = &ViewParamsP::updateTaskPanelInView;
        DraggerScale = this->handle->GetFloat("DraggerScale", 0.03);
        funcs["DraggerScale"] = &ViewParamsP::updateDraggerScale;
        HiddenLineTransparency = this->handle->GetFloat("HiddenLineTransparency", 0.4);
        funcs["HiddenLineTransparency"] = &ViewParamsP::updateHiddenLineTransparency;
        HiddenLineOverrideTransparency = this->handle->GetBool("HiddenLineOverrideTransparency", true);
        funcs["HiddenLineOverrideTransparency"] = &ViewParamsP::updateHiddenLineOverrideTransparency;
        HiddenLineFaceColor = this->handle->GetUnsigned("HiddenLineFaceColor", 0xFFFFFFFF);
        funcs["HiddenLineFaceColor"] = &ViewParamsP::updateHiddenLineFaceColor;
        HiddenLineOverrideFaceColor = this->handle->GetBool("HiddenLineOverrideFaceColor", true);
        funcs["HiddenLineOverrideFaceColor"] = &ViewParamsP::updateHiddenLineOverrideFaceColor;
        HiddenLineColor = this->handle->GetUnsigned("HiddenLineColor", 0x000000FF);
        funcs["HiddenLineColor"] = &ViewParamsP::updateHiddenLineColor;
        HiddenLineOverrideColor = this->handle->GetBool("HiddenLineOverrideColor", true);
        funcs["HiddenLineOverrideColor"] = &ViewParamsP::updateHiddenLineOverrideColor;
        HiddenLineBackground = this->handle->GetUnsigned("HiddenLineBackground", 0xFFFFFFFF);
        funcs["HiddenLineBackground"] = &ViewParamsP::updateHiddenLineBackground;
        HiddenLineOverrideBackground = this->handle->GetBool("HiddenLineOverrideBackground", true);
        funcs["HiddenLineOverrideBackground"] = &ViewParamsP::updateHiddenLineOverrideBackground;
        HiddenLineShaded = this->handle->GetBool("HiddenLineShaded", false);
        funcs["HiddenLineShaded"] = &ViewParamsP::updateHiddenLineShaded;
        HiddenLineShowOutline = this->handle->GetBool("HiddenLineShowOutline", true);
        funcs["HiddenLineShowOutline"] = &ViewParamsP::updateHiddenLineShowOutline;
        HiddenLinePerFaceOutline = this->handle->GetBool("HiddenLinePerFaceOutline", false);
        funcs["HiddenLinePerFaceOutline"] = &ViewParamsP::updateHiddenLinePerFaceOutline;
        HiddenLineSceneOutline = this->handle->GetBool("HiddenLineSceneOutline", false);
        funcs["HiddenLineSceneOutline"] = &ViewParamsP::updateHiddenLineSceneOutline;
        HiddenLineOutlineWidth = this->handle->GetFloat("HiddenLineOutlineWidth", 0.0);
        funcs["HiddenLineOutlineWidth"] = &ViewParamsP::updateHiddenLineOutlineWidth;
        HiddenLineWidth = this->handle->GetFloat("HiddenLineWidth", 1.5);
        funcs["HiddenLineWidth"] = &ViewParamsP::updateHiddenLineWidth;
        HiddenLinePointSize = this->handle->GetFloat("HiddenLinePointSize", 2);
        funcs["HiddenLinePointSize"] = &ViewParamsP::updateHiddenLinePointSize;
        HiddenLineHideSeam = this->handle->GetBool("HiddenLineHideSeam", true);
        funcs["HiddenLineHideSeam"] = &ViewParamsP::updateHiddenLineHideSeam;
        HiddenLineHideVertex = this->handle->GetBool("HiddenLineHideVertex", true);
        funcs["HiddenLineHideVertex"] = &ViewParamsP::updateHiddenLineHideVertex;
        HiddenLineHideFace = this->handle->GetBool("HiddenLineHideFace", false);
        funcs["HiddenLineHideFace"] = &ViewParamsP::updateHiddenLineHideFace;
        StatusMessageTimeout = this->handle->GetInt("StatusMessageTimeout", 5000);
        funcs["StatusMessageTimeout"] = &ViewParamsP::updateStatusMessageTimeout;
        ShadowSync = this->handle->GetInt("ShadowSync", 1);
        funcs["ShadowSync"] = &ViewParamsP::updateShadowSync;
        ShadowFlatLines = this->handle->GetBool("ShadowFlatLines", true);
        funcs["ShadowFlatLines"] = &ViewParamsP::updateShadowFlatLines;
        ShadowDisplayMode = this->handle->GetInt("ShadowDisplayMode", 2);
        funcs["ShadowDisplayMode"] = &ViewParamsP::updateShadowDisplayMode;
        ShadowLightDirectionX = this->handle->GetFloat("ShadowLightDirectionX", -1.0);
        funcs["ShadowLightDirectionX"] = &ViewParamsP::updateShadowLightDirectionX;
        ShadowLightDirectionY = this->handle->GetFloat("ShadowLightDirectionY", -1.0);
        funcs["ShadowLightDirectionY"] = &ViewParamsP::updateShadowLightDirectionY;
        ShadowLightDirectionZ = this->handle->GetFloat("ShadowLightDirectionZ", -1.0);
        funcs["ShadowLightDirectionZ"] = &ViewParamsP::updateShadowLightDirectionZ;
        ShadowShowGround = this->handle->GetBool("ShadowShowGround", true);
        funcs["ShadowShowGround"] = &ViewParamsP::updateShadowShowGround;
        ShadowGroundBackFaceCull = this->handle->GetBool("ShadowGroundBackFaceCull", true);
        funcs["ShadowGroundBackFaceCull"] = &ViewParamsP::updateShadowGroundBackFaceCull;
        ShadowGroundScale = this->handle->GetFloat("ShadowGroundScale", 2.0);
        funcs["ShadowGroundScale"] = &ViewParamsP::updateShadowGroundScale;
        ShadowGroundColor = this->handle->GetUnsigned("ShadowGroundColor", 0x7D7D7DFF);
        funcs["ShadowGroundColor"] = &ViewParamsP::updateShadowGroundColor;
        ShadowGroundBumpMap = this->handle->GetASCII("ShadowGroundBumpMap", "");
        funcs["ShadowGroundBumpMap"] = &ViewParamsP::updateShadowGroundBumpMap;
        ShadowGroundTexture = this->handle->GetASCII("ShadowGroundTexture", "");
        funcs["ShadowGroundTexture"] = &ViewParamsP::updateShadowGroundTexture;
        ShadowGroundTextureSize = this->handle->GetFloat("ShadowGroundTextureSize", 100.0);
        funcs["ShadowGroundTextureSize"] = &ViewParamsP::updateShadowGroundTextureSize;
        ShadowTransparency = this->handle->GetFloat("ShadowTransparency", 0.2);
        funcs["ShadowTransparency"] = &ViewParamsP::updateShadowTransparency;
        ShadowGroundTransparency = this->handle->GetFloat("ShadowGroundTransparency", 1.0);
        funcs["ShadowGroundTransparency"] = &ViewParamsP::updateShadowGroundTransparency;
        ShadowGroundShading = this->handle->GetBool("ShadowGroundShading", true);
        funcs["ShadowGroundShading"] = &ViewParamsP::updateShadowGroundShading;
        ShadowExtraRedraw = this->handle->GetBool("ShadowExtraRedraw", true);
        funcs["ShadowExtraRedraw"] = &ViewParamsP::updateShadowExtraRedraw;
        ShadowSmoothBorder = this->handle->GetInt("ShadowSmoothBorder", 40);
        funcs["ShadowSmoothBorder"] = &ViewParamsP::updateShadowSmoothBorder;
        ShadowSpreadSize = this->handle->GetInt("ShadowSpreadSize", 0);
        funcs["ShadowSpreadSize"] = &ViewParamsP::updateShadowSpreadSize;
        ShadowSpreadSampleSize = this->handle->GetInt("ShadowSpreadSampleSize", 0);
        funcs["ShadowSpreadSampleSize"] = &ViewParamsP::updateShadowSpreadSampleSize;
        ShadowPrecision = this->handle->GetFloat("ShadowPrecision", 1.0);
        funcs["ShadowPrecision"] = &ViewParamsP::updateShadowPrecision;
        ShadowEpsilon = this->handle->GetFloat("ShadowEpsilon", 1e-05);
        funcs["ShadowEpsilon"] = &ViewParamsP::updateShadowEpsilon;
        ShadowEpsilonMinimum = this->handle->GetFloat("ShadowEpsilonMinimum", 1e-06);
        funcs["ShadowEpsilonMinimum"] = &ViewParamsP::updateShadowEpsilonMinimum;
        ShadowThreshold = this->handle->GetFloat("ShadowThreshold", 0.0);
        funcs["ShadowThreshold"] = &ViewParamsP::updateShadowThreshold;
        ShadowBoundBoxScale = this->handle->GetFloat("ShadowBoundBoxScale", 1.2);
        funcs["ShadowBoundBoxScale"] = &ViewParamsP::updateShadowBoundBoxScale;
        ShadowMaxDistance = this->handle->GetFloat("ShadowMaxDistance", 0.0);
        funcs["ShadowMaxDistance"] = &ViewParamsP::updateShadowMaxDistance;
        ShadowTransparentShadow = this->handle->GetBool("ShadowTransparentShadow", false);
        funcs["ShadowTransparentShadow"] = &ViewParamsP::updateShadowTransparentShadow;
        ShadowUpdateGround = this->handle->GetBool("ShadowUpdateGround", true);
        funcs["ShadowUpdateGround"] = &ViewParamsP::updateShadowUpdateGround;
        PropertyViewTimer = this->handle->GetUnsigned("PropertyViewTimer", 100);
        funcs["PropertyViewTimer"] = &ViewParamsP::updatePropertyViewTimer;
        HierarchyAscend = this->handle->GetBool("HierarchyAscend", false);
        funcs["HierarchyAscend"] = &ViewParamsP::updateHierarchyAscend;
        CommandHistorySize = this->handle->GetInt("CommandHistorySize", 20);
        funcs["CommandHistorySize"] = &ViewParamsP::updateCommandHistorySize;
        PieMenuIconSize = this->handle->GetInt("PieMenuIconSize", 24);
        funcs["PieMenuIconSize"] = &ViewParamsP::updatePieMenuIconSize;
        PieMenuRadius = this->handle->GetInt("PieMenuRadius", 100);
        funcs["PieMenuRadius"] = &ViewParamsP::updatePieMenuRadius;
        PieMenuTriggerRadius = this->handle->GetInt("PieMenuTriggerRadius", 60);
        funcs["PieMenuTriggerRadius"] = &ViewParamsP::updatePieMenuTriggerRadius;
        PieMenuFontSize = this->handle->GetInt("PieMenuFontSize", 0);
        funcs["PieMenuFontSize"] = &ViewParamsP::updatePieMenuFontSize;
        PieMenuTriggerDelay = this->handle->GetInt("PieMenuTriggerDelay", 200);
        funcs["PieMenuTriggerDelay"] = &ViewParamsP::updatePieMenuTriggerDelay;
        PieMenuTriggerAction = this->handle->GetBool("PieMenuTriggerAction", false);
        funcs["PieMenuTriggerAction"] = &ViewParamsP::updatePieMenuTriggerAction;
        PieMenuAnimationDuration = this->handle->GetInt("PieMenuAnimationDuration", 250);
        funcs["PieMenuAnimationDuration"] = &ViewParamsP::updatePieMenuAnimationDuration;
        PieMenuAnimationCurve = this->handle->GetInt("PieMenuAnimationCurve", 38);
        funcs["PieMenuAnimationCurve"] = &ViewParamsP::updatePieMenuAnimationCurve;
        PieMenuCenterRadius = this->handle->GetInt("PieMenuCenterRadius", 10);
        funcs["PieMenuCenterRadius"] = &ViewParamsP::updatePieMenuCenterRadius;
        PieMenuPopup = this->handle->GetBool("PieMenuPopup", false);
        funcs["PieMenuPopup"] = &ViewParamsP::updatePieMenuPopup;
        StickyTaskControl = this->handle->GetBool("StickyTaskControl", true);
        funcs["StickyTaskControl"] = &ViewParamsP::updateStickyTaskControl;
        ColorOnTop = this->handle->GetBool("ColorOnTop", true);
        funcs["ColorOnTop"] = &ViewParamsP::updateColorOnTop;
        AutoSortWBList = this->handle->GetBool("AutoSortWBList", false);
        funcs["AutoSortWBList"] = &ViewParamsP::updateAutoSortWBList;
        MaxCameraAnimatePeriod = this->handle->GetInt("MaxCameraAnimatePeriod", 3000);
        funcs["MaxCameraAnimatePeriod"] = &ViewParamsP::updateMaxCameraAnimatePeriod;
        TaskNoWheelFocus = this->handle->GetBool("TaskNoWheelFocus", true);
        funcs["TaskNoWheelFocus"] = &ViewParamsP::updateTaskNoWheelFocus;
        GestureLongPressRotationCenter = this->handle->GetBool("GestureLongPressRotationCenter", false);
        funcs["GestureLongPressRotationCenter"] = &ViewParamsP::updateGestureLongPressRotationCenter;
        CheckWidgetPlacementOnRestore = this->handle->GetBool("CheckWidgetPlacementOnRestore", true);
        funcs["CheckWidgetPlacementOnRestore"] = &ViewParamsP::updateCheckWidgetPlacementOnRestore;
        TextCursorWidth = this->handle->GetInt("TextCursorWidth", 1);
        funcs["TextCursorWidth"] = &ViewParamsP::updateTextCursorWidth;
        PreselectionToolTipCorner = this->handle->GetInt("PreselectionToolTipCorner", 3);
        funcs["PreselectionToolTipCorner"] = &ViewParamsP::updatePreselectionToolTipCorner;
        PreselectionToolTipOffsetX = this->handle->GetInt("PreselectionToolTipOffsetX", 0);
        funcs["PreselectionToolTipOffsetX"] = &ViewParamsP::updatePreselectionToolTipOffsetX;
        PreselectionToolTipOffsetY = this->handle->GetInt("PreselectionToolTipOffsetY", 0);
        funcs["PreselectionToolTipOffsetY"] = &ViewParamsP::updatePreselectionToolTipOffsetY;
        PreselectionToolTipFontSize = this->handle->GetInt("PreselectionToolTipFontSize", 0);
        funcs["PreselectionToolTipFontSize"] = &ViewParamsP::updatePreselectionToolTipFontSize;
        SectionFill = this->handle->GetBool("SectionFill", true);
        funcs["SectionFill"] = &ViewParamsP::updateSectionFill;
        SectionFillInvert = this->handle->GetBool("SectionFillInvert", true);
        funcs["SectionFillInvert"] = &ViewParamsP::updateSectionFillInvert;
        SectionConcave = this->handle->GetBool("SectionConcave", false);
        funcs["SectionConcave"] = &ViewParamsP::updateSectionConcave;
        NoSectionOnTop = this->handle->GetBool("NoSectionOnTop", true);
        funcs["NoSectionOnTop"] = &ViewParamsP::updateNoSectionOnTop;
        SectionHatchTextureScale = this->handle->GetFloat("SectionHatchTextureScale", 1.0);
        funcs["SectionHatchTextureScale"] = &ViewParamsP::updateSectionHatchTextureScale;
        SectionHatchTexture = this->handle->GetASCII("SectionHatchTexture", ":icons/section-hatch.png");
        funcs["SectionHatchTexture"] = &ViewParamsP::updateSectionHatchTexture;
        SectionHatchTextureEnable = this->handle->GetBool("SectionHatchTextureEnable", true);
        funcs["SectionHatchTextureEnable"] = &ViewParamsP::updateSectionHatchTextureEnable;
        SectionFillGroup = this->handle->GetBool("SectionFillGroup", false);
        funcs["SectionFillGroup"] = &ViewParamsP::updateSectionFillGroup;
        ShowClipPlane = this->handle->GetBool("ShowClipPlane", false);
        funcs["ShowClipPlane"] = &ViewParamsP::updateShowClipPlane;
        ClipPlaneSize = this->handle->GetFloat("ClipPlaneSize", 40.0);
        funcs["ClipPlaneSize"] = &ViewParamsP::updateClipPlaneSize;
        ClipPlaneColor = this->handle->GetASCII("ClipPlaneColor", "cyan");
        funcs["ClipPlaneColor"] = &ViewParamsP::updateClipPlaneColor;
        ClipPlaneLineWidth = this->handle->GetFloat("ClipPlaneLineWidth", 2.0);
        funcs["ClipPlaneLineWidth"] = &ViewParamsP::updateClipPlaneLineWidth;
        TransformOnTop = this->handle->GetBool("TransformOnTop", true);
        funcs["TransformOnTop"] = &ViewParamsP::updateTransformOnTop;
        SelectionColorDifference = this->handle->GetFloat("SelectionColorDifference", 25.0);
        funcs["SelectionColorDifference"] = &ViewParamsP::updateSelectionColorDifference;
        RenderCacheMergeCount = this->handle->GetInt("RenderCacheMergeCount", 0);
        funcs["RenderCacheMergeCount"] = &ViewParamsP::updateRenderCacheMergeCount;
        RenderCacheMergeCountMin = this->handle->GetInt("RenderCacheMergeCountMin", 10);
        funcs["RenderCacheMergeCountMin"] = &ViewParamsP::updateRenderCacheMergeCountMin;
        RenderCacheMergeCountMax = this->handle->GetInt("RenderCacheMergeCountMax", 0);
        funcs["RenderCacheMergeCountMax"] = &ViewParamsP::updateRenderCacheMergeCountMax;
        RenderCacheMergeDepthMax = this->handle->GetInt("RenderCacheMergeDepthMax", -1);
        funcs["RenderCacheMergeDepthMax"] = &ViewParamsP::updateRenderCacheMergeDepthMax;
        RenderCacheMergeDepthMin = this->handle->GetInt("RenderCacheMergeDepthMin", 1);
        funcs["RenderCacheMergeDepthMin"] = &ViewParamsP::updateRenderCacheMergeDepthMin;
        RenderCacheKeepMax = this->handle->GetInt("RenderCacheKeepMax", 32);
        funcs["RenderCacheKeepMax"] = &ViewParamsP::updateRenderCacheKeepMax;
        RenderCacheIncremental = this->handle->GetInt("RenderCacheIncremental", 1);
        funcs["RenderCacheIncremental"] = &ViewParamsP::updateRenderCacheIncremental;
        RenderCacheMeshReuse = this->handle->GetInt("RenderCacheMeshReuse", 1);
        funcs["RenderCacheMeshReuse"] = &ViewParamsP::updateRenderCacheMeshReuse;
        LiveImportRedrawInterval = this->handle->GetInt("LiveImportRedrawInterval", 200);
        funcs["LiveImportRedrawInterval"] = &ViewParamsP::updateLiveImportRedrawInterval;
        LiveImportRedrawBudget = this->handle->GetInt("LiveImportRedrawBudget", 10);
        funcs["LiveImportRedrawBudget"] = &ViewParamsP::updateLiveImportRedrawBudget;
        LiveImportPumpInterval = this->handle->GetInt("LiveImportPumpInterval", 50);
        funcs["LiveImportPumpInterval"] = &ViewParamsP::updateLiveImportPumpInterval;
        RenderHighlightPolygonOffsetFactor = this->handle->GetFloat("RenderHighlightPolygonOffsetFactor", 1);
        funcs["RenderHighlightPolygonOffsetFactor"] = &ViewParamsP::updateRenderHighlightPolygonOffsetFactor;
        RenderHighlightPolygonOffsetUnits = this->handle->GetFloat("RenderHighlightPolygonOffsetUnits", 1);
        funcs["RenderHighlightPolygonOffsetUnits"] = &ViewParamsP::updateRenderHighlightPolygonOffsetUnits;
        ForceSolidSingleSideLighting = this->handle->GetBool("ForceSolidSingleSideLighting", true);
        funcs["ForceSolidSingleSideLighting"] = &ViewParamsP::updateForceSolidSingleSideLighting;
        DefaultFontSize = this->handle->GetInt("DefaultFontSize", 0);
        funcs["DefaultFontSize"] = &ViewParamsP::updateDefaultFontSize;
        EnableTaskPanelKeyTranslate = this->handle->GetBool("EnableTaskPanelKeyTranslate", false);
        funcs["EnableTaskPanelKeyTranslate"] = &ViewParamsP::updateEnableTaskPanelKeyTranslate;
        EscapeEndsEdit = this->handle->GetBool("EscapeEndsEdit", false);
        funcs["EscapeEndsEdit"] = &ViewParamsP::updateEscapeEndsEdit;
        EnableMenuBarCheckBox = this->handle->GetBool("EnableMenuBarCheckBox", FC_ENABLE_MENUBAR_CHECKBOX);
        funcs["EnableMenuBarCheckBox"] = &ViewParamsP::updateEnableMenuBarCheckBox;
        EnableBacklight = this->handle->GetBool("EnableBacklight", false);
        funcs["EnableBacklight"] = &ViewParamsP::updateEnableBacklight;
        BacklightColor = this->handle->GetUnsigned("BacklightColor", 0xFFFFFFFF);
        funcs["BacklightColor"] = &ViewParamsP::updateBacklightColor;
        BacklightIntensity = this->handle->GetInt("BacklightIntensity", 100);
        funcs["BacklightIntensity"] = &ViewParamsP::updateBacklightIntensity;
        OverrideSelectability = this->handle->GetBool("OverrideSelectability", false);
        funcs["OverrideSelectability"] = &ViewParamsP::updateOverrideSelectability;
        SelectionStackSize = this->handle->GetUnsigned("SelectionStackSize", 30);
        funcs["SelectionStackSize"] = &ViewParamsP::updateSelectionStackSize;
        DefaultDrawStyle = this->handle->GetInt("DefaultDrawStyle", 0);
        funcs["DefaultDrawStyle"] = &ViewParamsP::updateDefaultDrawStyle;
        ToolTipIconSize = this->handle->GetInt("ToolTipIconSize", 64);
        funcs["ToolTipIconSize"] = &ViewParamsP::updateToolTipIconSize;
        ToolTipDisable = this->handle->GetBool("ToolTipDisable", false);
        funcs["ToolTipDisable"] = &ViewParamsP::updateToolTipDisable;
        AxisXColor = this->handle->GetUnsigned("AxisXColor", 0xCC333300);
        funcs["AxisXColor"] = &ViewParamsP::updateAxisXColor;
        AxisYColor = this->handle->GetUnsigned("AxisYColor", 0x33CC3300);
        funcs["AxisYColor"] = &ViewParamsP::updateAxisYColor;
        AxisZColor = this->handle->GetUnsigned("AxisZColor", 0x3333CC00);
        funcs["AxisZColor"] = &ViewParamsP::updateAxisZColor;
        DatumScreenSize = this->handle->GetBool("DatumScreenSize", true);
        funcs["DatumScreenSize"] = &ViewParamsP::updateDatumScreenSize;
        DatumScale = this->handle->GetFloat("DatumScale", 200.0);
        funcs["DatumScale"] = &ViewParamsP::updateDatumScale;
        DatumPlaneSize = this->handle->GetFloat("DatumPlaneSize", 62.0);
        funcs["DatumPlaneSize"] = &ViewParamsP::updateDatumPlaneSize;
        DatumLineSize = this->handle->GetFloat("DatumLineSize", 70.0);
        funcs["DatumLineSize"] = &ViewParamsP::updateDatumLineSize;
        DatumTemporaryScaleFactor = this->handle->GetFloat("DatumTemporaryScaleFactor", 2.0);
        funcs["DatumTemporaryScaleFactor"] = &ViewParamsP::updateDatumTemporaryScaleFactor;
        DatumShowThrough = this->handle->GetBool("DatumShowThrough", true);
        funcs["DatumShowThrough"] = &ViewParamsP::updateDatumShowThrough;
        EyeDistance = this->handle->GetFloat("EyeDistance", 5.0);
        funcs["EyeDistance"] = &ViewParamsP::updateEyeDistance;
        CornerCoordSystem = this->handle->GetBool("CornerCoordSystem", false);
        funcs["CornerCoordSystem"] = &ViewParamsP::updateCornerCoordSystem;
        CornerCoordSystemSize = this->handle->GetInt("CornerCoordSystemSize", 10);
        funcs["CornerCoordSystemSize"] = &ViewParamsP::updateCornerCoordSystemSize;
        ShowAxisCross = this->handle->GetBool("ShowAxisCross", false);
        funcs["ShowAxisCross"] = &ViewParamsP::updateShowAxisCross;
        ShowFPS = this->handle->GetBool("ShowFPS", false);
        funcs["ShowFPS"] = &ViewParamsP::updateShowFPS;
        UseVBO = this->handle->GetBool("UseVBO", false);
        funcs["UseVBO"] = &ViewParamsP::updateUseVBO;
        Orthographic = this->handle->GetBool("Orthographic", true);
        funcs["Orthographic"] = &ViewParamsP::updateOrthographic;
        Perspective = this->handle->GetBool("Perspective", false);
        funcs["Perspective"] = &ViewParamsP::updatePerspective;
        ApplyCameraTypeToAll = this->handle->GetBool("ApplyCameraTypeToAll", false);
        funcs["ApplyCameraTypeToAll"] = &ViewParamsP::updateApplyCameraTypeToAll;
        AntiAliasing = this->handle->GetInt("AntiAliasing", 3);
        funcs["AntiAliasing"] = &ViewParamsP::updateAntiAliasing;
        TransparentObjectRenderType = this->handle->GetInt("TransparentObjectRenderType", 0);
        funcs["TransparentObjectRenderType"] = &ViewParamsP::updateTransparentObjectRenderType;
        InternalTextureFormat = this->handle->GetASCII("InternalTextureFormat", "Default");
        funcs["InternalTextureFormat"] = &ViewParamsP::updateInternalTextureFormat;
        Gradient = this->handle->GetBool("Gradient", true);
        funcs["Gradient"] = &ViewParamsP::updateGradient;
        RadialGradient = this->handle->GetBool("RadialGradient", false);
        funcs["RadialGradient"] = &ViewParamsP::updateRadialGradient;
        Simple = this->handle->GetBool("Simple", false);
        funcs["Simple"] = &ViewParamsP::updateSimple;
        BackgroundColor = this->handle->GetUnsigned("BackgroundColor", 0xEAE5DCFF);
        funcs["BackgroundColor"] = &ViewParamsP::updateBackgroundColor;
        BackgroundColor2 = this->handle->GetUnsigned("BackgroundColor2", 0x333365FF);
        funcs["BackgroundColor2"] = &ViewParamsP::updateBackgroundColor2;
        BackgroundColor3 = this->handle->GetUnsigned("BackgroundColor3", 0xABABC1FF);
        funcs["BackgroundColor3"] = &ViewParamsP::updateBackgroundColor3;
        BackgroundColor4 = this->handle->GetUnsigned("BackgroundColor4", 0x6F6F93FF);
        funcs["BackgroundColor4"] = &ViewParamsP::updateBackgroundColor4;
        UseBackgroundColorMid = this->handle->GetBool("UseBackgroundColorMid", false);
        funcs["UseBackgroundColorMid"] = &ViewParamsP::updateUseBackgroundColorMid;
        EnableHeadlight = this->handle->GetBool("EnableHeadlight", true);
        funcs["EnableHeadlight"] = &ViewParamsP::updateEnableHeadlight;
        HeadlightColor = this->handle->GetUnsigned("HeadlightColor", 0xFFFFFFFF);
        funcs["HeadlightColor"] = &ViewParamsP::updateHeadlightColor;
        HeadlightIntensity = this->handle->GetInt("HeadlightIntensity", 100);
        funcs["HeadlightIntensity"] = &ViewParamsP::updateHeadlightIntensity;
        HeadlightDirection = this->handle->GetASCII("HeadlightDirection", "");
        funcs["HeadlightDirection"] = &ViewParamsP::updateHeadlightDirection;
        BacklightDirection = this->handle->GetASCII("BacklightDirection", "");
        funcs["BacklightDirection"] = &ViewParamsP::updateBacklightDirection;
        EnableFillLight = this->handle->GetBool("EnableFillLight", false);
        funcs["EnableFillLight"] = &ViewParamsP::updateEnableFillLight;
        FillLightColor = this->handle->GetUnsigned("FillLightColor", 0xE6FAFFFF);
        funcs["FillLightColor"] = &ViewParamsP::updateFillLightColor;
        FillLightIntensity = this->handle->GetInt("FillLightIntensity", 60);
        funcs["FillLightIntensity"] = &ViewParamsP::updateFillLightIntensity;
        FillLightDirection = this->handle->GetASCII("FillLightDirection", "");
        funcs["FillLightDirection"] = &ViewParamsP::updateFillLightDirection;
        AmbientLightColor = this->handle->GetUnsigned("AmbientLightColor", 0xFFFFFFFF);
        funcs["AmbientLightColor"] = &ViewParamsP::updateAmbientLightColor;
        AmbientLightIntensity = this->handle->GetInt("AmbientLightIntensity", 20);
        funcs["AmbientLightIntensity"] = &ViewParamsP::updateAmbientLightIntensity;
        NavigationStyle = this->handle->GetASCII("NavigationStyle", "Gui::CADNavigationStyle");
        funcs["NavigationStyle"] = &ViewParamsP::updateNavigationStyle;
        SameStyleForAllViews = this->handle->GetBool("SameStyleForAllViews", true);
        funcs["SameStyleForAllViews"] = &ViewParamsP::updateSameStyleForAllViews;
        OrbitStyle = this->handle->GetInt("OrbitStyle", 1);
        funcs["OrbitStyle"] = &ViewParamsP::updateOrbitStyle;
        RotationMode = this->handle->GetInt("RotationMode", 1);
        funcs["RotationMode"] = &ViewParamsP::updateRotationMode;
        Sensitivity = this->handle->GetFloat("Sensitivity", 2.0);
        funcs["Sensitivity"] = &ViewParamsP::updateSensitivity;
        ResetCursorPosition = this->handle->GetBool("ResetCursorPosition", false);
        funcs["ResetCursorPosition"] = &ViewParamsP::updateResetCursorPosition;
        InvertZoom = this->handle->GetBool("InvertZoom", true);
        funcs["InvertZoom"] = &ViewParamsP::updateInvertZoom;
        ZoomAtCursor = this->handle->GetBool("ZoomAtCursor", true);
        funcs["ZoomAtCursor"] = &ViewParamsP::updateZoomAtCursor;
        ZoomStep = this->handle->GetFloat("ZoomStep", 0.2);
        funcs["ZoomStep"] = &ViewParamsP::updateZoomStep;
        UseNavigationAnimations = this->handle->GetBool("UseNavigationAnimations", true);
        funcs["UseNavigationAnimations"] = &ViewParamsP::updateUseNavigationAnimations;
        UseSpinningAnimations = this->handle->GetBool("UseSpinningAnimations", false);
        funcs["UseSpinningAnimations"] = &ViewParamsP::updateUseSpinningAnimations;
        AnimationDuration = this->handle->GetInt("AnimationDuration", 250);
        funcs["AnimationDuration"] = &ViewParamsP::updateAnimationDuration;
        stopAnimatingIfDeactivated = this->handle->GetInt("stopAnimatingIfDeactivated", 3000);
        funcs["stopAnimatingIfDeactivated"] = &ViewParamsP::updatestopAnimatingIfDeactivated;
        ShowRotationCenter = this->handle->GetBool("ShowRotationCenter", true);
        funcs["ShowRotationCenter"] = &ViewParamsP::updateShowRotationCenter;
        RotationCenterSize = this->handle->GetFloat("RotationCenterSize", 5.0);
        funcs["RotationCenterSize"] = &ViewParamsP::updateRotationCenterSize;
        RotationCenterColor = this->handle->GetUnsigned("RotationCenterColor", 0xFF000033);
        funcs["RotationCenterColor"] = &ViewParamsP::updateRotationCenterColor;
        ViewDirectionStep = this->handle->GetFloat("ViewDirectionStep", 7.5);
        funcs["ViewDirectionStep"] = &ViewParamsP::updateViewDirectionStep;
        ViewDirectionCenter = this->handle->GetInt("ViewDirectionCenter", 0);
        funcs["ViewDirectionCenter"] = &ViewParamsP::updateViewDirectionCenter;
        NewDocumentCameraOrientation = this->handle->GetASCII("NewDocumentCameraOrientation", "Trimetric");
        funcs["NewDocumentCameraOrientation"] = &ViewParamsP::updateNewDocumentCameraOrientation;
        AutoFitToView = this->handle->GetBool("AutoFitToView", true);
        funcs["AutoFitToView"] = &ViewParamsP::updateAutoFitToView;
        ShowNaviCube = this->handle->GetBool("ShowNaviCube", true);
        funcs["ShowNaviCube"] = &ViewParamsP::updateShowNaviCube;
        DisableTouchTilt = this->handle->GetBool("DisableTouchTilt", true);
        funcs["DisableTouchTilt"] = &ViewParamsP::updateDisableTouchTilt;
        NavigationDebug = this->handle->GetBool("NavigationDebug", false);
        funcs["NavigationDebug"] = &ViewParamsP::updateNavigationDebug;
        GestureRollFwdCommand = this->handle->GetASCII("GestureRollFwdCommand", "Std_SelForward");
        funcs["GestureRollFwdCommand"] = &ViewParamsP::updateGestureRollFwdCommand;
        GestureRollBackCommand = this->handle->GetASCII("GestureRollBackCommand", "Std_SelBack");
        funcs["GestureRollBackCommand"] = &ViewParamsP::updateGestureRollBackCommand;
        SaveWBbyTab = this->handle->GetBool("SaveWBbyTab", false);
        funcs["SaveWBbyTab"] = &ViewParamsP::updateSaveWBbyTab;
        CbLabelColor = this->handle->GetUnsigned("CbLabelColor", 0xFFFFFFFF);
        funcs["CbLabelColor"] = &ViewParamsP::updateCbLabelColor;
        CbLabelTextSize = this->handle->GetInt("CbLabelTextSize", 13);
        funcs["CbLabelTextSize"] = &ViewParamsP::updateCbLabelTextSize;
        BoundingBoxFontSize = this->handle->GetFloat("BoundingBoxFontSize", 10.0);
        funcs["BoundingBoxFontSize"] = &ViewParamsP::updateBoundingBoxFontSize;
        DatumPointSize = this->handle->GetFloat("DatumPointSize", 2.5);
        funcs["DatumPointSize"] = &ViewParamsP::updateDatumPointSize;
        LocalCoordinateSystemSize = this->handle->GetFloat("LocalCoordinateSystemSize", 1.0);
        funcs["LocalCoordinateSystemSize"] = &ViewParamsP::updateLocalCoordinateSystemSize;
        DefaultShapeShininess = this->handle->GetInt("DefaultShapeShininess", 37);
        funcs["DefaultShapeShininess"] = &ViewParamsP::updateDefaultShapeShininess;
        DimensionsVisible = this->handle->GetBool("DimensionsVisible", true);
        funcs["DimensionsVisible"] = &ViewParamsP::updateDimensionsVisible;
        Dimensions3dVisible = this->handle->GetBool("Dimensions3dVisible", true);
        funcs["Dimensions3dVisible"] = &ViewParamsP::updateDimensions3dVisible;
        DimensionsDeltaVisible = this->handle->GetBool("DimensionsDeltaVisible", true);
        funcs["DimensionsDeltaVisible"] = &ViewParamsP::updateDimensionsDeltaVisible;
        SavePicture = this->handle->GetASCII("SavePicture", "");
        funcs["SavePicture"] = &ViewParamsP::updateSavePicture;
        HeadlightRotationX = this->handle->GetFloat("HeadlightRotationX", 0.0);
        funcs["HeadlightRotationX"] = &ViewParamsP::updateHeadlightRotationX;
        HeadlightRotationY = this->handle->GetFloat("HeadlightRotationY", 0.0);
        funcs["HeadlightRotationY"] = &ViewParamsP::updateHeadlightRotationY;
        HeadlightRotationZ = this->handle->GetFloat("HeadlightRotationZ", 0.0);
        funcs["HeadlightRotationZ"] = &ViewParamsP::updateHeadlightRotationZ;
        HeadlightRotationW = this->handle->GetFloat("HeadlightRotationW", 1.0);
        funcs["HeadlightRotationW"] = &ViewParamsP::updateHeadlightRotationW;
        TestDrainHoldMS = this->handle->GetInt("TestDrainHoldMS", 0);
        funcs["TestDrainHoldMS"] = &ViewParamsP::updateTestDrainHoldMS;
    }

    // Auto generated code (Tools/params_utils.py:define)
    ~ViewParamsP() override = default;

    // Auto generated code (Tools/params_utils.py:define)
    void OnChange(Base::Subject<const char*> &, const char* sReason) override {
        if(!sReason)
            return;
        auto it = funcs.find(sReason);
        if(it == funcs.end())
            return;
        it->second(this);
        ViewParams::onViewParamChanged(sReason);
    }


    // Auto generated code (Tools/params_utils.py:define)
    static void updateUseViewArea(ViewParamsP *self) {
        self->UseViewArea = self->handle->GetBool("UseViewArea", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateUseNewSelection(ViewParamsP *self) {
        self->UseNewSelection = self->handle->GetBool("UseNewSelection", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateUseSelectionRoot(ViewParamsP *self) {
        self->UseSelectionRoot = self->handle->GetBool("UseSelectionRoot", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateEnableSelection(ViewParamsP *self) {
        self->EnableSelection = self->handle->GetBool("EnableSelection", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateEnablePreselection(ViewParamsP *self) {
        self->EnablePreselection = self->handle->GetBool("EnablePreselection", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateRenderCache(ViewParamsP *self) {
        auto v = self->handle->GetInt("RenderCache", 3);
        if (self->RenderCache.exchange(v) != v) {
            ViewParams::onRenderCacheChanged();
        }
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateUnifiedCanvas(ViewParamsP *self) {
        auto v = self->handle->GetBool("UnifiedCanvas", false);
        if (self->UnifiedCanvas.exchange(v) != v) {
            ViewParams::onUnifiedCanvasChanged();
        }
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateRandomColor(ViewParamsP *self) {
        self->RandomColor = self->handle->GetBool("RandomColor", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateBoundingBoxColor(ViewParamsP *self) {
        self->BoundingBoxColor = self->handle->GetUnsigned("BoundingBoxColor", 0xFFFFFFFF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateAnnotationTextColor(ViewParamsP *self) {
        self->AnnotationTextColor = self->handle->GetUnsigned("AnnotationTextColor", 0xFFFFFFFF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateCursorCrosshairColor(ViewParamsP *self) {
        self->CursorCrosshairColor = self->handle->GetUnsigned("CursorCrosshairColor", 0xFFFFFFFF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateHighlightColor(ViewParamsP *self) {
        self->HighlightColor = self->handle->GetUnsigned("HighlightColor", 0xE1E114FF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSelectionColor(ViewParamsP *self) {
        self->SelectionColor = self->handle->GetUnsigned("SelectionColor", 0x1CAD1CFF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateMarkerSize(ViewParamsP *self) {
        self->MarkerSize = self->handle->GetInt("MarkerSize", 7);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDefaultLinkColor(ViewParamsP *self) {
        self->DefaultLinkColor = self->handle->GetUnsigned("DefaultLinkColor", 0x66FFFFFF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDefaultShapeLineColor(ViewParamsP *self) {
        self->DefaultShapeLineColor = self->handle->GetUnsigned("DefaultShapeLineColor", 0x191919FF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDefaultShapeVertexColor(ViewParamsP *self) {
        self->DefaultShapeVertexColor = self->handle->GetUnsigned("DefaultShapeVertexColor", 0x191919FF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDefaultShapeColor(ViewParamsP *self) {
        self->DefaultShapeColor = self->handle->GetUnsigned("DefaultShapeColor", 0xCCCCE6FF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDefaultShapeTransparency(ViewParamsP *self) {
        self->DefaultShapeTransparency = self->handle->GetInt("DefaultShapeTransparency", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDefaultShapeLineWidth(ViewParamsP *self) {
        self->DefaultShapeLineWidth = self->handle->GetInt("DefaultShapeLineWidth", 2);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDefaultShapePointSize(ViewParamsP *self) {
        self->DefaultShapePointSize = self->handle->GetInt("DefaultShapePointSize", 2);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateCoinCycleCheck(ViewParamsP *self) {
        self->CoinCycleCheck = self->handle->GetBool("CoinCycleCheck", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateEnablePropertyViewForInactiveDocument(ViewParamsP *self) {
        self->EnablePropertyViewForInactiveDocument = self->handle->GetBool("EnablePropertyViewForInactiveDocument", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShowSelectionBoundingBox(ViewParamsP *self) {
        self->ShowSelectionBoundingBox = self->handle->GetBool("ShowSelectionBoundingBox", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShowSelectionBoundingBoxThreshold(ViewParamsP *self) {
        self->ShowSelectionBoundingBoxThreshold = self->handle->GetInt("ShowSelectionBoundingBoxThreshold", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateUpdateSelectionVisual(ViewParamsP *self) {
        self->UpdateSelectionVisual = self->handle->GetBool("UpdateSelectionVisual", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLinkChildrenDirect(ViewParamsP *self) {
        self->LinkChildrenDirect = self->handle->GetBool("LinkChildrenDirect", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShowSelectionOnTop(ViewParamsP *self) {
        auto v = self->handle->GetBool("ShowSelectionOnTop", true);
        if (self->ShowSelectionOnTop.exchange(v) != v) {
            ViewParams::onShowSelectionOnTopChanged();
        }
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShowPreSelectedFaceOnTop(ViewParamsP *self) {
        self->ShowPreSelectedFaceOnTop = self->handle->GetBool("ShowPreSelectedFaceOnTop", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShowPreSelectedFaceOutline(ViewParamsP *self) {
        self->ShowPreSelectedFaceOutline = self->handle->GetBool("ShowPreSelectedFaceOutline", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShowSelectedFaceOutline(ViewParamsP *self) {
        self->ShowSelectedFaceOutline = self->handle->GetBool("ShowSelectedFaceOutline", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateOutlineThicken(ViewParamsP *self) {
        self->OutlineThicken = self->handle->GetFloat("OutlineThicken", 4);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateNoSelFaceHighlightWithOutline(ViewParamsP *self) {
        self->NoSelFaceHighlightWithOutline = self->handle->GetBool("NoSelFaceHighlightWithOutline", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateNoPreSelFaceHighlightWithOutline(ViewParamsP *self) {
        self->NoPreSelFaceHighlightWithOutline = self->handle->GetBool("NoPreSelFaceHighlightWithOutline", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateAutoTransparentPick(ViewParamsP *self) {
        self->AutoTransparentPick = self->handle->GetBool("AutoTransparentPick", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSelectElementOnTop(ViewParamsP *self) {
        self->SelectElementOnTop = self->handle->GetBool("SelectElementOnTop", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateTransparencyOnTop(ViewParamsP *self) {
        self->TransparencyOnTop = self->handle->GetFloat("TransparencyOnTop", 0.5);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateHiddenLineSync(ViewParamsP *self) {
        self->HiddenLineSync = self->handle->GetInt("HiddenLineSync", 1);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateHiddenLineSelectionOnTop(ViewParamsP *self) {
        self->HiddenLineSelectionOnTop = self->handle->GetBool("HiddenLineSelectionOnTop", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePartialHighlightOnFullSelect(ViewParamsP *self) {
        self->PartialHighlightOnFullSelect = self->handle->GetBool("PartialHighlightOnFullSelect", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSelectionLineThicken(ViewParamsP *self) {
        self->SelectionLineThicken = self->handle->GetFloat("SelectionLineThicken", 1.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSelectionLineMaxWidth(ViewParamsP *self) {
        self->SelectionLineMaxWidth = self->handle->GetFloat("SelectionLineMaxWidth", 4.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSelectionPointScale(ViewParamsP *self) {
        self->SelectionPointScale = self->handle->GetFloat("SelectionPointScale", 1.5);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSelectionPointMaxSize(ViewParamsP *self) {
        self->SelectionPointMaxSize = self->handle->GetFloat("SelectionPointMaxSize", 6.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePickRadius(ViewParamsP *self) {
        self->PickRadius = self->handle->GetFloat("PickRadius", 5.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateTouchLoupeLift(ViewParamsP *self) {
        self->TouchLoupeLift = self->handle->GetFloat("TouchLoupeLift", 28.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSelectionTransparency(ViewParamsP *self) {
        self->SelectionTransparency = self->handle->GetFloat("SelectionTransparency", 0.5);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSelectionLinePattern(ViewParamsP *self) {
        self->SelectionLinePattern = self->handle->GetInt("SelectionLinePattern", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSelectionLinePatternScale(ViewParamsP *self) {
        self->SelectionLinePatternScale = self->handle->GetInt("SelectionLinePatternScale", 1);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSelectionHiddenLineWidth(ViewParamsP *self) {
        self->SelectionHiddenLineWidth = self->handle->GetFloat("SelectionHiddenLineWidth", 1.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSelectionBBoxLineWidth(ViewParamsP *self) {
        self->SelectionBBoxLineWidth = self->handle->GetFloat("SelectionBBoxLineWidth", 3.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShowHighlightEdgeOnly(ViewParamsP *self) {
        self->ShowHighlightEdgeOnly = self->handle->GetBool("ShowHighlightEdgeOnly", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePreSelectionDelay(ViewParamsP *self) {
        self->PreSelectionDelay = self->handle->GetFloat("PreSelectionDelay", 0.1);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePickBackFaceDelay(ViewParamsP *self) {
        self->PickBackFaceDelay = self->handle->GetInt("PickBackFaceDelay", 2);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateUseNewRayPick(ViewParamsP *self) {
        self->UseNewRayPick = self->handle->GetBool("UseNewRayPick", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateViewSelectionExtendFactor(ViewParamsP *self) {
        self->ViewSelectionExtendFactor = self->handle->GetFloat("ViewSelectionExtendFactor", 0.5);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateUseTightBoundingBox(ViewParamsP *self) {
        self->UseTightBoundingBox = self->handle->GetBool("UseTightBoundingBox", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateUseBoundingBoxCache(ViewParamsP *self) {
        self->UseBoundingBoxCache = self->handle->GetBool("UseBoundingBoxCache", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateRenderProjectedBBox(ViewParamsP *self) {
        self->RenderProjectedBBox = self->handle->GetBool("RenderProjectedBBox", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSelectionFaceWire(ViewParamsP *self) {
        self->SelectionFaceWire = self->handle->GetBool("SelectionFaceWire", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateNewDocumentCameraScale(ViewParamsP *self) {
        self->NewDocumentCameraScale = self->handle->GetFloat("NewDocumentCameraScale", 100.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateMaxOnTopSelections(ViewParamsP *self) {
        self->MaxOnTopSelections = self->handle->GetInt("MaxOnTopSelections", 100);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateMaxViewSelections(ViewParamsP *self) {
        self->MaxViewSelections = self->handle->GetInt("MaxViewSelections", 100);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateMaxSelectionNotification(ViewParamsP *self) {
        self->MaxSelectionNotification = self->handle->GetInt("MaxSelectionNotification", 100);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateMapChildrenPlacement(ViewParamsP *self) {
        auto v = self->handle->GetBool("MapChildrenPlacement", false);
        if (self->MapChildrenPlacement.exchange(v) != v) {
            ViewParams::onMapChildrenPlacementChanged();
        }
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateEditingTransparency(ViewParamsP *self) {
        self->EditingTransparency = self->handle->GetFloat("EditingTransparency", 0.5);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePerViewEdit(ViewParamsP *self) {
        self->PerViewEdit = self->handle->GetBool("PerViewEdit", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateEditStepEachChange(ViewParamsP *self) {
        self->EditStepEachChange = self->handle->GetBool("EditStepEachChange", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePerViewSelection(ViewParamsP *self) {
        self->PerViewSelection = self->handle->GetBool("PerViewSelection", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateTaskPanelInView(ViewParamsP *self) {
        auto v = self->handle->GetBool("TaskPanelInView", false);
        if (self->TaskPanelInView.exchange(v) != v) {
            ViewParams::onTaskPanelInViewChanged();
        }
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDraggerScale(ViewParamsP *self) {
        self->DraggerScale = self->handle->GetFloat("DraggerScale", 0.03);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateHiddenLineTransparency(ViewParamsP *self) {
        self->HiddenLineTransparency = self->handle->GetFloat("HiddenLineTransparency", 0.4);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateHiddenLineOverrideTransparency(ViewParamsP *self) {
        self->HiddenLineOverrideTransparency = self->handle->GetBool("HiddenLineOverrideTransparency", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateHiddenLineFaceColor(ViewParamsP *self) {
        self->HiddenLineFaceColor = self->handle->GetUnsigned("HiddenLineFaceColor", 0xFFFFFFFF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateHiddenLineOverrideFaceColor(ViewParamsP *self) {
        self->HiddenLineOverrideFaceColor = self->handle->GetBool("HiddenLineOverrideFaceColor", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateHiddenLineColor(ViewParamsP *self) {
        self->HiddenLineColor = self->handle->GetUnsigned("HiddenLineColor", 0x000000FF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateHiddenLineOverrideColor(ViewParamsP *self) {
        self->HiddenLineOverrideColor = self->handle->GetBool("HiddenLineOverrideColor", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateHiddenLineBackground(ViewParamsP *self) {
        self->HiddenLineBackground = self->handle->GetUnsigned("HiddenLineBackground", 0xFFFFFFFF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateHiddenLineOverrideBackground(ViewParamsP *self) {
        self->HiddenLineOverrideBackground = self->handle->GetBool("HiddenLineOverrideBackground", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateHiddenLineShaded(ViewParamsP *self) {
        self->HiddenLineShaded = self->handle->GetBool("HiddenLineShaded", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateHiddenLineShowOutline(ViewParamsP *self) {
        self->HiddenLineShowOutline = self->handle->GetBool("HiddenLineShowOutline", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateHiddenLinePerFaceOutline(ViewParamsP *self) {
        self->HiddenLinePerFaceOutline = self->handle->GetBool("HiddenLinePerFaceOutline", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateHiddenLineSceneOutline(ViewParamsP *self) {
        self->HiddenLineSceneOutline = self->handle->GetBool("HiddenLineSceneOutline", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateHiddenLineOutlineWidth(ViewParamsP *self) {
        self->HiddenLineOutlineWidth = self->handle->GetFloat("HiddenLineOutlineWidth", 0.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateHiddenLineWidth(ViewParamsP *self) {
        self->HiddenLineWidth = self->handle->GetFloat("HiddenLineWidth", 1.5);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateHiddenLinePointSize(ViewParamsP *self) {
        self->HiddenLinePointSize = self->handle->GetFloat("HiddenLinePointSize", 2);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateHiddenLineHideSeam(ViewParamsP *self) {
        self->HiddenLineHideSeam = self->handle->GetBool("HiddenLineHideSeam", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateHiddenLineHideVertex(ViewParamsP *self) {
        self->HiddenLineHideVertex = self->handle->GetBool("HiddenLineHideVertex", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateHiddenLineHideFace(ViewParamsP *self) {
        self->HiddenLineHideFace = self->handle->GetBool("HiddenLineHideFace", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateStatusMessageTimeout(ViewParamsP *self) {
        self->StatusMessageTimeout = self->handle->GetInt("StatusMessageTimeout", 5000);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShadowSync(ViewParamsP *self) {
        self->ShadowSync = self->handle->GetInt("ShadowSync", 1);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShadowFlatLines(ViewParamsP *self) {
        self->ShadowFlatLines = self->handle->GetBool("ShadowFlatLines", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShadowDisplayMode(ViewParamsP *self) {
        self->ShadowDisplayMode = self->handle->GetInt("ShadowDisplayMode", 2);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShadowLightDirectionX(ViewParamsP *self) {
        self->ShadowLightDirectionX = self->handle->GetFloat("ShadowLightDirectionX", -1.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShadowLightDirectionY(ViewParamsP *self) {
        self->ShadowLightDirectionY = self->handle->GetFloat("ShadowLightDirectionY", -1.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShadowLightDirectionZ(ViewParamsP *self) {
        self->ShadowLightDirectionZ = self->handle->GetFloat("ShadowLightDirectionZ", -1.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShadowShowGround(ViewParamsP *self) {
        self->ShadowShowGround = self->handle->GetBool("ShadowShowGround", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShadowGroundBackFaceCull(ViewParamsP *self) {
        self->ShadowGroundBackFaceCull = self->handle->GetBool("ShadowGroundBackFaceCull", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShadowGroundScale(ViewParamsP *self) {
        self->ShadowGroundScale = self->handle->GetFloat("ShadowGroundScale", 2.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShadowGroundColor(ViewParamsP *self) {
        self->ShadowGroundColor = self->handle->GetUnsigned("ShadowGroundColor", 0x7D7D7DFF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShadowGroundBumpMap(ViewParamsP *self) {
        auto v = self->handle->GetASCII("ShadowGroundBumpMap", "");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->ShadowGroundBumpMap = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShadowGroundTexture(ViewParamsP *self) {
        auto v = self->handle->GetASCII("ShadowGroundTexture", "");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->ShadowGroundTexture = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShadowGroundTextureSize(ViewParamsP *self) {
        self->ShadowGroundTextureSize = self->handle->GetFloat("ShadowGroundTextureSize", 100.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShadowTransparency(ViewParamsP *self) {
        self->ShadowTransparency = self->handle->GetFloat("ShadowTransparency", 0.2);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShadowGroundTransparency(ViewParamsP *self) {
        self->ShadowGroundTransparency = self->handle->GetFloat("ShadowGroundTransparency", 1.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShadowGroundShading(ViewParamsP *self) {
        self->ShadowGroundShading = self->handle->GetBool("ShadowGroundShading", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShadowExtraRedraw(ViewParamsP *self) {
        self->ShadowExtraRedraw = self->handle->GetBool("ShadowExtraRedraw", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShadowSmoothBorder(ViewParamsP *self) {
        self->ShadowSmoothBorder = self->handle->GetInt("ShadowSmoothBorder", 40);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShadowSpreadSize(ViewParamsP *self) {
        self->ShadowSpreadSize = self->handle->GetInt("ShadowSpreadSize", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShadowSpreadSampleSize(ViewParamsP *self) {
        self->ShadowSpreadSampleSize = self->handle->GetInt("ShadowSpreadSampleSize", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShadowPrecision(ViewParamsP *self) {
        self->ShadowPrecision = self->handle->GetFloat("ShadowPrecision", 1.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShadowEpsilon(ViewParamsP *self) {
        self->ShadowEpsilon = self->handle->GetFloat("ShadowEpsilon", 1e-05);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShadowEpsilonMinimum(ViewParamsP *self) {
        self->ShadowEpsilonMinimum = self->handle->GetFloat("ShadowEpsilonMinimum", 1e-06);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShadowThreshold(ViewParamsP *self) {
        self->ShadowThreshold = self->handle->GetFloat("ShadowThreshold", 0.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShadowBoundBoxScale(ViewParamsP *self) {
        self->ShadowBoundBoxScale = self->handle->GetFloat("ShadowBoundBoxScale", 1.2);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShadowMaxDistance(ViewParamsP *self) {
        self->ShadowMaxDistance = self->handle->GetFloat("ShadowMaxDistance", 0.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShadowTransparentShadow(ViewParamsP *self) {
        self->ShadowTransparentShadow = self->handle->GetBool("ShadowTransparentShadow", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShadowUpdateGround(ViewParamsP *self) {
        self->ShadowUpdateGround = self->handle->GetBool("ShadowUpdateGround", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePropertyViewTimer(ViewParamsP *self) {
        self->PropertyViewTimer = self->handle->GetUnsigned("PropertyViewTimer", 100);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateHierarchyAscend(ViewParamsP *self) {
        self->HierarchyAscend = self->handle->GetBool("HierarchyAscend", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateCommandHistorySize(ViewParamsP *self) {
        self->CommandHistorySize = self->handle->GetInt("CommandHistorySize", 20);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePieMenuIconSize(ViewParamsP *self) {
        self->PieMenuIconSize = self->handle->GetInt("PieMenuIconSize", 24);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePieMenuRadius(ViewParamsP *self) {
        self->PieMenuRadius = self->handle->GetInt("PieMenuRadius", 100);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePieMenuTriggerRadius(ViewParamsP *self) {
        self->PieMenuTriggerRadius = self->handle->GetInt("PieMenuTriggerRadius", 60);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePieMenuFontSize(ViewParamsP *self) {
        self->PieMenuFontSize = self->handle->GetInt("PieMenuFontSize", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePieMenuTriggerDelay(ViewParamsP *self) {
        self->PieMenuTriggerDelay = self->handle->GetInt("PieMenuTriggerDelay", 200);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePieMenuTriggerAction(ViewParamsP *self) {
        self->PieMenuTriggerAction = self->handle->GetBool("PieMenuTriggerAction", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePieMenuAnimationDuration(ViewParamsP *self) {
        self->PieMenuAnimationDuration = self->handle->GetInt("PieMenuAnimationDuration", 250);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePieMenuAnimationCurve(ViewParamsP *self) {
        self->PieMenuAnimationCurve = self->handle->GetInt("PieMenuAnimationCurve", 38);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePieMenuCenterRadius(ViewParamsP *self) {
        self->PieMenuCenterRadius = self->handle->GetInt("PieMenuCenterRadius", 10);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePieMenuPopup(ViewParamsP *self) {
        self->PieMenuPopup = self->handle->GetBool("PieMenuPopup", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateStickyTaskControl(ViewParamsP *self) {
        self->StickyTaskControl = self->handle->GetBool("StickyTaskControl", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateColorOnTop(ViewParamsP *self) {
        self->ColorOnTop = self->handle->GetBool("ColorOnTop", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateAutoSortWBList(ViewParamsP *self) {
        self->AutoSortWBList = self->handle->GetBool("AutoSortWBList", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateMaxCameraAnimatePeriod(ViewParamsP *self) {
        self->MaxCameraAnimatePeriod = self->handle->GetInt("MaxCameraAnimatePeriod", 3000);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateTaskNoWheelFocus(ViewParamsP *self) {
        self->TaskNoWheelFocus = self->handle->GetBool("TaskNoWheelFocus", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateGestureLongPressRotationCenter(ViewParamsP *self) {
        self->GestureLongPressRotationCenter = self->handle->GetBool("GestureLongPressRotationCenter", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateCheckWidgetPlacementOnRestore(ViewParamsP *self) {
        self->CheckWidgetPlacementOnRestore = self->handle->GetBool("CheckWidgetPlacementOnRestore", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateTextCursorWidth(ViewParamsP *self) {
        auto v = self->handle->GetInt("TextCursorWidth", 1);
        if (self->TextCursorWidth.exchange(v) != v) {
            ViewParams::onTextCursorWidthChanged();
        }
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePreselectionToolTipCorner(ViewParamsP *self) {
        self->PreselectionToolTipCorner = self->handle->GetInt("PreselectionToolTipCorner", 3);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePreselectionToolTipOffsetX(ViewParamsP *self) {
        self->PreselectionToolTipOffsetX = self->handle->GetInt("PreselectionToolTipOffsetX", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePreselectionToolTipOffsetY(ViewParamsP *self) {
        self->PreselectionToolTipOffsetY = self->handle->GetInt("PreselectionToolTipOffsetY", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePreselectionToolTipFontSize(ViewParamsP *self) {
        self->PreselectionToolTipFontSize = self->handle->GetInt("PreselectionToolTipFontSize", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSectionFill(ViewParamsP *self) {
        self->SectionFill = self->handle->GetBool("SectionFill", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSectionFillInvert(ViewParamsP *self) {
        self->SectionFillInvert = self->handle->GetBool("SectionFillInvert", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSectionConcave(ViewParamsP *self) {
        self->SectionConcave = self->handle->GetBool("SectionConcave", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateNoSectionOnTop(ViewParamsP *self) {
        self->NoSectionOnTop = self->handle->GetBool("NoSectionOnTop", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSectionHatchTextureScale(ViewParamsP *self) {
        self->SectionHatchTextureScale = self->handle->GetFloat("SectionHatchTextureScale", 1.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSectionHatchTexture(ViewParamsP *self) {
        auto v = self->handle->GetASCII("SectionHatchTexture", ":icons/section-hatch.png");
        {
            std::unique_lock<std::shared_mutex> guard(self->valueLock);
            if (self->SectionHatchTexture == v) {
                return;
            }
            self->SectionHatchTexture = std::move(v);
        }
        ViewParams::onSectionHatchTextureChanged();
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSectionHatchTextureEnable(ViewParamsP *self) {
        self->SectionHatchTextureEnable = self->handle->GetBool("SectionHatchTextureEnable", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSectionFillGroup(ViewParamsP *self) {
        self->SectionFillGroup = self->handle->GetBool("SectionFillGroup", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShowClipPlane(ViewParamsP *self) {
        self->ShowClipPlane = self->handle->GetBool("ShowClipPlane", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateClipPlaneSize(ViewParamsP *self) {
        self->ClipPlaneSize = self->handle->GetFloat("ClipPlaneSize", 40.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateClipPlaneColor(ViewParamsP *self) {
        auto v = self->handle->GetASCII("ClipPlaneColor", "cyan");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->ClipPlaneColor = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateClipPlaneLineWidth(ViewParamsP *self) {
        self->ClipPlaneLineWidth = self->handle->GetFloat("ClipPlaneLineWidth", 2.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateTransformOnTop(ViewParamsP *self) {
        self->TransformOnTop = self->handle->GetBool("TransformOnTop", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSelectionColorDifference(ViewParamsP *self) {
        self->SelectionColorDifference = self->handle->GetFloat("SelectionColorDifference", 25.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateRenderCacheMergeCount(ViewParamsP *self) {
        self->RenderCacheMergeCount = self->handle->GetInt("RenderCacheMergeCount", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateRenderCacheMergeCountMin(ViewParamsP *self) {
        self->RenderCacheMergeCountMin = self->handle->GetInt("RenderCacheMergeCountMin", 10);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateRenderCacheMergeCountMax(ViewParamsP *self) {
        self->RenderCacheMergeCountMax = self->handle->GetInt("RenderCacheMergeCountMax", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateRenderCacheMergeDepthMax(ViewParamsP *self) {
        self->RenderCacheMergeDepthMax = self->handle->GetInt("RenderCacheMergeDepthMax", -1);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateRenderCacheMergeDepthMin(ViewParamsP *self) {
        self->RenderCacheMergeDepthMin = self->handle->GetInt("RenderCacheMergeDepthMin", 1);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateRenderCacheKeepMax(ViewParamsP *self) {
        self->RenderCacheKeepMax = self->handle->GetInt("RenderCacheKeepMax", 32);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateRenderCacheIncremental(ViewParamsP *self) {
        self->RenderCacheIncremental = self->handle->GetInt("RenderCacheIncremental", 1);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateRenderCacheMeshReuse(ViewParamsP *self) {
        self->RenderCacheMeshReuse = self->handle->GetInt("RenderCacheMeshReuse", 1);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLiveImportRedrawInterval(ViewParamsP *self) {
        self->LiveImportRedrawInterval = self->handle->GetInt("LiveImportRedrawInterval", 200);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLiveImportRedrawBudget(ViewParamsP *self) {
        self->LiveImportRedrawBudget = self->handle->GetInt("LiveImportRedrawBudget", 10);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLiveImportPumpInterval(ViewParamsP *self) {
        self->LiveImportPumpInterval = self->handle->GetInt("LiveImportPumpInterval", 50);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateRenderHighlightPolygonOffsetFactor(ViewParamsP *self) {
        self->RenderHighlightPolygonOffsetFactor = self->handle->GetFloat("RenderHighlightPolygonOffsetFactor", 1);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateRenderHighlightPolygonOffsetUnits(ViewParamsP *self) {
        self->RenderHighlightPolygonOffsetUnits = self->handle->GetFloat("RenderHighlightPolygonOffsetUnits", 1);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateForceSolidSingleSideLighting(ViewParamsP *self) {
        auto v = self->handle->GetBool("ForceSolidSingleSideLighting", true);
        if (self->ForceSolidSingleSideLighting.exchange(v) != v) {
            ViewParams::onForceSolidSingleSideLightingChanged();
        }
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDefaultFontSize(ViewParamsP *self) {
        auto v = self->handle->GetInt("DefaultFontSize", 0);
        if (self->DefaultFontSize.exchange(v) != v) {
            ViewParams::onDefaultFontSizeChanged();
        }
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateEnableTaskPanelKeyTranslate(ViewParamsP *self) {
        auto v = self->handle->GetBool("EnableTaskPanelKeyTranslate", false);
        if (self->EnableTaskPanelKeyTranslate.exchange(v) != v) {
            ViewParams::onEnableTaskPanelKeyTranslateChanged();
        }
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateEscapeEndsEdit(ViewParamsP *self) {
        self->EscapeEndsEdit = self->handle->GetBool("EscapeEndsEdit", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateEnableMenuBarCheckBox(ViewParamsP *self) {
        self->EnableMenuBarCheckBox = self->handle->GetBool("EnableMenuBarCheckBox", FC_ENABLE_MENUBAR_CHECKBOX);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateEnableBacklight(ViewParamsP *self) {
        self->EnableBacklight = self->handle->GetBool("EnableBacklight", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateBacklightColor(ViewParamsP *self) {
        self->BacklightColor = self->handle->GetUnsigned("BacklightColor", 0xFFFFFFFF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateBacklightIntensity(ViewParamsP *self) {
        self->BacklightIntensity = self->handle->GetInt("BacklightIntensity", 100);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateOverrideSelectability(ViewParamsP *self) {
        self->OverrideSelectability = self->handle->GetBool("OverrideSelectability", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSelectionStackSize(ViewParamsP *self) {
        self->SelectionStackSize = self->handle->GetUnsigned("SelectionStackSize", 30);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDefaultDrawStyle(ViewParamsP *self) {
        self->DefaultDrawStyle = self->handle->GetInt("DefaultDrawStyle", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateToolTipIconSize(ViewParamsP *self) {
        self->ToolTipIconSize = self->handle->GetInt("ToolTipIconSize", 64);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateToolTipDisable(ViewParamsP *self) {
        self->ToolTipDisable = self->handle->GetBool("ToolTipDisable", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateAxisXColor(ViewParamsP *self) {
        self->AxisXColor = self->handle->GetUnsigned("AxisXColor", 0xCC333300);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateAxisYColor(ViewParamsP *self) {
        self->AxisYColor = self->handle->GetUnsigned("AxisYColor", 0x33CC3300);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateAxisZColor(ViewParamsP *self) {
        self->AxisZColor = self->handle->GetUnsigned("AxisZColor", 0x3333CC00);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDatumScreenSize(ViewParamsP *self) {
        self->DatumScreenSize = self->handle->GetBool("DatumScreenSize", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDatumScale(ViewParamsP *self) {
        self->DatumScale = self->handle->GetFloat("DatumScale", 200.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDatumPlaneSize(ViewParamsP *self) {
        self->DatumPlaneSize = self->handle->GetFloat("DatumPlaneSize", 62.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDatumLineSize(ViewParamsP *self) {
        self->DatumLineSize = self->handle->GetFloat("DatumLineSize", 70.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDatumTemporaryScaleFactor(ViewParamsP *self) {
        self->DatumTemporaryScaleFactor = self->handle->GetFloat("DatumTemporaryScaleFactor", 2.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDatumShowThrough(ViewParamsP *self) {
        self->DatumShowThrough = self->handle->GetBool("DatumShowThrough", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateEyeDistance(ViewParamsP *self) {
        self->EyeDistance = self->handle->GetFloat("EyeDistance", 5.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateCornerCoordSystem(ViewParamsP *self) {
        self->CornerCoordSystem = self->handle->GetBool("CornerCoordSystem", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateCornerCoordSystemSize(ViewParamsP *self) {
        self->CornerCoordSystemSize = self->handle->GetInt("CornerCoordSystemSize", 10);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShowAxisCross(ViewParamsP *self) {
        self->ShowAxisCross = self->handle->GetBool("ShowAxisCross", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShowFPS(ViewParamsP *self) {
        self->ShowFPS = self->handle->GetBool("ShowFPS", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateUseVBO(ViewParamsP *self) {
        self->UseVBO = self->handle->GetBool("UseVBO", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateOrthographic(ViewParamsP *self) {
        self->Orthographic = self->handle->GetBool("Orthographic", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePerspective(ViewParamsP *self) {
        self->Perspective = self->handle->GetBool("Perspective", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateApplyCameraTypeToAll(ViewParamsP *self) {
        self->ApplyCameraTypeToAll = self->handle->GetBool("ApplyCameraTypeToAll", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateAntiAliasing(ViewParamsP *self) {
        self->AntiAliasing = self->handle->GetInt("AntiAliasing", 3);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateTransparentObjectRenderType(ViewParamsP *self) {
        self->TransparentObjectRenderType = self->handle->GetInt("TransparentObjectRenderType", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateInternalTextureFormat(ViewParamsP *self) {
        auto v = self->handle->GetASCII("InternalTextureFormat", "Default");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->InternalTextureFormat = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateGradient(ViewParamsP *self) {
        self->Gradient = self->handle->GetBool("Gradient", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateRadialGradient(ViewParamsP *self) {
        self->RadialGradient = self->handle->GetBool("RadialGradient", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSimple(ViewParamsP *self) {
        self->Simple = self->handle->GetBool("Simple", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateBackgroundColor(ViewParamsP *self) {
        self->BackgroundColor = self->handle->GetUnsigned("BackgroundColor", 0xEAE5DCFF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateBackgroundColor2(ViewParamsP *self) {
        self->BackgroundColor2 = self->handle->GetUnsigned("BackgroundColor2", 0x333365FF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateBackgroundColor3(ViewParamsP *self) {
        self->BackgroundColor3 = self->handle->GetUnsigned("BackgroundColor3", 0xABABC1FF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateBackgroundColor4(ViewParamsP *self) {
        self->BackgroundColor4 = self->handle->GetUnsigned("BackgroundColor4", 0x6F6F93FF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateUseBackgroundColorMid(ViewParamsP *self) {
        self->UseBackgroundColorMid = self->handle->GetBool("UseBackgroundColorMid", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateEnableHeadlight(ViewParamsP *self) {
        self->EnableHeadlight = self->handle->GetBool("EnableHeadlight", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateHeadlightColor(ViewParamsP *self) {
        self->HeadlightColor = self->handle->GetUnsigned("HeadlightColor", 0xFFFFFFFF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateHeadlightIntensity(ViewParamsP *self) {
        self->HeadlightIntensity = self->handle->GetInt("HeadlightIntensity", 100);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateHeadlightDirection(ViewParamsP *self) {
        auto v = self->handle->GetASCII("HeadlightDirection", "");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->HeadlightDirection = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateBacklightDirection(ViewParamsP *self) {
        auto v = self->handle->GetASCII("BacklightDirection", "");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->BacklightDirection = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateEnableFillLight(ViewParamsP *self) {
        self->EnableFillLight = self->handle->GetBool("EnableFillLight", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateFillLightColor(ViewParamsP *self) {
        self->FillLightColor = self->handle->GetUnsigned("FillLightColor", 0xE6FAFFFF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateFillLightIntensity(ViewParamsP *self) {
        self->FillLightIntensity = self->handle->GetInt("FillLightIntensity", 60);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateFillLightDirection(ViewParamsP *self) {
        auto v = self->handle->GetASCII("FillLightDirection", "");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->FillLightDirection = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateAmbientLightColor(ViewParamsP *self) {
        self->AmbientLightColor = self->handle->GetUnsigned("AmbientLightColor", 0xFFFFFFFF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateAmbientLightIntensity(ViewParamsP *self) {
        self->AmbientLightIntensity = self->handle->GetInt("AmbientLightIntensity", 20);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateNavigationStyle(ViewParamsP *self) {
        auto v = self->handle->GetASCII("NavigationStyle", "Gui::CADNavigationStyle");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->NavigationStyle = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSameStyleForAllViews(ViewParamsP *self) {
        self->SameStyleForAllViews = self->handle->GetBool("SameStyleForAllViews", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateOrbitStyle(ViewParamsP *self) {
        self->OrbitStyle = self->handle->GetInt("OrbitStyle", 1);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateRotationMode(ViewParamsP *self) {
        self->RotationMode = self->handle->GetInt("RotationMode", 1);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSensitivity(ViewParamsP *self) {
        self->Sensitivity = self->handle->GetFloat("Sensitivity", 2.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateResetCursorPosition(ViewParamsP *self) {
        self->ResetCursorPosition = self->handle->GetBool("ResetCursorPosition", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateInvertZoom(ViewParamsP *self) {
        self->InvertZoom = self->handle->GetBool("InvertZoom", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateZoomAtCursor(ViewParamsP *self) {
        self->ZoomAtCursor = self->handle->GetBool("ZoomAtCursor", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateZoomStep(ViewParamsP *self) {
        self->ZoomStep = self->handle->GetFloat("ZoomStep", 0.2);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateUseNavigationAnimations(ViewParamsP *self) {
        self->UseNavigationAnimations = self->handle->GetBool("UseNavigationAnimations", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateUseSpinningAnimations(ViewParamsP *self) {
        self->UseSpinningAnimations = self->handle->GetBool("UseSpinningAnimations", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateAnimationDuration(ViewParamsP *self) {
        self->AnimationDuration = self->handle->GetInt("AnimationDuration", 250);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatestopAnimatingIfDeactivated(ViewParamsP *self) {
        self->stopAnimatingIfDeactivated = self->handle->GetInt("stopAnimatingIfDeactivated", 3000);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShowRotationCenter(ViewParamsP *self) {
        self->ShowRotationCenter = self->handle->GetBool("ShowRotationCenter", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateRotationCenterSize(ViewParamsP *self) {
        self->RotationCenterSize = self->handle->GetFloat("RotationCenterSize", 5.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateRotationCenterColor(ViewParamsP *self) {
        self->RotationCenterColor = self->handle->GetUnsigned("RotationCenterColor", 0xFF000033);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateViewDirectionStep(ViewParamsP *self) {
        self->ViewDirectionStep = self->handle->GetFloat("ViewDirectionStep", 7.5);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateViewDirectionCenter(ViewParamsP *self) {
        self->ViewDirectionCenter = self->handle->GetInt("ViewDirectionCenter", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateNewDocumentCameraOrientation(ViewParamsP *self) {
        auto v = self->handle->GetASCII("NewDocumentCameraOrientation", "Trimetric");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->NewDocumentCameraOrientation = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateAutoFitToView(ViewParamsP *self) {
        self->AutoFitToView = self->handle->GetBool("AutoFitToView", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateShowNaviCube(ViewParamsP *self) {
        self->ShowNaviCube = self->handle->GetBool("ShowNaviCube", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDisableTouchTilt(ViewParamsP *self) {
        self->DisableTouchTilt = self->handle->GetBool("DisableTouchTilt", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateNavigationDebug(ViewParamsP *self) {
        self->NavigationDebug = self->handle->GetBool("NavigationDebug", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateGestureRollFwdCommand(ViewParamsP *self) {
        auto v = self->handle->GetASCII("GestureRollFwdCommand", "Std_SelForward");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->GestureRollFwdCommand = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateGestureRollBackCommand(ViewParamsP *self) {
        auto v = self->handle->GetASCII("GestureRollBackCommand", "Std_SelBack");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->GestureRollBackCommand = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSaveWBbyTab(ViewParamsP *self) {
        self->SaveWBbyTab = self->handle->GetBool("SaveWBbyTab", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateCbLabelColor(ViewParamsP *self) {
        self->CbLabelColor = self->handle->GetUnsigned("CbLabelColor", 0xFFFFFFFF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateCbLabelTextSize(ViewParamsP *self) {
        self->CbLabelTextSize = self->handle->GetInt("CbLabelTextSize", 13);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateBoundingBoxFontSize(ViewParamsP *self) {
        self->BoundingBoxFontSize = self->handle->GetFloat("BoundingBoxFontSize", 10.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDatumPointSize(ViewParamsP *self) {
        self->DatumPointSize = self->handle->GetFloat("DatumPointSize", 2.5);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLocalCoordinateSystemSize(ViewParamsP *self) {
        self->LocalCoordinateSystemSize = self->handle->GetFloat("LocalCoordinateSystemSize", 1.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDefaultShapeShininess(ViewParamsP *self) {
        self->DefaultShapeShininess = self->handle->GetInt("DefaultShapeShininess", 37);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDimensionsVisible(ViewParamsP *self) {
        self->DimensionsVisible = self->handle->GetBool("DimensionsVisible", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDimensions3dVisible(ViewParamsP *self) {
        self->Dimensions3dVisible = self->handle->GetBool("Dimensions3dVisible", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDimensionsDeltaVisible(ViewParamsP *self) {
        self->DimensionsDeltaVisible = self->handle->GetBool("DimensionsDeltaVisible", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSavePicture(ViewParamsP *self) {
        auto v = self->handle->GetASCII("SavePicture", "");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->SavePicture = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateHeadlightRotationX(ViewParamsP *self) {
        self->HeadlightRotationX = self->handle->GetFloat("HeadlightRotationX", 0.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateHeadlightRotationY(ViewParamsP *self) {
        self->HeadlightRotationY = self->handle->GetFloat("HeadlightRotationY", 0.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateHeadlightRotationZ(ViewParamsP *self) {
        self->HeadlightRotationZ = self->handle->GetFloat("HeadlightRotationZ", 0.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateHeadlightRotationW(ViewParamsP *self) {
        self->HeadlightRotationW = self->handle->GetFloat("HeadlightRotationW", 1.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateTestDrainHoldMS(ViewParamsP *self) {
        self->TestDrainHoldMS = self->handle->GetInt("TestDrainHoldMS", 0);
    }
};

// Auto generated code (Tools/params_utils.py:define)
ViewParamsP *instance() {
    static ViewParamsP *inst = new ViewParamsP;
    return inst;
}

} // Anonymous namespace

// Auto generated code (Tools/params_utils.py:define)
static const App::ParamRegistry::Registrar _ViewParamsRegistrar({
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "UseViewArea", "UseViewArea", App::ParamInfo::Bool, true)
        .setTitle("Tile views inside one tab")
        .setDoc("Host views in a split-capable view area, so that several views\n"
"can share one tab side by side. Off, every view gets its own tab\n"
"and the split placement choices below do not apply."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "UseNewSelection", "UseNewSelection", App::ParamInfo::Bool, true)
        .setTitle("Use New Selection")
        .setDoc("Highlight selection and preselection through the selection root of\n"
"the 3D view, which allows picking sub-elements and objects inside\n"
"links. When off, only objects that ask for it are handled that way."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "UseSelectionRoot", "UseSelectionRoot", App::ParamInfo::Bool, true)
        .setTitle("Use Selection Root")
        .setDoc("Give the visual copy a link makes of its linked object a selection\n"
"root of its own, so that each link is highlighted separately. When\n"
"off, a plain group without render caching is used."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "EnableSelection", "EnableSelection", App::ParamInfo::Bool, true)
        .setTitle("Enable selection")
        .setDoc("Enable selection, highlighted with specified color"),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "EnablePreselection", "EnablePreselection", App::ParamInfo::Bool, true)
        .setTitle("Enable preselection")
        .setDoc("Enable preselection, highlighted with specified color"),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "UnifiedCanvas", "UnifiedCanvas", App::ParamInfo::Bool, false)
        .setTitle("Unified split-view canvas")
        .setDoc("Experimental: draw all the 3D views of a split view through one shared drawing surface, which keeps one copy of the scene in graphics memory for all of them. Off: each part of the split view draws on its own. Has an effect only when the 'Renderer type' setting is not Legacy. Applies at once.")
        .setOnChange(),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "RandomColor", "RandomColor", App::ParamInfo::Bool, false)
        .setTitle("Random Color")
        .setDoc("Give every new object a random shape colour instead of the default\n"
"shape colour."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "BoundingBoxColor", "BoundingBoxColor", App::ParamInfo::Hex, 0xFFFFFFFF)
        .setTitle("Bounding Box Color")
        .setDoc("Colour of the bounding box drawn for an object that has its bounding\n"
"box display turned on."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "AnnotationTextColor", "AnnotationTextColor", App::ParamInfo::Hex, 0xFFFFFFFF)
        .setTitle("Annotation Text Color")
        .setDoc("Default text colour of new annotation objects."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "CursorCrosshairColor", "CursorCrosshairColor", App::ParamInfo::Hex, 0xFFFFFFFF)
        .setTitle("Crosshair cursor colour")
        .setDoc("Colour of the crosshair the drawing tools of the Sketcher put in\n"
"place of the mouse pointer. The Sketcher's Appearance page shows\n"
"it. Takes effect at the next tool started.")
        .setProxy("Color")
        .setTransparency(false),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "HighlightColor", "HighlightColor", App::ParamInfo::Hex, 0xE1E114FF)
        .setTitle("Pre-selection highlight color")
        .setDoc("Pre-selection highlight color")
        .setProxy("Color")
        .setTransparency(false),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "SelectionColor", "SelectionColor", App::ParamInfo::Hex, 0x1CAD1CFF)
        .setTitle("Selection highlight color")
        .setDoc("Selection highlight color")
        .setProxy("Color")
        .setTransparency(false),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "MarkerSize", "MarkerSize", App::ParamInfo::Int, 7)
        .setTitle("Marker Size")
        .setDoc("Size in pixels of the point markers drawn in the 3D view, such as\n"
"sketch vertices and the end points of a measurement."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "DefaultLinkColor", "DefaultLinkColor", App::ParamInfo::Hex, 0x66FFFFFF)
        .setTitle("Default Link Color")
        .setDoc("Default colour of the material of a new link, which is used when the\n"
"link overrides the material of its linked object."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "DefaultShapeLineColor", "DefaultShapeLineColor", App::ParamInfo::Hex, 0x191919FF)
        .setTitle("Default Shape Line Color")
        .setDoc("Default line colour of new shapes."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "DefaultShapeVertexColor", "DefaultShapeVertexColor", App::ParamInfo::Hex, 0x191919FF)
        .setTitle("Default Shape Vertex Color")
        .setDoc("Default vertex colour of new shapes."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "DefaultShapeColor", "DefaultShapeColor", App::ParamInfo::Hex, 0xCCCCE6FF)
        .setTitle("Default Shape Color")
        .setDoc("Default face colour of new shapes. Not used while random colours are\n"
"turned on."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "DefaultShapeTransparency", "DefaultShapeTransparency", App::ParamInfo::Int, 0)
        .setTitle("Default Shape Transparency")
        .setDoc("Default transparency of new shapes in percent. 0 is opaque, 100 is\n"
"fully transparent."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "DefaultShapeLineWidth", "DefaultShapeLineWidth", App::ParamInfo::Int, 2)
        .setTitle("Default Shape Line Width")
        .setDoc("Default line width of new shapes, in pixels."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "DefaultShapePointSize", "DefaultShapePointSize", App::ParamInfo::Int, 2)
        .setTitle("Default Shape Point Size")
        .setDoc("Default vertex size of new shapes, in pixels."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "CoinCycleCheck", "CoinCycleCheck", App::ParamInfo::Bool, true)
        .setTitle("Coin Cycle Check")
        .setDoc("Check the 3D scene for an object that contains itself while the\n"
"scene is traversed. A cycle is reported and skipped instead of being\n"
"followed without end."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "EnablePropertyViewForInactiveDocument", "EnablePropertyViewForInactiveDocument", App::ParamInfo::Bool, true)
        .setTitle("Enable Property View For Inactive Document")
        .setDoc("Keep the property view usable when the selected objects belong to a\n"
"document other than the active one. When off, the property view is\n"
"disabled for such a selection."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ShowSelectionBoundingBox", "ShowSelectionBoundingBox", App::ParamInfo::Bool, false)
        .setTitle("Show selection bounding box instead of highlight")
        .setDoc("Show selection bounding box instead of highlight"),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ShowSelectionBoundingBoxThreshold", "ShowSelectionBoundingBoxThreshold", App::ParamInfo::Int, 0)
        .setTitle("Threshold for showing bounding box instead of selection highlight")
        .setDoc("Threshold for showing bounding box instead of selection highlight"),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "UpdateSelectionVisual", "UpdateSelectionVisual", App::ParamInfo::Bool, true)
        .setTitle("Update Selection Visual")
        .setDoc("Bring back the selection highlight of a selected object when it is\n"
"shown again after being hidden."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "LinkChildrenDirect", "LinkChildrenDirect", App::ParamInfo::Bool, true)
        .setTitle("Link Children Direct")
        .setDoc("Show the children of a group with its own coordinate system, such as\n"
"a part or body, through a link view. A link to the group then shows\n"
"the children's visuals directly."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ShowSelectionOnTop", "ShowSelectionOnTop", App::ParamInfo::Bool, true)
        .setTitle("Show selection always on top")
        .setDoc("Show selection always on top")
        .setOnChange(),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ShowPreSelectedFaceOnTop", "ShowPreSelectedFaceOnTop", App::ParamInfo::Bool, true)
        .setTitle("Show pre-selected face always on top")
        .setDoc("Show pre-selected face always on top"),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ShowPreSelectedFaceOutline", "ShowPreSelectedFaceOutline", App::ParamInfo::Bool, true)
        .setTitle("Show pre-selected face outline")
        .setDoc("Show pre-selected face outline"),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ShowSelectedFaceOutline", "ShowSelectedFaceOutline", App::ParamInfo::Bool, true)
        .setTitle("Show selected face outline")
        .setDoc("Show selected face outline"),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "OutlineThicken", "OutlineThicken", App::ParamInfo::Float, 4)
        .setTitle("Outline width multiplier")
        .setDoc("Muplication factor to increase outline width of the selected face."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "NoSelFaceHighlightWithOutline", "NoSelFaceHighlightWithOutline", App::ParamInfo::Bool, false)
        .setTitle("No face selection highlight with outline")
        .setDoc("Do not highlight selected face if outline is enabled"),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "NoPreSelFaceHighlightWithOutline", "NoPreSelFaceHighlightWithOutline", App::ParamInfo::Bool, true)
        .setTitle("No face pre-selection highlight with outline")
        .setDoc("Do not highlight pre-selected face if outline is enabled"),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "AutoTransparentPick", "AutoTransparentPick", App::ParamInfo::Bool, false)
        .setTitle("Make pre-selected object transparent for picking hidden lines")
        .setDoc("Make pre-selected object transparent for picking hidden lines"),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "SelectElementOnTop", "SelectElementOnTop", App::ParamInfo::Bool, false)
        .setTitle("Do box/lasso element selection on already selected objects if SelectionOnTop is enabled.")
        .setDoc("Do box/lasso element selection on already selected objects if SelectionOnTop is enabled."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "TransparencyOnTop", "TransparencyOnTop", App::ParamInfo::Float, 0.5)
        .setTitle("Transparency")
        .setDoc("Transparency for the selected object when being shown on top."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "HiddenLineSync", "HiddenLineSync", App::ParamInfo::Int, 1)
        .setTitle("Synchronize")
        .setDoc("Specifies how to sync hidden line display style settings to opened document")
        .setProxy("ComboBox")
        .setItems({{"None", "No change to opened document", nullptr}, {"Apply to active view", "Auto apply changed setting to the current active view", nullptr}, {"Apply to active document", "Auto apply changed setting to all views of the current active document", nullptr}, {"Apply to all open documents", "Auto apply changed setting to all opened documents", nullptr}}, false, true),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "HiddenLineSelectionOnTop", "HiddenLineSelectionOnTop", App::ParamInfo::Bool, true)
        .setTitle("Enable hidden line/point selection when SelectionOnTop is active.")
        .setDoc("Enable hidden line/point selection when SelectionOnTop is active."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "PartialHighlightOnFullSelect", "PartialHighlightOnFullSelect", App::ParamInfo::Bool, false)
        .setTitle("Enable partial highlight on full selection for object that supports it.")
        .setDoc("Enable partial highlight on full selection for object that supports it."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "SelectionLineThicken", "SelectionLineThicken", App::ParamInfo::Float, 1.0)
        .setTitle("Line width multiplier")
        .setDoc("Muplication factor to increase the width of the selected line."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "SelectionLineMaxWidth", "SelectionLineMaxWidth", App::ParamInfo::Float, 4.0)
        .setTitle("Maximum line width")
        .setDoc("Limit the selected line width when applying line thickening."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "SelectionPointScale", "SelectionPointScale", App::ParamInfo::Float, 1.5)
        .setTitle("Point size multiplier")
        .setDoc("Muplication factor to increase the size of the selected point.\n"
"If zero, then use line multiplication factor."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "SelectionPointMaxSize", "SelectionPointMaxSize", App::ParamInfo::Float, 6.0)
        .setTitle("Maximum point size")
        .setDoc("Limit the selected point size when applying size scale."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "PickRadius", "PickRadius", App::ParamInfo::Float, 5.0)
        .setTitle("Pick radius (px)")
        .setDoc("How near the pointer has to be to an edge or a point to pick it. The distance grows with the scaling of the screen. A larger one makes things easy to pick, but can make small ones impossible to select.")
        .setProxy("SpinBox")
        .setRange(0.5, 200.0, 1.0, 1),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "TouchLoupeLift", "TouchLoupeLift", App::ParamInfo::Float, 28.0)
        .setTitle("Touch loupe lift (px)")
        .setDoc("How far above the fingertip the touch loupe picks, in CSS pixels.\n"
"The pick ring and its centre dot sit this far above the contact\n"
"point so the finger never covers what it is aiming at.")
        .setProxy("SpinBox")
        .setRange(0.0, 200.0, 1.0, 1),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "SelectionTransparency", "SelectionTransparency", App::ParamInfo::Float, 0.5)
        .setTitle("Selection Transparency")
        .setDoc("Transparency given to a selected face so that what lies behind it\n"
"stays visible, used when picking through objects and when the\n"
"highlight is drawn on top. 0 is opaque, 1 is invisible."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "SelectionLinePattern", "SelectionLinePattern", App::ParamInfo::Int, 0)
        .setTitle("Selected hidden line pattern")
        .setDoc("Dash pattern of the hidden part of a selected line that is shown on\n"
"top of the scene, as a 16 bit mask. 0 draws it solid.")
        .setProxy("LinePattern"),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "SelectionLinePatternScale", "SelectionLinePatternScale", App::ParamInfo::Int, 1)
        .setTitle("Selected line pattern scale")
        .setDoc("Number of times each bit of the dash pattern of a selected hidden\n"
"line is repeated. Larger values give longer dashes. 1 or less uses\n"
"the pattern as it is."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "SelectionHiddenLineWidth", "SelectionHiddenLineWidth", App::ParamInfo::Float, 1.0)
        .setTitle("Selected hidden line width")
        .setDoc("Width of the hidden line."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "SelectionBBoxLineWidth", "SelectionBBoxLineWidth", App::ParamInfo::Float, 3.0)
        .setTitle("Selection BBox Line Width")
        .setDoc("Line width in pixels of the bounding box drawn around a selected\n"
"object when selection is shown by bounding box."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ShowHighlightEdgeOnly", "ShowHighlightEdgeOnly", App::ParamInfo::Bool, false)
        .setTitle("Show pre-selection highlight edge only")
        .setDoc("Show pre-selection highlight edge only"),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "PreSelectionDelay", "PreSelectionDelay", App::ParamInfo::Float, 0.1)
        .setTitle("Pre Selection Delay")
        .setDoc("Shortest time in seconds between two preselection picks in the 3D\n"
"view while the mouse moves. 0 picks on every mouse move."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "PickBackFaceDelay", "PickBackFaceDelay", App::ParamInfo::Int, 2)
        .setTitle("Pick Back Face Delay")
        .setDoc("Number of mouse wheel steps, with Shift and Ctrl held, that it takes\n"
"to move the pick one object further behind or back toward the\n"
"front."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "UseNewRayPick", "UseNewRayPick", App::ParamInfo::Bool, true)
        .setTitle("Use New Ray Pick")
        .setDoc("Stop a single pick in the 3D view at the nearest hit instead of\n"
"collecting everything along the pick ray. Off is the older and\n"
"slower way."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ViewSelectionExtendFactor", "ViewSelectionExtendFactor", App::ParamInfo::Float, 0.5)
        .setTitle("View Selection Extend Factor")
        .setDoc("Scale applied to the bounding box of the selection when testing\n"
"whether it is already in view, before the view is extended to\n"
"include it. Currently has no effect."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "UseTightBoundingBox", "UseTightBoundingBox", App::ParamInfo::Bool, true)
        .setTitle("Show more accurate bounds when using bounding box selection style")
        .setDoc("Show more accurate bounds when using bounding box selection style"),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "UseBoundingBoxCache", "UseBoundingBoxCache", App::ParamInfo::Bool, true)
        .setTitle("Use Bounding Box Cache")
        .setDoc("Remember the bounding boxes of objects instead of computing them\n"
"again on every request."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "RenderProjectedBBox", "RenderProjectedBBox", App::ParamInfo::Bool, true)
        .setTitle("Render Projected BBox")
        .setDoc("Show projected bounding box that is aligned to axes of\n"
"global coordinate space"),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "SelectionFaceWire", "SelectionFaceWire", App::ParamInfo::Bool, false)
        .setTitle("Show hidden tirangulation wires for selected face")
        .setDoc("Show hidden tirangulation wires for selected face"),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "NewDocumentCameraScale", "NewDocumentCameraScale", App::ParamInfo::Float, 100.0)
        .setTitle("New Document Camera Scale")
        .setDoc("Camera zoom of a new document, as the diameter of the sphere that\n"
"fits on the screen. A quarter of it is the default size of a new\n"
"coordinate system."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "MaxOnTopSelections", "MaxOnTopSelections", App::ParamInfo::Int, 100)
        .setTitle("Max On Top Selections")
        .setDoc("Largest number of selected objects that are drawn on top of the\n"
"scene. A larger selection is highlighted in place, and the tree view\n"
"does not expand to show its items."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "MaxViewSelections", "MaxViewSelections", App::ParamInfo::Int, 100)
        .setTitle("Max View Selections")
        .setDoc("Largest number of selected objects taken into account when the view\n"
"is fitted or aligned to the selection."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "MaxSelectionNotification", "MaxSelectionNotification", App::ParamInfo::Int, 100)
        .setTitle("Max Selection Notification")
        .setDoc("Number of pending add and remove selection notices after which they\n"
"are replaced by one notice that the whole selection changed. 0 sets\n"
"no limit."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "MapChildrenPlacement", "MapChildrenPlacement", App::ParamInfo::Bool, false)
        .setTitle("Map Children Placement")
        .setDoc("Map child object into parent's coordinate space when showing on top.\n"
"Note that once activated, this option will also activate option ShowOnTop.\n"
"WARNING! This is an experimental option. Please use with caution.")
        .setOnChange(),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "EditingTransparency", "EditingTransparency", App::ParamInfo::Float, 0.5)
        .setTitle("Automatically make all object transparent except the one in edit")
        .setDoc("Automatically make all object transparent except the one in edit"),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "PerViewEdit", "PerViewEdit", App::ParamInfo::Bool, false)
        .setTitle("Edit in one view only")
        .setDoc("Run an edit in the one view it is started in. The other 3D views of\n"
"the document, and the other viewers of a served one, keep showing the\n"
"document as it is and take no input for the edit. When off, every view\n"
"of the document joins the edit and can work in it. Takes effect with\n"
"the next edit."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "EditStepEachChange", "EditStepEachChange", App::ParamInfo::Bool, true)
        .setTitle("Undo each change of an edit")
        .setDoc("Make each change in an edit's task panel an undo step of its own, so\n"
"that it can be undone on its own; Cancel takes back all of the edit's.\n"
"When off, an edit's changes are one undo step, made at OK. Always on\n"
"with PerViewEdit. Takes effect with the next edit."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "PerViewSelection", "PerViewSelection", App::ParamInfo::Bool, false)
        .setTitle("A selection per view")
        .setDoc("Give every view a selection of its own. What is selected in one view\n"
"is then selected, highlighted and acted on in that view only, and the\n"
"tree shows the selection of the active view. When off, the views share\n"
"one selection, and a view selects on its own only while it is in an\n"
"edit or has a task panel open. Takes effect for views opened\n"
"afterwards."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "TaskPanelInView", "TaskPanelInView", App::ParamInfo::Bool, false)
        .setTitle("Task panels in their views")
        .setDoc("Show a task panel inside the view it belongs to, where it stays\n"
"whichever view is active. When off, task panels are shown in the\n"
"Tasks tab of the combo view, which follows the active view. A panel\n"
"that is open stays where it is, and a view keeps the place chosen\n"
"on its own panel's title bar, until \"Apply to live views\" on the\n"
"preference page moves them all.")
        .setOnChange(),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "DraggerScale", "DraggerScale", App::ParamInfo::Float, 0.03)
        .setTitle("Transform dragger scale")
        .setDoc("Size of the transform dragger relative to the viewport."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "HiddenLineTransparency", "HiddenLineTransparency", App::ParamInfo::Float, 0.4)
        .setTitle("Overridden transparency value of all objects in the scene.")
        .setDoc("Overridden transparency value of all objects in the scene.")
        .setProxy("Proxy"),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "HiddenLineOverrideTransparency", "HiddenLineOverrideTransparency", App::ParamInfo::Bool, true)
        .setTitle("Override transparency")
        .setDoc("Whether to override transparency of all objects in the scene."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "HiddenLineFaceColor", "HiddenLineFaceColor", App::ParamInfo::Hex, 0xFFFFFFFF)
        .setTitle("Hidden Line Face Color")
        .setDoc("Colour all faces are drawn in by the hidden line display style when\n"
"it overrides the face colour.")
        .setProxy("Color")
        .setTransparency(true),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "HiddenLineOverrideFaceColor", "HiddenLineOverrideFaceColor", App::ParamInfo::Bool, true)
        .setTitle("Override face color")
        .setDoc("Enable preselection and highlight by specified color."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "HiddenLineColor", "HiddenLineColor", App::ParamInfo::Hex, 0x000000FF)
        .setTitle("Hidden Line Color")
        .setDoc("Colour all lines and outlines are drawn in by the hidden line\n"
"display style when it overrides the line colour.")
        .setProxy("Color")
        .setTransparency(true),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "HiddenLineOverrideColor", "HiddenLineOverrideColor", App::ParamInfo::Bool, true)
        .setTitle("Override line color")
        .setDoc("Enable selection highlighting and use specified color"),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "HiddenLineBackground", "HiddenLineBackground", App::ParamInfo::Hex, 0xFFFFFFFF)
        .setTitle("Hidden Line Background")
        .setDoc("Background colour of a 3D view in the hidden line display style,\n"
"used when overriding the background is turned on.")
        .setProxy("Color")
        .setTransparency(true),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "HiddenLineOverrideBackground", "HiddenLineOverrideBackground", App::ParamInfo::Bool, true)
        .setTitle("Override background color")
        .setDoc("Replace the background of a 3D view with the hidden line background\n"
"colour while the hidden line display style is active."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "HiddenLineShaded", "HiddenLineShaded", App::ParamInfo::Bool, false)
        .setTitle("Shaded")
        .setDoc("Whether to enable shading in hidden line display style"),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "HiddenLineShowOutline", "HiddenLineShowOutline", App::ParamInfo::Bool, true)
        .setTitle("Draw outline")
        .setDoc("Show outline in hidden line display style (only works in experiemental renderer),."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "HiddenLinePerFaceOutline", "HiddenLinePerFaceOutline", App::ParamInfo::Bool, false)
        .setTitle("Draw per face outline")
        .setDoc("Render per face outline in hidden line display style (Warning! this may cause slow down),."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "HiddenLineSceneOutline", "HiddenLineSceneOutline", App::ParamInfo::Bool, false)
        .setTitle("Draw scene outline")
        .setDoc("Render outline of the whole scene."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "HiddenLineOutlineWidth", "HiddenLineOutlineWidth", App::ParamInfo::Float, 0.0)
        .setTitle("Outline width")
        .setDoc("Width in pixels of the outlines drawn by the hidden line display\n"
"style. 0 uses the default width.")
        .setProxy("SpinBox")
        .setRange(0.0, 100.0, 0.5, 0),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "HiddenLineWidth", "HiddenLineWidth", App::ParamInfo::Float, 1.5)
        .setTitle("Line width")
        .setDoc("Width in pixels of the lines of all objects in the hidden line\n"
"display style. A value below 1 keeps each object's own line width."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "HiddenLinePointSize", "HiddenLinePointSize", App::ParamInfo::Float, 2)
        .setTitle("Point size")
        .setDoc("Size in pixels of the vertices of all objects in the hidden line\n"
"display style. A value below 1 keeps each object's own point size."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "HiddenLineHideSeam", "HiddenLineHideSeam", App::ParamInfo::Bool, true)
        .setTitle("Hide seam edge")
        .setDoc("Hide seam edges in hidden line display style."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "HiddenLineHideVertex", "HiddenLineHideVertex", App::ParamInfo::Bool, true)
        .setTitle("Hide vertex")
        .setDoc("Hide vertex in hidden line display style."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "HiddenLineHideFace", "HiddenLineHideFace", App::ParamInfo::Bool, false)
        .setTitle("Hide face")
        .setDoc("Hide face in hidden line display style."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "StatusMessageTimeout", "StatusMessageTimeout", App::ParamInfo::Int, 5000)
        .setTitle("Status Message Timeout")
        .setDoc("Milliseconds a message stays in the status bar when the command\n"
"showing it gives no time of its own. 0 keeps it until the next\n"
"message."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ShadowSync", "ShadowSync", App::ParamInfo::Int, 1)
        .setTitle("Synchronize")
        .setDoc("Which open documents take over a change of the shadow settings")
        .setProxy("ComboBox")
        .setItems({{"None", "No change to opened document", nullptr}, {"Apply to active view", "Auto apply changed setting to the current active view", nullptr}, {"Apply to active document", "Auto apply changed setting to all views of the current active document", nullptr}, {"Apply to all open documents", "Auto apply changed setting to all opened documents", nullptr}}, false, true),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ShadowFlatLines", "ShadowFlatLines", App::ParamInfo::Bool, true)
        .setTitle("Draw object with 'Flat lines' style when shadow is enabled.")
        .setDoc("Draw object with 'Flat lines' style when shadow is enabled."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ShadowDisplayMode", "ShadowDisplayMode", App::ParamInfo::Int, 2)
        .setTitle("Override display mode")
        .setDoc("Override view object display mode when shadow is enabled.")
        .setProxy("ComboBox")
        .setItems({{"Flat Lines", "", nullptr}, {"Shaded", "", nullptr}, {"As Is", "", nullptr}}, false, true),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ShadowLightDirectionX", "ShadowLightDirectionX", App::ParamInfo::Float, -1.0)
        .setTitle("Shadow Light Direction X")
        .setDoc("X component of the direction of the light that casts the shadow."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ShadowLightDirectionY", "ShadowLightDirectionY", App::ParamInfo::Float, -1.0)
        .setTitle("Shadow Light Direction Y")
        .setDoc("Y component of the direction of the light that casts the shadow."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ShadowLightDirectionZ", "ShadowLightDirectionZ", App::ParamInfo::Float, -1.0)
        .setTitle("Shadow Light Direction Z")
        .setDoc("Z component of the direction of the light that casts the shadow."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ShadowShowGround", "ShadowShowGround", App::ParamInfo::Bool, true)
        .setTitle("Show ground")
        .setDoc("Whether to show auto generated ground face. You can specify you own ground\n"
"object by changing its view property 'ShadowStyle' to 'Shadowed', meaning\n"
"that it will only receive but not cast shadow."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ShadowGroundBackFaceCull", "ShadowGroundBackFaceCull", App::ParamInfo::Bool, true)
        .setTitle("Ground back face culling")
        .setDoc("Whether to show the ground when viewing from under the ground face"),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ShadowGroundScale", "ShadowGroundScale", App::ParamInfo::Float, 2.0)
        .setTitle("Ground scale")
        .setDoc("The auto generated ground face is determined by the scene bounding box\n"
"multiplied by this scale")
        .setProxy("SpinBox")
        .setRange(0.0, 10000000.0, 0.5, 0),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ShadowGroundColor", "ShadowGroundColor", App::ParamInfo::Hex, 0x7D7D7DFF)
        .setTitle("Ground color")
        .setDoc("Colour of the ground that receives the shadow.")
        .setProxy("Color")
        .setTransparency(true),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ShadowGroundBumpMap", "ShadowGroundBumpMap", App::ParamInfo::String, "")
        .setTitle("Ground bump map")
        .setDoc("Image file used as a bump map that gives the shadow ground a surface\n"
"relief. Empty for a flat ground.")
        .setProxy("File"),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ShadowGroundTexture", "ShadowGroundTexture", App::ParamInfo::String, "")
        .setTitle("Ground texture")
        .setDoc("Image file drawn as a texture on the ground that receives the\n"
"shadow. Empty for a ground of plain colour.")
        .setProxy("File"),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ShadowGroundTextureSize", "ShadowGroundTextureSize", App::ParamInfo::Float, 100.0)
        .setTitle("Ground texture size")
        .setDoc("Specifies the physcal length of the ground texture image size.\n"
"Texture mappings beyond this size will be wrapped around")
        .setProxy("SpinBox")
        .setRange(0.0, 10000000.0, 10.0, 0),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ShadowTransparency", "ShadowTransparency", App::ParamInfo::Float, 0.2)
        .setTitle("Shadow transparency")
        .setDoc("How transparent the shadow itself is, where the ground carries the\n"
"shadow and nothing else (Ground transparency at 1). 0 paints a solid\n"
"shadow, 1 an invisible one; the unshadowed ground is hidden either\n"
"way. Coin spelled this SoShadowTransparency and defaulted it to the\n"
"same 0.2.\n"
"\n"
"A drawn ground ignores it -- there the shadow is the ground shaded,\n"
"and how dark it goes is a matter of the light.")
        .setProxy("SpinBox")
        .setRange(0.0, 1.0, 0.1, 0),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ShadowGroundTransparency", "ShadowGroundTransparency", App::ParamInfo::Float, 1.0)
        .setTitle("Ground transparency")
        .setDoc("Transparency of the ground that receives the shadow. 1 (the default)\n"
"draws the shadow only, with no ground plane; lower values draw a\n"
"shaded ground of that transparency. A ground reflection always draws\n"
"the ground.")
        .setProxy("SpinBox")
        .setRange(0.0, 1.0, 0.1, 0),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ShadowGroundShading", "ShadowGroundShading", App::ParamInfo::Bool, true)
        .setTitle("Ground shading")
        .setDoc("Render ground with shading. If disabled, the ground and the shadow casted\n"
"on ground will not change shading when viewing in different angle."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ShadowExtraRedraw", "ShadowExtraRedraw", App::ParamInfo::Bool, true)
        .setTitle("Shadow Extra Redraw")
        .setDoc("Redraw the 3D view once more after a change while shadows are shown,\n"
"so that the shadow catches up with the scene. Currently has no\n"
"effect."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ShadowSmoothBorder", "ShadowSmoothBorder", App::ParamInfo::Int, 40)
        .setTitle("Smooth border")
        .setDoc("Specifies the blur raidus of the shadow edge. Higher number will result in\n"
"slower rendering speed on scene change. Use a lower 'Precision' value to\n"
"counter the effect."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ShadowSpreadSize", "ShadowSpreadSize", App::ParamInfo::Int, 0)
        .setTitle("Spread size")
        .setDoc("Specifies the spread size for a soft shadow. The resulting spread size is\n"
"dependent on the model scale")
        .setProxy("SpinBox")
        .setRange(0, 10000000.0, 500, 0),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ShadowSpreadSampleSize", "ShadowSpreadSampleSize", App::ParamInfo::Int, 0)
        .setTitle("Spread sample size")
        .setDoc("Specifies the sample size used for rendering shadow spread. A value 0\n"
"corresponds to a sampling square of 2x2. And 1 corresponds to 3x3, etc.\n"
"The bigger the size the slower the rendering speed. You can use a lower\n"
"'Precision' value to counter the effect."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ShadowPrecision", "ShadowPrecision", App::ParamInfo::Float, 1.0)
        .setTitle("Precision")
        .setDoc("Specifies shadow precision. This parameter affects the internal texture\n"
"size used to hold the casted shadows. You might want a bigger texture if\n"
"you want a hard shadow but a smaller one for soft shadow.")
        .setProxy("SpinBox")
        .setRange(0.0, 1.0, 0.1, 0),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ShadowEpsilon", "ShadowEpsilon", App::ParamInfo::Float, 1e-05)
        .setTitle("Epsilon")
        .setDoc("Epsilon is used to offset the shadow map depth from the model depth.\n"
"Should be set to as low a number as possible without causing flickering\n"
"in the shadows or on non-shadowed objects.")
        .setProxy("SpinBox")
        .setRange(0.0, 1.0, 1e-05, 10),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ShadowEpsilonMinimum", "ShadowEpsilonMinimum", App::ParamInfo::Float, 1e-06)
        .setTitle("Epsilon minimum")
        .setDoc("Lower bound enforced on the shadow Epsilon (both the per-view\n"
"Shadow_Epsilon property constraint and the render-cache backend).\n"
"The variance shadow map needs a small non-zero epsilon or its\n"
"Chebyshev bound is numerically unstable and speckles the\n"
"self-shadowed side of curved surfaces. Zero disables the floor.")
        .setProxy("SpinBox")
        .setRange(0.0, 1.0, 1e-06, 10),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ShadowThreshold", "ShadowThreshold", App::ParamInfo::Float, 0.0)
        .setTitle("Threshold")
        .setDoc("Can be used to avoid light bleeding in merged shadows cast from different objects.")
        .setProxy("SpinBox")
        .setRange(0.0, 1.0, 0.1, 0),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ShadowBoundBoxScale", "ShadowBoundBoxScale", App::ParamInfo::Float, 1.2)
        .setTitle("Bounding box scale")
        .setDoc("Scene bounding box is used to determine the scale of the shadow texture.\n"
"You can increase the bounding box scale to avoid execessive clipping of\n"
"shadows when viewing up close in certain angle.")
        .setProxy("SpinBox")
        .setRange(0.0, 10000000.0, 0.5, 0),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ShadowMaxDistance", "ShadowMaxDistance", App::ParamInfo::Float, 0.0)
        .setTitle("Maximum distance")
        .setDoc("Specifics the clipping distance for when rendering shadows.\n"
"You can increase the bounding box scale to avoid execessive\n"
"clipping of shadows when viewing up close in certain angle.")
        .setProxy("SpinBox")
        .setRange(0.0, 10000000.0, 0.5, 0),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ShadowTransparentShadow", "ShadowTransparentShadow", App::ParamInfo::Bool, false)
        .setTitle("Transparent shadow")
        .setDoc("Whether to cast shadow from transparent objects."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ShadowUpdateGround", "ShadowUpdateGround", App::ParamInfo::Bool, true)
        .setTitle("Update ground on scene change")
        .setDoc("Auto update shadow ground on scene changes. You can manually\n"
"update the ground by using the 'Fit view' command"),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "PropertyViewTimer", "PropertyViewTimer", App::ParamInfo::UInt, 100)
        .setTitle("Property View Timer")
        .setDoc("Milliseconds the property view waits before it refreshes after the\n"
"selection or a property changes."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "HierarchyAscend", "HierarchyAscend", App::ParamInfo::Bool, false)
        .setTitle("Hierarchy Ascend")
        .setDoc("Enable selection of upper hierarchy by repeatedly click some already\n"
"selected sub-element."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "CommandHistorySize", "CommandHistorySize", App::ParamInfo::Int, 20)
        .setTitle("Maximum number of commands saved in history")
        .setDoc("Maximum number of commands saved in history"),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "PieMenuIconSize", "PieMenuIconSize", App::ParamInfo::Int, 24)
        .setTitle("Icon size")
        .setDoc("Pie menu icon size")
        .setProxy("SpinBox")
        .setRange(0, 64, 1, 0),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "PieMenuRadius", "PieMenuRadius", App::ParamInfo::Int, 100)
        .setTitle("Radius")
        .setDoc("Pie menu radius")
        .setProxy("SpinBox")
        .setRange(10, 500, 10, 0),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "PieMenuTriggerRadius", "PieMenuTriggerRadius", App::ParamInfo::Int, 60)
        .setTitle("Trigger radius")
        .setDoc("Pie menu hover trigger radius")
        .setProxy("SpinBox")
        .setRange(10, 500, 10, 0),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "PieMenuFontSize", "PieMenuFontSize", App::ParamInfo::Int, 0)
        .setTitle("Font size")
        .setDoc("Pie menu font size")
        .setProxy("SpinBox")
        .setRange(0, 32, 1, 0),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "PieMenuTriggerDelay", "PieMenuTriggerDelay", App::ParamInfo::Int, 200)
        .setTitle("Trigger delay (ms)")
        .setDoc("Pie menu sub-menu hover trigger delay, 0 to disable")
        .setProxy("SpinBox")
        .setRange(0, 10000, 100, 0),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "PieMenuTriggerAction", "PieMenuTriggerAction", App::ParamInfo::Bool, false)
        .setTitle("Trigger action")
        .setDoc("Pie menu action trigger on hover"),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "PieMenuAnimationDuration", "PieMenuAnimationDuration", App::ParamInfo::Int, 250)
        .setTitle("Animation duration (ms)")
        .setDoc("Pie menu animation duration, 0 to disable")
        .setProxy("SpinBox")
        .setRange(0, 5000, 100, 0),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "PieMenuAnimationCurve", "PieMenuAnimationCurve", App::ParamInfo::Int, 38)
        .setTitle("Animation curve type")
        .setDoc("Pie menu animation curve type")
        .setProxy("AnimationCurve"),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "PieMenuCenterRadius", "PieMenuCenterRadius", App::ParamInfo::Int, 10)
        .setTitle("Center radius")
        .setDoc("Pie menu center circle radius, 0 to disable")
        .setProxy("SpinBox")
        .setRange(0, 250, 1, 0),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "PieMenuPopup", "PieMenuPopup", App::ParamInfo::Bool, false)
        .setTitle("Show pie menu as popup")
        .setDoc("Show pie menu as a popup widget, disable it to work around some graphics driver problem"),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "StickyTaskControl", "StickyTaskControl", App::ParamInfo::Bool, true)
        .setTitle("Makes the task dialog buttons stay at top or bottom of task view.")
        .setDoc("Makes the task dialog buttons stay at top or bottom of task view."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ColorOnTop", "ColorOnTop", App::ParamInfo::Bool, true)
        .setTitle("Show object on top when editing its color.")
        .setDoc("Show object on top when editing its color."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "AutoSortWBList", "AutoSortWBList", App::ParamInfo::Bool, false)
        .setTitle("Sort workbenches by name")
        .setDoc("Sort the workbenches by name in the workbench selector and in View > Workbench. Off: they keep the order set on the Workbenches preference page."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "MaxCameraAnimatePeriod", "MaxCameraAnimatePeriod", App::ParamInfo::Int, 3000)
        .setTitle("Maximum camera move animation duration in milliseconds.")
        .setDoc("Maximum camera move animation duration in milliseconds."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "TaskNoWheelFocus", "TaskNoWheelFocus", App::ParamInfo::Bool, true)
        .setTitle("Do not accept wheel focus on input fields in task panels.")
        .setDoc("Do not accept wheel focus on input fields in task panels."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "GestureLongPressRotationCenter", "GestureLongPressRotationCenter", App::ParamInfo::Bool, false)
        .setTitle("Set rotation center on press in gesture navigation mode.")
        .setDoc("Set rotation center on press in gesture navigation mode."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "CheckWidgetPlacementOnRestore", "CheckWidgetPlacementOnRestore", App::ParamInfo::Bool, true)
        .setTitle("Check widget position and size on restore to make sure it is within the current screen.")
        .setDoc("Check widget position and size on restore to make sure it is within the current screen."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "TextCursorWidth", "TextCursorWidth", App::ParamInfo::Int, 1)
        .setTitle("Text cursor width")
        .setDoc("Text cursor width in pixel.")
        .setOnChange()
        .setProxy("SpinBox")
        .setRange(1, 100, 1, 0),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "PreselectionToolTipCorner", "PreselectionToolTipCorner", App::ParamInfo::Int, 3)
        .setTitle("Corner")
        .setDoc("Preselection tool tip docking corner.")
        .setProxy("ComboBox")
        .setItems({{"Top Left", "", nullptr}, {"Top Right", "", nullptr}, {"Bottom Left", "", nullptr}, {"Bottom Right", "", nullptr}}, false, true),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "PreselectionToolTipOffsetX", "PreselectionToolTipOffsetX", App::ParamInfo::Int, 0)
        .setTitle("Offset X")
        .setDoc("Preselection tool tip x offset relative to its docking corner.")
        .setProxy("SpinBox")
        .setRange(0, 4000, 1, 0),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "PreselectionToolTipOffsetY", "PreselectionToolTipOffsetY", App::ParamInfo::Int, 0)
        .setTitle("Offset Y")
        .setDoc("Preselection tool tip y offset relative to its docking corner.")
        .setProxy("SpinBox")
        .setRange(0, 4000, 1, 0),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "PreselectionToolTipFontSize", "PreselectionToolTipFontSize", App::ParamInfo::Int, 0)
        .setTitle("Font size")
        .setDoc("Preselection tool tip font size. Set to 0 to use system default.")
        .setProxy("SpinBox")
        .setRange(0, 100, 1, 0),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "SectionFill", "SectionFill", App::ParamInfo::Bool, true)
        .setTitle("Fill cross section plane.")
        .setDoc("Fill cross section plane."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "SectionFillInvert", "SectionFillInvert", App::ParamInfo::Bool, true)
        .setTitle("Invert cross section plane fill color.")
        .setDoc("Invert cross section plane fill color."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "SectionConcave", "SectionConcave", App::ParamInfo::Bool, false)
        .setTitle("Cross section in concave.")
        .setDoc("Cross section in concave."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "NoSectionOnTop", "NoSectionOnTop", App::ParamInfo::Bool, true)
        .setTitle("Ignore section clip planes when rendering on top.")
        .setDoc("Ignore section clip planes when rendering on top."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "SectionHatchTextureScale", "SectionHatchTextureScale", App::ParamInfo::Float, 1.0)
        .setTitle("Section filling texture image scale.")
        .setDoc("Section filling texture image scale."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "SectionHatchTexture", "SectionHatchTexture", App::ParamInfo::String, ":icons/section-hatch.png")
        .setTitle("Section filling texture image path.")
        .setDoc("Section filling texture image path.")
        .setOnChange(),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "SectionHatchTextureEnable", "SectionHatchTextureEnable", App::ParamInfo::Bool, true)
        .setTitle("Enable section fill texture.")
        .setDoc("Enable section fill texture."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "SectionFillGroup", "SectionFillGroup", App::ParamInfo::Bool, false)
        .setTitle("Section Fill Group")
        .setDoc("Render cross section filling of objects with similar materials together.\n"
"Intersecting objects will act as boolean cut operation"),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ShowClipPlane", "ShowClipPlane", App::ParamInfo::Bool, false)
        .setTitle("Show clip plane")
        .setDoc("Show clip plane"),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ClipPlaneSize", "ClipPlaneSize", App::ParamInfo::Float, 40.0)
        .setTitle("Clip plane visual size")
        .setDoc("Clip plane visual size"),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ClipPlaneColor", "ClipPlaneColor", App::ParamInfo::String, "cyan")
        .setTitle("Clip plane color")
        .setDoc("Clip plane color"),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ClipPlaneLineWidth", "ClipPlaneLineWidth", App::ParamInfo::Float, 2.0)
        .setTitle("Clip plane line width")
        .setDoc("Clip plane line width"),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "TransformOnTop", "TransformOnTop", App::ParamInfo::Bool, true)
        .setTitle("Transform On Top")
        .setDoc("Show an object on top of the scene while it is moved with the\n"
"transform dragger. Currently has no effect."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "SelectionColorDifference", "SelectionColorDifference", App::ParamInfo::Float, 25.0)
        .setTitle("Selection Color Difference")
        .setDoc("Color difference threshold for auto making distinct\n"
"selection highlight color")
        .setProxy("SpinBox")
        .setRange(0, 100, 1, 1),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "RenderCacheMergeCount", "RenderCacheMergeCount", App::ParamInfo::Int, 0)
        .setTitle("Render Cache Merge Count")
        .setDoc("Merge draw caches of multiple objects to reduce number of draw\n"
"calls and improve render performance. Set zero to disable. Only\n"
"effective when using experimental render cache."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "RenderCacheMergeCountMin", "RenderCacheMergeCountMin", App::ParamInfo::Int, 10)
        .setTitle("Internal use to limit the render cache merge count")
        .setDoc("Internal use to limit the render cache merge count"),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "RenderCacheMergeCountMax", "RenderCacheMergeCountMax", App::ParamInfo::Int, 0)
        .setTitle("Maximum draw crash merges on any hierarchy. Zero means no limit.")
        .setDoc("Maximum draw crash merges on any hierarchy. Zero means no limit."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "RenderCacheMergeDepthMax", "RenderCacheMergeDepthMax", App::ParamInfo::Int, -1)
        .setTitle("Maximum hierarchy depth that the cache merge can happen. Less than 0 means no limit.")
        .setDoc("Maximum hierarchy depth that the cache merge can happen. Less than 0 means no limit."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "RenderCacheMergeDepthMin", "RenderCacheMergeDepthMin", App::ParamInfo::Int, 1)
        .setTitle("Minimum hierarchy depth that the cache merge can happen.")
        .setDoc("Minimum hierarchy depth that the cache merge can happen."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "RenderCacheKeepMax", "RenderCacheKeepMax", App::ParamInfo::Int, 32)
        .setTitle("Render cache kept per object")
        .setDoc("Performance tuning, used only while the 'Render Cache Incremental' setting is 0: the largest drawing cache, counted in pieces of geometry, an object keeps after its container has merged it. Keeping the small ones spares rebuilding them every frame, at a little memory each. 0 keeps none."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "RenderCacheIncremental", "RenderCacheIncremental", App::ParamInfo::Int, 1)
        .setTitle("Render Cache Incremental")
        .setDoc("Update a container's render cache from its previous one instead of\n"
"merging all its children again. Faster on large assemblies, at the\n"
"cost of some memory. 0 off, 1 on, 2 does both and logs any difference\n"
"(slow, for checking)."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "RenderCacheMeshReuse", "RenderCacheMeshReuse", App::ParamInfo::Int, 1)
        .setTitle("Render Cache Mesh Reuse")
        .setDoc("Reuse the mesh a render cache was converted to for the render backend\n"
"instead of converting it at every update. 0 off, 1 on, 2 does both and\n"
"logs any difference (slow, for checking)."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "LiveImportRedrawInterval", "LiveImportRedrawInterval", App::ParamInfo::Int, 200)
        .setTitle("Live Import Redraw Interval")
        .setDoc("Minimum interval in milliseconds between 3D view redraws while a\n"
"progressive import is filling the document, and the window after\n"
"any mouse input during which redraws are never held back. Set zero\n"
"to redraw on every change."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "LiveImportRedrawBudget", "LiveImportRedrawBudget", App::ParamInfo::Int, 10)
        .setTitle("Live Import Redraw Budget")
        .setDoc("Percentage of time the 3D view may spend redrawing while a progressive\n"
"import fills the document. The wait between frames is never shorter\n"
"than LiveImportRedrawInterval nor longer than ten times it. 0 uses the\n"
"plain interval."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "LiveImportPumpInterval", "LiveImportPumpInterval", App::ParamInfo::Int, 50)
        .setTitle("Live Import Pump Interval")
        .setDoc("Minimum milliseconds between two chances for the window to process\n"
"input and repaint while a live import fills the document. 0 offers one\n"
"at every opportunity."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "RenderHighlightPolygonOffsetFactor", "RenderHighlightPolygonOffsetFactor", App::ParamInfo::Float, 1)
        .setTitle("Render Highlight Polygon Offset Factor")
        .setDoc("Slope scaled depth offset that pulls selection and preselection\n"
"highlights toward the viewer, so that the faces under them do not\n"
"hide them. Preselection gets twice the offset."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "RenderHighlightPolygonOffsetUnits", "RenderHighlightPolygonOffsetUnits", App::ParamInfo::Float, 1)
        .setTitle("Render Highlight Polygon Offset Units")
        .setDoc("Constant depth offset, in depth buffer units, that pulls selection\n"
"and preselection highlights toward the viewer, so that the faces\n"
"under them do not hide them. Preselection gets twice the offset."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ForceSolidSingleSideLighting", "ForceSolidSingleSideLighting", App::ParamInfo::Bool, true)
        .setTitle("Force single side lighting on solid")
        .setDoc("Force single side lighting on solid. This can help visualizing invalid\n"
"solid shapes with flipped normals.")
        .setOnChange(),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "DefaultFontSize", "DefaultFontSize", App::ParamInfo::Int, 0)
        .setTitle("Default Font Size")
        .setDoc("Point size of the application font. 0 uses the system default.\n"
"Sizes from 1 to 7 are raised to 8.")
        .setOnChange(),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "EnableTaskPanelKeyTranslate", "EnableTaskPanelKeyTranslate", App::ParamInfo::Bool, false)
        .setTitle("Enable Task Panel Key Translate")
        .setDoc("Let the Up and Down arrow keys move the keyboard focus through the\n"
"task panel, the way Shift+Tab and Tab do.")
        .setOnChange(),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "EscapeEndsEdit", "EscapeEndsEdit", App::ParamInfo::Bool, false)
        .setTitle("Escape Ends Edit")
        .setDoc("Let a plain Escape end the edit in progress. In a task panel it cancels the edit; on a TechDraw page it ends the edit and keeps the changes, as End edit does. Off: Escape only cancels what is going on inside the edit and says what ends it, and a task panel that is not an edit still closes on it."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "EnableMenuBarCheckBox", "EnableMenuBarCheckBox", App::ParamInfo::Bool, FC_ENABLE_MENUBAR_CHECKBOX)
        .setTitle("Menu bar check boxes")
        .setDoc("Show the items of View > Toolbars and View > Panels as check boxes, the way the right-click menu of the main window shows them; the panels then also get their numbered shortcuts. Off by default on macOS."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "EnableBacklight", "EnableBacklight", App::ParamInfo::Bool, false)
        .setTitle("Enable Backlight")
        .setDoc("Turn on the backlight of the 3D view, a second light that shines on\n"
"the faces turned away from the viewer."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "BacklightColor", "BacklightColor", App::ParamInfo::Hex, 0xFFFFFFFF)
        .setTitle("Backlight Color")
        .setDoc("Colour of the backlight, the light that shines on the faces turned\n"
"away from the viewer."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "BacklightIntensity", "BacklightIntensity", App::ParamInfo::Int, 100)
        .setTitle("Backlight intensity (%)")
        .setDoc("Brightness of the backlight, in percent, 0 to 100. Applies at once to every 3D view that has no backlight setting of its own. Also set by the slider of the Clipping dialog and on the 3D View preference page."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "OverrideSelectability", "OverrideSelectability", App::ParamInfo::Bool, false)
        .setTitle("Override object selectability to enable selection")
        .setDoc("Override object selectability to enable selection"),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "SelectionStackSize", "SelectionStackSize", App::ParamInfo::UInt, 30)
        .setTitle("Maximum selection history record size")
        .setDoc("Maximum selection history record size"),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "DefaultDrawStyle", "DefaultDrawStyle", App::ParamInfo::Int, 0)
        .setTitle("Default display style")
        .setDoc("Default display style of a new document")
        .setProxy("ComboBox")
        .setItems({{"As Is", "Display style, normal display mode", nullptr}, {"Points", "Display style, show points only", nullptr}, {"Wireframe", "Display style, show wire frame only", nullptr}, {"Hidden Line", "Display style, show hidden line by display object as transparent", nullptr}, {"No Shading", "Display style, shading forced off", nullptr}, {"Shaded", "Display style, shading force on", nullptr}, {"Flat Lines", "Display style, show both wire frame and face with shading", nullptr}, {"Tessellation", "Display style, show tessellation wire frame", nullptr}}, false, true),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ToolTipIconSize", "ToolTipIconSize", App::ParamInfo::Int, 64)
        .setTitle("Tool tip icon size")
        .setDoc("Specifies the size of static icon image in tooltip. GIF animation\n"
"will be shown in its original size. You can disable all images in\n"
"the tooltip by setting this option to zero.")
        .setProxy("SpinBox")
        .setRange(0, 512, 10, 0),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ToolTipDisable", "ToolTipDisable", App::ParamInfo::Bool, false)
        .setTitle("Tool Tip Disable")
        .setDoc("Turn off the tool tips of the application. Tips shown as an overlay\n"
"in the 3D view, such as the preselection tip, still appear."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "AxisXColor", "AxisXColor", App::ParamInfo::Hex, 0xCC333300)
        .setTitle("Axis X color")
        .setDoc("Colour of the X axis of the transform dragger and of other axis\n"
"markers in the 3D view."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "AxisYColor", "AxisYColor", App::ParamInfo::Hex, 0x33CC3300)
        .setTitle("Axis Y color")
        .setDoc("Colour of the Y axis of the transform dragger and of other axis\n"
"markers in the 3D view."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "AxisZColor", "AxisZColor", App::ParamInfo::Hex, 0x3333CC00)
        .setTitle("Axis Z color")
        .setDoc("Colour of the Z axis of the transform dragger and of other axis\n"
"markers in the 3D view."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "DatumScreenSize", "DatumScreenSize", App::ParamInfo::Bool, true)
        .setTitle("Constant datum size on screen")
        .setDoc("Draw origins, coordinate systems and datum elements at a constant size on\n"
"screen, the way upstream FreeCAD does. When off, an origin is sized to the\n"
"objects of its body or part."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "DatumScale", "DatumScale", App::ParamInfo::Float, 200.0)
        .setTitle("Datum scale")
        .setDoc("Size in percent of origins, coordinate systems and datum elements drawn\n"
"at a constant size on screen.")
        .setProxy("SpinBox")
        .setRange(1.0, 1000.0, 10.0, 0),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "DatumPlaneSize", "DatumPlaneSize", App::ParamInfo::Float, 62.0)
        .setTitle("Datum plane size")
        .setDoc("On-screen size of a datum plane, before the datum scale.")
        .setProxy("SpinBox")
        .setRange(1.0, 1000.0, 1.0, 0),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "DatumLineSize", "DatumLineSize", App::ParamInfo::Float, 70.0)
        .setTitle("Datum line size")
        .setDoc("On-screen length of a datum axis, before the datum scale.")
        .setProxy("SpinBox")
        .setRange(1.0, 1000.0, 1.0, 0),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "DatumTemporaryScaleFactor", "DatumTemporaryScaleFactor", App::ParamInfo::Float, 2.0)
        .setTitle("Datum temporary scale")
        .setDoc("How much datum planes grow while a reference is picked from them.")
        .setProxy("SpinBox")
        .setRange(1.0, 10.0, 0.5, 1),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "DatumShowThrough", "DatumShowThrough", App::ParamInfo::Bool, true)
        .setTitle("PartDesign datums show through solids")
        .setDoc("Draw PartDesign datum points, lines, planes and coordinate systems\n"
"through the solids in front of them -- a line, a plane's outline and a\n"
"coordinate system's axes dashed -- and let them be picked there. The\n"
"axes, planes and point of an origin always are."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "EyeDistance", "EyeDistance", App::ParamInfo::Float, 5.0)
        .setTitle("Eye distance for stereo modes")
        .setDoc("Offset between the left and the right eye image of a stereo 3D\n"
"view. 0.1 to 1000. Applies at once to all open 3D views."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "CornerCoordSystem", "CornerCoordSystem", App::ParamInfo::Bool, false)
        .setTitle("Show coordinate system in the corner")
        .setDoc("Show the small coordinate system in the corner of every 3D view.\n"
"Applies at once."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "CornerCoordSystemSize", "CornerCoordSystemSize", App::ParamInfo::Int, 10)
        .setTitle("Corner coordinate system size")
        .setDoc("Size of the coordinate system in the corner of the 3D views, 2 to\n"
"100. Applies at once."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ShowAxisCross", "ShowAxisCross", App::ParamInfo::Bool, false)
        .setTitle("Show axis cross")
        .setDoc("Show the axis cross at the origin of the 3D views. Applies at once\n"
"to the open views and to new ones."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ShowFPS", "ShowFPS", App::ParamInfo::Bool, false)
        .setTitle("Show counter of frames per second")
        .setDoc("Show a frames per second counter in the 3D views. Applies at once."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "UseVBO", "UseVBO", App::ParamInfo::Bool, false)
        .setTitle("Use vertex buffer objects")
        .setDoc("Let Coin draw with vertex buffer objects. Applies at once to the\n"
"open 3D views except split views; the driver override that goes\n"
"with it is set at startup only."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "Orthographic", "Orthographic", App::ParamInfo::Bool, true)
        .setTitle("Orthographic rendering")
        .setDoc("Use an orthographic camera in the 3D views; the opposite of\n"
"Perspective."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "Perspective", "Perspective", App::ParamInfo::Bool, false)
        .setTitle("Perspective rendering")
        .setDoc("Use a perspective camera in the 3D views. Read when a view is\n"
"created; with ApplyCameraTypeToAll on, a change switches the open\n"
"views too."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ApplyCameraTypeToAll", "ApplyCameraTypeToAll", App::ParamInfo::Bool, false)
        .setTitle("Apply camera type to existing views")
        .setDoc("When the camera type setting changes, switch every open 3D view\n"
"to it as well."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "AntiAliasing", "AntiAliasing", App::ParamInfo::Int, 3)
        .setTitle("Anti-aliasing")
        .setDoc("Anti-aliasing of the 3D views: 0 none, 1 line smoothing, 2 MSAA\n"
"2x, 3 MSAA 4x, 4 MSAA 8x. Without multisampling the rim of a\n"
"face that no edge runs along is a staircase. A change is taken\n"
"by the open views at once."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "TransparentObjectRenderType", "TransparentObjectRenderType", App::ParamInfo::Int, 0)
        .setTitle("Transparent object render type")
        .setDoc("How Coin draws transparent objects: 0 in one pass, 1 with the back\n"
"faces of non-solid objects in a pass of their own. Applies at once\n"
"to the open 3D views except split views."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "InternalTextureFormat", "InternalTextureFormat", App::ParamInfo::String, "Default")
        .setTitle("Offscreen buffer format")
        .setDoc("Pixel format of the offscreen buffer a 3D view is drawn into:\n"
"Default, GL_RGB, GL_RGBA, GL_RGB8, GL_RGBA8, GL_RGB10,\n"
"GL_RGB10_A2, GL_RGB16, GL_RGBA16, GL_RGB32F or GL_RGBA32F. Read\n"
"each time a buffer is created."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "Gradient", "Gradient", App::ParamInfo::Bool, true)
        .setTitle("Linear background gradient")
        .setDoc("Fill the background of the 3D views with a linear gradient from\n"
"BackgroundColor2 (top) to BackgroundColor3 (bottom). Wins over\n"
"RadialGradient. Applies at once."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "RadialGradient", "RadialGradient", App::ParamInfo::Bool, false)
        .setTitle("Radial background gradient")
        .setDoc("Fill the background of the 3D views with a radial gradient; used\n"
"when Gradient is off. With both off the plain BackgroundColor is\n"
"used. Applies at once."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "Simple", "Simple", App::ParamInfo::Bool, false)
        .setTitle("Simple background colour")
        .setDoc("The 'Simple color' choice of the Colors page. The views use a\n"
"plain background whenever Gradient and RadialGradient are both\n"
"off, whatever this says."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "BackgroundColor", "BackgroundColor", App::ParamInfo::Hex, 0xEAE5DCFF)
        .setTitle("Background colour")
        .setDoc("Colour of the 3D view background when no gradient is used.\n"
"Applies at once.")
        .setProxy("Color")
        .setTransparency(false),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "BackgroundColor2", "BackgroundColor2", App::ParamInfo::Hex, 0x333365FF)
        .setTitle("Background gradient, first colour")
        .setDoc("First colour of the background gradient of the 3D views: the top\n"
"of a linear one, the centre of a radial one. Applies at once.")
        .setProxy("Color")
        .setTransparency(false),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "BackgroundColor3", "BackgroundColor3", App::ParamInfo::Hex, 0xABABC1FF)
        .setTitle("Background gradient, last colour")
        .setDoc("Last colour of the background gradient of the 3D views: the\n"
"bottom of a linear one, the rim of a radial one. Applies at once.")
        .setProxy("Color")
        .setTransparency(false),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "BackgroundColor4", "BackgroundColor4", App::ParamInfo::Hex, 0x6F6F93FF)
        .setTitle("Background gradient, middle colour")
        .setDoc("Middle colour of the background gradient of the 3D views; used\n"
"only with UseBackgroundColorMid on. Applies at once.")
        .setProxy("Color")
        .setTransparency(false),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "UseBackgroundColorMid", "UseBackgroundColorMid", App::ParamInfo::Bool, false)
        .setTitle("Use a middle background colour")
        .setDoc("Give the background gradient of the 3D views a third, middle\n"
"colour (BackgroundColor4). Applies at once."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "EnableHeadlight", "EnableHeadlight", App::ParamInfo::Bool, true)
        .setTitle("Enable headlight")
        .setDoc("Light the 3D views with the headlight, which follows the camera.\n"
"Applies at once to every view with no light setting of its own."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "HeadlightColor", "HeadlightColor", App::ParamInfo::Hex, 0xFFFFFFFF)
        .setTitle("Headlight colour")
        .setDoc("Colour of the headlight of the 3D views. Applies at once.")
        .setProxy("Color")
        .setTransparency(false),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "HeadlightIntensity", "HeadlightIntensity", App::ParamInfo::Int, 100)
        .setTitle("Headlight intensity")
        .setDoc("Intensity of the headlight of the 3D views in percent, 0 to 100.\n"
"Applies at once."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "HeadlightDirection", "HeadlightDirection", App::ParamInfo::String, "")
        .setTitle("Headlight direction")
        .setDoc("Direction of the headlight relative to the camera, as (x,y,z).\n"
"Empty keeps the built-in direction. Turned in a 3D view from the\n"
"Display style menu (Direction), and stored here by its Save as\n"
"default. Applies at once."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "BacklightDirection", "BacklightDirection", App::ParamInfo::String, "")
        .setTitle("Backlight direction")
        .setDoc("Direction of the backlight relative to the camera, as (x,y,z).\n"
"Empty keeps the built-in direction. Applies at once."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "EnableFillLight", "EnableFillLight", App::ParamInfo::Bool, false)
        .setTitle("Enable fill light")
        .setDoc("Light the 3D views with an extra fill light from the side.\n"
"Applies at once."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "FillLightColor", "FillLightColor", App::ParamInfo::Hex, 0xE6FAFFFF)
        .setTitle("Fill light colour")
        .setDoc("Colour of the fill light of the 3D views. Applies at once.")
        .setProxy("Color")
        .setTransparency(false),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "FillLightIntensity", "FillLightIntensity", App::ParamInfo::Int, 60)
        .setTitle("Fill light intensity")
        .setDoc("Intensity of the fill light of the 3D views in percent, 0 to 100.\n"
"Applies at once."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "FillLightDirection", "FillLightDirection", App::ParamInfo::String, "")
        .setTitle("Fill light direction")
        .setDoc("Direction of the fill light relative to the camera, as (x,y,z).\n"
"Empty keeps the built-in direction. Applies at once."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "AmbientLightColor", "AmbientLightColor", App::ParamInfo::Hex, 0xFFFFFFFF)
        .setTitle("Ambient light colour")
        .setDoc("Colour of the ambient light of the 3D views. Applies at once.")
        .setProxy("Color")
        .setTransparency(false),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "AmbientLightIntensity", "AmbientLightIntensity", App::ParamInfo::Int, 20)
        .setTitle("Ambient light intensity")
        .setDoc("Intensity of the ambient light of the 3D views in percent, 0 to\n"
"100. Applies at once."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "NavigationStyle", "NavigationStyle", App::ParamInfo::String, "Gui::CADNavigationStyle")
        .setTitle("3D navigation style")
        .setDoc("Mouse navigation style of the 3D views, as picked in the preferences or from the navigation indicator: CAD, Blender, Gesture, OpenInventor and the others listed there. Applies at once to all open 3D views; TechDraw pages follow it as well."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "SameStyleForAllViews", "SameStyleForAllViews", App::ParamInfo::Bool, true)
        .setTitle("Same navigation style for all views")
        .setDoc("A navigation style picked from a 3D view's context menu becomes\n"
"the NavigationStyle setting, so that every view follows. When off\n"
"it changes that view only."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "OrbitStyle", "OrbitStyle", App::ParamInfo::Int, 1)
        .setTitle("Orbit style")
        .setDoc("How dragging rotates the 3D view: 0 turntable, 1 trackball, 2 free\n"
"turntable. Applies at once."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "RotationMode", "RotationMode", App::ParamInfo::Int, 1)
        .setTitle("Rotation mode")
        .setDoc("Centre of rotation in the 3D views: 0 the window centre, 1 the\n"
"point under the cursor, 2 the centre of the objects. Applies at\n"
"once."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "Sensitivity", "Sensitivity", App::ParamInfo::Float, 2.0)
        .setTitle("Rotation sensitivity")
        .setDoc("A value above 1 multiplies the angle of a mouse rotation of the 3D\n"
"view. Applies at once."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ResetCursorPosition", "ResetCursorPosition", App::ParamInfo::Bool, false)
        .setTitle("Reset cursor position on rotation")
        .setDoc("Move the mouse cursor to the rotation centre when a rotation of\n"
"the 3D view starts. Applies at once."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "InvertZoom", "InvertZoom", App::ParamInfo::Bool, true)
        .setTitle("Invert zoom")
        .setDoc("Invert the direction of zooming with the mouse wheel. The 3D\n"
"views and TechDraw pages follow at once; the dependency graph\n"
"reads it when it is opened."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ZoomAtCursor", "ZoomAtCursor", App::ParamInfo::Bool, true)
        .setTitle("Zoom at cursor")
        .setDoc("Zoom towards the point under the mouse cursor instead of the\n"
"centre of the view. Applies at once."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ZoomStep", "ZoomStep", App::ParamInfo::Float, 0.2)
        .setTitle("Zoom step")
        .setDoc("Zoom factor of one step of the mouse wheel, 0.01 to 1. Applies at\n"
"once to the 3D views and TechDraw pages."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "UseNavigationAnimations", "UseNavigationAnimations", App::ParamInfo::Bool, true)
        .setTitle("Animate camera moves")
        .setDoc("Animate camera moves such as switching to a standard view.\n"
"Applies at once."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "UseSpinningAnimations", "UseSpinningAnimations", App::ParamInfo::Bool, false)
        .setTitle("Spin after a rotation")
        .setDoc("Let the model keep spinning when the mouse button is released\n"
"during a rotation. Applies at once."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "AnimationDuration", "AnimationDuration", App::ParamInfo::Int, 250)
        .setTitle("Animation duration")
        .setDoc("Duration of an animated camera move in milliseconds, 100 to\n"
"10000. Read each time an animation starts."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "stopAnimatingIfDeactivated", "stopAnimatingIfDeactivated", App::ParamInfo::Int, 3000)
        .setTitle("Stop spinning when hidden after")
        .setDoc("Milliseconds after which a spinning 3D view stops once it is\n"
"hidden or minimized. A negative value never stops it."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ShowRotationCenter", "ShowRotationCenter", App::ParamInfo::Bool, true)
        .setTitle("Show rotation centre")
        .setDoc("Show a marker at the centre of rotation while a 3D view is\n"
"rotated. Read at each rotation."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "RotationCenterSize", "RotationCenterSize", App::ParamInfo::Float, 5.0)
        .setTitle("Rotation centre size")
        .setDoc("Size of the rotation centre marker, 1 to 100. Read when the marker\n"
"is next created."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "RotationCenterColor", "RotationCenterColor", App::ParamInfo::Hex, 0xFF000033)
        .setTitle("Rotation centre colour")
        .setDoc("Colour and opacity of the rotation centre marker: red and mostly\n"
"see-through unless set. Read when the marker is next created.")
        .setProxy("Color")
        .setTransparency(true),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ViewDirectionStep", "ViewDirectionStep", App::ParamInfo::Float, 7.5)
        .setTitle("Step of the view direction")
        .setDoc("How far one press of an arrow in the View Direction panel turns the 3D view, in degrees. The panel keeps what was set there last."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ViewDirectionCenter", "ViewDirectionCenter", App::ParamInfo::Int, 0)
        .setTitle("Center of the view direction")
        .setDoc("What the View Direction panel turns the 3D view about: 0 the middle of the 3D view, 1 the middle of the part, 2 the selected. The panel keeps what was chosen there last."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "NewDocumentCameraOrientation", "NewDocumentCameraOrientation", App::ParamInfo::String, "Trimetric")
        .setTitle("Default camera orientation")
        .setDoc("Camera orientation of a new document: Isometric, Dimetric,\n"
"Trimetric, Top, Front, Left, Right, Rear, Bottom, or Custom. Once\n"
"set, the Home view takes it too; until then Home is Top. Read at\n"
"each use."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "AutoFitToView", "AutoFitToView", App::ParamInfo::Bool, true)
        .setTitle("Fit view after opening a file")
        .setDoc("Fit the 3D view to the model after a file is opened or imported."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "ShowNaviCube", "ShowNaviCube", App::ParamInfo::Bool, true)
        .setTitle("Show navigation cube")
        .setDoc("Show the navigation cube in the 3D views. Applies at once."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "DisableTouchTilt", "DisableTouchTilt", App::ParamInfo::Bool, true)
        .setTitle("Disable touchscreen tilt gesture")
        .setDoc("Gesture navigation: ignore the rotation part of a two-finger\n"
"gesture on a touchscreen. Read at the start of each gesture."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "NavigationDebug", "NavigationDebug", App::ParamInfo::Bool, false)
        .setTitle("Log gesture navigation")
        .setDoc("Gesture navigation: write its state changes to the log. Read when\n"
"the Gesture style is created."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "GestureRollFwdCommand", "GestureRollFwdCommand", App::ParamInfo::String, "Std_SelForward")
        .setTitle("Roll forward gesture command")
        .setDoc("Gesture navigation: command run by the forward roll gesture."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "GestureRollBackCommand", "GestureRollBackCommand", App::ParamInfo::String, "Std_SelBack")
        .setTitle("Roll back gesture command")
        .setDoc("Gesture navigation: command run by the backward roll gesture."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "SaveWBbyTab", "SaveWBbyTab", App::ParamInfo::Bool, false)
        .setTitle("Remember active workbench by tab")
        .setDoc("Remember the active workbench separately for each view tab and\n"
"switch back to it when the tab is activated."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "CbLabelColor", "CbLabelColor", App::ParamInfo::Hex, 0xFFFFFFFF)
        .setTitle("Colour bar label colour")
        .setDoc("Colour of the value labels of a colour bar in the 3D view. Read\n"
"when the labels are next rebuilt.")
        .setProxy("Color")
        .setTransparency(false),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "CbLabelTextSize", "CbLabelTextSize", App::ParamInfo::Int, 13)
        .setTitle("Colour bar label size")
        .setDoc("Text size of the value labels of a colour bar in the 3D view, 4 to\n"
"36. Read when the labels are next rebuilt."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "BoundingBoxFontSize", "BoundingBoxFontSize", App::ParamInfo::Float, 10.0)
        .setTitle("Bounding box font size")
        .setDoc("Font size of the dimension labels on an object's bounding box, 2\n"
"to 64. Read when a bounding box is first shown for an object."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "DatumPointSize", "DatumPointSize", App::ParamInfo::Float, 2.5)
        .setTitle("Datum point size")
        .setDoc("Radius of the sphere drawn for a datum point."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "LocalCoordinateSystemSize", "LocalCoordinateSystemSize", App::ParamInfo::Float, 1.0)
        .setTitle("Datum scale factor")
        .setDoc("Scale factor of datum objects -- origin axes, planes, points --\n"
"when they are drawn at a fixed size on screen."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "DefaultShapeShininess", "DefaultShapeShininess", App::ParamInfo::Int, 37)
        .setTitle("Default shape shininess")
        .setDoc("Shininess of the appearance given to new objects, in percent.\n"
"Read each time a default appearance is made."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "DimensionsVisible", "DimensionsVisible", App::ParamInfo::Bool, true)
        .setTitle("Measurements shown")
        .setDoc("The measurements made with the measure tools are shown in the 3D\n"
"views. Stored by the command that toggles them; the views follow\n"
"at once."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "Dimensions3dVisible", "Dimensions3dVisible", App::ParamInfo::Bool, true)
        .setTitle("3D measurements shown")
        .setDoc("The direct, 3D, lines of the measurements are shown. Stored by\n"
"the command that toggles them; the views follow at once."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "DimensionsDeltaVisible", "DimensionsDeltaVisible", App::ParamInfo::Bool, true)
        .setTitle("Delta measurements shown")
        .setDoc("The lines of the measurements along the three axes are shown.\n"
"Stored by the command that toggles them; the views follow at\n"
"once."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "SavePicture", "SavePicture", App::ParamInfo::String, "")
        .setTitle("Save picture: last method")
        .setDoc("How the Save picture dialog last made its picture:\n"
"FramebufferObject, CoinOffscreenRenderer, GrabFramebuffer, or\n"
"empty for the dialog's own way. Stored when a method is chosen in\n"
"the dialog's options, and used for every picture saved."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "HeadlightRotationX", "HeadlightRotationX", App::ParamInfo::Float, 0.0)
        .setTitle("Headlight dragger: rotation x")
        .setDoc("First component of the rotation the dragger of the Light\n"
"sources page was left with. The view itself uses the headlight\n"
"direction, which the page stores with it."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "HeadlightRotationY", "HeadlightRotationY", App::ParamInfo::Float, 0.0)
        .setTitle("Headlight dragger: rotation y")
        .setDoc("Second component of the rotation of the dragger of the Light\n"
"sources page."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "HeadlightRotationZ", "HeadlightRotationZ", App::ParamInfo::Float, 0.0)
        .setTitle("Headlight dragger: rotation z")
        .setDoc("Third component of the rotation of the dragger of the Light\n"
"sources page."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "HeadlightRotationW", "HeadlightRotationW", App::ParamInfo::Float, 1.0)
        .setTitle("Headlight dragger: rotation w")
        .setDoc("Fourth component of the rotation of the dragger of the Light\n"
"sources page."),
    App::ParamInfo("Gui", "ViewParams", "User parameter:BaseApp/Preferences/View", "TestDrainHoldMS", "TestDrainHoldMS", App::ParamInfo::Int, 0)
        .setTitle("Testing: delay showing an opened document (ms)")
        .setDoc("For testing: an opened document's objects show in the 3D view this many milliseconds late. Leave it at 0. Until then the document counts as still loading and Refresh stays greyed out. 0 or less, no delay; at most 30000."),
}, [] { (void)instance(); }, true);

// Auto generated code (Tools/params_utils.py:define)
static const Base::SessionOnlyParameter _ViewParamsSessionOnlyRenderCache(
    "User parameter:BaseApp/Preferences/View", "FCInt", "RenderCache");

// Auto generated code (Tools/params_utils.py:define)
ParameterGrp::handle ViewParams::getHandle() {
    return instance()->handle;
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docUseViewArea() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Host views in a split-capable view area, so that several views\n"
"can share one tab side by side. Off, every view gets its own tab\n"
"and the split placement choices below do not apply.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getUseViewArea() {
    return instance()->UseViewArea.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultUseViewArea() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setUseViewArea(const bool &v) {
    instance()->handle->SetBool("UseViewArea",v);
    instance()->UseViewArea = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeUseViewArea() {
    instance()->handle->RemoveBool("UseViewArea");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docUseNewSelection() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Highlight selection and preselection through the selection root of\n"
"the 3D view, which allows picking sub-elements and objects inside\n"
"links. When off, only objects that ask for it are handled that way.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getUseNewSelection() {
    return instance()->UseNewSelection.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultUseNewSelection() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setUseNewSelection(const bool &v) {
    instance()->handle->SetBool("UseNewSelection",v);
    instance()->UseNewSelection = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeUseNewSelection() {
    instance()->handle->RemoveBool("UseNewSelection");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docUseSelectionRoot() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Give the visual copy a link makes of its linked object a selection\n"
"root of its own, so that each link is highlighted separately. When\n"
"off, a plain group without render caching is used.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getUseSelectionRoot() {
    return instance()->UseSelectionRoot.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultUseSelectionRoot() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setUseSelectionRoot(const bool &v) {
    instance()->handle->SetBool("UseSelectionRoot",v);
    instance()->UseSelectionRoot = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeUseSelectionRoot() {
    instance()->handle->RemoveBool("UseSelectionRoot");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docEnableSelection() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Enable selection, highlighted with specified color");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getEnableSelection() {
    return instance()->EnableSelection.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultEnableSelection() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setEnableSelection(const bool &v) {
    instance()->handle->SetBool("EnableSelection",v);
    instance()->EnableSelection = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeEnableSelection() {
    instance()->handle->RemoveBool("EnableSelection");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docEnablePreselection() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Enable preselection, highlighted with specified color");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getEnablePreselection() {
    return instance()->EnablePreselection.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultEnablePreselection() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setEnablePreselection(const bool &v) {
    instance()->handle->SetBool("EnablePreselection",v);
    instance()->EnablePreselection = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeEnablePreselection() {
    instance()->handle->RemoveBool("EnablePreselection");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docRenderCache() {
    return QT_TRANSLATE_NOOP("ViewParams",
"For developers and tests: which render path draws a 3D view.\n"
"0 automatic Coin caching, 1 distributed, 2 centralized, 3 the\n"
"render cache (the default). Counts only under the renderer type\n"
"'Legacy'; with the render engine it is always 3. Holds for this\n"
"session only, is never saved, and a value an older version saved\n"
"is dropped at start. Set it from Python, and every open 3D view\n"
"follows at once:\n"
"FreeCAD.ParamGet(\"User parameter:BaseApp/Preferences/View\").SetInt(\"RenderCache\", 0)");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getRenderCache() {
    return instance()->RenderCache.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultRenderCache() {
    const static long def = 3;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setRenderCache(const long &v) {
    instance()->handle->SetInt("RenderCache",v);
    instance()->RenderCache = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeRenderCache() {
    instance()->handle->RemoveInt("RenderCache");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docUnifiedCanvas() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Experimental: draw all the 3D views of a split view through one shared drawing surface, which keeps one copy of the scene in graphics memory for all of them. Off: each part of the split view draws on its own. Has an effect only when the 'Renderer type' setting is not Legacy. Applies at once.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getUnifiedCanvas() {
    return instance()->UnifiedCanvas.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultUnifiedCanvas() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setUnifiedCanvas(const bool &v) {
    instance()->handle->SetBool("UnifiedCanvas",v);
    instance()->UnifiedCanvas = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeUnifiedCanvas() {
    instance()->handle->RemoveBool("UnifiedCanvas");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docRandomColor() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Give every new object a random shape colour instead of the default\n"
"shape colour.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getRandomColor() {
    return instance()->RandomColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultRandomColor() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setRandomColor(const bool &v) {
    instance()->handle->SetBool("RandomColor",v);
    instance()->RandomColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeRandomColor() {
    instance()->handle->RemoveBool("RandomColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docBoundingBoxColor() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Colour of the bounding box drawn for an object that has its bounding\n"
"box display turned on.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long ViewParams::getBoundingBoxColor() {
    return instance()->BoundingBoxColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & ViewParams::defaultBoundingBoxColor() {
    const static unsigned long def = 0xFFFFFFFF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setBoundingBoxColor(const unsigned long &v) {
    instance()->handle->SetUnsigned("BoundingBoxColor",v);
    instance()->BoundingBoxColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeBoundingBoxColor() {
    instance()->handle->RemoveUnsigned("BoundingBoxColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docAnnotationTextColor() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Default text colour of new annotation objects.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long ViewParams::getAnnotationTextColor() {
    return instance()->AnnotationTextColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & ViewParams::defaultAnnotationTextColor() {
    const static unsigned long def = 0xFFFFFFFF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setAnnotationTextColor(const unsigned long &v) {
    instance()->handle->SetUnsigned("AnnotationTextColor",v);
    instance()->AnnotationTextColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeAnnotationTextColor() {
    instance()->handle->RemoveUnsigned("AnnotationTextColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docCursorCrosshairColor() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Colour of the crosshair the drawing tools of the Sketcher put in\n"
"place of the mouse pointer. The Sketcher's Appearance page shows\n"
"it. Takes effect at the next tool started.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long ViewParams::getCursorCrosshairColor() {
    return instance()->CursorCrosshairColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & ViewParams::defaultCursorCrosshairColor() {
    const static unsigned long def = 0xFFFFFFFF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setCursorCrosshairColor(const unsigned long &v) {
    instance()->handle->SetUnsigned("CursorCrosshairColor",v);
    instance()->CursorCrosshairColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeCursorCrosshairColor() {
    instance()->handle->RemoveUnsigned("CursorCrosshairColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docHighlightColor() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Pre-selection highlight color");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long ViewParams::getHighlightColor() {
    return instance()->HighlightColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & ViewParams::defaultHighlightColor() {
    const static unsigned long def = 0xE1E114FF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setHighlightColor(const unsigned long &v) {
    instance()->handle->SetUnsigned("HighlightColor",v);
    instance()->HighlightColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeHighlightColor() {
    instance()->handle->RemoveUnsigned("HighlightColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docSelectionColor() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Selection highlight color");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long ViewParams::getSelectionColor() {
    return instance()->SelectionColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & ViewParams::defaultSelectionColor() {
    const static unsigned long def = 0x1CAD1CFF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setSelectionColor(const unsigned long &v) {
    instance()->handle->SetUnsigned("SelectionColor",v);
    instance()->SelectionColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeSelectionColor() {
    instance()->handle->RemoveUnsigned("SelectionColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docMarkerSize() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Size in pixels of the point markers drawn in the 3D view, such as\n"
"sketch vertices and the end points of a measurement.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getMarkerSize() {
    return instance()->MarkerSize.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultMarkerSize() {
    const static long def = 7;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setMarkerSize(const long &v) {
    instance()->handle->SetInt("MarkerSize",v);
    instance()->MarkerSize = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeMarkerSize() {
    instance()->handle->RemoveInt("MarkerSize");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docDefaultLinkColor() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Default colour of the material of a new link, which is used when the\n"
"link overrides the material of its linked object.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long ViewParams::getDefaultLinkColor() {
    return instance()->DefaultLinkColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & ViewParams::defaultDefaultLinkColor() {
    const static unsigned long def = 0x66FFFFFF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setDefaultLinkColor(const unsigned long &v) {
    instance()->handle->SetUnsigned("DefaultLinkColor",v);
    instance()->DefaultLinkColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeDefaultLinkColor() {
    instance()->handle->RemoveUnsigned("DefaultLinkColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docDefaultShapeLineColor() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Default line colour of new shapes.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long ViewParams::getDefaultShapeLineColor() {
    return instance()->DefaultShapeLineColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & ViewParams::defaultDefaultShapeLineColor() {
    const static unsigned long def = 0x191919FF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setDefaultShapeLineColor(const unsigned long &v) {
    instance()->handle->SetUnsigned("DefaultShapeLineColor",v);
    instance()->DefaultShapeLineColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeDefaultShapeLineColor() {
    instance()->handle->RemoveUnsigned("DefaultShapeLineColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docDefaultShapeVertexColor() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Default vertex colour of new shapes.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long ViewParams::getDefaultShapeVertexColor() {
    return instance()->DefaultShapeVertexColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & ViewParams::defaultDefaultShapeVertexColor() {
    const static unsigned long def = 0x191919FF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setDefaultShapeVertexColor(const unsigned long &v) {
    instance()->handle->SetUnsigned("DefaultShapeVertexColor",v);
    instance()->DefaultShapeVertexColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeDefaultShapeVertexColor() {
    instance()->handle->RemoveUnsigned("DefaultShapeVertexColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docDefaultShapeColor() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Default face colour of new shapes. Not used while random colours are\n"
"turned on.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long ViewParams::getDefaultShapeColor() {
    return instance()->DefaultShapeColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & ViewParams::defaultDefaultShapeColor() {
    const static unsigned long def = 0xCCCCE6FF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setDefaultShapeColor(const unsigned long &v) {
    instance()->handle->SetUnsigned("DefaultShapeColor",v);
    instance()->DefaultShapeColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeDefaultShapeColor() {
    instance()->handle->RemoveUnsigned("DefaultShapeColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docDefaultShapeTransparency() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Default transparency of new shapes in percent. 0 is opaque, 100 is\n"
"fully transparent.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getDefaultShapeTransparency() {
    return instance()->DefaultShapeTransparency.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultDefaultShapeTransparency() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setDefaultShapeTransparency(const long &v) {
    instance()->handle->SetInt("DefaultShapeTransparency",v);
    instance()->DefaultShapeTransparency = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeDefaultShapeTransparency() {
    instance()->handle->RemoveInt("DefaultShapeTransparency");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docDefaultShapeLineWidth() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Default line width of new shapes, in pixels.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getDefaultShapeLineWidth() {
    return instance()->DefaultShapeLineWidth.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultDefaultShapeLineWidth() {
    const static long def = 2;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setDefaultShapeLineWidth(const long &v) {
    instance()->handle->SetInt("DefaultShapeLineWidth",v);
    instance()->DefaultShapeLineWidth = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeDefaultShapeLineWidth() {
    instance()->handle->RemoveInt("DefaultShapeLineWidth");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docDefaultShapePointSize() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Default vertex size of new shapes, in pixels.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getDefaultShapePointSize() {
    return instance()->DefaultShapePointSize.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultDefaultShapePointSize() {
    const static long def = 2;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setDefaultShapePointSize(const long &v) {
    instance()->handle->SetInt("DefaultShapePointSize",v);
    instance()->DefaultShapePointSize = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeDefaultShapePointSize() {
    instance()->handle->RemoveInt("DefaultShapePointSize");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docCoinCycleCheck() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Check the 3D scene for an object that contains itself while the\n"
"scene is traversed. A cycle is reported and skipped instead of being\n"
"followed without end.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getCoinCycleCheck() {
    return instance()->CoinCycleCheck.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultCoinCycleCheck() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setCoinCycleCheck(const bool &v) {
    instance()->handle->SetBool("CoinCycleCheck",v);
    instance()->CoinCycleCheck = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeCoinCycleCheck() {
    instance()->handle->RemoveBool("CoinCycleCheck");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docEnablePropertyViewForInactiveDocument() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Keep the property view usable when the selected objects belong to a\n"
"document other than the active one. When off, the property view is\n"
"disabled for such a selection.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getEnablePropertyViewForInactiveDocument() {
    return instance()->EnablePropertyViewForInactiveDocument.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultEnablePropertyViewForInactiveDocument() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setEnablePropertyViewForInactiveDocument(const bool &v) {
    instance()->handle->SetBool("EnablePropertyViewForInactiveDocument",v);
    instance()->EnablePropertyViewForInactiveDocument = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeEnablePropertyViewForInactiveDocument() {
    instance()->handle->RemoveBool("EnablePropertyViewForInactiveDocument");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docShowSelectionBoundingBox() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Show selection bounding box instead of highlight");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getShowSelectionBoundingBox() {
    return instance()->ShowSelectionBoundingBox.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultShowSelectionBoundingBox() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setShowSelectionBoundingBox(const bool &v) {
    instance()->handle->SetBool("ShowSelectionBoundingBox",v);
    instance()->ShowSelectionBoundingBox = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeShowSelectionBoundingBox() {
    instance()->handle->RemoveBool("ShowSelectionBoundingBox");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docShowSelectionBoundingBoxThreshold() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Threshold for showing bounding box instead of selection highlight");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getShowSelectionBoundingBoxThreshold() {
    return instance()->ShowSelectionBoundingBoxThreshold.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultShowSelectionBoundingBoxThreshold() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setShowSelectionBoundingBoxThreshold(const long &v) {
    instance()->handle->SetInt("ShowSelectionBoundingBoxThreshold",v);
    instance()->ShowSelectionBoundingBoxThreshold = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeShowSelectionBoundingBoxThreshold() {
    instance()->handle->RemoveInt("ShowSelectionBoundingBoxThreshold");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docUpdateSelectionVisual() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Bring back the selection highlight of a selected object when it is\n"
"shown again after being hidden.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getUpdateSelectionVisual() {
    return instance()->UpdateSelectionVisual.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultUpdateSelectionVisual() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setUpdateSelectionVisual(const bool &v) {
    instance()->handle->SetBool("UpdateSelectionVisual",v);
    instance()->UpdateSelectionVisual = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeUpdateSelectionVisual() {
    instance()->handle->RemoveBool("UpdateSelectionVisual");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docLinkChildrenDirect() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Show the children of a group with its own coordinate system, such as\n"
"a part or body, through a link view. A link to the group then shows\n"
"the children's visuals directly.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getLinkChildrenDirect() {
    return instance()->LinkChildrenDirect.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultLinkChildrenDirect() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setLinkChildrenDirect(const bool &v) {
    instance()->handle->SetBool("LinkChildrenDirect",v);
    instance()->LinkChildrenDirect = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeLinkChildrenDirect() {
    instance()->handle->RemoveBool("LinkChildrenDirect");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docShowSelectionOnTop() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Show selection always on top");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getShowSelectionOnTop() {
    return instance()->ShowSelectionOnTop.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultShowSelectionOnTop() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setShowSelectionOnTop(const bool &v) {
    instance()->handle->SetBool("ShowSelectionOnTop",v);
    instance()->ShowSelectionOnTop = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeShowSelectionOnTop() {
    instance()->handle->RemoveBool("ShowSelectionOnTop");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docShowPreSelectedFaceOnTop() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Show pre-selected face always on top");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getShowPreSelectedFaceOnTop() {
    return instance()->ShowPreSelectedFaceOnTop.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultShowPreSelectedFaceOnTop() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setShowPreSelectedFaceOnTop(const bool &v) {
    instance()->handle->SetBool("ShowPreSelectedFaceOnTop",v);
    instance()->ShowPreSelectedFaceOnTop = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeShowPreSelectedFaceOnTop() {
    instance()->handle->RemoveBool("ShowPreSelectedFaceOnTop");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docShowPreSelectedFaceOutline() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Show pre-selected face outline");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getShowPreSelectedFaceOutline() {
    return instance()->ShowPreSelectedFaceOutline.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultShowPreSelectedFaceOutline() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setShowPreSelectedFaceOutline(const bool &v) {
    instance()->handle->SetBool("ShowPreSelectedFaceOutline",v);
    instance()->ShowPreSelectedFaceOutline = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeShowPreSelectedFaceOutline() {
    instance()->handle->RemoveBool("ShowPreSelectedFaceOutline");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docShowSelectedFaceOutline() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Show selected face outline");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getShowSelectedFaceOutline() {
    return instance()->ShowSelectedFaceOutline.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultShowSelectedFaceOutline() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setShowSelectedFaceOutline(const bool &v) {
    instance()->handle->SetBool("ShowSelectedFaceOutline",v);
    instance()->ShowSelectedFaceOutline = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeShowSelectedFaceOutline() {
    instance()->handle->RemoveBool("ShowSelectedFaceOutline");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docOutlineThicken() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Muplication factor to increase outline width of the selected face.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getOutlineThicken() {
    return instance()->OutlineThicken.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultOutlineThicken() {
    const static double def = 4;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setOutlineThicken(const double &v) {
    instance()->handle->SetFloat("OutlineThicken",v);
    instance()->OutlineThicken = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeOutlineThicken() {
    instance()->handle->RemoveFloat("OutlineThicken");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docNoSelFaceHighlightWithOutline() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Do not highlight selected face if outline is enabled");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getNoSelFaceHighlightWithOutline() {
    return instance()->NoSelFaceHighlightWithOutline.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultNoSelFaceHighlightWithOutline() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setNoSelFaceHighlightWithOutline(const bool &v) {
    instance()->handle->SetBool("NoSelFaceHighlightWithOutline",v);
    instance()->NoSelFaceHighlightWithOutline = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeNoSelFaceHighlightWithOutline() {
    instance()->handle->RemoveBool("NoSelFaceHighlightWithOutline");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docNoPreSelFaceHighlightWithOutline() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Do not highlight pre-selected face if outline is enabled");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getNoPreSelFaceHighlightWithOutline() {
    return instance()->NoPreSelFaceHighlightWithOutline.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultNoPreSelFaceHighlightWithOutline() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setNoPreSelFaceHighlightWithOutline(const bool &v) {
    instance()->handle->SetBool("NoPreSelFaceHighlightWithOutline",v);
    instance()->NoPreSelFaceHighlightWithOutline = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeNoPreSelFaceHighlightWithOutline() {
    instance()->handle->RemoveBool("NoPreSelFaceHighlightWithOutline");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docAutoTransparentPick() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Make pre-selected object transparent for picking hidden lines");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getAutoTransparentPick() {
    return instance()->AutoTransparentPick.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultAutoTransparentPick() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setAutoTransparentPick(const bool &v) {
    instance()->handle->SetBool("AutoTransparentPick",v);
    instance()->AutoTransparentPick = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeAutoTransparentPick() {
    instance()->handle->RemoveBool("AutoTransparentPick");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docSelectElementOnTop() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Do box/lasso element selection on already selected objects if SelectionOnTop is enabled.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getSelectElementOnTop() {
    return instance()->SelectElementOnTop.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultSelectElementOnTop() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setSelectElementOnTop(const bool &v) {
    instance()->handle->SetBool("SelectElementOnTop",v);
    instance()->SelectElementOnTop = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeSelectElementOnTop() {
    instance()->handle->RemoveBool("SelectElementOnTop");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docTransparencyOnTop() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Transparency for the selected object when being shown on top.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getTransparencyOnTop() {
    return instance()->TransparencyOnTop.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultTransparencyOnTop() {
    const static double def = 0.5;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setTransparencyOnTop(const double &v) {
    instance()->handle->SetFloat("TransparencyOnTop",v);
    instance()->TransparencyOnTop = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeTransparencyOnTop() {
    instance()->handle->RemoveFloat("TransparencyOnTop");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docHiddenLineSync() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Specifies how to sync hidden line display style settings to opened document");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getHiddenLineSync() {
    return instance()->HiddenLineSync.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultHiddenLineSync() {
    const static long def = 1;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setHiddenLineSync(const long &v) {
    instance()->handle->SetInt("HiddenLineSync",v);
    instance()->HiddenLineSync = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeHiddenLineSync() {
    instance()->handle->RemoveInt("HiddenLineSync");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docHiddenLineSelectionOnTop() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Enable hidden line/point selection when SelectionOnTop is active.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getHiddenLineSelectionOnTop() {
    return instance()->HiddenLineSelectionOnTop.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultHiddenLineSelectionOnTop() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setHiddenLineSelectionOnTop(const bool &v) {
    instance()->handle->SetBool("HiddenLineSelectionOnTop",v);
    instance()->HiddenLineSelectionOnTop = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeHiddenLineSelectionOnTop() {
    instance()->handle->RemoveBool("HiddenLineSelectionOnTop");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docPartialHighlightOnFullSelect() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Enable partial highlight on full selection for object that supports it.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getPartialHighlightOnFullSelect() {
    return instance()->PartialHighlightOnFullSelect.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultPartialHighlightOnFullSelect() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setPartialHighlightOnFullSelect(const bool &v) {
    instance()->handle->SetBool("PartialHighlightOnFullSelect",v);
    instance()->PartialHighlightOnFullSelect = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removePartialHighlightOnFullSelect() {
    instance()->handle->RemoveBool("PartialHighlightOnFullSelect");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docSelectionLineThicken() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Muplication factor to increase the width of the selected line.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getSelectionLineThicken() {
    return instance()->SelectionLineThicken.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultSelectionLineThicken() {
    const static double def = 1.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setSelectionLineThicken(const double &v) {
    instance()->handle->SetFloat("SelectionLineThicken",v);
    instance()->SelectionLineThicken = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeSelectionLineThicken() {
    instance()->handle->RemoveFloat("SelectionLineThicken");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docSelectionLineMaxWidth() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Limit the selected line width when applying line thickening.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getSelectionLineMaxWidth() {
    return instance()->SelectionLineMaxWidth.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultSelectionLineMaxWidth() {
    const static double def = 4.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setSelectionLineMaxWidth(const double &v) {
    instance()->handle->SetFloat("SelectionLineMaxWidth",v);
    instance()->SelectionLineMaxWidth = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeSelectionLineMaxWidth() {
    instance()->handle->RemoveFloat("SelectionLineMaxWidth");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docSelectionPointScale() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Muplication factor to increase the size of the selected point.\n"
"If zero, then use line multiplication factor.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getSelectionPointScale() {
    return instance()->SelectionPointScale.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultSelectionPointScale() {
    const static double def = 1.5;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setSelectionPointScale(const double &v) {
    instance()->handle->SetFloat("SelectionPointScale",v);
    instance()->SelectionPointScale = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeSelectionPointScale() {
    instance()->handle->RemoveFloat("SelectionPointScale");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docSelectionPointMaxSize() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Limit the selected point size when applying size scale.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getSelectionPointMaxSize() {
    return instance()->SelectionPointMaxSize.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultSelectionPointMaxSize() {
    const static double def = 6.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setSelectionPointMaxSize(const double &v) {
    instance()->handle->SetFloat("SelectionPointMaxSize",v);
    instance()->SelectionPointMaxSize = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeSelectionPointMaxSize() {
    instance()->handle->RemoveFloat("SelectionPointMaxSize");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docPickRadius() {
    return QT_TRANSLATE_NOOP("ViewParams",
"How near the pointer has to be to an edge or a point to pick it. The distance grows with the scaling of the screen. A larger one makes things easy to pick, but can make small ones impossible to select.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getPickRadius() {
    return instance()->PickRadius.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultPickRadius() {
    const static double def = 5.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setPickRadius(const double &v) {
    instance()->handle->SetFloat("PickRadius",v);
    instance()->PickRadius = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removePickRadius() {
    instance()->handle->RemoveFloat("PickRadius");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docTouchLoupeLift() {
    return QT_TRANSLATE_NOOP("ViewParams",
"How far above the fingertip the touch loupe picks, in CSS pixels.\n"
"The pick ring and its centre dot sit this far above the contact\n"
"point so the finger never covers what it is aiming at.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getTouchLoupeLift() {
    return instance()->TouchLoupeLift.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultTouchLoupeLift() {
    const static double def = 28.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setTouchLoupeLift(const double &v) {
    instance()->handle->SetFloat("TouchLoupeLift",v);
    instance()->TouchLoupeLift = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeTouchLoupeLift() {
    instance()->handle->RemoveFloat("TouchLoupeLift");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docSelectionTransparency() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Transparency given to a selected face so that what lies behind it\n"
"stays visible, used when picking through objects and when the\n"
"highlight is drawn on top. 0 is opaque, 1 is invisible.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getSelectionTransparency() {
    return instance()->SelectionTransparency.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultSelectionTransparency() {
    const static double def = 0.5;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setSelectionTransparency(const double &v) {
    instance()->handle->SetFloat("SelectionTransparency",v);
    instance()->SelectionTransparency = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeSelectionTransparency() {
    instance()->handle->RemoveFloat("SelectionTransparency");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docSelectionLinePattern() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Dash pattern of the hidden part of a selected line that is shown on\n"
"top of the scene, as a 16 bit mask. 0 draws it solid.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getSelectionLinePattern() {
    return instance()->SelectionLinePattern.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultSelectionLinePattern() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setSelectionLinePattern(const long &v) {
    instance()->handle->SetInt("SelectionLinePattern",v);
    instance()->SelectionLinePattern = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeSelectionLinePattern() {
    instance()->handle->RemoveInt("SelectionLinePattern");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docSelectionLinePatternScale() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Number of times each bit of the dash pattern of a selected hidden\n"
"line is repeated. Larger values give longer dashes. 1 or less uses\n"
"the pattern as it is.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getSelectionLinePatternScale() {
    return instance()->SelectionLinePatternScale.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultSelectionLinePatternScale() {
    const static long def = 1;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setSelectionLinePatternScale(const long &v) {
    instance()->handle->SetInt("SelectionLinePatternScale",v);
    instance()->SelectionLinePatternScale = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeSelectionLinePatternScale() {
    instance()->handle->RemoveInt("SelectionLinePatternScale");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docSelectionHiddenLineWidth() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Width of the hidden line.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getSelectionHiddenLineWidth() {
    return instance()->SelectionHiddenLineWidth.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultSelectionHiddenLineWidth() {
    const static double def = 1.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setSelectionHiddenLineWidth(const double &v) {
    instance()->handle->SetFloat("SelectionHiddenLineWidth",v);
    instance()->SelectionHiddenLineWidth = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeSelectionHiddenLineWidth() {
    instance()->handle->RemoveFloat("SelectionHiddenLineWidth");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docSelectionBBoxLineWidth() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Line width in pixels of the bounding box drawn around a selected\n"
"object when selection is shown by bounding box.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getSelectionBBoxLineWidth() {
    return instance()->SelectionBBoxLineWidth.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultSelectionBBoxLineWidth() {
    const static double def = 3.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setSelectionBBoxLineWidth(const double &v) {
    instance()->handle->SetFloat("SelectionBBoxLineWidth",v);
    instance()->SelectionBBoxLineWidth = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeSelectionBBoxLineWidth() {
    instance()->handle->RemoveFloat("SelectionBBoxLineWidth");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docShowHighlightEdgeOnly() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Show pre-selection highlight edge only");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getShowHighlightEdgeOnly() {
    return instance()->ShowHighlightEdgeOnly.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultShowHighlightEdgeOnly() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setShowHighlightEdgeOnly(const bool &v) {
    instance()->handle->SetBool("ShowHighlightEdgeOnly",v);
    instance()->ShowHighlightEdgeOnly = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeShowHighlightEdgeOnly() {
    instance()->handle->RemoveBool("ShowHighlightEdgeOnly");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docPreSelectionDelay() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Shortest time in seconds between two preselection picks in the 3D\n"
"view while the mouse moves. 0 picks on every mouse move.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getPreSelectionDelay() {
    return instance()->PreSelectionDelay.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultPreSelectionDelay() {
    const static double def = 0.1;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setPreSelectionDelay(const double &v) {
    instance()->handle->SetFloat("PreSelectionDelay",v);
    instance()->PreSelectionDelay = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removePreSelectionDelay() {
    instance()->handle->RemoveFloat("PreSelectionDelay");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docPickBackFaceDelay() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Number of mouse wheel steps, with Shift and Ctrl held, that it takes\n"
"to move the pick one object further behind or back toward the\n"
"front.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getPickBackFaceDelay() {
    return instance()->PickBackFaceDelay.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultPickBackFaceDelay() {
    const static long def = 2;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setPickBackFaceDelay(const long &v) {
    instance()->handle->SetInt("PickBackFaceDelay",v);
    instance()->PickBackFaceDelay = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removePickBackFaceDelay() {
    instance()->handle->RemoveInt("PickBackFaceDelay");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docUseNewRayPick() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Stop a single pick in the 3D view at the nearest hit instead of\n"
"collecting everything along the pick ray. Off is the older and\n"
"slower way.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getUseNewRayPick() {
    return instance()->UseNewRayPick.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultUseNewRayPick() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setUseNewRayPick(const bool &v) {
    instance()->handle->SetBool("UseNewRayPick",v);
    instance()->UseNewRayPick = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeUseNewRayPick() {
    instance()->handle->RemoveBool("UseNewRayPick");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docViewSelectionExtendFactor() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Scale applied to the bounding box of the selection when testing\n"
"whether it is already in view, before the view is extended to\n"
"include it. Currently has no effect.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getViewSelectionExtendFactor() {
    return instance()->ViewSelectionExtendFactor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultViewSelectionExtendFactor() {
    const static double def = 0.5;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setViewSelectionExtendFactor(const double &v) {
    instance()->handle->SetFloat("ViewSelectionExtendFactor",v);
    instance()->ViewSelectionExtendFactor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeViewSelectionExtendFactor() {
    instance()->handle->RemoveFloat("ViewSelectionExtendFactor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docUseTightBoundingBox() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Show more accurate bounds when using bounding box selection style");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getUseTightBoundingBox() {
    return instance()->UseTightBoundingBox.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultUseTightBoundingBox() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setUseTightBoundingBox(const bool &v) {
    instance()->handle->SetBool("UseTightBoundingBox",v);
    instance()->UseTightBoundingBox = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeUseTightBoundingBox() {
    instance()->handle->RemoveBool("UseTightBoundingBox");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docUseBoundingBoxCache() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Remember the bounding boxes of objects instead of computing them\n"
"again on every request.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getUseBoundingBoxCache() {
    return instance()->UseBoundingBoxCache.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultUseBoundingBoxCache() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setUseBoundingBoxCache(const bool &v) {
    instance()->handle->SetBool("UseBoundingBoxCache",v);
    instance()->UseBoundingBoxCache = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeUseBoundingBoxCache() {
    instance()->handle->RemoveBool("UseBoundingBoxCache");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docRenderProjectedBBox() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Show projected bounding box that is aligned to axes of\n"
"global coordinate space");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getRenderProjectedBBox() {
    return instance()->RenderProjectedBBox.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultRenderProjectedBBox() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setRenderProjectedBBox(const bool &v) {
    instance()->handle->SetBool("RenderProjectedBBox",v);
    instance()->RenderProjectedBBox = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeRenderProjectedBBox() {
    instance()->handle->RemoveBool("RenderProjectedBBox");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docSelectionFaceWire() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Show hidden tirangulation wires for selected face");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getSelectionFaceWire() {
    return instance()->SelectionFaceWire.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultSelectionFaceWire() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setSelectionFaceWire(const bool &v) {
    instance()->handle->SetBool("SelectionFaceWire",v);
    instance()->SelectionFaceWire = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeSelectionFaceWire() {
    instance()->handle->RemoveBool("SelectionFaceWire");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docNewDocumentCameraScale() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Camera zoom of a new document, as the diameter of the sphere that\n"
"fits on the screen. A quarter of it is the default size of a new\n"
"coordinate system.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getNewDocumentCameraScale() {
    return instance()->NewDocumentCameraScale.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultNewDocumentCameraScale() {
    const static double def = 100.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setNewDocumentCameraScale(const double &v) {
    instance()->handle->SetFloat("NewDocumentCameraScale",v);
    instance()->NewDocumentCameraScale = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeNewDocumentCameraScale() {
    instance()->handle->RemoveFloat("NewDocumentCameraScale");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docMaxOnTopSelections() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Largest number of selected objects that are drawn on top of the\n"
"scene. A larger selection is highlighted in place, and the tree view\n"
"does not expand to show its items.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getMaxOnTopSelections() {
    return instance()->MaxOnTopSelections.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultMaxOnTopSelections() {
    const static long def = 100;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setMaxOnTopSelections(const long &v) {
    instance()->handle->SetInt("MaxOnTopSelections",v);
    instance()->MaxOnTopSelections = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeMaxOnTopSelections() {
    instance()->handle->RemoveInt("MaxOnTopSelections");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docMaxViewSelections() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Largest number of selected objects taken into account when the view\n"
"is fitted or aligned to the selection.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getMaxViewSelections() {
    return instance()->MaxViewSelections.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultMaxViewSelections() {
    const static long def = 100;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setMaxViewSelections(const long &v) {
    instance()->handle->SetInt("MaxViewSelections",v);
    instance()->MaxViewSelections = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeMaxViewSelections() {
    instance()->handle->RemoveInt("MaxViewSelections");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docMaxSelectionNotification() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Number of pending add and remove selection notices after which they\n"
"are replaced by one notice that the whole selection changed. 0 sets\n"
"no limit.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getMaxSelectionNotification() {
    return instance()->MaxSelectionNotification.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultMaxSelectionNotification() {
    const static long def = 100;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setMaxSelectionNotification(const long &v) {
    instance()->handle->SetInt("MaxSelectionNotification",v);
    instance()->MaxSelectionNotification = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeMaxSelectionNotification() {
    instance()->handle->RemoveInt("MaxSelectionNotification");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docMapChildrenPlacement() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Map child object into parent's coordinate space when showing on top.\n"
"Note that once activated, this option will also activate option ShowOnTop.\n"
"WARNING! This is an experimental option. Please use with caution.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getMapChildrenPlacement() {
    return instance()->MapChildrenPlacement.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultMapChildrenPlacement() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setMapChildrenPlacement(const bool &v) {
    instance()->handle->SetBool("MapChildrenPlacement",v);
    instance()->MapChildrenPlacement = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeMapChildrenPlacement() {
    instance()->handle->RemoveBool("MapChildrenPlacement");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docEditingTransparency() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Automatically make all object transparent except the one in edit");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getEditingTransparency() {
    return instance()->EditingTransparency.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultEditingTransparency() {
    const static double def = 0.5;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setEditingTransparency(const double &v) {
    instance()->handle->SetFloat("EditingTransparency",v);
    instance()->EditingTransparency = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeEditingTransparency() {
    instance()->handle->RemoveFloat("EditingTransparency");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docPerViewEdit() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Run an edit in the one view it is started in. The other 3D views of\n"
"the document, and the other viewers of a served one, keep showing the\n"
"document as it is and take no input for the edit. When off, every view\n"
"of the document joins the edit and can work in it. Takes effect with\n"
"the next edit.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getPerViewEdit() {
    return instance()->PerViewEdit.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultPerViewEdit() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setPerViewEdit(const bool &v) {
    instance()->handle->SetBool("PerViewEdit",v);
    instance()->PerViewEdit = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removePerViewEdit() {
    instance()->handle->RemoveBool("PerViewEdit");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docEditStepEachChange() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Make each change in an edit's task panel an undo step of its own, so\n"
"that it can be undone on its own; Cancel takes back all of the edit's.\n"
"When off, an edit's changes are one undo step, made at OK. Always on\n"
"with PerViewEdit. Takes effect with the next edit.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getEditStepEachChange() {
    return instance()->EditStepEachChange.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultEditStepEachChange() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setEditStepEachChange(const bool &v) {
    instance()->handle->SetBool("EditStepEachChange",v);
    instance()->EditStepEachChange = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeEditStepEachChange() {
    instance()->handle->RemoveBool("EditStepEachChange");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docPerViewSelection() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Give every view a selection of its own. What is selected in one view\n"
"is then selected, highlighted and acted on in that view only, and the\n"
"tree shows the selection of the active view. When off, the views share\n"
"one selection, and a view selects on its own only while it is in an\n"
"edit or has a task panel open. Takes effect for views opened\n"
"afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getPerViewSelection() {
    return instance()->PerViewSelection.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultPerViewSelection() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setPerViewSelection(const bool &v) {
    instance()->handle->SetBool("PerViewSelection",v);
    instance()->PerViewSelection = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removePerViewSelection() {
    instance()->handle->RemoveBool("PerViewSelection");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docTaskPanelInView() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Show a task panel inside the view it belongs to, where it stays\n"
"whichever view is active. When off, task panels are shown in the\n"
"Tasks tab of the combo view, which follows the active view. A panel\n"
"that is open stays where it is, and a view keeps the place chosen\n"
"on its own panel's title bar, until \"Apply to live views\" on the\n"
"preference page moves them all.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getTaskPanelInView() {
    return instance()->TaskPanelInView.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultTaskPanelInView() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setTaskPanelInView(const bool &v) {
    instance()->handle->SetBool("TaskPanelInView",v);
    instance()->TaskPanelInView = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeTaskPanelInView() {
    instance()->handle->RemoveBool("TaskPanelInView");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docDraggerScale() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Size of the transform dragger relative to the viewport.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getDraggerScale() {
    return instance()->DraggerScale.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultDraggerScale() {
    const static double def = 0.03;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setDraggerScale(const double &v) {
    instance()->handle->SetFloat("DraggerScale",v);
    instance()->DraggerScale = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeDraggerScale() {
    instance()->handle->RemoveFloat("DraggerScale");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docHiddenLineTransparency() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Overridden transparency value of all objects in the scene.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getHiddenLineTransparency() {
    return instance()->HiddenLineTransparency.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultHiddenLineTransparency() {
    const static double def = 0.4;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setHiddenLineTransparency(const double &v) {
    instance()->handle->SetFloat("HiddenLineTransparency",v);
    instance()->HiddenLineTransparency = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeHiddenLineTransparency() {
    instance()->handle->RemoveFloat("HiddenLineTransparency");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docHiddenLineOverrideTransparency() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Whether to override transparency of all objects in the scene.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getHiddenLineOverrideTransparency() {
    return instance()->HiddenLineOverrideTransparency.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultHiddenLineOverrideTransparency() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setHiddenLineOverrideTransparency(const bool &v) {
    instance()->handle->SetBool("HiddenLineOverrideTransparency",v);
    instance()->HiddenLineOverrideTransparency = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeHiddenLineOverrideTransparency() {
    instance()->handle->RemoveBool("HiddenLineOverrideTransparency");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docHiddenLineFaceColor() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Colour all faces are drawn in by the hidden line display style when\n"
"it overrides the face colour.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long ViewParams::getHiddenLineFaceColor() {
    return instance()->HiddenLineFaceColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & ViewParams::defaultHiddenLineFaceColor() {
    const static unsigned long def = 0xFFFFFFFF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setHiddenLineFaceColor(const unsigned long &v) {
    instance()->handle->SetUnsigned("HiddenLineFaceColor",v);
    instance()->HiddenLineFaceColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeHiddenLineFaceColor() {
    instance()->handle->RemoveUnsigned("HiddenLineFaceColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docHiddenLineOverrideFaceColor() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Enable preselection and highlight by specified color.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getHiddenLineOverrideFaceColor() {
    return instance()->HiddenLineOverrideFaceColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultHiddenLineOverrideFaceColor() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setHiddenLineOverrideFaceColor(const bool &v) {
    instance()->handle->SetBool("HiddenLineOverrideFaceColor",v);
    instance()->HiddenLineOverrideFaceColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeHiddenLineOverrideFaceColor() {
    instance()->handle->RemoveBool("HiddenLineOverrideFaceColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docHiddenLineColor() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Colour all lines and outlines are drawn in by the hidden line\n"
"display style when it overrides the line colour.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long ViewParams::getHiddenLineColor() {
    return instance()->HiddenLineColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & ViewParams::defaultHiddenLineColor() {
    const static unsigned long def = 0x000000FF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setHiddenLineColor(const unsigned long &v) {
    instance()->handle->SetUnsigned("HiddenLineColor",v);
    instance()->HiddenLineColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeHiddenLineColor() {
    instance()->handle->RemoveUnsigned("HiddenLineColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docHiddenLineOverrideColor() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Enable selection highlighting and use specified color");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getHiddenLineOverrideColor() {
    return instance()->HiddenLineOverrideColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultHiddenLineOverrideColor() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setHiddenLineOverrideColor(const bool &v) {
    instance()->handle->SetBool("HiddenLineOverrideColor",v);
    instance()->HiddenLineOverrideColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeHiddenLineOverrideColor() {
    instance()->handle->RemoveBool("HiddenLineOverrideColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docHiddenLineBackground() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Background colour of a 3D view in the hidden line display style,\n"
"used when overriding the background is turned on.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long ViewParams::getHiddenLineBackground() {
    return instance()->HiddenLineBackground.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & ViewParams::defaultHiddenLineBackground() {
    const static unsigned long def = 0xFFFFFFFF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setHiddenLineBackground(const unsigned long &v) {
    instance()->handle->SetUnsigned("HiddenLineBackground",v);
    instance()->HiddenLineBackground = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeHiddenLineBackground() {
    instance()->handle->RemoveUnsigned("HiddenLineBackground");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docHiddenLineOverrideBackground() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Replace the background of a 3D view with the hidden line background\n"
"colour while the hidden line display style is active.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getHiddenLineOverrideBackground() {
    return instance()->HiddenLineOverrideBackground.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultHiddenLineOverrideBackground() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setHiddenLineOverrideBackground(const bool &v) {
    instance()->handle->SetBool("HiddenLineOverrideBackground",v);
    instance()->HiddenLineOverrideBackground = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeHiddenLineOverrideBackground() {
    instance()->handle->RemoveBool("HiddenLineOverrideBackground");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docHiddenLineShaded() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Whether to enable shading in hidden line display style");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getHiddenLineShaded() {
    return instance()->HiddenLineShaded.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultHiddenLineShaded() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setHiddenLineShaded(const bool &v) {
    instance()->handle->SetBool("HiddenLineShaded",v);
    instance()->HiddenLineShaded = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeHiddenLineShaded() {
    instance()->handle->RemoveBool("HiddenLineShaded");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docHiddenLineShowOutline() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Show outline in hidden line display style (only works in experiemental renderer),.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getHiddenLineShowOutline() {
    return instance()->HiddenLineShowOutline.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultHiddenLineShowOutline() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setHiddenLineShowOutline(const bool &v) {
    instance()->handle->SetBool("HiddenLineShowOutline",v);
    instance()->HiddenLineShowOutline = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeHiddenLineShowOutline() {
    instance()->handle->RemoveBool("HiddenLineShowOutline");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docHiddenLinePerFaceOutline() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Render per face outline in hidden line display style (Warning! this may cause slow down),.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getHiddenLinePerFaceOutline() {
    return instance()->HiddenLinePerFaceOutline.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultHiddenLinePerFaceOutline() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setHiddenLinePerFaceOutline(const bool &v) {
    instance()->handle->SetBool("HiddenLinePerFaceOutline",v);
    instance()->HiddenLinePerFaceOutline = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeHiddenLinePerFaceOutline() {
    instance()->handle->RemoveBool("HiddenLinePerFaceOutline");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docHiddenLineSceneOutline() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Render outline of the whole scene.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getHiddenLineSceneOutline() {
    return instance()->HiddenLineSceneOutline.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultHiddenLineSceneOutline() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setHiddenLineSceneOutline(const bool &v) {
    instance()->handle->SetBool("HiddenLineSceneOutline",v);
    instance()->HiddenLineSceneOutline = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeHiddenLineSceneOutline() {
    instance()->handle->RemoveBool("HiddenLineSceneOutline");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docHiddenLineOutlineWidth() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Width in pixels of the outlines drawn by the hidden line display\n"
"style. 0 uses the default width.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getHiddenLineOutlineWidth() {
    return instance()->HiddenLineOutlineWidth.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultHiddenLineOutlineWidth() {
    const static double def = 0.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setHiddenLineOutlineWidth(const double &v) {
    instance()->handle->SetFloat("HiddenLineOutlineWidth",v);
    instance()->HiddenLineOutlineWidth = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeHiddenLineOutlineWidth() {
    instance()->handle->RemoveFloat("HiddenLineOutlineWidth");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docHiddenLineWidth() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Width in pixels of the lines of all objects in the hidden line\n"
"display style. A value below 1 keeps each object's own line width.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getHiddenLineWidth() {
    return instance()->HiddenLineWidth.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultHiddenLineWidth() {
    const static double def = 1.5;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setHiddenLineWidth(const double &v) {
    instance()->handle->SetFloat("HiddenLineWidth",v);
    instance()->HiddenLineWidth = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeHiddenLineWidth() {
    instance()->handle->RemoveFloat("HiddenLineWidth");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docHiddenLinePointSize() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Size in pixels of the vertices of all objects in the hidden line\n"
"display style. A value below 1 keeps each object's own point size.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getHiddenLinePointSize() {
    return instance()->HiddenLinePointSize.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultHiddenLinePointSize() {
    const static double def = 2;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setHiddenLinePointSize(const double &v) {
    instance()->handle->SetFloat("HiddenLinePointSize",v);
    instance()->HiddenLinePointSize = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeHiddenLinePointSize() {
    instance()->handle->RemoveFloat("HiddenLinePointSize");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docHiddenLineHideSeam() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Hide seam edges in hidden line display style.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getHiddenLineHideSeam() {
    return instance()->HiddenLineHideSeam.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultHiddenLineHideSeam() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setHiddenLineHideSeam(const bool &v) {
    instance()->handle->SetBool("HiddenLineHideSeam",v);
    instance()->HiddenLineHideSeam = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeHiddenLineHideSeam() {
    instance()->handle->RemoveBool("HiddenLineHideSeam");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docHiddenLineHideVertex() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Hide vertex in hidden line display style.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getHiddenLineHideVertex() {
    return instance()->HiddenLineHideVertex.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultHiddenLineHideVertex() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setHiddenLineHideVertex(const bool &v) {
    instance()->handle->SetBool("HiddenLineHideVertex",v);
    instance()->HiddenLineHideVertex = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeHiddenLineHideVertex() {
    instance()->handle->RemoveBool("HiddenLineHideVertex");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docHiddenLineHideFace() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Hide face in hidden line display style.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getHiddenLineHideFace() {
    return instance()->HiddenLineHideFace.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultHiddenLineHideFace() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setHiddenLineHideFace(const bool &v) {
    instance()->handle->SetBool("HiddenLineHideFace",v);
    instance()->HiddenLineHideFace = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeHiddenLineHideFace() {
    instance()->handle->RemoveBool("HiddenLineHideFace");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docStatusMessageTimeout() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Milliseconds a message stays in the status bar when the command\n"
"showing it gives no time of its own. 0 keeps it until the next\n"
"message.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getStatusMessageTimeout() {
    return instance()->StatusMessageTimeout.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultStatusMessageTimeout() {
    const static long def = 5000;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setStatusMessageTimeout(const long &v) {
    instance()->handle->SetInt("StatusMessageTimeout",v);
    instance()->StatusMessageTimeout = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeStatusMessageTimeout() {
    instance()->handle->RemoveInt("StatusMessageTimeout");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docShadowSync() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Which open documents take over a change of the shadow settings");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getShadowSync() {
    return instance()->ShadowSync.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultShadowSync() {
    const static long def = 1;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setShadowSync(const long &v) {
    instance()->handle->SetInt("ShadowSync",v);
    instance()->ShadowSync = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeShadowSync() {
    instance()->handle->RemoveInt("ShadowSync");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docShadowFlatLines() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Draw object with 'Flat lines' style when shadow is enabled.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getShadowFlatLines() {
    return instance()->ShadowFlatLines.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultShadowFlatLines() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setShadowFlatLines(const bool &v) {
    instance()->handle->SetBool("ShadowFlatLines",v);
    instance()->ShadowFlatLines = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeShadowFlatLines() {
    instance()->handle->RemoveBool("ShadowFlatLines");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docShadowDisplayMode() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Override view object display mode when shadow is enabled.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getShadowDisplayMode() {
    return instance()->ShadowDisplayMode.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultShadowDisplayMode() {
    const static long def = 2;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setShadowDisplayMode(const long &v) {
    instance()->handle->SetInt("ShadowDisplayMode",v);
    instance()->ShadowDisplayMode = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeShadowDisplayMode() {
    instance()->handle->RemoveInt("ShadowDisplayMode");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docShadowLightDirectionX() {
    return QT_TRANSLATE_NOOP("ViewParams",
"X component of the direction of the light that casts the shadow.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getShadowLightDirectionX() {
    return instance()->ShadowLightDirectionX.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultShadowLightDirectionX() {
    const static double def = -1.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setShadowLightDirectionX(const double &v) {
    instance()->handle->SetFloat("ShadowLightDirectionX",v);
    instance()->ShadowLightDirectionX = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeShadowLightDirectionX() {
    instance()->handle->RemoveFloat("ShadowLightDirectionX");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docShadowLightDirectionY() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Y component of the direction of the light that casts the shadow.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getShadowLightDirectionY() {
    return instance()->ShadowLightDirectionY.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultShadowLightDirectionY() {
    const static double def = -1.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setShadowLightDirectionY(const double &v) {
    instance()->handle->SetFloat("ShadowLightDirectionY",v);
    instance()->ShadowLightDirectionY = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeShadowLightDirectionY() {
    instance()->handle->RemoveFloat("ShadowLightDirectionY");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docShadowLightDirectionZ() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Z component of the direction of the light that casts the shadow.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getShadowLightDirectionZ() {
    return instance()->ShadowLightDirectionZ.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultShadowLightDirectionZ() {
    const static double def = -1.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setShadowLightDirectionZ(const double &v) {
    instance()->handle->SetFloat("ShadowLightDirectionZ",v);
    instance()->ShadowLightDirectionZ = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeShadowLightDirectionZ() {
    instance()->handle->RemoveFloat("ShadowLightDirectionZ");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docShadowShowGround() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Whether to show auto generated ground face. You can specify you own ground\n"
"object by changing its view property 'ShadowStyle' to 'Shadowed', meaning\n"
"that it will only receive but not cast shadow.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getShadowShowGround() {
    return instance()->ShadowShowGround.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultShadowShowGround() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::realisticShadowShowGround() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setShadowShowGround(const bool &v) {
    instance()->handle->SetBool("ShadowShowGround",v);
    instance()->ShadowShowGround = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeShadowShowGround() {
    instance()->handle->RemoveBool("ShadowShowGround");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docShadowGroundBackFaceCull() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Whether to show the ground when viewing from under the ground face");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getShadowGroundBackFaceCull() {
    return instance()->ShadowGroundBackFaceCull.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultShadowGroundBackFaceCull() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setShadowGroundBackFaceCull(const bool &v) {
    instance()->handle->SetBool("ShadowGroundBackFaceCull",v);
    instance()->ShadowGroundBackFaceCull = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeShadowGroundBackFaceCull() {
    instance()->handle->RemoveBool("ShadowGroundBackFaceCull");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docShadowGroundScale() {
    return QT_TRANSLATE_NOOP("ViewParams",
"The auto generated ground face is determined by the scene bounding box\n"
"multiplied by this scale");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getShadowGroundScale() {
    return instance()->ShadowGroundScale.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultShadowGroundScale() {
    const static double def = 2.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setShadowGroundScale(const double &v) {
    instance()->handle->SetFloat("ShadowGroundScale",v);
    instance()->ShadowGroundScale = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeShadowGroundScale() {
    instance()->handle->RemoveFloat("ShadowGroundScale");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docShadowGroundColor() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Colour of the ground that receives the shadow.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long ViewParams::getShadowGroundColor() {
    return instance()->ShadowGroundColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & ViewParams::defaultShadowGroundColor() {
    const static unsigned long def = 0x7D7D7DFF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setShadowGroundColor(const unsigned long &v) {
    instance()->handle->SetUnsigned("ShadowGroundColor",v);
    instance()->ShadowGroundColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeShadowGroundColor() {
    instance()->handle->RemoveUnsigned("ShadowGroundColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docShadowGroundBumpMap() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Image file used as a bump map that gives the shadow ground a surface\n"
"relief. Empty for a flat ground.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string ViewParams::getShadowGroundBumpMap() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->ShadowGroundBumpMap;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & ViewParams::defaultShadowGroundBumpMap() {
    const static std::string def = "";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setShadowGroundBumpMap(const std::string &v) {
    instance()->handle->SetASCII("ShadowGroundBumpMap",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->ShadowGroundBumpMap = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeShadowGroundBumpMap() {
    instance()->handle->RemoveASCII("ShadowGroundBumpMap");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docShadowGroundTexture() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Image file drawn as a texture on the ground that receives the\n"
"shadow. Empty for a ground of plain colour.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string ViewParams::getShadowGroundTexture() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->ShadowGroundTexture;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & ViewParams::defaultShadowGroundTexture() {
    const static std::string def = "";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setShadowGroundTexture(const std::string &v) {
    instance()->handle->SetASCII("ShadowGroundTexture",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->ShadowGroundTexture = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeShadowGroundTexture() {
    instance()->handle->RemoveASCII("ShadowGroundTexture");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docShadowGroundTextureSize() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Specifies the physcal length of the ground texture image size.\n"
"Texture mappings beyond this size will be wrapped around");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getShadowGroundTextureSize() {
    return instance()->ShadowGroundTextureSize.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultShadowGroundTextureSize() {
    const static double def = 100.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setShadowGroundTextureSize(const double &v) {
    instance()->handle->SetFloat("ShadowGroundTextureSize",v);
    instance()->ShadowGroundTextureSize = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeShadowGroundTextureSize() {
    instance()->handle->RemoveFloat("ShadowGroundTextureSize");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docShadowTransparency() {
    return QT_TRANSLATE_NOOP("ViewParams",
"How transparent the shadow itself is, where the ground carries the\n"
"shadow and nothing else (Ground transparency at 1). 0 paints a solid\n"
"shadow, 1 an invisible one; the unshadowed ground is hidden either\n"
"way. Coin spelled this SoShadowTransparency and defaulted it to the\n"
"same 0.2.\n"
"\n"
"A drawn ground ignores it -- there the shadow is the ground shaded,\n"
"and how dark it goes is a matter of the light.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getShadowTransparency() {
    return instance()->ShadowTransparency.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultShadowTransparency() {
    const static double def = 0.2;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::realisticShadowTransparency() {
    const static double def = 0.6;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setShadowTransparency(const double &v) {
    instance()->handle->SetFloat("ShadowTransparency",v);
    instance()->ShadowTransparency = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeShadowTransparency() {
    instance()->handle->RemoveFloat("ShadowTransparency");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docShadowGroundTransparency() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Transparency of the ground that receives the shadow. 1 (the default)\n"
"draws the shadow only, with no ground plane; lower values draw a\n"
"shaded ground of that transparency. A ground reflection always draws\n"
"the ground.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getShadowGroundTransparency() {
    return instance()->ShadowGroundTransparency.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultShadowGroundTransparency() {
    const static double def = 1.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::realisticShadowGroundTransparency() {
    const static double def = 1.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setShadowGroundTransparency(const double &v) {
    instance()->handle->SetFloat("ShadowGroundTransparency",v);
    instance()->ShadowGroundTransparency = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeShadowGroundTransparency() {
    instance()->handle->RemoveFloat("ShadowGroundTransparency");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docShadowGroundShading() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Render ground with shading. If disabled, the ground and the shadow casted\n"
"on ground will not change shading when viewing in different angle.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getShadowGroundShading() {
    return instance()->ShadowGroundShading.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultShadowGroundShading() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setShadowGroundShading(const bool &v) {
    instance()->handle->SetBool("ShadowGroundShading",v);
    instance()->ShadowGroundShading = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeShadowGroundShading() {
    instance()->handle->RemoveBool("ShadowGroundShading");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docShadowExtraRedraw() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Redraw the 3D view once more after a change while shadows are shown,\n"
"so that the shadow catches up with the scene. Currently has no\n"
"effect.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getShadowExtraRedraw() {
    return instance()->ShadowExtraRedraw.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultShadowExtraRedraw() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setShadowExtraRedraw(const bool &v) {
    instance()->handle->SetBool("ShadowExtraRedraw",v);
    instance()->ShadowExtraRedraw = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeShadowExtraRedraw() {
    instance()->handle->RemoveBool("ShadowExtraRedraw");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docShadowSmoothBorder() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Specifies the blur raidus of the shadow edge. Higher number will result in\n"
"slower rendering speed on scene change. Use a lower 'Precision' value to\n"
"counter the effect.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getShadowSmoothBorder() {
    return instance()->ShadowSmoothBorder.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultShadowSmoothBorder() {
    const static long def = 40;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::realisticShadowSmoothBorder() {
    const static long def = 100;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setShadowSmoothBorder(const long &v) {
    instance()->handle->SetInt("ShadowSmoothBorder",v);
    instance()->ShadowSmoothBorder = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeShadowSmoothBorder() {
    instance()->handle->RemoveInt("ShadowSmoothBorder");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docShadowSpreadSize() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Specifies the spread size for a soft shadow. The resulting spread size is\n"
"dependent on the model scale");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getShadowSpreadSize() {
    return instance()->ShadowSpreadSize.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultShadowSpreadSize() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setShadowSpreadSize(const long &v) {
    instance()->handle->SetInt("ShadowSpreadSize",v);
    instance()->ShadowSpreadSize = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeShadowSpreadSize() {
    instance()->handle->RemoveInt("ShadowSpreadSize");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docShadowSpreadSampleSize() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Specifies the sample size used for rendering shadow spread. A value 0\n"
"corresponds to a sampling square of 2x2. And 1 corresponds to 3x3, etc.\n"
"The bigger the size the slower the rendering speed. You can use a lower\n"
"'Precision' value to counter the effect.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getShadowSpreadSampleSize() {
    return instance()->ShadowSpreadSampleSize.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultShadowSpreadSampleSize() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setShadowSpreadSampleSize(const long &v) {
    instance()->handle->SetInt("ShadowSpreadSampleSize",v);
    instance()->ShadowSpreadSampleSize = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeShadowSpreadSampleSize() {
    instance()->handle->RemoveInt("ShadowSpreadSampleSize");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docShadowPrecision() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Specifies shadow precision. This parameter affects the internal texture\n"
"size used to hold the casted shadows. You might want a bigger texture if\n"
"you want a hard shadow but a smaller one for soft shadow.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getShadowPrecision() {
    return instance()->ShadowPrecision.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultShadowPrecision() {
    const static double def = 1.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setShadowPrecision(const double &v) {
    instance()->handle->SetFloat("ShadowPrecision",v);
    instance()->ShadowPrecision = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeShadowPrecision() {
    instance()->handle->RemoveFloat("ShadowPrecision");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docShadowEpsilon() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Epsilon is used to offset the shadow map depth from the model depth.\n"
"Should be set to as low a number as possible without causing flickering\n"
"in the shadows or on non-shadowed objects.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getShadowEpsilon() {
    return instance()->ShadowEpsilon.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultShadowEpsilon() {
    const static double def = 1e-05;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setShadowEpsilon(const double &v) {
    instance()->handle->SetFloat("ShadowEpsilon",v);
    instance()->ShadowEpsilon = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeShadowEpsilon() {
    instance()->handle->RemoveFloat("ShadowEpsilon");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docShadowEpsilonMinimum() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Lower bound enforced on the shadow Epsilon (both the per-view\n"
"Shadow_Epsilon property constraint and the render-cache backend).\n"
"The variance shadow map needs a small non-zero epsilon or its\n"
"Chebyshev bound is numerically unstable and speckles the\n"
"self-shadowed side of curved surfaces. Zero disables the floor.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getShadowEpsilonMinimum() {
    return instance()->ShadowEpsilonMinimum.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultShadowEpsilonMinimum() {
    const static double def = 1e-06;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setShadowEpsilonMinimum(const double &v) {
    instance()->handle->SetFloat("ShadowEpsilonMinimum",v);
    instance()->ShadowEpsilonMinimum = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeShadowEpsilonMinimum() {
    instance()->handle->RemoveFloat("ShadowEpsilonMinimum");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docShadowThreshold() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Can be used to avoid light bleeding in merged shadows cast from different objects.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getShadowThreshold() {
    return instance()->ShadowThreshold.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultShadowThreshold() {
    const static double def = 0.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setShadowThreshold(const double &v) {
    instance()->handle->SetFloat("ShadowThreshold",v);
    instance()->ShadowThreshold = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeShadowThreshold() {
    instance()->handle->RemoveFloat("ShadowThreshold");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docShadowBoundBoxScale() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Scene bounding box is used to determine the scale of the shadow texture.\n"
"You can increase the bounding box scale to avoid execessive clipping of\n"
"shadows when viewing up close in certain angle.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getShadowBoundBoxScale() {
    return instance()->ShadowBoundBoxScale.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultShadowBoundBoxScale() {
    const static double def = 1.2;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setShadowBoundBoxScale(const double &v) {
    instance()->handle->SetFloat("ShadowBoundBoxScale",v);
    instance()->ShadowBoundBoxScale = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeShadowBoundBoxScale() {
    instance()->handle->RemoveFloat("ShadowBoundBoxScale");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docShadowMaxDistance() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Specifics the clipping distance for when rendering shadows.\n"
"You can increase the bounding box scale to avoid execessive\n"
"clipping of shadows when viewing up close in certain angle.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getShadowMaxDistance() {
    return instance()->ShadowMaxDistance.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultShadowMaxDistance() {
    const static double def = 0.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setShadowMaxDistance(const double &v) {
    instance()->handle->SetFloat("ShadowMaxDistance",v);
    instance()->ShadowMaxDistance = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeShadowMaxDistance() {
    instance()->handle->RemoveFloat("ShadowMaxDistance");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docShadowTransparentShadow() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Whether to cast shadow from transparent objects.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getShadowTransparentShadow() {
    return instance()->ShadowTransparentShadow.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultShadowTransparentShadow() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setShadowTransparentShadow(const bool &v) {
    instance()->handle->SetBool("ShadowTransparentShadow",v);
    instance()->ShadowTransparentShadow = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeShadowTransparentShadow() {
    instance()->handle->RemoveBool("ShadowTransparentShadow");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docShadowUpdateGround() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Auto update shadow ground on scene changes. You can manually\n"
"update the ground by using the 'Fit view' command");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getShadowUpdateGround() {
    return instance()->ShadowUpdateGround.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultShadowUpdateGround() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setShadowUpdateGround(const bool &v) {
    instance()->handle->SetBool("ShadowUpdateGround",v);
    instance()->ShadowUpdateGround = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeShadowUpdateGround() {
    instance()->handle->RemoveBool("ShadowUpdateGround");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docPropertyViewTimer() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Milliseconds the property view waits before it refreshes after the\n"
"selection or a property changes.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long ViewParams::getPropertyViewTimer() {
    return instance()->PropertyViewTimer.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & ViewParams::defaultPropertyViewTimer() {
    const static unsigned long def = 100;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setPropertyViewTimer(const unsigned long &v) {
    instance()->handle->SetUnsigned("PropertyViewTimer",v);
    instance()->PropertyViewTimer = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removePropertyViewTimer() {
    instance()->handle->RemoveUnsigned("PropertyViewTimer");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docHierarchyAscend() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Enable selection of upper hierarchy by repeatedly click some already\n"
"selected sub-element.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getHierarchyAscend() {
    return instance()->HierarchyAscend.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultHierarchyAscend() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setHierarchyAscend(const bool &v) {
    instance()->handle->SetBool("HierarchyAscend",v);
    instance()->HierarchyAscend = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeHierarchyAscend() {
    instance()->handle->RemoveBool("HierarchyAscend");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docCommandHistorySize() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Maximum number of commands saved in history");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getCommandHistorySize() {
    return instance()->CommandHistorySize.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultCommandHistorySize() {
    const static long def = 20;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setCommandHistorySize(const long &v) {
    instance()->handle->SetInt("CommandHistorySize",v);
    instance()->CommandHistorySize = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeCommandHistorySize() {
    instance()->handle->RemoveInt("CommandHistorySize");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docPieMenuIconSize() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Pie menu icon size");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getPieMenuIconSize() {
    return instance()->PieMenuIconSize.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultPieMenuIconSize() {
    const static long def = 24;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setPieMenuIconSize(const long &v) {
    instance()->handle->SetInt("PieMenuIconSize",v);
    instance()->PieMenuIconSize = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removePieMenuIconSize() {
    instance()->handle->RemoveInt("PieMenuIconSize");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docPieMenuRadius() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Pie menu radius");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getPieMenuRadius() {
    return instance()->PieMenuRadius.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultPieMenuRadius() {
    const static long def = 100;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setPieMenuRadius(const long &v) {
    instance()->handle->SetInt("PieMenuRadius",v);
    instance()->PieMenuRadius = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removePieMenuRadius() {
    instance()->handle->RemoveInt("PieMenuRadius");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docPieMenuTriggerRadius() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Pie menu hover trigger radius");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getPieMenuTriggerRadius() {
    return instance()->PieMenuTriggerRadius.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultPieMenuTriggerRadius() {
    const static long def = 60;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setPieMenuTriggerRadius(const long &v) {
    instance()->handle->SetInt("PieMenuTriggerRadius",v);
    instance()->PieMenuTriggerRadius = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removePieMenuTriggerRadius() {
    instance()->handle->RemoveInt("PieMenuTriggerRadius");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docPieMenuFontSize() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Pie menu font size");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getPieMenuFontSize() {
    return instance()->PieMenuFontSize.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultPieMenuFontSize() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setPieMenuFontSize(const long &v) {
    instance()->handle->SetInt("PieMenuFontSize",v);
    instance()->PieMenuFontSize = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removePieMenuFontSize() {
    instance()->handle->RemoveInt("PieMenuFontSize");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docPieMenuTriggerDelay() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Pie menu sub-menu hover trigger delay, 0 to disable");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getPieMenuTriggerDelay() {
    return instance()->PieMenuTriggerDelay.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultPieMenuTriggerDelay() {
    const static long def = 200;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setPieMenuTriggerDelay(const long &v) {
    instance()->handle->SetInt("PieMenuTriggerDelay",v);
    instance()->PieMenuTriggerDelay = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removePieMenuTriggerDelay() {
    instance()->handle->RemoveInt("PieMenuTriggerDelay");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docPieMenuTriggerAction() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Pie menu action trigger on hover");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getPieMenuTriggerAction() {
    return instance()->PieMenuTriggerAction.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultPieMenuTriggerAction() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setPieMenuTriggerAction(const bool &v) {
    instance()->handle->SetBool("PieMenuTriggerAction",v);
    instance()->PieMenuTriggerAction = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removePieMenuTriggerAction() {
    instance()->handle->RemoveBool("PieMenuTriggerAction");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docPieMenuAnimationDuration() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Pie menu animation duration, 0 to disable");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getPieMenuAnimationDuration() {
    return instance()->PieMenuAnimationDuration.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultPieMenuAnimationDuration() {
    const static long def = 250;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setPieMenuAnimationDuration(const long &v) {
    instance()->handle->SetInt("PieMenuAnimationDuration",v);
    instance()->PieMenuAnimationDuration = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removePieMenuAnimationDuration() {
    instance()->handle->RemoveInt("PieMenuAnimationDuration");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docPieMenuAnimationCurve() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Pie menu animation curve type");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getPieMenuAnimationCurve() {
    return instance()->PieMenuAnimationCurve.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultPieMenuAnimationCurve() {
    const static long def = 38;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setPieMenuAnimationCurve(const long &v) {
    instance()->handle->SetInt("PieMenuAnimationCurve",v);
    instance()->PieMenuAnimationCurve = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removePieMenuAnimationCurve() {
    instance()->handle->RemoveInt("PieMenuAnimationCurve");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docPieMenuCenterRadius() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Pie menu center circle radius, 0 to disable");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getPieMenuCenterRadius() {
    return instance()->PieMenuCenterRadius.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultPieMenuCenterRadius() {
    const static long def = 10;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setPieMenuCenterRadius(const long &v) {
    instance()->handle->SetInt("PieMenuCenterRadius",v);
    instance()->PieMenuCenterRadius = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removePieMenuCenterRadius() {
    instance()->handle->RemoveInt("PieMenuCenterRadius");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docPieMenuPopup() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Show pie menu as a popup widget, disable it to work around some graphics driver problem");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getPieMenuPopup() {
    return instance()->PieMenuPopup.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultPieMenuPopup() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setPieMenuPopup(const bool &v) {
    instance()->handle->SetBool("PieMenuPopup",v);
    instance()->PieMenuPopup = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removePieMenuPopup() {
    instance()->handle->RemoveBool("PieMenuPopup");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docStickyTaskControl() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Makes the task dialog buttons stay at top or bottom of task view.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getStickyTaskControl() {
    return instance()->StickyTaskControl.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultStickyTaskControl() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setStickyTaskControl(const bool &v) {
    instance()->handle->SetBool("StickyTaskControl",v);
    instance()->StickyTaskControl = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeStickyTaskControl() {
    instance()->handle->RemoveBool("StickyTaskControl");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docColorOnTop() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Show object on top when editing its color.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getColorOnTop() {
    return instance()->ColorOnTop.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultColorOnTop() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setColorOnTop(const bool &v) {
    instance()->handle->SetBool("ColorOnTop",v);
    instance()->ColorOnTop = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeColorOnTop() {
    instance()->handle->RemoveBool("ColorOnTop");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docAutoSortWBList() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Sort the workbenches by name in the workbench selector and in View > Workbench. Off: they keep the order set on the Workbenches preference page.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getAutoSortWBList() {
    return instance()->AutoSortWBList.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultAutoSortWBList() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setAutoSortWBList(const bool &v) {
    instance()->handle->SetBool("AutoSortWBList",v);
    instance()->AutoSortWBList = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeAutoSortWBList() {
    instance()->handle->RemoveBool("AutoSortWBList");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docMaxCameraAnimatePeriod() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Maximum camera move animation duration in milliseconds.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getMaxCameraAnimatePeriod() {
    return instance()->MaxCameraAnimatePeriod.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultMaxCameraAnimatePeriod() {
    const static long def = 3000;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setMaxCameraAnimatePeriod(const long &v) {
    instance()->handle->SetInt("MaxCameraAnimatePeriod",v);
    instance()->MaxCameraAnimatePeriod = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeMaxCameraAnimatePeriod() {
    instance()->handle->RemoveInt("MaxCameraAnimatePeriod");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docTaskNoWheelFocus() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Do not accept wheel focus on input fields in task panels.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getTaskNoWheelFocus() {
    return instance()->TaskNoWheelFocus.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultTaskNoWheelFocus() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setTaskNoWheelFocus(const bool &v) {
    instance()->handle->SetBool("TaskNoWheelFocus",v);
    instance()->TaskNoWheelFocus = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeTaskNoWheelFocus() {
    instance()->handle->RemoveBool("TaskNoWheelFocus");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docGestureLongPressRotationCenter() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Set rotation center on press in gesture navigation mode.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getGestureLongPressRotationCenter() {
    return instance()->GestureLongPressRotationCenter.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultGestureLongPressRotationCenter() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setGestureLongPressRotationCenter(const bool &v) {
    instance()->handle->SetBool("GestureLongPressRotationCenter",v);
    instance()->GestureLongPressRotationCenter = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeGestureLongPressRotationCenter() {
    instance()->handle->RemoveBool("GestureLongPressRotationCenter");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docCheckWidgetPlacementOnRestore() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Check widget position and size on restore to make sure it is within the current screen.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getCheckWidgetPlacementOnRestore() {
    return instance()->CheckWidgetPlacementOnRestore.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultCheckWidgetPlacementOnRestore() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setCheckWidgetPlacementOnRestore(const bool &v) {
    instance()->handle->SetBool("CheckWidgetPlacementOnRestore",v);
    instance()->CheckWidgetPlacementOnRestore = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeCheckWidgetPlacementOnRestore() {
    instance()->handle->RemoveBool("CheckWidgetPlacementOnRestore");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docTextCursorWidth() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Text cursor width in pixel.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getTextCursorWidth() {
    return instance()->TextCursorWidth.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultTextCursorWidth() {
    const static long def = 1;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setTextCursorWidth(const long &v) {
    instance()->handle->SetInt("TextCursorWidth",v);
    instance()->TextCursorWidth = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeTextCursorWidth() {
    instance()->handle->RemoveInt("TextCursorWidth");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docPreselectionToolTipCorner() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Preselection tool tip docking corner.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getPreselectionToolTipCorner() {
    return instance()->PreselectionToolTipCorner.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultPreselectionToolTipCorner() {
    const static long def = 3;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setPreselectionToolTipCorner(const long &v) {
    instance()->handle->SetInt("PreselectionToolTipCorner",v);
    instance()->PreselectionToolTipCorner = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removePreselectionToolTipCorner() {
    instance()->handle->RemoveInt("PreselectionToolTipCorner");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docPreselectionToolTipOffsetX() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Preselection tool tip x offset relative to its docking corner.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getPreselectionToolTipOffsetX() {
    return instance()->PreselectionToolTipOffsetX.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultPreselectionToolTipOffsetX() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setPreselectionToolTipOffsetX(const long &v) {
    instance()->handle->SetInt("PreselectionToolTipOffsetX",v);
    instance()->PreselectionToolTipOffsetX = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removePreselectionToolTipOffsetX() {
    instance()->handle->RemoveInt("PreselectionToolTipOffsetX");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docPreselectionToolTipOffsetY() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Preselection tool tip y offset relative to its docking corner.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getPreselectionToolTipOffsetY() {
    return instance()->PreselectionToolTipOffsetY.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultPreselectionToolTipOffsetY() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setPreselectionToolTipOffsetY(const long &v) {
    instance()->handle->SetInt("PreselectionToolTipOffsetY",v);
    instance()->PreselectionToolTipOffsetY = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removePreselectionToolTipOffsetY() {
    instance()->handle->RemoveInt("PreselectionToolTipOffsetY");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docPreselectionToolTipFontSize() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Preselection tool tip font size. Set to 0 to use system default.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getPreselectionToolTipFontSize() {
    return instance()->PreselectionToolTipFontSize.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultPreselectionToolTipFontSize() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setPreselectionToolTipFontSize(const long &v) {
    instance()->handle->SetInt("PreselectionToolTipFontSize",v);
    instance()->PreselectionToolTipFontSize = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removePreselectionToolTipFontSize() {
    instance()->handle->RemoveInt("PreselectionToolTipFontSize");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docSectionFill() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Fill cross section plane.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getSectionFill() {
    return instance()->SectionFill.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultSectionFill() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setSectionFill(const bool &v) {
    instance()->handle->SetBool("SectionFill",v);
    instance()->SectionFill = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeSectionFill() {
    instance()->handle->RemoveBool("SectionFill");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docSectionFillInvert() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Invert cross section plane fill color.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getSectionFillInvert() {
    return instance()->SectionFillInvert.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultSectionFillInvert() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setSectionFillInvert(const bool &v) {
    instance()->handle->SetBool("SectionFillInvert",v);
    instance()->SectionFillInvert = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeSectionFillInvert() {
    instance()->handle->RemoveBool("SectionFillInvert");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docSectionConcave() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Cross section in concave.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getSectionConcave() {
    return instance()->SectionConcave.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultSectionConcave() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setSectionConcave(const bool &v) {
    instance()->handle->SetBool("SectionConcave",v);
    instance()->SectionConcave = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeSectionConcave() {
    instance()->handle->RemoveBool("SectionConcave");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docNoSectionOnTop() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Ignore section clip planes when rendering on top.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getNoSectionOnTop() {
    return instance()->NoSectionOnTop.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultNoSectionOnTop() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setNoSectionOnTop(const bool &v) {
    instance()->handle->SetBool("NoSectionOnTop",v);
    instance()->NoSectionOnTop = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeNoSectionOnTop() {
    instance()->handle->RemoveBool("NoSectionOnTop");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docSectionHatchTextureScale() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Section filling texture image scale.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getSectionHatchTextureScale() {
    return instance()->SectionHatchTextureScale.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultSectionHatchTextureScale() {
    const static double def = 1.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setSectionHatchTextureScale(const double &v) {
    instance()->handle->SetFloat("SectionHatchTextureScale",v);
    instance()->SectionHatchTextureScale = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeSectionHatchTextureScale() {
    instance()->handle->RemoveFloat("SectionHatchTextureScale");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docSectionHatchTexture() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Section filling texture image path.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string ViewParams::getSectionHatchTexture() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->SectionHatchTexture;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & ViewParams::defaultSectionHatchTexture() {
    const static std::string def = ":icons/section-hatch.png";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setSectionHatchTexture(const std::string &v) {
    instance()->handle->SetASCII("SectionHatchTexture",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->SectionHatchTexture = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeSectionHatchTexture() {
    instance()->handle->RemoveASCII("SectionHatchTexture");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docSectionHatchTextureEnable() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Enable section fill texture.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getSectionHatchTextureEnable() {
    return instance()->SectionHatchTextureEnable.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultSectionHatchTextureEnable() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setSectionHatchTextureEnable(const bool &v) {
    instance()->handle->SetBool("SectionHatchTextureEnable",v);
    instance()->SectionHatchTextureEnable = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeSectionHatchTextureEnable() {
    instance()->handle->RemoveBool("SectionHatchTextureEnable");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docSectionFillGroup() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Render cross section filling of objects with similar materials together.\n"
"Intersecting objects will act as boolean cut operation");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getSectionFillGroup() {
    return instance()->SectionFillGroup.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultSectionFillGroup() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setSectionFillGroup(const bool &v) {
    instance()->handle->SetBool("SectionFillGroup",v);
    instance()->SectionFillGroup = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeSectionFillGroup() {
    instance()->handle->RemoveBool("SectionFillGroup");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docShowClipPlane() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Show clip plane");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getShowClipPlane() {
    return instance()->ShowClipPlane.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultShowClipPlane() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setShowClipPlane(const bool &v) {
    instance()->handle->SetBool("ShowClipPlane",v);
    instance()->ShowClipPlane = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeShowClipPlane() {
    instance()->handle->RemoveBool("ShowClipPlane");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docClipPlaneSize() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Clip plane visual size");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getClipPlaneSize() {
    return instance()->ClipPlaneSize.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultClipPlaneSize() {
    const static double def = 40.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setClipPlaneSize(const double &v) {
    instance()->handle->SetFloat("ClipPlaneSize",v);
    instance()->ClipPlaneSize = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeClipPlaneSize() {
    instance()->handle->RemoveFloat("ClipPlaneSize");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docClipPlaneColor() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Clip plane color");
}

// Auto generated code (Tools/params_utils.py:define)
std::string ViewParams::getClipPlaneColor() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->ClipPlaneColor;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & ViewParams::defaultClipPlaneColor() {
    const static std::string def = "cyan";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setClipPlaneColor(const std::string &v) {
    instance()->handle->SetASCII("ClipPlaneColor",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->ClipPlaneColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeClipPlaneColor() {
    instance()->handle->RemoveASCII("ClipPlaneColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docClipPlaneLineWidth() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Clip plane line width");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getClipPlaneLineWidth() {
    return instance()->ClipPlaneLineWidth.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultClipPlaneLineWidth() {
    const static double def = 2.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setClipPlaneLineWidth(const double &v) {
    instance()->handle->SetFloat("ClipPlaneLineWidth",v);
    instance()->ClipPlaneLineWidth = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeClipPlaneLineWidth() {
    instance()->handle->RemoveFloat("ClipPlaneLineWidth");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docTransformOnTop() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Show an object on top of the scene while it is moved with the\n"
"transform dragger. Currently has no effect.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getTransformOnTop() {
    return instance()->TransformOnTop.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultTransformOnTop() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setTransformOnTop(const bool &v) {
    instance()->handle->SetBool("TransformOnTop",v);
    instance()->TransformOnTop = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeTransformOnTop() {
    instance()->handle->RemoveBool("TransformOnTop");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docSelectionColorDifference() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Color difference threshold for auto making distinct\n"
"selection highlight color");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getSelectionColorDifference() {
    return instance()->SelectionColorDifference.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultSelectionColorDifference() {
    const static double def = 25.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setSelectionColorDifference(const double &v) {
    instance()->handle->SetFloat("SelectionColorDifference",v);
    instance()->SelectionColorDifference = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeSelectionColorDifference() {
    instance()->handle->RemoveFloat("SelectionColorDifference");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docRenderCacheMergeCount() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Merge draw caches of multiple objects to reduce number of draw\n"
"calls and improve render performance. Set zero to disable. Only\n"
"effective when using experimental render cache.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getRenderCacheMergeCount() {
    return instance()->RenderCacheMergeCount.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultRenderCacheMergeCount() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setRenderCacheMergeCount(const long &v) {
    instance()->handle->SetInt("RenderCacheMergeCount",v);
    instance()->RenderCacheMergeCount = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeRenderCacheMergeCount() {
    instance()->handle->RemoveInt("RenderCacheMergeCount");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docRenderCacheMergeCountMin() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Internal use to limit the render cache merge count");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getRenderCacheMergeCountMin() {
    return instance()->RenderCacheMergeCountMin.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultRenderCacheMergeCountMin() {
    const static long def = 10;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setRenderCacheMergeCountMin(const long &v) {
    instance()->handle->SetInt("RenderCacheMergeCountMin",v);
    instance()->RenderCacheMergeCountMin = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeRenderCacheMergeCountMin() {
    instance()->handle->RemoveInt("RenderCacheMergeCountMin");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docRenderCacheMergeCountMax() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Maximum draw crash merges on any hierarchy. Zero means no limit.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getRenderCacheMergeCountMax() {
    return instance()->RenderCacheMergeCountMax.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultRenderCacheMergeCountMax() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setRenderCacheMergeCountMax(const long &v) {
    instance()->handle->SetInt("RenderCacheMergeCountMax",v);
    instance()->RenderCacheMergeCountMax = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeRenderCacheMergeCountMax() {
    instance()->handle->RemoveInt("RenderCacheMergeCountMax");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docRenderCacheMergeDepthMax() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Maximum hierarchy depth that the cache merge can happen. Less than 0 means no limit.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getRenderCacheMergeDepthMax() {
    return instance()->RenderCacheMergeDepthMax.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultRenderCacheMergeDepthMax() {
    const static long def = -1;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setRenderCacheMergeDepthMax(const long &v) {
    instance()->handle->SetInt("RenderCacheMergeDepthMax",v);
    instance()->RenderCacheMergeDepthMax = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeRenderCacheMergeDepthMax() {
    instance()->handle->RemoveInt("RenderCacheMergeDepthMax");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docRenderCacheMergeDepthMin() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Minimum hierarchy depth that the cache merge can happen.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getRenderCacheMergeDepthMin() {
    return instance()->RenderCacheMergeDepthMin.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultRenderCacheMergeDepthMin() {
    const static long def = 1;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setRenderCacheMergeDepthMin(const long &v) {
    instance()->handle->SetInt("RenderCacheMergeDepthMin",v);
    instance()->RenderCacheMergeDepthMin = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeRenderCacheMergeDepthMin() {
    instance()->handle->RemoveInt("RenderCacheMergeDepthMin");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docRenderCacheKeepMax() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Performance tuning, used only while the 'Render Cache Incremental' setting is 0: the largest drawing cache, counted in pieces of geometry, an object keeps after its container has merged it. Keeping the small ones spares rebuilding them every frame, at a little memory each. 0 keeps none.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getRenderCacheKeepMax() {
    return instance()->RenderCacheKeepMax.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultRenderCacheKeepMax() {
    const static long def = 32;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setRenderCacheKeepMax(const long &v) {
    instance()->handle->SetInt("RenderCacheKeepMax",v);
    instance()->RenderCacheKeepMax = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeRenderCacheKeepMax() {
    instance()->handle->RemoveInt("RenderCacheKeepMax");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docRenderCacheIncremental() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Update a container's render cache from its previous one instead of\n"
"merging all its children again. Faster on large assemblies, at the\n"
"cost of some memory. 0 off, 1 on, 2 does both and logs any difference\n"
"(slow, for checking).");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getRenderCacheIncremental() {
    return instance()->RenderCacheIncremental.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultRenderCacheIncremental() {
    const static long def = 1;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setRenderCacheIncremental(const long &v) {
    instance()->handle->SetInt("RenderCacheIncremental",v);
    instance()->RenderCacheIncremental = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeRenderCacheIncremental() {
    instance()->handle->RemoveInt("RenderCacheIncremental");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docRenderCacheMeshReuse() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Reuse the mesh a render cache was converted to for the render backend\n"
"instead of converting it at every update. 0 off, 1 on, 2 does both and\n"
"logs any difference (slow, for checking).");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getRenderCacheMeshReuse() {
    return instance()->RenderCacheMeshReuse.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultRenderCacheMeshReuse() {
    const static long def = 1;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setRenderCacheMeshReuse(const long &v) {
    instance()->handle->SetInt("RenderCacheMeshReuse",v);
    instance()->RenderCacheMeshReuse = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeRenderCacheMeshReuse() {
    instance()->handle->RemoveInt("RenderCacheMeshReuse");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docLiveImportRedrawInterval() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Minimum interval in milliseconds between 3D view redraws while a\n"
"progressive import is filling the document, and the window after\n"
"any mouse input during which redraws are never held back. Set zero\n"
"to redraw on every change.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getLiveImportRedrawInterval() {
    return instance()->LiveImportRedrawInterval.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultLiveImportRedrawInterval() {
    const static long def = 200;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setLiveImportRedrawInterval(const long &v) {
    instance()->handle->SetInt("LiveImportRedrawInterval",v);
    instance()->LiveImportRedrawInterval = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeLiveImportRedrawInterval() {
    instance()->handle->RemoveInt("LiveImportRedrawInterval");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docLiveImportRedrawBudget() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Percentage of time the 3D view may spend redrawing while a progressive\n"
"import fills the document. The wait between frames is never shorter\n"
"than LiveImportRedrawInterval nor longer than ten times it. 0 uses the\n"
"plain interval.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getLiveImportRedrawBudget() {
    return instance()->LiveImportRedrawBudget.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultLiveImportRedrawBudget() {
    const static long def = 10;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setLiveImportRedrawBudget(const long &v) {
    instance()->handle->SetInt("LiveImportRedrawBudget",v);
    instance()->LiveImportRedrawBudget = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeLiveImportRedrawBudget() {
    instance()->handle->RemoveInt("LiveImportRedrawBudget");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docLiveImportPumpInterval() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Minimum milliseconds between two chances for the window to process\n"
"input and repaint while a live import fills the document. 0 offers one\n"
"at every opportunity.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getLiveImportPumpInterval() {
    return instance()->LiveImportPumpInterval.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultLiveImportPumpInterval() {
    const static long def = 50;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setLiveImportPumpInterval(const long &v) {
    instance()->handle->SetInt("LiveImportPumpInterval",v);
    instance()->LiveImportPumpInterval = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeLiveImportPumpInterval() {
    instance()->handle->RemoveInt("LiveImportPumpInterval");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docRenderHighlightPolygonOffsetFactor() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Slope scaled depth offset that pulls selection and preselection\n"
"highlights toward the viewer, so that the faces under them do not\n"
"hide them. Preselection gets twice the offset.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getRenderHighlightPolygonOffsetFactor() {
    return instance()->RenderHighlightPolygonOffsetFactor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultRenderHighlightPolygonOffsetFactor() {
    const static double def = 1;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setRenderHighlightPolygonOffsetFactor(const double &v) {
    instance()->handle->SetFloat("RenderHighlightPolygonOffsetFactor",v);
    instance()->RenderHighlightPolygonOffsetFactor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeRenderHighlightPolygonOffsetFactor() {
    instance()->handle->RemoveFloat("RenderHighlightPolygonOffsetFactor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docRenderHighlightPolygonOffsetUnits() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Constant depth offset, in depth buffer units, that pulls selection\n"
"and preselection highlights toward the viewer, so that the faces\n"
"under them do not hide them. Preselection gets twice the offset.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getRenderHighlightPolygonOffsetUnits() {
    return instance()->RenderHighlightPolygonOffsetUnits.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultRenderHighlightPolygonOffsetUnits() {
    const static double def = 1;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setRenderHighlightPolygonOffsetUnits(const double &v) {
    instance()->handle->SetFloat("RenderHighlightPolygonOffsetUnits",v);
    instance()->RenderHighlightPolygonOffsetUnits = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeRenderHighlightPolygonOffsetUnits() {
    instance()->handle->RemoveFloat("RenderHighlightPolygonOffsetUnits");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docForceSolidSingleSideLighting() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Force single side lighting on solid. This can help visualizing invalid\n"
"solid shapes with flipped normals.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getForceSolidSingleSideLighting() {
    return instance()->ForceSolidSingleSideLighting.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultForceSolidSingleSideLighting() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setForceSolidSingleSideLighting(const bool &v) {
    instance()->handle->SetBool("ForceSolidSingleSideLighting",v);
    instance()->ForceSolidSingleSideLighting = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeForceSolidSingleSideLighting() {
    instance()->handle->RemoveBool("ForceSolidSingleSideLighting");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docDefaultFontSize() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Point size of the application font. 0 uses the system default.\n"
"Sizes from 1 to 7 are raised to 8.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getDefaultFontSize() {
    return instance()->DefaultFontSize.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultDefaultFontSize() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setDefaultFontSize(const long &v) {
    instance()->handle->SetInt("DefaultFontSize",v);
    instance()->DefaultFontSize = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeDefaultFontSize() {
    instance()->handle->RemoveInt("DefaultFontSize");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docEnableTaskPanelKeyTranslate() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Let the Up and Down arrow keys move the keyboard focus through the\n"
"task panel, the way Shift+Tab and Tab do.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getEnableTaskPanelKeyTranslate() {
    return instance()->EnableTaskPanelKeyTranslate.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultEnableTaskPanelKeyTranslate() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setEnableTaskPanelKeyTranslate(const bool &v) {
    instance()->handle->SetBool("EnableTaskPanelKeyTranslate",v);
    instance()->EnableTaskPanelKeyTranslate = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeEnableTaskPanelKeyTranslate() {
    instance()->handle->RemoveBool("EnableTaskPanelKeyTranslate");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docEscapeEndsEdit() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Let a plain Escape end the edit in progress. In a task panel it cancels the edit; on a TechDraw page it ends the edit and keeps the changes, as End edit does. Off: Escape only cancels what is going on inside the edit and says what ends it, and a task panel that is not an edit still closes on it.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getEscapeEndsEdit() {
    return instance()->EscapeEndsEdit.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultEscapeEndsEdit() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setEscapeEndsEdit(const bool &v) {
    instance()->handle->SetBool("EscapeEndsEdit",v);
    instance()->EscapeEndsEdit = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeEscapeEndsEdit() {
    instance()->handle->RemoveBool("EscapeEndsEdit");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docEnableMenuBarCheckBox() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Show the items of View > Toolbars and View > Panels as check boxes, the way the right-click menu of the main window shows them; the panels then also get their numbered shortcuts. Off by default on macOS.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getEnableMenuBarCheckBox() {
    return instance()->EnableMenuBarCheckBox.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultEnableMenuBarCheckBox() {
    const static bool def = FC_ENABLE_MENUBAR_CHECKBOX;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setEnableMenuBarCheckBox(const bool &v) {
    instance()->handle->SetBool("EnableMenuBarCheckBox",v);
    instance()->EnableMenuBarCheckBox = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeEnableMenuBarCheckBox() {
    instance()->handle->RemoveBool("EnableMenuBarCheckBox");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docEnableBacklight() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Turn on the backlight of the 3D view, a second light that shines on\n"
"the faces turned away from the viewer.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getEnableBacklight() {
    return instance()->EnableBacklight.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultEnableBacklight() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setEnableBacklight(const bool &v) {
    instance()->handle->SetBool("EnableBacklight",v);
    instance()->EnableBacklight = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeEnableBacklight() {
    instance()->handle->RemoveBool("EnableBacklight");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docBacklightColor() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Colour of the backlight, the light that shines on the faces turned\n"
"away from the viewer.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long ViewParams::getBacklightColor() {
    return instance()->BacklightColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & ViewParams::defaultBacklightColor() {
    const static unsigned long def = 0xFFFFFFFF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setBacklightColor(const unsigned long &v) {
    instance()->handle->SetUnsigned("BacklightColor",v);
    instance()->BacklightColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeBacklightColor() {
    instance()->handle->RemoveUnsigned("BacklightColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docBacklightIntensity() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Brightness of the backlight, in percent, 0 to 100. Applies at once to every 3D view that has no backlight setting of its own. Also set by the slider of the Clipping dialog and on the 3D View preference page.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getBacklightIntensity() {
    return instance()->BacklightIntensity.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultBacklightIntensity() {
    const static long def = 100;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setBacklightIntensity(const long &v) {
    instance()->handle->SetInt("BacklightIntensity",v);
    instance()->BacklightIntensity = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeBacklightIntensity() {
    instance()->handle->RemoveInt("BacklightIntensity");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docOverrideSelectability() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Override object selectability to enable selection");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getOverrideSelectability() {
    return instance()->OverrideSelectability.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultOverrideSelectability() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setOverrideSelectability(const bool &v) {
    instance()->handle->SetBool("OverrideSelectability",v);
    instance()->OverrideSelectability = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeOverrideSelectability() {
    instance()->handle->RemoveBool("OverrideSelectability");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docSelectionStackSize() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Maximum selection history record size");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long ViewParams::getSelectionStackSize() {
    return instance()->SelectionStackSize.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & ViewParams::defaultSelectionStackSize() {
    const static unsigned long def = 30;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setSelectionStackSize(const unsigned long &v) {
    instance()->handle->SetUnsigned("SelectionStackSize",v);
    instance()->SelectionStackSize = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeSelectionStackSize() {
    instance()->handle->RemoveUnsigned("SelectionStackSize");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docDefaultDrawStyle() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Default display style of a new document");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getDefaultDrawStyle() {
    return instance()->DefaultDrawStyle.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultDefaultDrawStyle() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setDefaultDrawStyle(const long &v) {
    instance()->handle->SetInt("DefaultDrawStyle",v);
    instance()->DefaultDrawStyle = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeDefaultDrawStyle() {
    instance()->handle->RemoveInt("DefaultDrawStyle");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docToolTipIconSize() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Specifies the size of static icon image in tooltip. GIF animation\n"
"will be shown in its original size. You can disable all images in\n"
"the tooltip by setting this option to zero.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getToolTipIconSize() {
    return instance()->ToolTipIconSize.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultToolTipIconSize() {
    const static long def = 64;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setToolTipIconSize(const long &v) {
    instance()->handle->SetInt("ToolTipIconSize",v);
    instance()->ToolTipIconSize = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeToolTipIconSize() {
    instance()->handle->RemoveInt("ToolTipIconSize");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docToolTipDisable() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Turn off the tool tips of the application. Tips shown as an overlay\n"
"in the 3D view, such as the preselection tip, still appear.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getToolTipDisable() {
    return instance()->ToolTipDisable.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultToolTipDisable() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setToolTipDisable(const bool &v) {
    instance()->handle->SetBool("ToolTipDisable",v);
    instance()->ToolTipDisable = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeToolTipDisable() {
    instance()->handle->RemoveBool("ToolTipDisable");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docAxisXColor() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Colour of the X axis of the transform dragger and of other axis\n"
"markers in the 3D view.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long ViewParams::getAxisXColor() {
    return instance()->AxisXColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & ViewParams::defaultAxisXColor() {
    const static unsigned long def = 0xCC333300;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setAxisXColor(const unsigned long &v) {
    instance()->handle->SetUnsigned("AxisXColor",v);
    instance()->AxisXColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeAxisXColor() {
    instance()->handle->RemoveUnsigned("AxisXColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docAxisYColor() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Colour of the Y axis of the transform dragger and of other axis\n"
"markers in the 3D view.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long ViewParams::getAxisYColor() {
    return instance()->AxisYColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & ViewParams::defaultAxisYColor() {
    const static unsigned long def = 0x33CC3300;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setAxisYColor(const unsigned long &v) {
    instance()->handle->SetUnsigned("AxisYColor",v);
    instance()->AxisYColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeAxisYColor() {
    instance()->handle->RemoveUnsigned("AxisYColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docAxisZColor() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Colour of the Z axis of the transform dragger and of other axis\n"
"markers in the 3D view.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long ViewParams::getAxisZColor() {
    return instance()->AxisZColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & ViewParams::defaultAxisZColor() {
    const static unsigned long def = 0x3333CC00;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setAxisZColor(const unsigned long &v) {
    instance()->handle->SetUnsigned("AxisZColor",v);
    instance()->AxisZColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeAxisZColor() {
    instance()->handle->RemoveUnsigned("AxisZColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docDatumScreenSize() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Draw origins, coordinate systems and datum elements at a constant size on\n"
"screen, the way upstream FreeCAD does. When off, an origin is sized to the\n"
"objects of its body or part.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getDatumScreenSize() {
    return instance()->DatumScreenSize.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultDatumScreenSize() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setDatumScreenSize(const bool &v) {
    instance()->handle->SetBool("DatumScreenSize",v);
    instance()->DatumScreenSize = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeDatumScreenSize() {
    instance()->handle->RemoveBool("DatumScreenSize");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docDatumScale() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Size in percent of origins, coordinate systems and datum elements drawn\n"
"at a constant size on screen.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getDatumScale() {
    return instance()->DatumScale.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultDatumScale() {
    const static double def = 200.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setDatumScale(const double &v) {
    instance()->handle->SetFloat("DatumScale",v);
    instance()->DatumScale = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeDatumScale() {
    instance()->handle->RemoveFloat("DatumScale");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docDatumPlaneSize() {
    return QT_TRANSLATE_NOOP("ViewParams",
"On-screen size of a datum plane, before the datum scale.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getDatumPlaneSize() {
    return instance()->DatumPlaneSize.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultDatumPlaneSize() {
    const static double def = 62.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setDatumPlaneSize(const double &v) {
    instance()->handle->SetFloat("DatumPlaneSize",v);
    instance()->DatumPlaneSize = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeDatumPlaneSize() {
    instance()->handle->RemoveFloat("DatumPlaneSize");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docDatumLineSize() {
    return QT_TRANSLATE_NOOP("ViewParams",
"On-screen length of a datum axis, before the datum scale.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getDatumLineSize() {
    return instance()->DatumLineSize.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultDatumLineSize() {
    const static double def = 70.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setDatumLineSize(const double &v) {
    instance()->handle->SetFloat("DatumLineSize",v);
    instance()->DatumLineSize = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeDatumLineSize() {
    instance()->handle->RemoveFloat("DatumLineSize");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docDatumTemporaryScaleFactor() {
    return QT_TRANSLATE_NOOP("ViewParams",
"How much datum planes grow while a reference is picked from them.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getDatumTemporaryScaleFactor() {
    return instance()->DatumTemporaryScaleFactor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultDatumTemporaryScaleFactor() {
    const static double def = 2.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setDatumTemporaryScaleFactor(const double &v) {
    instance()->handle->SetFloat("DatumTemporaryScaleFactor",v);
    instance()->DatumTemporaryScaleFactor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeDatumTemporaryScaleFactor() {
    instance()->handle->RemoveFloat("DatumTemporaryScaleFactor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docDatumShowThrough() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Draw PartDesign datum points, lines, planes and coordinate systems\n"
"through the solids in front of them -- a line, a plane's outline and a\n"
"coordinate system's axes dashed -- and let them be picked there. The\n"
"axes, planes and point of an origin always are.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getDatumShowThrough() {
    return instance()->DatumShowThrough.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultDatumShowThrough() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setDatumShowThrough(const bool &v) {
    instance()->handle->SetBool("DatumShowThrough",v);
    instance()->DatumShowThrough = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeDatumShowThrough() {
    instance()->handle->RemoveBool("DatumShowThrough");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docEyeDistance() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Offset between the left and the right eye image of a stereo 3D\n"
"view. 0.1 to 1000. Applies at once to all open 3D views.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getEyeDistance() {
    return instance()->EyeDistance.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultEyeDistance() {
    const static double def = 5.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setEyeDistance(const double &v) {
    instance()->handle->SetFloat("EyeDistance",v);
    instance()->EyeDistance = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeEyeDistance() {
    instance()->handle->RemoveFloat("EyeDistance");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docCornerCoordSystem() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Show the small coordinate system in the corner of every 3D view.\n"
"Applies at once.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getCornerCoordSystem() {
    return instance()->CornerCoordSystem.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultCornerCoordSystem() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setCornerCoordSystem(const bool &v) {
    instance()->handle->SetBool("CornerCoordSystem",v);
    instance()->CornerCoordSystem = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeCornerCoordSystem() {
    instance()->handle->RemoveBool("CornerCoordSystem");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docCornerCoordSystemSize() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Size of the coordinate system in the corner of the 3D views, 2 to\n"
"100. Applies at once.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getCornerCoordSystemSize() {
    return instance()->CornerCoordSystemSize.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultCornerCoordSystemSize() {
    const static long def = 10;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setCornerCoordSystemSize(const long &v) {
    instance()->handle->SetInt("CornerCoordSystemSize",v);
    instance()->CornerCoordSystemSize = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeCornerCoordSystemSize() {
    instance()->handle->RemoveInt("CornerCoordSystemSize");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docShowAxisCross() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Show the axis cross at the origin of the 3D views. Applies at once\n"
"to the open views and to new ones.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getShowAxisCross() {
    return instance()->ShowAxisCross.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultShowAxisCross() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setShowAxisCross(const bool &v) {
    instance()->handle->SetBool("ShowAxisCross",v);
    instance()->ShowAxisCross = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeShowAxisCross() {
    instance()->handle->RemoveBool("ShowAxisCross");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docShowFPS() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Show a frames per second counter in the 3D views. Applies at once.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getShowFPS() {
    return instance()->ShowFPS.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultShowFPS() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setShowFPS(const bool &v) {
    instance()->handle->SetBool("ShowFPS",v);
    instance()->ShowFPS = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeShowFPS() {
    instance()->handle->RemoveBool("ShowFPS");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docUseVBO() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Let Coin draw with vertex buffer objects. Applies at once to the\n"
"open 3D views except split views; the driver override that goes\n"
"with it is set at startup only.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getUseVBO() {
    return instance()->UseVBO.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultUseVBO() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setUseVBO(const bool &v) {
    instance()->handle->SetBool("UseVBO",v);
    instance()->UseVBO = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeUseVBO() {
    instance()->handle->RemoveBool("UseVBO");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docOrthographic() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Use an orthographic camera in the 3D views; the opposite of\n"
"Perspective.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getOrthographic() {
    return instance()->Orthographic.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultOrthographic() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setOrthographic(const bool &v) {
    instance()->handle->SetBool("Orthographic",v);
    instance()->Orthographic = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeOrthographic() {
    instance()->handle->RemoveBool("Orthographic");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docPerspective() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Use a perspective camera in the 3D views. Read when a view is\n"
"created; with ApplyCameraTypeToAll on, a change switches the open\n"
"views too.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getPerspective() {
    return instance()->Perspective.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultPerspective() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setPerspective(const bool &v) {
    instance()->handle->SetBool("Perspective",v);
    instance()->Perspective = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removePerspective() {
    instance()->handle->RemoveBool("Perspective");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docApplyCameraTypeToAll() {
    return QT_TRANSLATE_NOOP("ViewParams",
"When the camera type setting changes, switch every open 3D view\n"
"to it as well.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getApplyCameraTypeToAll() {
    return instance()->ApplyCameraTypeToAll.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultApplyCameraTypeToAll() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setApplyCameraTypeToAll(const bool &v) {
    instance()->handle->SetBool("ApplyCameraTypeToAll",v);
    instance()->ApplyCameraTypeToAll = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeApplyCameraTypeToAll() {
    instance()->handle->RemoveBool("ApplyCameraTypeToAll");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docAntiAliasing() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Anti-aliasing of the 3D views: 0 none, 1 line smoothing, 2 MSAA\n"
"2x, 3 MSAA 4x, 4 MSAA 8x. Without multisampling the rim of a\n"
"face that no edge runs along is a staircase. A change is taken\n"
"by the open views at once.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getAntiAliasing() {
    return instance()->AntiAliasing.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultAntiAliasing() {
    const static long def = 3;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setAntiAliasing(const long &v) {
    instance()->handle->SetInt("AntiAliasing",v);
    instance()->AntiAliasing = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeAntiAliasing() {
    instance()->handle->RemoveInt("AntiAliasing");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docTransparentObjectRenderType() {
    return QT_TRANSLATE_NOOP("ViewParams",
"How Coin draws transparent objects: 0 in one pass, 1 with the back\n"
"faces of non-solid objects in a pass of their own. Applies at once\n"
"to the open 3D views except split views.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getTransparentObjectRenderType() {
    return instance()->TransparentObjectRenderType.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultTransparentObjectRenderType() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setTransparentObjectRenderType(const long &v) {
    instance()->handle->SetInt("TransparentObjectRenderType",v);
    instance()->TransparentObjectRenderType = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeTransparentObjectRenderType() {
    instance()->handle->RemoveInt("TransparentObjectRenderType");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docInternalTextureFormat() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Pixel format of the offscreen buffer a 3D view is drawn into:\n"
"Default, GL_RGB, GL_RGBA, GL_RGB8, GL_RGBA8, GL_RGB10,\n"
"GL_RGB10_A2, GL_RGB16, GL_RGBA16, GL_RGB32F or GL_RGBA32F. Read\n"
"each time a buffer is created.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string ViewParams::getInternalTextureFormat() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->InternalTextureFormat;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & ViewParams::defaultInternalTextureFormat() {
    const static std::string def = "Default";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setInternalTextureFormat(const std::string &v) {
    instance()->handle->SetASCII("InternalTextureFormat",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->InternalTextureFormat = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeInternalTextureFormat() {
    instance()->handle->RemoveASCII("InternalTextureFormat");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docGradient() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Fill the background of the 3D views with a linear gradient from\n"
"BackgroundColor2 (top) to BackgroundColor3 (bottom). Wins over\n"
"RadialGradient. Applies at once.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getGradient() {
    return instance()->Gradient.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultGradient() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setGradient(const bool &v) {
    instance()->handle->SetBool("Gradient",v);
    instance()->Gradient = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeGradient() {
    instance()->handle->RemoveBool("Gradient");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docRadialGradient() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Fill the background of the 3D views with a radial gradient; used\n"
"when Gradient is off. With both off the plain BackgroundColor is\n"
"used. Applies at once.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getRadialGradient() {
    return instance()->RadialGradient.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultRadialGradient() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setRadialGradient(const bool &v) {
    instance()->handle->SetBool("RadialGradient",v);
    instance()->RadialGradient = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeRadialGradient() {
    instance()->handle->RemoveBool("RadialGradient");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docSimple() {
    return QT_TRANSLATE_NOOP("ViewParams",
"The 'Simple color' choice of the Colors page. The views use a\n"
"plain background whenever Gradient and RadialGradient are both\n"
"off, whatever this says.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getSimple() {
    return instance()->Simple.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultSimple() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setSimple(const bool &v) {
    instance()->handle->SetBool("Simple",v);
    instance()->Simple = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeSimple() {
    instance()->handle->RemoveBool("Simple");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docBackgroundColor() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Colour of the 3D view background when no gradient is used.\n"
"Applies at once.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long ViewParams::getBackgroundColor() {
    return instance()->BackgroundColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & ViewParams::defaultBackgroundColor() {
    const static unsigned long def = 0xEAE5DCFF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setBackgroundColor(const unsigned long &v) {
    instance()->handle->SetUnsigned("BackgroundColor",v);
    instance()->BackgroundColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeBackgroundColor() {
    instance()->handle->RemoveUnsigned("BackgroundColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docBackgroundColor2() {
    return QT_TRANSLATE_NOOP("ViewParams",
"First colour of the background gradient of the 3D views: the top\n"
"of a linear one, the centre of a radial one. Applies at once.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long ViewParams::getBackgroundColor2() {
    return instance()->BackgroundColor2.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & ViewParams::defaultBackgroundColor2() {
    const static unsigned long def = 0x333365FF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setBackgroundColor2(const unsigned long &v) {
    instance()->handle->SetUnsigned("BackgroundColor2",v);
    instance()->BackgroundColor2 = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeBackgroundColor2() {
    instance()->handle->RemoveUnsigned("BackgroundColor2");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docBackgroundColor3() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Last colour of the background gradient of the 3D views: the\n"
"bottom of a linear one, the rim of a radial one. Applies at once.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long ViewParams::getBackgroundColor3() {
    return instance()->BackgroundColor3.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & ViewParams::defaultBackgroundColor3() {
    const static unsigned long def = 0xABABC1FF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setBackgroundColor3(const unsigned long &v) {
    instance()->handle->SetUnsigned("BackgroundColor3",v);
    instance()->BackgroundColor3 = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeBackgroundColor3() {
    instance()->handle->RemoveUnsigned("BackgroundColor3");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docBackgroundColor4() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Middle colour of the background gradient of the 3D views; used\n"
"only with UseBackgroundColorMid on. Applies at once.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long ViewParams::getBackgroundColor4() {
    return instance()->BackgroundColor4.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & ViewParams::defaultBackgroundColor4() {
    const static unsigned long def = 0x6F6F93FF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setBackgroundColor4(const unsigned long &v) {
    instance()->handle->SetUnsigned("BackgroundColor4",v);
    instance()->BackgroundColor4 = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeBackgroundColor4() {
    instance()->handle->RemoveUnsigned("BackgroundColor4");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docUseBackgroundColorMid() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Give the background gradient of the 3D views a third, middle\n"
"colour (BackgroundColor4). Applies at once.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getUseBackgroundColorMid() {
    return instance()->UseBackgroundColorMid.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultUseBackgroundColorMid() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setUseBackgroundColorMid(const bool &v) {
    instance()->handle->SetBool("UseBackgroundColorMid",v);
    instance()->UseBackgroundColorMid = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeUseBackgroundColorMid() {
    instance()->handle->RemoveBool("UseBackgroundColorMid");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docEnableHeadlight() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Light the 3D views with the headlight, which follows the camera.\n"
"Applies at once to every view with no light setting of its own.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getEnableHeadlight() {
    return instance()->EnableHeadlight.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultEnableHeadlight() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setEnableHeadlight(const bool &v) {
    instance()->handle->SetBool("EnableHeadlight",v);
    instance()->EnableHeadlight = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeEnableHeadlight() {
    instance()->handle->RemoveBool("EnableHeadlight");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docHeadlightColor() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Colour of the headlight of the 3D views. Applies at once.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long ViewParams::getHeadlightColor() {
    return instance()->HeadlightColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & ViewParams::defaultHeadlightColor() {
    const static unsigned long def = 0xFFFFFFFF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setHeadlightColor(const unsigned long &v) {
    instance()->handle->SetUnsigned("HeadlightColor",v);
    instance()->HeadlightColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeHeadlightColor() {
    instance()->handle->RemoveUnsigned("HeadlightColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docHeadlightIntensity() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Intensity of the headlight of the 3D views in percent, 0 to 100.\n"
"Applies at once.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getHeadlightIntensity() {
    return instance()->HeadlightIntensity.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultHeadlightIntensity() {
    const static long def = 100;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setHeadlightIntensity(const long &v) {
    instance()->handle->SetInt("HeadlightIntensity",v);
    instance()->HeadlightIntensity = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeHeadlightIntensity() {
    instance()->handle->RemoveInt("HeadlightIntensity");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docHeadlightDirection() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Direction of the headlight relative to the camera, as (x,y,z).\n"
"Empty keeps the built-in direction. Turned in a 3D view from the\n"
"Display style menu (Direction), and stored here by its Save as\n"
"default. Applies at once.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string ViewParams::getHeadlightDirection() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->HeadlightDirection;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & ViewParams::defaultHeadlightDirection() {
    const static std::string def = "";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setHeadlightDirection(const std::string &v) {
    instance()->handle->SetASCII("HeadlightDirection",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->HeadlightDirection = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeHeadlightDirection() {
    instance()->handle->RemoveASCII("HeadlightDirection");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docBacklightDirection() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Direction of the backlight relative to the camera, as (x,y,z).\n"
"Empty keeps the built-in direction. Applies at once.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string ViewParams::getBacklightDirection() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->BacklightDirection;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & ViewParams::defaultBacklightDirection() {
    const static std::string def = "";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setBacklightDirection(const std::string &v) {
    instance()->handle->SetASCII("BacklightDirection",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->BacklightDirection = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeBacklightDirection() {
    instance()->handle->RemoveASCII("BacklightDirection");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docEnableFillLight() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Light the 3D views with an extra fill light from the side.\n"
"Applies at once.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getEnableFillLight() {
    return instance()->EnableFillLight.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultEnableFillLight() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setEnableFillLight(const bool &v) {
    instance()->handle->SetBool("EnableFillLight",v);
    instance()->EnableFillLight = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeEnableFillLight() {
    instance()->handle->RemoveBool("EnableFillLight");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docFillLightColor() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Colour of the fill light of the 3D views. Applies at once.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long ViewParams::getFillLightColor() {
    return instance()->FillLightColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & ViewParams::defaultFillLightColor() {
    const static unsigned long def = 0xE6FAFFFF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setFillLightColor(const unsigned long &v) {
    instance()->handle->SetUnsigned("FillLightColor",v);
    instance()->FillLightColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeFillLightColor() {
    instance()->handle->RemoveUnsigned("FillLightColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docFillLightIntensity() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Intensity of the fill light of the 3D views in percent, 0 to 100.\n"
"Applies at once.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getFillLightIntensity() {
    return instance()->FillLightIntensity.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultFillLightIntensity() {
    const static long def = 60;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setFillLightIntensity(const long &v) {
    instance()->handle->SetInt("FillLightIntensity",v);
    instance()->FillLightIntensity = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeFillLightIntensity() {
    instance()->handle->RemoveInt("FillLightIntensity");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docFillLightDirection() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Direction of the fill light relative to the camera, as (x,y,z).\n"
"Empty keeps the built-in direction. Applies at once.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string ViewParams::getFillLightDirection() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->FillLightDirection;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & ViewParams::defaultFillLightDirection() {
    const static std::string def = "";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setFillLightDirection(const std::string &v) {
    instance()->handle->SetASCII("FillLightDirection",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->FillLightDirection = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeFillLightDirection() {
    instance()->handle->RemoveASCII("FillLightDirection");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docAmbientLightColor() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Colour of the ambient light of the 3D views. Applies at once.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long ViewParams::getAmbientLightColor() {
    return instance()->AmbientLightColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & ViewParams::defaultAmbientLightColor() {
    const static unsigned long def = 0xFFFFFFFF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setAmbientLightColor(const unsigned long &v) {
    instance()->handle->SetUnsigned("AmbientLightColor",v);
    instance()->AmbientLightColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeAmbientLightColor() {
    instance()->handle->RemoveUnsigned("AmbientLightColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docAmbientLightIntensity() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Intensity of the ambient light of the 3D views in percent, 0 to\n"
"100. Applies at once.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getAmbientLightIntensity() {
    return instance()->AmbientLightIntensity.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultAmbientLightIntensity() {
    const static long def = 20;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setAmbientLightIntensity(const long &v) {
    instance()->handle->SetInt("AmbientLightIntensity",v);
    instance()->AmbientLightIntensity = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeAmbientLightIntensity() {
    instance()->handle->RemoveInt("AmbientLightIntensity");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docNavigationStyle() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Mouse navigation style of the 3D views, as picked in the preferences or from the navigation indicator: CAD, Blender, Gesture, OpenInventor and the others listed there. Applies at once to all open 3D views; TechDraw pages follow it as well.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string ViewParams::getNavigationStyle() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->NavigationStyle;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & ViewParams::defaultNavigationStyle() {
    const static std::string def = "Gui::CADNavigationStyle";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setNavigationStyle(const std::string &v) {
    instance()->handle->SetASCII("NavigationStyle",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->NavigationStyle = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeNavigationStyle() {
    instance()->handle->RemoveASCII("NavigationStyle");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docSameStyleForAllViews() {
    return QT_TRANSLATE_NOOP("ViewParams",
"A navigation style picked from a 3D view's context menu becomes\n"
"the NavigationStyle setting, so that every view follows. When off\n"
"it changes that view only.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getSameStyleForAllViews() {
    return instance()->SameStyleForAllViews.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultSameStyleForAllViews() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setSameStyleForAllViews(const bool &v) {
    instance()->handle->SetBool("SameStyleForAllViews",v);
    instance()->SameStyleForAllViews = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeSameStyleForAllViews() {
    instance()->handle->RemoveBool("SameStyleForAllViews");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docOrbitStyle() {
    return QT_TRANSLATE_NOOP("ViewParams",
"How dragging rotates the 3D view: 0 turntable, 1 trackball, 2 free\n"
"turntable. Applies at once.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getOrbitStyle() {
    return instance()->OrbitStyle.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultOrbitStyle() {
    const static long def = 1;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setOrbitStyle(const long &v) {
    instance()->handle->SetInt("OrbitStyle",v);
    instance()->OrbitStyle = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeOrbitStyle() {
    instance()->handle->RemoveInt("OrbitStyle");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docRotationMode() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Centre of rotation in the 3D views: 0 the window centre, 1 the\n"
"point under the cursor, 2 the centre of the objects. Applies at\n"
"once.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getRotationMode() {
    return instance()->RotationMode.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultRotationMode() {
    const static long def = 1;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setRotationMode(const long &v) {
    instance()->handle->SetInt("RotationMode",v);
    instance()->RotationMode = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeRotationMode() {
    instance()->handle->RemoveInt("RotationMode");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docSensitivity() {
    return QT_TRANSLATE_NOOP("ViewParams",
"A value above 1 multiplies the angle of a mouse rotation of the 3D\n"
"view. Applies at once.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getSensitivity() {
    return instance()->Sensitivity.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultSensitivity() {
    const static double def = 2.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setSensitivity(const double &v) {
    instance()->handle->SetFloat("Sensitivity",v);
    instance()->Sensitivity = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeSensitivity() {
    instance()->handle->RemoveFloat("Sensitivity");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docResetCursorPosition() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Move the mouse cursor to the rotation centre when a rotation of\n"
"the 3D view starts. Applies at once.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getResetCursorPosition() {
    return instance()->ResetCursorPosition.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultResetCursorPosition() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setResetCursorPosition(const bool &v) {
    instance()->handle->SetBool("ResetCursorPosition",v);
    instance()->ResetCursorPosition = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeResetCursorPosition() {
    instance()->handle->RemoveBool("ResetCursorPosition");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docInvertZoom() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Invert the direction of zooming with the mouse wheel. The 3D\n"
"views and TechDraw pages follow at once; the dependency graph\n"
"reads it when it is opened.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getInvertZoom() {
    return instance()->InvertZoom.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultInvertZoom() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setInvertZoom(const bool &v) {
    instance()->handle->SetBool("InvertZoom",v);
    instance()->InvertZoom = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeInvertZoom() {
    instance()->handle->RemoveBool("InvertZoom");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docZoomAtCursor() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Zoom towards the point under the mouse cursor instead of the\n"
"centre of the view. Applies at once.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getZoomAtCursor() {
    return instance()->ZoomAtCursor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultZoomAtCursor() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setZoomAtCursor(const bool &v) {
    instance()->handle->SetBool("ZoomAtCursor",v);
    instance()->ZoomAtCursor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeZoomAtCursor() {
    instance()->handle->RemoveBool("ZoomAtCursor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docZoomStep() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Zoom factor of one step of the mouse wheel, 0.01 to 1. Applies at\n"
"once to the 3D views and TechDraw pages.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getZoomStep() {
    return instance()->ZoomStep.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultZoomStep() {
    const static double def = 0.2;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setZoomStep(const double &v) {
    instance()->handle->SetFloat("ZoomStep",v);
    instance()->ZoomStep = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeZoomStep() {
    instance()->handle->RemoveFloat("ZoomStep");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docUseNavigationAnimations() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Animate camera moves such as switching to a standard view.\n"
"Applies at once.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getUseNavigationAnimations() {
    return instance()->UseNavigationAnimations.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultUseNavigationAnimations() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setUseNavigationAnimations(const bool &v) {
    instance()->handle->SetBool("UseNavigationAnimations",v);
    instance()->UseNavigationAnimations = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeUseNavigationAnimations() {
    instance()->handle->RemoveBool("UseNavigationAnimations");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docUseSpinningAnimations() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Let the model keep spinning when the mouse button is released\n"
"during a rotation. Applies at once.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getUseSpinningAnimations() {
    return instance()->UseSpinningAnimations.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultUseSpinningAnimations() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setUseSpinningAnimations(const bool &v) {
    instance()->handle->SetBool("UseSpinningAnimations",v);
    instance()->UseSpinningAnimations = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeUseSpinningAnimations() {
    instance()->handle->RemoveBool("UseSpinningAnimations");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docAnimationDuration() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Duration of an animated camera move in milliseconds, 100 to\n"
"10000. Read each time an animation starts.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getAnimationDuration() {
    return instance()->AnimationDuration.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultAnimationDuration() {
    const static long def = 250;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setAnimationDuration(const long &v) {
    instance()->handle->SetInt("AnimationDuration",v);
    instance()->AnimationDuration = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeAnimationDuration() {
    instance()->handle->RemoveInt("AnimationDuration");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docstopAnimatingIfDeactivated() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Milliseconds after which a spinning 3D view stops once it is\n"
"hidden or minimized. A negative value never stops it.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getstopAnimatingIfDeactivated() {
    return instance()->stopAnimatingIfDeactivated.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultstopAnimatingIfDeactivated() {
    const static long def = 3000;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setstopAnimatingIfDeactivated(const long &v) {
    instance()->handle->SetInt("stopAnimatingIfDeactivated",v);
    instance()->stopAnimatingIfDeactivated = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removestopAnimatingIfDeactivated() {
    instance()->handle->RemoveInt("stopAnimatingIfDeactivated");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docShowRotationCenter() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Show a marker at the centre of rotation while a 3D view is\n"
"rotated. Read at each rotation.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getShowRotationCenter() {
    return instance()->ShowRotationCenter.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultShowRotationCenter() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setShowRotationCenter(const bool &v) {
    instance()->handle->SetBool("ShowRotationCenter",v);
    instance()->ShowRotationCenter = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeShowRotationCenter() {
    instance()->handle->RemoveBool("ShowRotationCenter");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docRotationCenterSize() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Size of the rotation centre marker, 1 to 100. Read when the marker\n"
"is next created.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getRotationCenterSize() {
    return instance()->RotationCenterSize.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultRotationCenterSize() {
    const static double def = 5.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setRotationCenterSize(const double &v) {
    instance()->handle->SetFloat("RotationCenterSize",v);
    instance()->RotationCenterSize = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeRotationCenterSize() {
    instance()->handle->RemoveFloat("RotationCenterSize");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docRotationCenterColor() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Colour and opacity of the rotation centre marker: red and mostly\n"
"see-through unless set. Read when the marker is next created.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long ViewParams::getRotationCenterColor() {
    return instance()->RotationCenterColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & ViewParams::defaultRotationCenterColor() {
    const static unsigned long def = 0xFF000033;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setRotationCenterColor(const unsigned long &v) {
    instance()->handle->SetUnsigned("RotationCenterColor",v);
    instance()->RotationCenterColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeRotationCenterColor() {
    instance()->handle->RemoveUnsigned("RotationCenterColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docViewDirectionStep() {
    return QT_TRANSLATE_NOOP("ViewParams",
"How far one press of an arrow in the View Direction panel turns the 3D view, in degrees. The panel keeps what was set there last.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getViewDirectionStep() {
    return instance()->ViewDirectionStep.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultViewDirectionStep() {
    const static double def = 7.5;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setViewDirectionStep(const double &v) {
    instance()->handle->SetFloat("ViewDirectionStep",v);
    instance()->ViewDirectionStep = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeViewDirectionStep() {
    instance()->handle->RemoveFloat("ViewDirectionStep");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docViewDirectionCenter() {
    return QT_TRANSLATE_NOOP("ViewParams",
"What the View Direction panel turns the 3D view about: 0 the middle of the 3D view, 1 the middle of the part, 2 the selected. The panel keeps what was chosen there last.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getViewDirectionCenter() {
    return instance()->ViewDirectionCenter.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultViewDirectionCenter() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setViewDirectionCenter(const long &v) {
    instance()->handle->SetInt("ViewDirectionCenter",v);
    instance()->ViewDirectionCenter = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeViewDirectionCenter() {
    instance()->handle->RemoveInt("ViewDirectionCenter");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docNewDocumentCameraOrientation() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Camera orientation of a new document: Isometric, Dimetric,\n"
"Trimetric, Top, Front, Left, Right, Rear, Bottom, or Custom. Once\n"
"set, the Home view takes it too; until then Home is Top. Read at\n"
"each use.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string ViewParams::getNewDocumentCameraOrientation() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->NewDocumentCameraOrientation;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & ViewParams::defaultNewDocumentCameraOrientation() {
    const static std::string def = "Trimetric";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setNewDocumentCameraOrientation(const std::string &v) {
    instance()->handle->SetASCII("NewDocumentCameraOrientation",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->NewDocumentCameraOrientation = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeNewDocumentCameraOrientation() {
    instance()->handle->RemoveASCII("NewDocumentCameraOrientation");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docAutoFitToView() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Fit the 3D view to the model after a file is opened or imported.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getAutoFitToView() {
    return instance()->AutoFitToView.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultAutoFitToView() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setAutoFitToView(const bool &v) {
    instance()->handle->SetBool("AutoFitToView",v);
    instance()->AutoFitToView = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeAutoFitToView() {
    instance()->handle->RemoveBool("AutoFitToView");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docShowNaviCube() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Show the navigation cube in the 3D views. Applies at once.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getShowNaviCube() {
    return instance()->ShowNaviCube.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultShowNaviCube() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setShowNaviCube(const bool &v) {
    instance()->handle->SetBool("ShowNaviCube",v);
    instance()->ShowNaviCube = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeShowNaviCube() {
    instance()->handle->RemoveBool("ShowNaviCube");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docDisableTouchTilt() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Gesture navigation: ignore the rotation part of a two-finger\n"
"gesture on a touchscreen. Read at the start of each gesture.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getDisableTouchTilt() {
    return instance()->DisableTouchTilt.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultDisableTouchTilt() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setDisableTouchTilt(const bool &v) {
    instance()->handle->SetBool("DisableTouchTilt",v);
    instance()->DisableTouchTilt = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeDisableTouchTilt() {
    instance()->handle->RemoveBool("DisableTouchTilt");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docNavigationDebug() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Gesture navigation: write its state changes to the log. Read when\n"
"the Gesture style is created.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getNavigationDebug() {
    return instance()->NavigationDebug.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultNavigationDebug() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setNavigationDebug(const bool &v) {
    instance()->handle->SetBool("NavigationDebug",v);
    instance()->NavigationDebug = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeNavigationDebug() {
    instance()->handle->RemoveBool("NavigationDebug");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docGestureRollFwdCommand() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Gesture navigation: command run by the forward roll gesture.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string ViewParams::getGestureRollFwdCommand() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->GestureRollFwdCommand;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & ViewParams::defaultGestureRollFwdCommand() {
    const static std::string def = "Std_SelForward";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setGestureRollFwdCommand(const std::string &v) {
    instance()->handle->SetASCII("GestureRollFwdCommand",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->GestureRollFwdCommand = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeGestureRollFwdCommand() {
    instance()->handle->RemoveASCII("GestureRollFwdCommand");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docGestureRollBackCommand() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Gesture navigation: command run by the backward roll gesture.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string ViewParams::getGestureRollBackCommand() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->GestureRollBackCommand;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & ViewParams::defaultGestureRollBackCommand() {
    const static std::string def = "Std_SelBack";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setGestureRollBackCommand(const std::string &v) {
    instance()->handle->SetASCII("GestureRollBackCommand",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->GestureRollBackCommand = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeGestureRollBackCommand() {
    instance()->handle->RemoveASCII("GestureRollBackCommand");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docSaveWBbyTab() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Remember the active workbench separately for each view tab and\n"
"switch back to it when the tab is activated.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getSaveWBbyTab() {
    return instance()->SaveWBbyTab.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultSaveWBbyTab() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setSaveWBbyTab(const bool &v) {
    instance()->handle->SetBool("SaveWBbyTab",v);
    instance()->SaveWBbyTab = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeSaveWBbyTab() {
    instance()->handle->RemoveBool("SaveWBbyTab");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docCbLabelColor() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Colour of the value labels of a colour bar in the 3D view. Read\n"
"when the labels are next rebuilt.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long ViewParams::getCbLabelColor() {
    return instance()->CbLabelColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & ViewParams::defaultCbLabelColor() {
    const static unsigned long def = 0xFFFFFFFF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setCbLabelColor(const unsigned long &v) {
    instance()->handle->SetUnsigned("CbLabelColor",v);
    instance()->CbLabelColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeCbLabelColor() {
    instance()->handle->RemoveUnsigned("CbLabelColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docCbLabelTextSize() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Text size of the value labels of a colour bar in the 3D view, 4 to\n"
"36. Read when the labels are next rebuilt.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getCbLabelTextSize() {
    return instance()->CbLabelTextSize.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultCbLabelTextSize() {
    const static long def = 13;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setCbLabelTextSize(const long &v) {
    instance()->handle->SetInt("CbLabelTextSize",v);
    instance()->CbLabelTextSize = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeCbLabelTextSize() {
    instance()->handle->RemoveInt("CbLabelTextSize");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docBoundingBoxFontSize() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Font size of the dimension labels on an object's bounding box, 2\n"
"to 64. Read when a bounding box is first shown for an object.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getBoundingBoxFontSize() {
    return instance()->BoundingBoxFontSize.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultBoundingBoxFontSize() {
    const static double def = 10.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setBoundingBoxFontSize(const double &v) {
    instance()->handle->SetFloat("BoundingBoxFontSize",v);
    instance()->BoundingBoxFontSize = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeBoundingBoxFontSize() {
    instance()->handle->RemoveFloat("BoundingBoxFontSize");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docDatumPointSize() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Radius of the sphere drawn for a datum point.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getDatumPointSize() {
    return instance()->DatumPointSize.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultDatumPointSize() {
    const static double def = 2.5;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setDatumPointSize(const double &v) {
    instance()->handle->SetFloat("DatumPointSize",v);
    instance()->DatumPointSize = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeDatumPointSize() {
    instance()->handle->RemoveFloat("DatumPointSize");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docLocalCoordinateSystemSize() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Scale factor of datum objects -- origin axes, planes, points --\n"
"when they are drawn at a fixed size on screen.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getLocalCoordinateSystemSize() {
    return instance()->LocalCoordinateSystemSize.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultLocalCoordinateSystemSize() {
    const static double def = 1.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setLocalCoordinateSystemSize(const double &v) {
    instance()->handle->SetFloat("LocalCoordinateSystemSize",v);
    instance()->LocalCoordinateSystemSize = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeLocalCoordinateSystemSize() {
    instance()->handle->RemoveFloat("LocalCoordinateSystemSize");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docDefaultShapeShininess() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Shininess of the appearance given to new objects, in percent.\n"
"Read each time a default appearance is made.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getDefaultShapeShininess() {
    return instance()->DefaultShapeShininess.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultDefaultShapeShininess() {
    const static long def = 37;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setDefaultShapeShininess(const long &v) {
    instance()->handle->SetInt("DefaultShapeShininess",v);
    instance()->DefaultShapeShininess = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeDefaultShapeShininess() {
    instance()->handle->RemoveInt("DefaultShapeShininess");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docDimensionsVisible() {
    return QT_TRANSLATE_NOOP("ViewParams",
"The measurements made with the measure tools are shown in the 3D\n"
"views. Stored by the command that toggles them; the views follow\n"
"at once.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getDimensionsVisible() {
    return instance()->DimensionsVisible.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultDimensionsVisible() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setDimensionsVisible(const bool &v) {
    instance()->handle->SetBool("DimensionsVisible",v);
    instance()->DimensionsVisible = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeDimensionsVisible() {
    instance()->handle->RemoveBool("DimensionsVisible");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docDimensions3dVisible() {
    return QT_TRANSLATE_NOOP("ViewParams",
"The direct, 3D, lines of the measurements are shown. Stored by\n"
"the command that toggles them; the views follow at once.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getDimensions3dVisible() {
    return instance()->Dimensions3dVisible.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultDimensions3dVisible() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setDimensions3dVisible(const bool &v) {
    instance()->handle->SetBool("Dimensions3dVisible",v);
    instance()->Dimensions3dVisible = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeDimensions3dVisible() {
    instance()->handle->RemoveBool("Dimensions3dVisible");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docDimensionsDeltaVisible() {
    return QT_TRANSLATE_NOOP("ViewParams",
"The lines of the measurements along the three axes are shown.\n"
"Stored by the command that toggles them; the views follow at\n"
"once.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ViewParams::getDimensionsDeltaVisible() {
    return instance()->DimensionsDeltaVisible.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ViewParams::defaultDimensionsDeltaVisible() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setDimensionsDeltaVisible(const bool &v) {
    instance()->handle->SetBool("DimensionsDeltaVisible",v);
    instance()->DimensionsDeltaVisible = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeDimensionsDeltaVisible() {
    instance()->handle->RemoveBool("DimensionsDeltaVisible");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docSavePicture() {
    return QT_TRANSLATE_NOOP("ViewParams",
"How the Save picture dialog last made its picture:\n"
"FramebufferObject, CoinOffscreenRenderer, GrabFramebuffer, or\n"
"empty for the dialog's own way. Stored when a method is chosen in\n"
"the dialog's options, and used for every picture saved.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string ViewParams::getSavePicture() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->SavePicture;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & ViewParams::defaultSavePicture() {
    const static std::string def = "";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setSavePicture(const std::string &v) {
    instance()->handle->SetASCII("SavePicture",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->SavePicture = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeSavePicture() {
    instance()->handle->RemoveASCII("SavePicture");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docHeadlightRotationX() {
    return QT_TRANSLATE_NOOP("ViewParams",
"First component of the rotation the dragger of the Light\n"
"sources page was left with. The view itself uses the headlight\n"
"direction, which the page stores with it.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getHeadlightRotationX() {
    return instance()->HeadlightRotationX.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultHeadlightRotationX() {
    const static double def = 0.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setHeadlightRotationX(const double &v) {
    instance()->handle->SetFloat("HeadlightRotationX",v);
    instance()->HeadlightRotationX = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeHeadlightRotationX() {
    instance()->handle->RemoveFloat("HeadlightRotationX");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docHeadlightRotationY() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Second component of the rotation of the dragger of the Light\n"
"sources page.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getHeadlightRotationY() {
    return instance()->HeadlightRotationY.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultHeadlightRotationY() {
    const static double def = 0.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setHeadlightRotationY(const double &v) {
    instance()->handle->SetFloat("HeadlightRotationY",v);
    instance()->HeadlightRotationY = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeHeadlightRotationY() {
    instance()->handle->RemoveFloat("HeadlightRotationY");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docHeadlightRotationZ() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Third component of the rotation of the dragger of the Light\n"
"sources page.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getHeadlightRotationZ() {
    return instance()->HeadlightRotationZ.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultHeadlightRotationZ() {
    const static double def = 0.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setHeadlightRotationZ(const double &v) {
    instance()->handle->SetFloat("HeadlightRotationZ",v);
    instance()->HeadlightRotationZ = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeHeadlightRotationZ() {
    instance()->handle->RemoveFloat("HeadlightRotationZ");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docHeadlightRotationW() {
    return QT_TRANSLATE_NOOP("ViewParams",
"Fourth component of the rotation of the dragger of the Light\n"
"sources page.");
}

// Auto generated code (Tools/params_utils.py:define)
double ViewParams::getHeadlightRotationW() {
    return instance()->HeadlightRotationW.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & ViewParams::defaultHeadlightRotationW() {
    const static double def = 1.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setHeadlightRotationW(const double &v) {
    instance()->handle->SetFloat("HeadlightRotationW",v);
    instance()->HeadlightRotationW = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeHeadlightRotationW() {
    instance()->handle->RemoveFloat("HeadlightRotationW");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ViewParams::docTestDrainHoldMS() {
    return QT_TRANSLATE_NOOP("ViewParams",
"For testing: an opened document's objects show in the 3D view this many milliseconds late. Leave it at 0. Until then the document counts as still loading and Refresh stays greyed out. 0 or less, no delay; at most 30000.");
}

// Auto generated code (Tools/params_utils.py:define)
long ViewParams::getTestDrainHoldMS() {
    return instance()->TestDrainHoldMS.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ViewParams::defaultTestDrainHoldMS() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::setTestDrainHoldMS(const long &v) {
    instance()->handle->SetInt("TestDrainHoldMS",v);
    instance()->TestDrainHoldMS = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ViewParams::removeTestDrainHoldMS() {
    instance()->handle->RemoveInt("TestDrainHoldMS");
}

// Auto generated code (Gui/ViewParams.py:define)
const std::vector<QString> ViewParams::AnimationCurveTypes = {
    QStringLiteral("Linear"),
    QStringLiteral("InQuad"),
    QStringLiteral("OutQuad"),
    QStringLiteral("InOutQuad"),
    QStringLiteral("OutInQuad"),
    QStringLiteral("InCubic"),
    QStringLiteral("OutCubic"),
    QStringLiteral("InOutCubic"),
    QStringLiteral("OutInCubic"),
    QStringLiteral("InQuart"),
    QStringLiteral("OutQuart"),
    QStringLiteral("InOutQuart"),
    QStringLiteral("OutInQuart"),
    QStringLiteral("InQuint"),
    QStringLiteral("OutQuint"),
    QStringLiteral("InOutQuint"),
    QStringLiteral("OutInQuint"),
    QStringLiteral("InSine"),
    QStringLiteral("OutSine"),
    QStringLiteral("InOutSine"),
    QStringLiteral("OutInSine"),
    QStringLiteral("InExpo"),
    QStringLiteral("OutExpo"),
    QStringLiteral("InOutExpo"),
    QStringLiteral("OutInExpo"),
    QStringLiteral("InCirc"),
    QStringLiteral("OutCirc"),
    QStringLiteral("InOutCirc"),
    QStringLiteral("OutInCirc"),
    QStringLiteral("InElastic"),
    QStringLiteral("OutElastic"),
    QStringLiteral("InOutElastic"),
    QStringLiteral("OutInElastic"),
    QStringLiteral("InBack"),
    QStringLiteral("OutBack"),
    QStringLiteral("InOutBack"),
    QStringLiteral("OutInBack"),
    QStringLiteral("InBounce"),
    QStringLiteral("OutBounce"),
    QStringLiteral("InOutBounce"),
    QStringLiteral("OutInBounce"),
};

// Auto generated code (Gui/ViewParams.py:define)
static const char *DrawStyleNames[] = {
    QT_TRANSLATE_NOOP("DrawStyle", "As Is"),
    QT_TRANSLATE_NOOP("DrawStyle", "Points"),
    QT_TRANSLATE_NOOP("DrawStyle", "Wireframe"),
    QT_TRANSLATE_NOOP("DrawStyle", "Hidden Line"),
    QT_TRANSLATE_NOOP("DrawStyle", "No Shading"),
    QT_TRANSLATE_NOOP("DrawStyle", "Shaded"),
    QT_TRANSLATE_NOOP("DrawStyle", "Flat Lines"),
    QT_TRANSLATE_NOOP("DrawStyle", "Tessellation"),
    nullptr,
};

// Auto generated code (Gui/ViewParams.py:define)
static const char *DrawStyleDocs[] = {
    QT_TRANSLATE_NOOP("DrawStyle", "Display style, normal display mode"),
    QT_TRANSLATE_NOOP("DrawStyle", "Display style, show points only"),
    QT_TRANSLATE_NOOP("DrawStyle", "Display style, show wire frame only"),
    QT_TRANSLATE_NOOP("DrawStyle", "Display style, show hidden line by display object as transparent"),
    QT_TRANSLATE_NOOP("DrawStyle", "Display style, shading forced off"),
    QT_TRANSLATE_NOOP("DrawStyle", "Display style, shading force on"),
    QT_TRANSLATE_NOOP("DrawStyle", "Display style, show both wire frame and face with shading"),
    QT_TRANSLATE_NOOP("DrawStyle", "Display style, show tessellation wire frame"),
};

namespace Gui {
// Auto generated code (Gui/ViewParams.py:define)
const char **drawStyleNames()
{
    return DrawStyleNames;
}

// Auto generated code (Gui/ViewParams.py:define)
const char *drawStyleNameFromIndex(int i)
{
    if (i < 0 || i>= 8)
        return nullptr;
    return DrawStyleNames[i];
}

// Auto generated code (Gui/ViewParams.py:define)
int drawStyleIndexFromName(const char *name)
{
    if (!name)
        return -1;
    for (int i=0; i< 8; ++i) {
        if (strcmp(name, DrawStyleNames[i]) == 0)
            return i;
    }
    return -1;
}

// Auto generated code (Gui/ViewParams.py:define)
const char *drawStyleDocumentation(int i)
{
    if (i < 0 || i>= 8)
        return "";
    return DrawStyleDocs[i];
}

} // namespace Gui
//[[[end]]]

void ViewParams::onTaskPanelInViewChanged() {
    // For the panels opened from now on, in a view that holds no place of
    // its own (docs/TaskPanelPerView.md sec 15.3). The ones that are open
    // stay: "Apply to live views" on the preference page moves them
    // (TaskPlacement::applyToAll, docs/HandsOnQueue.md entry 70).
    Control().signalHostChanged();
}

void ViewParams::onShowSelectionOnTopChanged() {
    Selection().clearCompleteSelection();
    if(getMapChildrenPlacement())
        setMapChildrenPlacement(false);
}

void ViewParams::onMapChildrenPlacementChanged() {
    ViewProvider::clearBoundingBoxCache();
    if(!getShowSelectionOnTop())
        setShowSelectionOnTop(true);
}

void ViewParams::onTextCursorWidthChanged() {
    LineEditStyle::setupChildren(getMainWindow());
}

void ViewParams::onSectionHatchTextureChanged() {
    for (auto doc : App::GetApplication().getDocuments()) {
        Gui::Document* gdoc = Gui::Application::Instance->getDocument(doc);
        if (gdoc) {
            for (auto v : gdoc->getMDIViewsOfType(View3DInventor::getClassTypeId())) {
                auto view = static_cast<View3DInventor*>(v)->getViewer();
                view->updateHatchTexture();
            }
        }
    }
}

void ViewParams::onRenderCacheChanged() {
    onSectionHatchTextureChanged();
}

void ViewParams::onUnifiedCanvasChanged() {
    // Applied live, both ways: a container either builds its canvas and
    // takes its 3D cells over, or hands every cell back its own widget
    // composition (docs/SplitViews.md sec 13).
    if (auto mw = getMainWindow()) {
        for (auto area : mw->findChildren<ViewArea*>())
            area->syncCanvas();
    }
}

bool ViewParams::isUsingRenderer()
{
    // the mode the program draws by: 3 with the render engine whatever
    // the setting holds, the setting under the render type "Legacy"
    return RenderParams::renderCache() == 3;
}

void ViewParams::useRenderer(bool enable)
{
    // Only under "Legacy" is there anything to switch: with the render
    // engine the render cache is in use, and stays so.
    if (isUsingRenderer()) {
        if (!enable && !RenderParams::usesEngine())
            setRenderCache(0);
    } else if (enable)
        setRenderCache(3);
}

int ViewParams::appDefaultFontSize() {
    static int defaultSize;
    if (!defaultSize) {
        QFont font;
        defaultSize = font.pointSize();
    }
    return defaultSize;
}

void ViewParams::onDefaultFontSizeChanged() {
    int defaultSize = appDefaultFontSize();
    int fontSize = getDefaultFontSize();
    if (fontSize <= 0)
        fontSize = defaultSize;
    else if (fontSize < 8)
        fontSize = 8;
    QFont font = QApplication::font();
    if (font.pointSize() != fontSize) {
        font.setPointSize(fontSize);
        QApplication::setFont(font);
        QEvent e(QEvent::ApplicationFontChange);
        // One may take others with it as it is told
        const QWidgetList all = QApplication::allWidgets();
        const QList<QPointer<QWidget>> widgets(all.begin(), all.end());
        for (const auto& w : widgets) {
            if (w)
                QApplication::sendEvent(w, &e);
        }
    }

    if (TreeParams::getFontSize() <= 0)
        TreeParams::onFontSizeChanged();
}

void ViewParams::onEnableTaskPanelKeyTranslateChanged() {
    QSint::TaskHeader::enableKeyTranslate(getEnableTaskPanelKeyTranslate());
}

void ViewParams::init() {
    onDefaultFontSizeChanged();
}

bool ViewParams::highlightPick()
{
    return Selection().needPickedList() || getAutoTransparentPick();
}

bool ViewParams::hiddenLineSelectionOnTop()
{
    return getHiddenLineSelectionOnTop() || highlightPick();
}

void ViewParams::refreshRenderCache() {
    for (auto doc : App::GetApplication().getDocuments()) {
        if (auto gdoc = Gui::Application::Instance->getDocument(doc)) {
            gdoc->foreachView<View3DInventor>([](View3DInventor *view){
                view->getViewer()->refreshRenderCache();
            });
        }
    }
}

void ViewParams::onForceSolidSingleSideLightingChanged()
{
    refreshRenderCache();
}

void ViewParams::onViewParamChanged(const char *sReason)
{
    Dialog::DlgSettingsDrawStyles::onParamChanged(sReason);
}

void ViewParams::migrate()
{
    // BacklightIntensity was read out of two different typed slots of the
    // same group under the same name -- a group is a set of typed maps, and
    // an Int and a Float of one name are two separate values. This class
    // took the Float as a fraction; the Clipping dialog's slider, the 3D
    // view preference page and the viewer all took the Int as a per cent.
    // Only the Int ever lit anything, which is why this class's accessor
    // (and the slider default it seeds) returned a value nothing wrote.
    //
    // The Float is dropped, carried over as a per cent first if a config
    // has one and no Int -- scripting is the only thing that could have
    // written it. Removing it is what keeps the migration from repeating.
    auto hGrp = App::GetApplication().GetParameterGroupByPath(
            "User parameter:BaseApp/Preferences/View");
    for (const auto &v : hGrp->GetFloatMap("BacklightIntensity")) {
        if (v.first != "BacklightIntensity")
            continue;
        bool hasInt = false;
        for (const auto &i : hGrp->GetIntMap("BacklightIntensity"))
            hasInt = hasInt || i.first == "BacklightIntensity";
        if (!hasInt)
            hGrp->SetInt("BacklightIntensity", long(v.second * 100 + 0.5));
        hGrp->RemoveFloat("BacklightIntensity");
        break;
    }

    // The Dot choice of the line pattern combo was 0xaaaa, one pixel on and
    // one off, which anti-aliasing blurs into a grey line; it is 0xcccc now
    // (PrefWidgets.cpp). A stored old Dot becomes the new one.
    if (hGrp->GetInt("SelectionLinePattern", 0) == 0xaaaa)
        hGrp->SetInt("SelectionLinePattern", 0xcccc);
}
