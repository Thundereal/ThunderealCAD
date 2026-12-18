/***************************************************************************
 *   Copyright (c) 2017 WandererFan <wandererfan@gmail.com>                *
 *                                                                         *
 *   This file is part of the FreeCAD CAx development system.              *
 *                                                                         *
 *   This library is free software; you can redistribute it and/or         *
 *   modify it under the terms of the GNU Library General Public           *
 *   License as published by the Free Software Foundation; either          *
 *   version 2 of the License, or (at your option) any later version.      *
 *                                                                         *
 *   This library  is distributed in the hope that it will be useful,      *
 *   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the         *
 *   GNU Library General Public License for more details.                  *
 *                                                                         *
 *   You should have received a copy of the GNU Library General Public     *
 *   License along with this library; see the file COPYING.LIB. If not,    *
 *   write to the Free Software Foundation, Inc., 59 Temple Place,         *
 *   Suite 330, Boston, MA  02111-1307, USA                                *
 *                                                                         *
 ***************************************************************************/

#ifndef TechDraw_DrawGeomHatch_h_
#define TechDraw_DrawGeomHatch_h_

#include <map>

#include <App/DocumentObject.h>
#include <App/FeaturePython.h>
#include <App/PropertyFile.h>
#include <Mod/TechDraw/TechDrawGlobal.h>

#include "HatchLine.h"
#include "PropertyHatchLines.h"
#include "ReferenceNameMatch.h"


class TopoDS_Edge;
class TopoDS_Face;
class TopoDS_Wire;
class Bnd_Box;

namespace TechDraw
{
class BaseGeom;
}

namespace TechDraw
{
class DrawViewPart;
class DrawViewSection;
class PATLineSpec;
class LineSet;
class DashSet;

class TechDrawExport DrawGeomHatch : public App::DocumentObject
{
    PROPERTY_HEADER_WITH_OVERRIDE(TechDraw::DrawGeomHatch);

public:
    DrawGeomHatch();
    ~DrawGeomHatch() override = default;

    App::PropertyLinkSub     Source;                                   //the dvX & face(s) this crosshatch belongs to
    App::PropertyFile        FilePattern;
    App::PropertyFileIncluded PatIncluded;
    App::PropertyString      NamePattern;
    App::PropertyFloatConstraint ScalePattern;
    App::PropertyFloat       PatternRotation;
    App::PropertyVector      PatternOffset;
    //! the name each face of Source carried when it was picked, one entry per
    //! subname.  A face is numbered by its area, so the number is the one
    //! thing about it that will not last; the name is what finds it again.
    App::PropertyStringList  SavedNames;
    //! what each face of Source was when it was picked -- its area and centre
    //! (DrawViewPart::geometrySignature()) -- one entry per subname: a name
    //! is taken in a recompute only where the face that carries it is this
    App::PropertyStringList  SavedGeometry;
    //! the pattern's lines trimmed to each face, as last trimmed: drawing
    //! reads them rather than trimming again (docs/TechDrawStoredGeometry.md
    //! sec 7)
    PropertyHatchLines       TrimmedLines;

    App::DocumentObjectExecReturn *execute(void) override;
    void onBeforeChange(const App::Property* prop) override;
    void onChanged(const App::Property* prop) override;
    const char* getViewProviderName(void) const override {
        return "TechDrawGui::ViewProviderGeomHatch";
    }
    PyObject *getPyObject(void) override;
    void setupObject() override;
    void unsetupObject(void) override;
    void onDocumentRestored() override;


    DrawViewPart* getSourceView(void) const;

    //! record the names of the faces Source points at, and find them again by
    //! name when the numbering has moved.  Both are driven from the view, in
    //! postFaceExtractionTasks: before the faces exist there is nothing to
    //! record and nothing to find.
    //! `before`, when given: the references Source had before the user's
    //! edit, whose saved entries go only with the same references named again
    //! (DrawViewPart::savedForReferences(), register 637)
    void updateSavedNames(const std::vector<std::string>* before = nullptr);
    //! the recompute's: repoint only where the geometry agrees
    //! (DrawViewPart::repointByName()); a face found by its name alone is
    //! kept for the user's edit, and said (whyNameMoved())
    bool fixByName();
    //! the faces of Source whose name another face carries now, its geometry other
    std::vector<ReferenceNameMatch> findByName() const;
    //! the faces of Source neither their saved names nor their saved geometry
    //! find, as the recompute's fixByName() leaves them -- worked out here,
    //! in this process (the edit's panel: "Reference missing")
    std::vector<ReferenceNameMatch> findMissing() const;
    //! the edit's: those taken by name, whatever their geometry. Returns them.
    std::vector<ReferenceNameMatch> repointByName();
    //! why fixByName() left a face where it was, or empty
    std::string whyNameMoved() const;
    //! The edit's guesses while it is open (the hatch's panel): index in
    //! Source -> the face guessed for it. Kept here only, in this process --
    //! not a property: never saved, undone, or in a recompute's result. The
    //! page draws the hatch on drawnSubNames() (register 449: the guess shown
    //! as its result while the edit is open, OK writing it into Source)
    void setEditGuess(const std::map<int, std::string>& guess)
    {
        m_editGuess = guess;
    }
    const std::map<int, std::string>& editGuess() const
    {
        return m_editGuess;
    }
    //! Source's faces, the edit's guesses in their places
    std::vector<std::string> drawnSubNames() const;

    std::vector<LineSet> getFaceOverlay(int i = 0);
    std::vector<LineSet> getTrimmedLines(int i = 0);
    //! trim the pattern to every face of Source and keep the lines, once the
    //! view has its faces
    void makeTrimmedLines();
    //! what the lines were trimmed with, beside the face outline
    std::string trimSignature() const;
    //! the box of face `iface`'s outline in `source`, to tell whether stored
    //! lines were trimmed to it.  False when there is no such face
    static bool outlineOf(DrawViewPart* source, int iface, double box[4]);
    static bool outlineOf(const TopoDS_Face& face, double box[4]);
    static std::vector<LineSet> getTrimmedLines(DrawViewPart* dvp, std::vector<LineSet> lineSets, int iface,
                                                double scale, double hatchRotation = 0.0,
                                                Base::Vector3d hatchOffset = Base::Vector3d(0.0, 0.0, 0.0));
    static std::vector<LineSet> getTrimmedLines(DrawViewPart* source,
                                                std::vector<LineSet> lineSets,
                                                TopoDS_Face face,
                                                double scale , double hatchRotation = 0.0,
                                                Base::Vector3d hatchOffset = Base::Vector3d(0.0, 0.0, 0.0));
    static std::vector<LineSet> getTrimmedLinesSection(DrawViewSection* source,
                                                                std::vector<LineSet> lineSets,
                                                                TopoDS_Face f,
                                                                double scale , double hatchRotation = 0.0,
                                                                Base::Vector3d hatchOffset = Base::Vector3d(0.0, 0.0, 0.0));

    static std::vector<TopoDS_Edge> makeEdgeOverlay(PATLineSpec hl, Bnd_Box bBox,
                                    double scale);
    static TopoDS_Edge makeLine(Base::Vector3d s, Base::Vector3d e);
    static std::vector<PATLineSpec> getDecodedSpecsFromFile(std::string fileSpec, std::string myPattern);
    static TopoDS_Face extractFace(DrawViewPart* source, int iface );
    static TopoDS_Face faceFromWires(const std::vector<TopoDS_Wire>& faceWires);
    static std::string prefGeomHatchFile(void);
    static std::string prefGeomHatchName();
    static App::Color prefGeomHatchColor();
    static std::vector<LineSet> makeLineSets(std::string fileSpec, std::string myPattern);

    void translateLabel(std::string context, std::string baseName, std::string uniqueName);

protected:
    void replacePatIncluded(std::string newHatchFileName);

    void makeLineSets(void);

    std::vector<PATLineSpec> getDecodedSpecsFromFile();

private:
    std::vector<LineSet> m_lineSets;
    std::string m_saveFile;
    std::string m_saveName;
    static App::PropertyFloatConstraint::Constraints scaleRange;
    //! what the last fixByName() found by name alone and left, for the edit
    std::vector<ReferenceNameMatch> m_nameOnly;
    //! Source's references before the change being made to it
    std::vector<std::string> m_subsBefore;
    //! fixByName() is setting Source
    bool m_fixing = false;
    std::map<int, std::string> m_editGuess;

};

using DrawGeomHatchPython = App::FeaturePythonT<DrawGeomHatch>;



} //namespace TechDraw
#endif
