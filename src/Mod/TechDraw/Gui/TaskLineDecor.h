/***************************************************************************
 *   Copyright (c) 2018 WandererFan <wandererfan@gmail.com>                *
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

#ifndef GUI_TASKVIEW_TASKLINEDECOR_H
#define GUI_TASKVIEW_TASKLINEDECOR_H

#include <Mod/TechDraw/App/DrawViewPart.h>
#include <Gui/TaskView/TaskDialog.h>
#include <Gui/TaskView/TaskView.h>
#include <Mod/TechDraw/TechDrawGlobal.h>
#include <Mod/TechDraw/App/Cosmetic.h>

#include <map>
#include <set>

#include <QHeaderView>
#include <QPointer>

#include <App/DocumentObserver.h>
#include <Gui/Selection.h>

class QGraphicsItem;
class QGraphicsScene;
class QLabel;
class QTreeWidget;
class QTreeWidgetItem;

namespace App
{
class DocumentObject;
}

namespace TechDraw
{
class LineGenerator;
}

namespace TechDrawGui
{
class Ui_TaskLineDecor;
class Ui_TaskRestoreLines;
class TaskRestoreLines;

//! The line list's header: a box in its first section that checks or
//! unchecks every row, partly checked when the rows are mixed; it says when
//! the pointer is over it
class LineListHeader : public QHeaderView
{
    Q_OBJECT
    Q_PROPERTY(int checkState READ checkState)

public:
    explicit LineListHeader(QWidget* parent = nullptr);
    int checkState() const { return m_state; }
    void setCheckState(Qt::CheckState state);

Q_SIGNALS:
    void toggled();
    void hovered(bool over);

protected:
    void paintSection(QPainter* painter, const QRect& rect, int logicalIndex) const override;
    void mousePressEvent(QMouseEvent* event) override;
    bool viewportEvent(QEvent* event) override;

private:
    int m_state {Qt::Unchecked};
};

class TaskLineDecor : public QWidget,
                      public Gui::SelectionObserver,
                      public App::DocumentObserver
{
    Q_OBJECT

public:
    //! the views to show, each with the edges picked on it; the list opens
    //! on the first
    TaskLineDecor(const std::vector<std::pair<TechDraw::DrawViewPart*,
                                              std::vector<std::string>>>& views);
    ~TaskLineDecor() override;

public:
    virtual bool accept();
    virtual bool reject();
    bool apply() { return m_apply; }
    void apply(bool b) { m_apply = b; }
    //! the view the list is on, null when it is gone
    TechDraw::DrawViewPart* currentView() const;
    //! whether every view the dialog was opened for is gone
    bool viewGone() const { return m_gone; }
    //! the preview taken off, and put on again: a Restore button's step
    //! holds the drawing without it
    void suspendPreview();
    void resumePreview();
    //! the dialog removed without its OK or Cancel: the preview taken off,
    //! picks and makings no longer heard
    void dropped();

Q_SIGNALS:
    void currentViewChanged();
    void lostItsView();

protected Q_SLOTS:
    void onStyleChanged();
    void onColorChanged();
    void onWeightChanged();
    void onVisibleChanged();
    void onItemChanged(QTreeWidgetItem* item, int column);
    void onHeaderToggled();
    void onHeaderHovered(bool over);

protected:
    void changeEvent(QEvent *e) override;
    bool eventFilter(QObject* watched, QEvent* event) override;
    void initUi();
    void getDefaults();

    // Gui::SelectionObserver: a pick on the page checks its row
    void onSelectionChanged(const Gui::SelectionChanges& msg) override;
    // App::DocumentObserver: a view recomputed or gone
    void slotDeletedObject(const App::DocumentObject& obj) override;

private:
    //! an edge as a recompute does not renumber it
    struct LineKey
    {
        int kind {0};               //!< 0 projected, 1 cosmetic line, 2 centre line
        std::string tag;            //!< of a cosmetic or centre line
        std::string name;           //!< of a projected edge: its mapped name
        std::string signature;      //!< of a projected edge: its geometry
        bool operator==(const LineKey& other) const;
    };
    //! what the dialog keeps of a view it has shown
    struct ViewLines
    {
        std::string name;                               //!< the view's object name
        std::vector<LineKey> checked;
        std::map<std::string, TechDraw::LineFormat> originals;   //!< by record
        std::set<std::string> created;                  //!< formats the dialog made
        const void* drawn {nullptr};                    //!< the geometry last read
    };

    TechDraw::DrawViewPart* viewOf(const ViewLines& lines) const;
    ViewLines* linesOf(const std::string& name);
    ViewLines& visit(TechDraw::DrawViewPart* view);
    void showView(const std::string& name);
    void fillList();
    void refreshRows();
    LineKey keyOf(TechDraw::DrawViewPart* view, int index) const;
    int indexOf(TechDraw::DrawViewPart* view, const LineKey& key) const;
    bool isChecked(const ViewLines& lines, const LineKey& key) const;
    void setChecked(ViewLines& lines, const LineKey& key, bool on);
    void checkByName(const std::string& subName);
    void takePick(const std::string& doc, const std::string& name, const std::string& subName);
    void stopListening();
    void syncHeader();
    void geometryChanged(const std::string& name);

    // the look
    TechDraw::LineFormat* formatOf(TechDraw::DrawViewPart* view, const LineKey& key,
                                   std::string* record, bool make, ViewLines* lines);
    TechDraw::LineFormat lookOf(TechDraw::DrawViewPart* view, int index) const;
    void remember(ViewLines& lines, const std::string& record, const TechDraw::LineFormat& lf);
    void putBack(ViewLines& lines);
    void preview(ViewLines& lines);
    void previewAll();
    void target(TechDraw::LineFormat& lf) const;
    bool anyFieldChanged() const;
    void commit();

    // the hover paths
    void showHover(const std::vector<int>& indexes);
    void clearHover();

    std::unique_ptr<Ui_TaskLineDecor> ui;
    QTreeWidget* m_list {nullptr};
    LineListHeader* m_header {nullptr};
    QLabel* m_notice {nullptr};
    App::Document* m_doc {nullptr};
    std::vector<ViewLines> m_views;
    std::string m_current;
    std::map<std::string, fastsignals::scoped_connection> m_painted;
    std::vector<QGraphicsItem*> m_hover;
    int m_hoverIndex {-1};
    QPointer<QGraphicsScene> m_hoverScene;
    bool m_filling {false};
    bool m_gone {false};
    bool m_closed {false};

    // the fields, and which of them the user has changed here
    int m_style;
    App::Color m_color;
    double m_weight;
    bool m_visible;
    int m_lineNumber;
    bool m_styleSet {false};
    bool m_colorSet {false};
    bool m_weightSet {false};
    bool m_visibleSet {false};
    bool m_apply;

    TechDraw::LineGenerator* m_lineGenerator;
};

class TaskRestoreLines : public QWidget
{
    Q_OBJECT

public:
    TaskRestoreLines(TechDraw::DrawViewPart* partFeat,
                     TechDrawGui::TaskLineDecor* parent);
    ~TaskRestoreLines() override;
    //! the view the buttons restore, as the list moves to another
    void setView(TechDraw::DrawViewPart* partFeat);

public:
    virtual bool accept();
    virtual bool reject();

protected Q_SLOTS:
    void onAllPressed();
    void onGeometryPressed();
    void onCosmeticPressed();
    void onCenterPressed();

protected:
    void changeEvent(QEvent *e) override;
    void initUi();
    int countInvisibleLines();
    int countInvisibleGeoms();
    int countInvisibleCosmetics();
    int countInvisibleCenters();
    void restoreInvisibleLines();
    void restoreInvisibleGeoms();
    void restoreInvisibleCosmetics();
    void restoreInvisibleCenters();

private:
    std::unique_ptr<Ui_TaskRestoreLines> ui;
    TechDraw::DrawViewPart* m_partFeat;
    TaskLineDecor* m_parent;
};


class TaskDlgLineDecor : public Gui::TaskView::TaskDialog
{
    Q_OBJECT

public:
    TaskDlgLineDecor(TechDraw::DrawViewPart* partFeat,
                     std::vector<std::string> edgeNames);
    //! the views, each with the edges picked on it; the list opens on the
    //! first
    explicit TaskDlgLineDecor(const std::vector<std::pair<TechDraw::DrawViewPart*,
                                                          std::vector<std::string>>>& views);
    ~TaskDlgLineDecor() override;

public:
    /// is called the TaskView when the dialog is opened
    void open() override;
    /// is called by the framework if an button is clicked which has no accept or reject role
    void clicked(int) override;
    /// is called by the framework if the dialog is accepted (Ok)
    bool accept() override;
    /// is called by the framework if the dialog is rejected (Cancel)
    bool reject() override;
    /// is called by the framework if the user presses the help button
    void helpRequested() override { return;}
    /// is called by the framework when the dialog is closed, however
    void closed() override;
    bool isAllowedAlterDocument() const override
    { return false; }

private:
    void build(const std::vector<std::pair<TechDraw::DrawViewPart*,
                                           std::vector<std::string>>>& views);

    TaskLineDecor * widget;
    TaskRestoreLines* restore;
    Gui::TaskView::TaskBox* taskbox;
    Gui::TaskView::TaskBox* restoreBox;
};

} //namespace TechDrawGui

#endif // #ifndef GUI_TASKVIEW_TASKLINEDECOR_H
