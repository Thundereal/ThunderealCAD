/***************************************************************************
 *   Copyright (c) 2004 Jürgen Riegel <juergen.riegel@web.de>              *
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

#include <App/SaveTrigger.h>
#include "Renderer/RenderConfig.h"

#include <functional>

#ifndef _PreComp_
# include <mutex>
# include <optional>
# include <algorithm>
# include <set>
# include <QApplication>
# include <QPointer>
# include <QThread>
# include <QCheckBox>
# include <QFileInfo>
# include <QHBoxLayout>
# include <QLabel>
# include <QLineEdit>
# include <QMessageBox>
# include <QPushButton>
# include <QRadioButton>
# include <QRegularExpression>
# include <QTextStream>
# include <QTimer>
# include <QStatusBar>
# include <QStringList>
# include <QVBoxLayout>
# include <Inventor/actions/SoSearchAction.h>
# include <Inventor/nodes/SoSeparator.h>
#endif

#include <cctype>
#include <sstream>
#include <boost/algorithm/string/predicate.hpp>

#include <App/Actor.h>
#include <App/AutoTransaction.h>
#include <App/Document.h>
#include <App/DocumentObject.h>
#include <App/DocumentParams.h>
#include <App/DocumentObjectGroup.h>
#include <App/PropertyHistory.h>
#include <App/PropertyPythonObject.h>
#include <App/FileBlobManager.h>
#include <App/FileHistory.h>
#include <App/GeoFeatureGroupExtension.h>
#include <App/PropertyFile.h>
#include <App/PropertyLinks.h>
#include <App/TransactionLog.h>
#include <App/TransactionStore.h>
#include <App/Transactions.h>
#include <App/ElementNamingUtils.h>
#include <App/Sentence.h>
#include <App/UnreadPiece.h>
#include <Base/Console.h>
#include <Base/Sequencer.h>
#include <Base/Exception.h>
#include <Base/FileInfo.h>
#include <Base/Matrix.h>
#include <Base/Reader.h>
#include <Base/Writer.h>
#include <Base/Tools.h>

#include "Document.h"
#include "DocumentPy.h"
#include "Application.h"
#include "UndoConsent.h"
#include "Command.h"
#include "Control.h"
#include "DrainCursor.h"
#include "FileDialog.h"
#include "MainWindow.h"
#include "ModelPick.h"
#include "TransactionLogView.h"
#include "MDIView.h"
#include "NotificationArea.h"
#include "OpenEdits.h"
#include "Selection.h"
#include "SoFCUnifiedSelection.h"
#include "TaskOwner.h"
#include "Thumbnail.h"
#include "Tree.h"
#include "TurnBudget.h"
#include "TaskView/TaskPanelHost.h"
#include "View3DInventor.h"
#include "ViewArea.h"
#include "ViewPlacement.h"
#include "View3DInventorViewer.h"
#include "ViewerContext.h"
#include "RenderParams.h"
#include "RenderTiming.h"
#include "ViewParams.h"
#include "ViewProviderDocumentObject.h"
#include "ViewProviderDocumentObjectGroup.h"
#include "ViewProviderGroupExtension.h"
#include "ViewProviderLink.h"
#include "ViewVisibility.h"
#include "ViewProviderShaderObject.h"
#include "WaitCursor.h"
#include "propertyeditor/PropertyItem.h"


FC_LOG_LEVEL_INIT("Gui", true, true)

using namespace Gui;
namespace sp = std::placeholders;

namespace Gui {

struct CameraInfo {
    int id;
    int binding;
    std::string settings;

    CameraInfo(int i, int b, std::string &&s)
        :id(i), binding(b), settings(std::move(s))
    {}
};

/** One object in edit (docs/HandsOnQueue.md entry 232).
 *
 * Started in one view, its viewer. With PerViewEdit off it is the
 * document's only session and every other view joins it; with it on it is
 * that view's alone, and other views of the document may each have one of
 * their own beside it.
 */
struct EditSession
{
    int mode = 0;
    ViewProvider* viewProvider = nullptr;
    ViewProviderDocumentObject* parent = nullptr;
    App::DocumentObject* object = nullptr;
    std::string subname;
    std::string subElement;
    Base::Matrix4D transform;
    ViewerContext* viewer = nullptr;
    /// The view of its own the edit runs in, where that is no 3D view --
    /// a TechDraw page: what tells it from another view's edit, as \a
    /// viewer does for a 3D view's (docs/HandsOnQueue.md entry 232)
    QPointer<MDIView> view;
    /// The session root (Document::editingRoot); rootNode is its node
    /// while the session runs.
    std::unique_ptr<EditingRoot> root;
    CoinPtr<SoNode> rootNode;
    /// The view that took a selection instance of its own for the edit
    QPointer<MDIView> selectionView;
    std::set<const App::DocumentObject*> objs;
    bool wantsRestore = false;
    /// The undo steps this edit opened (Document::editStepsOf())
    std::vector<int> steps;
    /// The step open when the edit started -- the command that started it,
    /// a new object made in it: in the edit's group (docs/MultiViewEdit.md
    /// sec 12.11), not among the steps a Cancel takes back
    int firstStep = 0;
    /// The newest step on the undo stack when the edit started: what is
    /// above it when the edit ends is the edit's, a panel's OK step among
    /// them, which no session records
    int startStep = 0;
    /// Its steps stay undos of their own (Document::keepEditStepsApart)
    bool stepsApart = false;
    /// Being ended (Document::_resetEditSession): what its edit mode does
    /// on the way out -- deleting the edited object -- does not end it
    /// again
    bool ending = false;
    /// Ended because its object is being deleted: nothing to come back to
    bool objectGoes = false;
    /// The panel its edit mode opened as it started, null for an edit
    /// without one (Document::editPanelClosed)
    QPointer<Gui::TaskView::TaskDialog> panel;
    /// Tells this edit from a later one in what is queued for it
    std::shared_ptr<char> token = std::make_shared<char>();
};

namespace {

/** A view provider whose edit mode is being left.
 *
 * It is on the stack for as long, so one deleted by its own unsetEdit() is
 * freed only once that has returned (register 1157).
 */
class LeavingEdit
{
public:
    explicit LeavingEdit(ViewProvider* vp)
        : vp(vp), outer(innermost)
    {
        innermost = this;
    }
    ~LeavingEdit()
    {
        innermost = outer;
        if (gone)
            dispose(vp);
    }
    LeavingEdit(const LeavingEdit&) = delete;
    LeavingEdit& operator=(const LeavingEdit&) = delete;

    /// Delete \a vp, now or as soon as it is off the stack
    static void dispose(ViewProvider* vp)
    {
        if (!keep(vp))
            delete vp;
    }

    /// Whether \a vp is on the stack: it is deleted as it comes off, then
    static bool keep(ViewProvider* vp)
    {
        for (auto l = innermost; l; l = l->outer) {
            if (l->vp == vp) {
                l->gone = true;
                return true;
            }
        }
        return false;
    }

private:
    ViewProvider* vp;
    LeavingEdit* outer;
    bool gone = false;
    static LeavingEdit* innermost;
};

LeavingEdit* LeavingEdit::innermost = nullptr;

/** Every open document, \a own first.
 *
 * What an edit holds is let go of in all of them and not in
 * Application::editDocuments() alone: a document is off that list by the
 * time its edit mode is left, which is when an edit mode deletes what it
 * was editing (register 1157).
 */
std::vector<Document*> documentsFrom(Document* own)
{
    std::vector<Document*> docs {own};
    if (!Application::Instance)
        return docs;
    for (auto appDoc : App::GetApplication().getDocuments()) {
        auto doc = Application::Instance->getDocument(appDoc);
        if (doc && doc != own)
            docs.push_back(doc);
    }
    return docs;
}

} // namespace

// Pimpl class
struct DocumentP
{
    Thumbnail thumb;
    int        _iWinCount;
    int        _iDocId;
    bool       _isClosing;
    bool       _isModified;
    /// Answered "save anyway" to the warning that this save drops content
    /// only the compact format stores. Asked once per document, not once
    /// per press of Ctrl+S.
    bool       _schemaDowngradeAcked = false;
    bool       _isTransacting;
    bool       _hasExpansion;
    bool       _changeViewTouchDocument;
    /// The objects in edit, in the order they were started
    std::vector<std::unique_ptr<EditSession>> _editSessions;
    /// The undo view number of each object's view, by object id
    /// (Document::undoViewIdOf)
    std::map<long, int> _undoViewIds;
    /// The one setEdit() is starting, from when it is made to setEdit()'s
    /// return: whatever the edit mode asks while it starts is about it
    EditSession*                _editStarting = nullptr;
    /// The root a caller gets with no session to ask about
    std::unique_ptr<EditingRoot> _idleEditRoot;
    /// The last session's, to re-enter it (Document::setEditRestore)
    int                         _editModePrevious = 0;
    ViewProvider*               _editViewProviderPrevious = nullptr;
    /// Its object by name: that is asked for, never the pointer, which is
    /// good for comparing alone
    App::DocumentObjectT        _editObjectPrevious;
    bool                        _editWantsRestorePrevious = false;
    void forgetPreviousEdit()
    {
        _editViewProviderPrevious = nullptr;
        _editObjectPrevious = App::DocumentObjectT();
        _editWantsRestorePrevious = false;
    }
    /// setEdit() is ending the edits the one it starts replaces. Only such
    /// an end is an interruption a session's wantsRestore asks to come back
    /// from; one the user asked for (Std_ResetEdit, Escape, a dialog's
    /// button) is the end of it.
    bool                        _editInterrupting = false;

    /** The session a call acts on.
     *
     * The one being started; else the one of the view being handled
     * (ViewerContext::current(), a view that joined a shared session
     * included) -- and none for a served client's view that is in none;
     * else the active 3D view's; else, with PerViewEdit on, that of the
     * active view of another kind (a TechDraw page), none for one in no
     * edit, as for a 3D view; else, with no view to ask (a served
     * document) or one edit at a time, the latest.
     */
    EditSession* currentSession(const Document *doc) const
    {
        if (_editStarting)
            return _editStarting;
        if (_editSessions.empty())
            return nullptr;
        if (ViewerContext *current = ViewerContext::current()) {
            if (EditSession *s = sessionOf(current))
                return s;
            if (current->cameraIsRemote())
                return nullptr;
        }
        MDIView *active = doc->getActiveView();
        if (auto view3d = dynamic_cast<View3DInventor *>(active))
            return sessionOf(view3d->getViewer());
        if (active && ViewParams::getPerViewEdit())
            return sessionIn(active);
        return _editSessions.back().get();
    }

    /// The session a call that describes "the" edit means: the current
    /// one, else the latest -- as there was one edit before
    EditSession* describedSession(const Document *doc) const
    {
        if (EditSession *s = currentSession(doc))
            return s;
        return _editSessions.empty() ? nullptr : _editSessions.back().get();
    }

    /// The session \a viewer started or joined, null for none
    EditSession* sessionOf(const ViewerContext *viewer) const
    {
        if (!viewer)
            return nullptr;
        for (auto &s : _editSessions) {
            if (s->viewer == viewer)
                return s.get();
        }
        // A joiner of a shared session: the session's view provider, and
        // a session's root is its own
        if (ViewProvider *vp = viewer->getEditingViewProvider()) {
            for (auto &s : _editSessions) {
                if (s->viewProvider == vp && s->root.get() == viewer->editingRoot())
                    return s.get();
            }
        }
        return nullptr;
    }

    /// The session started in \a view: its 3D view's, or one that runs
    /// in a view of its own (a page); for a container (Gui::ViewArea), its
    /// active embedded view's. Null for none -- and for a 3D view that
    /// only joined a session (sessionOf() finds that).
    EditSession* sessionIn(const MDIView *view) const
    {
        if (!view)
            return nullptr;
        const TaskOwner owner(const_cast<MDIView *>(view));
        for (auto &s : _editSessions) {
            if (ownerOf(s.get()) == owner)
                return s.get();
        }
        return nullptr;
    }

    /// The view \a s runs in, as the task panels know it
    static TaskOwner ownerOf(const EditSession *s)
    {
        if (!s)
            return TaskOwner();
        if (s->viewer)
            return TaskOwner(s->viewer);
        return TaskOwner(s->view.data());
    }

    /// The session editing \a obj, null for none
    EditSession* sessionEditing(const App::DocumentObject *obj) const
    {
        for (auto &s : _editSessions) {
            if (s->object == obj)
                return s.get();
        }
        return nullptr;
    }

    std::vector<CameraInfo>     _savedViews;
    std::map<int, std::string>  _view3DContents;
    /// Saved split-view containers: the layout string plus the leaf
    /// token of the maximized cell (empty = none) -- docs/SplitViews.md
    /// sec 5.6.
    std::vector<std::pair<std::string, std::string>> _viewAreaLayouts;
    /// Objects shown while the layouts wait: holdObjectView()
    std::vector<std::string> _heldObjectViews;
    /// The file carried the layout records (its Camera has "viewareas"),
    /// so they say which object views were open -- hasObjectViewRecords()
    bool _objectViewRecords = false;
    /// The name each of them was saved under, see Gui::BaseView.
    std::map<int, std::string>  _view3DNames;
    /// Where the task panel of a view that is no 3D view goes, by the
    /// token the layouts name such a view by (O:<object>); see
    /// Document::savedViewTaskState.
    std::map<std::string, Document::ViewTaskState> _viewTaskStates;

    Application*    _pcAppWnd;
    // the doc/Document
    App::Document*  _pcDocument;
    /// List of all registered views
    std::list<Gui::BaseView*> baseViews;
    /// List of all registered views
    std::list<Gui::BaseView*> passiveViews;
    std::map<const App::DocumentObject*,ViewProviderDocumentObject*> _ViewProviderMap;
    /** Which object each split-XML entry of the save in progress is for.
     *
     * The entry used to be read back as `<object name>.Gui.xml`, which makes
     * the file name an identity -- and a name a file system will take is not
     * always the name an object has. See App::Document's own map.
     */
    std::map<std::string, const App::DocumentObject*> _splitXmlEntries;
    /// By the file of a view in a folder the name of its object, as they are read
    std::map<std::string, std::string> _viewFiles;
    /// By the object's id the files of those that are no XML (register 1607)
    std::map<long, Base::LostDocFile> _unreadViewFiles;
    std::map<SoSeparator *,ViewProviderDocumentObject*> _CoinMap;
    std::map<std::string,ViewProvider*> _ViewProviderMapAnnotation;
    std::vector<const App::DocumentObject*> _redoObjects;

    // cache map from view provider to its 3D claimed children
    std::unordered_map<const ViewProvider*,std::vector<App::DocumentObject*> > _ChildrenMap;
    // Children a container claimed in 3D while their view provider was
    // still being created (not yet announced), and the containers to
    // claim them again once it is: handleChildren3D.
    std::unordered_map<const App::DocumentObject*,
                       std::vector<const App::DocumentObject*>> _UnannouncedClaims;

    // Gui-side share of a document load: the per-object finishRestoring()
    // calls, counted so the App restore line can be read against them, and
    // split from the scene-graph work that follows each one.
    FC_DURATION _restoreVpTime {0};
    FC_DURATION _restoreSceneTime {0};
    std::size_t _restoreVpCount = 0;

    // The other Gui share of a load, the one hiding inside App's create
    // pass: what each slotNewObject spends building the view provider,
    // attaching it (which includes its Python binding), sweeping its
    // properties in updateView, inserting it into the 3D views, and
    // announcing it. Split, because deciding what a restore can defer
    // starts with knowing which of these the time is in.
    FC_DURATION _newObjInstTime {0};
    FC_DURATION _newObjAttachTime {0};
    FC_DURATION _newObjUpdateTime {0};
    FC_DURATION _newObjViewTime {0};
    FC_DURATION _newObjAnnounceTime {0};

    /** What a progressive load parked instead of building.
     *
     * A restore under ProgressiveLoad creates no view providers inside the
     * blocking window: the create pass skips them, and the GuiDocument.xml
     * pass captures each <ViewProvider> element verbatim into _deferBuf
     * instead of restoring it. After the load lets go, a slice loop walks
     * one progressive reader over the buffer and gives every object its
     * view provider -- built, restored, finished -- a budget at a time,
     * returning to the event loop in between.
     */
    std::string _deferBuf;
    std::string _deferScratch;
    std::size_t _deferCount = 0;
    int _deferFileVersion = 0;
    int _deferDocSchema = 0;
    /// Which release wrote the document, for the properties replayed later.
    /// A colour's alpha means different things across it
    /// (Base::alphaIsOpacity), so a reader that does not carry this reads
    /// every colour in the parked record by the wrong convention.
    std::string _deferProgramVersion;
    std::unique_ptr<std::istringstream> _deferStream;
    std::unique_ptr<Base::XMLReader> _deferReader;
    bool _deferVPs = false;       // this load parks its view providers
    bool _deferEdited = false;    // changed since, by no slice of the drain
    bool _deferApplying = false;  // a drain slice is building them now
    // Visibility given to an object while the drain still owed it its
    // record -- by the user, a script, a recompute -- and re-applied over
    // that record once its view provider is finished (phase four).
    std::unordered_map<const App::DocumentObject*, bool> _deferUserVisibility;
    // Properties App::Document::afterRestore() changed -- a migration in
    // onDocumentRestored(), say -- while this document's view providers
    // were parked. Eagerly those updates come after GuiDocument.xml was
    // read, and overrule it; the drain's sweep (phase two) would deliver
    // them BEFORE the records, which then won. Replayed in phase four,
    // just before each object is finished, as afterRestore() has it.
    std::unordered_map<const App::DocumentObject*, std::vector<std::string>> _deferLateChanges;
    bool _deferRecordsRead = false;  // GuiDocument.xml parked: what changes now is late
    bool _deferScheduled = false;
    // Which load the drain's timers are for: a timer armed by an earlier
    // load into this document finds another number here and does nothing.
    // Numbered across all documents, so that a document closed and opened
    // again under its name is never taken for the one before
    unsigned _deferLoad = 0;
    // Closed from inside a slice of its own drain (beforeDelete()): this
    // document and its App document are not deleted by the close, but by
    // the slice once it has unwound (runDeferredRestoreSlice()).
    bool _deferClosedUnder = false;
    bool _deferBurialPosted = false;
    // The drain runs in the eager load's order: every object gets its view
    // provider, then every property its update (the sweep), then the parked
    // records are replayed onto them, then each is finished. Creating them
    // all first restores the eager path's invariant -- a parent's
    // properties are never applied while its children have no view
    // provider -- which is what keeps the link machinery linear; the
    // records after the updates are the other half of it -- the saved
    // state overrules what a handler does on an update.
    bool _deferCreated = false;
    bool _deferSwept = false;     // phase two done: every update applied
    bool _deferCapturedApplied = false;  // phase three put them back
    // The record of a view provider restored at once
    // (restoreCapturedViewProvider) precedes the sweep; phase three replays
    // it again, after the updates, as every other record is replayed --
    // the XML itself, so a legacy property name migrates as it did at load
    // (copying 'ShapeColor' by name undid the colour it had migrated to).
    // What the XML only names by an archive entry cannot be read twice:
    // those properties are copied as the sweep begins, once phase zero has
    // served the entries (a DiffuseColor.bin arrives after its record), and
    // pasted after the replay. By object name -- the document is live
    // between slices.
    struct CapturedRecord {
        std::string object;
        std::string xml;
        std::vector<std::pair<std::string, std::unique_ptr<App::Property>>> fileProps;
    };
    std::vector<CapturedRecord> _deferCaptured;
    // How far phase three has replayed them. In slices, like every other
    // phase: these are the records of every view provider that names an
    // archive entry -- a colour array, so nearly all of a CAD document's.
    std::size_t _deferCapturedPos = 0;
    bool _deferPhase1 = false;    // creating, not yet restoring
    // Both phases walk the objects the document had when the drain
    // started, by name: the document is live between slices and an index
    // into its object array does not survive a deletion. See DrainCursor.h.
    DrainCursor _deferCreate;
    DrainCursor _deferSweep;
    DrainCursor _deferFinish;
    std::size_t _deferSlices = 0;
    std::size_t _deferBuilt = 0;
    FC_DURATION _deferSpent {0};
    // The longest of its slices: what the slice budget is a promise about
    FC_DURATION _deferLongest {0};
    // What the drain knows of the event loop between its slices: a slice
    // grows with what a frame costs (TurnBudget.h)
    TurnPace _deferPace {"view provider drain"};
    // The drain's progress indicator (KeepInteractive -- it reports, it
    // does not take the window away), one step per object unit over all
    // three phases. Without it the stretch between the open returning
    // and the visual build starting showed a dead status bar.
    std::unique_ptr<Base::SequencerLauncher> _deferSeq;
    // The drain's own split, next to the slotNewObject one (_newObj*,
    // which during a deferred load only the drain feeds): what the
    // property replay costs against what finishing the view provider does.
    FC_DURATION _deferReadTime {0};
    FC_DURATION _deferFinishTime {0};
    FC_DURATION _deferSweepTime {0};   // phase two, the updateView sweep
    FC_DURATION _deferModeTime {0};    // ...and its setModeSwitch share

    /** What a <Defaults> block says a view provider class holds.
     *
     * Restored into a view provider built for the purpose, and reduced to the
     * properties the record actually moved off what this machine's
     * constructor produces. That list is usually empty -- the file was
     * written by a build and a preference set that agree with this one -- and
     * then a document's view providers cost nothing to default. When it is
     * not empty, those few properties are pasted onto every view provider of
     * the class, which is what keeps a document looking the same on a machine
     * whose preferences differ from the author's.
     */
    struct RestoreDefaults {
        std::unique_ptr<ViewProvider> proto;
        std::vector<std::string> names;
    };
    std::map<std::string, RestoreDefaults> _restoreDefaults;

    // Reference counted view providers that are 3D claimed by other object.
    // These view providers shouldn't appear at secen graph root.
    std::unordered_map<const ViewProvider*, int> _ClaimedViewProviders;

    // View providers whose children are to be regrouped once the walk of a
    // scene root that was under way when it was asked for is over
    // (Document::handleChildren3D), and whether the call that does it is
    // queued
    std::set<ViewProvider*> _Children3DLater;
    bool _Children3DScheduled = false;

    using Connection = fastsignals::connection;
    // The two blockers below need connections that were made blockable at
    // connect time -- see Base::ConnectionBlocker.
    using AdvancedConnection = fastsignals::advanced_connection;
    Connection connectNewObject;
    Connection connectDelObject;
    Connection connectCngObject;
    Connection connectEdited;
    Connection connectRenObject;
    AdvancedConnection connectActObject;
    Connection connectSaveDocument;
    Connection connectFinishSave;
    Connection connectCollectFiles;
    Connection connectRestDocument;
    Connection connectStartLoadDocument;
    Connection connectFinishLoadDocument;
    Connection connectShowHidden;
    Connection connectFinishRestoreObject;
    Connection connectExportObjects;
    Connection connectImportObjects;
    Connection connectFinishImportObjects;
    Connection connectUndoDocument;
    Connection connectRedoDocument;
    Connection connectRecomputed;
    Connection connectRecomputeEnded;
    Connection connectSkipRecompute;
    Connection connectTransactionAppend;
    Connection connectOpenTransaction;
    Connection connectTransactionRemove;
    Connection connectPinsReleased;
    Connection connectLogKept;
    Connection connectRevertFailed;
    Connection connectAskChanged;
    Connection connectBranches;
    Connection connectSaveMerge;
    Connection connectAssignLook;
    Connection connectTouchedObject;
    Connection connectPurgeTouchedObject;
    Connection connectChangePropertyEditor;
    Connection connectOnTopObject;
    AdvancedConnection connectChangeDocument;

    using ConnectionBlock = fastsignals::shared_connection_block;
    ConnectionBlock connectActObjectBlocker;
    ConnectionBlock connectChangeDocumentBlocker;

    /// The LEGACY on-top store (docs/CoinRetirement.md 5.12): a dynamic
    /// property on the APP document, keyed by a view id the next
    /// session renumbers from a counter. Read-only now -- the values
    /// live in each view's OnTopObjects property, and this is consulted
    /// once on restore to migrate an old file.
    App::PropertyStringList * getOnTopProperty(App::Document *doc) {
        try {
            if (!doc)
                return nullptr;
            auto prop = doc->getPropertyByName("OnTopObjects");
            if (prop && prop->isDerivedFrom(App::PropertyStringList::getClassTypeId()))
                return static_cast<App::PropertyStringList*>(prop);
        } catch (Base::Exception &e) {
            e.ReportException();
        }
        return nullptr;
    }
};
} // namespace Gui

/* TRANSLATOR Gui::Document */

/// @namespace Gui @class Document

int Document::_iDocCount = 0;

Document::Document(App::Document* pcDocument,Application * app)
{
    d = new DocumentP;
    d->_iWinCount = 1;
    // new instance
    d->_iDocId = (++_iDocCount);
    d->_isClosing = false;
    d->_isModified = false;
    d->_isTransacting = false;
    d->_hasExpansion = false;
    d->_pcAppWnd = app;
    d->_pcDocument = pcDocument;
    d->thumb.setUpdateOnSave(pcDocument->SaveThumbnail.getValue());

    //NOLINTBEGIN
    // Setup the connections
    d->connectNewObject = pcDocument->signalNewObject.connect
        (std::bind(&Gui::Document::slotNewObject, this, sp::_1), fastsignals::at_front);
    d->connectDelObject = pcDocument->signalDeletedObject.connect
        (std::bind(&Gui::Document::slotDeletedObject, this, sp::_1));
    d->connectCngObject = pcDocument->signalChangedObject.connect
        (std::bind(&Gui::Document::slotChangedObject, this, sp::_1, sp::_2));
    // Which writes and touches are edits is App's to say, once
    // (App/WriteScope.h): the one place a change marks the document modified
    d->connectEdited = pcDocument->signalEdited.connect(
        [this](const App::Document&) {
            if (!isModified())
                setModified(true);
        });
    d->connectRenObject = pcDocument->signalRelabelObject.connect
        (std::bind(&Gui::Document::slotRelabelObject, this, sp::_1));
    d->connectActObject = pcDocument->signalActivatedObject.connect
        (std::bind(&Gui::Document::slotActivatedObject, this, sp::_1),
         fastsignals::advanced_tag {});
    d->connectActObjectBlocker = fastsignals::shared_connection_block
        (d->connectActObject, false);
    d->connectSaveDocument = pcDocument->signalSaveDocument.connect
        (std::bind(&Gui::Document::Save, this, sp::_1));
    // A save of the document's own file, however it was asked for -- the
    // Save command, or App's save() from Python, a macro, an addon -- leaves
    // nothing unsaved: the mark goes. A copy written elsewhere (saveCopy), a
    // version's file, an auto-save or a log snapshot (these last two emit
    // nothing) leave it as it was (register 520).
    d->connectFinishSave = pcDocument->signalFinishSave.connect(
        [this](const App::Document& doc, const std::string& file) {
            if (file.empty() || file != doc.FileName.getStrValue()) {
                return;
            }
            // the mark is on the views: on the GUI's thread
            if (QThread::currentThread() == qApp->thread()) {
                setModified(false);
            }
            else {
                QPointer<QObject> guard(getMainWindow());
                const std::string name = doc.getName();
                QMetaObject::invokeMethod(
                    qApp,
                    [guard, name]() {
                        auto gdoc = guard ? Application::Instance->getDocument(name.c_str())
                                          : nullptr;
                        if (gdoc) {
                            gdoc->setModified(false);
                        }
                    },
                    Qt::QueuedConnection);
            }
        });
    d->connectCollectFiles = pcDocument->signalCollectFiles.connect
        (std::bind(&Gui::Document::collectFiles, this, sp::_1, sp::_2));
    d->connectRestDocument = pcDocument->signalRestoreDocument.connect
        (std::bind(&Gui::Document::Restore, this, sp::_1));
    d->connectStartLoadDocument = App::GetApplication().signalStartRestoreDocument.connect
        (std::bind(&Gui::Document::slotStartRestoreDocument, this, sp::_1));
    d->connectFinishLoadDocument = App::GetApplication().signalFinishRestoreDocument.connect
        (std::bind(&Gui::Document::slotFinishRestoreDocument, this, sp::_1));
    d->connectShowHidden = App::GetApplication().signalShowHidden.connect
        (std::bind(&Gui::Document::slotShowHidden, this, sp::_1));

    d->connectChangePropertyEditor = pcDocument->signalChangePropertyEditor.connect
        (std::bind(&Gui::Document::slotChangePropertyEditor, this, sp::_1, sp::_2));
    // The same slot, but not for what App writes of its own accord and says
    // is no change of the document (Property::NoModify): the version and the
    // history a save stamps, which a saved copy stamps too (register 1291)
    d->connectChangeDocument = d->_pcDocument->signalChanged.connect(
        [this](const App::Document& doc, const App::Property& prop) {
            // Nor what a version's own document is called, by its branch and number
            const bool named = doc.testStatus(App::Document::VersionDoc)
                && (&prop == &doc.Label || &prop == &doc.FileName);
            if (!named && !prop.testStatus(App::Property::NoModify))
                slotChangePropertyEditor(doc, prop);
        },
        fastsignals::advanced_tag {});
    d->connectChangeDocumentBlocker = fastsignals::shared_connection_block
        (d->connectChangeDocument, true);
    d->connectFinishRestoreObject = pcDocument->signalFinishRestoreObject.connect
        (std::bind(&Gui::Document::slotFinishRestoreObject, this, sp::_1));
    d->connectExportObjects = pcDocument->signalExportViewObjects.connect
        (std::bind(&Gui::Document::exportObjects, this, sp::_1, sp::_2));
    d->connectImportObjects = pcDocument->signalImportViewObjects.connect
        (std::bind(&Gui::Document::importObjects, this, sp::_1, sp::_2, sp::_3));
    d->connectFinishImportObjects = pcDocument->signalFinishImportObjects.connect
        (std::bind(&Gui::Document::slotFinishImportObjects, this, sp::_1));

    d->connectUndoDocument = pcDocument->signalUndo.connect
        (std::bind(&Gui::Document::slotUndoDocument, this, sp::_1));
    d->connectRedoDocument = pcDocument->signalRedo.connect
        (std::bind(&Gui::Document::slotRedoDocument, this, sp::_1));
    d->connectRecomputed = pcDocument->signalRecomputed.connect
        (std::bind(&Gui::Document::slotRecomputed, this, sp::_1, sp::_2));
    // sent also where a recompute is broken off, which signalRecomputed is not
    d->connectRecomputeEnded = pcDocument->signalRecomputeEnded.connect
        ([](const App::Document&) { ViewProviderGroupExtension::recomputeEnded(); });
    d->connectSkipRecompute = pcDocument->signalSkipRecompute.connect
        (std::bind(&Gui::Document::slotSkipRecompute, this, sp::_1, sp::_2));
    d->connectTouchedObject = pcDocument->signalTouchedObject.connect
        (std::bind(&Gui::Document::slotTouchedObject, this, sp::_1));
    d->connectPurgeTouchedObject = pcDocument->signalPurgeTouchedObject.connect
        (std::bind(&Gui::Document::slotTouchedObject, this, sp::_1));

    d->connectTransactionAppend = pcDocument->signalTransactionAppend.connect
        (std::bind(&Gui::Document::slotTransactionAppend, this, sp::_1, sp::_2));
    // A step of an edit's own, where the code running says whose
    // (EditStepScope, docs/HandsOnQueue.md entry 232)
    d->connectOpenTransaction = pcDocument->signalOpenTransaction.connect(
        [this](const App::Document &doc, std::string) {
            EditSession *s = nullptr;
            if (!EditStepScope::isSet())
                s = d->sessionOf(ViewerContext::current());
            else if (const ViewProvider *vp = EditStepScope::current()) {
                for (auto &session : d->_editSessions) {
                    if (session->viewProvider == vp)
                        s = session.get();
                }
            }
            else
                s = d->sessionOf(EditStepScope::viewerInside());
            if (s)
                s->steps.push_back(doc.getBookedTransactionID());
        });
    d->connectTransactionRemove = pcDocument->signalTransactionRemove.connect
        (std::bind(&Gui::Document::slotTransactionRemove, this, sp::_1, sp::_2));
    d->connectPinsReleased = pcDocument->signalPinsReleased.connect
        (std::bind(&Gui::Document::slotPinsReleased, this, sp::_1));
    //NOLINTEND
    // What is kept is written by the next save (TransactionLogJournal.md 32.11),
    // so keeping or letting go is a change of the file like any other.
    d->connectLogKept = pcDocument->signalLogKeptChanged.connect(
        [this](const App::Document&) { setModified(true); });
    // It is not what its file has. Once what the read put off is made: the end
    // of that says the document is as it was read
    d->connectRevertFailed = pcDocument->signalRevertFailed.connect([this](const App::Document&) {
        flushDeferredRestore();
        setModified(true);
    });
    d->connectAskChanged = pcDocument->signalAskChanged.connect(
        [this](const App::Document&, bool& changed) { changed = isModified(); });
    // So is a branch made, moved, merged or let go (sec 35.18): a set's
    // import gives a file of it a branch in that file's history, which only
    // its save writes -- closed unsaved, the branch was gone with no word.
    // Not a branch's or a version's own document, which is not saved.
    // An assigned paste's look (sec 35.18): what the copy's view provider
    // read of the paste, the live one's -- as changes of the step, so an
    // undo takes them back. Not the copy's visibility: a paste hides it.
    d->connectAssignLook = pcDocument->signalAssignLook.connect(
        [this](const App::Document&,
               const std::vector<std::pair<App::DocumentObject*, App::DocumentObject*>>& pairs) {
            for (const auto& [copy, live] : pairs) {
                auto from = getViewProvider(copy);
                auto to = getViewProvider(live);
                if (!from || !to)
                    continue;
                std::vector<App::Property*> props;
                from->getPropertyList(props);
                for (auto prop : props) {
                    const char* name = prop->getName();
                    if (!name || std::strcmp(name, "Visibility") == 0
                            || prop->testStatus(App::Property::Transient)
                            || (from->getPropertyType(prop) & (App::Prop_Transient
                                                               | App::Prop_NoPersist
                                                               | App::Prop_Output)))
                        continue;
                    auto mine = to->getPropertyByName(name);
                    if (!mine || mine->getTypeId() != prop->getTypeId() || mine->isSame(*prop))
                        continue;
                    try {
                        std::unique_ptr<App::Property> value(prop->Copy());
                        mine->Paste(*value);
                    }
                    catch (Base::Exception& e) {
                        FC_WARN(live->getFullName() << ": the look's " << name
                                << " not taken: " << e.what());
                    }
                }
            }
        });
    // A save stopped at the merge of what another process saved into the
    // file (docs/TransactionLogJournal.md sec 29.8): the log panel puts the merge
    // to the user once the save has returned.
    d->connectSaveMerge = pcDocument->signalSaveMergeConflict.connect(
        [](const App::Document& doc, const std::string& branch) {
            // Docked or not: the panel exists whether the workbench shows it.
            auto main = getMainWindow();
            auto view = main ? main->findChild<DockWnd::TransactionLogView*>() : nullptr;
            if (view)
                QMetaObject::invokeMethod(view, "mergeSaved", Qt::QueuedConnection,
                                          Q_ARG(QString, QString::fromUtf8(doc.getName())),
                                          Q_ARG(QString, QString::fromStdString(branch)));
        });
    d->connectBranches = pcDocument->signalBranchesChanged.connect(
        [this](const App::Document& doc) {
            if (!doc.testStatus(App::Document::VersionDoc)
                    && !doc.testStatus(App::Document::TempDoc))
                setModified(true);
        });

    // The on-top set is stored in each view's own OnTopObjects property
    // (docs/CoinRetirement.md 5.12), so every change to it has to reach
    // that property -- this is the only writer.
    d->connectOnTopObject = signalOnTopObject.connect(
        [this](int, const App::SubObjectT &) { snapshotOnTopObjects(); });

    // pointer to the python class
    // NOTE: As this Python object doesn't get returned to the interpreter we
    // mustn't increment it (Werner Jan-12-2006)
    _pcDocPy = new Gui::DocumentPy(this);

    if (App::DocumentParams::getUsingUndo()) {
        d->_pcDocument->setUndoMode(1);
        // set the maximum stack size
        d->_pcDocument->setMaxUndoStackSize(App::DocumentParams::getMaxUndoSize());
    }

    d->_changeViewTouchDocument = App::DocumentParams::getChangeViewProviderTouchDocument();
}

Document::~Document()
{
    // disconnect everything to avoid to be double-deleted
    // in case an exception is raised somewhere
    d->connectNewObject.disconnect();
    d->connectDelObject.disconnect();
    d->connectCngObject.disconnect();
    d->connectEdited.disconnect();
    d->connectRenObject.disconnect();
    d->connectActObject.disconnect();
    d->connectSaveDocument.disconnect();
    d->connectFinishSave.disconnect();
    d->connectCollectFiles.disconnect();
    d->connectRestDocument.disconnect();
    d->connectStartLoadDocument.disconnect();
    d->connectFinishLoadDocument.disconnect();
    d->connectShowHidden.disconnect();
    d->connectFinishRestoreObject.disconnect();
    d->connectExportObjects.disconnect();
    d->connectImportObjects.disconnect();
    d->connectFinishImportObjects.disconnect();
    d->connectUndoDocument.disconnect();
    d->connectRedoDocument.disconnect();
    d->connectRecomputed.disconnect();
    d->connectRecomputeEnded.disconnect();
    d->connectSkipRecompute.disconnect();
    d->connectTransactionAppend.disconnect();
    d->connectOpenTransaction.disconnect();
    d->connectTransactionRemove.disconnect();
    d->connectLogKept.disconnect();
    d->connectRevertFailed.disconnect();
    d->connectAskChanged.disconnect();
    d->connectBranches.disconnect();
    d->connectSaveMerge.disconnect();
    d->connectAssignLook.disconnect();
    d->connectTouchedObject.disconnect();
    d->connectPurgeTouchedObject.disconnect();
    d->connectChangePropertyEditor.disconnect();
    d->connectOnTopObject.disconnect();
    d->connectChangeDocument.disconnect();
    d->connectPinsReleased.disconnect();

    // e.g. if document gets closed from within a Python command
    d->_isClosing = true;
    // calls Document::detachView() and alter the view list
    std::list<Gui::BaseView*> temp = d->baseViews;
    for(auto & it : temp)
        it->deleteSelf();

    std::map<const App::DocumentObject*,ViewProviderDocumentObject*>::iterator jt;
    for (jt = d->_ViewProviderMap.begin();jt != d->_ViewProviderMap.end(); ++jt)
        LeavingEdit::dispose(jt->second);
    std::map<std::string,ViewProvider*>::iterator it2;
    for (it2 = d->_ViewProviderMapAnnotation.begin();it2 != d->_ViewProviderMapAnnotation.end(); ++it2)
        delete it2->second;

    // remove the reference from the object
    Base::PyGILStateLocker lock;
    _pcDocPy->setInvalid();
    _pcDocPy->DecRef();
    delete d;
}

//*****************************************************************************************************
// 3D viewer handling
//*****************************************************************************************************

namespace {

/** The session setEdit() starts, for as long as it is starting: dropped
 * again when setEdit() fails -- that one alone, another view's session
 * runs on -- and the document out of edit when it was the only one.
 */
struct EditStartGuard {
    EditStartGuard(Document *doc, DocumentP *d, EditSession *s) : doc(doc), d(d), s(s)
    {
        d->_editStarting = s;
    }

    ~EditStartGuard()
    {
        if (d->_editStarting == s)
            d->_editStarting = nullptr;
        if (!active)
            return;
        auto it = std::find_if(d->_editSessions.begin(), d->_editSessions.end(),
                [this](const std::unique_ptr<EditSession> &e) { return e.get() == s; });
        if (it != d->_editSessions.end()) {
            if (s->root)
                s->root->endSession();
            d->_editSessions.erase(it);
        }
        if (d->_editSessions.empty())
            Application::Instance->unsetEditDocument(doc);
    }

    Document *doc;
    DocumentP *d;
    EditSession *s;
    bool active = true;
};

} // namespace

namespace {

/** Refuse an edit of \a obj, which \a editDoc's edit has: say in which
 * view, and offer to go there (docs/HandsOnQueue.md entry 232).
 *
 * Not modal: setEdit() is called from scripts and from a served client's
 * request as well as from a click, and none of them may be held up by a
 * box. A client's request gets no desktop box at all.
 */
/** Whether an edit of \a vp in mode \a mode cannot run beside the
 * session \a s (PerViewEdit): \a s holds a transaction open across its
 * user's work, or the new edit would -- a second would commit the first
 * one's work in progress (docs/HandsOnQueue.md entry 232)
 */
bool cannotRunBeside(const EditSession &s, const ViewProvider *vp, int mode)
{
    return !s.viewProvider || s.viewProvider->editHoldsTransaction(s.mode)
        || vp->editHoldsTransaction(mode);
}

void refuseEditInUse(const App::DocumentObject *obj, Gui::Document *editDoc,
                     MDIView *holderView = nullptr)
{
    QPointer<MDIView> view = holderView;
    if (!view) {
        ViewerContext *viewer = editDoc->editingViewer();
        view = viewer ? TaskOwner(viewer).mdiView() : nullptr;
    }
    QString where = view ? view->windowTitle().remove(QStringLiteral("[*]"))
                         : QObject::tr("another view");
    const QString label = QString::fromUtf8(obj->Label.getValue());
    Base::Console().Warning("%s is being edited in %s\n",
                            label.toUtf8().constData(), where.toUtf8().constData());

    ViewerContext *asking = ViewerContext::current();
    if ((asking && asking->cameraIsRemote()) || !getMainWindow())
        return;
    auto box = new QMessageBox(QMessageBox::Information,
                               QObject::tr("Already in edit"),
                               QObject::tr("%1 is being edited in %2.").arg(label, where),
                               QMessageBox::Close, getMainWindow());
    box->setObjectName(QStringLiteral("EditInUse"));
    box->setAttribute(Qt::WA_DeleteOnClose);
    if (view) {
        QPushButton *go = box->addButton(QObject::tr("Go there"), QMessageBox::AcceptRole);
        QObject::connect(go, &QPushButton::clicked, [view]() {
            if (view)
                getMainWindow()->setActiveWindow(view);
        });
    }
    for (auto vp : OpenEdits::of(editDoc)) {
        if (vp->getObject() != obj)
            continue;
        QPushButton *end = box->addButton(QObject::tr("Finish that edit"), QMessageBox::AcceptRole);
        QObject::connect(end, &QPushButton::clicked,
                [vp, name = std::string(editDoc->getDocument()->getName())]() {
            QTimer::singleShot(0, getMainWindow(), [vp, name]() {
                auto doc = Application::Instance->getDocument(name.c_str());
                if (doc && doc->isEditViewProvider(vp))
                    OpenEdits::finish(doc, vp);
            });
        });
        break;
    }
    box->setModal(false);
    box->show();
}

} // namespace

/// The parent an edit is started under when nothing on screen says so: the
/// object's one containing path, by the document model's own account.
///
/// setEdit() with no subname asks the selection context, then the
/// selection, then the tree (checkTopParent) -- and the tree answers only
/// for an object it already shows. A script that makes an object and edits
/// it at once found no item yet, and the object became its own parent: an
/// edit outside its body, so a PartDesign panel had no body to take a pick
/// in, and a dress-up feature showed no preview (2026-12-06). The document
/// knows the containers whatever the tree has caught up with. Taken only
/// when it is ONE path: an object reached through several parents, or
/// through a link to its parent as well, stays its own parent as before,
/// as does one in no container, and a parent in another document.
static void parentFromDocument(App::DocumentObject *obj, App::DocumentObject *&parent,
                               std::string &subname)
{
    App::DocumentObject *top = nullptr;
    std::string sub;
    // (the same path comes once for each time the parent links the object)
    for (auto &path : obj->getParents()) {
        if (!path.first)
            continue;
        if (!top) {
            top = path.first;
            sub = path.second;
        }
        else if (top != path.first || sub != path.second) {
            FC_LOG("editing " << obj->getFullName() << ": more than one parent path, "
                   "editing it as its own parent");
            return;
        }
    }
    if (!top || top->getDocument() != obj->getDocument()
            || top->getSubObject(sub.c_str()) != obj)
        return;
    parent = top;
    subname = std::move(sub);
}

/// The objects a script removed while they were edited go once the event that
/// ended the edit is done: the step its OK opened is committed then. One that
/// has to wait for a step still open is tried again.
static void removeAfterEdits(int delay = 0)
{
    static bool due = false;
    if (due)
        return;
    due = true;
    QTimer::singleShot(delay, qApp, []() {
        due = false;
        if (App::Document::removeAfterEdits())
            removeAfterEdits(200);
    });
}

bool Document::setEdit(Gui::ViewProvider* p, int ModNum, const char *subname)
{
    static bool _Busy;
    if (_Busy) {
        if (FC_LOG_INSTANCE.isEnabled(FC_LOGLEVEL_LOG))
            FC_WARN("Ignore recursive call to Document::setEdit()");
        return false;
    }
    Base::StateLocker lock(_Busy);

    auto vp = dynamic_cast<ViewProviderDocumentObject*>(p);
    if (!vp) {
        FC_ERR("cannot edit non ViewProviderDocumentObject");
        return false;
    }

    // Fix regression: https://forum.freecad.org/viewtopic.php?f=19&t=43629&p=371972#p371972
    // When an object is already in edit mode a subsequent call for editing is only possible
    // when resetting the currently edited object. With PerViewEdit on it is
    // the edits this one cannot run beside that end, once the view it is
    // started in is known (below).
    const bool perView = ViewParams::getPerViewEdit();
    if (!perView && !d->_editSessions.empty()) {
        Base::StateLocker interrupting(d->_editInterrupting);
        _resetEdit();
    }

    auto obj = vp->getObject();
    if(!obj->isAttachedToDocument()) {
        FC_ERR("cannot edit detached object");
        return false;
    }
    // A frozen object is not recomputed, so an edit of its data would show
    // nothing; the view-only modes (colour, cutting) stay open
    if (obj->isFreezed()
            && (ModNum == ViewProvider::Default || ModNum == ViewProvider::Transform)) {
        Base::Console().Warning("%s is frozen; unfreeze it to edit it\n",
                                obj->Label.getValue());
        return false;
    }

    std::string _subname;
    if(!subname || !subname[0]) {
        // No subname reference is given, we try to extract one from the current
        // selection in order to obtain the correct transformation matrix below
        App::DocumentObject *parentObj = nullptr;
        auto ctxobj = Gui::Selection().getContext().getSubObject();
        bool found = false;
        if (ctxobj && (ctxobj == obj || ctxobj->getLinkedObject(true) == obj)) {
            parentObj = Gui::Selection().getContext().getObject();
            _subname = Gui::Selection().getContext().getSubName();
            found = true;
        } else {
            auto sels = Gui::Selection().getCompleteSelection(ResolveMode::NoResolve);
            for(auto &sel : sels) {
                if(!sel.pObject || !sel.pObject->isAttachedToDocument())
                    continue;
                if(!parentObj)
                    parentObj = sel.pObject;
                else if(parentObj!=sel.pObject) {
                    FC_LOG("Cannot deduce subname for editing, more than one parent?");
                    parentObj = nullptr;
                    break;
                }
                auto sobj = parentObj->getSubObject(sel.SubName);
                if(!sobj || (sobj!=obj && sobj->getLinkedObject(true)!= obj)) {
                    FC_LOG("Cannot deduce subname for editing, subname mismatch");
                    parentObj = nullptr;
                    break;
                }
                _subname = sel.SubName;
                found = true;
            }
        }
        if (!found) {
            parentObj = obj;
            Gui::Selection().checkTopParent(parentObj, _subname);
            if (parentObj == obj && _subname.empty())
                parentFromDocument(obj, parentObj, _subname);
        }
        if(parentObj) {
            FC_LOG("deduced editing reference " << parentObj->getFullName() << '.' << _subname);
            subname = _subname.c_str();
            obj = parentObj;
            vp = dynamic_cast<ViewProviderDocumentObject*>(
                    Application::Instance->getViewProvider(obj));
            if(!vp || !vp->getDocument()) {
                FC_ERR("invalid view provider for parent object");
                return false;
            }
            if(vp->getDocument()!=this)
                return vp->getDocument()->setEdit(vp,ModNum,subname);
        }
    }

    if (d->_ViewProviderMap.find(obj) == d->_ViewProviderMap.end()) {
        // We can actually support editing external object, by calling
        // View3DInventViewer::setupEditingRoot() before exiting from
        // ViewProvider::setEditViewer(), which transfer all child node of the view
        // provider into an editing node inside the viewer of this document. And
        // that's may actually be the case, as the subname referenced sub object
        // is allowed to be in other documents.
        //
        // We just disabling editing external parent object here, for bug
        // tracking purpose. Because, bringing an unrelated external object to
        // the current view for editing will confuse user, and is certainly a
        // bug. By right, the top parent object should always belong to the
        // editing document, and the actually editing sub object can be
        // external.
        //
        // So, you can either call setEdit() with subname set to 0, which cause
        // the code above to auto detect selection context, and dispatch the
        // editing call to the correct document. Or, supply subname yourself,
        // and make sure you get the document right.
        //
        FC_ERR("cannot edit object '" << obj->getNameInDocument() << "': not found in document "
                << "'" << getDocument()->getName() << "'");
        return false;
    }

    Base::Matrix4D editTransform;
    // Geo feature group now handles subname like link group. So no need of the
    // following code.
    //
    // if(!subname || !subname[0]) {
    //     auto group = App::GeoFeatureGroupExtension::getGroupOfObject(obj);
    //     if(group) {
    //         auto ext = group->getExtensionByType<App::GeoFeatureGroupExtension>();
    //         editTransform = ext->globalGroupPlacement().toMatrix();
    //     }
    // }
    std::string editSubname;
    std::string editSubElement;
    if (subname) {
        const char *element = Data::findElementName(subname);
        if (element) {
            editSubname = std::string(subname,element-subname);
            editSubElement = element;
        }
        else {
            editSubname = subname;
        }
    }
    auto sobj = obj->getSubObject(editSubname.c_str(),nullptr,&editTransform);
    if(!sobj || !sobj->isAttachedToDocument()) {
        FC_ERR("Invalid sub object '" << obj->getFullName()
                << '.' << (subname?subname:"") << "'");
        return false;
    }
    auto svp = vp;
    if(sobj!=obj) {
        svp = dynamic_cast<ViewProviderDocumentObject*>(
                Application::Instance->getViewProvider(sobj));
        if(!svp) {
            FC_ERR("Cannot edit '" << sobj->getFullName() << "' without view provider");
            return false;
        }
    }

    // The view this edit session belongs to. A replayed client event names
    // its own before it is handled, and there is no other way to know which
    // it was: reaching for the active window in a process serving several
    // browsers names either nothing or somebody else's (docs/ThinClient.md
    // sec 8.9). Nothing on the desktop opens such a scope, so there the
    // active 3D view is found and activated exactly as before -- and one is
    // created for the document if it has none, which is a thing only a
    // desktop may do.
    ViewerContext *editViewer = ViewerContext::current();
    // An object with a view of its own -- a TechDraw page's -- is edited
    // in that view, which no 3D view is: the session is that view's, as
    // another is its 3D view's (docs/HandsOnQueue.md entry 232)
    MDIView *editView = nullptr;
    View3DInventor *view3d = nullptr;
    if (!editViewer && svp->hasOwnView()) {
        // In its own view whichever window is active: a dimension edited
        // from the tree with a 3D view in front is its page's edit
        editView = svp->getMDIView();
        if (!editView)
            editView = svp->getOrCreateMDIView();
        if (qobject_cast<View3DInventor *>(editView))
            editView = nullptr;
        else if (editView)
            getMainWindow()->setActiveWindow(editView);
    }
    if (!editViewer && !editView) {
        view3d = dynamic_cast<View3DInventor *>(getActiveView());
        // if the currently active view is not the 3d view search for it and activate it
        if (view3d)
            getMainWindow()->setActiveWindow(view3d);
        else {
            MDIView *view = setActiveView(vp);
            view3d = dynamic_cast<View3DInventor *>(view);
            if (!view3d)
                editView = view;
        }
        if (view3d)
            editViewer = view3d->getViewer();
    }

    // With PerViewEdit on, the session this view has ends, and so does any
    // this one cannot run beside: one whose edit holds a transaction open
    // across the user's work, or when this one's does -- a second would
    // commit the first one's work in progress (docs/HandsOnQueue.md entry
    // 232). The others run on, each in its own view.
    std::vector<EditSession*> ending;
    if (perView) {
        for (auto &s : d->_editSessions) {
            const bool sameView = editViewer ? s->viewer == editViewer
                                             : !s->viewer && s->view == editView;
            if (sameView || cannotRunBeside(*s, svp, ModNum))
                ending.push_back(s.get());
        }
    }

    // One edit of an object at a time: it is ObjEditing for as long as an
    // edit has it -- another view's, or another document's through a link
    // (docs/HandsOnQueue.md entry 232). Asked of the edits that go on, and
    // before any ends: a refused edit ends none.
    if (sobj->testStatus(App::ObjEditing)) {
        Gui::Document *editDoc = Application::Instance->editDocument(
                [sobj](Gui::Document *doc) { return doc->isEditingObject(sobj); });
        EditSession *holder = editDoc ? editDoc->d->sessionEditing(sobj) : nullptr;
        if (editDoc && (editDoc != this
                        || std::find(ending.begin(), ending.end(), holder) == ending.end())) {
            refuseEditInUse(sobj, editDoc,
                            holder ? DocumentP::ownerOf(holder).mdiView() : nullptr);
            return false;
        }
    }

    // A tool that waits for its pick waits no longer (register 1477). Before
    // the edit has a selection and a gate of its own, which are not to go
    // with the pick's.
    ModelPick::stop();

    {
        Base::StateLocker interrupting(d->_editInterrupting);
        for (EditSession *s : ending)
            _resetEditSession(s);
    }

    // A feature of an old file opened without its migration recompute: it
    // and what it needs, recomputed alone, so the edit's preview has the
    // element names it is read by (docs/HandsOnQueue.md entry 211). Only
    // then -- a touch of the user's own waits for their recompute.
    if (ModNum == ViewProvider::Default) {
        try {
            App::Document::recomputeMigration(sobj);
        }
        catch (Base::Exception &e) {
            e.ReportException();
        }
    }

    // Another document's edit runs on beside this one: its transaction is
    // its document's own while it runs (bindActiveTransaction below), and
    // its dialog does not keep this one's out (Control's blockerOf()) --
    // docs/HandsOnQueue.md entry 232
    d->_editSessions.push_back(std::make_unique<EditSession>());
    EditSession *session = d->_editSessions.back().get();
    if (getDocument()->hasPendingTransaction())
        session->firstStep = getDocument()->getTransactionID(true, 0);
    {
        const auto steps = getDocument()->getAvailableUndoSteps();
        session->startStep = steps.empty() ? 0 : steps.front().id;
    }
    EditStartGuard guard(this, d, session);
    Application::Instance->setEditDocument(this);

    session->parent = vp;
    session->view = editView;
    session->subname = std::move(editSubname);
    session->subElement = std::move(editSubElement);
    session->transform = editTransform;

    auto sobjs = obj->getSubObjectList(subname);
    session->objs.insert(sobjs.begin(),sobjs.end());
    session->object = sobj;

    Base::ObjectStatusLocker<App::ObjectStatus, App::DocumentObject> 
        guard2(App::ObjEditing, sobj);

    session->mode = ModNum;

    // The view the edit starts in selects into an instance of its own
    // from here to the edit's end (docs/TaskPanelPerView.md sec 12), and
    // the edit is STARTED in it: the observers an edit mode builds as it
    // starts attach to the instance that is current, and what it does to
    // the selection on its way in is done to that one. A client's view has
    // had its own all along, made current by its scope.
    std::optional<SelectionScope> editSelection;
    if (editViewer) {
        if (MDIView *selView = TaskOwner(editViewer).mdiView()) {
            selView->takeOwnSelection();
            session->selectionView = selView;
        }
        if (SelectionSingleton *sel = editViewer->selectionInstance())
            editSelection.emplace(*sel);
    }

    // Open in the view already, it is not this edit's
    const auto ownPanel = [&]() -> Gui::TaskView::TaskDialog* {
        const TaskOwner owner = editViewer ? TaskOwner(editViewer) : TaskOwner(editView);
        auto dlg = owner.isNull() ? nullptr : Gui::Control().activeDialog(owner);
        return dlg && dlg->owner() == owner ? dlg : nullptr;
    };
    const auto panelBefore = ownPanel();
    // The start went wrong halfway (register 1252): a panel it had shown by
    // then is of no edit, and goes, without its reject() -- which may take
    // back what was made before the edit. Not where the edit is refused: an
    // add-on may show its panel and say no on purpose.
    const auto startRaised = [&, before = QPointer<Gui::TaskView::TaskDialog>(panelBefore),
                              label = sobj->Label.getStrValue(),
                              notifier = sobj->getFullLabel()]() {
        if (auto panel = ownPanel(); panel && panel != before)
            Gui::Control().closeDialog(panel->owner());
        const QString text =
            QObject::tr("%1 could not be opened for editing, see the Report view.")
                .arg(QString::fromStdString(label));
        Base::Console().translatedUserError(notifier, "%s\n",
                                            text.toUtf8().constData());
        if (auto mainWindow = getMainWindow())
            mainWindow->showMessage(text, 10000);
    };
    // An edit mode may end its edit as it starts: the session is freed then
    // (register 1171)
    const std::weak_ptr<char> running = session->token;
    ViewProvider::takeEditRaised();
    ViewProvider *startedVp = nullptr;
    try {
        startedVp = svp->startEditing(ModNum);
    }
    catch (...) {
        startRaised();
        throw;
    }
    if (ViewProvider::takeEditRaised())
        startRaised();
    if (running.expired()) {
        guard.active = false;
        guard2.detach();
        App::Document::clearPendingRemove();
        removeAfterEdits();
        return false;
    }
    session->viewProvider = startedVp;
    if(!session->viewProvider) {
        if (MDIView *selView = session->selectionView) {
            session->selectionView = nullptr;
            selView->releaseOwnSelection();
        }
        // Refused, and whatever it swapped on the way goes with it (the
        // guard drops the session)
        FC_LOG("object '" << sobj->getFullName() << "' refuse to edit");
        // Some code somewhere may try to delete the editing object (e.g.
        // undo), but couldn't because of the App::ObjEditing status we set
        // here. We will reset the App::ObjEditing status to flush any pending
        // removal.
        guard2.detach();
        App::Document::clearPendingRemove();
        removeAfterEdits();
        return false;
    } else if (!Application::Instance->isInEdit(this) || !hasEditSession(session)) {
        // It is possible when calling startEditing() above show triggers some
        // code to call resetEdit(), which prematrually takes this document
        // out of Application::editDocuments(). In this cause we shall abort.
        if (hasEditSession(session))
            _resetEditSession(session);
        guard.active = false;
        guard2.detach();
        App::Document::clearPendingRemove();
        removeAfterEdits();
        return false;
    }

    if(editViewer) {
        EditingRoot *root = editingRoot();
        // Whose session this is, for as long as it runs: every view's, or
        // the one it is started in (the user's choice, PerViewEdit).
        root->setShared(!perView);
        session->viewer = editViewer;
        editViewer->setEditingViewProvider(session->viewProvider, ModNum, root);
        session->rootNode = root->node();
        // One session, every view (docs/ThinClient.md 8.11): the other 3D
        // windows of this document join it -- the same root hung, their
        // events routed to the same tool -- so a sketch entered in one
        // window is drawn in from any of them. A client's mirror joins
        // through the serving source, on signalInEdit below, since the
        // document does not hold mirrors. Not when the session is its
        // initiator's alone: then no other view joins, here or there.
        if (root->isShared()) {
            for (auto view : d->baseViews) {
                auto view3d = dynamic_cast<View3DInventor *>(view);
                if (view3d && view3d->getViewer() && view3d->getViewer() != editViewer)
                    view3d->getViewer()->joinEditing(session->viewProvider, root);
            }
        }
    }
    // The dialog of the view the edit runs in, which is where an edit
    // mode shows its panel -- not of whichever view is being handled
    Gui::TaskView::TaskDialog* dlg = Gui::Control().activeDialog(DocumentP::ownerOf(session));
    if (dlg)
        dlg->setDocumentName(this->getDocument()->getName());
    if (auto panel = ownPanel(); panel != panelBefore)
        session->panel = panel;
    if (session->viewProvider->isDerivedFrom(ViewProviderDocumentObject::getClassTypeId())) {
        auto vpd = static_cast<ViewProviderDocumentObject*>(session->viewProvider);
        vpd->getDocument()->signalInEdit(*vpd);
    }
    guard.active = false;
    App::AutoTransaction::setEnable(false);
    // The edit's transaction is this document's from here to its end: a
    // step another document's edit opens does not commit it, and this
    // edit's steps go in this document (docs/HandsOnQueue.md entry 232)
    App::GetApplication().bindActiveTransaction(getDocument());
    const bool started = !running.expired() && session->viewProvider;
    guard2.detach(/*reset*/!started);
    App::Document::clearPendingRemove();
    removeAfterEdits();
    return started;
}

const Base::Matrix4D &Document::getEditingTransform() const {
    static const Base::Matrix4D identity;
    EditSession *s = d->describedSession(this);
    return s ? s->transform : identity;
}

void Document::setEditingTransform(const Base::Matrix4D &mat) {
    EditSession *s = d->currentSession(this);
    if (s) {
        s->objs.clear();
        s->transform = mat;
    }
    // The view the session is bound to, not the one that happens to be
    // active -- with two 3D views open those are the same view only until
    // someone clicks the other, and the editing transform belongs to the
    // one doing the editing. Outside a session there is nothing bound and
    // the active view is still the only candidate.
    if (s && s->viewer)
        s->viewer->setEditingTransform(mat);
    else if (auto activeView = dynamic_cast<View3DInventor *>(getActiveView()))
        activeView->getViewer()->setEditingTransform(mat);
}

ViewerContext *Document::editingViewer() const {
    EditSession *s = d->describedSession(this);
    return s ? s->viewer : nullptr;
}

bool Document::isEditingIn(const ViewerContext *viewer) const
{
    if (!viewer)
        return false;
    for (auto &s : d->_editSessions) {
        if (s->viewer == viewer)
            return true;
    }
    return false;
}

bool Document::editEndsAnother(const ViewProvider *vp, int mode,
                               const ViewerContext *viewer) const
{
    for (auto &s : d->_editSessions) {
        // The view's own, which an edit started there ends anyway
        if (viewer && s->viewer == viewer)
            continue;
        if (cannotRunBeside(*s, vp, mode))
            return true;
    }
    return false;
}

std::vector<ViewerContext*> Document::editingViewers() const
{
    std::vector<ViewerContext*> viewers;
    for (auto &s : d->_editSessions) {
        if (s->viewer)
            viewers.push_back(s->viewer);
    }
    return viewers;
}

EditingRoot *Document::editingRoot() {
    // The session's own, one a session (docs/HandsOnQueue.md entry 232);
    // with none to ask about, one of the document's that no view shows
    EditSession *s = d->describedSession(this);
    std::unique_ptr<EditingRoot> &root = s ? s->root : d->_idleEditRoot;
    if (!root)
        root = std::make_unique<EditingRoot>(this);
    return root.get();
}

bool Document::canSetEditVisibility() const
{
    if (!Application::Instance->isInEdit(const_cast<Document *>(this)))
        return false;
    // The view the session runs in, else the one setEdit is about to
    // start it in: found the way setEdit finds it.
    EditSession *s = d->currentSession(this);
    ViewerContext *viewer = s ? s->viewer : nullptr;
    if (!viewer)
        viewer = ViewerContext::current();
    if (!viewer) {
        if (auto view3d = dynamic_cast<View3DInventor *>(getActiveView()))
            viewer = view3d->getViewer();
    }
    return viewer && viewer->canSetEditVisibilities();
}

namespace {
bool sameEntry(const VisibilityEntry &entry, const App::DocumentObject *obj,
               const std::string &subname)
{
    return entry.obj == obj->getNameInDocument()
        && entry.doc == obj->getDocument()->getName()
        && entry.subname == subname;
}
}

bool Document::setEditVisibility(const char *owner, const App::DocumentObject *obj,
                                 const char *subname, int visible)
{
    if (!owner || !obj || !obj->isAttachedToDocument())
        return false;
    const std::string sub = subname ? subname : "";
    EditingRoot *root = const_cast<Document *>(this)->editingRoot();
    std::vector<VisibilityEntry> entries;
    if (auto current = root->visibilitySwaps(owner))
        entries = *current;
    auto it = std::find_if(entries.begin(), entries.end(),
            [&](const VisibilityEntry &entry) { return sameEntry(entry, obj, sub); });
    if (visible < 0) {
        // Taking back needs no view to agree, and is all that is left to
        // do once the session has ended and taken the entries with it.
        if (it == entries.end())
            return true;
        entries.erase(it);
        root->setVisibilitySwaps(owner, std::move(entries));
        return true;
    }
    if (!canSetEditVisibility())
        return false;
    if (it == entries.end()) {
        VisibilityEntry entry;
        entry.doc = obj->getDocument()->getName();
        entry.obj = obj->getNameInDocument();
        entry.subname = sub;
        entry.rooted = !sub.empty();
        entries.push_back(std::move(entry));
        it = entries.end() - 1;
    }
    it->visible = visible != 0;
    return root->setVisibilitySwaps(owner, std::move(entries));
}

int Document::getEditVisibility(const char *owner, const App::DocumentObject *obj,
                                const char *subname) const
{
    EditSession *s = d->describedSession(this);
    if (!owner || !obj || !obj->isAttachedToDocument() || !s || !s->root)
        return -1;
    const std::string sub = subname ? subname : "";
    if (auto entries = s->root->visibilitySwaps(owner)) {
        for (const auto &entry : *entries) {
            if (sameEntry(entry, obj, sub))
                return entry.visible ? 1 : 0;
        }
    }
    return -1;
}

void Document::resetEdit() {
    // The session of the view asking (docs/HandsOnQueue.md entry 232),
    // else the latest: asked from no view in one, it is still the edit
    // that is meant, as when there was only one
    EditSession *s = d->currentSession(this);
    if (!s && !d->_editSessions.empty())
        s = d->_editSessions.back().get();
    if (!s) {
        // An edit is the document's whose object is at the top of the
        // edited path, and the object edited may be another document's,
        // reached by a link: a panel ends it through the edited object's
        // document (Gui::cmdGuiDocument(feature, "resetEdit()")). When only
        // one document could be in edit, that ended it whichever document
        // was asked.
        Application::Instance->unsetEditDocumentIf([this](Gui::Document *editDoc) {
            for (auto &session : editDoc->d->_editSessions) {
                auto vp = dynamic_cast<ViewProviderDocumentObject*>(session->viewProvider);
                if (vp && vp->getDocument() == this)
                    return true;
            }
            return false;
        });
        return;
    }
    _endEdit(s);
}

void Document::_endEdit(EditSession *s)
{
    bool vpIsNotNull = s->viewProvider != nullptr;
    bool vpHasChanged = s->viewProvider != d->_editViewProviderPrevious;
    int modeToRestore = d->_editModePrevious;
    Gui::ViewProvider* vpToRestore = d->_editViewProviderPrevious;
    bool shouldRestorePrevious = d->_editWantsRestorePrevious;
    // The edit that ends may delete the object to go back to
    const App::DocumentObjectT objToRestore = d->_editObjectPrevious;

    // In the view the session was running in, for as long as leaving it
    // takes. What an edit mode does to selection on its way out -- the
    // sketcher selects the sketch it just left, as a convenience -- is
    // that view's business, and for a client's mirror it must land in
    // that client's own instance rather than in the room every other
    // viewer shares (docs/ThinClient.md sec 8.4).
    //
    // Here rather than at the call sites, because leaving is not always
    // asked for. Escape does not call this directly: it defers it through
    // a timer (ViewProvider::eventCallback), and a deferred call runs with
    // no scope open at all -- which is the hazard sec 8.10 names, and this
    // is the one path known to walk into it.
    ViewerScope scope(s->viewer);

    // The last session takes the document out of edit, the others end
    // alone
    if (d->_editSessions.size() == 1)
        Application::Instance->unsetEditDocument(this);
    else
        _resetEditSession(s);

    // Re-enter the edit session that was interrupted by the one that just
    // ended, if it asked for that with setEditRestore(true) -- e.g. an
    // assembly whose edit was suspended to edit a sketch.
    if (vpIsNotNull && vpHasChanged && shouldRestorePrevious && vpToRestore) {
        auto obj = objToRestore.getObject();
        if (obj && Application::Instance->getViewProvider(obj) == vpToRestore)
            setEdit(vpToRestore, modeToRestore);
    }
}

void Document::setEditRestore(bool askRestore)
{
    if (EditSession *s = d->currentSession(this))
        s->wantsRestore = askRestore;
}

bool Document::hasEditSession(const EditSession *s) const
{
    for (auto &session : d->_editSessions) {
        if (session.get() == s)
            return true;
    }
    return false;
}

void Document::_resetEditSession(EditSession *s)
{
    if (!s || !hasEditSession(s) || s->ending)
        return;
    s->ending = true;
    if (s->viewProvider) {
        // The initiator first: it gives the view provider its geometry
        // back out of the session's root, and a view that is not one of
        // this document's -- a client's mirror, which belongs to the
        // serving source rather than to the document -- is not in the list
        // below. Then every other view in this session leaves it; a view
        // in another session stays (docs/HandsOnQueue.md entry 232).
        if (s->viewer)
            s->viewer->resetEditingViewProvider();
        for (auto view : d->baseViews) {
            auto view3d = dynamic_cast<View3DInventor *>(view);
            ViewerContext *viewer = view3d ? view3d->getViewer() : nullptr;
            if (viewer && d->sessionOf(viewer) == s)
                viewer->resetEditingViewProvider();
        }

        if (s->object)
            s->object->setStatus(App::ObjEditing, false);
        if (s->viewProvider) {
            // In the view the edit runs in: another view's edit may be what
            // ends it, and an unsetEdit() that closes "the" dialog means its
            // own (register 1123)
            std::optional<ViewerScope> scope;
            if (s->viewer)
                scope.emplace(s->viewer);
            LeavingEdit leaving(s->viewProvider);
            s->viewProvider->finishEditing();
        }
        // An edit in a view of its own, a page's, has no such scope to name it
        if (!s->viewer)
            Gui::Control().closeDialogLater(s->panel);

        // Have to check s->viewProvider below, because there is a chance
        // the editing object gets deleted inside the above call to
        // 'finishEditing()', which will trigger our slotDeletedObject(), which
        // nullifies it.
        if (s->viewProvider && s->viewProvider->isDerivedFrom(ViewProviderDocumentObject::getClassTypeId())) {
            auto vpd = static_cast<ViewProviderDocumentObject*>(s->viewProvider);
            vpd->getDocument()->signalResetEdit(*vpd);
        }
        // Not one that is being deleted (slotDeletedObject): it was kept here
        // after it was freed, and the next edit's end read it
        d->forgetPreviousEdit();
        if (!s->objectGoes) {
            d->_editViewProviderPrevious = s->viewProvider;
            if (auto vpd = freecad_cast<ViewProviderDocumentObject*>(s->viewProvider))
                d->_editObjectPrevious = App::DocumentObjectT(vpd->getObject());
        }
        d->_editModePrevious = s->mode;
        // Restored only after an interruption: an assembly the user left
        // with Shift+Esc came back by itself when the next, unrelated edit
        // ended (tests/gui/esc-one-end-edit.py)
        d->_editWantsRestorePrevious =
            s->wantsRestore && d->_editInterrupting && !s->objectGoes;
        s->viewProvider = nullptr;
        // The initiating view ended the session as it left; an edit that
        // never had one -- no 3D view to start in -- ends here.
        if (s->root)
            s->root->endSession();

        // The edit's transaction ends with the document's last session.
        // One ending beside another closes none: under PerViewEdit an edit
        // holds no transaction across the user's work, and the step open
        // now may be the other view's (a drag in progress).
        if (d->_editSessions.size() == 1) {
            if (App::GetApplication().isActiveTransactionBound(getDocument()))
                App::GetApplication().unbindActiveTransaction(getDocument());
            else
                App::GetApplication().closeActiveTransaction();
        }
    }
    // The edit's view gives its selection back: what the edit left
    // selected goes to the room, as its user expects to find it.
    if (MDIView *selView = s->selectionView) {
        s->selectionView = nullptr;
        selView->releaseOwnSelection();
    }
    // Its steps one group (docs/MultiViewEdit.md sec 12.11): one undo
    // takes the edit, its steps reachable one by one in the drop-down. Once
    // the event that ended it is done, as the step OK opened is committed
    // then; Cancel takes them back first, and they go back as one redo.
    // Not those of an edit that asked for its steps to stay apart.
    std::vector<int> group;
    if (s->firstStep)
        group.push_back(s->firstStep);
    group.insert(group.end(), s->steps.begin(), s->steps.end());
    // And whatever came above the stack's top as the edit began -- OK's
    // step, opened by its panel outside any view's event -- that is no
    // other edit's still running and in no group already
    std::set<int> others;
    for (auto& other : d->_editSessions) {
        if (other.get() != s)
            others.insert(other->steps.begin(), other->steps.end());
    }
    for (const auto& step : getDocument()->getAvailableUndoSteps()) {
        if (step.id == s->startStep)
            break;
        if (!step.group && !others.count(step.id)
                && std::find(group.begin(), group.end(), step.id) == group.end())
            group.push_back(step.id);
    }
    if (group.size() > 1 && !s->stepsApart) {
        QTimer::singleShot(0, [docName = std::string(getDocument()->getName()), group]() {
            if (auto doc = App::GetApplication().getDocument(docName.c_str()))
                doc->groupSteps(group);
        });
    }
    auto it = std::find_if(d->_editSessions.begin(), d->_editSessions.end(),
            [s](const std::unique_ptr<EditSession> &e) { return e.get() == s; });
    if (it != d->_editSessions.end()) {
        // Ended by its edit mode while it starts: setEdit() goes on without
        if (d->_editStarting == s)
            d->_editStarting = nullptr;
        d->_editSessions.erase(it);
    }
    if (d->_editSessions.empty())
        Application::Instance->unsetEditDocument(this);
    removeAfterEdits();
}

void Document::_resetEdit()
{
    // Every session: the document is out of edit
    while (!d->_editSessions.empty()) {
        EditSession *s = d->_editSessions.back().get();
        if (s->ending) {
            // Ending already, further up the stack: it is dropped there
            break;
        }
        _resetEditSession(s);
    }
    Application::Instance->unsetEditDocument(this);
}

App::SubObjectT Document::getInEditT(int *mode) const
{
    ViewProviderDocumentObject *parentVp = nullptr;
    std::string subname;
    auto vp = getInEdit(&parentVp, &subname, mode);
    if (!parentVp)
        parentVp = Base::freecad_dynamic_cast<ViewProviderDocumentObject>(vp);
    if (parentVp)
        return App::SubObjectT(parentVp->getObject(), subname.c_str());
    return App::SubObjectT();
}

ViewProvider *Document::getInEdit(ViewProviderDocumentObject **parentVp,
        std::string *subname, int *mode, std::string *subelement) const
{
    // The session of the view asking (DocumentP::currentSession): a served
    // client's request and its replayed events run under a scope on its
    // own mirror, and the answer is that view's -- whether IT is in the
    // session (docs/ThinClient.md 8.12 item D); else the active 3D window,
    // the desktop user's, which with a session that is another view's
    // alone (PerViewEdit) need not be in one. The edit described is that
    // session's, else the latest one's, as there was only one before.
    EditSession *s = d->currentSession(this);
    EditSession *described = s ? s
        : (d->_editSessions.empty() ? nullptr : d->_editSessions.back().get());
    if(parentVp) *parentVp = described ? described->parent : nullptr;
    if(subname) *subname = described ? described->subname : std::string();
    if(subelement) *subelement = described ? described->subElement : std::string();
    if(mode) *mode = described ? described->mode : 0;

    if (!s || !s->viewProvider)
        return nullptr;
    // Being started: the edit mode asks about itself, before any view is
    // bound to it
    if (s == d->_editStarting)
        return s->viewProvider;
    // No 3D view of this document to ask. A served document has none --
    // its edit session is bound to a client's mirror instead
    // (docs/ThinClient.md sec 8.9) -- so ask the view the session was
    // actually bound to.
    if (s->viewer && !s->viewer->isEditingViewProvider())
        return nullptr;
    return s->viewProvider;
}

ViewProvider *Document::getEditViewProvider() const
{
    EditSession *s = d->currentSession(this);
    if (!s && !d->_editSessions.empty())
        s = d->_editSessions.back().get();
    return s ? s->viewProvider : nullptr;
}

bool Document::isEditViewProvider(const ViewProvider *vp) const
{
    if (!vp)
        return false;
    for (auto &s : d->_editSessions) {
        if (s->viewProvider == vp)
            return true;
    }
    return false;
}

App::DocumentObject *Document::getEditingObject() const
{
    EditSession *s = d->currentSession(this);
    if (!s && !d->_editSessions.empty())
        s = d->_editSessions.back().get();
    return s ? s->object : nullptr;
}

bool Document::isEditingObject(const App::DocumentObject *obj) const
{
    return obj && d->sessionEditing(obj);
}

bool Document::isStartingEdit() const
{
    return d->_editStarting != nullptr;
}

bool Document::undoOwnSteps(const std::vector<int>& tids)
{
    // The document is going, its view with the panel in it: nothing to take
    // back, and no question whose event loop would run in the middle of that
    if (d->_isClosing)
        return true;
    App::Document *doc = getDocument();
    std::set<int> mine;
    for (int tid : tids) {
        if (tid > 0)
            mine.insert(tid);
    }
    if (mine.empty())
        return true;
    // An open step is committed first, as undo() does
    if (doc->hasPendingTransaction())
        doc->commitTransaction();

    // Those still on the undo stack: one undone in the edit since is on
    // the redo stack, where it stays, and is no reason to look further
    // down for it
    std::set<int> onStack;
    for (unsigned pos = 0;; ++pos) {
        const int tid = doc->getTransactionID(/*undo*/true, pos);
        if (!tid)
            break;
        if (mine.count(tid))
            onStack.insert(tid);
    }

    // Nothing of anyone else's above the oldest of them: the plain undo
    // down to it, as a panel's Cancel always was, and redo keeps them
    int oldest = 0;
    std::size_t seen = 0;
    bool interleaved = false;
    for (unsigned pos = 0; seen < onStack.size(); ++pos) {
        const int tid = doc->getTransactionID(/*undo*/true, pos);
        if (!tid)
            break;
        if (mine.count(tid)) {
            ++seen;
            oldest = tid;
        }
        else
            interleaved = true;
    }
    if (!oldest)
        return true;   // none of them is on the undo stack any more
    if (!interleaved)
        return doc->undo(oldest);

    // Another view's steps are among them (docs/HandsOnQueue.md entry
    // 232): this edit's own are taken back from the log, as one step
    const std::vector<int64_t> seqs = doc->logSeqsOf(tids);
    if (seqs.empty())
        return false;
    if (doc->undoLogged(seqs))
        return true;

    // Steps made since in the way: the user's to say, as for an undo
    // refused for them (docs/MultiViewEdit.md sec 12.11)
    const std::string why = doc->undoRefusal();
    if (doc->stepsInTheWay().empty()) {
        QMessageBox::warning(getMainWindow(), QObject::tr("Cancel"),
                             QObject::tr("What this edit changed cannot be taken back: %1")
                                 .arg(QString::fromUtf8(why.c_str())));
        return false;
    }
    App::UndoStep step;
    const QString what = doc->stepInfo(oldest, step)
        ? QCoreApplication::translate("Command", step.name.c_str())
        : QString();
    const std::vector<int> own(onStack.begin(), onStack.end());
    return resolveInTheWay(own, what, why, [doc, seqs] {
        return doc->undoLogged(seqs, App::Document::UndoConflicts::Skip);
    }, /*cancel*/true);
}

std::vector<int> Document::editStepsOf(const ViewProvider *vp) const
{
    for (auto &s : d->_editSessions) {
        if (s->viewProvider == vp)
            return s->steps;
    }
    return {};
}

void Document::keepEditStepsApart(const ViewProvider *vp)
{
    for (auto &s : d->_editSessions) {
        if (s->viewProvider == vp)
            s->stepsApart = true;
    }
}

void Document::addEditSteps(const ViewProvider *vp, const std::vector<int> &steps)
{
    for (auto &s : d->_editSessions) {
        if (s->viewProvider != vp)
            continue;
        for (int step : steps) {
            if (step && std::find(s->steps.begin(), s->steps.end(), step) == s->steps.end())
                s->steps.push_back(step);
        }
    }
}

namespace {
const ViewProvider *editStepOwner = nullptr;
bool editStepSet = false;
/// The view scoped when the innermost EditStepScope was opened
ViewerContext *editStepViewer = nullptr;
}

EditStepScope::EditStepScope(const ViewProvider *vp)
    : previous(editStepOwner), wasSet(editStepSet), previousViewer(editStepViewer)
{
    editStepOwner = vp;
    editStepSet = true;
    editStepViewer = ViewerContext::current();
}

EditStepScope::~EditStepScope()
{
    editStepOwner = previous;
    editStepSet = wasSet;
    editStepViewer = previousViewer;
}

ViewerContext *EditStepScope::viewerInside()
{
    ViewerContext *current = ViewerContext::current();
    return current != editStepViewer ? current : nullptr;
}

bool EditStepScope::isSet()
{
    return editStepSet;
}

const ViewProvider *EditStepScope::current()
{
    return editStepOwner;
}

void Document::resetEditOf(const ViewProvider *vp)
{
    for (auto &s : d->_editSessions) {
        if (s->viewProvider == vp) {
            _endEdit(s.get());
            return;
        }
    }
}

void Document::editPanelClosed(const Gui::TaskView::TaskDialog *panel)
{
    for (auto &s : d->_editSessions) {
        if (!panel || s->panel != panel || s->ending)
            continue;
        // Once the event that closed it is done: most panels close first and
        // end their edit after, or have their edit mode show another
        QTimer::singleShot(0, [name = std::string(getDocument()->getName()),
                               token = std::weak_ptr<char>(s->token)]() {
            auto doc = Application::Instance->getDocument(name.c_str());
            auto key = token.lock();
            if (!doc || !key)
                return;
            for (auto &s : doc->d->_editSessions) {
                if (s->token != key)
                    continue;
                if (s->ending || Gui::Control().activeDialog(DocumentP::ownerOf(s.get())))
                    return;
                const std::string label = s->object ? s->object->Label.getStrValue() : name;
                doc->_endEdit(s.get());
                Base::Console().translatedUserWarning(name, "%s\n",
                    QObject::tr("The task panel of %1 was closed, so its edit has ended. "
                                "What you changed is kept.")
                        .arg(QString::fromUtf8(label.c_str())).toUtf8().constData());
                return;
            }
        });
        return;
    }
}

void Document::resetEditIn(const MDIView *view)
{
    if (EditSession *s = d->sessionIn(view))
        _endEdit(s);
}

ViewProvider *Document::editViewProviderIn(const MDIView *view) const
{
    EditSession *s = d->sessionIn(view);
    // A 3D view that joined another's session draws in it too
    if (!s) {
        if (auto view3d = qobject_cast<View3DInventor *>(TaskOwner(const_cast<MDIView *>(view)).mdiView()))
            s = d->sessionOf(view3d->getViewer());
    }
    return s ? s->viewProvider : nullptr;
}

ViewerContext *Document::editingViewerOf(const ViewProvider *vp) const
{
    for (auto &s : d->_editSessions) {
        if (s->viewProvider == vp)
            return s->viewer;
    }
    return nullptr;
}

App::UndoView Document::undoViewOf(const MDIView *view) const
{
    App::UndoView filter;
    if (!view)
        return filter;
    if (view->isDerivedFrom(View3DInventor::getClassTypeId())) {
        if (auto vp = editViewProviderIn(view)) {
            filter.limited = true;
            for (int id : editStepsOf(vp))
                filter.only.insert(id);
            return filter;
        }
        for (auto &s : d->_editSessions)
            filter.hide.insert(s->steps.begin(), s->steps.end());
        return filter;
    }
    filter.view = view->undoViewId();
    return filter;
}

int Document::undoViewIdOf(const App::DocumentObject *obj) const
{
    if (!obj)
        return 0;
    int &id = d->_undoViewIds[obj->getID()];
    if (!id)
        id = MDIView::newUndoViewId();
    return id;
}

MDIView *Document::editViewOf(const ViewProvider *vp) const
{
    for (auto &s : d->_editSessions) {
        if (s->viewProvider == vp)
            return DocumentP::ownerOf(s.get()).mdiView();
    }
    return nullptr;
}

void Document::setInEdit(ViewProviderDocumentObject *parentVp, const char *subname) {
    EditSession *s = d->currentSession(this);
    if (s && s->viewProvider) {
        s->parent = parentVp;
        s->subname = subname?subname:"";
    }
}

void Document::setAnnotationViewProvider(const char* name, ViewProvider *pcProvider)
{
    std::list<Gui::BaseView*>::iterator vIt;

    // already in ?
    std::map<std::string,ViewProvider*>::iterator it = d->_ViewProviderMapAnnotation.find(name);
    if (it != d->_ViewProviderMapAnnotation.end())
        removeAnnotationViewProvider(name);

    // add
    d->_ViewProviderMapAnnotation[name] = pcProvider;

    // cycling to all views of the document
    for (vIt = d->baseViews.begin();vIt != d->baseViews.end();++vIt) {
        auto activeView = dynamic_cast<View3DInventor *>(*vIt);
        if (activeView)
            activeView->getViewer()->addViewProvider(pcProvider);
    }
}

ViewProvider * Document::getAnnotationViewProvider(const char* name) const
{
    std::map<std::string,ViewProvider*>::const_iterator it = d->_ViewProviderMapAnnotation.find(name);
    return ( (it != d->_ViewProviderMapAnnotation.end()) ? it->second : 0 );
}

void Document::removeAnnotationViewProvider(const char* name)
{
    std::map<std::string,ViewProvider*>::iterator it = d->_ViewProviderMapAnnotation.find(name);
    std::list<Gui::BaseView*>::iterator vIt;

    // cycling to all views of the document
    for (vIt = d->baseViews.begin();vIt != d->baseViews.end();++vIt) {
        auto activeView = dynamic_cast<View3DInventor *>(*vIt);
        if (activeView)
            activeView->getViewer()->removeViewProvider(it->second);
    }

    delete it->second;
    d->_ViewProviderMapAnnotation.erase(it);
}


ViewProvider* Document::getViewProvider(const App::DocumentObject* Feat) const
{
    std::map<const App::DocumentObject*,ViewProviderDocumentObject*>::const_iterator
    it = d->_ViewProviderMap.find( Feat );
    return ( (it != d->_ViewProviderMap.end()) ? it->second : 0 );
}

std::vector<ViewProvider*> Document::getViewProvidersOfType(const Base::Type& typeId) const
{
    // In the document's order, not the map's (by address): what a script is
    // handed, and what a caller building a scene of its own takes, is the
    // same list every run.
    std::vector<ViewProvider*> Objects;
    for (auto vp : getViewProvidersInOrder()) {
        if (vp->getTypeId().isDerivedFrom(typeId))
            Objects.push_back(vp);
    }
    return Objects;
}

std::vector<ViewProviderDocumentObject*> Document::getViewProvidersInOrder() const
{
    // The map is keyed by the object's address, so walking it gives the
    // allocator's order: a view made after its objects held them in an
    // order of its own, which neither the first view nor the next one
    // shared. Where two hits tie in depth the pick takes the one the scene
    // holds first, so a click could pick differently in two views of one
    // document (and in the browser, whose served root was given the map's
    // order too).
    std::vector<ViewProviderDocumentObject*> vps;
    vps.reserve(d->_ViewProviderMap.size());
    for (auto obj : d->_pcDocument->getObjects()) {
        auto it = d->_ViewProviderMap.find(obj);
        if (it != d->_ViewProviderMap.end())
            vps.push_back(it->second);
    }
    if (vps.size() != d->_ViewProviderMap.size()) {
        std::set<const ViewProviderDocumentObject*> listed(vps.begin(), vps.end());
        for (const auto &v : d->_ViewProviderMap) {
            if (!listed.count(v.second))
                vps.push_back(v.second);
        }
    }
    return vps;
}

ViewProvider *Document::getViewProviderByName(const char* name) const
{
    // first check on feature name
    App::DocumentObject *pcFeat = getDocument()->getObject(name);

    if (pcFeat)
    {
        std::map<const App::DocumentObject*,ViewProviderDocumentObject*>::const_iterator
        it = d->_ViewProviderMap.find( pcFeat );

        if (it != d->_ViewProviderMap.end())
            return it->second;
    } else {
        // then try annotation name
        std::map<std::string,ViewProvider*>::const_iterator it2 = d->_ViewProviderMapAnnotation.find( name );

        if (it2 != d->_ViewProviderMapAnnotation.end())
            return it2->second;
    }

    return nullptr;
}

bool Document::isShow(const char* name)
{
    ViewProvider* pcProv = getViewProviderByName(name);
    return pcProv ? pcProv->isShow() : false;
}

/// put the feature in show
void Document::setShow(const char* name)
{
    ViewProvider* pcProv = getViewProviderByName(name);

    if (pcProv && pcProv->isDerivedFrom<ViewProviderDocumentObject>()) {
        static_cast<ViewProviderDocumentObject*>(pcProv)->Visibility.setValue(true);
    }
}

/// set the feature in Noshow
void Document::setHide(const char* name)
{
    ViewProvider* pcProv = getViewProviderByName(name);

    if (pcProv && pcProv->isDerivedFrom<ViewProviderDocumentObject>()) {
        static_cast<ViewProviderDocumentObject*>(pcProv)->Visibility.setValue(false);
    }
}

/// set the feature in Noshow
void Document::setPos(const char* name, const Base::Matrix4D& rclMtrx)
{
    ViewProvider* pcProv = getViewProviderByName(name);
    if (pcProv)
        pcProv->setTransformation(rclMtrx);

}

//*****************************************************************************************************
// Document
//*****************************************************************************************************
void Document::slotNewObject(const App::DocumentObject& Obj)
{
    // A progressive load builds no view provider inside the blocking
    // window. Everything the object needs from one -- its properties from
    // GuiDocument.xml, its place in the scene and the tree -- arrives with
    // the post-open drain, which comes back through here with
    // _deferApplying set.
    if (d->_deferVPs && !d->_deferApplying
            && d->_pcDocument->testStatus(App::Document::Restoring))
        return;

    auto pcProvider = static_cast<ViewProviderDocumentObject*>(getViewProvider(&Obj));
    if (!pcProvider) {
        FC_TIME_INIT(t);
        std::string cName = Obj.getViewProviderNameStored();
        for(;;) {
            if (cName.empty()) {
                // handle document object with no view provider specified
                FC_LOG(Obj.getFullName() << " has no view provider specified");
                return;
            }
            Base::Type type = Base::Type::getTypeIfDerivedFrom(cName.c_str(), ViewProviderDocumentObject::getClassTypeId(), true);
            // A view provider that throws while it is being made leaves its
            // object without one, and only its object. Let out of here, the
            // exception ended the slice of a progressive load's drain that
            // was making it, and the drain gave up every record still to
            // come: one TechDraw view failing on a bad preference left 320
            // objects with their saved view properties not restored.
            try {
                pcProvider = static_cast<ViewProviderDocumentObject*>(type.createInstance());
            }
            catch (const Base::Exception &e) {
                FC_ERR("Cannot create view provider '" << cName << "' for "
                        << Obj.getFullName() << ": " << e.what());
                return;
            }
            catch (const std::exception &e) {
                FC_ERR("Cannot create view provider '" << cName << "' for "
                        << Obj.getFullName() << ": " << e.what());
                return;
            }
            // createInstance could return a null pointer
            if (!pcProvider) {
                // type not derived from ViewProviderDocumentObject!!!
                FC_ERR("Invalid view provider type '" << cName << "' for " << Obj.getFullName());
                return;
            }
            // Compared as types, not as spellings: a file written before a
            // view provider was renamed states its former name
            // (Base::Type::addLegacyName), which is the same type.
            else if (type != Base::Type::fromName(Obj.getViewProviderName())
                     && !pcProvider->allowOverride(Obj)) {
                FC_WARN("View provider type '" << cName << "' does not support " << Obj.getFullName());
                delete pcProvider;
                pcProvider = nullptr;
                cName = Obj.getViewProviderName();
            }
            else {
                break;
            }
        }

        // A drain slice materializing a load's parked view providers is
        // not a modification -- an eager restore's setModified(true) here
        // was reset when the load finished, which the drain outlives.
        // Nor is a tool's preview, which is in no file (register 1232).
        if (!d->_deferApplying && !Obj.isPreview())
            setModified(true);
        d->_ViewProviderMap[&Obj] = pcProvider;
        d->_CoinMap[pcProvider->getRoot()] = pcProvider;
        pcProvider->setStatus(Gui::ViewStatus::TouchDocument, d->_changeViewTouchDocument);
        FC_DURATION_PLUS(d->_newObjInstTime, t);

        try {
            pcProvider->attachDocumentObject(const_cast<App::DocumentObject*>(&Obj));
            FC_DURATION_PLUS(d->_newObjAttachTime, t);
            // The drain's first phase only creates; the property sweep is its
            // own phase, once every object has a view provider -- the eager
            // load's updates see them all too.
            if (!d->_deferPhase1)
                pcProvider->updateView();
            pcProvider->setActiveMode();
        }
        catch(const Base::MemoryException& e){
            FC_ERR("Memory exception in " << Obj.getFullName() << " thrown: " << e.what());
        }
        catch(Base::Exception &e){
            e.ReportException();
        }
#ifndef FC_DEBUG
        catch(...){
            FC_ERR("Unknown exception in Feature " << Obj.getFullName() << " thrown");
        }
#endif
        FC_DURATION_PLUS(d->_newObjUpdateTime, t);
    }else{
        try {
            pcProvider->reattach(const_cast<App::DocumentObject*>(&Obj));
        } catch(Base::Exception &e){
            e.ReportException();
        }
    }

    if (pcProvider) {
        FC_TIME_INIT(t);
        std::list<Gui::BaseView*>::iterator vIt;
        // cycling to all views of the document
        for (vIt = d->baseViews.begin();vIt != d->baseViews.end();++vIt) {
            auto activeView = dynamic_cast<View3DInventor *>(*vIt);
            if (activeView)
                activeView->getViewer()->addViewProvider(pcProvider);
        }
        FC_DURATION_PLUS(d->_newObjViewTime, t);

        // adding to the tree
        signalNewObject(*pcProvider);
        pcProvider->pcDocument = this;

        // it is possible that a new viewprovider already claims children
        handleChildren3D(pcProvider);
        // ...and that a container claimed this one while it was being
        // created, which handleChildren3D put off until now.
        auto waiting = d->_UnannouncedClaims.find(&Obj);
        if (waiting != d->_UnannouncedClaims.end()) {
            const auto containers = std::move(waiting->second);
            d->_UnannouncedClaims.erase(waiting);
            for (auto container : containers) {
                // Looked up, never dereferenced: a container deleted
                // meanwhile has no view provider left to find.
                if (auto vp = getViewProvider(container))
                    handleChildren3D(vp);
            }
        }
        FC_DURATION_PLUS(d->_newObjAnnounceTime, t);
        if (d->_isTransacting) {
            d->_redoObjects.push_back(&Obj);
        }
    }
}

void Document::slotDeletedObject(const App::DocumentObject& Obj)
{
    d->_deferUserVisibility.erase(&Obj);
    d->_deferLateChanges.erase(&Obj);
    std::list<Gui::BaseView*>::iterator vIt;
    if (!Obj.isPreview())
        setModified(true);

    // cycling to all views of the document
    ViewProvider* viewProvider = getViewProvider(&Obj);
    if(!viewProvider)
        return;

    // The sessions editing it, this document's and any other's. One ending
    // already only lets go of it: what its edit mode does on the way out may
    // be this very deletion, and the rest of the ending goes by what the
    // session still holds.
    // All of them are gathered first: what an edit mode does as its edit ends
    // may end another of them or close its document, and each is asked by its
    // token whether it is still there (register 1171).
    struct Ending
    {
        Document *doc;
        EditSession *session;
        std::weak_ptr<char> running;
    };
    std::vector<Ending> ending;
    for (auto editDoc : documentsFrom(this)) {
        // never re-enter edit on a deleted object
        if (editDoc->d->_editViewProviderPrevious == viewProvider)
            editDoc->d->forgetPreviousEdit();
        for (auto &s : editDoc->d->_editSessions) {
            s->objs.erase(&Obj);
            if (s->viewProvider != viewProvider && s->parent != viewProvider
                    && s->object != &Obj)
                continue;
            if (s->ending) {
                if (s->viewProvider == viewProvider)
                    s->viewProvider = nullptr;
                if (s->parent == viewProvider)
                    s->parent = nullptr;
                if (s->object == &Obj)
                    s->object = nullptr;
                continue;
            }
            s->objectGoes = s->viewProvider == viewProvider || s->object == &Obj;
            ending.push_back({editDoc, s.get(), s->token});
        }
    }
    for (const auto &e : ending) {
        if (e.running.expired())
            continue;
        if (e.doc->d->_editSessions.size() == 1 && Application::Instance->isInEdit(e.doc))
            Application::Instance->unsetEditDocument(e.doc);
        else
            e.doc->_resetEditSession(e.session);
    }

    handleChildren3D(viewProvider,true);

    if (viewProvider && viewProvider->getTypeId().isDerivedFrom
        (ViewProviderDocumentObject::getClassTypeId())) {
        // go through the views
        for (vIt = d->baseViews.begin();vIt != d->baseViews.end();++vIt) {
            auto activeView = dynamic_cast<View3DInventor *>(*vIt);
            if (activeView)
                activeView->getViewer()->removeViewProvider(viewProvider);
        }

        // removing from tree
        signalDeletedObject(*(static_cast<ViewProviderDocumentObject*>(viewProvider)));
    }

    viewProvider->beforeDelete();
}

void Document::beforeDelete() {
    // Closed from INSIDE a slice of this document's own drain: the slice
    // says how it is going through a progress sequence, the progress bar
    // runs events, and one of them -- a script's timer, a macro -- closed
    // the document. The slice is on the stack, a member function of this
    // object with the App document, its objects and their view providers in
    // hand; deleted here, it went on into freed memory (a null reader, a
    // view that was gone: 5 closes of 6 died on PartDesignPort, 1 of 12 on
    // LinkVibe, docs/HandsOnLog.md entry 47). The close itself goes ahead
    // -- the views, the tree, the application's maps -- and the two
    // documents outlive it until the slice has unwound: the status is the
    // slice's App::Document::RestoreDrainGuard, which is what
    // App::Application::closeDocument() and
    // Gui::Application::slotDeleteDocument() go by as well.
    if (d->_pcDocument->testStatus(App::Document::RestoreDrain))
        d->_deferClosedUnder = true;

    // A closing document keeps none of its parked view providers; anything
    // that needed them to exist (a save) flushed before getting here.
    d->_deferVPs = false;
    d->_deferCount = 0;
    d->_deferReader.reset();
    d->_deferStream.reset();
    d->_deferBuf.clear();
    d->_deferCaptured.clear();
    d->_deferCapturedPos = 0;
    d->_deferCreate.clear();
    d->_deferSweep.clear();
    d->_deferFinish.clear();

    Application::Instance->unsetEditDocumentIf([this](Gui::Document *editDoc) {
        if (editDoc == this)
            return true;
        for (auto &s : editDoc->d->_editSessions) {
            auto vp = dynamic_cast<ViewProviderDocumentObject*>(s->viewProvider);
            auto vpp = s->parent;
            if ((vp && vp->getDocument() == this) || (vpp && vpp->getDocument() == this))
                return true;
        }
        return false;
    });
    // One of another document's that is ending now -- its edit mode closes
    // this document on the way out -- lets go of what goes with it, as in
    // slotDeletedObject()
    std::set<const ViewProvider*> gone;
    for (auto &v : d->_ViewProviderMap)
        gone.insert(v.second);
    for (auto editDoc : documentsFrom(this)) {
        if (gone.count(editDoc->d->_editViewProviderPrevious))
            editDoc->d->forgetPreviousEdit();
        for (auto &s : editDoc->d->_editSessions) {
            if (gone.count(s->viewProvider))
                s->viewProvider = nullptr;
            if (gone.count(s->parent))
                s->parent = nullptr;
            if (s->object && d->_ViewProviderMap.count(s->object))
                s->object = nullptr;
        }
    }
    for(auto &v : d->_ViewProviderMap) {
        v.second->childSet.clear();
        v.second->parentSet.clear();
        v.second->beforeDelete();
    }

    d->_isClosing = true;
    std::list<Gui::BaseView*> temp = d->baseViews;
    for(std::list<Gui::BaseView*>::iterator it=temp.begin();it!=temp.end();++it)
        (*it)->deleteSelf();
    d->baseViews.clear();
}

namespace {
/// Whether a change of `prop` is an op of the step pending: with the log on,
/// a property the log holds no value of -- never saved: a cache, what a
/// recompute leaves beside the design (Prop_WorkerResult) -- makes none, so
/// its change says nothing of whose step that is. As TransactionLog's
/// logged(): a name over a value kept elsewhere (Legacy) is logged there,
/// and counts. With the log off the step holds every property.
bool changeIsAStepsOp(const App::DocumentObject& obj, const App::Property& prop)
{
    auto doc = obj.getDocument();
    if (!doc || !doc->getTransactionLog())
        return true;
    const short type = obj.getPropertyType(&prop);
    if (type & (App::Prop_Transient | App::Prop_NoPersist))
        return false;
    return prop.testStatus(App::Property::PropDynamic)
        || !prop.testStatus(App::Property::Transient);
}
} // namespace

void Document::slotChangedObject(const App::DocumentObject& Obj, const App::Property& Prop)
{
    // A change to an object in edit is a step of that edit's, whoever makes
    // it -- a pick in the tree, the property editor, a script -- as nobody
    // else may edit it (docs/HandsOnQueue.md entry 232). Not a recompute's
    // output, nor an undo's replay; nor a change that is no op of the step:
    // the step pending then may be anyone's -- the edit's own start, its
    // view provider's TempoVis written, which the edit's Cancel cannot take
    // back once its clean-up has written it again (docs/WorkerProcess.md
    // sec 114)
    if (!d->_editSessions.empty() && d->_pcDocument->hasPendingTransaction()
            && !d->_pcDocument->testStatus(App::Document::Recomputing)
            && !d->_pcDocument->isPerformingTransaction()
            && changeIsAStepsOp(Obj, Prop)) {
        for (auto &s : d->_editSessions) {
            auto vpd = dynamic_cast<ViewProviderDocumentObject*>(s->viewProvider);
            if (!vpd || vpd->getObject() != &Obj)
                continue;
            const int tid = d->_pcDocument->getBookedTransactionID();
            if (tid && std::find(s->steps.begin(), s->steps.end(), tid) == s->steps.end())
                s->steps.push_back(tid);
        }
    }

    // A change made while the drain still owes this document its records:
    // the record, replayed later (phase three), would put the file's
    // visibility back. Kept, and re-applied after it.
    if (&Prop == &Obj.Visibility && d->_deferVPs && !d->_deferApplying
            && !d->_pcDocument->testStatus(App::Document::Restoring))
        d->_deferUserVisibility[&Obj] = Obj.Visibility.getValue();
    ViewProvider* viewProvider = getViewProvider(&Obj);
    // After this document's records were read (parked), with the App load
    // still running: afterRestore(), which the eager load runs after it
    // read GuiDocument.xml.
    if (!viewProvider && d->_deferVPs && d->_deferRecordsRead && !d->_deferApplying
            && d->_pcDocument->testStatus(App::Document::Restoring) && Prop.getName()) {
        auto &names = d->_deferLateChanges[&Obj];
        if (std::find(names.begin(), names.end(), Prop.getName()) == names.end())
            names.emplace_back(Prop.getName());
    }
    if (viewProvider) {
        ViewProvider::clearBoundingBoxCache();
        try {
            viewProvider->update(&Prop);
            // Every session whose edited path goes through it
            const bool moves = Prop.isDerivedFrom(App::PropertyPlacement::getClassTypeId())
                // Issue ID 0004230 : getName() can return null in which case strstr() crashes
                || (Prop.getName() && strstr(Prop.getName(),"Scale"));
            for (auto &s : d->_editSessions) {
                if(!moves || !s->viewer || !s->object || !s->parent || !s->objs.count(&Obj))
                    continue;
                Base::Matrix4D mat;
                auto sobj = s->parent->getObject()->getSubObject(
                                                        s->subname.c_str(),nullptr,&mat);
                if(sobj == s->object && s->transform!=mat) {
                    s->transform = mat;
                    s->viewer->setEditingTransform(s->transform);
                    signalEditingTransformChanged(*this);
                }
            }
        }
        catch(const Base::MemoryException& e) {
            FC_ERR("Memory exception in " << Obj.getFullName() << " thrown: " << e.what());
        }
        catch(Base::Exception& e){
            e.ReportException();
        }
        catch(const std::exception& e){
            FC_ERR("C++ exception in " << Obj.getFullName() << " thrown " << e.what());
        }
        catch (...) {
            FC_ERR("Cannot update representation for " << Obj.getFullName());
        }

        handleChildren3D(viewProvider);

        if (viewProvider->isDerivedFrom(ViewProviderDocumentObject::getClassTypeId()))
            signalChangedObject(static_cast<ViewProviderDocumentObject&>(*viewProvider), Prop);
    }

    // That it marks the document modified is said by App
    // (Document::signalEdited), not decided here

    getMainWindow()->updateActions(true);
}

void Document::slotRelabelObject(const App::DocumentObject& Obj)
{
    ViewProvider* viewProvider = getViewProvider(&Obj);
    if (viewProvider && viewProvider->isDerivedFrom(ViewProviderDocumentObject::getClassTypeId())) {
        signalRelabelObject(*(static_cast<ViewProviderDocumentObject*>(viewProvider)));
    }
}

void Document::slotTransactionAppend(const App::DocumentObject& obj, App::Transaction* transaction)
{
    ViewProvider* viewProvider = getViewProvider(&obj);
    if (viewProvider && viewProvider->isDerivedFrom(ViewProviderDocumentObject::getClassTypeId())) {
        transaction->addObjectDel(viewProvider);
    }
}

void Document::slotTransactionRemove(const App::DocumentObject& obj, App::Transaction* transaction)
{
    std::map<const App::DocumentObject*,ViewProviderDocumentObject*>::const_iterator
    it = d->_ViewProviderMap.find(&obj);
    if (it != d->_ViewProviderMap.end()) {
        ViewProvider* viewProvider = it->second;

        auto itC = d->_CoinMap.find(viewProvider->getRoot());
        if(itC != d->_CoinMap.end())
            d->_CoinMap.erase(itC);

        d->_ViewProviderMap.erase(&obj);
        // It leaves the document, so it is nobody's claimed child any more.
        // The map is keyed by the view provider's address, and its entries
        // went only where a parent's children are grouped again -- which
        // does not see a child whose view provider is gone from the map
        // above. So the entry of a deleted child stayed for good: the next
        // view provider made at that address was taken for claimed and the
        // viewer did not put its root into the scene, an object made after
        // a deletion that was never seen (about one in 30 to 60 on Linux);
        // and a child brought back by an undo was counted twice, so it
        // stayed out of the scene when it left its parent. Brought back, it
        // is claimed anew by its parent, from nothing.
        d->_ClaimedViewProviders.erase(viewProvider);
        // transaction being a nullptr indicates that undo/redo is off and the object
        // can be safely deleted
        if (transaction)
            transaction->addObjectNew(viewProvider);
        else if (LeavingEdit::keep(viewProvider))
            viewProvider->detachFromDocument();
        else if (!App::TransactionGuard::addPendingRemove(viewProvider))
            delete viewProvider;
    }
}

void Document::slotActivatedObject(const App::DocumentObject& Obj)
{
    ViewProvider* viewProvider = getViewProvider(&Obj);
    if (viewProvider && viewProvider->isDerivedFrom(ViewProviderDocumentObject::getClassTypeId())) {
        signalActivatedObject(*(static_cast<ViewProviderDocumentObject*>(viewProvider)));
    }
}

void Document::slotUndoDocument(const App::Document& doc)
{
    if (d->_pcDocument != &doc)
        return;

    signalUndoDocument(*this);
    getMainWindow()->updateActions();
}

void Document::slotRedoDocument(const App::Document& doc)
{
    if (d->_pcDocument != &doc)
        return;

    signalRedoDocument(*this);
    getMainWindow()->updateActions();
}

void Document::slotRecomputed(const App::Document& doc,
        const std::vector<App::DocumentObject*> &objs)
{
    if (d->_pcDocument != &doc)
        return;

    for (auto obj : objs) {
        auto vp  = Base::freecad_dynamic_cast<ViewProviderDocumentObject>(
                Application::Instance->getViewProvider(obj));
        if (vp)
            vp->updateChildren(false);
    }

    getMainWindow()->updateActions();
    TreeWidget::updateStatus();
}

// This function is called when some asks to recompute a document that is marked
// as 'SkipRecompute'. We'll check if we are the current document, and if either
// not given an explicit recomputing object list, or the given single object is
// the eidting object or the active object. If the conditions are met, we'll
// force recompute only that object and all its dependent objects.
void Document::slotSkipRecompute(const App::Document& doc, const std::vector<App::DocumentObject*> &objs)
{
    if (d->_pcDocument != &doc)
        return;
    if(objs.size()>1 ||
       App::GetApplication().getActiveDocument()!=&doc ||
       !doc.testStatus(App::Document::AllowPartialRecompute))
        return;
    App::DocumentObject *obj = nullptr;
    if(Application::Instance->isInEdit(this)) {
        auto vp = dynamic_cast<ViewProviderDocumentObject*>(getInEdit());
        if(vp)
            obj = vp->getObject();
    }
    if(!obj)
        obj = doc.getActiveObject();
    if(!obj || !obj->isAttachedToDocument() || (!objs.empty() && objs.front()!=obj))
        return;
    obj->recomputeFeature(true);
}

void Document::slotTouchedObject(const App::DocumentObject &Obj)
{
    getMainWindow()->updateActions(true);
    if (Obj.isTouched()) {
        auto it = d->_ViewProviderMap.find(&Obj);
        if (it !=d->_ViewProviderMap.end())
            it->second->updateChildren(true);
    }
}

void Document::addViewProvider(Gui::ViewProviderDocumentObject* vp)
{
    // Hint: The undo/redo first adds the view provider to the Gui
    // document before adding the objects to the App document.

    // the view provider is added by TransactionViewProvider and an
    // object can be there only once
    assert(d->_ViewProviderMap.find(vp->getObject()) == d->_ViewProviderMap.end());
    vp->setStatus(Detach, false);
    d->_ViewProviderMap[vp->getObject()] = vp;
    d->_CoinMap[vp->getRoot()] = vp;
}

void Document::setModified(bool b)
{
    // Not while the load's view providers are still being built. What sets
    // the flag then is the drain: its slices replay the file's own record
    // through the handlers every change goes through, and
    // finishDeferredRestore() puts the flag back to what the load left. In
    // between the document said it was modified: its tab had the mark, and
    // a close (Ctrl+W, the tab's button) asked "save your changes?" of a
    // document that was only opened -- from inside a slice, if that is
    // where the event ran, where Save wrote the file without the view
    // providers the drain had not reached.
    // What anybody else changes meanwhile is a change like any other: it was
    // lost to that end once, and the document read again over it (register
    // 1548).
    const bool was = isModified();
    // Opening a version or a branch by itself names it, moves it to its
    // branch's end and finds its links, after it is read (register 1553)
    if (b && d->_pcDocument->testStatus(App::Document::VersionDoc)
            && (App::FileHistory::isOpeningVersion() || App::GetApplication().isRestoring())) {
        return;
    }
    if (!d->_deferVPs) {
        d->_isModified = b;
        d->_deferEdited = false;
    }
    else {
        if (!d->_deferApplying)
            d->_deferEdited = b;
        if (!b)
            d->_isModified = false;
    }
    b = isModified();
    if (b == was)
        return;

    std::list<MDIView*> mdis = getMDIViews();
    for (auto & mdi : mdis) {
        mdi->setWindowModified(b);
    }

    signalChangedModified(*this);
}

bool Document::isModified() const
{
    return d->_isModified || d->_deferEdited;
}


ViewProviderDocumentObject* Document::getViewProviderByPathFromTail(SoPath * path) const
{
    // Get the lowest root node in the pick path!
    for (int i = 0; i < path->getLength(); i++) {
        SoNode *node = path->getNodeFromTail(i);
        if (node->isOfType(SoSeparator::getClassTypeId())) {
            auto it = d->_CoinMap.find(static_cast<SoSeparator*>(node));
            if(it!=d->_CoinMap.end())
                return it->second;
        }
    }

    return nullptr;
}

ViewProviderDocumentObject* Document::getViewProviderByPathFromHead(SoPath * path) const
{
    for (int i = 0; i < path->getLength(); i++) {
        SoNode *node = path->getNode(i);
        if (node->isOfType(SoSeparator::getClassTypeId())) {
            for (auto &s : d->_editSessions) {
                if (node == s->rootNode && s->viewProvider)
                    return Base::freecad_dynamic_cast<ViewProviderDocumentObject>(s->viewProvider);
            }
            auto it = d->_CoinMap.find(static_cast<SoSeparator*>(node));
            if(it!=d->_CoinMap.end())
                return it->second;
        }
    }

    return nullptr;
}

ViewProviderDocumentObject *Document::getViewProvider(SoNode *node) const {
    if(!node || !node->isOfType(SoSeparator::getClassTypeId()))
        return nullptr;
    auto it = d->_CoinMap.find(static_cast<SoSeparator*>(node));
    if(it!=d->_CoinMap.end())
        return it->second;
    return nullptr;
}

std::vector<std::pair<ViewProviderDocumentObject*,int> > Document::getViewProvidersByPath(SoPath * path) const
{
    std::vector<std::pair<ViewProviderDocumentObject*,int> > ret;
    for (int i = 0; i < path->getLength(); i++) {
        SoNode *node = path->getNodeFromTail(i);
        if (node->isOfType(SoSeparator::getClassTypeId())) {
            auto it = d->_CoinMap.find(static_cast<SoSeparator*>(node));
            if(it!=d->_CoinMap.end())
                ret.emplace_back(it->second,i);
        }
    }
    return ret;
}

App::Document* Document::getDocument() const
{
    return d->_pcDocument;
}

namespace
{
/// The first save after a recovery, where parts of the document did not come
/// back: whether to go on without them (register 1492)
bool saveWithoutLost(const App::Document* doc, bool inPlace)
{
    const auto lost = doc->getLostInRecovery();
    if (lost.empty())
        return true;
    constexpr int most = 5;
    QStringList names;
    for (const auto& name : lost) {
        if (names.size() < most)
            names << QString::fromUtf8(name.c_str());
    }
    QString named = names.join(QStringLiteral(", "));
    if (const int more = static_cast<int>(lost.size()) - most; more > 0)
        named = QObject::tr("%1 and %n more", "objects", more).arg(named);
    QMessageBox box(QMessageBox::Warning, QObject::tr("Save without these parts?"),
                    QObject::tr("These came back from the crash without a part that could not be "
                                "read: %1").arg(named),
                    QMessageBox::Save | QMessageBox::Cancel, getMainWindow());
    box.setTextFormat(Qt::PlainText);
    QString text = QObject::tr("What you save will be without these parts. Nothing was saved yet.");
    if (inPlace && Base::FileInfo(doc->FileName.getValue()).exists())
        text += QStringLiteral("\n\n")
            + QObject::tr("To keep the original file as it is, cancel and save under another name.");
    box.setInformativeText(text);
    box.setDefaultButton(QMessageBox::Cancel);
    box.setEscapeButton(QMessageBox::Cancel);
    if (box.exec() == QMessageBox::Save)
        return true;
    getMainWindow()->showMessage(QObject::tr("Saving aborted"), 2000);
    return false;
}
}  // namespace

bool Document::runSave(const App::Document* doc, const std::string& call, bool hasParameters)
{
    if (!saveWithoutLost(doc, call.find(").save(") != std::string::npos))
        return false;
    try {
        Command::doCommand(Command::Doc, "%s)", call.c_str());
        return true;
    }
    catch (const Base::Exception& e) {
        const auto files = doc->getFilesNotRead();
        if (files.empty())
            throw;
        e.ReportException();
        QStringList owners;
        for (const auto& file : files.files) {
            for (const auto& referrer : file.referrers) {
                const auto obj = referrer.id ? doc->getObjectByID(referrer.id) : nullptr;
                const QString name = QString::fromUtf8(
                    obj ? obj->Label.getValue() : referrer.name.c_str());
                if (!owners.contains(name))
                    owners << name;
            }
        }
        constexpr int most = 5;
        const int more = static_cast<int>(owners.size()) - most;
        QString named = QStringList(owners.mid(0, most)).join(QStringLiteral(", "));
        if (more > 0)
            named = QObject::tr("%1 and %n more", "objects", more).arg(named);
        QStringList what;
        if (!files.files.empty())
            what << (files.archive
                         ? QObject::tr("%n part(s) of the document's file cannot be read now, of: %1",
                                       "", static_cast<int>(files.files.size()))
                         : QObject::tr("%n file(s) of the document's folder cannot be read now, of: "
                                       "%1", "", static_cast<int>(files.files.size()))).arg(named);
        if (files.older)
            what << QObject::tr("%n file(s) of older states in the document's history cannot be "
                                "read now", "", static_cast<int>(files.older));
        QMessageBox box(QMessageBox::Question, QObject::tr("Save without these files?"),
                        what.join(QStringLiteral("\n")), QMessageBox::Yes | QMessageBox::No,
                        getMainWindow());
        box.setTextFormat(Qt::PlainText);
        box.setInformativeText(
            files.archive ?
            QObject::tr("The disk may be failing, or another program may hold the file. Nothing was "
                        "saved yet.\n\nSave without them? They will be missing in what is saved. "
                        "Saved in the same place, they are gone for good.") :
            QObject::tr("Another program may have them open, or the folder is not to be reached. "
                        "Nothing was saved yet.\n\nSave without them? They will be missing in what "
                        "is saved. The open document keeps them, and a later save has them again "
                        "once they can be read."));
        box.setDefaultButton(QMessageBox::No);
        box.setEscapeButton(QMessageBox::No);
        if (box.exec() != QMessageBox::Yes) {
            getMainWindow()->showMessage(QObject::tr("Saving aborted"), 2000);
            return false;
        }
    }
    Command::doCommand(Command::Doc, "%s%sleaveOutUnread=True)", call.c_str(),
                       hasParameters ? ", " : "");
    return true;
}

bool Document::askIfSavingFailed(const QString& error)
{
    int ret = QMessageBox::question(
        getMainWindow(),
        QObject::tr("Could not save document"),
        QObject::tr("There was an issue trying to save the file. "
                    "This may be because some of the parent folders do not exist, "
                    "or you do not have sufficient permissions, "
                    "or for other reasons. Error details:\n\n\"%1\"\n\n"
                    "Would you like to save the file with a different name?")
        .arg(error),
        QMessageBox::Yes, QMessageBox::No);

    if (ret == QMessageBox::No) {
        // TODO: Understand what exactly is supposed to be returned here
        getMainWindow()->showMessage(QObject::tr("Saving aborted"), 2000);
        return false;
    }
    else if (ret == QMessageBox::Yes) {
        return saveAs();
    }

    return false;
}

namespace {
/** Whether anything in the document needs the blob store to keep its content.
 *
 * Asks the properties rather than looking for an appearance: what makes a
 * format choice more than a size trade is a referrer with no schema 4
 * spelling for its content, and only the property knows that
 * (App::BlobReferrerProperty::blobContentNeedsStore). View provider
 * properties are scanned too -- ShapeAppearance, today's only such
 * referrer, is one of them.
 *
 * The history is not asked here: see losesHistory().
 */
bool needsBlobStore(App::Document *doc)
{
    auto scan = [](const App::PropertyContainer *container) {
        std::vector<App::Property*> props;
        container->getPropertyList(props);
        for (auto prop : props) {
            if (prop->isDerivedFrom<App::PropertyHistory>())
                continue;
            auto referrer = dynamic_cast<const App::BlobReferrerProperty*>(prop);
            if (referrer && referrer->blobContentNeedsStore())
                return true;
        }
        return false;
    };

    if (scan(doc))
        return true;
    auto gdoc = Application::Instance->getDocument(doc);
    for (auto obj : doc->getObjects()) {
        if (scan(obj))
            return true;
        if (gdoc) {
            if (auto vp = gdoc->getViewProvider(obj)) {
                if (scan(vp))
                    return true;
            }
        }
    }
    return false;
}

/** Whether a standard file in the place of the document's own loses a history.
 *
 * Its file has to hold one: a document that is a standard file already has none
 * in it, whatever the session still remembers, and one that came from a .TStd
 * file has the property left, empty.
 */
bool losesHistory(App::Document *doc)
{
    auto history = Base::freecad_dynamic_cast<App::PropertyHistory>(
        doc->getPropertyByName("History"));
    return history && !history->isEmpty() && doc->getFileSchemaVersion() >= 5;
}

/// What a format prompt settles: the format to write, or nothing because the
/// save itself was called off.
enum class FormatAnswer { Compact, Standard, Cancel };

/** The explicit statement that the compact format is this fork's own.
 *
 * Shown when a save resolves to compact, once, with a way to turn it off --
 * not as a heading inside the file dialog. A warning that appears and
 * disappears as a radio button is clicked reads as a flicker, and the case
 * that matters most never toggles anything: a new document is compact
 * already, so nobody would ever have seen it.
 */
FormatAnswer confirmCompactFormat(ParameterGrp::handle hGrp)
{
    if (!hGrp->GetBool("WarnCompactFormat", true))
        return FormatAnswer::Compact;

    QMessageBox box(getMainWindow());
    box.setIcon(QMessageBox::Warning);
    box.setWindowTitle(QObject::tr("Incompatible file format"));
    box.setText(QObject::tr("<b>This file will not open in any other FreeCAD.</b>"));
    box.setInformativeText(QObject::tr(
                "The compact format is this FreeCAD's own. No other build reads it "
                "-- not upstream, not an older release of this fork; they report a "
                "broken file rather than a format they do not know.\n\n"
                "The standard format opens everywhere, and is the one to pick for a "
                "file that has to leave this machine."));
    auto keep = box.addButton(QObject::tr("Save compact"), QMessageBox::AcceptRole);
    auto standard = box.addButton(QObject::tr("Use standard format"), QMessageBox::ActionRole);
    box.addButton(QMessageBox::Cancel);
    box.setDefaultButton(keep);
    auto again = new QCheckBox(QObject::tr("Do not warn again"), &box);
    box.setCheckBox(again);
    box.exec();

    auto clicked = box.clickedButton();
    if (clicked != keep && clicked != standard)
        return FormatAnswer::Cancel;
    // The suppression is about the warning, not about the format chosen this
    // time round: someone who never wants to see it again means it whichever
    // button they leave by.
    if (again->isChecked())
        hGrp->SetBool("WarnCompactFormat", false);
    return clicked == keep ? FormatAnswer::Compact : FormatAnswer::Standard;
}

/** The other half: content the format about to be written cannot carry.
 *
 * Fires only when the scan found something that would actually be dropped,
 * so it is a decision and not a reminder, and offers the upgrade first
 * because the alternative loses data. `acked` comes back set when the user
 * asked not to be told again about this document; without it that is not
 * offered.
 */
FormatAnswer confirmSchemaUpgrade(const QStringList &docs, bool history, bool content,
                                  bool *acked = nullptr)
{
    QMessageBox box(getMainWindow());
    box.setIcon(QMessageBox::Warning);
    box.setWindowTitle(QObject::tr("File content will be dropped"));
    box.setText(QObject::tr("<b>The standard format cannot store everything this "
                            "document holds.</b>"));
    QString detail;
    if (history)
        detail += QObject::tr(
                "The file does not keep the history of the document and its versions.")
            + QStringLiteral("\n\n");
    if (content)
        detail += QObject::tr(
                "Texture images are missing when the file is opened again. A material "
                "of your own is found again only on a computer that has it in its "
                "material library.")
            + QStringLiteral("\n\n");
    detail += QObject::tr("A .TStd file keeps all of this. Only this program opens it.");
    if (docs.size() > 1)
        detail += QObject::tr("\n\nAffected documents: %1").arg(docs.join(QStringLiteral(", ")));
    box.setInformativeText(detail);
    auto upgrade = box.addButton(QObject::tr("Save as .TStd"), QMessageBox::AcceptRole);
    auto anyway = box.addButton(QObject::tr("Save anyway"), QMessageBox::DestructiveRole);
    box.addButton(QMessageBox::Cancel);
    box.setDefaultButton(upgrade);
    QCheckBox* again = nullptr;
    if (acked) {
        again = new QCheckBox(QObject::tr("Do not ask again for this document"), &box);
        box.setCheckBox(again);
    }
    box.exec();

    auto clicked = box.clickedButton();
    if (clicked == upgrade)
        return FormatAnswer::Compact;
    if (clicked != anyway)
        return FormatAnswer::Cancel;
    if (acked)
        *acked = again->isChecked();
    return FormatAnswer::Standard;
}

/// Where a plain save of `doc` is about to go, kept to tell the user afterwards.
struct SaveTarget
{
    explicit SaveTarget(App::Document* doc)
        : doc(doc)
        , opened(doc->FileName.getStrValue())
        , target(doc->getSaveFileName())
        , existed(target != opened && Base::FileInfo(target).exists())
        , misnamed(App::Document::schemaForName(opened) != 0
                   && doc->getFileSchemaVersion() == doc->getSaveSchemaVersion())
    {}

    /** Said once the save is through: a file other builds read was left as
     * it was and the document now lives at a sibling under the new format's
     * extension (App::Document::getSaveFileName).
     */
    void report() const
    {
        if (doc->FileName.getStrValue() == opened)
            return;
        const QString saved = QString::fromUtf8(Base::FileInfo(target).fileName().c_str());
        const QString kept = QString::fromUtf8(Base::FileInfo(opened).fileName().c_str());
        QMessageBox box(QMessageBox::Warning, QObject::tr("Saved as a new file"),
                        existed ? QObject::tr("<b>Saved as %1, replacing the one there.</b>")
                                      .arg(saved.toHtmlEscaped())
                                : QObject::tr("<b>Saved as %1.</b>").arg(saved.toHtmlEscaped()),
                        QMessageBox::Ok, getMainWindow());
        box.setInformativeText(misnamed
            ? QObject::tr("%1 is unchanged. Its name did not fit the format it is in, so the "
                          "document has a file of the right name now.").arg(kept)
            : QObject::tr("%1 is unchanged. The new format does not open in other FreeCAD "
                          "versions, so it gets its own file. To update %1 itself, use Save As "
                          "with the standard format.")
                  .arg(kept));
        box.exec();
        getMainWindow()->appendRecentFile(QString::fromUtf8(target.c_str()));
    }

    App::Document* doc;
    std::string opened;
    std::string target;
    bool existed;
    /// Its name was not that of the format it is in
    bool misnamed;
};

/** `fn` given the extension of the format about to be written, asking before
 * a renamed target replaces a file the dialog never asked about. False when
 * the user declines.
 */
bool nameForSchema(QString& fn, long schema)
{
    const std::string named = App::Document::fileNameForSchema(fn.toUtf8().constData(), schema);
    const QString renamed = QString::fromUtf8(named.c_str());
    if (renamed == fn)
        return true;
    if (QFileInfo::exists(renamed)
            && QMessageBox::question(getMainWindow(), QObject::tr("Replace file"),
                                     QObject::tr("%1 already exists. Replace it?")
                                         .arg(QFileInfo(renamed).fileName()),
                                     QMessageBox::Yes | QMessageBox::No, QMessageBox::No)
                != QMessageBox::Yes)
        return false;
    fn = renamed;
    return true;
}

/// A save dialog's document filter, the format about to be written first so
/// that a name typed without an extension gets that one.
QString documentFilter(const QString& label, bool compact)
{
    return compact ? QStringLiteral("%1 (*.TStd *.FCStd)").arg(label)
                   : QStringLiteral("%1 (*.FCStd *.TStd)").arg(label);
}

} // anonymous namespace

/* Offer the schema their own content needs to every document about to be
 * written, before the first of them is. A document that has never been saved
 * is skipped: it is going through the save dialog, which makes the same offer
 * with the format row in hand.
 */
bool Document::offerSchemaUpgrade(const std::vector<App::Document*> &docs)
{
    // The Gui documents, not the App ones: an answer of "save it away
    // anyway" is remembered on the document it was given for.
    std::vector<Document*> upgrade;
    QStringList names;
    bool history = false;
    bool content = false;
    for (auto doc : docs) {
        auto gdoc = Application::Instance->getDocument(doc);
        if (!gdoc || gdoc->d->_schemaDowngradeAcked
                || doc->testStatus(App::Document::PartialDoc)
                || doc->testStatus(App::Document::VersionDoc)
                || doc->testStatus(App::Document::TempDoc)
                || !doc->isSaved()
                || doc->getSaveSchemaVersion() >= 5)
            continue;
        const bool past = losesHistory(doc);
        const bool own = needsBlobStore(doc);
        if (!past && !own)
            continue;
        history = history || past;
        content = content || own;
        upgrade.push_back(gdoc);
        names << QString::fromUtf8(doc->Label.getValue());
    }
    if (upgrade.empty())
        return true;

    bool acked = false;
    switch (confirmSchemaUpgrade(names, history, content, &acked)) {
    case FormatAnswer::Compact:
        for (auto gdoc : upgrade)
            Command::doCommand(Command::Doc,
                    "App.getDocument(\"%s\").SaveSchemaVersion = %d",
                    gdoc->getDocument()->getName(),
                    (int)App::Document::getCurrentSchemaVersion());
        break;
    case FormatAnswer::Standard:
        for (auto gdoc : upgrade)
            gdoc->d->_schemaDowngradeAcked = acked;
        break;
    case FormatAnswer::Cancel:
        return false;
    }
    return true;
}

namespace {
/// The loaded links pinned to version `num` of `file`.
std::vector<App::PropertyXLink*> linksPinnedTo(const std::string& file, int64_t num)
{
    std::vector<App::PropertyXLink*> links;
    for (auto link : App::PropertyXLink::getPinsTo(file)) {
        if (link->getPinVersion() == num)
            links.push_back(link);
    }
    return links;
}

/// Save a version document into its file's history, on its branch: the file
/// opens as it did (docs/TransactionLogJournal.md sec 27.28)
bool saveVersionToHistory(Gui::Document* gdoc)
{
    try {
        Gui::WaitCursor wc;
        gdoc->getDocument()->saveToLog();
    }
    catch (const Base::Exception& e) {
        QMessageBox::critical(getMainWindow(), QObject::tr("Saving document failed"),
                              QString::fromUtf8(e.what()));
        return false;
    }
    // Its history holds what it shows: nothing is left to save.
    gdoc->setModified(false);
    // Where to look for it: an older version has a branch made for it, and what
    // the file opens as has not changed
    App::FileHistory::NameParts parts;
    if (App::FileHistory::parseName(gdoc->getDocument()->FileName.getStrValue(), parts)) {
        const QString text = QObject::tr("Saved in the history of %1, on branch %2")
            .arg(QString::fromUtf8(Base::FileInfo(parts.file).fileName().c_str()),
                 QString::fromUtf8(parts.branch.c_str()));
        Base::Console().Message("%s\n", text.toUtf8().constData());
        getMainWindow()->showMessage(text);
    }
    return true;
}

/// Save a version document over its file, asking first, then offer to
/// re-pin the loaded links that pin the version it was
/// (docs/TransactionLogJournal.md sec 27.5 ruling 4, 27.16).
bool saveVersionDocument(Gui::Document* gdoc)
{
    App::Document* doc = gdoc->getDocument();
    App::FileHistory::NameParts parts;
    if (!App::FileHistory::parseName(doc->FileName.getStrValue(), parts))
        return false;
    const std::string file = parts.file;
    const int64_t num = parts.version;
    App::TransactionLog* log = doc->getTransactionLog();
    if (!num || file.empty() || !log)
        return false;
    // The instance pins show is the version itself (docs/TransactionLogJournal.md
    // sec 27.22): nothing in it can change, so there is nothing to save.
    if (doc->testStatus(App::Document::FrozenVersion)) {
        QMessageBox::information(
            getMainWindow(), QObject::tr("Save a version"),
            QObject::tr("This is version %1 of %2 as the links pinned to it show it. It cannot "
                        "be changed or saved; open the version from the log to work on it.")
                .arg(num)
                .arg(QString::fromUtf8(Base::FileInfo(file).fileName().c_str())));
        return false;
    }
    const QString name = QString::fromUtf8(Base::FileInfo(file).fileName().c_str());
    // Said first (ruled 2026-10-15): this is not the file's own document,
    // which is on the branch the file is checked out on -- a branch served
    // in a document of its own is saved from a document nobody sees
    App::Document* own = nullptr;
    for (auto other : log->documents()) {
        if (other != doc && !other->testStatus(App::Document::VersionDoc))
            own = other;
    }
    App::LogBranch mine;
    App::LogBranch theirs;
    App::TransactionLog* ownLog = own ? own->getTransactionLog() : nullptr;
    QString text;
    if (log->branch() && log->store().getBranch(log->branch(), mine) && ownLog
            && log->store().getBranch(ownLog->branch(), theirs) && theirs.id != mine.id)
        text = QObject::tr("This is branch %1 of %2, not the branch the file is checked out "
                           "on: that is %3, in %4.")
                   .arg(QString::fromUtf8(mine.name.c_str()), name,
                        QString::fromUtf8(theirs.name.c_str()),
                        QString::fromUtf8(own->Label.getValue()));
    else if (own)
        text = QObject::tr("This is not the document %1 is checked out as: that is %2.")
                   .arg(name, QString::fromUtf8(own->Label.getValue()));
    else
        text = QObject::tr("This is not the document %1 is checked out as, which is not open.")
                   .arg(name);
    text += QStringLiteral("\n\n");
    text += linksPinnedTo(file, num).empty()
        ? QObject::tr("It is version %1 of %2.").arg(num).arg(name)
        : QObject::tr("It is version %1 of %2, and other documents pin it.")
              .arg(num).arg(name);
    App::LogBranch branch;
    if (log->branch() && log->store().getBranch(log->branch(), branch))
        text += QLatin1Char(' ')
            + QObject::tr("Saving writes it over %1, as branch %2.")
                  .arg(name, QString::fromUtf8(branch.name.c_str()));
    else
        text += QLatin1Char(' ')
            + QObject::tr("Saving writes it over %1, which then reopens on this version's branch.")
                  .arg(name);
    for (auto other : log->documents()) {
        if (other != doc && !other->testStatus(App::Document::VersionDoc))
            text += QStringLiteral("\n\n")
                + QObject::tr("%1 is open too: whichever of the two is saved last is "
                              "what the file holds.")
                      .arg(QString::fromUtf8(other->Label.getValue()));
    }
    // Save to History (docs/TransactionLogJournal.md sec 27.22, 27.28), the default:
    // the version's work kept in the file's history, the file as it was.
    text += QStringLiteral("\n\n")
        + QObject::tr("Save to History keeps it in the file's history instead, and leaves "
                      "what the file opens as unchanged.");
    QMessageBox box(QMessageBox::Warning, QObject::tr("Save a version"), text,
                    QMessageBox::Save | QMessageBox::Cancel, getMainWindow());
    box.button(QMessageBox::Save)->setText(QObject::tr("Save over File"));
    QPushButton* toHistory = box.addButton(QObject::tr("Save to History"), QMessageBox::AcceptRole);
    box.setDefaultButton(toHistory);
    box.exec();
    if (box.clickedButton() == toHistory)
        return saveVersionToHistory(gdoc);
    if (box.clickedButton() != box.button(QMessageBox::Save))
        return false;

    int64_t saved = 0;
    try {
        Gui::WaitCursor wc;
        App::SaveTrigger trigger("schema-upgrade-box");
        saved = doc->saveVersionAsFile();
    }
    catch (const Base::Exception& e) {
        QMessageBox::critical(getMainWindow(), QObject::tr("Saving document failed"),
                              QString::fromUtf8(e.what()));
        return false;
    }
    gdoc->setModified(false);

    auto pins = linksPinnedTo(file, num);
    if (pins.empty() || !saved)
        return true;
    if (QMessageBox::question(getMainWindow(), QObject::tr("Re-pin links"),
                              QObject::tr("%n link(s) pin version %1 of %2. Pin them to "
                                          "version %3, which was just saved?",
                                          nullptr, int(pins.size()))
                                  .arg(num).arg(name).arg(saved),
                              QMessageBox::Yes | QMessageBox::No, QMessageBox::Yes)
            != QMessageBox::Yes)
        return true;
    Command::openCommand(QT_TRANSLATE_NOOP("Command", "Re-pin links"));
    try {
        for (auto link : pins) {
            if (auto owner = Base::freecad_dynamic_cast<App::DocumentObject>(link->getContainer()))
                FCMD_OBJ_CMD(owner, "pinLink('" << link->getName() << "', " << saved << ")");
        }
        Command::commitCommand();
    }
    catch (const Base::Exception& e) {
        Command::abortCommand();
        QMessageBox::critical(getMainWindow(), QObject::tr("Re-pin links"),
                              QString::fromUtf8(e.what()));
    }
    return true;
}
}   // namespace

bool Document::hasChangesToSave() const
{
    const App::Document* doc = getDocument();
    return isModified() && !doc->testStatus(App::Document::PartialDoc)
        && !doc->testStatus(App::Document::FrozenVersion)
        && !doc->testStatus(App::Document::TempDoc);
}

bool Document::saveToClose()
{
    return getDocument()->testStatus(App::Document::VersionDoc) ? saveVersionToHistory(this)
                                                                : save();
}

QString Document::nameInQuestions() const
{
    const App::Document* doc = getDocument();
    const QString label = QString::fromUtf8(doc->Label.getValue());
    App::FileHistory::NameParts parts;
    if (!doc->testStatus(App::Document::VersionDoc)
            || !App::FileHistory::parseName(doc->FileName.getStrValue(), parts)
            || parts.branch.empty())
        return label;
    // The label ends as the name does, in the branch and the version
    const QString tail = QStringLiteral("@%1@v%2")
                             .arg(QString::fromUtf8(parts.branch.c_str()),
                                  QString::number(parts.version));
    return QObject::tr("%1, branch %2")
        .arg(label.endsWith(tail) ? label.chopped(tail.size()) : label,
             QString::fromUtf8(parts.branch.c_str()));
}

void Document::slotPinsReleased(const App::Document& doc)
{
    // Later, not inside the link machinery that let go: an undo in the same
    // step may pin it again, and closing a document from here would pull it
    // out from under that code.
    const std::string name = doc.getName();
    QTimer::singleShot(0, getMainWindow(), [name]() {
        App::Document* pinned = App::GetApplication().getDocument(name.c_str());
        if (!pinned || !pinned->testStatus(App::Document::FrozenVersion))
            return;
        App::FileHistory::NameParts parts;
        if (!App::FileHistory::parseName(pinned->FileName.getStrValue(), parts)
                || !linksPinnedTo(parts.file, parts.version).empty())
            return;
        long choice = App::DocumentParams::getClosePinnedVersion();
        if (choice == 0) {
            QMessageBox box(QMessageBox::Question, QObject::tr("Pinned version"),
                            QObject::tr("No link pins '%1' any more. Close it?")
                                .arg(QString::fromUtf8(pinned->Label.getValue())),
                            QMessageBox::Close | QMessageBox::No, getMainWindow());
            box.button(QMessageBox::No)->setText(QObject::tr("Keep Open"));
            box.setDefaultButton(QMessageBox::Close);
            auto remember = new QCheckBox(QObject::tr("Remember my choice"));
            box.setCheckBox(remember);
            const bool close = box.exec() == QMessageBox::Close;
            choice = close ? 1 : 2;
            if (remember->isChecked())
                App::DocumentParams::setClosePinnedVersion(choice);
            // The answer took a while: look again.
            pinned = App::GetApplication().getDocument(name.c_str());
            if (!pinned || !linksPinnedTo(parts.file, parts.version).empty())
                return;
        }
        if (choice == 1)
            App::GetApplication().closeDocument(name.c_str());
    });
}

/// Save the document
namespace {
/// The documents a Save As is running for, so two never saved that link to
/// each other do not ask in turn for ever.
std::set<const App::Document*> SavingAs;

/** The documents `doc` links to that were never saved, each given its file
 * by a Save As first: the links into them cannot be written without it
 * (docs/LibraryPaths.md sec 12). False when one is cancelled.
 */
bool saveUnsavedDependents(App::Document* doc)
{
    std::vector<App::Document*> docs;
    try {
        docs = doc->getDependentDocuments();
    }
    catch (const Base::Exception& e) {
        e.ReportException();
        return true;
    }
    for (auto dep : docs) {
        if (dep == doc || dep->isSaved() || SavingAs.count(dep)
                || dep->testStatus(App::Document::PartialDoc)
                || dep->testStatus(App::Document::VersionDoc)
                || dep->testStatus(App::Document::TempDoc))
            continue;
        auto gdoc = Application::Instance->getDocument(dep);
        if (gdoc && !gdoc->saveAs())
            return false;
    }
    return true;
}
}  // namespace

namespace {
/** Before a save writes anything: whether it may replace each file that is
 * there already where it puts a document beside its own (register 1261). One
 * the user gives another name instead has been saved by its Save As, and leaves
 * \a docs. False when the user calls the save off.
 */
bool askToReplace(std::vector<App::Document*>& docs)
{
    std::vector<std::pair<App::Document*, std::string>> replaced;
    std::vector<App::Document*> renamed;
    for (auto doc : docs) {
        const std::string file = doc->getFileInTheWay();
        if (file.empty())
            continue;
        QMessageBox box(QMessageBox::Question, QObject::tr("Replace file"),
                        QObject::tr("%1 already exists. Replace it?")
                            .arg(QString::fromUtf8(Base::FileInfo(file).fileName().c_str())),
                        QMessageBox::Yes | QMessageBox::Cancel, getMainWindow());
        box.setTextFormat(Qt::PlainText);
        box.setInformativeText(QObject::tr("%1 is in the standard format. Save writes the current "
                                           "format into a file beside it, and one of that name is "
                                           "there already.")
                                   .arg(QString::fromUtf8(
                                       Base::FileInfo(doc->FileName.getStrValue())
                                           .fileName().c_str())));
        auto another = box.addButton(QObject::tr("Another Name..."), QMessageBox::ActionRole);
        box.setDefaultButton(another);
        box.setEscapeButton(QMessageBox::Cancel);
        box.exec();
        if (box.clickedButton() == another)
            renamed.push_back(doc);
        else if (box.clickedButton() == box.button(QMessageBox::Yes))
            replaced.emplace_back(doc, file);
        else
            return false;
    }
    // Asked all of it before the first of them is written
    for (auto doc : renamed) {
        auto gdoc = Application::Instance->getDocument(doc);
        if (!gdoc || !gdoc->saveAs())
            return false;
        docs.erase(std::remove(docs.begin(), docs.end(), doc), docs.end());
    }
    for (const auto& [doc, file] : replaced)
        doc->mayReplaceOnSave(file);
    return true;
}
}  // namespace

namespace {
/// Whether `doc` is open in part only, which is said in the box a failed save
/// has, before anything is asked about a save that will not be (register 1395)
bool refusePartial(const App::Document* doc)
{
    try {
        doc->checkWhole();
        return false;
    }
    catch (const Base::Exception& e) {
        e.ReportException();
        QMessageBox box(QMessageBox::Critical, QObject::tr("Saving document failed"),
                        QObject::tr("%1 is open in part only, for the links to it. A document "
                                    "open in part cannot be saved: the objects that were not "
                                    "read would be missing.\n\nTo change and save it, close it "
                                    "and open it again by itself.")
                            .arg(QString::fromUtf8(doc->Label.getValue())),
                        QMessageBox::Ok, getMainWindow());
        box.setTextFormat(Qt::PlainText);
        box.exec();
        return true;
    }
}
}  // namespace

bool Document::save()
{
    if (refusePartial(getDocument()))
        return false;
    if (d->_pcDocument->testStatus(App::Document::VersionDoc))
        return saveVersionDocument(this);
    if (d->_pcDocument->isSaved()) {
        try {
            std::vector<App::Document*> docs;
            std::map<App::Document*,bool> dmap;
            try {
                docs = getDocument()->getDependentDocuments();
                for (auto it=docs.begin(); it!=docs.end();) {
                    App::Document *doc = *it;
                    if (doc == getDocument()) {
                        dmap[doc] = doc->mustExecute();
                        ++it;
                        continue;
                    }
                    auto gdoc = Application::Instance->getDocument(doc);
                    // One never saved is kept, modified or not: what links
                    // to it cannot be written without its file -- a pasted
                    // snapshot is one (docs/LibraryPaths.md sec 12).
                    if ((gdoc && !gdoc->isModified() && doc->isSaved())
                            || doc->testStatus(App::Document::PartialDoc)
                            || doc->testStatus(App::Document::VersionDoc)
                            || doc->testStatus(App::Document::TempDoc))
                    {
                        it = docs.erase(it);
                        continue;
                    }
                    dmap[doc] = doc->mustExecute();
                    ++it;
                }
            }
            catch (const Base::RuntimeError &e) {
                e.ReportException();
                docs = {getDocument()};
                dmap.clear();
                dmap[getDocument()] = getDocument()->mustExecute();
            }
            if(dmap.size() > 1) {
                int ret = QMessageBox::question(getMainWindow(),
                        QObject::tr("Save dependent files"),
                        QObject::tr("The file contains external dependencies. "
                        "Do you want to save the dependent files, too?"),
                        QMessageBox::Yes,QMessageBox::No);

                if (ret != QMessageBox::Yes) {
                    // Those never saved still are: the links into them
                    // would be lost.
                    std::map<App::Document*,bool> kept;
                    std::vector<App::Document*> keptDocs;
                    for (auto doc : docs) {
                        if (doc == getDocument() || !doc->isSaved()) {
                            kept[doc] = dmap[doc];
                            keptDocs.push_back(doc);
                        }
                    }
                    docs = std::move(keptDocs);
                    dmap = std::move(kept);
                }
            }

            // Those never saved get their file first, as Save All gives it;
            // cancelled, nothing is saved.
            std::set<App::Document*> unsaved;
            for (auto doc : docs) {
                if (doc != getDocument() && !doc->isSaved())
                    unsaved.insert(doc);
            }
            if (!saveUnsavedDependents(getDocument()))
                return false;
            // Written by their Save As: not again.
            for (auto it = docs.begin(); it != docs.end();) {
                if (unsaved.count(*it)) {
                    dmap.erase(*it);
                    it = docs.erase(it);
                    continue;
                }
                ++it;
            }

            // A plain save never opens the format dialog, and never touches
            // the schema -- so this is where a document that has GROWN
            // content the standard format cannot carry gets asked about it.
            // Silent otherwise: the scan only speaks when something would
            // actually be dropped.
            if (!offerSchemaUpgrade(docs))
                return false;
            if (!askToReplace(docs)) {
                getMainWindow()->showMessage(QObject::tr("Saving aborted"), 2000);
                return false;
            }

            Gui::WaitCursor wc;
            // save all documents
            for (auto doc : docs) {
                // Changed 'mustExecute' status may be triggered by saving external document
                if (!dmap[doc] && doc->mustExecute()) {
                    App::AutoTransaction trans("Recompute");
                    Command::doCommand(Command::Doc,"App.getDocument(\"%s\").recompute()",doc->getName());
                }

                SaveTarget target(doc);
                if (!runSave(doc, "App.getDocument(\"" + std::string(doc->getName()) + "\").save(",
                             false))
                    return false;
                auto gdoc = Application::Instance->getDocument(doc);
                if (gdoc)
                    gdoc->setModified(false);
                target.report();
            }

            // empty file name signals the intention to rebuild recent file
            // list without changing the list content.
            getMainWindow()->appendRecentFile(QString());
        }
        catch (const Base::FileException& e) {
            e.ReportException();
            return askIfSavingFailed(QString::fromUtf8(e.what()));
        }
        catch (const Base::Exception& e) {
            // Stopped at the merge of what another process saved (sec 29.8):
            // the log panel opens it, and the report view says why.
            for (auto doc : App::GetApplication().getDocuments()) {
                if (!doc->lastSavePull().conflicts.empty() && !doc->pendingSaveMerge().empty()) {
                    Base::Console().Warning("%s\n", e.what());
                    return false;
                }
            }
            QMessageBox::critical(getMainWindow(), QObject::tr("Saving document failed"),
                QString::fromUtf8(e.what()));
            return false;
        }
        return true;
    }
    else {
        return saveAs();
    }
}

namespace {
/** The document-format choice a save dialog carries.
 *
 * The choice is always on screen -- FileDialog gives the widget a full-width
 * row of its own and there is no toggle to fold it away, so what the save is
 * about to write can be read off the dialog at any moment. What compact
 * COSTS is stated by confirmCompactFormat() once the file name is in: a
 * warning heading that comes and goes with a radio button reads as a
 * flicker, and a preselected compact never toggles one. The result lands in
 * the caller's own struct -- the widget is reparented into the file dialog
 * and dies with it.
 */
class DocumentFormatOption : public QWidget
{
public:
    /** What the dialog decides, in one place.
     *
     * The format choice belongs to the document and is written to its
     * SaveSchemaVersion. The two storage choices do not: they are preferences
     * that apply to every save from here on, shown here because this is where
     * someone is already thinking about how the file will be written.
     */
    struct Choices
    {
        bool compact = false;
        bool dedupPCurves = true;
        bool dedupCongruent = true;
        bool dedupGeometry = false;
    };

    DocumentFormatOption(bool compact, Choices *result)
        : result(result)
    {
        auto layout = new QVBoxLayout(this);
        layout->setContentsMargins(0, 6, 0, 0);

        // Two rows, each one line: what the save writes, then how shapes are
        // stored in it. The labels are short enough to sit beside their
        // controls; what each one costs is one hover away, in the tooltip.
        auto formatRow = new QHBoxLayout;
        auto format = new QLabel(QObject::tr("Document format:"), this);
        format->setStyleSheet(QStringLiteral("font-weight:bold;"));
        formatRow->addWidget(format);

        standard = new QRadioButton(QObject::tr("Standard"), this);
        standard->setToolTip(QObject::tr(
                    "The format every FreeCAD version can open."));
        compactBtn = new QRadioButton(QObject::tr("Compact"), this);
        compactBtn->setToolTip(QObject::tr(
                    "Smaller files that load faster, readable by this "
                    "FreeCAD only."));
        formatRow->addWidget(standard);
        formatRow->addWidget(compactBtn);
        formatRow->addStretch();
        layout->addLayout(formatRow);

        compactBtn->setChecked(compact);
        standard->setChecked(!compact);

        // Separate, and deliberately apart from the format row: neither of
        // these costs compatibility. A file missing a pcurve a plane can rebuild, or
        // naming one table entry from two records, is ordinary BRep that every
        // FreeCAD has always read.
        auto storageRow = new QHBoxLayout;
        auto storage = new QLabel(QObject::tr("Shape storage:"), this);
        storage->setStyleSheet(QStringLiteral("font-weight:bold;"));
        storageRow->addWidget(storage);

        dedupPCurves = new QCheckBox(QObject::tr("2D curves"), this);
        dedupPCurves->setToolTip(QObject::tr(
                    "Saves the 2D curve of each edge on its face only once, and "
                    "skips the ones FreeCAD rebuilds when it opens the file. "
                    "The shapes come back exactly the same, and any FreeCAD "
                    "version opens the file. Leave it on; there is little "
                    "reason to turn it off."));
        dedupCongruent = new QCheckBox(QObject::tr("Repeated parts"), this);
        dedupCongruent->setToolTip(QObject::tr(
                    "Saves one copy of a part that appears several times, such "
                    "as the same bolt in twenty places, with each copy's "
                    "relative placement. A copy is shared only after it has "
                    "been checked to match exactly; a mirrored or slightly "
                    "different part is saved in full. Smaller files for models "
                    "with many identical parts, and any FreeCAD version opens "
                    "them. Leave it on."));
        dedupGeometry = new QCheckBox(QObject::tr("Shared geometry"), this);
        dedupGeometry->setToolTip(QObject::tr(
                    "Lets a part reuse surfaces and curves another part of the "
                    "same document already saves, instead of saving them again. "
                    "Files get noticeably smaller, but if the other part's saved "
                    "shape is lost or damaged, this part's shape is lost too. "
                    "Off by default; turn it on when file size matters more "
                    "than that risk."));
        dedupPCurves->setChecked(App::DocumentParams::getDedupShapePCurves());
        dedupCongruent->setChecked(App::DocumentParams::getDedupCongruentShapes());
        dedupGeometry->setChecked(App::DocumentParams::getDedupCrossFileGeometry());
        storageRow->addWidget(dedupPCurves);
        storageRow->addWidget(dedupCongruent);
        storageRow->addWidget(dedupGeometry);
        storageRow->addStretch();
        layout->addSpacing(2);
        layout->addLayout(storageRow);

        apply();
        QObject::connect(compactBtn, &QRadioButton::toggled,
                         [this](bool on) {
                             apply();
                             if (!followingName)
                                 renameFor(on);
                         });
        QObject::connect(dedupPCurves, &QCheckBox::toggled,
                         [this](bool) { apply(); });
        QObject::connect(dedupCongruent, &QCheckBox::toggled,
                         [this](bool) { apply(); });
        QObject::connect(dedupGeometry, &QCheckBox::toggled,
                         [this](bool) { apply(); });
    }

protected:
    /// The name field is the dialog's own, there once this widget is in it
    void showEvent(QShowEvent* event) override
    {
        QWidget::showEvent(event);
        if (nameEdit)
            return;
        nameEdit = window()->findChild<QLineEdit*>(QStringLiteral("fileNameEdit"));
        if (nameEdit)
            QObject::connect(nameEdit, &QLineEdit::textChanged, this,
                             [this](const QString& name) { chooseFor(name); });
    }

private:
    /** The format follows the name: the ending of a document typed there, or
     * a file picked in the list, is the format the save will write. A name
     * without one, as it is while an ending is half typed, says nothing about
     * the format and leaves the choice. The name itself is not touched, it is
     * being typed.
     */
    void chooseFor(const QString& name)
    {
        const long schema = App::Document::schemaForName(name.toUtf8().constData());
        if (schema == 0)
            return;
        Base::StateLocker following(followingName);
        (schema >= 5 ? compactBtn : standard)->setChecked(true);
    }

    void apply()
    {
        result->compact = compactBtn->isChecked();
        result->dedupPCurves = dedupPCurves->isChecked();
        result->dedupCongruent = dedupCongruent->isChecked();
        result->dedupGeometry = dedupGeometry->isChecked();
    }

    /// The name being typed follows the format, so the dialog shows the
    /// file the save will write: Part.TStd for compact, Part.FCStd for
    /// standard.
    void renameFor(bool compact)
    {
        if (!nameEdit)
            return;
        const std::string named = App::Document::fileNameForSchema(
            nameEdit->text().toUtf8().constData(),
            compact ? App::Document::getCurrentSchemaVersion() : 4);
        nameEdit->setText(QString::fromUtf8(named.c_str()));
    }

    Choices *result;
    QPointer<QLineEdit> nameEdit;
    /// The choice is being changed by the name, which is then left alone
    bool followingName = false;
    QRadioButton *standard;
    QRadioButton *compactBtn;
    QCheckBox *dedupPCurves;
    QCheckBox *dedupCongruent;
    QCheckBox *dedupGeometry;
};
} // anonymous namespace

/// Save the document under a new file name
bool Document::saveAs()
{
    if (refusePartial(getDocument()))
        return false;
    struct Running
    {
        const App::Document* doc;
        explicit Running(const App::Document* d) : doc(d) { SavingAs.insert(d); }
        ~Running() { SavingAs.erase(doc); }
    } running(getDocument());
    if (!saveUnsavedDependents(getDocument()))
        return false;

    getMainWindow()->showMessage(QObject::tr("Save document under new filename..."));

    // The format is the document's own promise -- SaveSchemaVersion, shown
    // and changed here and nowhere quieter. Plain Save never touches it.
    //
    // A document that has been saved keeps its own. One that has not starts
    // COMPACT, this fork's own format being what a document written here
    // should be: that is the property's default, and the last choice made in
    // this dialog can hold it back but not push it -- a cap something
    // already lowered on purpose (a script, or the property editor) is not
    // for a remembered preference to raise.
    auto hGrp = App::GetApplication().GetParameterGroupByPath(
            "User parameter:BaseApp/Preferences/Document");
    std::string curFile = getDocument()->FileName.getStrValue();
    // One that is a part of its file: beside it, under a name of its own
    // (register 1363)
    if (const std::string& of = getDocument()->incompleteOf(); curFile.empty() && !of.empty()) {
        const Base::FileInfo whole(of);
        const std::string ext = whole.extension();
        curFile = whole.dirPath() + '/' + whole.fileNamePure() + " (recovered)"
            + (ext.empty() ? std::string() : '.' + ext);
    }
    bool compact = getDocument()->getSaveSchemaVersion() >= 5;
    if (!getDocument()->isSaved())
        compact = compact && hGrp->GetBool("PreferCompactFormat", true);
    DocumentFormatOption::Choices chosen;
    chosen.compact = compact;
    chosen.dedupPCurves = App::DocumentParams::getDedupShapePCurves();
    chosen.dedupCongruent = App::DocumentParams::getDedupCongruentShapes();
    chosen.dedupGeometry = App::DocumentParams::getDedupCrossFileGeometry();

    // The extension follows the format: what the dialog opens on is the
    // file this format would write, and DocumentFormatOption keeps the two
    // together as the choice changes.
    const long schema = compact ? App::Document::getCurrentSchemaVersion() : 4;
    QString exe = qApp->applicationName();
    QString fn = FileDialog::getSaveFileName(getMainWindow(), QObject::tr("Save %1 Document").arg(exe),
        QString::fromUtf8(App::Document::fileNameForSchema(curFile, schema).c_str()),
        documentFilter(QStringLiteral("%1 %2").arg(exe, QObject::tr("Document")), compact),
        nullptr, QFileDialog::Options(), QFileDialog::AnyFile,
        new DocumentFormatOption(compact, &chosen));

    if (!fn.isEmpty()) {
        QFileInfo fi;
        fi.setFile(fn);

        const char * DocName = App::GetApplication().getDocumentName(getDocument());

        // The format is settled before a byte is written: what compact costs
        // said out loud, and -- for a standard save -- the offer of the
        // schema this document's own content needs. Either prompt can send
        // the save back the other way, and either can call it off.
        if (chosen.compact) {
            switch (confirmCompactFormat(hGrp)) {
            case FormatAnswer::Compact:
                break;
            case FormatAnswer::Standard:
                chosen.compact = false;
                break;
            case FormatAnswer::Cancel:
                getMainWindow()->showMessage(QObject::tr("Saving aborted"), 2000);
                return false;
            }
        }
        const bool ask = !chosen.compact && !d->_schemaDowngradeAcked;
        const bool past = ask && losesHistory(getDocument());
        const bool own = ask && needsBlobStore(getDocument());
        if (past || own) {
            bool acked = false;
            QStringList names;
            names << QString::fromUtf8(getDocument()->Label.getValue());
            switch (confirmSchemaUpgrade(names, past, own, &acked)) {
            case FormatAnswer::Compact:
                chosen.compact = true;
                break;
            case FormatAnswer::Standard:
                d->_schemaDowngradeAcked = acked;
                break;
            case FormatAnswer::Cancel:
                getMainWindow()->showMessage(QObject::tr("Saving aborted"), 2000);
                return false;
            }
        }

        // Whatever was typed, and whichever way the prompts above sent the
        // format: a compact file is never written under .FCStd, where every
        // other FreeCAD would try it and fail, nor a standard one under .TStd.
        if (!nameForSchema(fn, chosen.compact ? App::Document::getCurrentSchemaVersion() : 4)) {
            getMainWindow()->showMessage(QObject::tr("Saving aborted"), 2000);
            return false;
        }

        // save as new file name
        try {
            Gui::WaitCursor wc;
            hGrp->SetBool("PreferCompactFormat", chosen.compact);
            // Preferences, so they are set before the save runs and stay set
            // for the next one. Written only when changed, to leave the
            // parameter file alone otherwise.
            if (chosen.dedupPCurves != App::DocumentParams::getDedupShapePCurves())
                App::DocumentParams::setDedupShapePCurves(chosen.dedupPCurves);
            if (chosen.dedupCongruent != App::DocumentParams::getDedupCongruentShapes())
                App::DocumentParams::setDedupCongruentShapes(chosen.dedupCongruent);
            if (chosen.dedupGeometry != App::DocumentParams::getDedupCrossFileGeometry())
                App::DocumentParams::setDedupCrossFileGeometry(chosen.dedupGeometry);
            // The name says the format by now, and App::Document::saveAs()
            // takes it from there: into SaveSchemaVersion, and back out of it
            // where nothing could be written
            std::string literal = Base::Tools::pythonLiteral(fn);
            if (!runSave(d->_pcDocument,
                         "App.getDocument(\"" + std::string(DocName) + "\").saveAs(" + literal, true))
                return false;
            // App::Document::saveAs() may modify the passed file name
            fi.setFile(QString::fromUtf8(d->_pcDocument->FileName.getValue()));
            setModified(false);

            // Some (Linux) system file dialog do not append default extension
            // name.  which will cause an invalid recent file entry. Use the
            // 'FileName' property instead.
            //
            // getMainWindow()->appendRecentFile(fi.filePath());
            getMainWindow()->appendRecentFile(QString::fromUtf8(
                        getDocument()->FileName.getValue()));
        }
        catch (const Base::FileException& e) {
            e.ReportException();
            return askIfSavingFailed(QString::fromUtf8(e.what()));
        }
        catch (const Base::Exception& e) {
            QMessageBox::critical(getMainWindow(), QObject::tr("Saving document failed"),
                QString::fromUtf8(e.what()));
            return false;
        }
        return true;
    }
    else {
        getMainWindow()->showMessage(QObject::tr("Saving aborted"), 2000);
        return false;
    }
}

void Document::saveAll()
{
    std::vector<App::Document*> docs;
    try {
        docs = App::Document::getDependentDocuments(App::GetApplication().getDocuments(),true);
    }
    catch(Base::Exception &e) {
        e.ReportException();
        int ret = QMessageBox::critical(getMainWindow(), QObject::tr("Failed to save document"),
                QObject::tr("Documents contains cyclic dependencies. Do you still want to save them?"),
                QMessageBox::Yes,QMessageBox::No);
        if (ret != QMessageBox::Yes)
            return;
        docs = App::GetApplication().getDocuments();
    }

    std::map<App::Document *, bool> dmap;
    for(auto doc : docs) {
        if (doc->testStatus(App::Document::PartialDoc) || doc->testStatus(App::Document::VersionDoc)
                || doc->testStatus(App::Document::TempDoc))
            continue;
        dmap[doc] = doc->mustExecute();
    }

    // Save All writes each document at whatever schema it had decided, so it
    // owes the same offer the plain Save path makes -- once, for all of them,
    // before the first one is written.
    if (!offerSchemaUpgrade(docs))
        return;
    std::vector<App::Document*> named;
    for (auto doc : docs) {
        if (dmap.count(doc) && doc->isSaved())
            named.push_back(doc);
    }
    const std::set<App::Document*> asked(named.begin(), named.end());
    if (!askToReplace(named)) {
        getMainWindow()->showMessage(QObject::tr("Saving aborted"), 2000);
        return;
    }
    // Those given another name are saved
    docs.erase(std::remove_if(docs.begin(), docs.end(), [&](App::Document* doc) {
        return asked.count(doc) && std::find(named.begin(), named.end(), doc) == named.end();
    }), docs.end());

    for(auto doc : docs) {
        if (doc->testStatus(App::Document::PartialDoc)
                || doc->testStatus(App::Document::TempDoc))
            continue;
        auto gdoc = Application::Instance->getDocument(doc);
        if(!gdoc)
            continue;
        if (doc->testStatus(App::Document::VersionDoc)) {
            if (gdoc->hasChangesToSave() && !gdoc->saveToClose())
                break;
            continue;
        }
        if(!doc->isSaved()) {
            if(!gdoc->saveAs())
                break;
        }
        Gui::WaitCursor wc;

        try {
            // Changed 'mustExecute' status may be triggered by saving external document
            if(!dmap[doc] && doc->mustExecute()) {
                App::AutoTransaction trans("Recompute");
                Command::doCommand(Command::Doc,"App.getDocument('%s').recompute()",doc->getName());
            }
            SaveTarget target(doc);
            if (!runSave(doc, "App.getDocument('" + std::string(doc->getName()) + "').save(", false))
                break;
            gdoc->setModified(false);
            target.report();
        }
        catch (const Base::Exception& e) {
            QMessageBox::critical(getMainWindow(),
                    QObject::tr("Failed to save document") +
                        QStringLiteral(": %1").arg(QString::fromUtf8(doc->getName())),
                    QString::fromUtf8(e.what()));
            break;
        }
    }
    // empty file name signals the intention to rebuild recent file
    // list without changing the list content.
    getMainWindow()->appendRecentFile(QString());
    for (auto doc : docs) {
        if (doc->testStatus(App::Document::PartialDoc) && doc->isChanged())
            refusePartial(doc);
    }
}

/// Save a copy of the document under a new file name
bool Document::saveCopy()
{
    if (refusePartial(getDocument()))
        return false;
    getMainWindow()->showMessage(QObject::tr("Save a copy of the document under new filename..."));

    // The dialog opens on the document's own format. The copy is written in
    // the one its name says, which App::Document::saveCopy() takes for the
    // time of the writing: the document keeps its own.
    long schema = getDocument()->getSaveSchemaVersion();
    const bool compact = schema >= 5;
    QString exe = qApp->applicationName();
    QString fn = FileDialog::getSaveFileName(getMainWindow(), QObject::tr("Save %1 Document").arg(exe),
        QString::fromUtf8(App::Document::fileNameForSchema(
            getDocument()->FileName.getStrValue(), schema).c_str()),
        documentFilter(QObject::tr("%1 document").arg(exe), compact));
    // What the copy will not hold, with the user not asked about it
    QStringList untold;
    if (!fn.isEmpty()) {
        if (const long named = App::Document::schemaForName(fn.toUtf8().constData()))
            schema = named;
        // What Save As asks of a standard file that cannot hold all of the
        // document. The answer is this copy's, and is not kept for the
        // document's own saves
        if (schema < 5) {
            const bool past = losesHistory(getDocument());
            const bool own = needsBlobStore(getDocument());
            if (d->_schemaDowngradeAcked) {
                if (past)
                    untold << QStringLiteral("the document's history");
                if (own)
                    untold << QStringLiteral("its texture images or materials of your own");
            }
            else if (past || own) {
                const QStringList names {
                    QString::fromUtf8(getDocument()->Label.getValue())};
                switch (confirmSchemaUpgrade(names, past, own)) {
                case FormatAnswer::Compact:
                    schema = App::Document::getCurrentSchemaVersion();
                    break;
                case FormatAnswer::Standard:
                    break;
                case FormatAnswer::Cancel:
                    fn.clear();
                    break;
                }
            }
        }
        if (!fn.isEmpty() && !nameForSchema(fn, schema))
            fn.clear();
    }
    if (!fn.isEmpty()) {
        const char * DocName = App::GetApplication().getDocumentName(getDocument());

        // save as new file name
        Gui::WaitCursor wc;
        std::string pyfn = Base::Tools::pythonLiteral(fn);
        try {
            if (!runSave(d->_pcDocument,
                         "App.getDocument(\"" + std::string(DocName) + "\").saveCopy(" + pyfn, true))
                return false;
            // as a script's copy is reported
            if (!untold.isEmpty())
                Base::Console().warning(getDocument()->Label.getStrValue(),
                    "The copy '%s' is saved in the standard format, as its name says, and does "
                    "not hold %s.\n",
                    fn.toUtf8().constData(),
                    untold.join(QStringLiteral(", nor ")).toUtf8().constData());
        }
        catch (const Base::Exception& e) {
            // said in the Report view alone, a copy that is not there was
            // taken for one (register 933)
            e.ReportException();
            QMessageBox::critical(getMainWindow(), QObject::tr("Saving document failed"),
                QString::fromUtf8(e.what()));
            return false;
        }

        return true;
    }
    else {
        getMainWindow()->showMessage(QObject::tr("Saving aborted"), 2000);
        return false;
    }
}

unsigned int Document::getMemSize () const
{
    unsigned int size = 0;

    // size of the view providers in the document
    std::map<const App::DocumentObject*,ViewProviderDocumentObject*>::const_iterator it;
    for (it = d->_ViewProviderMap.begin(); it != d->_ViewProviderMap.end(); ++it)
        size += it->second->getMemSize();
    return size;
}

void Document::collectFiles(App::FileBlobManager &manager,
                            const std::vector<App::DocumentObject*> &objs) const
{
    // The object is passed alongside: a view provider's properties are named
    // after, and belong to the generation of, the object it presents.
    auto collect = [&manager](const App::PropertyContainer *container,
                              const App::DocumentObject *object) {
        if (!container) {
            return;
        }
        std::vector<App::Property*> props;
        container->getPropertyList(props);
        for (auto prop : props) {
            if (auto owner = dynamic_cast<App::BlobReferrerProperty*>(prop)) {
                manager.visit(*owner, object);
            }
        }
    };

    if (objs.empty()) {
        for (const auto &v : d->_ViewProviderMap) {
            if (auto unread = unreadViewFile(v.first)) {
                App::BlobReferrer referrer;
                referrer.id = v.first->getID();
                referrer.name = std::string(v.first->getNameInDocument()) + ".ViewObject";
                App::notePiece(*unread, manager, referrer);
            }
            else if (!v.first->isPreview()) {
                collect(v.second, v.first);
            }
        }
        // A view's own properties -- the embedded environment image lives
        // here. They are written into a string inside GuiDocument.xml and
        // replayed from memory, so they can never register an archive entry
        // themselves; this is the only place their content is picked up.
        for (auto view : d->baseViews) {
            collect(view, nullptr);
        }
    }
    else {
        // An export carries the selected objects only. Views belong to the
        // document, not to any object, so they stay behind.
        for (auto obj : objs) {
            auto it = d->_ViewProviderMap.find(obj);
            if (it != d->_ViewProviderMap.end()) {
                collect(it->second, obj);
            }
        }
    }
}

/**
 * Adds a separate XML file to the projects file that contains information about the view providers.
 */
void Document::Save (Base::Writer &writer) const
{
    // A save writes every view provider; whatever the load still has
    // parked must exist first, or the file would record defaults.
    const_cast<Document*>(this)->flushDeferredRestore();

    writer.addFile("GuiDocument.xml", this);

    d->thumb.setViewer(nullptr);
    for (auto v : d->baseViews) {
        if (auto view = Base::freecad_dynamic_cast<View3DInventor>(v)) {
            if (view->ThumbnailView.getValue()) {
                d->thumb.setViewer(view->getViewer());
                break;
            } else if (!d->thumb.getViewer()) {
                d->thumb.setViewer(view->getViewer());
            }
        }
    }
    d->thumb.Save(writer);
}

/**
 * Loads a separate XML file from the projects file with information about the view providers.
 */
void Document::Restore(Base::XMLReader &reader)
{
    reader.addFile("GuiDocument.xml",this);
    d->thumb.Restore(reader);

    // hide all elements to avoid to update the 3d view when loading data files
    // RestoreDocFile then restores the visibility status again
    std::map<const App::DocumentObject*,ViewProviderDocumentObject*>::iterator it;
    for (it = d->_ViewProviderMap.begin(); it != d->_ViewProviderMap.end(); ++it) {
        it->second->startRestoring();
        it->second->setStatus(Gui::isRestoring,true);
    }
}

void Document::readObject(Base::XMLReader &xmlReader) {
    std::string name = xmlReader.getAttribute("name");
    bool expanded = !d->_hasExpansion && !!xmlReader.getAttributeAsInteger("expanded","0");
    ViewProvider* pObj = getViewProviderByName(name.c_str());
    if (pObj) {
        // Whatever the shared default block moved off this build's own
        // defaults has to be put back before the object's own properties, so
        // that what the file states for this object still wins.
        applyDefaults(pObj);
        pObj->Restore(xmlReader);
    }
    if (pObj && expanded) {
        Gui::ViewProviderDocumentObject* vp = static_cast<Gui::ViewProviderDocumentObject*>(pObj);
        this->signalExpandObject(*vp, TreeItemMode::ExpandItem,0,0);
    }
}

// Deliberately still 1, and the defaults block of schema 5 (see
// App::Document::getWritableSchemaVersions) does not move it.
//
// RestoreDocFile below gates its whole body on `DocumentSchema == 1`, and so
// does every released build. Writing 2 would therefore not mean "an older
// FreeCAD reads what it can" -- it would mean an older FreeCAD reads *none*
// of this file: no view providers, no camera, no saved views. Left at 1, an
// older build walks past the block it does not recognise and still restores
// every property the file states per object, which is everything anyone
// actually changed. Verified by stripping the Defaults attribute from a
// written file and reading it back (harnesses/defaults_check.py).
//
// A future change that an old reader could genuinely mis-parse rather than
// skip is what should raise this.
static const int FC_GUI_SCHEMA_VER = 1;
static const char *FC_XML_GUI_POSTFIX = ".Gui.xml";
static const char *FC_ATTR_SPLIT_XML = "Split";
/** Whether this file lists the entry each view provider was written to.
 *
 * *** The reader must never re-derive a file name. A name is chosen by the
 * writer -- it has to be one the file system will take, which the name an
 * object carries need not be (Base::Tools::portableFileName) -- and a reader
 * that computes it again only works while both sides compute alike. Change
 * the rule, or the limit, and every file written before the change stops
 * loading. So the name is written down, and this says it was.
 */
static const char *FC_ATTR_SPLIT_FILES = "SplitFiles";
static const char *FC_ATTR_TREE_EXPANSION = "HasExpansion";

/// What a view provider's file says outside its properties, which a folder
/// save compares before it keeps the file (docs/TransactionLogJournal.md sec 38.14).
static std::string viewHead(const std::string& name, bool expanded, bool extensions)
{
    return name + (expanded ? "\n1" : "\n0") + (extensions ? "\n1" : "\n0");
}

static std::string viewHead(const App::DocumentObject* obj, const ViewProvider* vp)
{
    // With what its Python proxies save as, which is no property and is in
    // no row of the log (TransactionLog sec 38.21 F1): a view file is kept
    // only while that is the same. A head read from a file has none, so a
    // view provider with a proxy is written by the first save after an open.
    return viewHead(obj->getExportName(), obj->testStatus(App::Expand), vp->canSaveExtension())
        + App::PropertyPythonObject::stateOf(*vp);
}

namespace {

// The element names of the shared default block, and the attribute on
// <ViewProviderData> that says how many entries it has. A reader that finds
// no attribute never looks for the block, which is what lets a file written
// without it be read by the same code.
const char *FC_ELEM_DEFAULTS = "Defaults";
const char *FC_ELEM_DEFAULT = "Default";
const char *FC_ATTR_DEFAULTS = "Defaults";

/** Build a view provider of the given class outside any document.
 *
 * What a class treats as a default lives in its constructor and nowhere
 * else -- there is no metadata to ask -- so the only way to find out is to
 * build one and read its properties. Returns null for a class that cannot be
 * instantiated, and the caller then writes everything as before.
 */
std::unique_ptr<ViewProvider> makeDefaultViewProvider(const char *typeName)
{
    auto type = Base::Type::fromName(typeName);
    if (type.isBad() || !type.isDerivedFrom(ViewProvider::getClassTypeId()))
        return {};
    std::unique_ptr<ViewProvider> res;
    try {
        res.reset(static_cast<ViewProvider*>(type.createInstance()));
    }
    catch (Base::Exception &e) {
        e.ReportException();
    }
    catch (const std::exception &e) {
        FC_ERR("Failed to build a default " << typeName << ": " << e.what());
    }
    if (!res)
        FC_LOG("No default view provider for " << typeName);
    return res;
}

} // anonymous namespace

void Document::restoreDefaults(Base::XMLReader &xmlReader, int count, int schemaVersion)
{
    d->_restoreDefaults.clear();
    if (count <= 0)
        return;

    // The stand-ins belong to no document, and a detached view provider's
    // reaction to a property changing is no more written for the occasion
    // than a detached object's. Same guard as the App reader; nothing here
    // is a change to anything, only a record being read.
    App::Document::RestoringDefaultsGuard restoringGuard;

    xmlReader.readElement(FC_ELEM_DEFAULTS);
    for (int i=0; i<count; ++i) {
        int guard;
        xmlReader.readElement(FC_ELEM_DEFAULT, &guard);
        std::string type = xmlReader.getAttribute("type");
        // The type's current name, for the same reason the App reader
        // resolves it: the block is looked up by the live type name, and a
        // file written before a rename states the former one.
        if (Base::Type resolved = Base::Type::fromName(type.c_str()); !resolved.isBad())
            type = resolved.getName();
        auto proto = makeDefaultViewProvider(type.c_str());
        // ⚠️ Two stand-ins, not one stand-in and a pile of Property::Copy().
        // A detached copy has no container, so enumerations compare by a
        // list they no longer have and the diff answers "differs" for
        // properties that are identical. Two live stand-ins, both
        // serialized the way the writer serialized, is the comparison the
        // writer made -- the App reader learned this first, and there is
        // nothing view-provider-shaped about the lesson.
        auto fresh = proto ? makeDefaultViewProvider(type.c_str()) : nullptr;
        if (proto && fresh) {
            // Names before the restore, lookups after it: a block written
            // by a different build may create or replace properties on the
            // way in.
            std::vector<std::string> candidates;
            {
                std::vector<App::Property*> props;
                proto->getPropertyList(props);
                for (auto prop : props)
                    if (App::SharedDefaults::eligible(*proto, *prop))
                        candidates.emplace_back(prop->getName());
            }

            proto->App::PropertyContainer::Restore(xmlReader);

            // Byte-diff, exactly as the writer elided: both sides through
            // serializeForCompare, status compared mod Touched. See the App
            // reader for why the file's literal text is not one of the
            // sides.
            const unsigned long touchedMask = 1UL << App::Property::Touched;
            DocumentP::RestoreDefaults entry;
            std::string recorded, built;
            for (const auto &name : candidates) {
                auto prop = proto->getPropertyByName(name.c_str());
                auto other = fresh->getPropertyByName(name.c_str());
                if (!prop || !other || prop->getTypeId() != other->getTypeId())
                    continue;
                bool differs = (prop->getStatus() & ~touchedMask)
                        != (other->getStatus() & ~touchedMask);
                if (!differs) {
                    if (!App::SharedDefaults::serializeForCompare(schemaVersion,
                                xmlReader.FileVersion, *prop, recorded)
                            || !App::SharedDefaults::serializeForCompare(schemaVersion,
                                xmlReader.FileVersion, *other, built))
                        continue;
                    differs = (recorded != built);
                }
                if (differs)
                    entry.names.emplace_back(name);
            }
            if (!entry.names.empty())
                FC_LOG("Default view provider " << type << " differs in "
                        << entry.names.size() << " properties");
            // Kept even when nothing differs: a property in the block may
            // have registered an archive entry against this stand-in, and the
            // reader will come looking for its owner later.
            entry.proto = std::move(proto);
            d->_restoreDefaults[type] = std::move(entry);
        }
        xmlReader.readEndElement(FC_ELEM_DEFAULT, &guard);
    }
    xmlReader.readEndElement(FC_ELEM_DEFAULTS);
}

void Document::applyDefaults(ViewProvider *vp)
{
    if (d->_restoreDefaults.empty())
        return;
    auto it = d->_restoreDefaults.find(vp->getTypeId().getName());
    if (it == d->_restoreDefaults.end() || it->second.names.empty())
        return;
    for (const auto &name : it->second.names) {
        auto prop = vp->getPropertyByName(name.c_str());
        auto other = it->second.proto->getPropertyByName(name.c_str());
        if (!prop || !other || prop->getTypeId() != other->getTypeId())
            continue;
        // Status first and value second, the order Restore itself uses,
        // behind the same kind of per-property net: one recorded default
        // that will not paste must cost that property, not the view file.
        try {
            App::Property::StatusBits status(other->getStatus());
            status.reset(App::Property::User1);
            status.reset(App::Property::User2);
            status.reset(App::Property::User3);
            prop->setStatusValue(status.to_ulong());
            prop->Paste(*other);
        }
        catch (Base::Exception &e) {
            e.ReportException();
            FC_ERR("Failed to apply default " << vp->getFullName()
                    << '.' << name);
        }
        catch (const std::exception &e) {
            FC_ERR("Failed to apply default " << vp->getFullName()
                    << '.' << name << ": " << e.what());
        }
        catch (...) {
            FC_ERR("Failed to apply default " << vp->getFullName()
                    << '.' << name);
        }
    }
}

/**
 * Restores the properties of the view providers.
 */
void Document::keepUnreadViews(const Base::Reader &reader)
{
    d->_pcDocument->keepUnreadViews([this, &reader] {
        // Without the folder's name, which a folder's reader puts before it
        std::string entry = reader.getFileName();
        const auto slash = entry.find('/');
        if (!reader.getDirectory().empty() && slash != std::string::npos)
            entry.erase(0, slash + 1);
        return d->_pcDocument->readSourceAgain(entry);
    });
}

void Document::makeViewsNow()
{
    d->_deferVPs = false;
    Base::StateLocker guard(d->_deferApplying);
    for (auto obj : getDocument()->getObjects()) {
        if (!getViewProvider(obj))
            slotNewObject(*obj);
    }
    for (auto &v : d->_ViewProviderMap) {
        v.second->startRestoring();
        v.second->setStatus(Gui::isRestoring, true);
    }
}

void Document::readUnlistedViewFiles()
{
    const std::string folder = d->_pcDocument->getReadSource();
    if (folder.empty() || !Base::FileInfo(folder).isDir())
        return;
    // A folder that was saved without the window has none, and nothing is wrong with it
    bool lost = Base::FileInfo(folder + "/GuiDocument.xml").exists();
    bool first = true;
    for (auto obj : getDocument()->getObjects()) {
        // The name a save asks for it (SaveDocFile())
        const std::string name = Base::Writer::portableEntryName(
            (std::string(obj->getNameInDocument()) + FC_XML_GUI_POSTFIX).c_str());
        const Base::FileInfo own(folder + "/" + name);
        // Those of the list that were read before it broke off are read as ever
        // isFile() says yes to what is not there
        if (d->_viewFiles.count(name) || !own.exists() || !own.isFile())
            continue;
        if (first) {
            first = false;
            if (d->_deferVPs)
                makeViewsNow();
        }
        lost = true;
        d->_viewFiles[name] = obj->getNameInDocument();
        try {
            Base::FileReader reader(own, name);
            RestoreDocFile(reader);
        }
        catch (const Base::MemoryException &) {
            throw;
        }
        catch (const Base::Exception &e) {
            e.ReportException();
            docFileNotThere(Base::LostDocFile(name, Base::FileReader(own).storedEntry()));
        }
    }
    if (lost) {
        const std::string label = d->_pcDocument->Label.getStrValue();
        const std::string text = App::sentence(
            QT_TRANSLATE_NOOP("App", "The file with the camera and the layout of the views of '%1' "
                              "could not be read. They are as those of a new document; the "
                              "colours of the objects are read from their own files."),
            {label});
        Base::Console().translatedUserWarning(label, "%s\n", text.c_str());
    }
}

void Document::docFileNotThere(const Base::LostDocFile &file)
{
    if (file.name == "GuiDocument.xml") {
        readUnlistedViewFiles();
        return;
    }
    auto of = d->_viewFiles.find(file.name);
    auto obj = of != d->_viewFiles.end() ? d->_pcDocument->getObject(of->second.c_str()) : nullptr;
    if (!obj)
        return;
    auto kept = d->_pcDocument->keepFile(file, obj->getID(), true);
    // One that is not there leaves nothing to keep: its object is shown as a new one is
    if (kept.xml)
        d->_unreadViewFiles[obj->getID()] = std::move(kept);
}

const Base::LostDocFile *Document::unreadViewFile(const App::DocumentObject *obj) const
{
    auto it = obj ? d->_unreadViewFiles.find(obj->getID()) : d->_unreadViewFiles.end();
    if (it == d->_unreadViewFiles.end())
        return nullptr;
    auto vp = getViewProvider(obj);
    // Changed since, that is what is to be saved
    return vp && !it->second.partOf.empty()
            && it->second.partOf == App::inputsDigest(*vp, true) ? &it->second : nullptr;
}

void Document::markUnreadViews()
{
    for (auto &each : d->_unreadViewFiles) {
        if (auto vp = getViewProvider(d->_pcDocument->getObjectByID(each.first)))
            each.second.partOf = App::inputsDigest(*vp, true);
    }
    std::map<ViewProvider*, std::vector<App::Property*>> parts;
    for (auto &each : d->_pcDocument->takeUnreadViews()) {
        auto obj = d->_pcDocument->getObjectByID(each.id);
        auto vp = obj ? getViewProvider(obj) : nullptr;
        auto prop = vp ? vp->getPropertyByName(each.property.c_str()) : nullptr;
        if (!prop)
            continue;
        if (Base::Type::fromName(each.piece.xmlType.c_str()) == prop->getTypeId())
            each.piece.xmlType.clear();
        if (each.piece.part) {
            prop->keepPart(std::move(each.piece));
            parts[vp].push_back(prop);
            continue;
        }
        prop->keepUnread(std::move(each.piece));
        // It may have asked for a file before it failed, to be read in later
        d->_pcDocument->cancelDeferredFile(prop);
    }
    for (const auto &each : parts) {
        const std::string others = App::inputsDigest(*each.first);
        for (auto prop : each.second)
            prop->notePartOf(others);
    }
}

void Document::RestoreDocFile(Base::Reader &reader)
{
    // What the user is without, where this cannot be read: its reader names the
    // file alone (register 1342)
    struct SayLost
    {
        const bool whole;
        const std::string name;
        const int before = std::uncaught_exceptions();
        ~SayLost()
        {
            if (std::uncaught_exceptions() <= before)
                return;
            if (whole)
                FC_ERR("The colours and the view settings of document '" << name
                        << "' could not be read. Its objects are shown as new ones are");
            else
                FC_ERR("The colours and the view settings of an object of document '" << name
                        << "' could not be read. It is shown as a new one is");
        }
    } sayLost{!boost::ends_with(reader.getFileName(), FC_XML_GUI_POSTFIX),
              d->_pcDocument->Label.getStrValue()};

    Base::XMLReader xmlReader(reader);
    xmlReader.readElement("Document");
    xmlReader.DocumentSchema = xmlReader.getAttributeAsInteger("SchemaVersion","");
    if(!xmlReader.DocumentSchema)
        xmlReader.DocumentSchema = reader.getDocumentSchema();
    xmlReader.FileVersion = xmlReader.getAttributeAsInteger("FileVersion","");
    if(!xmlReader.FileVersion)
        xmlReader.FileVersion = reader.getFileVersion();
    // This file states no program version of its own, and every property that
    // has to know which release wrote the document lives HERE -- the colours
    // and materials are view provider properties (Base::alphaIsOpacity). Left
    // unset the string is empty, which classifies as "newer than anything
    // named" and would convert colours in files that need no conversion.
    if (auto parent = reader.getParent())
        xmlReader.ProgramVersion = parent->ProgramVersion;
    else if (d->_pcDocument)
        xmlReader.ProgramVersion = d->_pcDocument->getProgramVersion();

    if(boost::ends_with(reader.getFileName(),FC_XML_GUI_POSTFIX)) {
        xmlReader.readElement("ViewProvider");
        // What an open of a folder read, for its first save (sec 38.14): the
        // entry, without the folder's name a folder's reader puts before it.
        const std::string name = xmlReader.getAttribute("name");
        const std::string head = viewHead(name,
                xmlReader.getAttributeAsInteger("expanded", "0") != 0,
                std::strcmp(xmlReader.getAttribute("Extensions", ""), "True") == 0);
        readObject(xmlReader);
        auto vp = Base::freecad_dynamic_cast<ViewProviderDocumentObject>(
                getViewProviderByName(name.c_str()));
        if (vp && vp->getObject() && d->_pcDocument) {
            std::string entry = reader.getFileName();
            const auto slash = entry.find('/');
            if (!reader.getDirectory().empty() && slash != std::string::npos)
                entry.erase(0, slash + 1);
            d->_pcDocument->viewFileRead(vp->getObject(), entry, head);
        }
        keepUnreadViews(reader);
        return;
    }

    bool split = !!xmlReader.getAttributeAsInteger(FC_ATTR_SPLIT_XML,"0");
    bool splitFiles = !!xmlReader.getAttributeAsInteger(FC_ATTR_SPLIT_FILES,"0");

    d->_hasExpansion = !!xmlReader.getAttributeAsInteger(FC_ATTR_TREE_EXPANSION,"0");
    if(d->_hasExpansion)
        TreeWidget::restoreDocumentItem(this, xmlReader);

    // At this stage all the document objects and their associated view providers exist.
    // Now we must restore the properties of the view providers only.
    //
    // SchemeVersion "1"
    if (xmlReader.DocumentSchema == 1) {

        if (split && d->_deferVPs) {
            // Split view provider files are separate archive entries read
            // through the same forward walk as everything else; nothing
            // about them can be parked. Build every view provider now --
            // the document is still restoring, so this is the eager path
            // arriving one pass later -- and put them in the state the
            // eager Restore() put them in before the files are read.
            makeViewsNow();
        }

        if(!split) {
            // read the viewproviders itself
            xmlReader.readElement("ViewProviderData");
            int Cnt = xmlReader.getAttributeAsInteger("Count");
            FC_TIME_INIT(t);
            auto stats = App::PropertyContainer::restoreStats;
            // The App document's schema, not this file's own SchemaVersion:
            // the blocks were recorded by the writer that produced the whole
            // archive, and the comparison has to serialize at its settings.
            restoreDefaults(xmlReader,
                    xmlReader.getAttributeAsInteger(FC_ATTR_DEFAULTS,"0"),
                    reader.getDocumentSchema());
            if (d->_deferVPs) {
                d->_deferBuf = "<ViewProviderData>";
                d->_deferFileVersion = xmlReader.FileVersion;
                d->_deferDocSchema = xmlReader.DocumentSchema;
                d->_deferProgramVersion = xmlReader.ProgramVersion;
            }
            for (int i=0; i<Cnt; i++) {
                int guard;
                xmlReader.readElement("ViewProvider",&guard);
                if (d->_deferVPs) {
                    // Park the element, verbatim, for the post-open drain
                    // -- unless it references content that only the load
                    // holds open. An archive entry (` file="`) is consumed by
                    // the forward walk, in registration order, before any
                    // drain runs. A blob reference (` hash="`, schema 5) is
                    // served out of FileBlobManager's restore hold, which is
                    // dropped as soon as the finish-restore signal returns
                    // (App::Document::afterRestore). Either way the drain is
                    // too late and the property would come back empty, so
                    // such a view provider restores now, exactly as the eager
                    // path would have. The marker is exact for attributes: a
                    // quote inside a value is re-escaped by the capture, so a
                    // literal ` file="` can only be markup.
                    std::string &captured = d->_deferScratch;
                    captured.clear();
                    xmlReader.captureElement(captured);
                    if (captured.find(" file=\"") != std::string::npos
                            || captured.find(" hash=\"") != std::string::npos) {
                        restoreCapturedViewProvider(captured, xmlReader);
                    } else {
                        d->_deferBuf += captured;
                        ++d->_deferCount;
                    }
                }
                else
                    readObject(xmlReader);
                xmlReader.readEndElement("ViewProvider",&guard);
            }
            if (d->_deferVPs) {
                d->_deferBuf += "</ViewProviderData>";
                d->_deferRecordsRead = true;
            }
            // This one archive entry is the single biggest thing a large
            // document load parses -- larger than the document itself -- and
            // the view providers in it are almost all default. Report what
            // the properties cost against what reading them cost, because a
            // fix on the writing side and a fix in the reader are different
            // work.
            stats = App::PropertyContainer::restoreStats - stats;
            FC_LOG("restore " << getDocument()->getName() << " gui xml: " << Cnt
                    << " view providers, " << stats.count << " properties ("
                    << stats.unmatched << " unmatched), property "
                    << stats.total.count() << "s (value " << stats.value.count()
                    << "s), total " << Base::GetDuration(t).count() << 's');
            xmlReader.readEndElement("ViewProviderData");
        } else if (splitFiles) {
            // The entries as the writer recorded them. Read, never re-derived:
            // the writer is free to change how it makes a name into one the
            // file system will take, and a file written before it changed has
            // to go on loading.
            xmlReader.readElement("ViewProviderFiles");
            const int count = xmlReader.getAttributeAsInteger("Count");
            for (int i = 0; i < count; ++i) {
                xmlReader.readElement("File");
                const std::string file = xmlReader.getAttribute("name");
                d->_viewFiles[file] = xmlReader.getAttribute("obj", "");
                xmlReader.addFile(file.c_str(), this);
            }
            xmlReader.readEndElement("ViewProviderFiles");
        } else {
            // Written before the entries were recorded, when the name was the
            // object's name and the postfix -- which is what those files hold,
            // whatever the writer does now.
            for(const auto &v : d->_ViewProviderMap)
                xmlReader.addFile(std::string(v.first->getNameInDocument())+FC_XML_GUI_POSTFIX,this);
        }

        // read camera settings
        xmlReader.readElement("Camera");

        int cameraExtra = xmlReader.getAttributeAsInteger("extra", "0");
        int cameraBinding = xmlReader.getAttributeAsInteger("binding", "0");
        int cameraId = xmlReader.getAttributeAsInteger("id", "0");
        int view3dCount = xmlReader.getAttributeAsInteger("view3d", "0");
        int viewAreaCount = xmlReader.getAttributeAsInteger("viewareas", "0");
        d->_objectViewRecords = xmlReader.hasAttribute("viewareas");
        // Absent from every file written before 2026-10-07, and passed
        // over by every reader from before it: they take their counts
        // from the attributes they know and skip to the end
        int viewStateCount = xmlReader.getAttributeAsInteger("viewstates", "0");

        cameraSettings.clear();
        if(xmlReader.hasAttribute("settings"))
            saveCameraSettings(xmlReader.getAttribute("settings"));
        else
            saveCameraSettings(xmlReader.readCharacters().c_str());

        d->_savedViews.clear();
        d->_savedViews.emplace_back(cameraId, cameraBinding, std::string(cameraSettings));

        if(cameraExtra) {
            for(int i=0; i<cameraExtra; ++i) {
                xmlReader.readElement("CameraExtra");
                int id = xmlReader.getAttributeAsInteger("id");
                int binding = xmlReader.getAttributeAsInteger("binding", "0");
                std::string settings;
                saveCameraSettings(xmlReader.readCharacters().c_str(),&settings);
                d->_savedViews.emplace_back(id, binding, std::move(settings));
            }
        }

        d->_view3DContents.clear();
        d->_view3DNames.clear();
        for (int i=0; i<view3dCount; ++i) {
            xmlReader.readElement("View3D");
            int id = xmlReader.getAttributeAsInteger("id");
            // Read before the characters are drained, and absent from files
            // written before views had a name -- those views keep the one
            // they were handed when they were created.
            d->_view3DNames[id] = xmlReader.getAttribute("name", "");
            d->_view3DContents[id] = xmlReader.readCharacters();
        }

        d->_viewAreaLayouts.clear();
        for (int i=0; i<viewAreaCount; ++i) {
            xmlReader.readElement("ViewArea");
            d->_viewAreaLayouts.emplace_back(
                    xmlReader.getAttribute("layout", ""),
                    xmlReader.getAttribute("maximized", ""));
        }

        d->_viewTaskStates.clear();
        for (int i=0; i<viewStateCount; ++i) {
            xmlReader.readElement("ViewTaskState");
            std::string token = xmlReader.getAttribute("view", "");
            ViewTaskState state;
            state.place = xmlReader.getAttribute("place", "");
            state.mode = xmlReader.getAttribute("mode", "");
            state.side = xmlReader.getAttribute("side", "");
            state.size = xmlReader.getAttributeAsInteger("size", "0");
            if (!token.empty())
                d->_viewTaskStates[token] = std::move(state);
        }
    }

    xmlReader.readEndElement("Document");

    // In the file GuiDocument.xml new data files might be added
    if (!xmlReader.getFilenames().empty())
        xmlReader.readFiles();

    // The default stand-ins have served their purpose and nothing points at
    // them any more -- including the reader, which has just drained whatever
    // they registered. Unless the view providers were parked: the drain
    // still needs applyDefaults(), and clears this when it is done.
    if (!d->_deferVPs)
        d->_restoreDefaults.clear();

    // Of the parked records none was read yet: the drain does the same with them
    keepUnreadViews(reader);

    // reset modified flag
    setModified(false);
}

void Document::slotStartRestoreDocument(const App::Document& doc)
{
    if (d->_pcDocument != &doc)
        return;
    // disable this signal while loading a document
    d->connectActObjectBlocker.block();
    d->_restoreVpTime = d->_restoreSceneTime = FC_DURATION(0);
    d->_restoreVpCount = 0;
    d->_newObjInstTime = d->_newObjAttachTime = d->_newObjUpdateTime
        = d->_newObjViewTime = d->_newObjAnnounceTime = FC_DURATION(0);

    // Whether this load parks its view providers for the post-open drain.
    // A leftover drain from a previous restore into this document (a
    // partial-document reload) is dropped: the new file speaks for every
    // object now.
    d->_deferVPs = Gui::RenderParams::getProgressiveLoad();
    // A new load: the timers an earlier one armed stand down, and this one
    // arms its own (scheduleDeferredRestore)
    static unsigned loads = 0;
    d->_deferLoad = ++loads;
    d->_deferScheduled = false;
    d->_objectViewRecords = false;
    d->_viewFiles.clear();
    d->_unreadViewFiles.clear();
    d->_deferRecordsRead = false;
    d->_deferLateChanges.clear();
    d->_deferBuf.clear();
    d->_deferCount = 0;
    d->_deferReader.reset();
    d->_deferStream.reset();
    d->_deferCreated = false;
    d->_deferSwept = false;
    d->_deferCapturedApplied = false;
    d->_deferCaptured.clear();
    d->_deferCapturedPos = 0;
    // Not snapshotted here: the objects this load owes work to do not all
    // exist yet. The first slice takes it, once the load has let go.
    d->_deferCreate.clear();
    d->_deferSweep.clear();
    d->_deferFinish.clear();
    d->_deferSlices = d->_deferBuilt = 0;
    d->_deferSpent = d->_deferLongest = FC_DURATION(0);
    d->_deferPace.idle();
    d->_deferReadTime = d->_deferFinishTime = FC_DURATION(0);
    d->_deferSweepTime = d->_deferModeTime = FC_DURATION(0);
    ViewProvider::VisualBuildTime = ViewProvider::VisualMeshTime = FC_DURATION(0);
    ViewProvider::VisualBuildCount = 0;
    RenderTiming::loadPumps() = RenderTiming::LoadPumpStats();

    // The open is about to claim the application's input filter, and it
    // pumps events while it holds it -- so the regime that lets the pointer
    // through has to be in place before the first of them, not after. Named
    // explicitly because App has not set the Restoring bit yet.
    Application::Instance->refreshLiveLoad(&doc);
}

void Document::slotFinishRestoreObject(const App::DocumentObject &obj) {
    auto vpd = Base::freecad_dynamic_cast<ViewProviderDocumentObject>(getViewProvider(&obj));
    if (vpd && d->_deferVPs) {
        // A view provider a progressive load restored at once
        // (restoreCapturedViewProvider: its record names an archive entry
        // or a blob) is finished by the drain's phase four with all the
        // others. Finished here, before the view providers it links to
        // exist, a Link to an image plane linked nothing and drew nothing
        // -- and, no longer restoring, phase four passed it over.
        return;
    }
    if(vpd) {
        FC_TIME_INIT(t);
        vpd->setStatus(Gui::isRestoring,false);
        vpd->finishRestoring();
        FC_DURATION_PLUS(d->_restoreVpTime, t);
        if(!vpd->canAddToSceneGraph())
            toggleInSceneGraph(vpd);
        else if (vpd->Visibility.getValue())
            vpd->setModeSwitch();
        FC_DURATION_PLUS(d->_restoreSceneTime, t);
        ++d->_restoreVpCount;
    }
}

void Document::slotFinishRestoreDocument(const App::Document& doc)
{
    if (d->_pcDocument != &doc)
        return;

    FC_TIME_INIT(t);
    // With the view providers parked there is nothing to refresh yet; the
    // drain runs this same refresh once, after the last of them exists.
    if (!d->_deferVPs) {
        markUnreadViews();
        slotFinishImportObjects(doc.getObjects());
        // No drain to carry the serve phase (shape parking and the view
        // provider drain are separate preferences, and either can be off
        // while the other is on), so start one for the entries alone.
        if (doc.hasDeferredFiles())
            scheduleDeferredRestore();
    }
    // The two Gui costs a load carries inside App's 'after' stage: the
    // per-object finishRestoring() calls that ran as the objects were
    // signalled, and this showable/children refresh over the whole document.
    FC_LOG("restore " << doc.getName() << " gui: " << d->_restoreVpCount
            << " view providers " << d->_restoreVpTime.count()
            << "s (visual build " << ViewProvider::VisualBuildCount << '/'
            << ViewProvider::VisualBuildTime.count() << "s, of which mesh "
            << ViewProvider::VisualMeshTime.count() << "s)"
            << ", scene " << d->_restoreSceneTime.count()
            << "s, refresh " << Base::GetDuration(t).count() << 's');
    // The share of App's create pass that slotNewObject is; reads against
    // the [addObject Ns] split on the App restore line.
    FC_LOG("restore " << doc.getName() << " gui new objects: instantiate "
            << d->_newObjInstTime.count() << "s, attach "
            << d->_newObjAttachTime.count() << "s, update "
            << d->_newObjUpdateTime.count() << "s, views "
            << d->_newObjViewTime.count() << "s, announce "
            << d->_newObjAnnounceTime.count() << 's');
    // What staying live cost this restore: the progress pumps (App's
    // [sequencer Ns] is the create pass's share of them), and of that the
    // frames the pumps let the views draw.
    const auto &pumps = RenderTiming::loadPumps();
    FC_LOG("restore " << doc.getName() << " gui live: " << pumps.pumps
            << " event pumps " << pumps.pumpSec << "s, " << pumps.frames
            << " frames drawn " << pumps.frameSec << 's');

    d->connectActObjectBlocker.unblock();
    App::DocumentObject* act = doc.getActiveObject();
    if (act) {
        ViewProvider* viewProvider = getViewProvider(act);
        if (viewProvider && viewProvider->isDerivedFrom(ViewProviderDocumentObject::getClassTypeId())) {
            signalActivatedObject(*(static_cast<ViewProviderDocumentObject*>(viewProvider)));
        }
    }

    auto views = getMDIViewsOfType(View3DInventor::getClassTypeId());
    if(views.size()) {
        // With saved split view layouts the extra views are created
        // bare; applyViewAreaLayouts below places them into cells.
        bool useLayouts = !d->_viewAreaLayouts.empty()
            && ViewParams::getUseViewArea();
        while(views.size() < d->_savedViews.size()) {
            // Restore never consults the placement policy (docs/
            // ViewPlacement.md sec 3.3): without saved layouts the
            // extra views open as their own tabs, as they were saved.
            auto view3D = createView3D();
            if (view3D && !useLayouts)
                ViewPlacement::placeTab(view3D, this);
            views.push_back(view3D);
        }

        size_t i=0;
        // The LEGACY on-top store (docs/CoinRetirement.md 5.12): "<view
        // id>:<name>.<subname>" strings on the APP document. Split back
        // into per-view path lists here, applied to each view below,
        // and the property is dropped so the next save writes only the
        // views' own OnTopObjects.
        std::map<int, std::vector<std::string>> onTopObjs;
        if (auto prop = d->getOnTopProperty(getDocument())) {
            for (const auto &entry : prop->getValues()) {
                const auto colon = entry.find(':');
                if (colon == std::string::npos)
                    continue;
                try {
                    const int id = std::stoi(entry.substr(0, colon));
                    onTopObjs[id].push_back(entry.substr(colon + 1));
                } catch (const std::exception &) {
                    continue;
                }
            }
            getDocument()->removeDynamicProperty("OnTopObjects");
        }

        // Names first, before anything is restored into a view. A view
        // created for this load was handed an auto name out of the same
        // "View<n>" pool, so a name coming back from the file can be held
        // by the wrong view; it is taken from whoever has it, and every
        // view left nameless is given a free one at the end.
        size_t named = 0;
        for (auto v : views) {
            if (named == d->_savedViews.size())
                break;
            auto &info = d->_savedViews[named++];
            auto it = d->_view3DNames.find(info.id);
            if (it == d->_view3DNames.end() || it->second.empty())
                continue;
            for (auto other : getViews()) {
                if (other != v && other->getPersistentName() == it->second)
                    other->setPersistentName(std::string());
            }
            v->setPersistentName(it->second);
        }
        for (auto v : getViews()) {
            if (v->getPersistentName().empty())
                v->setPersistentName(uniqueViewName(v));
        }

        std::map<int,View3DInventor*> viewMap;
        for(auto v : views) {
            if(i == d->_savedViews.size())
                break;
            auto &info = d->_savedViews[i++];
            auto view = static_cast<View3DInventor*>(v);
            const char *ppReturn = 0;
            view->onMsg(info.settings.c_str(), &ppReturn);
            viewMap[info.id] = view;
            auto iter = d->_view3DContents.find(info.id);
            if (iter != d->_view3DContents.end()) {
                try {
                    std::istringstream in(iter->second);
                    Base::XMLReader reader("<memory>", in);
                    view->Restore(reader);
                } catch (Base::Exception &e) {
                    e.ReportException();
                }
            }
            // The legacy store fills in only where the view's own
            // property carried nothing: a file written before the move
            // has no OnTopObjects on the view at all, and one written
            // after has the authoritative copy. Applied after Restore
            // for that reason -- before it, the view's own (possibly
            // empty) value would overwrite what was just migrated.
            auto it = onTopObjs.find(info.id);
            if (it != onTopObjs.end() && view->OnTopObjects.getSize() == 0)
                view->OnTopObjects.setValues(std::move(it->second));
        }
        i=0;
        for(auto v : views) {
            if(i == d->_savedViews.size())
                break;
            auto &info = d->_savedViews[i++];
            auto view = static_cast<View3DInventor*>(v);
            auto it = viewMap.find(info.binding);
            if(it != viewMap.end())
                view->bindCamera(it->second->getCamera());
        }

        if (useLayouts && !d->_deferVPs) {
            // With parked view providers the object views (TechDraw
            // pages) cannot materialize yet; finishDeferredRestore
            // applies the layouts after the drain.
            applyViewAreaLayouts(views);
            d->_viewAreaLayouts.clear();
            openHeldObjectViews();
        }
        else if (!useLayouts && !d->_deferVPs) {
            openRecordedObjectViews();
            openHeldObjectViews();
        }
    }
    else if (!d->_deferVPs)
        openRecordedObjectViews();

    // reset modified flag; with the view providers parked
    // finishDeferredRestore() sets what the load has left
    setModified(!d->_deferVPs && doc.testStatus(App::Document::LinkStampChanged));

    // The load is out of the way; hand the parked view providers to the
    // event loop. Also with nothing parked: the drain's finish pass is
    // what defaults the objects the file carried no record for.
    // View/TestDrainHoldMS, a test's: the drain starts that much later, so
    // that the document stays loading -- Refresh grey -- for that long on
    // any box (tests/gui/revert-asks-migration.py). Not above 0, none; at
    // most 30 s
    if (d->_deferVPs) {
        const long hold = ViewParams::getTestDrainHoldMS();
        scheduleDeferredRestore(hold > 0 ? static_cast<int>(std::min(hold, 30000L)) : 0);
    }

    // With nothing parked this is where the load ends, so the claim on the
    // input has to be given back here or it is never given back at all.
    // With view providers parked it is not the end, and refreshLiveLoad()
    // reads that off the drain rather than being told.
    Application::Instance->refreshLiveLoad();
}

bool Document::hasObjectViewRecords() const
{
    return d->_objectViewRecords;
}

bool Document::holdObjectView(const ViewProviderDocumentObject* vp)
{
    auto obj = vp ? vp->getObject() : nullptr;
    if (d->_viewAreaLayouts.empty() || !obj || !obj->getNameInDocument())
        return false;
    const std::string name = obj->getNameInDocument();
    auto& held = d->_heldObjectViews;
    if (std::find(held.begin(), held.end(), name) == held.end())
        held.push_back(name);
    return true;
}

void Document::openHeldObjectViews()
{
    const auto held = std::exchange(d->_heldObjectViews, {});
    for (const auto& name : held) {
        auto obj = getDocument()->getObject(name.c_str());
        auto vp = freecad_cast<ViewProviderDocumentObject*>(obj ? getViewProvider(obj) : nullptr);
        if (vp && vp->Visibility.getValue() && !vp->getMDIView())
            vp->show();
    }
}

void Document::openRecordedObjectViews()
{
    // Only the O:<object> leaves matter here: the 3D views are restored
    // from their own records, and without split views there are no cells to
    // put anything in. An object name is letters, digits and underscores,
    // and the layout's own syntax uses none of them after the colon.
    std::vector<std::string> names;
    for (const auto &entry : d->_viewAreaLayouts) {
        const std::string &layout = entry.first;
        for (size_t pos = layout.find("O:"); pos != std::string::npos;
                pos = layout.find("O:", pos)) {
            // A leaf starts the layout or follows its syntax, never a
            // view's name (N:<name> may hold "O:" itself)
            const char before = pos ? layout[pos - 1] : '{';
            pos += 2;
            if (isalnum(static_cast<unsigned char>(before)) || before == '_'
                    || before == ':' || before == ' ')
                continue;
            size_t end = pos;
            while (end < layout.size()
                    && (isalnum(static_cast<unsigned char>(layout[end]))
                        || layout[end] == '_'))
                ++end;
            if (end > pos)
                names.push_back(layout.substr(pos, end - pos));
            pos = end;
        }
    }
    d->_viewAreaLayouts.clear();
    for (const auto &name : names) {
        auto obj = getDocument()->getObject(name.c_str());
        if (!obj)
            continue;
        if (auto vp = dynamic_cast<ViewProviderDocumentObject*>(getViewProvider(obj)))
            vp->getOrCreateMDIView();
    }
}

void Document::applyViewAreaLayouts(const std::list<MDIView*> &views)
{
    std::vector<MDIView*> ordered(views.begin(), views.end());
    std::set<MDIView*> used;
    std::set<ViewArea*> donors;

    // A 3D-view leaf: by persistent name (N:<name>) as saved now, or by
    // save order (L<i>) as files saved before views had names carry.
    auto resolve3D = [&ordered](const std::string &token) -> MDIView* {
        if (token.compare(0, 2, "N:") == 0) {
            for (auto v : ordered) {
                if (v->getPersistentName() == token.substr(2))
                    return v;
            }
        }
        else if (token.size() > 1 && token[0] == 'L') {
            size_t idx = strtoul(token.c_str() + 1, nullptr, 10);
            if (idx < ordered.size())
                return ordered[idx];
        }
        return nullptr;
    };

    for (const auto &entry : d->_viewAreaLayouts) {
        const std::string &layout = entry.first;
        // A single-leaf layout whose view is already hosted alone in a
        // container (the default hosting) needs no rebuild.
        if (layout.find('{') == std::string::npos) {
            MDIView *lone = resolve3D(layout);
            if (lone && !used.count(lone)) {
                if (auto host = ViewArea::areaOf(lone)) {
                    if (host->cellCount() == 1) {
                        used.insert(lone);
                        continue;
                    }
                }
            }
        }
        auto area = new ViewArea(this, getMainWindow());

        bool ok = area->applyLayout(layout,
                [&](const std::string &token) -> MDIView* {
            MDIView *view = resolve3D(token);
            if (!view && token.compare(0, 2, "O:") == 0) {
                auto obj = getDocument()->getObject(token.c_str() + 2);
                if (obj) {
                    // The view is wanted, to be hosted: made if there is none
                    if (auto vp = dynamic_cast<ViewProviderDocumentObject*>(
                                getViewProvider(obj))) {
                        view = vp->getOrCreateMDIView();
                    }
                }
            }
            if (!view || used.count(view))
                return nullptr;
            if (auto donor = ViewArea::areaOf(view))
                donors.insert(donor);
            used.insert(view);
            return view;
        });
        if (!ok) {
            area->deleteSelf();
            continue;
        }
        if (MDIView *front = area->activeSubView()) {
            if (front != area)
                area->setWindowIcon(front->windowIcon());
        }
        // Named by what it holds, as a tab made by hand is: its 3D view, or
        // the first view there is. By the document's name alone a page's tab
        // looked like the document opened twice (register 1202)
        MDIView *named = nullptr;
        for (auto cell : area->cells()) {
            MDIView *child = cell->childView();
            if (child && (!named || (qobject_cast<View3DInventor*>(child)
                                     && !qobject_cast<View3DInventor*>(named))))
                named = child;
        }
        if (named)
            area->setWindowTitle(named->windowTitle());
        getMainWindow()->addWindow(area);

        // A maximize saved with the layout comes back maximized; the
        // resolver here is read-only (the leaf already resolved and is
        // hosted in a cell of this very container). Deferred to the
        // event loop: toggleMaximizeCell records the pre-maximize
        // splitter state to restore later, and recording it before the
        // fresh container has laid out captures degenerate sizes --
        // un-maximizing then lost the saved proportions to a 50/50.
        if (!entry.second.empty()) {
            MDIView *view = resolve3D(entry.second);
            if (!view && entry.second.compare(0, 2, "O:") == 0) {
                if (auto obj = getDocument()->getObject(
                            entry.second.c_str() + 2)) {
                    if (auto vp = getViewProvider(obj))
                        view = vp->getMDIView();
                }
            }
            if (view) {
                if (auto cell = area->cellOf(view))
                    area->setPendingMaximize(cell);
            }
        }
    }

    // A donor container whose only view moved into a rebuilt layout is
    // an empty shell now.
    for (auto donor : donors) {
        bool any = false;
        for (auto cell : donor->cells()) {
            if (cell->childView()) {
                any = true;
                break;
            }
        }
        if (!any)
            donor->deleteSelf();
    }

    // Bare-created views no layout referenced still need a home.
    for (auto view : ordered) {
        if (!used.count(view) && !view->parentWidget())
            getMainWindow()->addWindow(view);
    }
}

void Document::slotShowHidden(const App::Document& doc)
{
    if (d->_pcDocument != &doc)
        return;

    Application::Instance->signalShowHidden(*this);
}

bool Document::isRestoringViewProviders() const
{
    return d->_deferVPs;
}

namespace {
/// A captured view provider record without its Python proxies -- the
/// <Property type="App::PropertyPythonObject"> elements, each self-contained
/// (one <Python/> inside) -- and its <Properties Count> lowered to match,
/// for the replay in the drain's phase three. That replay reads the whole
/// record again, and a proxy read again is a new instance: loads() ran a
/// second time, and every property read after it called onChanged() and
/// updateData() on that instance, which no attach() had ever seen (CAM's Job
/// and operations, Draft's working plane proxy: tracebacks on every open
/// with ProgressiveLoad on). The attached proxy already holds what the
/// record says; nothing in it is to be read twice.
std::string withoutPythonProxies(const std::string &xml)
{
    static const std::string open = "<Property ";
    static const std::string close = "</Property>";
    static const std::string python = "type=\"App::PropertyPythonObject\"";
    std::string out;
    out.reserve(xml.size());
    std::size_t pos = 0;
    int removed = 0;
    for (;;) {
        const auto start = xml.find(open, pos);
        const auto tagEnd = start == std::string::npos ? start : xml.find('>', start);
        if (tagEnd == std::string::npos)
            break;
        if (xml.substr(start, tagEnd - start).find(python) == std::string::npos) {
            out.append(xml, pos, tagEnd + 1 - pos);
            pos = tagEnd + 1;
            continue;
        }
        const auto end = xml.find(close, tagEnd);
        if (end == std::string::npos)
            break;
        out.append(xml, pos, start - pos);
        pos = end + close.size();
        if (pos < xml.size() && xml[pos] == '\n')
            ++pos;
        ++removed;
    }
    out.append(xml, pos, std::string::npos);
    if (!removed)
        return xml;
    static const std::string count = "<Properties Count=\"";
    const auto at = out.find(count);
    if (at == std::string::npos)
        return xml;
    const auto begin = at + count.size();
    const auto quote = out.find('"', begin);
    if (quote == std::string::npos)
        return xml;
    const int saved = std::atoi(out.substr(begin, quote - begin).c_str());
    out.replace(begin, quote - begin, std::to_string(saved - removed));
    return out;
}
}  // namespace

void Document::restoreCapturedViewProvider(const std::string &xml,
        Base::XMLReader &archiveReader)
{
    // Inside the load, so App::Document::Restoring is already giving the
    // attach its restore semantics; only the new-object skip has to know
    // this creation is deliberate.
    Base::StateLocker applying(d->_deferApplying);
    std::istringstream str(xml);
    Base::XMLReader reader("GuiDocument.xml", str);
    reader.FileVersion = archiveReader.FileVersion;
    reader.DocumentSchema = archiveReader.DocumentSchema;
    reader.ProgramVersion = archiveReader.ProgramVersion;
    reader.readElement("ViewProvider");
    auto obj = d->_pcDocument->getObject(reader.getAttribute("name",""));
    if (obj && !getViewProvider(obj))
        slotNewObject(*obj);
    if (auto vpd = obj ? Base::freecad_dynamic_cast<ViewProviderDocumentObject>(
                getViewProvider(obj)) : nullptr) {
        // finishRestoring() arrives with the drain's phase four, like the
        // parked ones (slotFinishRestoreObject leaves it alone): what it
        // links to has no view provider yet.
        vpd->startRestoring();
        vpd->setStatus(Gui::isRestoring, true);
    }
    readObject(reader);
    // Its record came before the drain's sweep of updates, where the eager
    // order has every record after them -- and a handler acting on an
    // update (a boolean hiding its inputs, mapping its colours) would win
    // over it. Kept, to be replayed in phase three (_deferCaptured).
    if (obj && d->_deferVPs) {
        DocumentP::CapturedRecord rec;
        rec.object = obj->getNameInDocument();
        // Not the Python proxies: see withoutPythonProxies()
        rec.xml = withoutPythonProxies(xml);
        for (const auto &e : reader.getFileList()) {
            auto prop = dynamic_cast<App::Property*>(e.Object);
            if (prop && prop->getName())
                rec.fileProps.emplace_back(prop->getName(), nullptr);
        }
        d->_deferCaptured.push_back(std::move(rec));
    }
    // The files the restore just asked for belong to the archive walk.
    for (const auto &e : reader.getFileList())
        archiveReader.addFile(e.FileName, e.Object);
}

void Document::scheduleDeferredRestore(int delayMs)
{
    if (d->_deferScheduled)
        return;
    d->_deferScheduled = true;
    // Resolved by name when the timer fires: the document may be gone by
    // then, and a name that no longer answers means nothing to do.
    std::string name = d->_pcDocument->getName();
    const unsigned load = d->_deferLoad;
    // coarse, for it asks again and again while a box is up (register 1230)
    QTimer::singleShot(delayMs, Qt::CoarseTimer, QCoreApplication::instance(), [name, load]() {
        auto doc = Application::Instance->getDocument(name.c_str());
        // Gone, or loaded again since: an earlier load's timer, its drain
        // over or dropped. Starting the drain of the load parked now would
        // cut that load's own delay short (View/TestDrainHoldMS)
        if (!doc || doc->d->_deferLoad != load)
            return;
        // A modal box up -- the migration prompt shown from the open's end:
        // the load waits for its answer (entry 242)
        if (Application::isLoadHeld()) {
            doc->d->_deferScheduled = false;
            doc->d->_deferPace.idle();
            doc->scheduleDeferredRestore(100);
            return;
        }
        doc->runDeferredRestoreSlice();
    });
}

void Document::runDeferredRestoreSlice()
{
    d->_deferScheduled = false;
    // A slice can run Python (a ViewProviderPythonFeature's attach), and
    // whatever that does must not re-enter the reader mid-element.
    if (d->_deferApplying)
        return;
    if (!d->_deferVPs) {
        // The parked shape entries outlive the view provider drain, so the
        // serve phase has to as well: a document whose visuals are all built
        // -- or which never had any to build -- gets no slice from the
        // visual queue, and would fault its entries in one at a time while
        // holding the archive index open for as long as it stays loaded.
        // Its own timer serves them, rather than some object of it having to
        // reach the head of a queue shared with every other document.
        runDeferredServeSlice();
        return;
    }
    // Not while this document is inside another load (a partial reload can
    // follow the open that parked these); ask again shortly.
    if (d->_pcDocument->testStatus(App::Document::Restoring)) {
        d->_deferPace.idle();
        scheduleDeferredRestore(100);
        return;
    }

    // The budget is a slice's where the event loop is quick. Where a frame
    // is dear a slice of it is a small share of the thread, and the drain
    // takes as long as its slices times a frame: 13.5 to 17.1 s on the
    // reference assembly in a window on the desktop, in 58 to 65 slices.
    // So a slice runs as long as the event loop took to give the thread
    // back, up to five budgets: 11.1 to 11.4 s there, in 20 to 22
    // (docs/DocumentLoad.md sec 18.16, tests/gui/drain-turn-grows.py).
    // Every exit below leaves work for the next slice or is the drain's
    // end.

    // Last out of this slice, whichever way it ends: a document closed
    // under it (beforeDelete()) is deleted now that nothing of the slice is
    // left on the stack -- on the event loop's next turn, as whoever ran
    // the slice (flushDeferredRestore()) may still be holding this object.
    // The Gui document first, as an ordinary close has it: the view
    // providers go before the objects they show.
    struct Burial {
        Document *doc;
        ~Burial() {
            auto dp = doc->d;
            if (!dp->_deferClosedUnder || dp->_deferBurialPosted)
                return;
            dp->_deferBurialPosted = true;
            buryWhenFree(doc, dp->_pcDocument);
        }
        // Not while anything of it is still on the stack -- a snapshot whose
        // GUI save's drain pumped the close in, or a recompute, an undo or a
        // commit whose own sequencer pumps (report 293): looked at again
        // shortly
        static void buryWhenFree(Document* guiDoc, App::Document* appDoc) {
            QTimer::singleShot(appDoc->isInUse() ? 50 : 0, Qt::CoarseTimer,
                               QCoreApplication::instance(), [guiDoc, appDoc]() {
                if (appDoc->isInUse()) {
                    buryWhenFree(guiDoc, appDoc);
                    return;
                }
                delete guiDoc;
                delete appDoc;
            });
        }
    } burial{this};

    TurnPace::Turn turn(d->_deferPace,
        std::max(1L, Gui::RenderParams::getProgressiveLoadBudgetMS()) / 1000.0,
        loadTurnShare);
    const double budget = turn.budget();
    // The steady clock, and not the time of day: a slice is an interval,
    // and where the time of day is resynced in steps it moves back -- a
    // slice with a step in it then had a negative time spent and worked on
    // until it had made the step good, a second and more for a budget of a
    // tenth (tests/gui/drain-clock-step.py). And the slice's own time: what
    // its progress bar spends letting events through is the event loop's
    // turn, a frame as often as not, and a slice charged for that is over
    // its budget before it has done anything.
    auto elapsed = [&turn]() {
        return std::chrono::duration<double>(turn.elapsed());
    };
    // Where a slice ends, whichever way it ends
    auto spend = [this, &elapsed]() {
        const FC_DURATION took = elapsed();
        d->_deferSpent += took;
        if (took > d->_deferLongest)
            d->_deferLongest = took;
    };
    ++d->_deferSlices;
    // Whether this document was closed under this slice, asked after every
    // call that can run events -- the progress sequence above all. Nothing
    // is freed (beforeDelete()), but everything parked is gone and the
    // views with it: the slice has nothing left to do but end, and its
    // sequence with it.
    auto closedUnder = [this, &spend]() {
        if (!d->_deferClosedUnder)
            return false;
        d->_deferSeq.reset();
        d->_pcDocument->setStatus(App::Document::Restoring, false);
        spend();
        return true;
    };

    // The set of objects this drain owes work to, fixed here: everything
    // the load created (afterRestore's additions included) exists by now,
    // and from here on the document is live between slices -- see
    // DrainCursor.h for why neither phase may index the object array.
    if (!d->_deferCreate.ready()) {
        // Phase one in the document's own order: its eager counterpart is
        // slotNewObject() riding the create pass, which is that order.
        d->_deferCreate.snapshot(d->_pcDocument);
        // So does phase two, the property sweep: eagerly, those updates ride
        // the properties of Document.xml as each object's are restored.
        d->_deferSweep.snapshot(d->_pcDocument);
        // Phase four is not. Eagerly, finishRestoring() rides
        // signalFinishRestoreObject, which App::Document::afterRestore()
        // emits from its *dependency-sorted* walk -- so an object's view
        // provider is always finished before that of anything depending on
        // it. Finish handlers rely on it: ViewProviderLink's reaches the
        // linked objects' view providers, ViewProviderPart's applyColors()
        // walks its children's. Creation order agrees with dependency order
        // often enough to hide this, but not always -- what an
        // afterRestore() created (an App::Part's Origin above all) lands at
        // the end of the object array no matter what depends on it.
        d->_deferFinish.snapshot(d->_pcDocument,
                App::Document::getDependencyList(d->_pcDocument->getObjects(),
                                                 App::Document::DepSort));
    }
    if (!d->_deferSeq) {
        const std::size_t total = d->_deferCreate.size() + d->_deferSweep.size()
            + std::size_t(d->_deferCount) + d->_deferFinish.size();
        if (total)
            d->_deferSeq = std::make_unique<Base::SequencerLauncher>(
                    "Restoring view providers...", total,
                    Base::SequencerLauncher::KeepInteractive);
    }

    // Restore semantics for everything a slice builds: attach() must not
    // overwrite the visibility the object restored with, the property
    // changes are a record being read rather than edits, and a fresh
    // visual parks itself in the progressive-load queue instead of
    // building inside the slice.
    Base::StateLocker applying(d->_deferApplying);
    d->_pcDocument->setStatus(App::Document::Restoring, true);
    // The global answer too, not just this document's bit: what keys off
    // isAnyRestoring() -- the tree's status pass, the origin group's
    // relocation, the link machinery -- treated these same properties as a
    // restore when they were read eagerly, and each of them charges real
    // time per property when told otherwise.
    App::Document::RestoringScopeGuard restoringScope;
    // And the half that isAnyRestoring() cannot say. Phase two drops the
    // view provider's restore status before sweeping its properties, because
    // with the guards on the handlers render nothing at all -- so they run
    // here as they never ran eagerly: past afterRestore()'s purge, where a
    // handler that writes back while rendering leaves the document needing a
    // recompute merely because it was opened. The whole slice is inside the
    // scope, not just that sweep: every phase of the drain is the file's own
    // record being replayed, and none of it is an edit.
    App::Document::RestoreDrainGuard drainScope(d->_pcDocument);
    // One view provider failing in its own step -- its update, its finish --
    // is that object's failure: reported, and the drain goes on to the next.
    // Left to the handlers at the end, which are for a record that cannot be
    // read, it took every record still parked with it; and thrown from the
    // sweep, before the first record, that was all of them.
    auto guarded = [](const App::DocumentObject *obj, const char *step,
                      const std::function<void()> &func) {
        try {
            func();
        }
        catch (Base::Exception &e) {
            e.ReportException();
            FC_ERR("restore " << obj->getFullName() << ": " << step << " failed");
        }
        catch (const std::exception &e) {
            FC_ERR("restore " << obj->getFullName() << ": " << step << " failed ("
                    << e.what() << ")");
        }
    };
    try {
        // Phase zero: the parked shape archive entries
        // (docs/DocumentLoad.md §14). Serving them before any view
        // provider work reproduces the eager load's order -- every
        // record applied below reads a shape that is already there.
        // Left to the per-access fault-in instead, the records below
        // pull the shapes one at a time from inside the property
        // applications, which turns this drain into minutes.
        const bool serving = d->_pcDocument->serveDeferredFiles(budget);
        if (closedUnder())
            return;
        if (serving) {
            d->_pcDocument->setStatus(App::Document::Restoring, false);
            spend();
            scheduleDeferredRestore();
            return;
        }
        // Phase one: every object gets its view provider before any of
        // them gets its record.
        if (!d->_deferCreated) {
            Base::StateLocker phase1(d->_deferPhase1);
            while (auto obj = d->_deferCreate.next(d->_pcDocument)) {
                if (d->_deferSeq) {
                    // What the pump lets through is not the drain's own work: a
                    // recompute, undo or save of this document is refused there
                    App::Document::DrainPumpScope pumping(d->_pcDocument);
                    d->_deferSeq->next();
                }
                if (closedUnder())
                    return;
                if (!getViewProvider(obj)) {
                    slotNewObject(*obj);
                    if (auto vpd = Base::freecad_dynamic_cast<
                            ViewProviderDocumentObject>(getViewProvider(obj))) {
                        vpd->startRestoring();
                        vpd->setStatus(Gui::isRestoring, true);
                    }
                }
                if (closedUnder())
                    return;
                if (elapsed().count() >= budget)
                    break;
            }
            if (!d->_deferCreate.done()) {
                d->_pcDocument->setStatus(App::Document::Restoring, false);
                spend();
                scheduleDeferredRestore();
                return;
            }
            d->_deferCreated = true;
        }
        // Phase two: the property sweep -- updateView, which is updateData
        // for every property -- BEFORE any record, as an eager load has it:
        // there every property raises its update as Document.xml restores
        // it, with the view providers not yet restoring, and the records of
        // GuiDocument.xml are read after all of it. So a handler that acts
        // on an update (a boolean hiding its inputs, a feature mapping its
        // colours from them) is overruled by the saved state. Swept after
        // the records instead, the handler overruled the file: a Body the
        // user had shown again came back hidden, a fusion lost its colour.
        // The flag drops for the sweep, as it is down for the eager
        // updates, and goes back up for the records.
        if (!d->_deferSwept) {
            if (d->_deferSweep.position() == 0) {
                // What the records restored at once hold, now that phase
                // zero has served every archive entry they read (their
                // colour arrays among them): phase three puts it back.
                for (auto &rec : d->_deferCaptured) {
                    auto obj = d->_pcDocument->getObject(rec.object.c_str());
                    auto vpd = obj ? Base::freecad_dynamic_cast<ViewProviderDocumentObject>(
                            getViewProvider(obj)) : nullptr;
                    for (auto &[propName, copy] : rec.fileProps) {
                        auto prop = vpd ? vpd->getPropertyByName(propName.c_str()) : nullptr;
                        if (prop)
                            copy.reset(prop->Copy());
                    }
                }
            }
            while (auto obj = d->_deferSweep.next(d->_pcDocument)) {
                if (d->_deferSeq) {
                    // What the pump lets through is not the drain's own work: a
                    // recompute, undo or save of this document is refused there
                    App::Document::DrainPumpScope pumping(d->_pcDocument);
                    d->_deferSeq->next();
                }
                if (closedUnder())
                    return;
                auto vpd = Base::freecad_dynamic_cast<ViewProviderDocumentObject>(
                        getViewProvider(obj));
                if (vpd && vpd->testStatus(Gui::isRestoring)) {
                    FC_TIME_INIT(tSweep);
                    vpd->setStatus(Gui::isRestoring, false);
                    guarded(obj, "the update of its view", [vpd] { vpd->updateView(); });
                    vpd->setStatus(Gui::isRestoring, true);
                    auto dSweep = Base::GetDuration(tSweep);
                    d->_deferSweepTime += dSweep;
                    if (dSweep > FC_DURATION(0.005))
                        FC_LOG("slow deferred sweep " << obj->getFullName()
                                << " (" << vpd->getTypeId().getName() << "): "
                                << dSweep.count() << 's');
                }
                if (closedUnder())
                    return;
                if (elapsed().count() >= budget)
                    break;
            }
            if (!d->_deferSweep.done()) {
                d->_pcDocument->setStatus(App::Document::Restoring, false);
                spend();
                scheduleDeferredRestore();
                return;
            }
            d->_deferSwept = true;
        }
        if (d->_deferCount && !d->_deferReader) {
            d->_deferStream = std::make_unique<std::istringstream>(
                    std::move(d->_deferBuf));
            d->_deferBuf.clear();
            d->_deferReader = std::make_unique<Base::XMLReader>(
                    "GuiDocument.xml", *d->_deferStream);
            d->_deferReader->FileVersion = d->_deferFileVersion;
            d->_deferReader->DocumentSchema = d->_deferDocSchema;
            d->_deferReader->ProgramVersion = d->_deferProgramVersion;
            d->_deferReader->readElement("ViewProviderData");
        }
        // Phase three: the records -- first those restored at once, set again
        // from their copies, then the parked ones.
        if (!d->_deferCapturedApplied) {
            // In slices, by position: replayed in one go, this was the
            // one phase of the drain without a budget, and the largest --
            // 0.16 to 0.32 s for 2400 solids under a budget of 0.01 s,
            // and with it the longest stall of a large load
            // (tests/gui/drain-clock-step.py). Nothing here runs events,
            // so the record in hand stays where it is.
            while (d->_deferCapturedPos < d->_deferCaptured.size()) {
                if (d->_deferCapturedPos && elapsed().count() >= budget)
                    break;
                auto &rec = d->_deferCaptured[d->_deferCapturedPos++];
                auto obj = d->_pcDocument->getObject(rec.object.c_str());
                auto vpd = obj ? Base::freecad_dynamic_cast<ViewProviderDocumentObject>(
                        getViewProvider(obj)) : nullptr;
                if (!vpd || !vpd->testStatus(Gui::isRestoring))
                    continue;
                // Not the Python proxies: restored again each is a new
                // instance, and a view provider attaches its proxy once --
                // the new one never got its attach (a Draft array lost
                // self.Object, and every child it claims). The record no
                // longer carries them (withoutPythonProxies), so nothing
                // reads one again; the attached instances are still held and
                // put back, a guard for a record that would.
                std::vector<std::pair<App::PropertyPythonObject*, Py::Object>> proxies;
                {
                    Base::PyGILStateLocker lock;
                    std::vector<App::Property*> props;
                    vpd->getPropertyList(props);
                    for (auto prop : props) {
                        if (auto py = dynamic_cast<App::PropertyPythonObject*>(prop))
                            proxies.emplace_back(py, py->getValue());
                    }
                }
                try {
                    std::istringstream str(rec.xml);
                    Base::XMLReader reader("GuiDocument.xml", str);
                    reader.FileVersion = d->_deferFileVersion;
                    reader.DocumentSchema = d->_deferDocSchema;
                    reader.ProgramVersion = d->_deferProgramVersion;
                    reader.readElement("ViewProvider");
                    readObject(reader);
                    // Its archive entries are not read again; their values
                    // come from the copies.
                } catch (Base::Exception &e) {
                    e.ReportException();
                }
                {
                    Base::PyGILStateLocker lock;
                    for (auto &[prop, value] : proxies) {
                        if (!prop->getValue().is(value))
                            prop->setValue(value);
                    }
                }
                for (auto &[propName, copy] : rec.fileProps) {
                    auto prop = copy ? vpd->getPropertyByName(propName.c_str()) : nullptr;
                    if (prop)
                        prop->Paste(*copy);
                }
            }
            if (d->_deferCapturedPos < d->_deferCaptured.size()) {
                d->_pcDocument->setStatus(App::Document::Restoring, false);
                spend();
                scheduleDeferredRestore();
                return;
            }
            d->_deferCapturedApplied = true;
            d->_deferCaptured.clear();
            d->_deferCapturedPos = 0;
        }
        while (d->_deferCount) {
            --d->_deferCount;
            if (d->_deferSeq) {
                // What the pump lets through is not the drain's own work: a
                // recompute, undo or save of this document is refused there
                App::Document::DrainPumpScope pumping(d->_pcDocument);
                d->_deferSeq->next();
            }
            // The reader is gone with the close, and the count with it
            if (closedUnder())
                return;
            auto &xmlReader = *d->_deferReader;
            int guard;
            xmlReader.readElement("ViewProvider",&guard);
            auto obj = d->_pcDocument->getObject(xmlReader.getAttribute("name",""));
            ViewProviderDocumentObject *vpd = nullptr;
            if (obj) {
                if (!getViewProvider(obj))
                    slotNewObject(*obj);
                vpd = Base::freecad_dynamic_cast<ViewProviderDocumentObject>(
                        getViewProvider(obj));
            }
            if (vpd && !vpd->testStatus(Gui::isRestoring)) {
                vpd->startRestoring();
                vpd->setStatus(Gui::isRestoring, true);
            }
            FC_TIME_INIT(tSplit);
            readObject(xmlReader);
            // A record can run Python (a proxy's restore), and the reader
            // it was read from is the document's
            if (closedUnder())
                return;
            {
                auto dRead = Base::GetDuration(tSplit);
                d->_deferReadTime += dRead;
                // Self-selecting: whatever class is dragging the drain out
                // names itself here, with the time it took.
                if (dRead.count() > 0.005)
                    FC_LOG("slow deferred restore " << (obj?obj->getFullName():"?")
                            << " (" << (vpd?vpd->getTypeId().getName():"?")
                            << "): " << dRead.count() << 's');
            }
            xmlReader.readEndElement("ViewProvider",&guard);
            ++d->_deferBuilt;
            if (elapsed().count() >= budget)
                break;
        }
        // Phase four, once every record is in: finishRestoring -- for all
        // view providers, in one pass, exactly as the eager load ran them
        // (the updates went first, phase two). Not per element inside
        // phase three: a link element finished against a
        // link whose own record is still parked settles on the record's
        // stale visibility, which the link machinery only corrects once
        // the whole web is restored.
        if (!d->_deferCount) {
            if (d->_deferStream) {
                d->_pcDocument->keepUnreadViews([this] { return d->_deferStream->str(); });
            }
            markUnreadViews();
            d->_deferReader.reset();
            d->_deferStream.reset();
            while (auto obj = d->_deferFinish.next(d->_pcDocument)) {
                if (d->_deferSeq) {
                    // What the pump lets through is not the drain's own work: a
                    // recompute, undo or save of this document is refused there
                    App::Document::DrainPumpScope pumping(d->_pcDocument);
                    d->_deferSeq->next();
                }
                if (closedUnder())
                    return;
                auto vpd = Base::freecad_dynamic_cast<ViewProviderDocumentObject>(
                        getViewProvider(obj));
                bool fresh = false;
                if (!vpd) {
                    // Never in GuiDocument.xml: a file saved without a Gui
                    // document, or an object afterRestore created -- an
                    // App::Part's origin above all.
                    slotNewObject(*obj);
                    vpd = Base::freecad_dynamic_cast<ViewProviderDocumentObject>(
                            getViewProvider(obj));
                    fresh = true;
                }
                auto late = d->_deferLateChanges.find(obj);
                if (late != d->_deferLateChanges.end()) {
                    auto names = std::move(late->second);
                    d->_deferLateChanges.erase(late);
                    for (const auto &name : names) {
                        if (auto prop = obj->getPropertyByName(name.c_str())) {
                            guarded(obj, "a change held back for its view",
                                    [this, obj, prop] { slotChangedObject(*obj, *prop); });
                        }
                    }
                }
                if (vpd && (fresh || vpd->testStatus(Gui::isRestoring))) {
                    FC_TIME_INIT(tFinish);
                    vpd->setStatus(Gui::isRestoring, false);
                    guarded(obj, "the finish of its view", [vpd] { vpd->finishRestoring(); });
                    auto user = d->_deferUserVisibility.find(obj);
                    if (user != d->_deferUserVisibility.end()) {
                        // Hidden or shown since the open, over the file.
                        vpd->Visibility.setValue(user->second);
                        obj->Visibility.setValue(user->second);
                        d->_deferUserVisibility.erase(user);
                    }
                    auto dRest = Base::GetDuration(tFinish);
                    if (!vpd->canAddToSceneGraph())
                        toggleInSceneGraph(vpd);
                    else if (vpd->Visibility.getValue())
                        vpd->setModeSwitch();
                    auto dMode = Base::GetDuration(tFinish);
                    d->_deferModeTime += dMode;
                    d->_deferFinishTime += dRest + dMode;
                    if (dRest + dMode > FC_DURATION(0.005))
                        FC_LOG("slow deferred finish " << obj->getFullName()
                                << " (" << vpd->getTypeId().getName()
                                << "): finish " << dRest.count()
                                << "s + mode " << dMode.count() << 's');
                }
                if (closedUnder())
                    return;
                if (elapsed().count() >= budget)
                    break;
            }
            if (!d->_deferFinish.done()) {
                d->_pcDocument->setStatus(App::Document::Restoring, false);
                spend();
                if ((d->_deferSlices % 50) == 0)
                    FC_LOG("progressive restore " << d->_pcDocument->getName()
                            << ": finishing " << d->_deferFinish.position()
                            << " of " << d->_deferFinish.size() << ", "
                            << d->_deferSlices
                            << " slices " << d->_deferSpent.count()
                            << "s (sweep " << d->_deferSweepTime.count()
                            << "s, mode " << d->_deferModeTime.count()
                            << "s, of finish " << d->_deferFinishTime.count()
                            << "s)");
                scheduleDeferredRestore();
                return;
            }
        }
    }
    // A record that cannot be read is given up on -- but only the record.
    // The parked buffer goes, and phase four still runs over every object,
    // which is what "falls back to defaults" has to mean: a view provider
    // abandoned mid-drain keeps Gui::isRestoring set, never gets its mode
    // switch, and shows nothing at all.
    catch (Base::Exception &e) {
        e.ReportException();
        FC_ERR("restore " << d->_pcDocument->getName()
                << ": deferred view provider restore aborted, "
                << d->_deferCount << " objects fall back to defaults");
        d->_deferCount = 0;
        d->_deferReader.reset();
        d->_deferStream.reset();
    }
    catch (const std::exception &e) {
        FC_ERR("restore " << d->_pcDocument->getName()
                << ": deferred view provider restore aborted (" << e.what()
                << "), " << d->_deferCount << " objects fall back to defaults");
        d->_deferCount = 0;
        d->_deferReader.reset();
        d->_deferStream.reset();
    }
    if (closedUnder())
        return;
    d->_pcDocument->setStatus(App::Document::Restoring, false);
    spend();

    // Phase four is unfinished here only when a phase above threw out of
    // its slice; the normal budget exit reports and reschedules in place.
    if (d->_deferCount || !d->_deferFinish.done()) {
        // A load this size drains for a while; say how it is going, and
        // with the same split the finish line reports, so a stall in here
        // names its stage.
        if (d->_deferCount && (d->_deferSlices % 50) == 0)
            FC_LOG("progressive restore " << d->_pcDocument->getName() << ": "
                    << d->_deferBuilt << " view providers, " << d->_deferCount
                    << " left, " << d->_deferSlices << " slices "
                    << d->_deferSpent.count() << "s (new object "
                    << (d->_newObjInstTime + d->_newObjAttachTime
                        + d->_newObjUpdateTime + d->_newObjViewTime
                        + d->_newObjAnnounceTime).count()
                    << "s, restore " << d->_deferReadTime.count()
                    << "s of which property "
                    << App::PropertyContainer::restoreStats.total.count()
                    << "s/value "
                    << App::PropertyContainer::restoreStats.value.count()
                    << "s, finish " << d->_deferFinishTime.count() << "s)");
        scheduleDeferredRestore();
        return;
    }
    finishDeferredRestore();
}

void Document::runDeferredServeSlice()
{
    if (!d->_pcDocument->hasDeferredFiles())
        return;
    // Not while a load is writing into this document: the entries it parks
    // are still arriving, and a partial reload may yet replace them.
    if (d->_pcDocument->testStatus(App::Document::Restoring)) {
        d->_deferPace.idle();
        scheduleDeferredRestore(100);
        return;
    }
    // A slice as the drain's: longer where a frame is dear
    TurnPace::Turn turn(d->_deferPace,
        std::max(1L, Gui::RenderParams::getProgressiveLoadBudgetMS()) / 1000.0,
        loadTurnShare, "deferred files");
    // Deliberately without the drain's restore semantics: phase zero serves
    // entries a parked record is about to read back, while this serves them
    // into a document that is fully live -- an ordinary property change
    // arriving late, which is exactly how its consumers must see it.
    const bool more = d->_pcDocument->serveDeferredFiles(turn.budget());
    turn.setBacklog(more);
    if (more)
        scheduleDeferredRestore();
}

void Document::finishDeferredRestore()
{
    const bool edited = d->_deferEdited;
    d->_deferSeq.reset();
    d->_deferReader.reset();
    d->_deferStream.reset();
    d->_deferBuf.clear();
    d->_deferBuf.shrink_to_fit();
    d->_deferCreate.clear();
    d->_deferFinish.clear();
    d->_restoreDefaults.clear();
    d->_deferUserVisibility.clear();
    d->_deferLateChanges.clear();
    d->_deferRecordsRead = false;
    d->_deferVPs = false;
    // One of the two phases that outlive the blocking open; the visual drain
    // reports the other through Application::setBuildingVisuals().
    Application::Instance->refreshLiveLoad();

    // The showable/children refresh the load skipped, over the full set,
    // and the active-object highlight the tree never got.
    slotFinishImportObjects(d->_pcDocument->getObjects());
    if (auto act = d->_pcDocument->getActiveObject()) {
        auto vpd = Base::freecad_dynamic_cast<ViewProviderDocumentObject>(
                getViewProvider(act));
        if (vpd)
            signalActivatedObject(*vpd);
    }

    // What the drain rebuilt is the file's own record, not an edit; leave
    // the document as slotFinishRestoreDocument left it, or as whoever changed
    // it since.
    setModified(edited || d->_pcDocument->testStatus(App::Document::LinkStampChanged));

    // The App side of the same statement, and the one that names names: what
    // a handler tried to write into the document while the drain replayed it
    // (App::Document::RestoreDrainGuard). Suppressed, so nothing here is the
    // user's problem -- but a handler writing on a render is a bug of its
    // own, and this is what points at it without a debugger.
    const auto &drain = d->_pcDocument->getRestoreDrainReport();
    if (drain.count) {
        std::string names;
        for (const auto &name : drain.names)
            names += (names.empty() ? "" : ", ") + name;
        if (drain.truncated)
            names += ", ...";
        FC_WARN("progressive restore " << d->_pcDocument->getName() << ": "
                << drain.count << " document changes suppressed while replaying"
                   " the view providers (" << names << ')');
        d->_pcDocument->clearRestoreDrainReport();
    }

    // Split view layouts wait for the drain: only now can an object
    // view (a TechDraw page) be materialized and placed into its cell.
    if (!d->_viewAreaLayouts.empty()) {
        auto views = getMDIViewsOfType(View3DInventor::getClassTypeId());
        if (views.empty() || !ViewParams::getUseViewArea())
            openRecordedObjectViews();
        else {
            applyViewAreaLayouts(views);
            d->_viewAreaLayouts.clear();
        }
        openHeldObjectViews();
    }

    // Whatever the drain's phase zero did not get through is this document's
    // own business from here on -- see runDeferredServeSlice().
    if (d->_pcDocument->hasDeferredFiles())
        scheduleDeferredRestore();

    FC_LOG("progressive restore " << d->_pcDocument->getName() << ": "
            << d->_deferBuilt << " view providers in " << d->_deferSlices
            << " slices, " << d->_deferSpent.count() << "s, longest "
            << d->_deferLongest.count() << "s (instantiate "
            << d->_newObjInstTime.count() << "s, attach "
            << d->_newObjAttachTime.count() << "s, update "
            << d->_newObjUpdateTime.count() << "s, views "
            << d->_newObjViewTime.count() << "s, announce "
            << d->_newObjAnnounceTime.count() << "s, restore "
            << d->_deferReadTime.count() << "s, finish "
            << d->_deferFinishTime.count() << "s)");
}

void Document::flushDeferredRestore()
{
    // Whoever asks needs every view provider to exist right now. During a
    // restore the parked record is still being written, and inside a drain
    // slice the reader is mid-element; both wait for the drain like
    // everyone else.
    while (d->_deferVPs && !d->_deferApplying
            && !d->_pcDocument->testStatus(App::Document::Restoring))
        runDeferredRestoreSlice();
}

void Document::buildDefaults(Base::Writer &writer,
        std::map<std::string, App::SharedDefaults> &defaults) const
{
    // One gate, the same one the App side answers to: the resolved schema.
    // The user chooses the compact format per document in the save dialog;
    // no preference of this machine outranks what that document promised.
    if (writer.getSchemaVersion() < 5)
        return;

    // A default block is one class's whole property set, so it only pays for
    // itself once enough view providers can leave that set out. Two roughly
    // break even; below that a document would come out larger than if nothing
    // had been shared at all.
    const std::size_t minInstances = 3;

    std::map<std::string, std::size_t> counts;
    for (const auto &v : d->_ViewProviderMap) {
        if (!v.first->isPreview())
            ++counts[v.second->getTypeId().getName()];
    }
    for (const auto &v : counts) {
        if (v.second < minInstances)
            continue;
        // The stand-in lives exactly as long as this recording. What the
        // view providers compare against, and what the file will carry, are
        // the bytes SharedDefaults took down.
        if (auto proto = makeDefaultViewProvider(v.first.c_str())) {
            App::SharedDefaults record;
            record.build(*proto, writer);
            if (!record.empty())
                defaults.emplace(v.first, std::move(record));
        }
    }
}

void Document::saveDefaults(Base::Writer &writer,
        const std::map<std::string, App::SharedDefaults> &defaults) const
{
    if (defaults.empty())
        return;

    writer.Stream() << writer.ind() << '<' << FC_ELEM_DEFAULTS << " Count=\""
                    << defaults.size() << "\">\n";
    writer.incInd();
    for (const auto &v : defaults) {
        writer.Stream() << writer.ind() << '<' << FC_ELEM_DEFAULT << " type=\""
                        << v.first << "\">\n";
        // Properties only, and only the recorded ones -- eligibility was
        // settled when the record was built (mustSave already kept
        // Visibility and DisplayMode out), and the bytes going out here are
        // the same bytes every elision was decided against.
        v.second.save(writer);
        writer.Stream() << writer.ind() << "</" << FC_ELEM_DEFAULT << ">\n";
    }
    writer.decInd();
    writer.Stream() << writer.ind() << "</" << FC_ELEM_DEFAULTS << ">\n";
}

void Document::writeObject(Base::Writer &writer,
        const App::DocumentObject *doc, const ViewProvider *obj) const
{
    writer.Stream() << writer.ind() << "<ViewProvider name=\"" 
        << doc->getExportName() << "\" expanded=\"" 
        << (doc->testStatus(App::Expand) ? 1:0) << "\"";

    if (obj->canSaveExtension())
        writer.Stream() << " Extensions=\"True\"";

    writer.Stream() << ">\n";
    obj->Save(writer);
    writer.Stream() << writer.ind() << "</ViewProvider>\n";
}

/**
 * Saves the properties of the view providers.
 */
void Document::snapshotOnTopObjects()
{
    // Every mutation of a viewer's on-top group lands here through
    // signalOnTopObject, and puts the view's OnTopObjects property back
    // in step (docs/CoinRetirement.md 5.12). The signal does not say
    // WHICH view changed, so all of them are compared -- each set is a
    // handful of entries, and an unchanged list writes nothing.
    //
    // User1 is the direction latch shared with View3DInventor::
    // onChanged: a view applying its property is mutating the group
    // this would snapshot, and re-writing the list mid-apply would
    // truncate it to whatever has been applied so far.
    foreachView<View3DInventor>([](View3DInventor* view) {
        auto viewer = view->getViewer();
        if (!viewer || view->OnTopObjects.testStatus(App::Property::User1))
            return;
        std::vector<std::string> values;
        values.reserve(viewer->getObjectsOnTop().size());
        for (const auto &objT : viewer->getObjectsOnTop())
            values.push_back(objT.getSubNameNoElement(true));
        if (values == view->OnTopObjects.getValues())
            return;
        Base::ObjectStatusLocker<App::Property::Status, App::Property> guard(
                App::Property::User1, &view->OnTopObjects);
        view->OnTopObjects.setValues(std::move(values));
    });
}

void Document::SaveDocFile (Base::Writer &writer) const
{
    auto of = d->_splitXmlEntries.find(writer.getCurrentFileName());
    if (auto unread = of != d->_splitXmlEntries.end() ? unreadViewFile(of->second) : nullptr) {
        // As it was found, which is no XML
        App::BlobReferrer referrer;
        referrer.id = of->second->getID();
        referrer.name = std::string(of->second->getNameInDocument()) + ".ViewObject";
        App::writePiece(*unread, writer, d->_pcDocument->getFileBlobManager(), referrer);
        return;
    }
    writer.Stream() << "<?xml version='1.0' encoding='utf-8'?>\n"
                    << "<!--\n"
                    << " FreeCAD Document, see http://www.freecad.org for more information...\n"
                    << "-->\n";

    const std::string &name = writer.getCurrentFileName();
    auto entry = d->_splitXmlEntries.find(name);
    if(entry != d->_splitXmlEntries.end()
            || boost::ends_with(name,FC_XML_GUI_POSTFIX)) {
        static const std::size_t plen = std::strlen(FC_XML_GUI_POSTFIX);
        std::string objName = entry != d->_splitXmlEntries.end()
            ? std::string(entry->second->getNameInDocument())
            : name.substr(0,name.size()-plen);
        auto obj = entry != d->_splitXmlEntries.end()
            ? entry->second
            : getDocument()->getObject(objName.c_str());
        auto it = d->_ViewProviderMap.find(obj);
        if(it == d->_ViewProviderMap.end())
            FC_ERR("View object not found: " << getDocument()->getName() << '#' << objName);
        else {
            writer.Stream() << "<!-- FreeCAD ViewProvider -->\n"
                << "<Document SchemaVersion=\"" << FC_GUI_SCHEMA_VER 
                << "\" FileVersion=\"" << writer.getFileVersion() 
                << "\">\n";
            const std::size_t before = writer.fileCount();
            writeObject(writer,it->first,it->second);
            writer.Stream() << "</Document>\n";
            // The entries this write made, its own first, for the next save
            // of a folder to keep (sec 38.14).
            getDocument()->viewFileWritten(writer, it->first, name,
                                           viewHead(it->first, it->second), before);
        }
        return;
    }

    writer.Stream() << "<!--\n"
                    << " FreeCAD Document, see http://www.freecadweb.org for more information..."
                    << "\n-->\n";

    writer.Stream() << "<Document SchemaVersion=\"" << FC_GUI_SCHEMA_VER 
        << "\" FileVersion=\"" << writer.getFileVersion() << "\" "
        << FC_ATTR_SPLIT_XML << "=\"" << (writer.isSplitXML()?1:0) << "\"";
    if (writer.isSplitXML())
        writer.Stream() << ' ' << FC_ATTR_SPLIT_FILES << "=\"1\"";

    if (!TreeWidget::saveDocumentItem(this, writer, FC_ATTR_TREE_EXPANSION))
        writer.Stream() << ">\n";

    // In the document's order, not the map's (by address): what is written is
    // then the same for the same document on every save, in every run. Not
    // those of previews, whose objects are not saved.
    auto saved = getViewProvidersInOrder();
    saved.erase(std::remove_if(saved.begin(), saved.end(),
                               [](const ViewProviderDocumentObject *vp) {
                                   return vp->getObject()->isPreview();
                               }),
                saved.end());

    if(writer.isSplitXML()) {
        d->_splitXmlEntries.clear();
        writer.incInd();
        writer.Stream() << writer.ind() << "<ViewProviderFiles Count=\""
                        << saved.size() << "\">\n";
        writer.incInd();
        for (auto vp : saved) {
            const App::DocumentObject *obj = vp->getObject();
            // What the writer settled on, which is not always what was asked
            // for: it makes the name one a file system will take. Written
            // down, because the reader must take the name from here rather
            // than work it out again -- and kept, so that SaveDocFile answers
            // with the object rather than reading its name back out of a file
            // name.
            const std::string& entry = writer.addFile(
                    std::string(obj->getNameInDocument())+FC_XML_GUI_POSTFIX,this);
            d->_splitXmlEntries[entry] = obj;
            // Kept as the folder has it when nothing changed it since the
            // folder's last save (sec 38.14).
            getDocument()->keepViewFile(writer, obj, entry, viewHead(obj, vp));
            writer.Stream() << writer.ind() << "<File obj=\""
                            << encodeAttribute(obj->getNameInDocument())
                            << "\" name=\"" << encodeAttribute(entry) << "\"/>\n";
        }
        writer.decInd();
        writer.Stream() << writer.ind() << "</ViewProviderFiles>\n";
        writer.decInd();
    } else {
        writer.incInd(); 

        // View providers of one class are nearly identical: a colour here, a
        // display mode there, and everything else is what the constructor
        // gave them. Write that constructor state once per class and let each
        // view provider save only its difference from it -- on a large
        // assembly that is the difference between a view file twice the size
        // of the document and one a small fraction of it, and the load has
        // that many fewer properties to restore. The defaults are written
        // out, not implied, so the document still looks the same opened on a
        // machine whose preferences differ from the author's.
        std::map<std::string, App::SharedDefaults> defaults;
        buildDefaults(writer, defaults);

        // writing the view provider names itself
        writer.Stream() << writer.ind() << "<ViewProviderData Count=\""
                        << saved.size() << '"';
        if (!defaults.empty())
            writer.Stream() << ' ' << FC_ATTR_DEFAULTS << "=\"" << defaults.size() << '"';
        writer.Stream() << ">\n";

        writer.incInd(); // indentation for 'ViewProvider name'
        saveDefaults(writer, defaults);
        auto elided = App::PropertyContainer::savedDefaults;
        // Point every view provider at its class record for the duration of
        // the write, and at nothing again after it -- the records do not
        // outlive this call.
        auto pointAtDefaults = [&](bool on) {
            for (const auto &v : d->_ViewProviderMap) {
                auto def = defaults.find(v.second->getTypeId().getName());
                v.second->setSaveDefaults(
                        on && def != defaults.end() ? &def->second : nullptr);
            }
        };
        pointAtDefaults(true);
        try {
            for (auto vp : saved)
                writeObject(writer, vp->getObject(), vp);
        }
        catch (...) {
            pointAtDefaults(false);
            throw;
        }
        pointAtDefaults(false);
        FC_LOG("save " << getDocument()->getName() << " gui: "
                << saved.size() << " view providers, "
                << defaults.size() << " class defaults, "
                << (App::PropertyContainer::savedDefaults - elided)
                << " properties left out");
        writer.decInd(); // indentation for 'ViewProvider name'
        writer.Stream() << writer.ind() << "</ViewProviderData>\n";
        writer.decInd();  // indentation for 'ViewProviderData Count'
    }

    writer.incInd(); // indentation for camera settings

    // save camera settings
    std::list<MDIView*> mdi = getMDIViews();
    std::vector<CameraInfo> cameraInfo;
    std::vector<View3DInventor*> view3Ds;
    bool first = true;
    for (const auto & v : mdi) {
        if (v->onHasMsg("GetCamera")) {
            const char* ppReturn=0;
            v->onMsg("GetCamera",&ppReturn);

            std::string settings;
            if(!saveCameraSettings(ppReturn, &settings))
                continue;
            if(first) {
                first = false;
                cameraSettings = settings;
            }

            auto view = Base::freecad_dynamic_cast<View3DInventor>(v);
            if(!view)
                continue;
            auto binding = view->boundView();
            cameraInfo.emplace_back(view->getID(),
                    binding?binding->getID():0, std::move(settings));
            view3Ds.push_back(view);
        }
    }

    // Split view container layouts: leaves name a 3D view by its
    // persistent name (N:<name>, see Gui::BaseView) or an
    // object-provided view (a TechDraw page) by its object name
    // (O:<name>) -- docs/SplitViews.md sec 5.6. The reader still takes
    // the positional form (L<i>, the view's save order above) that
    // files saved before views had names carry.
    std::vector<std::pair<std::string, std::string>> areaLayouts;
    for (const auto & v : mdi) {
        auto area = qobject_cast<ViewArea*>(v);
        if (!area)
            continue;
        auto leafToken = [&](MDIView *child) -> std::string {
            for (size_t i = 0; i < view3Ds.size(); ++i) {
                if (view3Ds[i] != child)
                    continue;
                const std::string &name = child->getPersistentName();
                if (!name.empty())
                    return "N:" + name;
                return "L" + std::to_string(i);
            }
            // Object views name their object as the widget objectName
            // (MDIViewPage::setDocumentObject); prefer that -- a map
            // scan can hit a subsidiary provider first (a TechDraw
            // template reports its page's view too) whose show() could
            // not recreate the view on restore.
            QByteArray objName = child->objectName().toUtf8();
            if (!objName.isEmpty()) {
                if (auto obj = getDocument()->getObject(objName.constData())) {
                    auto vp = getViewProvider(obj);
                    if (vp && vp->getMDIView() == child)
                        return std::string("O:") + objName.constData();
                }
            }
            return {};
        };
        std::string layout = area->layoutString(leafToken);
        if (layout.empty())
            continue;
        // The maximized cell rides along as its leaf token; the layout
        // itself keeps the underlying proportions (preMaximizeSizes).
        std::string maximized;
        if (auto mc = area->maximizedCell()) {
            if (mc->childView())
                maximized = leafToken(mc->childView());
        }
        areaLayouts.emplace_back(std::move(layout), std::move(maximized));
    }
    // An object view open outside any container (split views off) is a
    // layout of one leaf: the records are what say which pages and sheets
    // were open, and the restore reopens them from here (entry 134)
    for (const auto & v : mdi) {
        if (qobject_cast<ViewArea*>(v) || ViewArea::areaOf(v)
                || v->isDerivedFrom(View3DInventor::getClassTypeId()))
            continue;
        std::string token = objectViewToken(v);
        if (!token.empty())
            areaLayouts.emplace_back(std::move(token), std::string());
    }

    // Where the task panels of the views that are no 3D views go
    // (savedViewTaskState): what the open ones hold now, and what was
    // read for the ones that are not open -- a page nobody looked at this
    // session keeps what it was saved with.
    std::map<std::string, ViewTaskState> taskStates;
    for (const auto &entry : d->_viewTaskStates) {
        if (entry.first.size() > 2 && getDocument()->getObject(entry.first.c_str() + 2))
            taskStates.insert(entry);
    }
    for (const auto & v : d->baseViews) {
        auto view = dynamic_cast<MDIView*>(v);
        if (!view || view->isDerivedFrom(View3DInventor::getClassTypeId())
                || qobject_cast<ViewArea*>(view))
            continue;
        std::string token = objectViewToken(view);
        if (token.empty())
            continue;
        ViewTaskState state;
        TaskView::TaskPlacement::ownState(view, state.place, state.mode,
                                          state.side, state.size);
        if (state.place.empty() && state.mode.empty() && state.side.empty()
                && state.size <= 0)
            taskStates.erase(token);
        else
            taskStates[token] = std::move(state);
    }

    writer.Stream() << writer.ind() << "<Camera";
    if(cameraInfo.size())
        writer.Stream() << " extra=\"" << cameraInfo.size()-1 << "\" id=\""
            << cameraInfo[0].id << "\" binding=\"" << cameraInfo[0].binding << "\""
            << " view3d=\"" << view3Ds.size() << "\""
            << " viewareas=\"" << areaLayouts.size() << "\""
            << " viewstates=\"" << taskStates.size() << "\"";
    if(writer.getFileVersion() > 1) {
        writer.Stream() << ">\n";
        writer.beginCharStream() << '\n' << getCameraSettings();
        writer.endCharStream() << '\n' << writer.ind() << "</Camera>\n";
    } else {
        writer.Stream() << " settings=\"" 
            << encodeAttribute(getCameraSettings()) << "\"/>\n";
    }
    if(cameraInfo.size()>1) {
        for(size_t i=1; i<cameraInfo.size(); ++i) {
            auto &info = cameraInfo[i];
            writer.Stream() << writer.ind() << "<CameraExtra id=\""
                << info.id << "\" binding=\"" << info.binding << "\">\n";
            writer.beginCharStream() << '\n' << getCameraSettings(&info.settings);
            writer.endCharStream() << '\n' << writer.ind() << "</CameraExtra>\n";
        }
    }
    d->_savedViews = std::move(cameraInfo);

    // A view saves into a string that is embedded in GuiDocument.xml and
    // replayed from memory on restore (see slotFinishRestoreDocument), so a
    // view property cannot use the writer's separate-file channel — there is
    // no zip on either side of that string. Force the inline XML form, which
    // App::PropertyFileIncluded answers with base64 content the memory reader
    // can restore.
    //
    // Included files are the exception: the document's blob store has already
    // written their content as its own archive entries (the save-time collect
    // pass reaches views for exactly this reason), so passing the schema on
    // lets those properties store a hash instead of a copy of the file.
    Base::StringWriter stringWriter;
    stringWriter.setForceXML(4);
    stringWriter.setSchemaVersion(writer.getSchemaVersion());
    for (auto view : view3Ds) {
        // The name is the view's identity across the save; the id only
        // correlates this file's own <Camera>/<View3D> entries, and comes
        // from a counter the next session starts over.
        writer.Stream() << writer.ind() << "<View3D id=\"" << view->getID()
            << "\" name=\"" << encodeAttribute(view->getPersistentName()) << "\">";
        stringWriter.clear();
        view->Save(stringWriter);
        writer.beginCharStream() << '\n' << stringWriter.getString();
        writer.endCharStream() << '\n' << writer.ind() << "</View3D>\n";
    }

    for (const auto &layout : areaLayouts) {
        writer.Stream() << writer.ind() << "<ViewArea layout=\""
            << encodeAttribute(layout.first) << "\"";
        if (!layout.second.empty())
            writer.Stream() << " maximized=\""
                << encodeAttribute(layout.second) << "\"";
        writer.Stream() << "/>\n";
    }

    for (const auto &entry : taskStates) {
        writer.Stream() << writer.ind() << "<ViewTaskState view=\""
            << encodeAttribute(entry.first) << "\" place=\""
            << encodeAttribute(entry.second.place) << "\" mode=\""
            << encodeAttribute(entry.second.mode) << "\" side=\""
            << encodeAttribute(entry.second.side) << "\" size=\""
            << entry.second.size << "\"/>\n";
    }
    d->_viewTaskStates = taskStates;

    writer.decInd(); // indentation for camera settings

    writer.Stream() << "</Document>\n";
}

void Document::exportObjects(const std::vector<App::DocumentObject*>& obj, Base::Writer& writer)
{
    flushDeferredRestore();
    writer.Stream() << "<?xml version='1.0' encoding='utf-8'?>\n";
    writer.Stream() << "<Document SchemaVersion=\"" << FC_GUI_SCHEMA_VER << "\">\n";

    std::map<const App::DocumentObject*,ViewProvider*> views;
    for (const auto & it : obj) {
        Document* doc = Application::Instance->getDocument(it->getDocument());
        if (doc) {
            ViewProvider* vp = doc->getViewProvider(it);
            if (vp) views[it] = vp;
        }
    }

    // writing the view provider names itself
    writer.incInd(); // indentation for 'ViewProviderData Count'
    writer.Stream() << writer.ind() << "<ViewProviderData Count=\""
                    << views.size() <<"\">\n";

    writer.incInd(); // indentation for 'ViewProvider name'
    std::map<const App::DocumentObject*,ViewProvider*>::const_iterator jt;
    for (jt = views.begin(); jt != views.end(); ++jt)
        writeObject(writer,jt->first, jt->second);

    writer.decInd(); // indentation for 'ViewProvider name'
    writer.Stream() << writer.ind() << "</ViewProviderData>\n";
    writer.decInd();  // indentation for 'ViewProviderData Count'
    writer.incInd(); // indentation for camera settings
    writer.Stream() << writer.ind() << "<Camera settings=\"\"/>\n";
    writer.decInd(); // indentation for camera settings
    writer.Stream() << "</Document>\n";
}

void Document::importObjects(const std::vector<App::DocumentObject*>& obj, Base::Reader& reader,
                             const std::map<std::string, std::string>& nameMapping)
{
    flushDeferredRestore();
    // We must create an XML parser to read from the input stream
    Base::XMLReader xmlReader(reader);
    xmlReader.readElement("Document");
    long scheme = xmlReader.getAttributeAsInteger("SchemaVersion");
    // Imported objects come out of someone else's document, and its version
    // is what says how to read their colours (Base::alphaIsOpacity).
    if (auto parent = reader.getParent())
        xmlReader.ProgramVersion = parent->ProgramVersion;

    // At this stage all the document objects and their associated view providers exist.
    // Now we must restore the properties of the view providers only.
    //
    // SchemeVersion "1"
    if (scheme == 1) {
        // read the viewproviders itself
        xmlReader.readElement("ViewProviderData");
        int Cnt = xmlReader.getAttributeAsInteger("Count");
        auto it = obj.begin();
        for (int i=0;i<Cnt&&it!=obj.end();++i,++it) {
            // The stored name usually doesn't match with the current name anymore
            // thus we try to match by type. This should work because the order of
            // objects should not have changed
            xmlReader.readElement("ViewProvider");
            std::string name = xmlReader.getAttribute("name");
            auto jt = nameMapping.find(name);
            if (jt != nameMapping.end())
                name = jt->second;
            bool expanded = false;
            if (xmlReader.hasAttribute("expanded")) {
                const char* attr = xmlReader.getAttribute("expanded");
                if (strcmp(attr,"1") == 0) {
                    expanded = true;
                }
            }
            Gui::ViewProvider* pObj = this->getViewProviderByName(name.c_str());
            if (pObj) {
                pObj->setStatus(Gui::isRestoring,true);
                auto vpd = Base::freecad_dynamic_cast<ViewProviderDocumentObject>(pObj);
                if(vpd) vpd->startRestoring();
                pObj->Restore(xmlReader);
                if (expanded && vpd)
                    this->signalExpandObject(*vpd, TreeItemMode::ExpandItem,0,0);
            }
            xmlReader.readEndElement("ViewProvider");
            if (it == obj.end())
                break;
        }
        xmlReader.readEndElement("ViewProviderData");
    }

    xmlReader.readEndElement("Document");

    // In the file GuiDocument.xml new data files might be added
    if (!xmlReader.getFilenames().empty())
        xmlReader.readFiles();
}

void Document::slotFinishImportObjects(const std::vector<App::DocumentObject*> &objs) {
    // Refresh ViewProviderDocumentObject isShowable status. Since it is
    // calculated based on parent status, so must call it reverse dependency
    // order.
    auto sorted = App::Document::getDependencyList(objs,App::Document::DepSort);
    for (auto rit=sorted.rbegin(); rit!=sorted.rend(); ++rit) {
        auto obj = *rit;
        if(obj->getDocument() != d->_pcDocument)
            continue;
        auto vpd = Base::freecad_dynamic_cast<ViewProviderDocumentObject>(getViewProvider(*rit));
        if(vpd) {
            vpd->isShowable(true);
            vpd->updateChildren(false);
            // The 3D side of the same reconciliation. A load creates the
            // view providers in its own order, and each claims its 3D
            // children as it is created (slotNewObject), so a parent made
            // before a child built its child group without it -- and
            // nothing re-ran it once the child existed: the child stayed
            // at the top level of the scene, out of its container, and a
            // Link to the container showed an empty copy. The call caches
            // only the children that had a view provider, so it redoes
            // exactly what was missed and is a compare otherwise.
            handleChildren3D(vpd);
        }
    }
}

void Document::addRootObjectsToGroup(const std::vector<App::DocumentObject*>& objs, App::DocumentObject* grp)
{
    if (!grp)
        return;
    auto grpExt = grp->getExtensionByType<App::GroupExtension>(true);
    if (!grpExt)
        return;

    auto geoGrp = grp->getExtensionByType<App::GeoFeatureGroupExtension>(true);
    if (!geoGrp) {
        if (auto geoGrpObj = App::GeoFeatureGroupExtension::getGroupOfObject(grp))
            geoGrp = geoGrpObj->getExtensionByType<App::GeoFeatureGroupExtension>(true);
    }

    std::vector<App::DocumentObject *> geoNewObjects;
    std::vector<App::DocumentObject *> grpNewObjects;
    std::set<App::DocumentObject *> objSet;

    for (auto obj : objs) {
        if (!obj || !objSet.insert(obj).second)
            continue;
        if (geoGrp) {
            if (!App::GeoFeatureGroupExtension::getGroupOfObject(obj))
                geoNewObjects.push_back(obj);
        }
        if (grpExt == geoGrp)
            continue;

        if (auto vp = Base::freecad_dynamic_cast<ViewProviderDocumentObject>(
                    Application::Instance->getViewProvider(obj)))
        {
            if (vp->claimedBy().empty())
                grpNewObjects.push_back(obj);
        }
    }

    if (geoGrp)
        geoGrp->addObjects(geoNewObjects);
    grpExt->addObjects(grpNewObjects);
}

View3DInventor *Document::createView3D()
{
    // Not for a document on its way out: its views are being closed, and
    // what one of them runs as it goes -- a macro's focusChanged slot asking
    // Gui.activeView(), which makes a 3D view when none is active -- made a
    // new one, which outlived the document and drew from freed memory
    // later (register 662)
    if (d->_isClosing)
        return nullptr;
    std::list<MDIView*> theViews =
        this->getMDIViewsOfType(View3DInventor::getClassTypeId());
    {

        QtGLWidget* shareWidget = nullptr;
        // VBO rendering doesn't work correctly when we don't share the OpenGL widgets
        if (!theViews.empty()) {
            auto firstView = static_cast<View3DInventor*>(theViews.front());
            shareWidget = qobject_cast<QtGLWidget*>(firstView->getViewer()->getGLWidget());

            const char *ppReturn = nullptr;
            firstView->onMsg("GetCamera",&ppReturn);
            saveCameraSettings(ppReturn);
        }

        auto view3D = new View3DInventor(this, getMainWindow(), shareWidget);
        // A window opened while a session runs shows it too
        // (docs/ThinClient.md 8.11) -- a shared one.
        for (auto &s : d->_editSessions) {
            if (s->viewProvider && s->viewer && view3D->getViewer()
                    && s->root && s->root->isShared())
                view3D->getViewer()->joinEditing(s->viewProvider, s->root.get());
        }

        // Views can now have independent draw styles (i.e. override modes)
        //
        // if (!theViews.empty()) {
        //     auto firstView = static_cast<View3DInventor*>(theViews.front());
        //     std::string overrideMode = firstView->getViewer()->getOverrideMode();
        //     view3D->getViewer()->setOverrideMode(overrideMode);
        // }

        // In the document's order, as the first view has them (see
        // getViewProvidersInOrder())
        for (auto vp : getViewProvidersInOrder())
            view3D->getViewer()->addViewProvider(vp);
        std::map<std::string,ViewProvider*>::const_iterator It2;
        for (It2=d->_ViewProviderMapAnnotation.begin();It2!=d->_ViewProviderMapAnnotation.end();++It2) {
            view3D->getViewer()->addViewProvider(It2->second);
        }

        const char* name = getDocument()->Label.getValue();
        QString title = QStringLiteral("%1 : %2[*]")
            .arg(QString::fromUtf8(name)).arg(d->_iWinCount++);

        view3D->setWindowTitle(title);
        view3D->setWindowModified(this->isModified());
        view3D->resize(400, 300);

        if (!cameraSettings.empty()) {
            const char *ppReturn = nullptr;
            view3D->onMsg(cameraSettings.c_str(),&ppReturn);
        }
        else if (ViewParams::getDefaultDrawStyle() != 0) {
            if (auto mode = drawStyleNameFromIndex(ViewParams::getDefaultDrawStyle()))
                view3D->getViewer()->setOverrideMode(mode);
        }

        setModified(false);
        ViewProviderShaderBinding::onViewCreated(getDocument());
        return view3D;
    }
}

MDIView *Document::createView(const Base::Type& typeId)
{
    if (!typeId.isDerivedFrom(MDIView::getClassTypeId()))
        return nullptr;

    if (typeId == View3DInventor::getClassTypeId()) {
        // An additional view of a document that already shows one is
        // placed by the DocView policy (a split by default); the first
        // view is the Document category (a tab by default). See
        // docs/ViewPlacement.md.
        bool additional = !getMDIViews().empty();
        auto view3D = createView3D();
        if (!view3D)
            return nullptr;
        ViewPlacement::place(view3D,
                additional ? ViewPlacement::Category::DocView
                           : ViewPlacement::Category::Document, this);
        return view3D;
    }
    return nullptr;
}

std::string Document::objectViewToken(const MDIView *view) const
{
    // What the layouts name such a view by (see Document::Save)
    auto obj = objectOfView(view);
    if (!obj)
        return {};
    return std::string("O:") + obj->getNameInDocument();
}

App::DocumentObject *Document::objectOfView(const MDIView *view) const
{
    // An object view carries its object's name as its widget's
    // (MDIViewPage::setDocumentObject), and the object's view provider
    // answers with it.
    if (!view)
        return nullptr;
    QByteArray objName = view->objectName().toUtf8();
    if (objName.isEmpty())
        return nullptr;
    auto obj = getDocument()->getObject(objName.constData());
    if (!obj)
        return nullptr;
    auto vp = getViewProvider(obj);
    if (!vp || vp->getMDIView() != view)
        return nullptr;
    return obj;
}

const Document::ViewTaskState *Document::savedViewTaskState(const MDIView *view) const
{
    if (d->_viewTaskStates.empty())
        return nullptr;
    auto it = d->_viewTaskStates.find(objectViewToken(view));
    return it == d->_viewTaskStates.end() ? nullptr : &it->second;
}

Gui::MDIView* Document::cloneView(Gui::MDIView* oldview, bool transferEdit)
{
    if (!oldview)
        return nullptr;

    if (oldview->is<View3DInventor>()) {
        auto view3D = new View3DInventor(this, getMainWindow());

        auto firstView = static_cast<View3DInventor*>(oldview);
        std::string overrideMode = firstView->getViewer()->getOverrideMode();
        view3D->getViewer()->setOverrideMode(overrideMode);

        view3D->getViewer()->setAxisCross(firstView->getViewer()->hasAxisCross());

        // In the document's order, as the first view has them (see
        // getViewProvidersInOrder())
        for (auto vp : getViewProvidersInOrder())
            view3D->getViewer()->addViewProvider(vp);
        std::map<std::string,ViewProvider*>::const_iterator It2;
        for (It2=d->_ViewProviderMapAnnotation.begin();It2!=d->_ViewProviderMapAnnotation.end();++It2) {
            view3D->getViewer()->addViewProvider(It2->second);
        }

        view3D->setWindowTitle(oldview->windowTitle());
        view3D->setWindowModified(oldview->isWindowModified());
        view3D->setWindowIcon(oldview->windowIcon());
        view3D->resize(oldview->size());

        // View provider editing: callers REPLACING the original view
        // move the active edit to the clone; a split keeping both
        // (ViewArea::cloneChildFor) leaves it where the user works --
        // the fresh cell must not steal the dragger out from under an
        // ongoing edit.
        EditSession *s = transferEdit ? d->sessionOf(firstView->getViewer()) : nullptr;
        if (s && s->viewProvider) {
            firstView->getViewer()->resetEditingViewProvider();
            view3D->getViewer()->setEditingViewProvider(s->viewProvider, s->mode);
            if (s->viewer == firstView->getViewer())
                s->viewer = view3D->getViewer();
        }

        ViewProviderShaderBinding::onViewCreated(getDocument());
        return view3D;
    }

    return nullptr;
}

const char *Document::getCameraSettings(const std::string *settings) const {
    if(!settings)
        settings = &cameraSettings;
    return settings->size()>10?settings->c_str()+10:settings->c_str();
}

bool Document::saveCameraSettings(const char *settings, std::string *dst) const {
    if(!settings)
        return false;

    if(!dst)
        dst = &cameraSettings;

    // skip starting comment lines
    bool skipping = false;
    char c = *settings;
    for(;c;c=*(++settings)) {
        if(skipping) {
            if(c == '\n')
                skipping = false;
        } else if(c == '#')
            skipping = true;
        else if(!std::isspace(static_cast<unsigned char>(c)))
            break;
    }

    if(!c)
        return false;

    *dst = std::string("SetCamera ") + settings;
    return true;
}

void Document::attachView(Gui::BaseView* pcView, bool bPassiv)
{
    if (!bPassiv)
        d->baseViews.push_back(pcView);
    else
        d->passiveViews.push_back(pcView);
    signalAttachView(*pcView, bPassiv);
    Application::Instance->signalAttachView(*pcView, bPassiv);
}

void Document::detachView(Gui::BaseView* pcView, bool bPassiv)
{
    if (bPassiv) {
        if (find(d->passiveViews.begin(),d->passiveViews.end(),pcView)
            != d->passiveViews.end())
        {
            signalDetachView(*pcView, true);
            Application::Instance->signalDetachView(*pcView, true);
            d->passiveViews.remove(pcView);
        }
    }
    else {
        if (find(d->baseViews.begin(),d->baseViews.end(),pcView)
            != d->baseViews.end())
        {
            signalDetachView(*pcView, false);
            Application::Instance->signalDetachView(*pcView, false);
            d->baseViews.remove(pcView);
        }

        // last view?
        if (d->baseViews.empty()) {
            // decouple a passive view
            std::list<Gui::BaseView*>::iterator it = d->passiveViews.begin();
            while (it != d->passiveViews.end()) {
                (*it)->setDocument(nullptr);
                it = d->passiveViews.begin();
            }

            // is already closing the document, and is not linked by other documents
            if (!d->_isClosing &&
                App::PropertyXLink::getDocumentInList(getDocument()).empty())
            {
                d->_pcAppWnd->onLastWindowClosed(this);
            }
        }
    }
}

void Document::onUpdate()
{
#ifdef FC_LOGUPDATECHAIN
    Base::Console().Log("Acti: Gui::Document::onUpdate()");
#endif

    std::list<Gui::BaseView*>::iterator it;

    for (it = d->baseViews.begin();it != d->baseViews.end();++it) {
        (*it)->onUpdate();
    }

    for (it = d->passiveViews.begin();it != d->passiveViews.end();++it) {
        (*it)->onUpdate();
    }
}

void Document::onRelabel()
{
#ifdef FC_LOGUPDATECHAIN
    Base::Console().Log("Acti: Gui::Document::onRelabel()");
#endif

    std::list<Gui::BaseView*>::iterator it;

    for (it = d->baseViews.begin();it != d->baseViews.end();++it) {
        (*it)->onRelabel(this);
    }

    for (it = d->passiveViews.begin();it != d->passiveViews.end();++it) {
        (*it)->onRelabel(this);
    }

    d->connectChangeDocumentBlocker.unblock();
}

bool Document::isLastView()
{
    if (d->baseViews.size() <= 1)
        return true;
    return false;
}

/**
 *  This method checks if the document can be closed. It checks on
 *  the save state of the document and is able to abort the closing.
 */
namespace {
/** Closing `closing`, the last document with a window, leaves those that
 * have none open with nothing that shows them -- a branch served in a
 * document of its own (docs/TransactionLogJournal.md sec 32.23) is one. Say so and
 * offer to show them (ruled 2026-10-15). False when the close is cancelled.
 * A version pins show, and a temporary document, are no such: they go with
 * what holds them.
 */
bool offerHiddenDocuments(Gui::Document* closing)
{
    std::vector<std::string> hidden;
    QStringList labels;
    for (auto adoc : App::GetApplication().getDocuments()) {
        auto gdoc = Application::Instance->getDocument(adoc);
        if (!gdoc || gdoc == closing || adoc->testStatus(App::Document::TempDoc)
                || adoc->testStatus(App::Document::FrozenVersion))
            continue;
        if (!gdoc->getMDIViews().empty())
            return true;   // another has a window: this is not the last
        hidden.emplace_back(adoc->getName());
        labels << QString::fromUtf8(adoc->Label.getValue());
    }
    if (hidden.empty())
        return true;
    const QString name = QString::fromUtf8(closing->getDocument()->Label.getValue());
    const QString list = labels.join(QStringLiteral(", "));
    const QString text = hidden.size() == 1
        ? QObject::tr("Closing %1 leaves a document open with no window: %2. It stays open, "
                      "and served if it is, with nothing that shows it.")
              .arg(name, list)
        : QObject::tr("Closing %1 leaves %2 documents open with no window: %3. They stay open, "
                      "and served if they are, with nothing that shows them.")
              .arg(name)
              .arg(hidden.size())
              .arg(list);
    QMessageBox box(QMessageBox::Warning, QObject::tr("Documents with no window"), text,
                    QMessageBox::Cancel, getMainWindow());
    box.setObjectName(QStringLiteral("HiddenDocuments"));
    QPushButton* show = box.addButton(QObject::tr("Show Them"), QMessageBox::AcceptRole);
    show->setObjectName(QStringLiteral("HiddenDocumentsShow"));
    QPushButton* leave = box.addButton(QObject::tr("Leave Hidden"), QMessageBox::DestructiveRole);
    leave->setObjectName(QStringLiteral("HiddenDocumentsLeave"));
    box.setDefaultButton(show);
    box.exec();
    if (box.clickedButton() == show) {
        // After the close: each that is still there gets a window
        QTimer::singleShot(0, getMainWindow(), [hidden]() {
            for (const auto& name : hidden) {
                App::Document* adoc = App::GetApplication().getDocument(name.c_str());
                Gui::Document* gdoc = adoc ? Application::Instance->getDocument(adoc) : nullptr;
                if (gdoc && gdoc->getMDIViews().empty())
                    gdoc->createView(View3DInventor::getClassTypeId());
            }
        });
        return true;
    }
    return box.clickedButton() == leave;
}
}   // namespace

bool Document::confirmLostInPart(const QStringList& labels)
{
    QMessageBox box(QMessageBox::Question, QObject::tr("Document not saved"),
                    QObject::tr("This was changed and is open in part only, for the links to it. A "
                                "document open in part cannot be saved, and the changes are lost "
                                "when it is closed. Do you want to cancel closing?")
                        + QStringLiteral("\n\n") + labels.join(QLatin1Char('\n')),
                    QMessageBox::Discard | QMessageBox::Cancel, getMainWindow());
    box.setTextFormat(Qt::PlainText);
    box.setDefaultButton(QMessageBox::Cancel);
    return box.exec() == QMessageBox::Discard;
}

bool Document::canClose (bool checkModify, bool checkLink)
{
    if (d->_isClosing)
        return true;
    if (!getDocument()->isClosable()) {
        QMessageBox::warning(getActiveView(),
            QObject::tr("Document not closable"),
            QObject::tr("The document is not closable for the moment."));
        return false;
    }
    //else if (!Gui::Control().isAllowedAlterDocument()) {
    //    std::string name = Gui::Control().activeDialog()->getDocumentName();
    //    if (name == this->getDocument()->getName()) {
    //        QMessageBox::warning(getActiveView(),
    //            QObject::tr("Document not closable"),
    //            QObject::tr("The document is in editing mode and thus cannot be closed for the moment.\n"
    //                        "You either have to finish or cancel the editing in the task panel."));
    //        Gui::TaskView::TaskDialog* dlg = Gui::Control().activeDialog();
    //        if (dlg) Gui::Control().showDialog(dlg);
    //        return false;
    //    }
    //}

    if (checkLink && !App::PropertyXLink::getDocumentInList(getDocument()).empty())
        return true;

    if (getDocument()->testStatus(App::Document::TempDoc))
        return true;

    if (getDocument()->testStatus(App::Document::TempDoc))
        return true;

    bool ok = true;
    if (checkModify && getDocument()->testStatus(App::Document::PartialDoc)
            && getDocument()->isChanged()) {
        ok = confirmLostInPart({QString::fromUtf8(getDocument()->Label.getValue())});
    }
    else if (checkModify && hasChangesToSave()) {
        const QByteArray called = nameInQuestions().toUtf8();
        const char *docName = called.constData();
        int res = getMainWindow()->confirmSave(docName, getActiveView());
        switch (res)
        {
        case MainWindow::ConfirmSaveResult::Cancel:
            ok = false;
            break;
        case MainWindow::ConfirmSaveResult::SaveAll:
        case MainWindow::ConfirmSaveResult::Save:
            {
                App::SaveTrigger trigger("close-confirm");
                ok = saveToClose();
            }
            if (!ok) {
                int ret = QMessageBox::question(
                    getActiveView(),
                    QObject::tr("Document not saved"),
                    QObject::tr("The document%1 could not be saved. Do you want to cancel closing it?")
                    .arg(docName?(QString::fromUtf8(" ")+QString::fromUtf8(docName)):QString()),
                    QMessageBox::Discard | QMessageBox::Cancel,
                    QMessageBox::Cancel);
                if (ret == QMessageBox::Discard)
                    ok = true;
            }
            break;
        case MainWindow::ConfirmSaveResult::DiscardAll:
        case MainWindow::ConfirmSaveResult::Discard:
            ok = true;
            break;
        }
    }

    // A close asked for by itself, of a document with a window: what it
    // leaves with none is said (not when everything closes)
    if (ok && checkModify && !getMDIViews().empty() && !getMainWindow()->isClosingAll())
        ok = offerHiddenDocuments(this);

    if (ok) {
        // If a task dialog is open that doesn't allow other commands to modify
        // the document it must be closed by resetting the edit mode of the
        // corresponding view provider.
        if (!Gui::Control().isAllowedAlterDocument()) {
            std::string name = Gui::Control().activeDialog()->getDocumentName();
            if (name == this->getDocument()->getName()) {
                // getInEdit() only checks if the currently active MDI view is
                // a 3D view and that it is in edit mode. However, when closing a
                // document then the edit mode must be reset independent of the
                // active view.
                if (!d->_editSessions.empty())
                    this->_resetEdit();
            }
        }
    }

    return ok;
}

const std::list<BaseView*> &Document::getViews() const {
    return d->baseViews;
}

std::list<MDIView*> Document::getMDIViews() const
{
    std::list<MDIView*> views;
    for (std::list<BaseView*>::const_iterator it = d->baseViews.begin();
         it != d->baseViews.end(); ++it) {
        auto view = dynamic_cast<MDIView*>(*it);
        if (view)
            views.push_back(view);
    }

    return views;
}

BaseView *Document::getViewByID(int id) const
{
    for (auto view : d->baseViews) {
        if (view->getID() == id)
            return view;
    }
    return nullptr;
}

std::string Document::uniqueViewName(const Gui::BaseView *except) const
{
    std::set<std::string> taken;
    for (auto view : d->baseViews) {
        if (view != except) {
            taken.insert(view->getPersistentName());
        }
    }
    for (auto view : d->passiveViews) {
        if (view != except) {
            taken.insert(view->getPersistentName());
        }
    }
    for (int n = 1;; ++n) {
        std::string name = "View" + std::to_string(n);
        if (taken.find(name) == taken.end()) {
            return name;
        }
    }
}

std::list<MDIView*> Document::getMDIViewsOfType(const Base::Type& typeId) const
{
    std::list<MDIView*> views;
    for (std::list<BaseView*>::const_iterator it = d->baseViews.begin();
         it != d->baseViews.end(); ++it) {
        auto view = dynamic_cast<MDIView*>(*it);
        if (view && view->isDerivedFrom(typeId))
            views.push_back(view);
    }

    return views;
}

/// send messages to the active view
bool Document::sendMsgToViews(const char* pMsg)
{
    std::list<Gui::BaseView*>::iterator it;
    const char** pReturnIgnore=nullptr;

    for (it = d->baseViews.begin();it != d->baseViews.end();++it) {
        if ((*it)->onMsg(pMsg,pReturnIgnore)) {
            return true;
        }
    }

    for (it = d->passiveViews.begin();it != d->passiveViews.end();++it) {
        if ((*it)->onMsg(pMsg,pReturnIgnore)) {
            return true;
        }
    }

    return false;
}

bool Document::sendMsgToFirstView(const Base::Type& typeId, const char* pMsg, const char** ppReturn)
{
    // first try the active view
    Gui::MDIView* view = getActiveView();
    if (view && view->isDerivedFrom(typeId)) {
        if (view->onMsg(pMsg, ppReturn))
            return true;
    }

    // now try the other views
    std::list<Gui::MDIView*> views = getMDIViewsOfType(typeId);
    for (const auto & it : views) {
        if ((it != view) && it->onMsg(pMsg, ppReturn)) {
            return true;
        }
    }

    return false;
}

/// Getter for the active view
MDIView* Document::getActiveView() const
{
    // get the main window's active view
    MDIView* active = getMainWindow()->activeWindow();

    // get all MDI views of the document
    std::list<MDIView*> mdis = getMDIViews();

    // check whether the active view is part of this document
    bool ok=false;
    for (const auto & mdi : mdis) {
        if (mdi == active) {
            ok = true;
            break;
        }
    }

    if (ok)
        return active;

    // the active view is not part of this document, just use the last view
    const auto &windows = Gui::getMainWindow()->windows();
    for(auto rit=mdis.rbegin();rit!=mdis.rend();++rit) {
        // Some view is removed from window list for some reason, e.g. TechDraw
        // hidden page has view but not in the list. By right, the view will
        // self delete, but not the case for TechDraw, especially during
        // document restore.
        //
        // A container (Gui::ViewArea) is made after the view it holds, so
        // it is the one found here, and it answers with the view in its
        // active cell: the caller is after a view to work in.
        if(windows.contains(*rit) || (*rit)->isDerivedFrom(View3DInventor::getClassTypeId()))
            return (*rit)->activeSubView();
    }
    return nullptr;
}

MDIView *Document::setActiveView(ViewProviderDocumentObject *vp, Base::Type typeId)
{
    MDIView *view = nullptr;
    if (!vp) {
        view = getActiveView();
    }
    else {
        view = vp->getMDIView();
        // An object of a view of its own whose view is closed: that view
        // opened, not a 3D view raised (a TechDraw page's, entry 217). Not
        // from inside a client's view, which no desktop path opens (below).
        if (!view && vp->hasOwnView() && typeId.isBad() && !ViewerContext::current()) {
            view = vp->getOrCreateMDIView();
        }
        if (!view) {
            auto obj = vp->getObject();
            if (!obj) {
                view = getActiveView();
            }
            else {
                auto linked = obj->getLinkedObject(true);
                if (linked!=obj) {
                    auto vpLinked = dynamic_cast<ViewProviderDocumentObject*>(
                                Application::Instance->getViewProvider(linked));
                    if (vpLinked)
                        view = vpLinked->getMDIView();
                }

                if (!view && typeId.isBad()) {
                    MDIView* active = getActiveView();
                    if (active && active->containsViewProvider(vp))
                        view = active;
                    else
                        typeId = View3DInventor::getClassTypeId();
                }
            }
        }
    }

    if (!view || (!typeId.isBad() && !view->isDerivedFrom(typeId))) {
        view = nullptr;
        for (auto *v : d->baseViews) {
            if (v->isDerivedFrom(MDIView::getClassTypeId()) &&
               (typeId.isBad() || v->isDerivedFrom(typeId))) {
                view = static_cast<MDIView*>(v);
                break;
            }
        }
    }

    // Asked from inside a client's view (ViewerScope), which no desktop path
    // opens: the window that is active is the browser's, so no 3D view is
    // created for the document and none is raised -- as setEdit does not.
    // Building a PartDesign Body's context menu for a browser asks here,
    // and opened a GL window on the serving desktop (docs/ThinClient.md
    // sec 8.11b).
    const bool remote = ViewerContext::current() != nullptr;

    if (!view && !typeId.isBad() && !remote)
        view = createView(typeId);

    if (view && !remote)
        getMainWindow()->setActiveWindow(view);

    return view;
}

/**
 * @brief Document::setActiveWindow
 * If this document is active and the view is part of it then it will be
 * activated. If the document is not active of the view is already active
 * nothing is done.
 * @param view
 */
void Document::setActiveWindow(Gui::MDIView* view)
{
    if (!view || view->getGuiDocument() != this)
        return;

    // get the main window's active view
    MDIView* active = getMainWindow()->activeWindow();

    // view is already active
    if (active == view)
        return;

    // this document is not active
    if (Application::Instance->activeDocument() != this)
        return;

    getMainWindow()->setActiveWindow(view);
}

Gui::MDIView* Document::getViewOfNode(SoNode* node) const
{
    for(auto v : getViews()) {
        auto view = Base::freecad_dynamic_cast<View3DInventor>(v);
        if (view && view->getViewer()->searchNode(node))
            return view;
    }

    return nullptr;
}

Gui::MDIView* Document::getViewOfViewProvider(const Gui::ViewProvider* vp) const
{
    return getViewOfNode(vp->getRoot());
}

Gui::MDIView* Document::getEditingViewOfViewProvider(Gui::ViewProvider* vp) const
{
    (void)vp;
    return getEditingView();
}

Gui::MDIView* Document::getEditingView() const
{
    for (auto v : getViews()) {
        auto view = Base::freecad_dynamic_cast<View3DInventor>(v);
        // there is only one 3d view which is in edit mode
        if (view && view->getViewer()->isEditingViewProvider())
            return view;
    }

    return nullptr;
}

//--------------------------------------------------------------------------
// UNDO REDO transaction handling
//--------------------------------------------------------------------------
/** Open a new Undo transaction on the active document
 *  This method opens a new UNDO transaction on the active document. This transaction
 *  will later appear in the UNDO/REDO dialog with the name of the command. If the user
 *  recall the transaction everything changed on the document between OpenCommand() and
 *  CommitCommand will be undone (or redone). You can use an alternative name for the
 *  operation default is the command name.
 *  @see CommitCommand(),AbortCommand()
 */
void Document::openCommand(const char* sName)
{
    getDocument()->openTransaction(sName);
}

void Document::commitCommand()
{
    getDocument()->commitTransaction();
}

void Document::abortCommand()
{
    getDocument()->abortTransaction();
}

bool Document::hasPendingCommand() const
{
    // An implicit transaction is no command: whoever asks opens one of their
    // own where none is, and a write on the way there -- a FEM panel's tint on
    // the faces its constraint is on -- kept them from it (register 1192)
    return getDocument()->hasPendingTransaction() && !getDocument()->isPendingTransactionImplicit();
}

/// Get a string vector with the 'Undo' actions
std::vector<std::string> Document::getUndoVector() const
{
    return getDocument()->getAvailableUndoNames();
}

/// Get a string vector with the 'Redo' actions
std::vector<std::string> Document::getRedoVector() const
{
    return getDocument()->getAvailableRedoNames();
}

void Document::groupedTransactions(bool undo, int iSteps,
                                   std::set<App::Document*>& prompts,
                                   std::map<App::Document*, int>& dmap) const
{
    std::vector<int> ids;
    for (int i=0;i<iSteps;i++) {
        int id = getDocument()->getTransactionID(undo,i);
        if(!id) break;
        ids.push_back(id);
    }
    for(auto doc : App::GetApplication().getDocuments()) {
        // Nor a temporary document, a workspace of the program's or a
        // script's: nothing of it is the user's to take back, and it is not
        // shown, so there is no asking about it (register 1074)
        if(doc == getDocument() || doc->testStatus(App::Document::TempDoc))
            continue;
        for(auto id : ids) {
            int steps = undo?doc->getAvailableUndos(id):doc->getAvailableRedos(id);
            if(!steps) continue;
            int &currentSteps = dmap[doc];
            if(currentSteps+1 != steps)
                prompts.insert(doc);
            if(currentSteps < steps)
                currentSteps = steps;
        }
    }
}

bool Document::undoRedoWouldPrompt(bool undo, int iSteps) const
{
    if (iSteps <= 0)
        return false;
    std::set<App::Document*> prompts;
    std::map<App::Document*,int> dmap;
    groupedTransactions(undo, iSteps, prompts, dmap);
    return !prompts.empty();
}

bool Document::checkTransactionID(bool undo, int iSteps) {
    if(!iSteps)
        return false;

    std::set<App::Document*> prompts;
    std::map<App::Document*,int> dmap;
    groupedTransactions(undo, iSteps, prompts, dmap);
    if(!prompts.empty()) {
        std::ostringstream str;
        int i=0;
        for(auto doc : prompts) {
            if(i++==5) {
                str << "...\n";
                break;
            }
            str << "    " << doc->getName() << "\n";
        }
        int ret = QMessageBox::warning(getMainWindow(),
                    undo?QObject::tr("Undo"):QObject::tr("Redo"),
                    QStringLiteral("%1,\n%2%3")
                        .arg(QObject::tr(
                            "There are grouped transactions in the following documents with "
                            "other preceding transactions"))
                        .arg(QString::fromUtf8(str.str().c_str()))
                        .arg(QObject::tr("Choose 'Yes' to roll back all preceding transactions.\n"
                                         "Choose 'No' to roll back in the active document only.\n"
                                         "Choose 'Abort' to abort")),
                    QMessageBox::Yes|QMessageBox::No|QMessageBox::Abort, QMessageBox::Yes);
        if (ret == QMessageBox::Abort)
            return false;
        if (ret == QMessageBox::No)
            return true;
    }
    for(auto &v : dmap) {
        for(int i=0;i<v.second;++i) {
            if(undo)
                v.first->undo();
            else
                v.first->redo();
        }
    }
    return true;
}

bool Document::isPerformingTransaction() const {
    return d->_isTransacting;
}

/// Whether the view provider in edit takes an undo or redo of \a doc as
/// its own (ViewProvider::undoRedoInEdit): \a doc's edit, else the edit of an
/// object of \a doc through a link in another document, or the edit in one of
/// \a others, the documents that take a step of theirs along -- a transaction
/// may span documents. An edit in any other is not asked: it took the undo of
/// a document it has nothing to do with (register 1123).
static bool undoRedoInEdit(Gui::Document* doc, bool redo,
                           const std::map<App::Document*, int>& others)
{
    Gui::Document* editDoc = Application::Instance->isInEdit(doc)
        ? doc
        : Application::Instance->editDocument([&others, doc](Gui::Document* d) {
              auto vp = freecad_cast<ViewProviderDocumentObject*>(d->getInEdit());
              return others.count(d->getDocument()) != 0
                  || (vp && vp->getObject()
                      && vp->getObject()->getDocument() == doc->getDocument());
          });
    ViewProvider* vp = editDoc ? editDoc->getInEdit() : nullptr;
    return vp && vp->undoRedoInEdit(redo);
}

int Document::takeSteps(bool undo, int iSteps, int skipped)
{
    Base::FlagToggler<> flag(d->_isTransacting);

    Gui::Selection().clearCompleteSelection();

    const auto kind = undo ? App::TransactionGuard::Undo : App::TransactionGuard::Redo;
    int taken = 0;
    // Past a step that was refused (sec 33.11) there is no run of grouped
    // transactions to ask about: the step taken is one of this document's,
    // picked by the user. Asked before the run's guard is up: the other
    // documents' steps are taken in there, with their own guards, and a
    // step of theirs that goes through the log recomputes.
    if (!skipped && !checkTransactionID(undo, iSteps))
        return -1;
    {
        // One guard for the run, let go of around a step that goes through
        // the log (docs/TransactionLogJournal.md sec 30.10): that one recomputes,
        // and the guard defers the touches a recompute works from.
        std::optional<App::TransactionGuard> guard(std::in_place, kind);

        for (; taken < iSteps; ++taken) {
            if (getDocument()->stepNeedsLog(undo, skipped))
                guard.reset();
            else if (!guard)
                guard.emplace(kind);
            const bool done = undo ? getDocument()->undoSkipping(skipped)
                                   : getDocument()->redoSkipping(skipped);
            if (!done)
                break;   // nothing left, or refused: the document says why
        }
    }

    if (!undo) {
        // Use index for iteration so that we can handle possible changes of _redoObjects while iterating.
        for (size_t i=0; i < d->_redoObjects.size(); ++i) {
            if (auto vp = Application::Instance->getViewProvider(d->_redoObjects[i])) {
                handleChildren3D(vp);
            }
        }
        d->_redoObjects.clear();
    }
    return taken;
}

bool Document::askToSkip(bool undo, int skipped, const std::string& why)
{
    // docs/TransactionLogJournal.md sec 33.11: a step that was refused is said,
    // with the reason, where it only went to the report view and the
    // command looked as if it did nothing; and the step after it is
    // offered, where every further undo tried the same one again.
    const auto names = undo ? getUndoVector() : getRedoVector();
    auto nameAt = [&names](std::size_t pos) {
        return pos < names.size()
            ? QCoreApplication::translate("Command", names[pos].c_str())
            : QString();
    };
    const QString refused = nameAt(static_cast<std::size_t>(skipped));
    const QString next = nameAt(static_cast<std::size_t>(skipped) + 1);

    // The document says "Length of id 12 was changed since, by row 57;":
    // the object by its label here.
    QStringList reasons;
    static const QRegularExpression byId(QStringLiteral("\\bid (\\d+)\\b"));
    for (QString part : QString::fromStdString(why).split(QLatin1Char(';'), Qt::SkipEmptyParts)) {
        part = part.trimmed();
        if (part.isEmpty())
            continue;
        QString said;
        int last = 0;
        auto it = byId.globalMatch(part);
        while (it.hasNext()) {
            const auto match = it.next();
            said += part.mid(last, match.capturedStart() - last);
            auto obj = getDocument()->getObjectByID(match.captured(1).toLong());
            said += obj ? QString::fromUtf8(obj->Label.getValue()) : match.captured(0);
            last = match.capturedEnd();
        }
        said += part.mid(last);
        reasons << said;
    }

    QMessageBox box(getMainWindow());
    box.setObjectName(QStringLiteral("undoRefused"));
    box.setIcon(QMessageBox::Warning);
    box.setWindowTitle(undo ? QObject::tr("Undo") : QObject::tr("Redo"));
    box.setText((undo ? QObject::tr("'%1' cannot be undone.")
                      : QObject::tr("'%1' cannot be redone.")).arg(refused));
    QString detail = reasons.join(QLatin1Char('\n'));
    QAbstractButton* skip = nullptr;
    if (next.isEmpty()) {
        box.addButton(QMessageBox::Ok);
    }
    else {
        detail += QStringLiteral("\n\n")
            + (undo ? QObject::tr("Skip it and undo '%1' instead? '%2' stays as it is.")
                    : QObject::tr("Skip it and redo '%1' instead? '%2' stays as it is."))
                  .arg(next, refused);
        skip = box.addButton(QObject::tr("Skip this step"), QMessageBox::AcceptRole);
        box.addButton(QMessageBox::Cancel);
    }
    box.setInformativeText(detail);
    box.exec();
    return skip && box.clickedButton() == skip;
}

bool Document::undoWithThem(std::vector<int> own, const std::vector<int>& with)
{
    App::Document* doc = getDocument();
    std::vector<int> ids = std::move(own);
    ids.insert(ids.end(), with.begin(), with.end());
    // Steps in the way of those found as they go: one's own are taken too,
    // a few times over; another's stops it -- what is the other's to say
    for (int tries = 0; tries < 8; ++tries) {
        bool done = false;
        {
            Base::FlagToggler<> flag(d->_isTransacting);
            Gui::Selection().clearCompleteSelection();
            done = doc->undoSteps(ids);
        }
        if (done)
            return true;
        std::vector<int> fresh;
        bool others = false;
        for (const auto& s : doc->stepsInTheWay()) {
            if (std::find(ids.begin(), ids.end(), s.id) != ids.end())
                continue;
            others = others || !s.author.empty();
            fresh.push_back(s.id);
        }
        if (fresh.empty() || others)
            break;
        ids.insert(ids.end(), fresh.begin(), fresh.end());
    }
    QMessageBox::warning(getMainWindow(), QObject::tr("Undo"),
                         QObject::tr("The undo did not go: %1")
                             .arg(QString::fromUtf8(doc->undoRefusal().c_str())));
    return false;
}

QString Document::changedLine(const App::Document* doc, const App::UndoStep& step,
                             std::size_t i)
{
    const auto& c = step.changed.at(i);
    QString what = QString::fromUtf8(c.text.c_str());
    const App::DocumentObject* obj =
        c.named && doc ? doc->getObject(c.object.c_str()) : nullptr;
    const App::PropertyContainer* owner = obj;
    if (obj && c.kind == "view")
        owner = Application::Instance->getViewProvider(obj);
    if (const App::Property* prop = owner ? owner->getPropertyByName(c.property.c_str()) : nullptr) {
        const QString name = PropertyEditor::PropertyItem::displayName(*prop);
        const QString label = QString::fromUtf8(c.label.c_str());
        what = c.display ? QObject::tr("%1 of %2 (display)").arg(name, label)
                         : QObject::tr("%1 of %2").arg(name, label);
    }
    QString line = QObject::tr("Changed after '%1', outside any step: %2")
                       .arg(QCoreApplication::translate("Command", step.name.c_str()), what);
    if (!step.author.empty())
        line = QObject::tr("%1, by %2").arg(line, QString::fromUtf8(step.author.c_str()));
    return line;
}

bool Document::resolveInTheWay(const std::vector<int>& own, const QString& refused,
                               const std::string& why, const std::function<bool()>& keepTheirs,
                               bool cancel)
{
    App::Document* doc = getDocument();
    const auto inTheWay = doc->stepsInTheWay();
    if (inTheWay.empty())
        return false;
    QStringList lines;
    QStringList others;
    for (const auto& s : inTheWay) {
        QString line = QCoreApplication::translate("Command", s.name.c_str());
        if (!s.author.empty()) {
            const QString who = QString::fromUtf8(s.author.c_str());
            line = QObject::tr("%1, by %2").arg(line, who);
            if (!others.contains(who))
                others << who;
        }
        // the step, where it is in the way itself; and what writes outside
        // any step after it changed, one line each (register 445)
        if (s.itself)
            lines << QStringLiteral("  ") + line;
        for (std::size_t i = 0; i < s.changed.size(); ++i)
            lines << QStringLiteral("  ") + changedLine(doc, s, i);
    }
    // What is only properties set again since may be kept as they are; a
    // link or a reference made since may not
    const bool keepable = why.find("links to") == std::string::npos
        && why.find("would no longer resolve") == std::string::npos;

    QMessageBox box(getMainWindow());
    box.setObjectName(QStringLiteral("undoInTheWay"));
    box.setIcon(QMessageBox::Question);
    box.setWindowTitle(cancel ? QObject::tr("Cancel") : QObject::tr("Undo"));
    box.setText(cancel ? QObject::tr("Cancel cannot take back '%1' on its own: steps made "
                                     "since depend on it.").arg(refused)
                       : QObject::tr("'%1' cannot be undone on its own: steps made since "
                                     "depend on it.").arg(refused));
    box.setInformativeText(lines.join(QLatin1Char('\n')));
    box.setDetailedText(QString::fromUtf8(why.c_str()));
    QAbstractButton* with = nullptr;
    QAbstractButton* ask = nullptr;
    if (others.isEmpty())
        with = box.addButton(QObject::tr("Undo with them"), QMessageBox::AcceptRole);
    else
        // theirs to agree to (sec 12.11): asked, the undo going once they do
        ask = box.addButton(QObject::tr("Ask %1").arg(others.join(QStringLiteral(", "))),
                            QMessageBox::AcceptRole);
    QAbstractButton* keep = nullptr;
    if (keepable)
        keep = box.addButton(QObject::tr("Keep theirs"), QMessageBox::ActionRole);
    // A panel's Cancel has ended the edit: nothing taken back keeps it
    if (cancel)
        box.addButton(QObject::tr("Keep the edit"), QMessageBox::RejectRole);
    else
        box.addButton(QMessageBox::Cancel);
    if (with || ask)
        box.setDefaultButton(static_cast<QPushButton*>(with ? with : ask));
    box.exec();
    if (ask && box.clickedButton() == ask) {
        UndoConsent::Request request;
        request.doc = doc->getName();
        request.steps = own;
        request.what = refused.toStdString();
        for (const auto& s : inTheWay) {
            request.steps.push_back(s.id);
            if (s.author.empty())
                continue;
            request.theirs.push_back(s.name);
            bool listed = false;
            for (const auto& o : request.owners)
                listed = listed || App::Actor::sameUser(o.get(), s.authorActor.get());
            if (!listed)
                request.owners.push_back(s.authorActor);
        }
        std::string whyNot;
        if (!UndoConsent::ask(std::move(request), whyNot)) {
            QMessageBox::warning(getMainWindow(), QObject::tr("Undo"),
                                 QObject::tr("They cannot be asked now: %1")
                                     .arg(QString::fromUtf8(whyNot.c_str())));
            return false;
        }
        auto note = new QMessageBox(getMainWindow());
        note->setObjectName(QStringLiteral("undoConsentAsked"));
        note->setAttribute(Qt::WA_DeleteOnClose);
        note->setWindowModality(Qt::NonModal);
        note->setIcon(QMessageBox::Information);
        note->setWindowTitle(QObject::tr("Undo"));
        note->setText(QObject::tr("Asked %1. '%2' is undone once they agree.")
                          .arg(others.join(QStringLiteral(", ")), refused));
        note->show();
        return false;
    }
    if (with && box.clickedButton() == with) {
        std::vector<int> ids;
        for (const auto& s : inTheWay)
            ids.push_back(s.id);
        return undoWithThem(own, ids);
    }
    if (keep && box.clickedButton() == keep) {
        bool done = false;
        {
            Base::FlagToggler<> flag(d->_isTransacting);
            Gui::Selection().clearCompleteSelection();
            done = keepTheirs();
        }
        if (!done)
            QMessageBox::warning(getMainWindow(), QObject::tr("Undo"),
                                 QObject::tr("The undo did not go: %1")
                                     .arg(QString::fromUtf8(doc->undoRefusal().c_str())));
        return done;
    }
    return false;
}

void Document::undoOrRedo(bool undo, int iSteps, bool ask)
{
    // The view provider in edit may take the command as its own: asked
    // once, before any step of the document's is looked at.
    std::set<App::Document*> prompts;
    std::map<App::Document*, int> others;
    groupedTransactions(undo, iSteps, prompts, others);
    if (undoRedoInEdit(this, !undo, others))
        return;

    int skipped = 0;
    while (iSteps > 0) {
        const int taken = takeSteps(undo, iSteps, skipped);
        if (taken < 0)
            break;
        iSteps -= taken;
        if (iSteps <= 0 || !ask)
            break;
        // Asked with nothing held: no guard, and the document not said to
        // be in a transaction while the dialog's loop turns.
        const std::string why = getDocument()->undoRefusal();
        // Refused for steps made since that depend on it (sec 12.11): taken
        // with them, or with what they changed kept, or not at all
        if (undo && !why.empty() && !getDocument()->stepsInTheWay().empty()) {
            const auto names = getUndoVector();
            const QString refused = std::size_t(skipped) < names.size()
                ? QCoreApplication::translate("Command", names[skipped].c_str())
                : QString();
            App::Document* doc = getDocument();
            if (!resolveInTheWay(doc->getRunIds(true, skipped), refused, why,
                                 [doc, skipped] { return doc->undoKeepingTheirs(skipped); }))
                break;
            if (--iSteps <= 0)
                break;
            continue;
        }
        if (why.empty() || !askToSkip(undo, skipped, why))
            break;
        // The step refused is left, and was one of those asked for.
        ++skipped;
        --iSteps;
        // Nothing asked for is left: the one the user chose to go on to.
        if (iSteps <= 0)
            iSteps = 1;
    }
    // Once the run is all taken, not between its steps (sec 12.10)
    getDocument()->recomputeAfterUndo();
}

bool Document::undoTo(int id, bool redo)
{
    std::set<App::Document*> prompts;
    std::map<App::Document*, int> others;
    groupedTransactions(!redo, redo ? getDocument()->getAvailableRedos(id)
                                    : getDocument()->getAvailableUndos(id), prompts, others);
    if (undoRedoInEdit(this, redo, others))
        return false;
    bool done = false;
    {
        Base::FlagToggler<> flag(d->_isTransacting);
        Gui::Selection().clearCompleteSelection();
        done = redo ? getDocument()->redo(id) : getDocument()->undo(id);
    }
    if (!done) {
        const std::string why = getDocument()->undoRefusal();
        if (!why.empty()) {
            QMessageBox::warning(getMainWindow(), redo ? QObject::tr("Redo") : QObject::tr("Undo"),
                                 QString::fromUtf8(why.c_str()));
        }
    }
    getDocument()->recomputeAfterUndo();
    return done;
}

/// Will UNDO one or more steps
void Document::undo(int iSteps, bool ask)
{
    undoOrRedo(true, iSteps, ask);
}

/// Will REDO one or more steps
void Document::redo(int iSteps, bool ask)
{
    undoOrRedo(false, iSteps, ask);
}

PyObject* Document::getPyObject()
{
    _pcDocPy->IncRef();
    return _pcDocPy;
}

void Document::handleChildren3DLater()
{
    d->_Children3DScheduled = false;
    if (d->_Children3DLater.empty())
        return;
    if (SoFCUnifiedSelection::boundingBoxWalks() > 0) {
        // Still inside one: a nested event loop under a walk. Once more.
        d->_Children3DScheduled = true;
        std::string name = d->_pcDocument->getName();
        QTimer::singleShot(0, QCoreApplication::instance(), [name]() {
            if (auto doc = Application::Instance->getDocument(name.c_str()))
                doc->handleChildren3DLater();
        });
        return;
    }
    std::set<ViewProvider*> later;
    later.swap(d->_Children3DLater);
    for (ViewProvider *vp : later) {
        // Gone in between: a view provider deleted takes itself off the
        // list, this is for whatever else may have ended it
        bool alive = false;
        for (auto &v : d->_ViewProviderMap) {
            if (v.second == vp) {
                alive = true;
                break;
            }
        }
        for (auto &v : d->_ViewProviderMapAnnotation) {
            if (v.second == vp)
                alive = true;
        }
        if (alive)
            handleChildren3D(vp);
    }
}

void Document::handleChildren3D(ViewProvider* viewProvider, bool deleting)
{
    if(!viewProvider)
        return;
    SoGroup* childGroup =  viewProvider->getChildRoot();
    if(!childGroup)
        return;

    // Not while a scene root is walking through its children. A regrouping
    // takes the roots of claimed children out of the scene root, which
    // shortens the list under the walk; the walk then reads past its end
    // and Coin, which checks for that in a debug build alone, calls a node
    // that is not there. Seen: a repaint the restore of the view providers
    // pumped asks for the scene's bounding box; a PartDesign feature's
    // visual is built on demand inside that walk (SoFCCoordinate3) and
    // reads SuppressedShape, still parked from the load; serving it
    // announces the property, and the announcement arrives here
    // (docs/HandsOnQueue.md entry 79: one load in a few of a file saved by
    // a build that stores that property). Done as soon as the walk is over.
    if (deleting) {
        d->_Children3DLater.erase(viewProvider);
    }
    else if (SoFCUnifiedSelection::boundingBoxWalks() > 0) {
        d->_Children3DLater.insert(viewProvider);
        if (!d->_Children3DScheduled) {
            d->_Children3DScheduled = true;
            std::string name = d->_pcDocument->getName();
            QTimer::singleShot(0, QCoreApplication::instance(), [name]() {
                if (auto doc = Application::Instance->getDocument(name.c_str()))
                    doc->handleChildren3DLater();
            });
        }
        return;
    }

    SoGroup* frontGroup = viewProvider->getFrontRoot();
    SoGroup* backGroup = viewProvider->getFrontRoot();

    std::vector<App::DocumentObject*> children, *childCache;

    if(deleting) {
        // When we are deleting this view provider, do not call
        // claimChildren3D(), but fetch the last claimed result from cache.
        auto it = d->_ChildrenMap.find(viewProvider);
        childCache = &children;
        if(it != d->_ChildrenMap.end()) {
            children = std::move(it->second);
            d->_ChildrenMap.erase(it);
        }
    } else {
        // If not deleting, check if children have changed
        children = viewProvider->claimChildren3D();
        childCache = &d->_ChildrenMap[viewProvider];
        if(children == *childCache)
            return;
    }

    // Nodes move below: a view's visibility entries name nodes, and those
    // through this container must be resolved against the new structure.
    auto container = Base::freecad_dynamic_cast<ViewProviderDocumentObject>(viewProvider);
    ViewVisibility::sceneChanged(container ? container->getObject() : nullptr);

    // Obtained the old view provider
    std::set<ViewProviderDocumentObject*> oldChildren;
    for(auto child : *childCache) {
        auto vp = Base::freecad_dynamic_cast<ViewProviderDocumentObject>(getViewProvider(child));
        if(vp)
            oldChildren.insert(vp);
    }

    if(deleting)  {
        Gui::coinRemoveAllChildren(childGroup);
        Gui::coinRemoveAllChildren(frontGroup);
        Gui::coinRemoveAllChildren(backGroup);
    } else {

        bool handled = viewProvider->handleChildren3D(children);
        if(!handled) {
            Gui::coinRemoveAllChildren(childGroup);
            Gui::coinRemoveAllChildren(frontGroup);
            Gui::coinRemoveAllChildren(backGroup);
        }

        for(auto it=children.begin();it!=children.end();) {
            auto child = *it;
            auto vp = Base::freecad_dynamic_cast<ViewProviderDocumentObject>(getViewProvider(child));
            if(!vp || !vp->getRoot()) {
                it = children.erase(it);
                continue;
            }
            // A view provider still being created: registered here, but not
            // yet announced (slotNewObject's signalNewObject), which is when
            // the application learns of it -- and a container claiming
            // through a LinkView (a GeoFeatureGroup's, handled above) looks
            // it up there and leaves it out. Left in the cache, the claim
            // compared equal from then on and the child was never attached:
            // a load creating the view providers in document order had a
            // Body rebuild inside its Origin's creation, and the Origin was
            // in no occurrence of the scene. Claimed again once announced.
            if (!Application::Instance->getViewProvider(child)) {
                auto container = Base::freecad_dynamic_cast<ViewProviderDocumentObject>(viewProvider);
                if (container && container->getObject()) {
                    auto &waiting = d->_UnannouncedClaims[child];
                    if (std::find(waiting.begin(), waiting.end(), container->getObject())
                            == waiting.end())
                        waiting.push_back(container->getObject());
                }
                it = children.erase(it);
                continue;
            }
            ++it;

            if(!handled) {
                // If the view provider does not handle its own children, we do it by
                // simply adding the child root node to child group node.
                childGroup->addChild(vp->getRoot());

                if (frontGroup) {
                    if (SoSeparator* childFrontNode = vp->getFrontRoot()){
                        frontGroup->addChild(childFrontNode);
                    }
                }

                if (backGroup) {
                    if (SoSeparator* childBackNode = vp->getBackRoot()) {
                        backGroup->addChild(childBackNode);
                    }
                }
            }

            auto iter = oldChildren.find(vp);
            if(iter!=oldChildren.end())
                oldChildren.erase(iter);
            else if(++d->_ClaimedViewProviders[vp] == 1) {
                foreachView<View3DInventor>([=](View3DInventor* view){
                    view->getViewer()->toggleViewProvider(vp);
                });
                signalToggleInSceneGraph(*vp);
            }
        }

        *childCache = std::move(children);
    }

    for(auto it=oldChildren.begin();it!=oldChildren.end();) {
        auto iter = d->_ClaimedViewProviders.find(*it);
        if(iter != d->_ClaimedViewProviders.end()) {
            if(--iter->second > 0) {
                it = oldChildren.erase(it);
                continue;
            } else
                d->_ClaimedViewProviders.erase(iter);
        }
        ++it;
    }

    // add the remaining old children back to toplevel invertor node
    foreachView<View3DInventor>([&](View3DInventor *view) {
        for(auto vpd : oldChildren) {
            auto obj = vpd->getObject();
            if(obj && obj->getNameInDocument())
                view->getViewer()->toggleViewProvider(vpd);
        }
    });
    for(auto vpd : oldChildren) {
        auto obj = vpd->getObject();
        if(obj && obj->getNameInDocument())
            signalToggleInSceneGraph(*vpd);
    }
}

bool Document::isClaimed3D(ViewProvider *vp) const {
    return d->_ClaimedViewProviders.count(vp)!=0;
}

void Document::toggleInSceneGraph(ViewProvider *vp) {
    foreachView<View3DInventor>([&](View3DInventor *view) {
        view->getViewer()->toggleViewProvider(vp);
    });
    if (auto vpd = Base::freecad_dynamic_cast<ViewProviderDocumentObject>(vp))
        signalToggleInSceneGraph(*vpd);
}

void Document::slotChangePropertyEditor(const App::Document &doc, const App::Property &Prop) {
    if(getDocument() == &doc) {
        FC_LOG(Prop.getFullName() << " editor changed");
        // Not for a tool's preview, or its view provider: neither is in the
        // file (register 1232).
        auto container = Prop.getContainer();
        auto obj = Base::freecad_dynamic_cast<App::DocumentObject>(container);
        if (!obj) {
            if (auto vp = Base::freecad_dynamic_cast<ViewProviderDocumentObject>(container))
                obj = vp->getObject();
        }
        if (!obj || !obj->isPreview())
            setModified(true);

        if (&Prop == &doc.ThumbnailFile) {
            if (!doc.testStatus(App::Document::Restoring))
                d->thumb.setImageFile(doc.ThumbnailFile.getValue());
            if (!doc.ThumbnailFile.getStrValue().empty())
                getDocument()->SaveThumbnail.setValue(false);
        } else if (&Prop == &doc.SaveThumbnail) {
            if (doc.SaveThumbnail.getValue() &&
                !doc.ThumbnailFile.getStrValue().empty())
            {
                getDocument()->clearThumbnailFile();
            }
            d->thumb.setUpdateOnSave(doc.SaveThumbnail.getValue());
        } else if (&Prop == &doc.UnitSystem) {
            getMainWindow()->setUserSchema(doc.UnitSystem.getValue());
        }
    }
}

