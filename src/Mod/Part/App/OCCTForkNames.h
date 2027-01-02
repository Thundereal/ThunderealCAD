// SPDX-License-Identifier: LGPL-2.1-or-later
/***************************************************************************
 *   Copyright (c) 2027 Zheng Lei (realthunder) <realthunder.dev@gmail.com>*
 *                                                                         *
 *   This file is part of the FreeCAD CAx development system.              *
 *                                                                         *
 ***************************************************************************/

#ifndef PART_OCCTFORKNAMES_H
#define PART_OCCTFORKNAMES_H

/** Every function of the OCCT fork that the program looks up by name, with
 * the toolkit it is in: the one list of them.
 *
 * lookUpOCCT() takes an entry of it, not a text, so that a function that is
 * not here cannot be looked up: it does not compile. What the program says
 * of the kernel it runs on (occtReport()) counts these. A build that links
 * the kernel into one file has to export the same names.
 */
// clang-format off
#define PART_OCCT_FORK_FUNCTIONS(X) \
    X(TKBRep,     BinTools_ShapeSet_SetOmitPCurvesOnPlane) \
    X(TKBRep,     BRep_Builder_IsCache) \
    X(TKBRep,     BinTools_ShapeSet_SetStableBytes) \
    X(TKBRep,     BRepTools_ShapeSet_AddOwnSurfaces) \
    X(TKBRep,     TopoDS_TShape_ThawedFrom) \
    X(TKBRep,     TopoDS_LockedShape_Raised) \
    X(TKBRep,     BRep_RepresentationLock_Acquire) \
    X(TKBRep,     BRep_RepresentationLock_Release) \
    X(TKBRep,     SetFuncShowTopoShape) \
    X(TKGeomBase, GeomTools_Curve2dSet_SetMerging) \
    X(TKFillet,   ChFi3d_SetPlateG0FallbackRatio) \
    X(TKFillet,   ChFi3d_SetCornerSetbackFallback) \
    X(TKFillet,   ChFi3d_SetFlatEndAtVertex) \
    X(TKFillet,   BRepFilletAPI_SetSetback) \
    X(TKFillet,   BRepFilletAPI_SetFaceDepth) \
    X(TKFillet,   ChFi3d_SetFixLevel) \
    X(TKOffset,   BRepOffset_SetFixLevel) \
    X(TKXCAF,     XCAFDoc_DimTolTool_PMI) \
    X(TKXCAF,     XCAFDoc_CitedDocumentsGUID) \
    X(TKXCAF,     XCAFDoc_AttributeMeasuresGUID) \
    X(TKXCAF,     XCAFDoc_ValidationItemsGUID) \
    X(TKXCAF,     XCAFDoc_LayerTool_AddItemLayer) \
    X(TKXCAF,     XCAFDoc_LayerTool_GetItemLayers) \
    X(TKDESTEP,   STEPCAFControl_Writer_SetGDTPresentationColor) \
    X(TKDESTEP,   STEPCAFControl_Reader_TransferRootRange) \
    X(TKDESTEP,   STEPCAFControl_Reader_RootAssemblyTree) \
    X(TKDESTEP,   STEPCAFControl_Reader_ComponentShape) \
    X(TKDESTEP,   STEPCAFControl_Reader_TransferComponents)
// clang-format on

namespace Part {

enum class OCCTFunction
{
#define PART_OCCT_FORK_ENTRY(_toolkit, _name) _name,
    PART_OCCT_FORK_FUNCTIONS(PART_OCCT_FORK_ENTRY)
#undef PART_OCCT_FORK_ENTRY
};

} // namespace Part

#endif // PART_OCCTFORKNAMES_H
