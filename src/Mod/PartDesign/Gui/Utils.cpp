/***************************************************************************
 *   Copyright (C) 2015 Alexander Golubev (Fat-Zer) <fatzer2@gmail.com>    *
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
#include <fastsignals/signal.h>

#ifndef _PreComp_
# include <QApplication>
# include <QPointer>
# include <QMessageBox>
# include <QAction>
# include <QActionGroup>
# include <QAbstractItemView>
# include <QAbstractSpinBox>
# include <QCheckBox>
# include <QComboBox>
# include <QLabel>
# include <QMenu>
# include <QRadioButton>
# include <QStyle>
# include <QStyleOptionButton>
# include <QTimer>
# include <QTreeWidget>
# include <Precision.hxx>
# include <gp_Pln.hxx>
# include <BRepAdaptor_Curve.hxx>
# include <BRepBndLib.hxx>
# include <Bnd_Box.hxx>
# include <TopoDS.hxx>
# include <functional>
#endif

#include <boost/algorithm/string/predicate.hpp>

#include <Base/Console.h>
#include <Base/Tools.h>
#include <Base/ExceptionSafeCall.h>
#include <App/Part.h>
#include <App/Origin.h>
#include <App/OriginFeature.h>
#include <App/DocumentObjectGroup.h>
#include <App/MappedElement.h>
#include <App/Link.h>
#include <App/MappedElement.h>
#include <Gui/Application.h>
#include <Gui/Control.h>
#include <Gui/Command.h>
#include <Gui/CommandT.h>
#include <Gui/Document.h>
#include <Gui/MainWindow.h>
#include <Gui/MDIView.h>
#include <Gui/OnViewValue.h>
#include <Gui/TaskView/TaskDialog.h>
#include <Gui/Inventor/Draggers/Gizmo.h>
#include <Gui/ViewProviderPart.h>
#include <Gui/View3DInventor.h>
#include <Gui/View3DInventorViewer.h>
#include <Gui/WaitCursor.h>
#include <Gui/ViewParams.h>

#include <Mod/Sketcher/App/SketchObject.h>

#include <Mod/Part/App/PartParams.h>
#include <Mod/Part/Gui/PartParams.h>
#include <Mod/PartDesign/App/Feature.h>
#include <Mod/PartDesign/App/Body.h>
#include <Mod/PartDesign/App/DatumCS.h>
#include <Mod/PartDesign/App/FeatureDressUp.h>
#include <Mod/PartDesign/App/Feature.h>
#include <Mod/PartDesign/App/FeatureSketchBased.h>
#include <Mod/PartDesign/App/FeatureBoolean.h>
#include <Mod/PartDesign/App/FeaturePrimitive.h>
#include <Mod/PartDesign/App/FeatureWrap.h>
#include <Mod/PartDesign/App/ShapeBinder.h>
#include <Mod/PartDesign/App/SolidBody.h>

#include "Utils.h"
#include "WorkflowManager.h"
#include "ViewProviderBody.h"
#include "TaskWrapParameters.h"
#include "ViewProviderAddSub.h"
#include "DlgActiveBody.h"
#include "ReferenceSelection.h"
#include "WorkflowManager.h"

namespace sp = std::placeholders;

FC_LOG_LEVEL_INIT("PartDesignGui",true,true)

//===========================================================================
// Helper for Body
//===========================================================================
using namespace Attacher;

namespace PartDesignGui {

bool setEdit(App::DocumentObject *obj, App::DocumentObject *container, const char *key, int mode) {
    if(!obj || !obj->getNameInDocument()) {
        FC_ERR("invalid object");
        return false;
    }
    if(!container) {
        if (std::strcmp(key, PDBODYKEY)==0) {
            container = getBodyFor(obj, false);
            if(!container) 
                return false;
        } else if (std::strcmp(key,PARTKEY)==0) {
            container = getPartFor(obj, false);
            if(!container)
                return false;
        }
    }
    auto *activeView = Gui::Application::Instance->activeView();
    if(!activeView)
        return false;

    App::DocumentObject *parent = 0;
    std::string subname;
    auto active = activeView->getActiveObject<App::DocumentObject*>(key,&parent,&subname);
    if(container && active!=container) {
        parent = obj;
        // the path is the active object's, not obj's (upstream 4a80af74f4)
        subname.clear();
    }
    else {
        subname += obj->getNameInDocument();
        subname += '.';
    }

    Gui::cmdGuiDocument(parent, std::ostringstream() << "setEdit("
                                                     << Gui::Command::getObjectCmd(parent)
                                                     << ", " << mode << ", " << Base::Tools::pythonLiteral(subname) << ")");
    return true;
}

/*!
 * \brief Return active body or show a warning message.
 * If \a autoActivate is true (the default) then if there is
 * only single body in the document it will be activated.
 * \param messageIfNot
 * \param autoActivate
 * \return Body
 */
PartDesign::Body *getBody(bool messageIfNot, bool autoActivate, bool assertModern,
        App::DocumentObject **topParent, std::string *subname)
{
    PartDesign::Body * activeBody = nullptr;
    Gui::MDIView *activeView = Gui::Application::Instance->activeView();

    if (activeView) {
        if (assertModern) {
            activeBody = activeView->getActiveObject<PartDesign::Body*>(PDBODYKEY,topParent,subname);
            auto doc = activeView->getAppDocument();

            if (!activeBody && autoActivate) {
                App::SubObjectT ref;
                for (auto & sel : Gui::Selection().getSelectionT(doc->getName(), Gui::ResolveMode::NoResolve)) {
                    auto objs = sel.getSubObjectList();
                    for (auto it = objs.begin(); it != objs.end(); ++it) {
                        auto linked = (*it)->getLinkedObject(true);
                        if (linked->isDerivedFrom(PartDesign::Body::getClassTypeId())) {
                            ref = App::SubObjectT(objs.begin(), it+1);
                            break;
                        }
                    }
                }

                if (ref.getObjectName().empty()) {
                    auto bodies = doc->getObjectsOfType<PartDesign::Body>();
                    if (bodies.size() == 1) {
                        auto parents = bodies[0]->getParents();
                        if (parents.size() == 1)
                            ref = App::SubObjectT(parents[0].first, parents[0].second.c_str());
                        else if (parents.empty())
                            ref = App::SubObjectT(bodies[0], "");
                    }
                }
                if (ref.getObjectName().size()) {
                    Gui::cmdGuiDocument(doc, std::ostringstream()
                            << "ActiveView.setActiveObject('" << PDBODYKEY << "',"
                            << ref.getObjectPython() << "," << Base::Tools::pythonLiteral(ref.getSubName()) << ")");
                    return activeView->getActiveObject<PartDesign::Body*>(PDBODYKEY,topParent,subname);
                }
            }
            if (!activeBody && messageIfNot) {
                DlgActiveBody dia(
                    Gui::getMainWindow(),
                    doc,
                    QObject::tr("In order to use PartDesign you need an active Body object in the document. "
                                "Please make one active (double click) or create one."
                                "\n\nIf you have a legacy document with PartDesign objects without Body, "
                                "use the migrate function in PartDesign to put them into a Body."
                        ));
                if (dia.exec() == QDialog::DialogCode::Accepted)
                    activeBody = dia.getActiveBody();
            }
        }
    }

    return activeBody;
}

PartDesign::Body *getBody(App::SubObjectT &sobjT, 
                          bool messageIfNot,
                          bool autoActivate,
                          bool assertModern)
{
    App::DocumentObject *topParent = nullptr;
    std::string parentSub;
    auto res = getBody(messageIfNot, autoActivate, assertModern, &topParent, &parentSub);
    if (res)
        sobjT = App::SubObjectT(topParent, parentSub.c_str());
    return res;
}

PartDesign::Body * makeBodyActive(App::DocumentObject *body, App::Document *doc,
                                  App::DocumentObject **topParent,
                                  std::string *subname)
{
    App::DocumentObject *parent = nullptr;
    std::string sub;

    for(auto &v : body->getParents()) {
        if(v.first->getDocument()!=doc)
            continue;
        if(parent) {
            body = nullptr;
            break;
        }
        parent = v.first;
        sub = v.second;
    }

    if(body) {
        auto _doc = parent?parent->getDocument():body->getDocument();
        Gui::cmdGuiDocument(_doc, std::stringstream()
                      << "ActiveView.setActiveObject('" << PDBODYKEY
                      << "'," << Gui::Command::getObjectCmd(parent?parent:body)
                      << "," << Base::Tools::pythonLiteral(sub) << ")");
        return Gui::Application::Instance->activeView()->
            getActiveObject<PartDesign::Body*>(PDBODYKEY,topParent,subname);
    }

    return dynamic_cast<PartDesign::Body*>(body);
}

void needActiveBodyError()
{
    QMessageBox::warning( Gui::getMainWindow(),
        QObject::tr("Active Body Required"),
        QObject::tr("To create a new PartDesign object, there must be "
                    "an active Body object in the document. Please make "
                    "one active (double click) or create a new Body.") );
}

PartDesign::Body * makeBody(App::Document *doc)
{
    // This is intended as a convenience when starting a new document.
    auto body = static_cast<PartDesign::Body*>(
            doc->addObject("PartDesign::Body", "Body"));
    if(body) {
        App::DocumentObject *topParent = nullptr;
        std::string topSubName;
        App::Part *actPart = PartDesignGui::getActivePart (&topParent, &topSubName);
        if (actPart) {
            actPart->addObject(body);
            topSubName += body->getNameInDocument();
            topSubName += ".";
        } else
            topParent = body;
        auto gdoc = Gui::Application::Instance->getDocument(doc);
        if (gdoc && gdoc->getActiveView())
            gdoc->getActiveView()->setActiveObject(topParent, PDBODYKEY, topSubName.c_str());
    }
    return body;
}

PartDesign::Body *getBodyFor(const App::DocumentObject* obj, bool messageIfNot,
                             bool autoActivate, bool assertModern,
                             App::DocumentObject **topParent, std::string *subname)
{
    if(!obj)
        return nullptr;

    PartDesign::Body * rv = getBody(/*messageIfNot =*/false, autoActivate, assertModern, topParent, subname);
    if (rv && rv->hasObject(obj))
        return rv;

    rv = PartDesign::Body::findBodyOf(obj);
    if (rv) {
        return rv;
    }

    if (messageIfNot){
        QMessageBox::warning(Gui::getMainWindow(), QObject::tr("Feature is not in a body"),
            QObject::tr("In order to use this feature it needs to belong to a body object in the document."));
    }

    return nullptr;
}

App::Part* getActivePart(App::DocumentObject **topParent, std::string *subname) {
    Gui::MDIView *activeView = Gui::Application::Instance->activeView();
    if ( activeView ) {
        auto part = activeView->getActiveObject<App::Part*> (PARTKEY,topParent,subname);
        // An active assembly takes new bodies the way an active part does
        // (upstream 62cbaf7336)
        if (!part)
            part = activeView->getActiveObject<App::Part*> (ASSEMBLYKEY,topParent,subname);
        return part;
    } else {
        return nullptr;
    }
}

App::Part* getPartFor(const App::DocumentObject* obj, bool messageIfNot) {

    if(!obj)
        return nullptr;

    PartDesign::Body* body = getBodyFor(obj, false);
    if(body)
        obj = body;

    //get the part
    for(App::Part* p : obj->getDocument()->getObjectsOfType<App::Part>()) {
        if(p->hasObject(obj)) {
            return p;
        }
    }

    if (messageIfNot){
        QMessageBox::warning(Gui::getMainWindow(), QObject::tr("Feature is not in a part"),
            QObject::tr("In order to use this feature it needs to belong to a part object in the document."));
    }

    return nullptr;
}

//static void buildDefaultPartAndBody(const App::Document* doc)
//{
//  // This adds both the base planes and the body
//    std::string PartName = doc->getUniqueObjectName("Part");
//    //// create a PartDesign Part for now, can be later any kind of Part or an empty one
//    Gui::Command::addModule(Gui::Command::Doc, "PartDesignGui");
//    Gui::Command::doCommand(Gui::Command::Doc, "App.activeDocument().Tip = App.activeDocument().addObject('App::Part','%s')", PartName.c_str());
//    Gui::Command::doCommand(Gui::Command::Doc, "PartDesignGui.setUpPart(App.activeDocument().%s)", PartName.c_str());
//    Gui::Command::doCommand(Gui::Command::Gui, "Gui.activeView().setActiveObject('Part',App.activeDocument().%s)", PartName.c_str());
//}


void fixSketchSupport (Sketcher::SketchObject* sketch)
{
    App::DocumentObject* support = sketch->Support.getValue();

    if (support)
        return; // Sketch is on a face of a solid, do nothing

    const App::Document* doc = sketch->getDocument();
    PartDesign::Body *body = getBodyFor(sketch, /*messageIfNot*/ false);
    if (!body) {
        THROWM(Base::RuntimeError, "Couldn't find body for the sketch");
    }

    // Get the Origin for the body
    App::Origin *origin = body->getOrigin (); // May throw by itself

    Base::Placement plm = sketch->Placement.getValue();
    Base::Vector3d pnt = plm.getPosition();

    // Currently we only handle positions that are parallel to the base planes
    Base::Rotation rot = plm.getRotation();
    Base::Vector3d sketchVector(0,0,1);
    rot.multVec(sketchVector, sketchVector);
    bool reverseSketch = (sketchVector.x + sketchVector.y + sketchVector.z) < 0.0 ;
    if (reverseSketch) sketchVector *= -1.0;

    App::Plane *plane =nullptr;

    if (sketchVector == Base::Vector3d(0,0,1))
        plane = origin->getXY ();
    else if (sketchVector == Base::Vector3d(0,1,0))
        plane = origin->getXZ ();
    else if (sketchVector == Base::Vector3d(1,0,0))
        plane = origin->getYZ ();
    else {
        THROWM(Base::ValueError, "Sketch plane cannot be migrated")
    }
    assert (plane);

    // Find the normal distance from origin to the sketch plane
    gp_Pln pln(gp_Pnt (pnt.x, pnt.y, pnt.z), gp_Dir(sketchVector.x, sketchVector.y, sketchVector.z));
    double offset = pln.Distance(gp_Pnt(0,0,0));
    // TODO Issue a message if sketch have coordinates offset inside the plain (2016-08-15, Fat-Zer)

    if (fabs(offset) < Precision::Confusion()) {
        // One of the base planes
        FCMD_OBJ_CMD(sketch,"Support = (" << Gui::Command::getObjectCmd(plane) << ",[''])");
        FCMD_OBJ_CMD(sketch,"MapReversed = " << (reverseSketch ? "True" : "False"));
        FCMD_OBJ_CMD(sketch,"MapMode = '" << Attacher::AttachEngine::getModeName(Attacher::mmFlatFace) << "'");

    } else {
        // Offset to base plane
        // Find out which direction we need to offset
        double a = sketchVector.GetAngle(pnt);
        if ((a < -M_PI_2) || (a > M_PI_2))
            offset *= -1.0;

        std::string Datum = doc->getUniqueObjectName("DatumPlane");
        FCMD_DOC_CMD(doc,"addObject('PartDesign::Plane','"<<Datum<<"')");
        auto obj = doc->getObject(Datum.c_str());
        FCMD_OBJ_CMD(obj,"Support = [(" << Gui::Command::getObjectCmd(plane) << ",'')]");
        FCMD_OBJ_CMD(obj,"MapMode = '" << AttachEngine::getModeName(Attacher::mmFlatFace) << "'");
        FCMD_OBJ_CMD(obj,"AttachmentOffset.Base.z = " << offset);
        FCMD_OBJ_CMD(body,"insertObject("<<Gui::Command::getObjectCmd(obj)<<','<<
                Gui::Command::getObjectCmd(sketch)<<")");
        FCMD_OBJ_CMD(sketch,"Support = (" << Gui::Command::getObjectCmd(obj) << ",[''])");
        FCMD_OBJ_CMD(sketch,"MapReversed = " <<  (reverseSketch ? "True" : "False"));
        FCMD_OBJ_CMD(sketch,"MapMode = '" << Attacher::AttachEngine::getModeName(Attacher::mmFlatFace) << "'");
    }
}

bool isPartDesignAwareObjecta (App::DocumentObject *obj, bool respectGroups = false ) {
    return (obj->isDerivedFrom( PartDesign::Feature::getClassTypeId () ) ||
            PartDesign::Body::isAllowed ( obj ) ||
            obj->isDerivedFrom ( PartDesign::Body::getClassTypeId () ) ||
            ( respectGroups && (
                                obj->hasExtension (App::GeoFeatureGroupExtension::getExtensionClassTypeId () ) ||
                                obj->hasExtension (App::GroupExtension::getExtensionClassTypeId () )
                               ) ) );
}

bool isAnyNonPartDesignLinksTo ( PartDesign::Feature *feature, bool respectGroups ) {
    App::Document *doc = feature->getDocument();

    for ( const auto & obj: doc->getObjects () ) {
         if ( !isPartDesignAwareObjecta ( obj, respectGroups ) ) {
             std::vector <App::Property *> properties;
             obj->getPropertyList ( properties );
             for (auto prop: properties ) {
                if ( prop->isDerivedFrom ( App::PropertyLink::getClassTypeId() ) ) {
                    if ( static_cast <App::PropertyLink *> ( prop )->getValue () == feature ) {
                        return true;
                    }
                } else if ( prop->isDerivedFrom ( App::PropertyLinkSub::getClassTypeId() ) ) {
                    if ( static_cast <App::PropertyLinkSub *> ( prop )->getValue () == feature ) {
                        return true;
                    }
                } else if ( prop->isDerivedFrom ( App::PropertyLinkList::getClassTypeId() ) ) {
                    auto values = static_cast <App::PropertyLinkList *> ( prop )->getValues ();
                    if ( std::find ( values.begin (), values.end (), feature ) != values.end() ) {
                        return true;
                    }
                } else if ( prop->isDerivedFrom ( App::PropertyLinkSubList::getClassTypeId() ) ) {
                    auto values = static_cast <App::PropertyLinkSubList *> ( prop )->getValues ();
                    if ( std::find ( values.begin (), values.end (), feature ) != values.end() ) {
                        return true;
                    }
                }
             }
         }
    }

    return false;
}

void relinkToBody (PartDesign::Feature *feature) {
    App::Document *doc = feature->getDocument();
    PartDesign::Body *body = PartDesign::Body::findBodyOf ( feature );

    if (!body) {
        THROWM(Base::RuntimeError, "Couldn't find body for the feature");
    }

    for ( const auto & obj: doc->getObjects () ) {
        if ( !isPartDesignAwareObjecta ( obj ) ) {
            std::vector <App::Property *> properties;
            obj->getPropertyList ( properties );
            for (auto prop: properties ) {
                std::string valueStr;
                if ( prop->isDerivedFrom ( App::PropertyLink::getClassTypeId() ) ) {
                    App::PropertyLink *propLink = static_cast <App::PropertyLink *> ( prop );
                    if ( propLink->getValue() != feature ) {
                        continue;
                    }
                    valueStr = Gui::Command::getObjectCmd(body);
                } else if ( prop->isDerivedFrom ( App::PropertyLinkSub::getClassTypeId() ) ) {
                    App::PropertyLinkSub *propLink = static_cast <App::PropertyLinkSub *> ( prop );
                    if ( propLink->getValue() != feature ) {
                        continue;
                    }
                    valueStr = buildLinkSubPythonStr ( body, propLink->getSubValues() );
                } else if ( prop->isDerivedFrom ( App::PropertyLinkList::getClassTypeId() ) ) {
                    App::PropertyLinkList *propLink = static_cast <App::PropertyLinkList *> ( prop );
                    std::vector <App::DocumentObject *> linkList = propLink->getValues ();
                    bool valueChanged=false;
                    for (auto & link : linkList ) {
                        if ( link == feature ) {
                            link = body;
                            valueChanged = true;
                        }
                    }
                    if ( valueChanged ) {
                        valueStr = buildLinkListPythonStr ( linkList );
                        // TODO Issue some message here due to it likely will break something
                        //     (2015-08-13, Fat-Zer)
                    }
                } else if ( prop->isDerivedFrom ( App::PropertyLinkSub::getClassTypeId() ) ) {
                    App::PropertyLinkSubList *propLink = static_cast <App::PropertyLinkSubList *> ( prop );
                    std::vector <App::DocumentObject *> linkList = propLink->getValues ();
                    bool valueChanged=false;
                    for (auto & link : linkList ) {
                        if ( link == feature ) {
                            link = body;
                            valueChanged = true;
                        }
                    }
                    if ( valueChanged ) {
                        valueStr = buildLinkSubListPythonStr ( linkList, propLink->getSubValues() );
                        // TODO Issue some message here due to it likely will break something
                        //     (2015-08-13, Fat-Zer)
                    }
                }

                if ( !valueStr.empty () && prop->hasName()) {
                    FCMD_OBJ_CMD(obj,prop->getName() << '=' << valueStr);
                }
            }
        }
    }
}

bool isFeatureMovable(App::DocumentObject* const feat)
{
    if (!feat)
        return false;

    if (feat->isDerivedFrom<PartDesign::Feature>()) {
        auto prim = static_cast<PartDesign::Feature*>(feat);
        App::DocumentObject* bf = prim->BaseFeature.getValue();
        if (bf)
            return false;
    }

    if (feat->isDerivedFrom<PartDesign::ProfileBased>()) {
        auto prim = static_cast<PartDesign::ProfileBased*>(feat);
        auto sk = prim->getVerifiedSketch(true);

        if (sk && !isFeatureMovable(sk))
            return false;

        if (auto prop = dynamic_cast<App::PropertyLinkSubList*>(prim->getPropertyByName("Sections"))) {
            if (std::any_of(prop->getValues().begin(), prop->getValues().end(), [](App::DocumentObject* obj){
                return !isFeatureMovable(obj);
            }))
                return false;
        }

        if (auto prop = dynamic_cast<App::PropertyLinkSub*>(prim->getPropertyByName("ReferenceAxis"))) {
            App::DocumentObject* axis = prop->getValue();
            if (axis && !isFeatureMovable(axis))
                return false;
        }

        if (auto prop = dynamic_cast<App::PropertyLinkSub*>(prim->getPropertyByName("Spine"))) {
            App::DocumentObject* spine = prop->getValue();
            if (spine && !isFeatureMovable(spine))
                return false;
        }

        if (auto prop = dynamic_cast<App::PropertyLinkSub*>(prim->getPropertyByName("AuxiliarySpine"))) {
            App::DocumentObject* auxSpine = prop->getValue();
            if (auxSpine && !isFeatureMovable(auxSpine))
                return false;
        }

    }

    if (feat->hasExtension(Part::AttachExtension::getExtensionClassTypeId())) {
        auto attachable = feat->getExtensionByType<Part::AttachExtension>();
        App::DocumentObject* support = attachable->AttachmentSupport.getValue();
        if (support && !support->isDerivedFrom<App::OriginFeature>())
            return false;
    }

    return true;
}

std::vector<App::DocumentObject*> collectMovableDependencies(std::vector<App::DocumentObject*>& features)
{
    std::set<App::DocumentObject*> unique_objs;

    for (auto const &feat : features)
    {

        // Get sketches and datums from profile based features
        if (feat->isDerivedFrom<PartDesign::ProfileBased>()) {
            auto prim = static_cast<PartDesign::ProfileBased*>(feat);
            Part::Part2DObject* sk = prim->getVerifiedSketch(true);
            if (sk) {
                unique_objs.insert(static_cast<App::DocumentObject*>(sk));
            }
            if (auto prop = dynamic_cast<App::PropertyLinkSubList*>(prim->getPropertyByName("Sections"))) {
                for (App::DocumentObject* obj : prop->getValues()) {
                    unique_objs.insert(obj);
                }
            }
            if (auto prop = dynamic_cast<App::PropertyLinkSub*>(prim->getPropertyByName("ReferenceAxis"))) {
                App::DocumentObject* axis = prop->getValue();
                if (axis && !axis->isDerivedFrom<App::OriginFeature>()){
                    unique_objs.insert(axis);
                }
            }
            if (auto prop = dynamic_cast<App::PropertyLinkSub*>(prim->getPropertyByName("Spine"))) {
                App::DocumentObject* axis = prop->getValue();
                if (axis && !axis->isDerivedFrom<App::OriginFeature>()){
                    unique_objs.insert(axis);
                }
            }
            if (auto prop = dynamic_cast<App::PropertyLinkSub*>(prim->getPropertyByName("AuxiliarySpine"))) {
                App::DocumentObject* axis = prop->getValue();
                if (axis && !axis->isDerivedFrom<App::OriginFeature>()){
                    unique_objs.insert(axis);
                }
            }
        }
    }

    std::vector<App::DocumentObject*> result;
    result.reserve(unique_objs.size());
    result.insert(result.begin(), unique_objs.begin(), unique_objs.end());

    return result;
}

void relinkToOrigin(App::DocumentObject* feat, PartDesign::Body* targetbody)
{
    if (feat->hasExtension(Part::AttachExtension::getExtensionClassTypeId())) {
        auto attachable = feat->getExtensionByType<Part::AttachExtension>();
        App::DocumentObject* support = attachable->AttachmentSupport.getValue();
        if (support && support->isDerivedFrom<App::OriginFeature>()) {
            auto originfeat = static_cast<App::OriginFeature*>(support);
            App::OriginFeature* targetOriginFeature = targetbody->getOrigin()->getOriginFeature(originfeat->Role.getValue());
            if (targetOriginFeature) {
                attachable->AttachmentSupport.setValue(static_cast<App::DocumentObject*>(targetOriginFeature), "");
            }
        }
    }
    else if (feat->isDerivedFrom<PartDesign::ProfileBased>()) {
        auto prim = static_cast<PartDesign::ProfileBased*>(feat);
        if (auto prop = dynamic_cast<App::PropertyLinkSub*>(prim->getPropertyByName("ReferenceAxis"))) {
            App::DocumentObject* axis = prop->getValue();
            if (axis && axis->isDerivedFrom<App::OriginFeature>()){
                auto originfeat = static_cast<App::OriginFeature*>(axis);
                App::OriginFeature* targetOriginFeature = targetbody->getOrigin()->getOriginFeature(originfeat->Role.getValue());
                if (targetOriginFeature) {
                    prop->setValue(static_cast<App::DocumentObject*>(targetOriginFeature), std::vector<std::string>(0));
                }
            }
        }
    }
}

PartDesign::Body *queryCommandOverride()
{
    if (Part::PartParams::getCommandOverride() == 0)
        return nullptr;

    PartDesign::Body * body = nullptr;
    auto sels = Gui::Selection().getSelection();
    if (sels.empty())
        body = PartDesignGui::getBody(false, false);
    else {
        for (auto & sel : sels) {
            body = PartDesign::Body::findBodyOf(sel.pObject);
            if (body)
                break;
        }
    }
    if (!body || Part::PartParams::getCommandOverride() == 1)
        return body;

    QMessageBox box(Gui::getMainWindow());
    box.setIcon(QMessageBox::Question);
    box.setWindowTitle(QObject::tr("PartDesign Command override"));
    if (sels.empty())
        box.setText(QObject::tr("You are invoking a non-PartDesign command while referecing a "
                                "PartDesign feature.\n\nDo you want to override this command with "
                                "an equivalent PartDesign command?"));
    else
        box.setText(QObject::tr("You are invoking a non-PartDesign command while having an active "
                                "PartDesign body.\n\nDo you want to override this command with an "
                                "equivalent PartDesign command?"));
    box.setStandardButtons(QMessageBox::Yes | QMessageBox::No);
    box.setDefaultButton(QMessageBox::Yes);
    box.setEscapeButton(QMessageBox::No);

    QCheckBox checkBox(QObject::tr("Remember the choice"));
    checkBox.blockSignals(true);
    box.addButton(&checkBox, QMessageBox::ResetRole); 
    int res = box.exec();
    if (checkBox.isChecked()) {
        QMessageBox::information(Gui::getMainWindow(),
                QObject::tr("PartDesign Command override"),
                QObject::tr("You can change your choice in 'Part design' preference page."));
        Part::PartParams::setCommandOverride(res == QMessageBox::Yes ? 1 : 0);
    }
    return res == QMessageBox::Yes ? body : nullptr;
}

class Monitor
{
    struct Connections {
        App::SubObjectT activeBodyT;
        PartDesign::Body *activeBody = nullptr;
        fastsignals::scoped_connection connChangedObject;
        fastsignals::scoped_connection connDeletedObject;

        void disconnect(const App::DocumentObject &obj)
        {
            if (activeBody == &obj) {
                activeBody = nullptr;
                activeBodyT = App::SubObjectT();
                connChangedObject.disconnect();
                connDeletedObject.disconnect();
            }
        }
    };

public:
    Monitor()
    {
        fitViewTimer.setSingleShot(true);
        QObject::connect(&fitViewTimer, &QTimer::timeout, [](){
            Gui::Application::Instance->commandManager().runCommandByName("Std_ViewFitSelection");
        });
        editTimer.setSingleShot(true);
        proxy.connect(&editTimer, SIGNAL(timeout()), &proxy, SLOT(onEditTimer()));

        connDeleteDocument = App::GetApplication().signalDeleteDocument.connect(
            [this](const App::Document &doc) {
                conns.erase(&doc);
                for (auto it=conns.begin(); it!=conns.end();) {
                    if (it->first == &doc
                            || (it->second.activeBody && it->second.activeBody->getDocument() == &doc))
                        it = conns.erase(it);
                    else
                        ++it;
                }
            });

        Gui::Application::Instance->signalHighlightObject.connect(
            [this](const Gui::ViewProviderDocumentObject &vp,
                   const Gui::HighlightMode &, 
                   bool set,
                   App::DocumentObject * parent,
                   const char *subname)
            {
                auto activeBody = Base::freecad_dynamic_cast<PartDesign::Body>(vp.getObject());
                if (!activeBody)
                    return;
                auto doc = parent ? parent->getDocument() : vp.getDocument()->getDocument();
                if (!set)
                    conns.erase(doc);
                else { 
                    auto &info = conns[doc];
                    info.connChangedObject = activeBody->getDocument()->signalChangedObject.connect(
                            std::bind(&Monitor::slotChangedObject, this, activeBody, sp::_1, sp::_2));

                    info.connDeletedObject = activeBody->getDocument()->signalDeletedObject.connect(
                            std::bind(&Connections::disconnect, &info, sp::_1));
                    if (parent)
                        info.activeBodyT = App::SubObjectT(parent, subname);
                    else
                        info.activeBodyT = App::SubObjectT(activeBody, "");
                    info.activeBody = activeBody;
                }
            });

        Gui::Application::Instance->signalInEdit.connect(
                std::bind(&Monitor::slotInEdit, this, sp::_1));

        Gui::Application::Instance->signalResetEdit.connect(
            [this](const Gui::ViewProviderDocumentObject &vp) {
                endEdit(vp.getObject());
            });

        Gui::Control().signalShowDialog.connect(
                std::bind(&Monitor::slotShowDialog, this, sp::_1, sp::_2));

        Gui::Control().signalRemoveDialog.connect(
            [this](QWidget *, std::vector<QWidget*> &contents, const Gui::TaskOwner &) {
                // the dialog's own, of those of the edits there may be
                for (auto it=contents.begin(); it!=contents.end(); ) {
                    auto found = std::find(taskWidgets.begin(), taskWidgets.end(), *it);
                    if (*it && found != taskWidgets.end()) {
                        (*it)->deleteLater();
                        taskWidgets.erase(found);
                        it = contents.erase(it);
                    } else
                        ++it;
                }
                taskWidgets.erase(std::remove(taskWidgets.begin(), taskWidgets.end(), nullptr),
                                  taskWidgets.end());
            });

    }

    void slotInEdit(const Gui::ViewProviderDocumentObject & vp)
    {
        // The document whose edit this is: another may be in edit too
        auto doc = Gui::Application::Instance->editDocument(
            [&vp](Gui::Document *editDoc) { return editDoc->isEditViewProvider(&vp); });
        if (!doc)
            return;
        enter(vp.getObject());
        auto view = Base::freecad_dynamic_cast<Gui::View3DInventor>(doc->getEditingView());
        // A served client's session has no window in it when the document
        // has none. The preview is the session's and needs no window; the
        // on-top display, which is a window's, finds none (findEditView).
        if (!view && !doc->editingViewer())
            return;

        Gui::ViewProviderDocumentObject *parentVp = nullptr;
        std::string subname;
        int mode = 0;
        doc->getInEdit(&parentVp, &subname, &mode);
        if (mode != Gui::ViewProvider::Default)
            return;

        App::DocumentObject *parent = parentVp ? parentVp->getObject() : nullptr;

        for(auto obj : vp.getObject()->getInList()) {
            if (obj->isDerivedFrom(PartDesign::FeatureWrap::getClassTypeId())) {
                auto wrap = static_cast<PartDesign::FeatureWrap*>(obj);
                if (wrap->WrapFeature.getValue() != vp.getObject())
                    return;
                if (parent) {
                    App::SubObjectT objT(parent, subname.c_str());
                    auto objs = objT.getSubObjectList();
                    auto it = objs.begin();
                    for (; it!=objs.end(); ++it) {
                        auto linked = (*it)->getLinkedObject(true);
                        if (linked->isDerivedFrom(PartDesign::Body::getClassTypeId()))
                            break;
                    }
                    if (it != objs.end()) {
                        subname = App::SubObjectT(objs.begin(), it+1).getSubName()
                            + wrap->getNameInDocument() + ".";
                    } else
                        parent = nullptr;
                }
                if (!parent) {
                    auto it = conns.find(doc->getDocument());
                    if (it != conns.end()) {
                        parent = it->second.activeBodyT.getObject();
                        if (parent)
                            subname = it->second.activeBodyT.getSubName()
                                        + wrap->getNameInDocument() + ".";
                    }
                }
                break;
            }
        }

        if (!parent)
            return;

        App::SubObjectT sobjT(parent, subname.c_str());
        auto objs = sobjT.getSubObjectList();
        for (auto it=objs.begin(); it!=objs.end(); ++it) {
            auto linked = (*it)->getLinkedObject(true);
            if (linked->isDerivedFrom(PartDesign::Body::getClassTypeId())) {
                connVisibilityChanged = 
                    static_cast<PartDesign::Body*>(linked)->signalSiblingVisibilityChanged.connect(
                        std::bind(&Monitor::slotVisibilityChanged, this, sp::_1));
                editBodyT = App::SubObjectT(objs.begin(), it+1);
                auto editObj = sobjT.getSubObject();
                editObjT = editObj;
                editOccurrenceT = sobjT;
                editView = view;
                editDoc = editBodyT.getDocument();
                if (hasEditCheckBox) {
                    if (editObj && editObj->isDerivedFrom(
                                PartDesign::FeaturePrimitive::getClassTypeId())) {
                        connPrimitiveMoved = static_cast<Part::Feature*>(
                                editObj)->Placement.signalChanged.connect(
                                    [this, objT = App::DocumentObjectT(editObj)](
                                            const App::Property &) {
                                        // this edit's preview, whichever is current
                                        enter(objT.getObject());
                                        if (this->editPreview)
                                            return;
                                        this->timerObjT = objT;
                                        this->editTimer.start(
                                                PartGui::PartParams::getEditRecomputeWait());
                                    });
                    }
                    if (PartGui::PartParams::getPreviewOnEdit()) {
                        auto vp = Base::freecad_dynamic_cast<ViewProviderAddSub>(
                                Gui::Application::Instance->getViewProvider(editObj));
                        if (vp) {
                            auto feat = Base::freecad_dynamic_cast<PartDesign::Feature>(editObj);
                            if (feat)
                                feat->setPauseRecompute(true);
                            editPreview = true;
                            vp->setPreviewDisplayMode(true, editOccurrenceT);
                        }
                    } else if (editObj && !editShownInSession)
                        editObj->Visibility.setValue(true);
                    if (wantEditOnTop())
                        showEditOnTop(true);
                }
                break;
            }
        }
    }

    /// Whether anything on the path of the edit down to its body is hidden:
    /// the top object, or an element of one container after another. The
    /// whole path, not the body alone.
    bool editPathHidden() const
    {
        auto objs = editBodyT.getSubObjectList();
        if (objs.empty())
            return false;
        App::DocumentObject *parent = objs.front();
        if (!parent->Visibility.getValue())
            return true;
        for (auto obj : objs) {
            int vis = parent->isElementVisible(obj->getNameInDocument());
            if (vis == 0 || (vis<0 && !obj->Visibility.getValue()))
                return true;
            parent = obj;
        }
        return false;
    }

    /// Whether the view of the edit shows something on top
    /// (docs/HandsOnQueue.md entry 108, as ruled): "When visible follow the
    /// control in edit panel. If preview is on, show on top, else show
    /// normal. If hidden, then always shown on top" -- the control being the
    /// panel's "Show preview". With the path hidden there is nothing else to
    /// see the edit by; with it shown the base is drawn on top with its
    /// preview, see-through, and without a preview the feature is drawn in
    /// its place like any other. (There was a "Show on top" check box for
    /// the first case, and Part/EditOnTop behind it: gone from the panel,
    /// the setting no longer read.)
    bool wantEditOnTop() const
    {
        return editPreview || editPathHidden();
    }

    void slotVisibilityChanged(const std::deque<App::DocumentObject*> &siblings)
    {
        // which sibling is on top follows the one that is shown: only where
        // something is on top at all
        if (editOnTopT.getObjectName().empty())
            return;
        auto feat = editObjT.getObject();
        if (!feat)
            return;
        for (auto obj : siblings) {
            if (obj == feat) {
                showEditOnTop(true, siblings);
                break;
            }
        }
    }

    void slotShowDialog(QWidget *parent, std::vector<QWidget*> &contents) {
        auto doc = Gui::Application::Instance->editDocument();
        if (!doc)
            return;
        Gui::ViewProviderDocumentObject *parentVp = nullptr;
        std::string subname;
        doc->getInEdit(&parentVp, &subname);
        if (!parentVp)
            return;
        App::SubObjectT sobjT(parentVp->getObject(), subname.c_str());
        auto editObj = sobjT.getSubObject();
        if (!editObj)
            return;
        for (auto obj : editObj->getInList()) {
            if (obj && !obj->isDerivedFrom(PartDesign::FeatureWrap::getClassTypeId()))
                continue;
            auto wrap = static_cast<PartDesign::FeatureWrap*>(obj);
            auto wrapVp = Base::freecad_dynamic_cast<ViewProviderWrap>(
                    Gui::Application::Instance->getViewProvider(wrap));
            if (wrapVp) {
                QWidget *taskWidget = new TaskWrapParameters(wrapVp, parent);
                taskWidgets.emplace_back(taskWidget);
                contents.insert(contents.begin(), taskWidget);
            }
            break;
        }
    }

    Gui::View3DInventor *findEditView()
    {
        auto doc = Gui::Application::Instance->getDocument(editDoc.getDocument());
        if (doc && editView) {
            for (auto view : doc->getViews()) {
                if (view == editView) 
                    return editView;
            }
        }
        return nullptr;
    }

    void showEditOnTop(bool enable, const std::deque<App::DocumentObject *> &siblings = {})
    {
        auto view = findEditView();
        if (!view)
            return;

        App::SubObjectT objT;
        if (enable) {
            auto obj = editBodyT.getSubObject();
            auto body = Base::freecad_dynamic_cast<PartDesign::Body>(
                    obj ? obj->getLinkedObject(true) : nullptr);
            if (body) {
                for (auto feat : siblings.size() ? siblings : body->getSiblings(editObjT.getObject())) {
                    if (feat->Visibility.getValue()) {
                        std::string subname;
                        subname = editBodyT.getSubName() + feat->getNameInDocument() + ".";
                        objT = App::SubObjectT(editBodyT.getObject(), subname.c_str());
                    }
                }
            }
            // What is swapped in the session's views is not swapped in the
            // document, so the visible sibling is not what this view shows.
            // With the preview the view shows the base in the feature's
            // place; without, the feature in edit, whichever the document
            // shows.
            auto vp = Base::freecad_dynamic_cast<ViewProviderAddSub>(
                    Gui::Application::Instance->getViewProvider(editObjT.getObject()));
            if (vp && vp->isPreviewInSession()) {
                if (editShownInSession || objT.getSubObject() == editObjT.getObject())
                    objT = vp->previewBaseOccurrence();
            }
            else if (editShownInSession)
                objT = editOccurrenceT;
        }
        if (objT == editOnTopT)
            return;

        if (editOnTopT.getObjectName().size()) {
            view->getViewer()->checkGroupOnTop(
                    Gui::SelectionChanges(
                        Gui::SelectionChanges::RmvSelection,
                        editOnTopT.getDocumentName().c_str(),
                        editOnTopT.getObjectName().c_str(),
                        editOnTopT.getSubName().c_str()), true);
        }
        view->getViewer()->checkGroupOnTop(
                Gui::SelectionChanges(
                    Gui::SelectionChanges::AddSelection,
                    objT.getDocumentName().c_str(),
                    objT.getObjectName().c_str(),
                    objT.getSubName().c_str()), true);
        editOnTopT = objT;
    }

    void resetEdit()
    {
        connPrimitiveMoved.disconnect();
        connVisibilityChanged.disconnect();
        auto editObj = editObjT.getObject();
        auto vp = Base::freecad_dynamic_cast<ViewProviderAddSub>(
                Gui::Application::Instance->getViewProvider(editObj));
        if (vp) {
            auto feat = Base::freecad_dynamic_cast<PartDesign::Feature>(editObj);
            if (feat) {
                const bool wasPaused = feat->isRecomputePaused();
                feat->setPauseRecompute(false);
                // The preview paused the feature's own recompute, and
                // un-pausing only touches it. The panel's OK recomputes
                // after this and its Cancel has already rolled the change
                // back -- both run inside TaskView's accept/reject, which
                // marks the dialog. Any other way out of the edit (Esc in
                // a view, a served client leaving it, a script's
                // resetEdit) closed the dialog without either and keeps
                // the change, as upstream does, where nothing is paused:
                // so the feature is made now rather than left touched
                // with its pre-edit shape on screen.
                auto dlg = Gui::Control().activeDialog();
                const bool viaDialog =
                    dlg && dlg->property("taskview_accept_or_reject").isValid();
                if (wasPaused && !viaDialog && feat->isTouched()) {
                    Gui::WaitCursor cursor;
                    feat->recomputeFeature(true);
                }
            }
            vp->setPreviewDisplayMode(false);
            if (hideEditObject)
                vp->Visibility.setValue(false);
        }

        for (auto & objs : visibleFeatures) {
            for (auto & objT : objs) {
                auto obj = objT.getObject();
                if (obj) {
                    obj->Visibility.setValue(true);
                    break;
                }
            }
        }
        if (onTopUserObjs.size()) {
            auto view = findEditView();
            if (view) {
                for (auto &v : onTopUserObjs) {
                    const App::SubObjectT &objT = v.first;
                    bool ontop = view->getViewer()->isInGroupOnTop(objT);
                    if (v.second == ontop)
                        continue;
                    view->getViewer()->checkGroupOnTop(
                        Gui::SelectionChanges(
                            v.second ? Gui::SelectionChanges::AddSelection
                                     : Gui::SelectionChanges::RmvSelection,
                            objT.getDocumentName().c_str(),
                            objT.getObjectName().c_str(),
                            objT.getSubName().c_str()), true);
                }
            }
            onTopUserObjs.clear();
        }
        visibleFeatures.clear();
        showEditOnTop(false);
        editOnTopT = App::SubObjectT();
        editBodyT = App::SubObjectT();
        editOccurrenceT = App::SubObjectT();
        editShownInSession = false;
        editView = nullptr;
        hasEditCheckBox = false;
        editPreview = false;
    }

    void slotChangedObject(PartDesign::Body *activeBody,
                           const App::DocumentObject &object,
                           const App::Property &prop)
    {
        if (Part::PartParams::getEnableWrapFeature() == 0)
            return;
        if (!activeBody|| activeBody->getDocument() != object.getDocument()
                       || !prop.isDerivedFrom(App::PropertyLinkBase::getClassTypeId()))
            return;
        auto type = object.getTypeId();
        if (!type.isDerivedFrom(Part::Feature::getClassTypeId())
                || type.isDerivedFrom(PartDesign::Body::getClassTypeId())
                || PartDesign::Body::isAllowed(type)
                || object.hasExtension(App::LinkBaseExtension::getExtensionClassTypeId()))
            return;

        if (App::GeoFeatureGroupExtension::getGroupOfObject(&object))
            return;

        // The current criteria of triggering wrap feature is quite
        // restrictive. The feature must contain only links that are inside the
        // active body.
        auto link = static_cast<const App::PropertyLinkBase*>(&prop);
        bool found = false;
        for (auto obj : link->linkedObjects()) {
            if (PartDesign::Body::findBodyOf(obj) != activeBody)
                return;
            else
                found = true;
        }
        if (!found)
            return;

        for (auto obj : object.getOutList()) {
            if (PartDesign::Body::findBodyOf(obj) != activeBody)
                return;
        }

        // Check if the object has been wrapped before
        for (auto parent : object.getInList()) {
            if (parent->isDerivedFrom(PartDesign::FeatureWrap::getClassTypeId()))
                return;
        }

        if (Part::PartParams::getEnableWrapFeature() > 1) {
            QMessageBox box(Gui::getMainWindow());
            box.setIcon(QMessageBox::Question);
            box.setWindowTitle(QObject::tr("PartDesign feature wrap"));
            box.setText(QObject::tr("You are referencing a PartDesign feature in a non-PartDesign "
                                    "object.\n\nDo you want to incorporate this object into PartDesign "
                                    "body using a wrap feature?"));
            box.setStandardButtons(QMessageBox::Yes | QMessageBox::No);
            box.setDefaultButton(QMessageBox::Yes);
            box.setEscapeButton(QMessageBox::No);

            QCheckBox checkBox(QObject::tr("Remember the choice"));
            checkBox.blockSignals(true);
            box.addButton(&checkBox, QMessageBox::ResetRole); 
            int res = box.exec();
            if (checkBox.isChecked()) {
                QMessageBox::information(Gui::getMainWindow(),
                        QObject::tr("PartDesign feature wrap"),
                        QObject::tr("You can change your choice in 'Part design' preference page."));
                Part::PartParams::setEnableWrapFeature(res == QMessageBox::Yes ? 1 : 0);
            }
            if (res != QMessageBox::Yes)
                return;
        }
        try {
            auto wrap = static_cast<PartDesign::FeatureWrap*>(
                    activeBody->newObjectAt("PartDesign::FeatureWrap",
                                            "Wrap",
                                            link->linkedObjects(),
                                            false));
            wrap->Label.setValue(object.Label.getValue());
            wrap->WrapFeature.setValue(const_cast<App::DocumentObject*>(&object));

            Gui::Selection().clearSelection();
            auto it = conns.find(App::GetApplication().getActiveDocument());
            if (it != conns.end()) {
                auto body = Base::freecad_dynamic_cast<PartDesign::Body>(
                        it->second.activeBodyT.getSubObject());
                if (body == activeBody) {
                    Gui::Selection().addSelection(it->second.activeBodyT.getChild(wrap));
                    return;
                }
            }
            Gui::Selection().addSelection(App::SubObjectT(wrap, ""));
        } catch (Base::Exception &e) {
            e.ReportException();
        }
    }

    /** Show the feature about to be edited in place of whatever the body
     * shows, in the views of the edit only.
     *
     * The same swap beforeEdit writes into Visibility below -- the other
     * visible solid features hidden, this one shown -- as entries of each
     * session view's own visibility table (Gui::Document::
     * setEditVisibility), for the one occurrence being edited. Nothing is
     * written to the document and nothing has to be put back: the entries
     * end with the session. False when the views cannot take them
     * (render-cache modes 0-2), or the occurrence is not known.
     */
    bool beforeEditInSession(PartDesign::Body *body, App::DocumentObject *editingObj)
    {
        auto gdoc = Gui::Application::Instance->editDocumentOf(editingObj);
        if (!gdoc || !gdoc->canSetEditVisibility())
            return false;
        Gui::ViewProviderDocumentObject *parentVp = nullptr;
        std::string subname;
        gdoc->getInEdit(&parentVp, &subname);
        if (!parentVp)
            return false;
        App::SubObjectT occurrence(parentVp->getObject(), subname.c_str());
        if (occurrence.getSubObject() != editingObj)
            return false;
        const App::SubObjectT bodyT = occurrence.getParent();
        auto entry = [&](App::DocumentObject *obj, bool visible) {
            const App::SubObjectT objT = bodyT.getChild(obj);
            return gdoc->setEditVisibility(EditSwaps, objT.getObject(),
                                           objT.getSubName().c_str(), visible ? 1 : 0);
        };
        if (!entry(editingObj, true))
            return false;
        if (body->isSolidFeature(editingObj)) {
            for (auto obj : body->Group.getValues()) {
                if (obj == editingObj
                        || !obj->Visibility.getValue()
                        || !obj->isDerivedFrom(PartDesign::Feature::getClassTypeId())
                        || !body->isSolidFeature(obj))
                    continue;
                entry(obj, false);
            }
        }
        return true;
    }

    void beforeEdit(App::DocumentObject *editingObj)
    {
        auto body = PartDesign::Body::findBodyOf(editingObj);
        if (!body)
            return;
        enter(editingObj);
        visibleFeatures.clear();
        hideEditObject = false;
        editShownInSession = beforeEditInSession(body, editingObj);
        if (editShownInSession)
            return;
        hideEditObject = !editingObj->Visibility.getValue();
        if (!body->isSolidFeature(editingObj)) {
            editingObj->Visibility.setValue(true);
            return;
        }
        for (auto obj : body->Group.getValues()) {
            if (!obj->Visibility.getValue()
                    || !obj->isDerivedFrom(PartDesign::Feature::getClassTypeId())
                    || !body->isSolidFeature(obj))
                continue;
            visibleFeatures.emplace_back();
            auto & objs = visibleFeatures.back();
            auto siblings = body->getSiblings(obj);
            objs.reserve(siblings.size());
            for (auto it = siblings.begin(); it != siblings.end(); ++it) {
                auto sibling = *it;
                if (!objs.empty())
                    objs.emplace_back(sibling);
                else if (sibling == obj) {
                    for (auto it2 = it; ;--it2) {
                        objs.emplace_back(*it2);
                        if (it2 == siblings.begin())
                            break;
                    }
                }
            }
            if (obj != editingObj)
                obj->Visibility.setValue(false);
        }
        editingObj->Visibility.setValue(true);
    }

    enum ShowOnTopMode
    {
        OnTopHide,
        OnTopShow,
        OnTopHighlight,
        OnTopSelect,
        OnTopAddSelect,
        OnTopRemoveSelect,
    };
    void showObjectOnTop(App::SubObjectT objT, ShowOnTopMode mode)
    {
        auto view = findEditView();
        if (!view)
            return;
        auto obj = objT.getObject();
        if (!obj)
            return;
        auto sobj = objT.getSubObject();
        if (!sobj || obj == editOnTopT.getSubObject())
            return;
        if (obj == sobj) {
            App::SubObjectT sobjT(editBodyT.getObject(),
                    (editBodyT.getSubNameNoElement() 
                     + objT.getObjectName() + "." + objT.getSubName()).c_str());
            if (sobjT.getSubObject() == obj)
                objT = std::move(sobjT);
        }
        switch(mode) {
        case OnTopSelect:
            Gui::Selection().selStackPush();
            Gui::Selection().clearSelection();
            // fall through
        case OnTopAddSelect: {
            bool ontop = Gui::ViewParams::getShowSelectionOnTop();
            if (!ontop)
                Gui::ViewParams::setShowSelectionOnTop(true);
            Gui::Selection().addSelection(objT);
            if (!ontop)
                Gui::ViewParams::setShowSelectionOnTop(false);
            if (mode == OnTopSelect)
                Gui::Selection().selStackPush();
            return;
        }
        case OnTopRemoveSelect:
            Gui::Selection().rmvSelection(objT);
            return;
        case OnTopHighlight:
            Gui::Selection().setPreselect(
                    objT.getDocumentName().c_str(),
                    objT.getObjectName().c_str(),
                    objT.getSubName().c_str(),
                    0,0,0,
                    Gui::SelectionChanges::MsgSource::TreeView,true);
            return;
        default:
            break;
        }

        bool ontop = view->getViewer()->isInGroupOnTop(objT);
        onTopUserObjs.emplace(objT, ontop);
        bool enable = mode == OnTopShow;
        if (ontop != enable) {
            view->getViewer()->checkGroupOnTop(
                Gui::SelectionChanges(
                    enable ? Gui::SelectionChanges::AddSelection
                           : Gui::SelectionChanges::RmvSelection,
                    objT), true);
        }
    }

    App::SubObjectT importExternalObject(const App::SubObjectT &feature,
                                         bool report,
                                         bool wholeObject,
                                         bool noSubElement)
    {
        try {
            App::SubObjectT editObjT = this->editBodyT;
            PartDesign::Body *body = Base::freecad_dynamic_cast<PartDesign::Body>(
                    editObjT.getSubObject());
            if (!body) {
                auto it = conns.find(App::GetApplication().getActiveDocument());
                PartDesign::Body *body = nullptr;
                if (it != conns.end())
                    body = Base::freecad_dynamic_cast<PartDesign::Body>(
                            it->second.activeBodyT.getSubObject());
                if (!body) {
                    if (!report)
                        FC_THROWM(Base::RuntimeError, "No active body found");
                    QMessageBox::critical(Gui::getMainWindow(),
                            QObject::tr("Failed to import external object"),
                            QObject::tr("No active body found"));
                    return App::SubObjectT();
                }
                editObjT = it->second.activeBodyT;
            }
            return PartDesign::SubShapeBinder::import(feature, editObjT, wholeObject, noSubElement, true);
        } catch (Base::Exception & e) {
            if (!report)
                throw;
            QMessageBox::critical(Gui::getMainWindow(),
                    QObject::tr("Failed to import external object"),
                    QString::fromUtf8(e.what()));
            return App::SubObjectT();
        }
    }

    bool importExternalObjects(App::PropertyLinkSub &prop,
                               std::vector<App::SubObjectT> _sobjs,
                               bool report)
    {
        try {
            if (!prop.getName() || !prop.getName()[0])
                FC_THROWM(Base::RuntimeError, "Invalid property");
            auto editObj = Base::freecad_dynamic_cast<App::DocumentObject>(prop.getContainer());
            if (!editObj)
                FC_THROWM(Base::RuntimeError, "Editing object not found");
            auto body = PartDesign::Body::findBodyOf(editObj);
            if (!body)
                FC_THROWM(Base::RuntimeError, "No body for editing object: " << editObj->getNameInDocument());
            std::map<App::DocumentObject*, std::vector<std::string>> links;
            std::vector<App::SubObjectT> sobjs;
            auto docName = editObj->getDocument()->getName();
            auto inList = editObj->getInListEx(true);
            for (auto sobjT : _sobjs) {
                auto sobj = sobjT.getSubObject();
                if (sobj == editObj)
                    continue;
                if (!sobj)
                    FC_THROWM(Base::RuntimeError, "Object not found: " << sobjT.getSubObjectFullName(docName));
                if (inList.count(sobj)) {
                    // The solid body of the edited feature's solid: the
                    // element of the feature before, which is what the solid
                    // body makes of the reference (SolidBody::keepOutOfItself()).
                    // Turned here, for a face beside one turned already to be
                    // of the same object.
                    auto solid = Base::freecad_dynamic_cast<PartDesign::SolidBody>(sobj);
                    std::string element = sobjT.getOldElementName();
                    auto turned = solid ? solid->referenceFrom(editObj, element) : nullptr;
                    if (!turned || turned == solid)
                        FC_THROWM(Base::RuntimeError, "Cyclic dependency on object " << sobjT.getSubObjectFullName(docName));
                    sobjT = App::SubObjectT(turned, element.c_str());
                    sobj = turned;
                }
                sobjT.normalized();
                // Make sure that if a subelement is chosen for some object,
                // we exclude whole object reference for that object.
                auto &subs = links[sobj];
                std::string element = sobjT.getOldElementName();
                // Once each, also where two picks turned into the same element
                if (std::find(subs.begin(), subs.end(), element) != subs.end())
                    continue;
                if (element.size()) {
                    if (subs.size() == 1 && subs.front().empty()) {
                        subs.clear();
                        auto it = std::find_if(sobjs.begin(), sobjs.end(),
                            [sobj](const App::SubObjectT &s) { return s.getSubObject() == sobj; });
                        if (it != sobjs.end())
                            sobjs.erase(it);
                    }
                } else if (subs.size() > 0)
                    continue;
                subs.push_back(std::move(element));
                sobjs.push_back(sobjT);
            }

            int import = 0;
            App::DocumentObject *obj = nullptr;
            std::vector<std::string> subs;
            for (const auto &sobjT : sobjs) {
                auto sobj = sobjT.getSubObject();
                if (PartDesign::Body::findBodyOf(sobj) != body) {
                    import = 1;
                    break;
                }
                if (!obj)
                    obj = sobj;
                else if (obj != sobj) {
                    if (!import)
                        import = -1;
                    break;
                }
                subs.push_back(sobjT.getOldElementName());
            }
            if (!import) {
                if (subs.empty())
                    subs.emplace_back();
                if (obj == prop.getValue() && prop.getSubValues() == subs)
                    return false;
                prop.setValue(obj, std::move(subs));
                return true;
            }

            Part::SubShapeBinder *binder = nullptr;
            std::string binderName(editObj->getNameInDocument());
            binderName += "_";
            binderName += prop.getName();
            // Try to get the binder that is specifically created for the given property
            for (auto obj : body->Group.getValues()) {
                if (auto bd = Base::freecad_dynamic_cast<Part::SubShapeBinder>(obj)) {
                    if (boost::starts_with(bd->getNameInDocument(), binderName)) {
                        binder = bd;
                        break;
                    }
                }
            }
            if (!binder) {
                auto res = QMessageBox::Yes;
                if (report && import < 0)
                    res = QMessageBox::question(Gui::getMainWindow(),
                            QObject::tr("Shape Binding"),
                            QObject::tr("You are referencing shape elements from multiple objects.\n\n"
                                "Do you want to create a shape binder to merge these shape elements?\n\n"
                                "Say 'No' to clear the reference before using the current selection."),
                            QMessageBox::Yes|QMessageBox::No|QMessageBox::Abort);
                if (res == QMessageBox::Abort)
                    return false;
                if (res == QMessageBox::Yes) {
                    binder = Base::freecad_dynamic_cast<Part::SubShapeBinder>(
                            body->getDocument()->addObject("PartDesign::SubShapeBinder", binderName.c_str()));
                    body->addObject(binder);
                } else {
                    App::DocumentObject *linkObj = nullptr;
                    std::vector<std::string> subs;
                    for (const auto &sobjT : sobjs) {
                        auto obj = sobjT.getSubObject();
                        if (!obj)
                            FC_THROWM(Base::RuntimeError, "Object not found: " << sobjT.getSubObjectFullName(docName));
                        if (linkObj == obj || (!linkObj && obj != prop.getValue())) {
                            linkObj = obj;
                            subs.push_back(sobjT.getOldElementName());
                        }
                    }
                    if (linkObj) {
                        prop.setValue(linkObj, std::move(subs));
                        return true;
                    }
                    return false;
                }
            }

            links.clear();
            for (const auto &sobjT : sobjs) {
                auto obj = sobjT.getSubObject();
                if (!obj)
                    FC_THROWM(Base::RuntimeError, "Object not found: " << sobjT.getSubObjectFullName(docName));
                if (obj == binder)
                    FC_THROWM(Base::RuntimeError, "Please select the original bound shape");
                links[obj].push_back(sobjT.getSubName());
            }
            binder->setLinks(std::move(links), true);
            prop.setValue(binder);
            return true;
        } catch (Base::Exception & e) {
            if (!report)
                throw;
            QMessageBox::critical(Gui::getMainWindow(),
                    QObject::tr("Failed to import external object"),
                    QString::fromUtf8(e.what()));
            return false;
        }
    }

    QGridLayout *addCheckBox(Gui::ViewProviderDocumentObject *vp, QWidget * parent, int index = 0);
    
public:
    std::map<const App::Document*, Connections> conns;
    fastsignals::scoped_connection connDeleteDocument;
    fastsignals::scoped_connection connVisibilityChanged;
    fastsignals::scoped_connection connPrimitiveMoved;
    App::DocumentObjectT editObjT;
    /// The feature in edit as an occurrence: the top-level object and the
    /// path down to it, which is what a view's visibility table names
    App::SubObjectT editOccurrenceT;
    App::SubObjectT editBodyT;
    App::DocumentT editDoc;
    App::SubObjectT editOnTopT;
    std::map<App::SubObjectT, bool> onTopUserObjs;
    
    Gui::View3DInventor *editView = nullptr;
    /// The wrap panels added to the dialogs shown, one an edit
    std::vector<QPointer<QWidget>> taskWidgets;
    /// The panel's "Show preview" box: the edit's menu shows the same switch
    /// (docs/OnViewValueEditing.md 8.6 a, the reporter 2026-10-19 09:34:
    /// "show preview should behave the same as the task panel")
    QPointer<QCheckBox> previewBox;

    MonitorProxy proxy;
    QTimer editTimer;
    QTimer fitViewTimer;
    bool hasEditCheckBox = false;
    bool editPreview = false;

    std::vector<std::vector<App::DocumentObjectT> > visibleFeatures;
    bool hideEditObject = false;
    /// Whether beforeEdit showed the feature through the session's views
    /// rather than by Visibility
    bool editShownInSession = false;
    /// Whose these entries are among the session's (Gui::EditingRoot::
    /// setVisibilitySwaps). Between two owners naming the same occurrence
    /// the earlier name decides, and the preview's -- which hides the
    /// feature this shows -- has to: keep this one after "PartDesign.Preview".
    static constexpr const char *EditSwaps = "PartDesign.Shown";

    /// The object whose edit the state above is
    App::DocumentObjectT editKeyT;
    /// What the edit timer recomputes when it fires: the object of the
    /// edit that started it, not whichever edit is current then
    App::DocumentObjectT timerObjT;

    /// The state above that is one edit's. With several edits at once, one
    /// per view (docs/MultiViewEdit.md sec 12.12), each edit's is kept here
    /// while another's is the current one, and brought back to act on it:
    /// the end of one edit un-pauses its own feature, not the newest's.
    struct EditState
    {
        App::DocumentObjectT editKeyT;
        fastsignals::scoped_connection connVisibilityChanged;
        fastsignals::scoped_connection connPrimitiveMoved;
        App::DocumentObjectT editObjT;
        App::SubObjectT editOccurrenceT;
        App::SubObjectT editBodyT;
        App::DocumentT editDoc;
        App::SubObjectT editOnTopT;
        std::map<App::SubObjectT, bool> onTopUserObjs;
        Gui::View3DInventor *editView = nullptr;
        QPointer<QCheckBox> previewBox;
        bool hasEditCheckBox = false;
        bool editPreview = false;
        std::vector<std::vector<App::DocumentObjectT> > visibleFeatures;
        bool hideEditObject = false;
        bool editShownInSession = false;
    };
    /// The edits kept aside, the newest last
    std::vector<EditState> otherEdits;

    void swapState(EditState &s)
    {
        using std::swap;
        swap(editKeyT, s.editKeyT);
        swap(connVisibilityChanged, s.connVisibilityChanged);
        swap(connPrimitiveMoved, s.connPrimitiveMoved);
        swap(editObjT, s.editObjT);
        swap(editOccurrenceT, s.editOccurrenceT);
        swap(editBodyT, s.editBodyT);
        swap(editDoc, s.editDoc);
        swap(editOnTopT, s.editOnTopT);
        swap(onTopUserObjs, s.onTopUserObjs);
        swap(editView, s.editView);
        swap(previewBox, s.previewBox);
        swap(hasEditCheckBox, s.hasEditCheckBox);
        swap(editPreview, s.editPreview);
        swap(visibleFeatures, s.visibleFeatures);
        swap(hideEditObject, s.hideEditObject);
        swap(editShownInSession, s.editShownInSession);
    }

    /// Makes \a obj's edit the current one: the current, another's, kept
    /// aside; \a obj's brought back if it was kept; a new one started from
    /// nothing
    void enter(const App::DocumentObject *obj)
    {
        if (!obj || editKeyT.getObject() == obj)
            return;
        // an edit whose object is gone has nothing left to act on
        otherEdits.erase(std::remove_if(otherEdits.begin(), otherEdits.end(),
                                        [](const EditState &s) {
                                            return !s.editKeyT.getObject();
                                        }),
                         otherEdits.end());
        EditState state;
        auto it = std::find_if(otherEdits.begin(), otherEdits.end(),
                               [obj](const EditState &s) { return s.editKeyT.getObject() == obj; });
        if (it != otherEdits.end()) {
            state = std::move(*it);
            otherEdits.erase(it);
        }
        else {
            state.editKeyT = obj;
        }
        swapState(state);
        if (state.editKeyT.getObject())
            otherEdits.push_back(std::move(state));
    }

    /// \a obj's edit ended: reset as its own, and the newest kept aside is
    /// the current one again
    void endEdit(const App::DocumentObject *obj)
    {
        enter(obj);
        resetEdit();
        EditState none;
        swapState(none);
        if (!otherEdits.empty()) {
            EditState state = std::move(otherEdits.back());
            otherEdits.pop_back();
            swapState(state);
        }
    }
};

static Monitor *_MonitorInstance;
void initMonitor()
{
    if (!_MonitorInstance) {
        _MonitorInstance = new Monitor;
        // The edit's menu (the handles' right click, Space, the menu button)
        // has the panel's "Show preview": the same box, so the two never
        // differ and the menu's does all the panel's does
        Gui::OnViewValueSet::addMenuExtension([](Gui::OnViewValueSet&, QMenu& menu) {
            if (!_MonitorInstance) {
                return;
            }
            QPointer<QCheckBox> box = _MonitorInstance->previewBox;
            if (!box || !box->isVisibleTo(box->window()) || !box->isEnabled()) {
                return;
            }
            QAction* action = menu.addAction(box->text());
            action->setToolTip(box->toolTip());
            action->setCheckable(true);
            action->setChecked(box->isChecked());
            QObject::connect(action, &QAction::toggled, box, [box](bool on) {
                // after the menu has closed: switching it recomputes
                QTimer::singleShot(0, box, [box, on]() {
                    if (box && box->isChecked() != on) {
                        box->setChecked(on);
                    }
                });
            });
        });
    }
}

void showTaskDialog(Gui::TaskView::TaskDialog *dlg)
{
    QPointer<Gui::TaskView::TaskDialog> guard(dlg);
    Gui::Control().showDialog(dlg);
    // once shown, in the fonts and the style sheet it is shown with
    QTimer::singleShot(0, [guard]() {
        if (!guard || Gui::Control().activeDialog() != guard)
            return;
        for (auto widget : guard->getDialogContent())
            fitTaskWidgets(widget);
    });
}

void fitTaskWidgets(QWidget *root)
{
    if (!root)
        return;
    for (auto w : root->findChildren<QWidget*>()) {
        // an item view's editors are sized by its cells, a spin box's line
        // edit and a combo box's list by their owner
        bool inside = false;
        for (auto p = w->parentWidget(); p && p != root; p = p->parentWidget()) {
            if (qobject_cast<QAbstractItemView*>(p) || qobject_cast<QAbstractSpinBox*>(p)
                    || qobject_cast<QComboBox*>(p)) {
                inside = true;
                break;
            }
        }
        if (inside)
            continue;
        // a widget that keeps its own width: a reference row's buttons, the
        // row's table alone giving way (register 771)
        if (w->property("keepOwnWidth").toBool())
            continue;

        // A container that will not go below its preferred width holds the
        // whole panel however narrow its widgets can go: its policy made
        // one that can shrink, growing as it did (Hole's form: Minimum in
        // its .ui, 368 px of its 260 px minimum)
        if (w->layout() && w->minimumWidth() == 0) {
            QSizePolicy policy = w->sizePolicy();
            switch (policy.horizontalPolicy()) {
            case QSizePolicy::Minimum:
                policy.setHorizontalPolicy(QSizePolicy::Preferred);
                break;
            case QSizePolicy::MinimumExpanding:
                policy.setHorizontalPolicy(QSizePolicy::Expanding);
                break;
            case QSizePolicy::Fixed:
                policy.setHorizontalPolicy(QSizePolicy::Maximum);
                break;
            default:
                break;
            }
            if (policy != w->sizePolicy())
                w->setSizePolicy(policy);
        }

        const QFontMetrics fm(w->font());
        // about six letters of a text, eight of a value
        const int letters = fm.averageCharWidth() * 6;
        auto textWidth = [&](const QString &text) {
            QString plain = text;
            plain.remove(QLatin1Char('&'));
            return std::min(fm.horizontalAdvance(plain), letters);
        };
        int want = -1;
        if (auto button = qobject_cast<QCheckBox*>(w)) {
            QStyleOptionButton opt;
            opt.initFrom(button);
            want = button->style()->pixelMetric(QStyle::PM_IndicatorWidth, &opt, button)
                + button->style()->pixelMetric(QStyle::PM_CheckBoxLabelSpacing, &opt, button)
                + textWidth(button->text());
        }
        else if (auto button = qobject_cast<QRadioButton*>(w)) {
            QStyleOptionButton opt;
            opt.initFrom(button);
            want = button->style()->pixelMetric(QStyle::PM_ExclusiveIndicatorWidth, &opt, button)
                + button->style()->pixelMetric(QStyle::PM_RadioButtonLabelSpacing, &opt, button)
                + textWidth(button->text());
        }
        else if (auto button = qobject_cast<QAbstractButton*>(w)) {
            // a push or tool button: its text (or icon) and a little room
            if (button->text().isEmpty())
                continue;
            want = textWidth(button->text()) + fm.height();
            if (!button->icon().isNull())
                want += button->iconSize().width() + fm.averageCharWidth();
        }
        else if (qobject_cast<QAbstractSpinBox*>(w)) {
            // eight letters of value, the arrows and the frame
            want = fm.averageCharWidth() * 8 + fm.height() + 2 * fm.averageCharWidth();
        }
        else if (qobject_cast<QComboBox*>(w)) {
            want = letters + 2 * fm.height();
        }
        else if (auto label = qobject_cast<QLabel*>(w)) {
            if (label->wordWrap() || label->text().isEmpty() || label->minimumWidth() > 0)
                continue;
            want = textWidth(label->text());
        }
        else
            continue;

        // never wider than Qt would have it
        want = std::min(want, w->minimumSizeHint().width());
        if (want <= 0 || (w->minimumWidth() > 0 && w->minimumWidth() <= want))
            continue;
        w->setMinimumWidth(want);
        // for a blinking button to come back to (TaskFeatureParameters)
        w->setProperty("fitMinWidth", want);
    }
}

void beforeEdit(App::DocumentObject *obj)
{
    initMonitor();
    _MonitorInstance->beforeEdit(obj);
}

QCheckBox *hookPropertyBool(App::DocumentObject *obj,
                            const char *propName,
                            QWidget *widget,
                            const char *label)
{
    App::DocumentObjectT objT(obj, propName);
    auto propBool = Base::freecad_dynamic_cast<App::PropertyBool>(objT.getProperty());
    if (!propBool)
        return nullptr;

    initMonitor();
    auto checkbox = qobject_cast<QCheckBox*>(widget);
    if (!checkbox)
        checkbox = new QCheckBox(widget);
    checkbox->setText(QObject::tr(label));
    checkbox->setToolTip(QApplication::translate("PartDesign",
                        propBool->getDocumentation()));
    checkbox->setChecked(propBool->getValue());

    auto conn= propBool->signalChanged.connect(
        [checkbox](const App::Property &prop) {
            if (auto propBool = Base::freecad_dynamic_cast<const App::PropertyBool>(&prop)) {
                if (!prop.testStatus(App::Property::User3)) {
                    QSignalBlocker blocker(checkbox);
                    checkbox->setChecked(propBool->getValue());
                }
            }
        });

    // Auto disconnect boost signals when the following QObject signal gets
    // disconnected when the QObject is destroyed.
    std::shared_ptr<fastsignals::scoped_connection> pconn(
            new fastsignals::scoped_connection(conn));

    Base::connect(static_cast<QAbstractButton*>(checkbox), &QAbstractButton::toggled,
        [objT, pconn](bool checked) {
            auto propBool = Base::freecad_dynamic_cast<App::PropertyBool>(objT.getProperty());
            if (!propBool)
                return;
            if (!App::GetApplication().getActiveTransaction()) {
                std::string n("Edit ");
                n += objT.getObjectLabel();
                App::GetApplication().setActiveTransaction(n.c_str());
            }
            Base::ObjectStatusLocker<App::Property::Status, App::Property> guard(App::Property::User3, propBool);
            propBool->setValue(checked);
            _MonitorInstance->timerObjT = App::DocumentObjectT(objT.getObject());
            _MonitorInstance->editTimer.start(PartGui::PartParams::getEditRecomputeWait());
        });
    return checkbox;
}

QGridLayout *Monitor::addCheckBox(Gui::ViewProviderDocumentObject *vp, QWidget * widget, int index)
{
    QBoxLayout * layout = qobject_cast<QBoxLayout*>(widget->layout());
    assert(layout);

    QCheckBox *checkbox;

    QGridLayout *grid = new QGridLayout;

    checkbox = new QCheckBox(widget);
    checkbox->setText(QObject::tr("Show preview"));
    checkbox->setToolTip(QObject::tr("Show base feature with preview shape"));
    checkbox->setChecked(PartGui::PartParams::getPreviewOnEdit());
    // the box of this panel's edit, whichever edit is current
    QObject::connect(checkbox, &QCheckBox::toggled, &proxy,
                     [this, objT = App::DocumentObjectT(vp ? vp->getObject() : nullptr)](bool on) {
                         enter(objT.getObject());
                         QMetaObject::invokeMethod(&proxy, "onPreview", Qt::DirectConnection,
                                                   Q_ARG(bool, on));
                     });
    grid->addWidget(checkbox, 0, 0);
    previewBox = checkbox;

    checkbox = new QCheckBox(widget);
    checkbox->setText(QObject::tr("Transparent preview"));
    checkbox->setToolTip(QObject::tr("Show preview shape with transarency"));
    checkbox->setChecked(PartGui::PartParams::getPreviewWithTransparency());
    QObject::connect(checkbox, SIGNAL(toggled(bool)), &proxy, SLOT(onPreviewTransparency(bool)));
    grid->addWidget(checkbox, 0, 1);

    // (no "Show on top" beside them any more: what is on top goes by the
    // preview and by whether the path of the edit is shown, wantEditOnTop())
    if (vp) {
        checkbox = hookPropertyBool(vp->getObject(), "Refine", widget, "Refine shape");
        if (checkbox) {
            grid->addWidget(checkbox, 1, 0);
        }
    }

    layout->insertLayout(index, grid);
    return grid;
}

void MonitorProxy::onPreview(bool checked)
{
    PartGui::PartParams::setPreviewOnEdit(checked);
    if (!_MonitorInstance)
        return;

    auto editObj = _MonitorInstance->editObjT.getObject();
    auto vp = Base::freecad_dynamic_cast<ViewProviderAddSub>(
            Gui::Application::Instance->getViewProvider(editObj));

    if (vp) {
        _MonitorInstance->editPreview = checked;
        vp->setPreviewDisplayMode(checked, _MonitorInstance->editOccurrenceT);
        auto feat = Base::freecad_dynamic_cast<PartDesign::Feature>(editObj);
        if (feat)
            feat->setPauseRecompute(checked);
        if (!checked) {
            Gui::WaitCursor cursor;
            App::AutoTransaction guard("Recompute");
            editObj->recomputeFeature(true);
            // Shown by the session's views already when they could
            if (!_MonitorInstance->editShownInSession)
                vp->show();
        }
        // On top with the preview, and without it only where the path of
        // the edit is hidden. (The session's preview swaps no Visibility, so
        // nothing else tells the on-top display that what this view shows
        // has changed.)
        _MonitorInstance->showEditOnTop(_MonitorInstance->wantEditOnTop());
    }
}

void MonitorProxy::onPreviewTransparency(bool checked)
{
    PartGui::PartParams::setPreviewWithTransparency(checked);
    if (PartGui::PartParams::getPreviewOnEdit()) {
        auto editObj = _MonitorInstance->editObjT.getObject();
        auto vp = Base::freecad_dynamic_cast<ViewProviderAddSub>(
                Gui::Application::Instance->getViewProvider(editObj));
        if (vp)
            vp->checkAddSubColor();
    }
}

void MonitorProxy::onEditTimer()
{
    auto obj = _MonitorInstance->timerObjT.getObject();
    if (obj) {
        App::AutoTransaction guard("Recompute");
        obj->recomputeFeature(true);
    }
}

QGridLayout *addTaskCheckBox(Gui::ViewProviderDocumentObject *vp, QWidget * widget, int index)
{
    initMonitor();
    if (vp)
        _MonitorInstance->enter(vp->getObject());
    _MonitorInstance->hasEditCheckBox = true;
    return _MonitorInstance->addCheckBox(vp, widget, index);
}

void showObjectOnTop(const App::SubObjectT &objT)
{
    initMonitor();
    _MonitorInstance->showObjectOnTop(objT, Monitor::OnTopShow);
}

void hideObjectOnTop(const App::SubObjectT &objT)
{
    initMonitor();
    _MonitorInstance->showObjectOnTop(objT, Monitor::OnTopHide);
}

void highlightObjectOnTop(const App::SubObjectT &objT)
{
    initMonitor();
    _MonitorInstance->showObjectOnTop(objT, Monitor::OnTopHighlight);
}

void selectObjectOnTop(const App::SubObjectT &objT, bool multiselect)
{
    initMonitor();
    _MonitorInstance->showObjectOnTop(objT,
            multiselect ? Monitor::OnTopSelect : Monitor::OnTopAddSelect);
}

void unselectObjectOnTop(const App::SubObjectT &objT)
{
    initMonitor();
    _MonitorInstance->showObjectOnTop(objT,Monitor::OnTopRemoveSelect);
}

App::SubObjectT importExternalObject(const App::SubObjectT &feature,
                                     bool report,
                                     bool wholeObject,
                                     bool noSubElement)
{
    initMonitor();
    return _MonitorInstance->importExternalObject(feature, report, wholeObject, noSubElement);
}

App::SubObjectT importExternalElement(App::SubObjectT feature, bool report)
{
    initMonitor();
    auto element = feature.getOldElementName();
    if (boost::starts_with(element, "Edge"))  {
        auto sobj = feature.getSubObject();
        if (sobj && sobj->isDerivedFrom(Part::Part2DObject::getClassTypeId())) {
            auto subShape = Part::Feature::getTopoShape(sobj, element.c_str());
            if (!subShape.isClosed())
                feature.setSubName(feature.getSubNameNoElement());
        }
    }
    return _MonitorInstance->importExternalObject(feature, report, false, true);
}

bool importExternalElements(App::PropertyLinkSub &prop,
                            const std::vector<App::SubObjectT> &sobjs,
                            bool report)
{
    initMonitor();
    return _MonitorInstance->importExternalObjects(prop, sobjs, report);
}

QColor refoundColor()
{
    return QColor(0xb0, 0x70, 0x00);
}

QColor refoundColor(const RefoundReference &found)
{
    return found.several ? QColor(Qt::red) : refoundColor();
}

QString refoundTip(const RefoundReference &found)
{
    if (found.several && found.related)
        return QObject::tr("%1 is gone, and %n elements are related to it: each came of the "
                           "same element as it did, and none is it for certain. None is "
                           "taken: pick the one that is meant.",
                           nullptr, found.several)
                .arg(QString::fromStdString(found.was));
    if (found.several)
        return QObject::tr("%1 is gone, and %n elements came of it where one is wanted. None "
                           "is taken: pick the one that is meant.",
                           nullptr, found.several)
                .arg(QString::fromStdString(found.was));
    if (found.related)
        return QObject::tr("Was %1, which is gone. This is related to it, not the same "
                           "element: it came of the same element as %1 did, as the other half "
                           "of a face that was split. Taken when this panel opened, for you "
                           "to check. OK keeps it, Cancel leaves the reference as it was.")
                .arg(QString::fromStdString(found.was));
    return refoundTip(found.was, found.byPlace);
}

QString refoundTipOnce(const QStringList &was)
{
    return QObject::tr("Was %1: found again by name when this panel opened as this one "
                       "element, which is listed once. OK keeps it, Cancel leaves the "
                       "references as they were.")
            .arg(was.join(QStringLiteral(", ")));
}

QString refoundTip(const std::string &was, bool byPlace)
{
    if (byPlace)
        return QObject::tr("Was %1 by its name, which is another element's since the last "
                           "recompute: this is the element the reference was on, found where "
                           "it was when this panel opened. "
                           "OK keeps it, Cancel leaves the reference as it was.")
                .arg(QString::fromStdString(was));
    return QObject::tr("Was %1: found again by its name when this panel opened. "
                       "OK keeps it, Cancel leaves the reference as it was.")
            .arg(QString::fromStdString(was));
}

static void sayRefound(const std::vector<RefoundReference> &found, QStringList &said,
                       QStringList &moved, QStringList *several = nullptr)
{
    // each as "Edge8 is now Edge10", one that became several as
    // "Edge13 is now Edge13, Edge17"; one that is only related as
    // "Face4 in place of Face8 (related, not the same element)"
    std::vector<std::string> done;
    for (const auto &first : found) {
        if (first.several) {
            // nothing taken, nothing guessed: said apart
            if (several)
                *several << (first.related
                        ? QObject::tr("%1 (%n related elements)", nullptr, first.several)
                        : QObject::tr("%1 (%n elements came of it)", nullptr, first.several))
                                .arg(QString::fromStdString(first.was));
            continue;
        }
        if (first.related) {
            said << QObject::tr("%1 in place of %2 (related, not the same element)")
                            .arg(QString::fromStdString(first.now),
                                 QString::fromStdString(first.was));
            continue;
        }
        if (first.byPlace) {
            moved << QObject::tr("%1 in place of %2").arg(QString::fromStdString(first.now),
                                                          QString::fromStdString(first.was));
            continue;
        }
        if (std::find(done.begin(), done.end(), first.was) != done.end())
            continue;
        done.push_back(first.was);
        QStringList now;
        for (const auto &other : found) {
            if (!other.byPlace && !other.related && !other.several
                    && other.object == first.object && other.was == first.was)
                now << QString::fromStdString(other.now);
        }
        said << QObject::tr("%1 is now %2").arg(QString::fromStdString(first.was),
                                                now.join(QStringLiteral(", ")));
    }
}

QStringList refoundSaid(const std::vector<RefoundReference> &found)
{
    QStringList said, moved;
    sayRefound(found, said, moved);
    return said + moved;
}

QString guessedError(const QStringList &said)
{
    if (said.isEmpty())
        return QString();
    // One guess -- one reference, found as one element or as several (an
    // edge cut in two) -- said as one
    if (said.size() == 1)
        return QObject::tr("Guessed when this edit opened: %1. Check it carefully: OK accepts "
                           "it and recomputes, Cancel puts the reference back as it was.")
                .arg(said.front());
    return QObject::tr("Guessed when this edit opened: %1. Check them carefully: OK accepts "
                       "them and recomputes, Cancel puts the references back as they were.")
            .arg(said.join(QStringLiteral("; ")));
}

bool isGuessedError(const char *error)
{
    // as guessedError() opens: the same words, in the language it was said
    // in, or in English where a file said it
    if (!error || !error[0])
        return false;
    const QString text = QString::fromUtf8(error);
    return text.startsWith(QObject::tr("Guessed when this edit opened:"))
        || text.startsWith(QStringLiteral("Guessed when this edit opened:"));
}

QString errorHeader(const char *error)
{
    if (!isGuessedError(error))
        return QObject::tr("Recompute failed");
    // one guess as guessedError() says it
    const QString text = QString::fromUtf8(error);
    if (text.contains(QObject::tr("Check it carefully:"))
            || text.contains(QStringLiteral("Check it carefully:")))
        return QObject::tr("Reference guessed");
    return QObject::tr("References guessed");
}

QString refoundNote(const std::vector<RefoundReference> &found)
{
    QStringList said, moved, several;
    sayRefound(found, said, moved, &several);
    QStringList notes;
    if (!said.isEmpty())
        notes << QObject::tr("Found again by name: %1.").arg(said.join(QStringLiteral("; ")));
    if (!moved.isEmpty())
        notes << QObject::tr("A name had become another element's; the element the reference "
                             "was on is taken, found where it was: %1.")
                         .arg(moved.join(QStringLiteral("; ")));
    if (!notes.isEmpty())
        notes << QObject::tr("Selected in the view and marked here: check, "
                             "then OK keeps it, Cancel leaves the reference as it was.");
    // what was not taken, for being several: the reference stays missing
    if (!several.isEmpty())
        notes << QObject::tr("Not found for certain, several could be meant: %1. "
                             "Nothing is taken; pick again.")
                         .arg(several.join(QStringLiteral("; ")));
    return notes.join(QStringLiteral(" "));
}

void selectRefound(const std::vector<RefoundReference> &found, bool add)
{
    // Beside the feature in edit, in what holds it: the selection is by the
    // path from there. (Not selectObjectOnTop(): the feature a panel's
    // feature builds on is shown on top already, and that selects nothing
    // of it.)
    Gui::ViewProviderDocumentObject *parentVp = nullptr;
    std::string path;
    if (auto gdoc = Gui::Application::Instance->editDocument())
        gdoc->getInEdit(&parentVp, &path);
    if (parentVp) {
        // less the feature in edit itself
        auto dot = path.rfind('.', path.size() >= 2 ? path.size() - 2 : std::string::npos);
        path = path.empty() || path.back() != '.' || dot == std::string::npos
                ? std::string() : path.substr(0, dot + 1);
    }
    for (const auto &ref : found) {
        // one not taken has nothing to show
        if (!ref.object || !ref.object->isAttachedToDocument() || ref.several)
            continue;
        App::SubObjectT objT(ref.object, ref.now.c_str());
        if (parentVp) {
            App::SubObjectT inEdit(parentVp->getObject(),
                    (path + ref.object->getNameInDocument() + "." + ref.now).c_str());
            if (inEdit.getSubObject() == ref.object)
                objT = std::move(inEdit);
        }
        // the first in place of the selection, unless added to it
        if (!add)
            Gui::Selection().clearSelection();
        add = true;
        Gui::Selection().addSelection(objT);
    }
}

std::vector<std::string> refoundAnswers(App::DocumentObject *obj, const std::string &mapped,
                                        const std::set<std::string> &used, bool single,
                                        bool *related, int *several)
{
    std::vector<std::string> answers;
    if (related)
        *related = false;
    if (several)
        *several = 0;
    if (!obj || mapped.empty())
        return answers;
    std::string name, index;
    // The related ones are asked for only where the panel can say what
    // they are (register 1048)
    bool loose = false;
    for (auto &element : Part::Feature::getRelatedElements(obj, mapped.c_str(), true, true,
                                                           related ? &loose : nullptr)) {
        name.clear();
        element.name.appendToBuffer(name);
        index.clear();
        element.index.appendToStringBuffer(index);
        if (used.count(name) || used.count(index)
                || std::find(answers.begin(), answers.end(), index) != answers.end())
            continue;
        answers.push_back(index);
    }
    // One that is only related is a guess the user is shown; of several,
    // which one is not the panel's to say. Nor which of several that came
    // of it, where the reference holds one.
    if ((loose || single) && answers.size() != 1) {
        if (several)
            *several = static_cast<int>(answers.size());
        answers.clear();
    }
    if (related)
        *related = loose;
    return answers;
}

bool populateGeometryReferences(QTreeWidget *treeWidget, App::PropertyLinkSub &prop, bool refresh,
                                std::vector<RefoundReference> *refound)
{
    treeWidget->clear();
    auto base = prop.getValue();
    const auto &baseShape = Part::Feature::getTopoShape(base);
    const auto &subs = prop.getShadowSubs();
    std::set<std::string> subSet;
    for(auto &sub : subs) {
        subSet.insert(sub.first.empty()?sub.second:sub.first);
        // and by its index, one that is there: what is found for a missing
        // one may be an element another reference holds
        if (!sub.first.empty() && !sub.second.empty()
                && !Data::hasMissingElement(sub.second.c_str()))
            subSet.insert(sub.second);
    }
    bool touched = false;
    std::vector<std::string> refs;
    std::string tmp;
    std::string indexedName;
    for(auto &sub : subs) {
        refs.push_back(sub.second.empty() ? sub.first : sub.second);
        if(refresh || sub.first.empty() || baseShape.isNull()) {
            auto item = new QTreeWidgetItem(treeWidget);
            item->setText(0, QString::fromStdString(refs.back())), 
            setGeometryItemText(item, refs.back());
            // A reference that is missing keeps its mapped name with its
            // item here too. It was given only where the list is filled for
            // the first time, below, and a list filled anew -- which a
            // feature in error has at once -- had plain items: the pointer
            // on one could look nothing up, and lit nothing
            // (docs/HandsOnQueue.md entry 109).
            if(!sub.first.empty() && boost::starts_with(refs.back(),Data::missingPrefix())) {
                setGeometryItemReference(item, Data::newElementName(sub.first.c_str()));
                item->setForeground(0, Qt::red);
            }
            continue;
        }
        const auto &ref = sub.first;
        Part::TopoShape element;
        try {
            element = baseShape.getSubShape(ref.c_str());
        }catch(...) {}
        if(!element.isNull())  {
            // A name that has become another element's since the reference
            // was made, the element it was on still there (the guard of
            // docs/TopoNamingEnhance.md sec 9.12): that element is taken,
            // and told to the panel as one found again is.
            std::string there;
            if (!sub.elsewhere.empty()) {
                App::ShadowSub resolved;
                App::GeoFeature::resolveElement(base, sub.elsewhere.c_str(), resolved, true,
                        App::GeoFeature::ElementNameType::Export);
                if (!resolved.first.empty() && !resolved.second.empty()
                        && !Data::hasMissingElement(resolved.second.c_str())
                        && resolved.second != refs.back()
                        && subSet.insert(resolved.first).second
                        && subSet.insert(resolved.second).second)
                    there = resolved.second;
            }
            if (!there.empty()) {
                FC_WARN("element reference in " << prop.getFullName() << ": " << refs.back()
                        << " -> " << there << ", the element it was on");
                if (refound)
                    refound->push_back({base, refs.back(), there, true});
                refs.back() = there;
                touched = true;
            }
            auto item = new QTreeWidgetItem(treeWidget);
            item->setText(0, QString::fromStdString(refs.back()));
            setGeometryItemText(item, refs.back());
            continue;
        }
        FC_WARN("missing element reference in " << prop.getFullName() << ": " << ref);
        bool popped = false;
        // Taken by its name's history, every element that answers and no
        // other reference has: an edge a feature cut in two is its two
        // halves. Told to the panel, which shows what was taken (ruled
        // 2026-11-11: not silently).
        std::string was = refs.back();
        if (boost::starts_with(was, Data::missingPrefix()))
            was.erase(0, Data::missingPrefix().size());
        // What came of the element, all of it. Where nothing did, one that
        // is only related to it -- the other half of a face that was
        // split -- is taken too, here under the user's eyes and marked as
        // what it is; of several such none is, and the row says so
        // (register 1048).
        bool related = false;
        std::vector<std::pair<std::string, std::string>> candidates;
        std::vector<std::string> held;
        for(auto &element : Part::Feature::getRelatedElements(base,ref.c_str(),true,true,&related)) {
            tmp.clear();
            element.name.appendToBuffer(tmp);
            indexedName.clear();
            element.index.appendToStringBuffer(indexedName);
            if (subSet.count(tmp) || subSet.count(indexedName)) {
                held.push_back(indexedName);
                continue;
            }
            candidates.emplace_back(tmp, indexedName);
        }
        int several = 0;
        if (related && candidates.size() > 1) {
            several = static_cast<int>(candidates.size());
            candidates.clear();
        }
        // What came of it is listed already, held by another reference:
        // both halves of an edge that is whole again name the whole. The
        // element stays listed once and this reference goes -- left missing
        // it kept the feature in error over an element it has -- and the
        // panel is told, as of one it took (register 1048).
        if (candidates.empty() && !related && !held.empty()) {
            FC_WARN("element reference in " << prop.getFullName() << ": " << ref << " -> "
                    << held.front() << ", which is listed");
            if (refound)
                refound->push_back({base, was, held.front(), false, false, 0, true});
            refs.pop_back();
            touched = true;
            continue;
        }
        for(auto &candidate : candidates) {
            if (!subSet.insert(candidate.first).second || !subSet.insert(candidate.second).second)
                continue;
            FC_WARN("guess element reference in " << prop.getFullName() << ": " << ref << " -> "
                    << candidate.first << (related ? " (related, not the same element)" : ""));
            auto item = new QTreeWidgetItem(treeWidget);
            item->setText(0, QString::fromStdString(candidate.second));
            setGeometryItemText(item, candidate.second);
            if (refound)
                refound->push_back({base, was, candidate.second, false, related});
            if(!popped) {
                refs.pop_back();
                touched = true;
                popped = true;
            }
            refs.push_back(candidate.second);
        }
        if(!popped) {
            std::string missingSub = refs.back();
            if(!boost::starts_with(missingSub,Data::missingPrefix()))
                missingSub = Data::missingPrefix()+missingSub;
            auto item = new QTreeWidgetItem(treeWidget);
            item->setText(0, QString::fromStdString(missingSub));

            setGeometryItemText(item, refs.back());
            setGeometryItemReference(item, Data::newElementName(ref.c_str()));
            item->setForeground(0, Qt::red);
            if (several) {
                RefoundReference none {base, was, refs.back(), false, related, several};
                item->setToolTip(0, refoundTip(none));
                if (refound)
                    refound->push_back(none);
            }
            refs.back() = ref; // use new style name for future guessing
        }
    }

    if(touched)
        prop.setValue(base, refs);
    return touched;
}

void setGeometryItemText(QTreeWidgetItem *item, const std::string &text)
{
    item->setData(0, Qt::UserRole+1, QByteArray(text.c_str()));
    item->setExpanded(true);
}

QByteArray getGeometryItemText(QTreeWidgetItem *item)
{
    return item->data(0, Qt::UserRole+1).toByteArray().constData();
}

void addToggleAction(QMenu &menu, const QString &title, bool checked, bool enabled,
                     QObject *context, std::function<void(bool)> set)
{
    QAction *action = menu.addAction(title);
    action->setCheckable(true);
    action->setChecked(checked);
    action->setEnabled(enabled);
    QObject::connect(action, &QAction::triggered, context, [context, set](bool on) {
        // after the menu: the recompute moves the handles, the menu's too
        QTimer::singleShot(0, context, [set, on]() {
            set(on);
        });
    });
}

void addChoicesMenu(QMenu &menu, const QString &title, const QStringList &items, int current,
                    QObject *context, std::function<void(int)> choose)
{
    QMenu *sub = menu.addMenu(title);
    auto group = new QActionGroup(sub);
    group->setExclusive(true);
    for (int i = 0; i < items.size(); ++i) {
        QAction *action = sub->addAction(items[i]);
        action->setCheckable(true);
        action->setChecked(i == current);
        group->addAction(action);
        QObject::connect(action, &QAction::triggered, context, [context, choose, i]() {
            QTimer::singleShot(0, context, [choose, i]() {
                choose(i);
            });
        });
    }
}

QStringList comboItems(const QComboBox *combo)
{
    QStringList items;
    for (int i = 0; i < combo->count(); ++i)
        items.push_back(combo->itemText(i));
    return items;
}

void setGeometryItemReference(QTreeWidgetItem *item, const std::string &ref)
{
    item->setData(0, Qt::UserRole, QByteArray(ref.c_str()));
}

QByteArray getGeometryItemReference(QTreeWidgetItem *item)
{
    return item->data(0, Qt::UserRole).toByteArray();
}

void toggleShowOnTop(Gui::ViewProviderDocumentObject *vp,
                     App::SubObjectT &last,
                     const char *prop,
                     bool init)
{
    if (!init && last.getObjectName().empty())
        return;
    PartDesignGui::hideObjectOnTop(last);
    last = App::SubObjectT();
    if (!vp)
        return;
    auto obj = vp->getObject();
    if (!obj)
        return;
    auto propLink = Base::freecad_dynamic_cast<App::PropertyLinkBase>(obj->getPropertyByName(prop));
    if (!propLink)
        return;
    auto links = propLink->linkedObjects();
    if (links.size()) {
        last = App::SubObjectT(links[0],"");
        showObjectOnTop(last);
    }
}

void toggleShowOnTop(Gui::ViewProviderDocumentObject *vp,
                     std::vector<App::SubObjectT> &last,
                     const char *prop,
                     bool init)
{
    if (!init && last.empty())
        return;
    for (auto &obj : last)
        PartDesignGui::hideObjectOnTop(obj);
    last.clear();
    if (!vp || !prop)
        return;
    auto obj = vp->getObject();
    if (!obj)
        return;
    auto propLink = Base::freecad_dynamic_cast<App::PropertyLinkBase>(obj->getPropertyByName(prop));
    if (!propLink)
        return;
    for (auto link : propLink->linkedObjects()) {
        last.emplace_back(link, "");
        showObjectOnTop(last.back());
    }
}

void showFailureMarks(Gui::GizmoContainer* container, PartDesign::DressUp* dressUp,
                      const EdgeHandleRoot& root)
{
    if (!container) {
        return;
    }
    container->clearMarks();
    if (!dressUp) {
        return;
    }
    // The edges the dress-up failed on, and those it no longer finds ("all
    // failed fillet including missing edge", the reporter 2026-10-19 13:27)
    std::vector<std::string> marked = dressUp->FailedEdges.getValues();
    for (const auto& sub : dressUp->Base.getSubValues(false)) {
        if (boost::starts_with(sub, "?Edge")
                && std::find(marked.begin(), marked.end(), sub) == marked.end()) {
            marked.push_back(sub);
        }
    }
    if (marked.empty()) {
        return;
    }
    Part::TopoShape baseShape = dressUp->getBaseShape(true);
    std::vector<SbVec3f> points;
    for (const auto& name : marked) {
        Base::Vector3d at;
        bool found = false;
        // "at the root where the handle would have been"
        if (!name.empty() && name[0] != '?') {
            try {
                Part::TopoShape edge = baseShape.getSubTopoShape(name.c_str(), true);
                if (!edge.isNull()) {
                    found = root && root(edge, baseShape, at);
                    if (!found) {
                        BRepAdaptor_Curve curve(TopoDS::Edge(edge.getShape()));
                        gp_Pnt mid = curve.Value(
                            (curve.FirstParameter() + curve.LastParameter()) / 2);
                        at = Base::Vector3d(mid.X(), mid.Y(), mid.Z());
                        found = true;
                    }
                }
            }
            catch (Standard_Failure&) {
            }
            catch (Base::Exception&) {
            }
        }
        // a missing edge has no root: the middle of the face last made for it
        if (!found) {
            TopoDS_Shape made = dressUp->getMadeFaces(name);
            if (!made.IsNull()) {
                Bnd_Box box;
                BRepBndLib::Add(made, box);
                if (!box.IsVoid()) {
                    double x0, y0, z0, x1, y1, z1;
                    box.Get(x0, y0, z0, x1, y1, z1);
                    at = Base::Vector3d((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2);
                    found = true;
                }
            }
        }
        if (found) {
            points.emplace_back(float(at.x), float(at.y), float(at.z));
        }
    }
    // bars as thick as a handle's shaft, at the handles' size (the reporter
    // 2026-10-19 15:08; a bitmap marker's lines were thinner)
    for (const auto& point : points) {
        container->addCross(point, SbColor(1.0F, 0.0F, 0.0F));
    }
}

void fitViewWithDelay(int delay)
{
    initMonitor();
    _MonitorInstance->fitViewTimer.start(delay);
}

} /* PartDesignGui */

#include "moc_Utils.cpp"
