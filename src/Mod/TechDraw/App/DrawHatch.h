/***************************************************************************
 *   Copyright (c) 2015 WandererFan <wandererfan@gmail.com>                *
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

#ifndef TechDraw_DrawHatch_h_
#define TechDraw_DrawHatch_h_

#include <map>

#include <App/DocumentObject.h>
#include <App/FeaturePython.h>
#include <App/PropertyFile.h>
#include <Mod/TechDraw/TechDrawGlobal.h>

#include "ReferenceNameMatch.h"


namespace Base {
class Color;
}
namespace App {
using Color = Base::Color;
}

namespace TechDraw
{
class DrawViewPart;

class TechDrawExport DrawHatch : public App::DocumentObject
{
    PROPERTY_HEADER_WITH_OVERRIDE(TechDraw::DrawHatch);

public:
    DrawHatch();
    ~DrawHatch() override = default;

    App::PropertyLinkSub     Source;       // the dvp & face this hatch belongs to
    App::PropertyFile        HatchPattern;
    App::PropertyFileIncluded SvgIncluded;
    //! the name each face of Source carried when it was picked, one entry per
    //! subname.  A face is numbered by its area, so the number is the one
    //! thing about it that will not last; the name is what finds it again.
    App::PropertyStringList  SavedNames;
    //! what each face of Source was when it was picked -- its area and centre
    //! (DrawViewPart::geometrySignature()) -- one entry per subname: a name
    //! is taken in a recompute only where the face that carries it is this
    App::PropertyStringList  SavedGeometry;

    App::DocumentObjectExecReturn *execute() override;

    const char* getViewProviderName() const override {
        return "TechDrawGui::ViewProviderHatch";
    }
    void setupObject() override;
    void unsetupObject() override;

    //return PyObject as DrawHatchPy
    PyObject *getPyObject() override;

    DrawViewPart* getSourceView() const;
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
    bool affectsFace(int i);
    bool removeSub(std::string toRemove);
    bool removeSub(int i);
    bool empty();
    static bool faceIsHatched(int i, std::vector<TechDraw::DrawHatch*> hatchObjs);
    static std::string prefSvgHatch();
    static Base::Color prefSvgHatchColor();

    bool isSvgHatch() const;
    bool isBitmapHatch() const;

    void translateLabel(std::string context, std::string baseName, std::string uniqueName);

protected:
    void onBeforeChange(const App::Property* prop) override;
    void onChanged(const App::Property* prop) override;
    void replaceFileIncluded(std::string newSvgFile);

private:
    //! what the last fixByName() found by name alone and left, for the edit
    std::vector<ReferenceNameMatch> m_nameOnly;
    //! Source's references before the change being made to it
    std::vector<std::string> m_subsBefore;
    //! fixByName() is setting Source
    bool m_fixing = false;
    std::map<int, std::string> m_editGuess;

};

using DrawHatchPython = App::FeaturePythonT<DrawHatch>;

} //namespace TechDraw
#endif
