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
#include <optional>
#include <set>

#include <QHeaderView>
#include <QPointer>

#include <App/DocumentObserver.h>
#include <Gui/Selection.h>

class QButtonGroup;
class QGraphicsItem;
class QGraphicsScene;
class QLabel;
class QPushButton;
class QTreeWidget;
class QTreeWidgetItem;

namespace App
{
class DocumentObject;
}

namespace Gui::TaskView
{
class TaskBox;
}

namespace TechDraw
{
class LineGenerator;
}

namespace TechDrawGui
{
class Ui_TaskLineDecor;
class LineListDelegate;

//! The line list's header: an eye in its first section that shows or hides
//! the selected rows; it says when the pointer is over it
class LineListHeader : public QHeaderView
{
    Q_OBJECT

public:
    explicit LineListHeader(QWidget* parent = nullptr);

Q_SIGNALS:
    void eyeClicked();
    void hovered(bool over);

protected:
    void paintSection(QPainter* painter, const QRect& rect, int logicalIndex) const override;
    void mousePressEvent(QMouseEvent* event) override;
    bool viewportEvent(QEvent* event) override;
};

//! Change Appearance of Lines: every line of a view in one list, each cell
//! of a row its own editor -- shown, style, weight, colour -- and an edit on
//! a selected row made on every selected row (register 594, the user's design)
class TaskLineDecor : public QWidget,
                      public Gui::SelectionObserver,
                      public App::DocumentObserver
{
    Q_OBJECT

public:
    //! the list's columns
    enum Column
    {
        ColShown = 0,
        ColLine,
        ColStyle,
        ColWeight,
        ColColor,
        ColCount
    };
    //! the rows the filter lets through
    enum Filter
    {
        FilterAll = 0,
        FilterHidden,
        FilterCosmetic,
        FilterChanged
    };

    //! the views to show, each with the edges picked on it; the list opens
    //! on the first, the picked edges selected
    TaskLineDecor(const std::vector<std::pair<TechDraw::DrawViewPart*,
                                              std::vector<std::string>>>& views);
    ~TaskLineDecor() override;

public:
    virtual bool accept();
    virtual bool reject();
    //! the view the list is on, null when it is gone
    TechDraw::DrawViewPart* currentView() const;
    //! whether every view the dialog was opened for is gone
    bool viewGone() const { return m_gone; }
    //! the dialog removed without its OK or Cancel: the preview taken off,
    //! picks and makings no longer heard
    void dropped();
    //! the panel's title: the view the list is on
    QString title() const;

Q_SIGNALS:
    void currentViewChanged();
    void lostItsView();

protected Q_SLOTS:
    void onHeaderEye();
    void onHeaderHovered(bool over);
    void onFilter(int filter);
    void onShowAll();
    void onListSelection();

protected:
    void changeEvent(QEvent *e) override;
    bool eventFilter(QObject* watched, QEvent* event) override;
    void initUi();

    // Gui::SelectionObserver: a pick on the page selects its row
    void onSelectionChanged(const Gui::SelectionChanges& msg) override;
    // App::DocumentObserver: a view recomputed or gone
    void slotDeletedObject(const App::DocumentObject& obj) override;

private:
    friend class LineListDelegate;

    //! an edge as a recompute does not renumber it
    struct LineKey
    {
        int kind {0};               //!< 0 projected, 1 cosmetic line, 2 centre line
        std::string tag;            //!< of a cosmetic or centre line
        std::string name;           //!< of a projected edge: its mapped name
        std::string signature;      //!< of a projected edge: its geometry
        bool operator==(const LineKey& other) const;
    };
    //! what the user set on one line; a field not set is the line's own
    struct Edit
    {
        LineKey key;
        std::optional<int> number;          //!< the line style
        std::optional<App::Color> color;
        std::optional<double> weight;
        std::optional<bool> visible;
    };
    //! what the dialog keeps of a view it has shown
    struct ViewLines
    {
        std::string name;                               //!< the view's object name
        std::vector<LineKey> selected;                  //!< the rows selected
        std::vector<Edit> edits;
        std::map<std::string, TechDraw::LineFormat> originals;   //!< by record
        std::set<std::string> created;                  //!< formats the dialog made
        const void* drawn {nullptr};                    //!< the geometry last read
    };
    //! a field an edit sets
    enum class Field
    {
        Style,
        Color,
        Weight,
        Visible
    };

    TechDraw::DrawViewPart* viewOf(const ViewLines& lines) const;
    ViewLines* linesOf(const std::string& name);
    ViewLines& visit(TechDraw::DrawViewPart* view);
    void showView(const std::string& name);
    void fillList();
    void refreshRows();
    void applyFilter();
    LineKey keyOf(TechDraw::DrawViewPart* view, int index) const;
    int indexOf(TechDraw::DrawViewPart* view, const LineKey& key) const;
    bool sameLine(TechDraw::DrawViewPart* view, const LineKey& a, const LineKey& b) const;
    void selectByName(const std::string& subName);
    void takePick(const std::string& doc, const std::string& name, const std::string& subName);
    void stopListening();
    void geometryChanged(const std::string& name);

    // the edits
    //! the rows an edit on \a item applies to: the selection when the row
    //! is in it, else the row alone
    std::vector<int> rowsFor(QTreeWidgetItem* item) const;
    //! the edge numbers of the rows the list shows selected
    std::vector<int> selectedIndexes() const;
    void setField(const std::vector<int>& indexes, Field field, const QVariant& value);
    void toggleShown(QTreeWidgetItem* item);
    void chooseColor(QTreeWidgetItem* item);
    Edit* editOf(ViewLines& lines, TechDraw::DrawViewPart* view, int index, bool make);
    //! the look of an edge before the dialog
    TechDraw::LineFormat originalOf(TechDraw::DrawViewPart* view, ViewLines& lines,
                                    int index) const;
    static void applyEdit(const Edit& edit, TechDraw::LineFormat& lf);
    bool changed(TechDraw::DrawViewPart* view, ViewLines& lines, int index) const;
    //! the style number the page draws an edge in
    int drawnStyle(TechDraw::DrawViewPart* view, int index) const;

    // the look
    TechDraw::LineFormat* formatOf(TechDraw::DrawViewPart* view, const LineKey& key,
                                   std::string* record, bool make, ViewLines* lines);
    TechDraw::LineFormat lookOf(TechDraw::DrawViewPart* view, int index) const;
    void remember(ViewLines& lines, const std::string& record, const TechDraw::LineFormat& lf);
    void putBack(ViewLines& lines);
    void preview(ViewLines& lines);
    void commit();

    // the hover paths
    void showHover(const std::vector<int>& indexes);
    void clearHover();

    std::unique_ptr<Ui_TaskLineDecor> ui;
    QTreeWidget* m_list {nullptr};
    LineListHeader* m_header {nullptr};
    LineListDelegate* m_delegate {nullptr};
    QButtonGroup* m_filters {nullptr};
    QPushButton* m_showAll {nullptr};
    QLabel* m_notice {nullptr};
    QLabel* m_hint {nullptr};
    App::Document* m_doc {nullptr};
    std::vector<ViewLines> m_views;
    std::string m_current;
    std::map<std::string, fastsignals::scoped_connection> m_painted;
    std::vector<QGraphicsItem*> m_hover;
    int m_hoverIndex {-1};
    QPointer<QGraphicsScene> m_hoverScene;
    int m_filter {FilterAll};
    bool m_filling {false};
    bool m_gone {false};
    bool m_closed {false};

    TechDraw::LineGenerator* m_lineGenerator;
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
    //! the list takes the height the task view has left
    bool needsFullSpace() const override
    { return true; }

private:
    void build(const std::vector<std::pair<TechDraw::DrawViewPart*,
                                           std::vector<std::string>>>& views);

    TaskLineDecor * widget;
    Gui::TaskView::TaskBox* taskbox;
};

} //namespace TechDrawGui

#endif // #ifndef GUI_TASKVIEW_TASKLINEDECOR_H
