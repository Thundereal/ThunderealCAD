// SPDX-License-Identifier: LGPL-2.1-or-later

/***************************************************************************
 *   Copyright (c) 2026 Zheng Lei (realthunder) <realthunder.dev@gmail.com> *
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

#include <App/Application.h>
#include <App/Document.h>
#include <App/DocumentObjectPy.h>
#include <App/WorkerRecompute.h>
#include <algorithm>
#include <cstring>
#include <set>
#include <string>
#include <typeinfo>

#include <Standard_Failure.hxx>

#include <Base/Console.h>
#include <Base/Exception.h>
#include <Base/Interpreter.h>
#include <Base/PlacementPy.h>
#include <Base/PyObjectBase.h>
#include <Mod/Import/App/ExportOCAF2.h>
#include <Mod/Part/App/BodyBase.h>
#include <Mod/Part/App/OCCTFork.h>

#include "Annotation.h"
#include "Advisor.h"
#include "Api.h"
#include "Callout.h"
#include "AnnotationSet.h"
#include "Check.h"
#include "Datum.h"
#include "Drawing.h"
#include "Dimension.h"
#include "GeometricTolerance.h"
#include "Note.h"
#include "TolerancedFeature.h"
#include "Hole.h"
#include "View.h"

namespace PMI
{
std::string& noStepExchange();

class Module: public Py::ExtensionModule<Module>
{
public:
    Module()
        : Py::ExtensionModule<Module>("PMI")
    {
        add_varargs_method("check", &Module::check,
                           "check(set) -> [(object, 'Error' or 'Warning', message), ...]\n"
                           "The rules of docs/GDandT.md sec 8 over a PMI.AnnotationSet");
        add_varargs_method("findFeature", &Module::findFeature,
                           "findFeature(set, part, subs) -> the set's toleranced feature on "
                           "exactly these elements of part, or None");
        add_varargs_method("findSet", &Module::findSet,
                           "findSet(part) -> the annotation set of part, or None");
        add_varargs_method("solidReference", &Module::solidReference,
                           "solidReference(obj, subname) -> (solid, 'FaceN'): a picked face, "
                           "edge or vertex as an annotation refers to it -- through the solid "
                           "body of a Body");
        add_varargs_method("getSet", &Module::getSet,
                           "getSet(part, create=True) -> the annotation set of part, made in its "
                           "Body or beside it");
        add_varargs_method("feature", &Module::feature,
                           "feature(set, solid, faces, kind=None) -> the set's toleranced feature "
                           "on these faces, made if there is none");
        add_varargs_method("textHeight", &Module::textHeight,
                           "textHeight(set, divisor=40) -> the text height a new annotation of "
                           "the set gets, and the set keeps: its own, else the one most of its "
                           "annotations have, else the size of its part over divisor.");
        add_varargs_method("textHeightFor", &Module::textHeightFor,
                           "textHeightFor(part, divisor=40) -> the text height that suits a part: "
                           "the diagonal of its box over divisor, at most a quarter of the box's "
                           "middle size, as a usual size of lettering.");
        add_varargs_method("nextDatumLetter", &Module::nextDatumLetter,
                           "nextDatumLetter(set, solid=None) -> the first letter not used");
        add_varargs_method("frame", &Module::frame,
                           "frame(set, compartments) -> the set's datum reference frame with "
                           "these compartments, e.g. ['A', 'B(M)'], made if there is none");
        add_varargs_method("stackUnder", &Module::stackUnder,
                           "stackUnder(callout) -> the callout it is stacked under by default: "
                           "the set's last one on its feature, or None");
        add_varargs_method("query", &Module::query,
                           "query(obj, subname) -> [(callout, how)]: what applies to a face, "
                           "picked or of a solid -- 'on' it, 'all over' its part, or 'datum A' "
                           "citing a datum on it");
        add_varargs_method("coverage", &Module::coverage,
                           "coverage(set) -> [(solid, 'FaceN', how)]: every face of the set's "
                           "part and what tolerances it -- 'Annotated', 'General' (only the "
                           "set's general tolerance) or 'None'");
        add_varargs_method("advise", &Module::advise,
                           "advise(feature, characteristic=None) -> {'characteristics': [...], "
                           "and with a characteristic 'zoneShapes': [...], 'materialCondition': "
                           "bool, 'datums': 1 needed / 0 optional / -1 none}");
        add_varargs_method("extent", &Module::extent,
                           "extent(callout, height) -> (xmin, ymin, xmax, ymax) of its frame "
                           "or symbol laid out at lettering height, in its own plane; None "
                           "when it draws nothing");
        add_varargs_method("planes", &Module::planes,
                           "planes(annotation) -> [(name, Placement)], the planes it can be "
                           "put in by setting its Plane, with AutoPlace off: 'Face' (along the "
                           "flat face it is on), 'Top', 'Front', 'Right'; none where its kind "
                           "leaves no choice");
        add_varargs_method("facing", &Module::facing,
                           "facing(view) -> [annotations] of the PMI view's part that lie "
                           "square to its camera, read from its side; from a slant all that "
                           "are seen from their front");
        add_varargs_method("toOwnPlace", &Module::toOwnPlace,
                           "toOwnPlace(view) -> Placement taking the PMI view's Camera and "
                           "ClipPlane from where its part was seen, through a link, to where "
                           "the part stands itself; the identity for any other view");
        add_varargs_method("show", &Module::show,
                           "show(view, annotations=facing(view)) -> how many came into the PMI "
                           "view that were not in it; the views they are in already stay, and "
                           "none turns by it: where one would, the view's AnnotationPlane is "
                           "switched off");
        add_varargs_method("reattach", &Module::reattach,
                           "reattach(annotation, part, ['FaceN', ...], side=0) -> (True, '') when "
                           "it is on these now, as the panel's Pick puts it: placed anew where "
                           "they go another way; (False, why) with nothing changed where they do "
                           "not suit it");
        add_varargs_method("moveTargets", &Module::moveTargets,
                           "moveTargets(targets, datum=None) -> the datum they are of now: \n"
                           "datum, or without one a new datum of the next free letter. A target "
                           "keeps its number where it is free there, of a new datum they are "
                           "numbered from 1; it is in the PMI views its datum is in.");
        add_varargs_method("hide", &Module::hide,
                           "hide(view, annotations) -> how many were taken out of the PMI view; "
                           "they stay in the part's annotations and in their other views, and "
                           "none turns by it");
        add_varargs_method("lookFrom", &Module::lookFrom,
                           "lookFrom(view, Placement) -> how many annotations followed: the PMI "
                           "view's camera set, z toward the viewer; from a slant none does, and "
                           "all stay as they stand; from a slant to straight those placed "
                           "automatically do");
        add_varargs_method("dimensionsOn", &Module::dimensionsOn,
                           "dimensionsOn(part, ['FaceN', ...]) -> (['Diameter', ...], why): what a "
                           "dimension on these can be, first what the command makes of them; "
                           "none, and why, where they have no dimension");
        add_varargs_method("putOn", &Module::putOn,
                           "putOn(dimension, part, ['FaceN', ...], type='') -> (True, '') when the "
                           "dimension is on these now, more or fewer than before, as what it was "
                           "where they have that, or as the type named; (False, why) with nothing "
                           "changed where they do not suit it");
        add_varargs_method("stepExchange", &Module::stepExchange,
                           "stepExchange() -> (True, '') when the GD&T of STEP files is read "
                           "and written, else (False, why not)");
        initialize("PMI: product and manufacturing information -- GD&T on a part");
    }

private:
    /// A C++ exception of the core is a Python error, not the end of the
    /// interpreter's frames
    Py::Object invoke_method_varargs(void* method_def, const Py::Tuple& args) override
    {
        try {
            return Py::ExtensionModule<Module>::invoke_method_varargs(method_def, args);
        }
        catch (const Standard_Failure& e) {
            const char* msg = e.what();
            throw Py::RuntimeError(std::string("OCCT: ") + (msg && *msg ? msg : typeid(e).name()));
        }
        catch (const Base::Exception& e) {
            throw Py::RuntimeError(e.what());
        }
        catch (const std::exception& e) {
            throw Py::RuntimeError(e.what());
        }
    }

    static App::DocumentObject* toObject(PyObject* py)
    {
        if (!PyObject_TypeCheck(py, &App::DocumentObjectPy::Type)) {
            throw Py::TypeError("a document object is expected");
        }
        return static_cast<App::DocumentObjectPy*>(py)->getDocumentObjectPtr();
    }

    static AnnotationSet* toSet(PyObject* py)
    {
        auto set = freecad_cast<AnnotationSet*>(toObject(py));
        if (!set) {
            throw Py::TypeError("a PMI::AnnotationSet is expected");
        }
        return set;
    }

    Py::Object check(const Py::Tuple& args)
    {
        PyObject* pyset;
        if (!PyArg_ParseTuple(args.ptr(), "O", &pyset)) {
            throw Py::Exception();
        }
        Py::List list;
        for (auto& issue : Check::set(toSet(pyset))) {
            auto obj = const_cast<App::DocumentObject*>(issue.object);
            list.append(Py::TupleN(obj ? Py::asObject(obj->getPyObject()) : Py::None(),
                                   Py::String(issue.severity == Check::Error ? "Error" : "Warning"),
                                   Py::String(issue.message)));
        }
        return list;
    }

    Py::Object findFeature(const Py::Tuple& args)
    {
        PyObject* pyset;
        PyObject* pypart;
        PyObject* pysubs;
        if (!PyArg_ParseTuple(args.ptr(), "OOO", &pyset, &pypart, &pysubs)) {
            throw Py::Exception();
        }
        auto set = toSet(pyset);
        auto part = toObject(pypart);
        std::vector<std::string> subs;
        Py::Sequence seq(pysubs);
        for (Py::Sequence::iterator it = seq.begin(); it != seq.end(); ++it) {
            subs.push_back(Py::String(*it).as_std_string());
        }
        for (auto feat : set->features()) {
            if (feat->reference().refersTo(part, subs)) {
                return Py::asObject(feat->getPyObject());
            }
        }
        return Py::None();
    }

    Py::Object solidReference(const Py::Tuple& args)
    {
        PyObject* pyobj;
        const char* sub;
        if (!PyArg_ParseTuple(args.ptr(), "Os", &pyobj, &sub)) {
            throw Py::Exception();
        }
        App::DocumentObject* solid = nullptr;
        std::string face, why;
        if (!Api::solidReference(toObject(pyobj), sub, solid, face, why)) {
            throw Py::ValueError(why);
        }
        return Py::TupleN(Py::asObject(solid->getPyObject()), Py::String(face));
    }

    Py::Object getSet(const Py::Tuple& args)
    {
        PyObject* pypart;
        PyObject* create = Py_True;
        if (!PyArg_ParseTuple(args.ptr(), "O|O", &pypart, &create)) {
            throw Py::Exception();
        }
        if (auto set = Api::getSet(toObject(pypart), PyObject_IsTrue(create))) {
            return Py::asObject(set->getPyObject());
        }
        return Py::None();
    }

    Py::Object feature(const Py::Tuple& args)
    {
        PyObject* pyset;
        PyObject* pysolid;
        PyObject* pyfaces;
        const char* kind = nullptr;
        if (!PyArg_ParseTuple(args.ptr(), "OOO|z", &pyset, &pysolid, &pyfaces, &kind)) {
            throw Py::Exception();
        }
        std::vector<std::string> faces;
        Py::Sequence seq(pyfaces);
        for (Py::Sequence::iterator it = seq.begin(); it != seq.end(); ++it) {
            faces.push_back(Py::String(*it).as_std_string());
        }
        auto feat = Api::feature(toSet(pyset), toObject(pysolid), faces, kind);
        if (!feat) {
            throw Py::ValueError("no feature: a set, a solid and faces are needed");
        }
        return Py::asObject(feat->getPyObject());
    }

    Py::Object textHeight(const Py::Tuple& args)
    {
        PyObject* pyset;
        double divisor = 40;
        if (!PyArg_ParseTuple(args.ptr(), "O|d", &pyset, &divisor)) {
            throw Py::Exception();
        }
        return Py::Float(Api::textHeight(toSet(pyset), divisor));
    }

    Py::Object textHeightFor(const Py::Tuple& args)
    {
        PyObject* pypart;
        double divisor = 40;
        if (!PyArg_ParseTuple(args.ptr(), "O|d", &pypart, &divisor)) {
            throw Py::Exception();
        }
        return Py::Float(Api::textHeightFor(toObject(pypart), divisor));
    }

    Py::Object nextDatumLetter(const Py::Tuple& args)
    {
        PyObject* pyset;
        PyObject* pysolid = Py_None;
        if (!PyArg_ParseTuple(args.ptr(), "O|O", &pyset, &pysolid)) {
            throw Py::Exception();
        }
        App::DocumentObject* solid = pysolid == Py_None ? nullptr : toObject(pysolid);
        return Py::String(Api::nextDatumLetter(toSet(pyset), solid));
    }

    Py::Object frame(const Py::Tuple& args)
    {
        PyObject* pyset;
        PyObject* pycomps;
        if (!PyArg_ParseTuple(args.ptr(), "OO", &pyset, &pycomps)) {
            throw Py::Exception();
        }
        std::vector<std::string> comps;
        Py::Sequence seq(pycomps);
        for (Py::Sequence::iterator it = seq.begin(); it != seq.end(); ++it) {
            comps.push_back(Py::String(*it).as_std_string());
        }
        auto drf = Api::frame(toSet(pyset), comps);
        if (!drf) {
            return Py::None();
        }
        return Py::asObject(drf->getPyObject());
    }

    Py::Object extent(const Py::Tuple& args)
    {
        PyObject* pyobj;
        double height;
        if (!PyArg_ParseTuple(args.ptr(), "Od", &pyobj, &height)) {
            throw Py::Exception();
        }
        auto callout = freecad_cast<Callout*>(toObject(pyobj));
        if (!callout) {
            throw Py::TypeError("a PMI callout is wanted");
        }
        if (!(height > 0.0)) {
            throw Py::ValueError("the lettering height must be positive");
        }
        Drawing d;
        callout->layout(d, height);
        if (d.isEmpty()) {
            return Py::None();
        }
        return Py::TupleN(Py::Float(d.xmin), Py::Float(d.ymin), Py::Float(d.xmax),
                          Py::Float(d.ymax));
    }

    Py::Object planes(const Py::Tuple& args)
    {
        PyObject* pyobj;
        if (!PyArg_ParseTuple(args.ptr(), "O", &pyobj)) {
            throw Py::Exception();
        }
        auto callout = freecad_cast<Callout*>(toObject(pyobj));
        if (!callout) {
            throw Py::TypeError("a PMI callout is wanted");
        }
        Py::List res;
        for (auto& choice : callout->planeChoices()) {
            res.append(Py::TupleN(
                Py::String(choice.name),
                Py::asObject(new Base::PlacementPy(new Base::Placement(choice.plane)))));
        }
        return res;
    }

    static View* viewArg(PyObject* pyobj)
    {
        auto view = freecad_cast<View*>(toObject(pyobj));
        if (!view) {
            throw Py::TypeError("a PMI view is wanted");
        }
        return view;
    }

    static std::vector<Callout*> calloutsArg(PyObject* pylist)
    {
        std::vector<Callout*> callouts;
        for (const auto& item : Py::Sequence(pylist)) {
            auto callout = freecad_cast<Callout*>(toObject(Py::Object(item).ptr()));
            if (!callout) {
                throw Py::TypeError("PMI annotations are wanted");
            }
            callouts.push_back(callout);
        }
        return callouts;
    }

    Py::Object facing(const Py::Tuple& args)
    {
        PyObject* pyobj;
        if (!PyArg_ParseTuple(args.ptr(), "O", &pyobj)) {
            throw Py::Exception();
        }
        Py::List res;
        for (auto callout : Api::facing(viewArg(pyobj))) {
            res.append(Py::asObject(callout->getPyObject()));
        }
        return res;
    }

    Py::Object toOwnPlace(const Py::Tuple& args)
    {
        PyObject* pyobj;
        if (!PyArg_ParseTuple(args.ptr(), "O", &pyobj)) {
            throw Py::Exception();
        }
        return Py::asObject(
            new Base::PlacementPy(new Base::Placement(viewArg(pyobj)->toOwnPlace())));
    }

    Py::Object show(const Py::Tuple& args)
    {
        PyObject* pyobj;
        PyObject* pylist = nullptr;
        if (!PyArg_ParseTuple(args.ptr(), "O|O", &pyobj, &pylist)) {
            throw Py::Exception();
        }
        auto view = viewArg(pyobj);
        return Py::Long(Api::show(view, pylist && pylist != Py_None ? calloutsArg(pylist)
                                                                     : Api::facing(view)));
    }

    Py::Object lookFrom(const Py::Tuple& args)
    {
        PyObject* pyobj;
        PyObject* pypla;
        if (!PyArg_ParseTuple(args.ptr(), "OO!", &pyobj, &(Base::PlacementPy::Type), &pypla)) {
            throw Py::Exception();
        }
        return Py::Long(Api::lookFrom(viewArg(pyobj),
                                      *static_cast<Base::PlacementPy*>(pypla)->getPlacementPtr()));
    }

    Py::Object moveTargets(const Py::Tuple& args)
    {
        PyObject* pylist;
        PyObject* pydatum = Py_None;
        if (!PyArg_ParseTuple(args.ptr(), "O|O", &pylist, &pydatum)) {
            throw Py::Exception();
        }
        std::vector<DatumTarget*> targets;
        for (auto callout : calloutsArg(pylist)) {
            auto target = freecad_cast<DatumTarget*>(callout);
            if (!target) {
                throw Py::TypeError("PMI datum targets are wanted");
            }
            targets.push_back(target);
        }
        Datum* datum = nullptr;
        if (pydatum != Py_None) {
            datum = freecad_cast<Datum*>(toObject(pydatum));
            if (!datum) {
                throw Py::TypeError("a PMI datum is wanted");
            }
        }
        std::string why;
        datum = Api::moveTargets(targets, datum, why);
        if (!datum) {
            throw Py::ValueError(why);
        }
        return Py::asObject(datum->getPyObject());
    }

    Py::Object hide(const Py::Tuple& args)
    {
        PyObject* pyobj;
        PyObject* pylist;
        if (!PyArg_ParseTuple(args.ptr(), "OO", &pyobj, &pylist)) {
            throw Py::Exception();
        }
        return Py::Long(Api::hide(viewArg(pyobj), calloutsArg(pylist)));
    }

    Py::Object reattach(const Py::Tuple& args)
    {
        PyObject* pyobj;
        PyObject* pypart;
        PyObject* pysubs;
        int side = 0;
        if (!PyArg_ParseTuple(args.ptr(), "OOO|i", &pyobj, &pypart, &pysubs, &side)) {
            throw Py::Exception();
        }
        auto annotation = freecad_cast<Annotation*>(toObject(pyobj));
        if (!annotation) {
            throw Py::TypeError("a PMI annotation is wanted");
        }
        if (side < 0 || std::size_t(side) >= annotation->referenceSides().size()) {
            throw Py::IndexError("the annotation has no such side");
        }
        std::vector<std::string> subs;
        for (const auto& item : Py::Sequence(pysubs)) {
            subs.push_back(Py::String(Py::Object(item)).as_std_string("utf-8"));
        }
        // As what it is on now: a hole's axis stays an axis
        const long kind = annotation->referenceSides()[std::size_t(side)]->Kind.getValue();
        std::string why;
        const bool done =
            annotation->reattach(std::size_t(side), toObject(pypart), subs, {kind}, why);
        return Py::TupleN(Py::Boolean(done), Py::String(done ? std::string() : why));
    }

    static std::vector<std::string> names(PyObject* pysubs)
    {
        std::vector<std::string> subs;
        for (const auto& item : Py::Sequence(pysubs)) {
            subs.push_back(Py::String(Py::Object(item)).as_std_string("utf-8"));
        }
        return subs;
    }

    Py::Object dimensionsOn(const Py::Tuple& args)
    {
        PyObject* pypart;
        PyObject* pysubs;
        if (!PyArg_ParseTuple(args.ptr(), "OO", &pypart, &pysubs)) {
            throw Py::Exception();
        }
        std::string why;
        Py::List types;
        for (auto& choice : Api::dimensionsOn(toObject(pypart), names(pysubs), why)) {
            types.append(Py::String(Dimension::TypeEnums[choice.type]));
        }
        return Py::TupleN(types, Py::String(types.size() ? std::string() : why));
    }

    Py::Object putOn(const Py::Tuple& args)
    {
        PyObject* pydim;
        PyObject* pypart;
        PyObject* pysubs;
        const char* name = "";
        if (!PyArg_ParseTuple(args.ptr(), "OOO|s", &pydim, &pypart, &pysubs, &name)) {
            throw Py::Exception();
        }
        auto dim = freecad_cast<Dimension*>(toObject(pydim));
        if (!dim) {
            throw Py::TypeError("a PMI dimension is wanted");
        }
        long type = -1;
        for (long i = 0; *name && Dimension::TypeEnums[i]; ++i) {
            if (std::strcmp(name, Dimension::TypeEnums[i]) == 0) {
                type = i;
            }
        }
        if (*name && type < 0) {
            throw Py::ValueError(std::string("no dimension type ") + name);
        }
        std::string why;
        const bool done = dim->putOn(toObject(pypart), names(pysubs), type, why);
        return Py::TupleN(Py::Boolean(done), Py::String(done ? std::string() : why));
    }

    Py::Object stackUnder(const Py::Tuple& args)
    {
        PyObject* pyobj;
        if (!PyArg_ParseTuple(args.ptr(), "O", &pyobj)) {
            throw Py::Exception();
        }
        auto callout = freecad_cast<Callout*>(toObject(pyobj));
        if (!callout) {
            throw Py::TypeError("a PMI callout is wanted");
        }
        auto under = Api::stackUnder(callout);
        if (!under) {
            return Py::None();
        }
        return Py::asObject(under->getPyObject());
    }

    Py::Object query(const Py::Tuple& args)
    {
        PyObject* pyobj;
        const char* sub;
        if (!PyArg_ParseTuple(args.ptr(), "Os", &pyobj, &sub)) {
            throw Py::Exception();
        }
        App::DocumentObject* solid = nullptr;
        std::string face, why;
        if (!Api::solidReference(toObject(pyobj), sub, solid, face, why)) {
            throw Py::ValueError(why);
        }
        Py::List out;
        for (auto& a : Api::query(solid, face)) {
            out.append(Py::TupleN(Py::asObject(a.callout->getPyObject()), Py::String(a.how)));
        }
        return out;
    }

    Py::Object coverage(const Py::Tuple& args)
    {
        PyObject* pyset;
        if (!PyArg_ParseTuple(args.ptr(), "O", &pyset)) {
            throw Py::Exception();
        }
        Py::List out;
        for (auto& c : Api::coverage(toSet(pyset))) {
            const char* how = c.coverage == Api::Coverage::Annotated ? "Annotated"
                : c.coverage == Api::Coverage::General              ? "General"
                                                                    : "None";
            auto solid = const_cast<App::DocumentObject*>(c.solid);
            out.append(Py::TupleN(Py::asObject(solid->getPyObject()), Py::String(c.face),
                                  Py::String(how)));
        }
        return out;
    }

    Py::Object advise(const Py::Tuple& args)
    {
        PyObject* pyfeat;
        const char* name = nullptr;
        if (!PyArg_ParseTuple(args.ptr(), "O|z", &pyfeat, &name)) {
            throw Py::Exception();
        }
        // What an annotation is on, its first side; or a Feature object
        auto feat = ElementReference::of(toObject(pyfeat));
        if (!feat) {
            throw Py::TypeError("an annotation with references, or a PMI::TolerancedFeature, "
                                "is expected");
        }
        Py::Dict res;
        Py::List chars;
        for (int c : Advisor::characteristics(feat)) {
            chars.append(Py::String(GeometricTolerance::CharacteristicEnums[c]));
        }
        res.setItem("characteristics", chars);
        if (name) {
            int c = -1;
            for (int i = 0; GeometricTolerance::CharacteristicEnums[i]; ++i) {
                if (std::string(GeometricTolerance::CharacteristicEnums[i]) == name) {
                    c = i;
                }
            }
            if (c < 0) {
                throw Py::ValueError(std::string("no characteristic ") + name);
            }
            Py::List zones;
            for (int z : Advisor::zoneShapes(feat, c)) {
                zones.append(Py::String(GeometricTolerance::ZoneShapeEnums[z]));
            }
            res.setItem("zoneShapes", zones);
            res.setItem("materialCondition", Py::Boolean(Advisor::materialCondition(feat, c)));
            res.setItem("datums", Py::Long(Advisor::datums(c)));
        }
        return res;
    }

    Py::Object stepExchange(const Py::Tuple& args)
    {
        if (!PyArg_ParseTuple(args.ptr(), "")) {
            throw Py::Exception();
        }
        const std::string& why = noStepExchange();
        return Py::TupleN(Py::Boolean(why.empty()), Py::String(why));
    }

    Py::Object findSet(const Py::Tuple& args)
    {
        PyObject* pypart;
        if (!PyArg_ParseTuple(args.ptr(), "O", &pypart)) {
            throw Py::Exception();
        }
        if (auto set = AnnotationSet::find(toObject(pypart))) {
            return Py::asObject(set->getPyObject());
        }
        return Py::None();
    }
};

PyObject* initModule()
{
    return Base::Interpreter().addModule(new Module);
}

/// Why the GD&T of STEP files is not read and written, empty when it is
std::string& noStepExchange()
{
    static std::string why;
    return why;
}

/** The GD&T of STEP files, read after their shapes and written into an export
 * (docs/GDandT.md sec 5.1, 5.2), is the module PMIStep's: it calls the OCCT fork's
 * GD&T extensions of XCAF by their C++ names, and is loaded only where the fork's
 * marker is found. Without it the rest of PMI works the same; an export of a part
 * with GD&T says the GD&T is not written, and an import with GD&T says it is not
 * read (ImportOCAF2::runPostImport).
 */
void loadStepExchange()
{
    std::string& why = noStepExchange();
    if (Part::occtPMIVersion() < 1) {
        why = "the OCCT libraries lack the fork's GD&T extensions of XCAF (TKXCAF's "
              "XCAFDoc_DimTolTool_PMI) that PMI's STEP exchange needs";
    }
    else {
        try {
            Base::Interpreter().runString("import PMIStep");
        }
        catch (const Base::Exception& e) {
            why = std::string("the module PMIStep did not load: ") + e.what();
        }
    }
    if (why.empty()) {
        return;
    }
    Base::Console().log("PMI: the GD&T of STEP files is not read or written -- %s\n",
                        why.c_str());
    Import::ExportOCAF2::addPostExport("PMI", [](const Import::PostExport& info) {
        std::set<App::Document*> docs;
        for (auto obj : info.objects) {
            if (obj && obj->isAttachedToDocument()) {
                docs.insert(obj->getDocument());
            }
        }
        for (auto doc : docs) {
            for (auto o : doc->getObjectsOfType(AnnotationSet::getClassTypeId())) {
                auto set = static_cast<AnnotationSet*>(o);
                auto part = set->getPart();
                if (part && !set->Group.getValues().empty()
                    && std::count(info.objects.begin(), info.objects.end(), part)) {
                    // The user's, not a log's, as the GD&T written is said
                    Base::Console().warning("PMI not written: %s of %s -- %s\n",
                                            set->Label.getValue(), part->Label.getValue(),
                                            noStepExchange().c_str());
                }
            }
        }
    });
}
}  // namespace PMI

PyMOD_INIT_FUNC(PMI)
{
    try {
        Base::Interpreter().runString("import Part");
    }
    catch (const Base::Exception& e) {
        PyErr_SetString(PyExc_ImportError, e.what());
        PyMOD_Return(nullptr);
    }
    PyObject* mod = PMI::initModule();

    // clang-format off
    PMI::Annotation          ::init();
    PMI::AnnotationSet       ::init();
    PMI::Callout             ::init();
    PMI::TolerancedFeature   ::init();
    PMI::Datum               ::init();
    PMI::DatumTarget         ::init();
    PMI::DatumReferenceFrame ::init();
    PMI::Dimension           ::init();
    PMI::GeometricTolerance  ::init();
    PMI::Note                ::init();
    PMI::View                ::init();
    PMI::Hole                ::init();
    // clang-format on

    // The GD&T of a STEP file, read after its shapes and written into one
    // exported (docs/GDandT.md sec 5.1, 5.2): where the OCCT libraries are the fork's
    PMI::loadStepExchange();

    // In a PartDesign Body, as its Elements group is: never solid, never its
    // tip. A body holding a set gives even a lone solid a solid body, which
    // is what the annotations' faces are named through (docs/GDandT.md sec 3)
    for (Base::Type type : {PMI::AnnotationSet::getClassTypeId(),
                            PMI::Annotation::getClassTypeId()}) {
        Part::BodyBase::allowType(type, "Annotation");
    }
    Part::BodyBase::requireSolidBody(PMI::AnnotationSet::getClassTypeId());

    // An annotation is made in this process, not of a worker's values
    // (docs/WorkerProcess.md sec 123): its drawing is not saved and did not
    // come with them, so that the 3D view kept the old number, and its plane
    // put in was taken for moved by hand
    App::WorkerRecompute::makeHere(PMI::Annotation::getClassTypeId());

    // A file from before the references were the annotations' own: each
    // annotation took over what its Feature objects held as it was restored,
    // and the objects go. Before anything else is told that the read is
    // over, the Gui's document included: what is open is the file as read,
    // one object for each annotation, and not a document edited
    App::GetApplication().signalFinishRestoreDocument.connect(
        [](const App::Document& doc) {
            if (doc.testStatus(App::Document::PartialDoc)) {
                return;
            }
            try {
                PMI::Api::dropUnusedFeatures(const_cast<App::Document&>(doc));
            }
            catch (const Base::Exception& e) {
                e.ReportException();
            }
        },
        fastsignals::at_front);

    Base::Console().Log("Loading PMI module... done\n");
    PyMOD_Return(mod);
}
