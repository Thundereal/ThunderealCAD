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

#include "PreCompiled.h"

#include <App/FileBlobManager.h>

#include "TechDrawParams.h"

#ifndef _PreComp_
# include <algorithm>
# include <iomanip>
# include <sstream>
#endif

#include <QCoreApplication>
#include <QStringList>

#include <App/Application.h>
#include <App/Document.h>
#include <App/RecomputeHook.h>
#include <Base/Console.h>
#include <Base/FileInfo.h>
#include <Base/Parameter.h>
#include <Base/Tools.h>

#include "DrawHatch.h"
#include "DrawHatchPy.h"  // generated from DrawHatchPy.xml
#include "DrawUtil.h"
#include "DrawViewPart.h"
#include "Preferences.h"


using namespace TechDraw;
using DU = DrawUtil;

PROPERTY_SOURCE(TechDraw::DrawHatch, App::DocumentObject)

DrawHatch::DrawHatch(void)
{
    static const char *vgroup = "Hatch";

    ADD_PROPERTY_TYPE(Source, (nullptr), vgroup, App::PropertyType::Prop_None, "The View + Face to be hatched");
    Source.setScope(App::LinkScope::Global);
    ADD_PROPERTY_TYPE(HatchPattern, (prefSvgHatch()), vgroup, App::Prop_None, "The hatch pattern file for this area");
    ADD_PROPERTY_TYPE(SvgIncluded, (""), vgroup, App::Prop_None,
                                            "Embedded SVG hatch file. System use only.");   // n/a to end users
    ADD_PROPERTY_TYPE(SavedNames, (), vgroup, App::Prop_None,
                      "Names of the projected faces Source points at");
    SavedNames.setStatus(App::Property::Hidden, true);
    ADD_PROPERTY_TYPE(SavedGeometry, (), vgroup, App::Prop_None,
                      "What the projected faces Source points at were: area and centre");
    SavedGeometry.setStatus(App::Property::Hidden, true);
    std::string svgFilter("SVG files (*.svg *.SVG);;Bitmap files(*.jpg *.jpeg *.png *.bmp);;All files (*)");
    HatchPattern.setFilter(svgFilter);
}

void DrawHatch::onBeforeChange(const App::Property* prop)
{
    if (prop == &Source && !isRestoring()) {
        m_subsBefore = Source.getSubValues();
    }
    App::DocumentObject::onBeforeChange(prop);
}

void DrawHatch::onChanged(const App::Property* prop)
{
    if (isRestoring()) {
        App::DocumentObject::onChanged(prop);
        return;
    }

    if (prop == &HatchPattern) {
        replaceFileIncluded(HatchPattern.getValue());
    }
    else if (prop == &Source) {
        if (!m_fixing) {
            // the faces chosen anew: nothing is left for the user to settle
            m_nameOnly.clear();
        }
        // an undo or redo puts what was saved of the faces back itself; so
        // does a worker's result put in -- the view it reads, another object,
        // may be put in after this (docs/WorkerProcess.md sec 88)
        if ((!getDocument() || !getDocument()->isPerformingTransaction())
            && !App::RecomputeHook::puttingIn()) {
            // the user's references: what was saved of each goes only with
            // the same one named again (register 637)
            updateSavedNames(m_fixing ? nullptr : &m_subsBefore);
        }
    }
    App::DocumentObject::onChanged(prop);
}

//! record the name and the geometry of each face Source points at
void DrawHatch::updateSavedNames(const std::vector<std::string>* before)
{
    // a face its name has left is the user's to settle: what was saved of it
    // is what their edit goes by, and is kept (DrawViewPart::mergeSaved())
    const std::vector<std::string> subs = Source.getSubValues();
    std::vector<std::string> savedNames = SavedNames.getValues();
    std::vector<std::string> savedGeometry = SavedGeometry.getValues();
    if (before) {
        savedNames = DrawViewPart::savedForReferences(savedNames, *before, subs);
        savedGeometry = DrawViewPart::savedForReferences(savedGeometry, *before, subs);
    }
    std::vector<std::string> names = DrawViewPart::mergeSaved(
        DrawViewPart::geometryNamesOf(Source.getValue(), subs), savedNames, m_nameOnly);
    std::vector<std::string> geometry = DrawViewPart::mergeSaved(
        DrawViewPart::geometrySignaturesOf(Source.getValue(), subs), savedGeometry,
        m_nameOnly);
    if (names != SavedNames.getValues()) {
        SavedNames.setValues(names);
    }
    if (geometry != SavedGeometry.getValues()) {
        auto view = dynamic_cast<DrawViewPart*>(Source.getValue());
        if (view && view->sameSaved(geometry, SavedGeometry.getValues())) {
            // a centre recorded beside values that say the same: not a
            // change of this hatch's, nothing to recompute or to save for
            Base::ObjectStatusLocker<App::Property::Status, App::Property> quiet(
                App::Property::Output, &SavedGeometry);
            Base::ObjectStatusLocker<App::Property::Status, App::Property> unmarked(
                App::Property::NoModify, &SavedGeometry);
            SavedGeometry.setValues(geometry);
        }
        else {
            SavedGeometry.setValues(geometry);
        }
    }
}

bool DrawHatch::fixByName()
{
    std::vector<std::string> subNames = Source.getSubValues();
    bool moved = false;
    std::vector<ReferenceNameMatch> lost;
    m_nameOnly = DrawViewPart::repointByName(Source.getValue(), SavedNames.getValues(),
                                             SavedGeometry.getValues(), subNames, false, &moved,
                                             &lost);
    // left too, and said; what was saved of them kept (whyNameMoved())
    m_nameOnly.insert(m_nameOnly.end(), lost.begin(), lost.end());
    if (moved) {
        Base::StateLocker guard(m_fixing);
        Source.setValue(Source.getValue(), subNames);
    }
    return moved;
}

std::vector<ReferenceNameMatch> DrawHatch::findByName() const
{
    std::vector<std::string> subNames = Source.getSubValues();
    return DrawViewPart::repointByName(Source.getValue(), SavedNames.getValues(),
                                       SavedGeometry.getValues(), subNames, false);
}

std::vector<ReferenceNameMatch> DrawHatch::findMissing() const
{
    std::vector<std::string> subNames = Source.getSubValues();
    bool moved = false;
    std::vector<ReferenceNameMatch> lost;
    DrawViewPart::repointByName(Source.getValue(), SavedNames.getValues(),
                                SavedGeometry.getValues(), subNames, false, &moved, &lost);
    return lost;
}

std::vector<ReferenceNameMatch> DrawHatch::repointByName()
{
    std::vector<std::string> subNames = Source.getSubValues();
    bool moved = false;
    auto taken = DrawViewPart::repointByName(Source.getValue(), SavedNames.getValues(),
                                             SavedGeometry.getValues(), subNames, true, &moved);
    m_nameOnly.clear();
    if (moved) {
        // its names and geometry recorded again, from the faces taken
        Source.setValue(Source.getValue(), subNames);
    }
    return taken;
}

std::vector<std::string> DrawHatch::drawnSubNames() const
{
    std::vector<std::string> subs = Source.getSubValues();
    for (const auto& guess : m_editGuess) {
        if (guess.first >= 0 && guess.first < int(subs.size())) {
            subs.at(guess.first) = guess.second;
        }
    }
    return subs;
}

std::string DrawHatch::whyNameMoved() const
{
    QStringList said;
    QStringList lost;
    for (auto& match : m_nameOnly) {
        if (match.now.empty()) {
            lost << QString::fromStdString(match.was);
            continue;
        }
        said << QCoreApplication::translate("TechDraw", "%1's name is %2's now")
                    .arg(QString::fromStdString(match.was), QString::fromStdString(match.now));
    }
    if (!lost.isEmpty()) {
        // a positional name where the view was renumbered (docs/TechDrawErrors.md 5)
        return QCoreApplication::translate(
                   "TechDraw", "%1 is not the face it was made on: this change gave the view's "
                               "faces other numbers, and no face has the geometry it was made on. "
                               "Not moved: edit the hatch and pick its face, or reattach it")
            .arg(lost.join(QStringLiteral(", ")))
            .toStdString();
    }
    if (said.isEmpty()) {
        return {};
    }
    return QCoreApplication::translate(
               "TechDraw", "%1, and neither is the face it was made on. Not moved: edit the "
                           "hatch to take the face by its name, or reattach it")
        .arg(said.join(QStringLiteral("; ")))
        .toStdString();
}

App::DocumentObjectExecReturn *DrawHatch::execute(void)
{
    DrawViewPart* parent = getSourceView();
    if (parent) {
        parent->requestPaint();
    }
    // a pattern that cannot be read hatches nothing (docs/TechDrawErrors.md 3.2)
    if (!SvgIncluded.isEmpty() && !Base::FileInfo(SvgIncluded.getValue()).isReadable()) {
        return new App::DocumentObjectExecReturn(
            QCoreApplication::translate("TechDraw", "The pattern file %1 cannot be read")
                .arg(QString::fromUtf8(HatchPattern.getValue()))
                .toStdString(),
            this);
    }
    // A view that has its faces and is not finding them again was made before
    // this recompute of the hatch -- synchronously, in a console process, or
    // not made again by it: its check (DrawViewPart::postFaceExtractionTasks)
    // is not coming, or came before and this recompute would end it. The
    // hatch says it here (register 530).
    if (parent && !parent->waitingForResult()) {
        std::string why = whyNameMoved();
        if (why.empty()) {
            why = parent->hatchFacesWhy(Source.getSubValues(), SavedNames.getValues());
        }
        if (!why.empty()) {
            return new App::DocumentObjectExecReturn(why, this);
        }
    }
    return App::DocumentObject::StdReturn;
}

DrawViewPart* DrawHatch::getSourceView(void) const
{
    App::DocumentObject* obj = Source.getValue();
    DrawViewPart* result = dynamic_cast<DrawViewPart*>(obj);
    return result;
}

PyObject *DrawHatch::getPyObject(void)
{
    if (PythonObject.is(Py::_None())) {
        // ref counter is set to 1
        PythonObject = Py::Object(new DrawHatchPy(this), true);
    }
    return Py::new_reference_to(PythonObject);
}

bool DrawHatch::faceIsHatched(int i, std::vector<TechDraw::DrawHatch*> hatchObjs)
{
    for (auto& h:hatchObjs) {
        const std::vector<std::string> &sourceNames = h->Source.getSubValues();
        for (auto& s : sourceNames) {
            int fdx = TechDraw::DrawUtil::getIndexFromName(s);
            if (fdx == i) {
                return true;  // Found something
            }
        }
    }
    return false;  // Found nothing
}

//does this hatch affect face i
bool DrawHatch::affectsFace(int i)
{
    const std::vector<std::string> &sourceNames = Source.getSubValues();
    for (auto& s : sourceNames) {
        int fdx = TechDraw::DrawUtil::getIndexFromName(s);
        if (fdx == i) {
            return true;  // Found something
        }
    }
    return false;  // Found nothing
}

//remove a subElement(Face) from Source PropertyLinkSub
bool DrawHatch::removeSub(std::string toRemove)
{
//    Base::Console().Message("DH::removeSub(%s)\n", toRemove.c_str());
    bool removed = false;
    const std::vector<std::string> &sourceNames = Source.getSubValues();
    std::vector<std::string> newList;
    App::DocumentObject* sourceFeat = Source.getValue();
    for (auto& s: sourceNames) {
        if (s == toRemove) {
            removed = true;
        } else {
            newList.push_back(s);
        }
    }
    if (removed) {
        Source.setValue(sourceFeat, newList);
    }
    return removed;
}

bool DrawHatch::removeSub(int i)
{
//    Base::Console().Message("DH::removeSub(%d)\n", i);
    std::stringstream ss;
    ss << "Face" << i;
    return removeSub(ss.str());
}

bool DrawHatch::empty(void)
{
    const std::vector<std::string> &sourceNames = Source.getSubValues();
    return sourceNames.empty();
}

void DrawHatch::replaceFileIncluded(std::string newHatchFileName)
{
//    Base::Console().Message("DH::replaceFileIncluded(%s)\n", newHatchFileName.c_str());
    if (newHatchFileName.empty()) {
        return;
    }

    Base::FileInfo tfi(newHatchFileName);
    if (tfi.isReadable()) {
        SvgIncluded.setValue(newHatchFileName.c_str());
    } else {
        THROWM(Base::RuntimeError, "Could not read the new svg file")
    }
}

void DrawHatch::setupObject()
{
//    Base::Console().Message("DH::setupObject()\n");
    replaceFileIncluded(HatchPattern.getValue());
}

void DrawHatch::unsetupObject(void)
{
//    Base::Console().Message("DH::unsetupObject() - status: %lu  removing: %d \n", getStatus(), isRemoving());
    App::DocumentObject* source = Source.getValue();
    DrawView* dv = dynamic_cast<DrawView*>(source);
    if (dv) {
        dv->requestPaint();
    }
    App::DocumentObject::unsetupObject();
}

// The pattern file is a blob of the document's store, named
// `<uuid>.<ext>.blob` there (docs/HandsOnQueue.md entry 206): its type is
// the extension before the neutral suffix, not the path's last one
bool DrawHatch::isSvgHatch(void) const
{
    Base::FileInfo fi("hatch." + App::FileBlobManager::storedExtension(HatchPattern.getValue()));
    return fi.hasExtension("svg");
}

bool DrawHatch::isBitmapHatch(void) const
{
    Base::FileInfo fi("hatch." + App::FileBlobManager::storedExtension(HatchPattern.getValue()));
    return fi.hasExtension({"bmp", "png", "jpg", "jpeg"});
}

//! get a translated label string from the context (ex TaskActiveView), the base name (ex ActiveView) and
//! the unique name within the document (ex ActiveView001), and use it to update the Label property.
void DrawHatch::translateLabel(std::string context, std::string baseName, std::string uniqueName)
{
    Label.setValue(DU::translateArbitrary(context, baseName, uniqueName));
}

//standard preference getters
std::string DrawHatch::prefSvgHatch(void)
{
    return Preferences::svgFile();
}

App::Color DrawHatch::prefSvgHatchColor(void)
{
    App::Color fcColor;
    fcColor.setPackedValue(Preferences::getPreferenceGroup("Colors")->GetUnsigned("Hatch", TechDraw::TechDrawParams::defaultHatch()));
    return fcColor;
}

// Python Drawing feature ---------------------------------------------------------

namespace App {
/// @cond DOXERR
PROPERTY_SOURCE_TEMPLATE(TechDraw::DrawHatchPython, TechDraw::DrawHatch)
template<> const char* TechDraw::DrawHatchPython::getViewProviderName(void) const {
    return "TechDrawGui::ViewProviderHatch";
}
/// @endcond

// explicit template instantiation
template class TechDrawExport FeaturePythonT<TechDraw::DrawHatch>;
}
