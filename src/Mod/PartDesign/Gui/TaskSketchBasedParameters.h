/***************************************************************************
 *   Copyright (c) 2013 Jan Rheinländer                                    *
 *                                   <jrheinlaender@users.sourceforge.net> *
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


#ifndef GUI_TASKVIEW_TaskSketchBasedParameters_H
#define GUI_TASKVIEW_TaskSketchBasedParameters_H

#include <Base/Placement.h>
#include <functional>
#include <memory>

#include <QStandardItemModel>
#include <QItemDelegate>
#include <QGroupBox>

#include <Gui/OnViewValue.h>
#include <Gui/Selection.h>
#include <fastsignals/signal.h>
#include "ViewProvider.h"

#include "ReferenceSelection.h"
#include "TaskFeatureParameters.h"
#include "EnumFlags.h"
#include "Utils.h"
#include "Utils.h"

class QLabel;
class QMenu;

class QComboBox;
class QCheckBox;
class QListWidget;

namespace App {
class Property;
class PropertyLinkSub;
}

namespace Gui {
class PrefQuantitySpinBox;
class LinearGizmo;
}

namespace PartDesignGui {

class LinkSubWidget;

/// Convenience class to collect common methods for all SketchBased features
class TaskSketchBasedParameters : public PartDesignGui::TaskFeatureParameters,
                                  public Gui::SelectionObserver
{
    Q_OBJECT

public:
    TaskSketchBasedParameters(PartDesignGui::ViewProvider* vp, QWidget *parent,
                              const std::string& pixmapname, const QString& parname);
    ~TaskSketchBasedParameters() override;

    enum class SelectionMode {
        none,
        refAdd,
        refProfile,
        refAxis,
        refSpine,
        refAuxSpine,
        refSection,
        refUpTo,
        refUpTo2,
        refStart,
    };

    virtual void _onSelectionChanged(const Gui::SelectionChanges&) {}

    /// Sets the pick as  prop, UpToFace if none; returns "Object:Face"
    const QString onSelectUpToFace(const Gui::SelectionChanges& msg,
                                   App::PropertyLinkSub* prop = nullptr);

    /** A pick on the feature itself, traced back to the base's element and
     * picked again as that. Returns false when the pick is not of the
     * feature, true when it is (handled, or nothing to trace it to).
     */
    bool reselectBaseElement(const Gui::SelectionChanges& msg);

    /** The pick filter of an up-to or start reference (LinkSubWidget::
     * setPickFilter): a face of this feature is the base's face it came
     * from, and a plane or datum is taken whole
     */
    bool filterUpToPick(const Gui::SelectionChanges& msg, App::SubObjectT &objT);

    void onSelectReference(QWidget *blinkWidget,
                           const AllowSelectionFlags &conf = ReferenceSelection::defaultFlags())
    {
        onSelectReference(blinkWidget, SelectionMode::refAdd, conf);
    }

    void onSelectReference(QWidget *blinkWidget,
                           SelectionMode mode,
                           const AllowSelectionFlags &conf = ReferenceSelection::defaultFlags());
    void exitSelectionMode(bool clearSelection=true);

    SelectionMode getSelectionMode() const;

    void setSelectionMode(SelectionMode mode, Gui::SelectionGate *gate);

    virtual void onSelectionModeChanged(SelectionMode oldMode) {(void)oldMode;}

    QVariant setUpToFace(const QString& text);
    /// Try to find the name of a feature with the given label.
    /// For faster access a suggested name can be tested, first.
    QVariant objectNameByLabel(const QString& label, const QVariant& suggest) const;

    QString getFaceReference(const QString& obj, const QString& sub) const;

    /// Create a label for the 2D feature: the objects name if it's already 2D,
    /// or the subelement's name if the object is a solid.
    QString make2DLabel(const App::DocumentObject* section,
                        const std::vector<std::string>& subValues);


    void saveHistory();

    void initUI(QWidget *);
    void addProfileEdit(QBoxLayout *boxLayout);
    void addFittingWidgets(QBoxLayout *parentLayout);
    void _refresh();

    fastsignals::signal<void ()> signalSelectionModeChanged;

protected Q_SLOTS:
    void onFitChanged(double);
    void onFitJoinChanged(int);
    void onInnerFitChanged(double);
    void onInnerFitJoinChanged(int);

private:
    void onSelectionChanged(const Gui::SelectionChanges& msg) final;
    void _exitSelectionMode();

protected:
    Gui::PrefQuantitySpinBox * fitEdit = nullptr;
    QComboBox *fitJoinType = nullptr;
    Gui::PrefQuantitySpinBox * innerFitEdit = nullptr;
    QComboBox *innerFitJoinType = nullptr;
    QWidget *blinkWidget = nullptr;

    LinkSubWidget *profileWidget = nullptr;

    /** @name The handles of the Fitting group's Tolerance (register 1260)
     * and Inner tolerance
     *
     * On the side of what the feature makes, where that starts, and pointing
     * out of it: it moves with the side, and inwards is at the middle as
     * nothing is left (the user, 2026-12-27). The inner one the same on the
     * profile's largest hole.
     */
    //@{
    /// Where the panel has the Fitting group: its two values, with their
    /// menus -- the join type, by which the corners are made
    void addFitValues(Gui::OnViewValueSet& values, Gui::OnViewValueSet::Place place);
    /// ... and their handles, the container's from then on
    void addFitGizmos(Gui::OnViewValueSet& values, Gui::GizmoContainer& container);
    /// To where the outline and the hole are now. Hidden, the value too,
    /// where there is no place -- no closed profile, none that is flat, no
    /// hole
    void placeFitGizmos(Gui::OnViewValueSet* values);
    /// From the profile's plane to where the feature starts
    Base::Placement fitStart;
    //@}

private:
    /// Where the handles stood last, and for which profile
    struct FitPlaces;
    std::unique_ptr<FitPlaces> fitPlaces;
    Gui::LinearGizmo* fitGizmo = nullptr;
    Gui::LinearGizmo* innerFitGizmo = nullptr;
    /// Their values' places in the set, -1 without the group
    int fitValue = -1;
    int innerFitValue = -1;
    SelectionMode selectionMode = SelectionMode::none;
    Gui::SelectionGate *selectionGate = nullptr;
};

class LinkSubWidgetDelegate : public QItemDelegate
{
    Q_OBJECT

public:
    LinkSubWidgetDelegate(QObject *parent);

    QWidget *createEditor(QWidget *parent, const QStyleOptionViewItem &option,
                          const QModelIndex &index) const;

    void setEditorData(QWidget *editor, const QModelIndex &index) const;
    void setModelData(QWidget *editor, QAbstractItemModel *model,
                      const QModelIndex &index) const;
};

class LinkSubTable;

/** A pick button, the linked objects and their elements, and a clear button
 *
 * Bound to a PropertyLinkSub, it shows one row: the object, then its
 * elements. Bound to a PropertyLinkSubList, it shows a row per object, grows
 * with the objects up to maxVisibleRows and scrolls after that. The object
 * column stays in place when the elements scroll sideways.
 */
class LinkSubWidget: public QWidget
                   , public Gui::SelectionObserver
                   , public GuessedReferences
{
    Q_OBJECT

public:
    /// Those found again by name that it still lists
    QStringList guessedNote() const override;
    LinkSubWidget(TaskSketchBasedParameters *parent,
                  const QString &title,
                  App::PropertyLinkSub &prop,
                  bool singleElement=false);

    LinkSubWidget(TaskSketchBasedParameters *parent,
                  const QString &title,
                  App::PropertyLinkSubList &prop);

    void onSelectionChanged(const Gui::SelectionChanges& msg) override;

    void onButton(bool checked);
    void onClear();
    void onDelete();
    void refresh();

    bool setLinks(const std::vector<App::SubObjectT> &objs);
    bool addLink(const App::SubObjectT &obj);

    /// The bound property, a PropertyLinkSub or a PropertyLinkSubList
    App::PropertyLinkBase *getProperty(App::DocumentObject **pObj = nullptr) const;

    void setSelectionConfig(const AllowSelectionFlags &conf);
    void setSelectionMode(TaskSketchBasedParameters::SelectionMode mode);

    /// Whether a linked object that is not a PartDesign feature (a profile
    /// sketch, say) is hidden once linked. On by default.
    void setHideLinked(bool enable) { hideLinked = enable; }

    /// Called on each pick before it is linked: may rewrite the reference,
    /// or return false to drop the pick
    using PickFilter = std::function<bool(const Gui::SelectionChanges&, App::SubObjectT&)>;
    void setPickFilter(PickFilter filter) { pickFilter = std::move(filter); }

    /// Enter selection mode, leaving the current selection alone
    void startSelection();

    /// The pick button's text
    void setTitle(const QString &title);

    static constexpr int maxVisibleRows = 4;

protected:
    /// One row per object: the object, and its elements (none: the whole object)
    using LinkRows = std::vector<std::pair<App::DocumentObject*, std::vector<std::string>>>;

    void init(const QString &title);
    /// The rows as the table shows them
    LinkRows getRows() const;
    /// Write the rows to the property, recompute, and show them
    bool setRows(LinkRows &&rows);
    /// setRows() for picked rows: hides what setHideLinked() says to
    bool setLinkRows(LinkRows &&rows);
    /// Make the last element of the given object's row (or of the last row) current
    void selectLast(App::DocumentObject *link);
    void addRow(App::DocumentObject *link, const std::vector<std::string> &subs,
                bool hasExpression);
    void onItemEntered(const QModelIndex &index);
    bool eventFilter(QObject *, QEvent *) override;
    void updateHeight();
    void toggleShowOnTop(bool init=false);
    void disableShowOnTop();

protected:
    friend class LinkSubWidgetDelegate;
    TaskSketchBasedParameters *parentTask;
    TaskSketchBasedParameters::SelectionMode selectionMode;
    LinkSubTable *table = nullptr;
    QPushButton *button = nullptr;
    QPushButton *clearButton = nullptr;
    fastsignals::scoped_connection conn;
    std::vector<App::SubObjectT> lastReferences;
    App::DocumentObjectT linkProp;
    AllowSelectionFlags selectionConf;
    PickFilter pickFilter;
    fastsignals::scoped_connection connModeChange;
    bool singleElement = false;
    bool multiObject = false;
    bool hideLinked = true;
    bool linkInited = false;
    /// The references found again by name when the widget was first shown
    /// (PartDesignGui::RefoundReference): their cells marked while they are
    /// listed, and said in a line under the table
    std::vector<PartDesignGui::RefoundReference> refound;
    QLabel *refoundLabel = nullptr;
    void showRefound();
};

class LinkSubListWidget: public QGroupBox
                       , public Gui::SelectionObserver
                       , public GuessedReferences
{
    Q_OBJECT

public:
    /// Those found again by name that it still lists
    QStringList guessedNote() const override;
    LinkSubListWidget(TaskSketchBasedParameters *parent,
                      const QString &groupTitle,
                      const QString &title,
                      App::PropertyLinkSubList &prop);

    void onSelectionChanged(const Gui::SelectionChanges& msg) override;

    void onButton(bool checked);
    void onDelete();
    void onItemMoved();
    void refresh();
    void addItem(App::DocumentObject *obj, const std::vector<std::string> &subs, bool select=false);

    bool addLinks(const std::vector<App::SubObjectT> &objs);

    App::PropertyLinkSubList *getProperty(App::DocumentObject **pObj = nullptr) const {
        if (auto obj = linkProp.getObject()) {
            if (pObj)
                *pObj = obj;
            return Base::freecad_dynamic_cast<App::PropertyLinkSubList>(
                    obj->getPropertyByName(linkProp.getPropertyName().c_str()));
        }
        return nullptr;
    }

    void setSelectionConfig(const AllowSelectionFlags &conf);
    void setSelectionMode(TaskSketchBasedParameters::SelectionMode mode);

protected:
    bool eventFilter(QObject *, QEvent *) override;
    void toggleShowOnTop(bool init=false);
    void disableShowOnTop();

    bool addSections(const std::vector<App::SubObjectT> &objs);
    void addSectionItem(App::DocumentObject *obj,
                        const std::vector<std::string> &subs,
                        bool select);

protected:
    TaskSketchBasedParameters *parentTask;
    TaskSketchBasedParameters::SelectionMode selectionMode;
    QListWidget *listWidget;
    QPushButton *button;
    fastsignals::scoped_connection conn;
    std::vector<App::SubObjectT> lastReferences;
    App::DocumentObjectT linkProp;
    AllowSelectionFlags selectionConf;
    fastsignals::scoped_connection connModeChange;
    bool linkInited = false;
    /// As LinkSubWidget's: found again by name, marked in the list and said
    /// in a line under it
    std::vector<PartDesignGui::RefoundReference> refound;
    QLabel *refoundLabel = nullptr;
    void showRefound();
};


class TaskDlgSketchBasedParameters : public PartDesignGui::TaskDlgFeatureParameters
{
    Q_OBJECT

public:
    explicit TaskDlgSketchBasedParameters(PartDesignGui::ViewProvider *vp);
    ~TaskDlgSketchBasedParameters() override;

public:
    /// is called by the framework if the dialog is accepted (Ok)
    bool accept() override;
    /// is called by the framework if the dialog is rejected (Cancel)
    bool reject() override;
};

} //namespace PartDesignGui

#endif // GUI_TASKVIEW_TaskSketchBasedParameters_H
