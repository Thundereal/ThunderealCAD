/***************************************************************************
 *   Copyright (c) 2026 Zheng Lei (realthunder) <realthunder.dev@gmail.com>*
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

#ifndef _PreComp_
#include <algorithm>
#include <cstring>
#include <map>
#include <set>
#include <string>
#include <utility>

#include <QMessageBox>
#include <QTimer>
#endif

#include <App/Application.h>
#include <App/Document.h>
#include <App/DocumentObject.h>

#include "Application.h"
#include "Document.h"
#include "MainWindow.h"
#include "NotRestoredBox.h"
#include "ViewProvider.h"
#include "propertyeditor/PropertyItem.h"

using namespace Gui;

QStringList Gui::notRestoredNames(const App::Document& doc,
                                  const std::vector<App::NotRestored>& left)
{
    QStringList names;
    for (const auto& each : left) {
        const App::DocumentObject* obj = doc.getObject(each.object.c_str());
        const QString label = QString::fromStdString(each.label.empty() ? each.object : each.label);
        if (each.property.empty()) {
            names << label;
            continue;
        }
        const App::PropertyContainer* owner = obj;
        if (obj && each.view) {
            owner = Application::Instance->getViewProvider(obj);
        }
        else if (each.object.empty()) {
            owner = &doc;
        }
        const App::Property* prop = owner ? owner->getPropertyByName(each.property.c_str()) : nullptr;
        const QString property = prop ? PropertyEditor::PropertyItem::displayName(*prop)
                                      : QString::fromStdString(each.property);
        names << (label.isEmpty() ? property : QObject::tr("%1 of %2").arg(property, label));
    }
    return names;
}

void Gui::showNotRestored(QWidget* parent, const QString& title, const QString& first,
                          const QStringList& names, const QString& last)
{
    constexpr int most = 5;
    QStringList shown = names.mid(0, most);
    if (names.size() > most) {
        shown << QObject::tr("... and %n more", nullptr, static_cast<int>(names.size()) - most);
    }
    QMessageBox box(QMessageBox::Warning, title,
                    first + QStringLiteral("\n\n") + shown.join(QLatin1Char('\n'))
                        + QStringLiteral("\n\n") + last,
                    QMessageBox::Ok, parent);
    // Labels are the user's words, not markup
    box.setTextFormat(Qt::PlainText);
    box.exec();
}

namespace
{
int openedByUser = 0;
}

OpenedByUser::OpenedByUser()
{
    ++openedByUser;
}

OpenedByUser::~OpenedByUser()
{
    --openedByUser;
}

bool OpenedByUser::active()
{
    // A script among the files that the program is given opens for itself
    return App::Document::KeepIncomplete::active()
        || (openedByUser > 0
            && std::strcmp(App::Application::InvocationScope::current(), "script") != 0);
}

namespace
{

/** Collects the documents that are not as they were saved, and says so once
 * nothing more comes: a shape is read when it is first drawn, after the open,
 * and is found damaged only then.
 */
class LostValues
{
public:
    static LostValues& instance()
    {
        // Never deleted: the timer would outlast the application object
        static auto self = new LostValues;
        return *self;
    }

    void watch()
    {
        auto& app = App::GetApplication();
        app.signalFinishRestoreDocument.connect([this](const App::Document& doc) {
            _told.erase(doc.getName());
            // Kept as long as it is open: a shape is read when it is first drawn
            if (OpenedByUser::active()) {
                _byUser.insert(doc.getName());
            }
            else {
                _byUser.erase(doc.getName());
            }
            note(doc);
        });
        app.signalLostValue.connect([this](const App::DocumentObject& obj) {
            if (auto doc = obj.getDocument()) {
                note(*doc);
            }
        });
        app.signalDeleteDocument.connect([this](const App::Document& doc) {
            _told.erase(doc.getName());
            _byUser.erase(doc.getName());
        });
        _timer.setSingleShot(true);
        QObject::connect(&_timer, &QTimer::timeout, [this]() { say(); });
    }

private:
    void note(const App::Document& doc)
    {
        // Who opens it by the window asked for it, and is told; a script has the
        // report view
        if (_byUser.count(doc.getName())) {
            _docs.insert(doc.getName());
            _timer.start(500);
        }
    }

    /// Whether the user can get to it: it has a view, or one that has depends on it
    static bool isShown(App::Document* doc)
    {
        std::vector<App::Document*> shown;
        for (auto each : App::GetApplication().getDocuments()) {
            auto gdoc = Application::Instance->getDocument(each);
            if (gdoc && !gdoc->getMDIViews().empty()) {
                shown.push_back(each);
            }
        }
        if (shown.empty()) {
            return false;
        }
        const auto reach = App::Document::getDependentDocuments(shown, false);
        return std::find(reach.begin(), reach.end(), doc) != reach.end();
    }

    struct Kinds
    {
        bool whole {false};  ///< objects whose own file could not be read
        bool kept {false};   ///< stored values that are missing or damaged
        bool links {false};  ///< links that do not find what they name
        bool part {false};   ///< values that were read in part, the file's kept
        bool gone {false};   ///< values that are other than they were
    };

    /// What becomes of it
    static QString whatOfIt(const Kinds& kinds)
    {
        QStringList parts;
        if (kinds.whole) {
            parts << QObject::tr("An object whose own file could not be read is not made again, "
                                 "and saving keeps that file as it is until you give the object "
                                 "a value. Until the file is put right and the document is opened "
                                 "again, the document is not saved automatically for recovery, "
                                 "and a crash loses what was done since the last save.");
        }
        if (kinds.kept) {
            parts << QObject::tr("A stored value that is missing or damaged is made again at the "
                                 "next recompute if it can be. Otherwise it stays empty, and "
                                 "saving keeps what the file has of it.");
        }
        if (kinds.links) {
            parts << QObject::tr("A link that does not find its document or object still names it. "
                                 "It finds it again when that is back and the document is opened "
                                 "anew.");
        }
        if (kinds.part) {
            parts << QObject::tr("Of a value that was read in part, saving keeps all that the file "
                                 "has, as long as its object is not changed.");
        }
        if (kinds.gone) {
            const bool others = kinds.whole || kinds.kept || kinds.links || kinds.part;
            parts << (others
                          ? QObject::tr("Everything else that is listed is saved as it is now. "
                                        "Keep a copy of the file before you save.")
                          : QObject::tr("It is saved as it is now. Keep a copy of the file before "
                                        "you save."));
        }
        parts << QObject::tr("The report view says more.");
        return parts.join(QStringLiteral("\n\n"));
    }

    void say()
    {
        if (App::GetApplication().isRestoring()) {
            _timer.start(500);
            return;
        }
        QStringList names;
        Kinds kinds;
        for (const auto& name : std::exchange(_docs, {})) {
            auto doc = App::GetApplication().getDocument(name.c_str());
            if (!doc || !isShown(doc)) {
                continue;
            }
            auto lost = doc->lostValues();
            for (auto& each : lost) {
                each.kept = true;
            }
            // One that is a part of its file says so in a box of its own
            if (doc->incompleteOf().empty()) {
                const auto more = doc->notRead();
                lost.insert(lost.end(), more.begin(), more.end());
            }
            auto& told = _told[name];
            lost.erase(std::remove_if(lost.begin(), lost.end(),
                                      [&told](const App::NotRestored& each) {
                                          return !told.emplace(each.id, each.property).second;
                                      }),
                       lost.end());
            for (const auto& each : lost) {
                const auto obj = each.property.empty() ? doc->getObjectByID(each.id) : nullptr;
                const bool whole = obj && !doc->whyUnread(*obj).empty();
                (whole                        ? kinds.whole
                     : each.link              ? kinds.links
                     : each.kept && each.part ? kinds.part
                     : each.kept              ? kinds.kept
                                              : kinds.gone) = true;
            }
            names += notRestoredNames(*doc, lost);
        }
        if (names.isEmpty()) {
            return;
        }
        showNotRestored(getMainWindow(), QObject::tr("Not everything could be read"),
                        QObject::tr("The document was opened, but not all of it could be read. "
                                    "This is not as it was saved:"),
                        names, whatOfIt(kinds));
    }

    std::set<std::string> _docs;
    std::set<std::string> _byUser;
    std::map<std::string, std::set<std::pair<long, std::string>>> _told;
    QTimer _timer;
};

}  // namespace

void Gui::watchLostValues()
{
    LostValues::instance().watch();
}
