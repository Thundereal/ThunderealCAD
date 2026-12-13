// SPDX-License-Identifier: LGPL-2.1-or-later
/****************************************************************************
 *                                                                          *
 *   This file is part of the FreeCAD CAx development system.               *
 *                                                                          *
 *   This library is free software; you can redistribute it and/or          *
 *   modify it under the terms of the GNU Library General Public            *
 *   License as published by the Free Software Foundation; either           *
 *   version 2 of the License, or (at your option) any later version.       *
 *                                                                          *
 ***************************************************************************/

#include "PreCompiled.h"
#ifndef _PreComp_
#include <algorithm>
#include <QLabel>
#include <QListWidget>
#include <QMessageBox>
#include <QPushButton>
#include <QSignalBlocker>
#include <QVBoxLayout>
#endif

#include <App/Document.h>
#include <Gui/MainWindow.h>
#include <Mod/TechDraw/App/DrawUtil.h>
#include <Mod/TechDraw/App/DrawViewPart.h>

#include "TaskReferenceList.h"

using namespace TechDrawGui;

TaskReferenceList::TaskReferenceList(TechDraw::DrawViewPart* view, const QStringList& kinds,
                                     Lister lister, Replacer replacer, Error error,
                                     QWidget* parent)
    : QWidget(parent),
      m_view(view),
      m_kinds(kinds),
      m_lister(std::move(lister)),
      m_replacer(std::move(replacer)),
      m_error(std::move(error))
{
    setObjectName(QStringLiteral("TaskReferenceList"));
    auto layout = new QVBoxLayout(this);
    layout->setContentsMargins(0, 0, 0, 0);
    m_message = new QLabel(this);
    m_message->setObjectName(QStringLiteral("lMessage"));
    m_message->setWordWrap(true);
    m_message->setTextFormat(Qt::RichText);
    layout->addWidget(m_message);
    m_list = new QListWidget(this);
    m_list->setObjectName(QStringLiteral("lwReferences"));
    m_list->setMaximumHeight(90);
    m_list->setToolTip(tr("The elements this is made on. Select one and press Reattach to "
                          "put it on another element."));
    layout->addWidget(m_list);
    m_reattach = new QPushButton(tr("Reattach"), this);
    m_reattach->setObjectName(QStringLiteral("pbReattach"));
    m_reattach->setCheckable(true);
    m_reattach->setToolTip(tr("Select a reference above, press this, then pick the element in "
                              "the view it should be on."));
    layout->addWidget(m_reattach);
    connect(m_reattach, &QPushButton::toggled, this, &TaskReferenceList::onReattachToggled);
    refresh();
}

TechDraw::DrawViewPart* TaskReferenceList::view() const
{
    return m_view.getObjectAs<TechDraw::DrawViewPart>();
}

void TaskReferenceList::setGuesses(const std::vector<TechDraw::ReferenceNameMatch>& guesses,
                                   bool drawn)
{
    m_guesses = guesses;
    m_drawn = drawn;
    refresh();
}

bool TaskReferenceList::acceptGuesses()
{
    const std::vector<TechDraw::ReferenceNameMatch> guesses = m_guesses;
    bool any = false;
    for (auto& guess : guesses) {
        if (m_replacer && m_replacer(guess.index, guess.now)) {
            any = true;
        }
    }
    m_guesses.clear();
    if (m_guessesChanged) {
        m_guessesChanged();
    }
    return any;
}

QString TaskReferenceList::guessNote(const std::vector<TechDraw::ReferenceNameMatch>& guesses,
                                     bool drawn)
{
    if (guesses.empty()) {
        return {};
    }
    QStringList said;
    for (auto& guess : guesses) {
        said << tr("%1, the element that has the old name now")
                    .arg(QString::fromStdString(guess.now));
    }
    return (drawn ? tr("Guessed when this edit opened: %1. It is drawn on it until you accept "
                       "it. Check carefully that it is the element meant: OK accepts it, "
                       "Reattach picks another, Cancel leaves it as it was.")
                  : tr("Guessed when this edit opened: %1. It is drawn as it was until you "
                       "accept it. Check carefully that it is the element meant: OK accepts "
                       "it, Reattach picks another, Cancel leaves it as it was."))
        .arg(said.join(QStringLiteral("; ")));
}

void TaskReferenceList::refresh()
{
    const int current = m_list->currentRow();
    m_list->clear();
    const std::vector<std::string> refs = m_lister ? m_lister() : std::vector<std::string>();
    for (size_t i = 0; i < refs.size(); i++) {
        const TechDraw::ReferenceNameMatch* guess = nullptr;
        for (auto& g : m_guesses) {
            if (g.index == int(i)) {
                guess = &g;
            }
        }
        auto item = new QListWidgetItem(QString::fromStdString(guess ? guess->now : refs[i]),
                                        m_list);
        item->setData(Qt::UserRole, int(i));
        if (guess) {
            item->setForeground(QColor(0xe0, 0x1b, 0x1b));
            item->setToolTip(tr("Guessed when this edit opened, by its name. Check it: OK "
                                "accepts it, Reattach picks another, Cancel leaves it as it "
                                "was."));
        }
    }
    if (current >= 0 && current < m_list->count()) {
        m_list->setCurrentRow(current);
    }
    else if (!m_guesses.empty() && m_guesses.front().index < m_list->count()) {
        // the one guessed, ready for Reattach
        m_list->setCurrentRow(m_guesses.front().index);
    }

    // The panel does not repeat the recompute's error where it is about a
    // reference: a guess is said as one, a reference nothing finds as missing
    // (the user); any other error as the recompute gave it
    QString text;
    const std::vector<TechDraw::ReferenceNameMatch> missing =
        m_guesses.empty() && m_missing ? m_missing() : std::vector<TechDraw::ReferenceNameMatch>();
    if (!m_guesses.empty()) {
        text = QStringLiteral("<font color='red'><b>%1</b><br/>%2</font>")
                   .arg(tr("Reference guessed"), guessNote(m_guesses, m_drawn).toHtmlEscaped());
    }
    else if (!missing.empty()) {
        QStringList on;
        for (auto& m : missing) {
            on << QString::fromStdString(m.was);
        }
        text = QStringLiteral("<font color='red'><b>%1</b><br/>%2</font>")
                   .arg(tr("Reference missing"),
                        tr("%1: the element it was made on is missing (neither its name nor "
                           "its shape is found). Pick the element with Reattach, or Cancel to "
                           "leave it as it was.")
                            .arg(on.join(QStringLiteral(", ")))
                            .toHtmlEscaped());
    }
    else {
        const std::string error = m_error ? m_error() : std::string();
        if (!error.empty()) {
            text = QStringLiteral("<font color='red'>%1<br/>%2</font>")
                       .arg(tr("Recompute failed"), QString::fromStdString(error).toHtmlEscaped());
        }
    }
    m_message->setText(text);
    m_message->setVisible(!text.isEmpty());
}

QListWidgetItem* TaskReferenceList::reattachRow(QListWidget* list)
{
    QListWidgetItem* current = list->currentItem();
    if (current && (current->flags() & Qt::ItemIsEnabled)) {
        return current;
    }
    QListWidgetItem* only = nullptr;
    for (int i = 0; i < list->count(); ++i) {
        QListWidgetItem* item = list->item(i);
        if (!(item->flags() & Qt::ItemIsEnabled)) {
            continue;
        }
        if (only) {
            return nullptr;
        }
        only = item;
    }
    if (only) {
        list->setCurrentItem(only);
    }
    return only;
}

void TaskReferenceList::onReattachToggled(bool checked)
{
    if (!checked) {
        return;
    }
    if (!reattachRow(m_list)) {
        QSignalBlocker block(m_reattach);
        m_reattach->setChecked(false);
        QMessageBox::warning(Gui::getMainWindow(), tr("No reference selected"),
                             tr("Select the reference to reattach first."));
        return;
    }
    // the next element picked is the one taken
    Gui::Selection().clearSelection();
}

void TaskReferenceList::onSelectionChanged(const Gui::SelectionChanges& msg)
{
    if (msg.Type != Gui::SelectionChanges::AddSelection || !m_reattach->isChecked()) {
        return;
    }
    TechDraw::DrawViewPart* dvp = view();
    auto item = m_list->currentItem();
    if (!dvp || !item || !msg.pObjectName || !msg.pSubName || !msg.pDocName) {
        return;
    }
    std::string sub(msg.pSubName);
    std::string::size_type dot = sub.rfind('.');
    if (dot != std::string::npos) {
        sub = sub.substr(dot + 1);
    }
    std::string kind;
    try {
        kind = TechDraw::DrawUtil::getGeomTypeFromName(sub);
    }
    catch (const Base::Exception&) {
        return;
    }
    if (std::string(msg.pDocName) != dvp->getDocument()->getName()
        || std::string(msg.pObjectName) != dvp->getNameInDocument()
        || !m_kinds.contains(QString::fromStdString(kind))) {
        // not an element of the view this is on, of a kind it takes: wait,
        // and say what is waited for -- not silently (register 305)
        Gui::getMainWindow()->showMessage(
            tr("Reattach: pick a %1 of %2")
                .arg(m_kinds.join(QStringLiteral(" or ")).toLower(),
                     QString::fromUtf8(dvp->Label.getValue())),
            5000);
        return;
    }
    const int index = item->data(Qt::UserRole).toInt();
    {
        QSignalBlocker block(m_reattach);
        m_reattach->setChecked(false);
    }
    const bool guessed = std::any_of(m_guesses.begin(), m_guesses.end(),
                                     [index](const TechDraw::ReferenceNameMatch& m) {
                                         return m.index == index;
                                     });
    const std::vector<std::string> refs = m_lister ? m_lister() : std::vector<std::string>();
    if (!guessed && index >= 0 && index < int(refs.size()) && refs.at(index) == sub) {
        // the element it is on picked again: nothing to change -- said, not
        // silently (register 449)
        Gui::getMainWindow()->showMessage(
            tr("Reattach: already on %1, nothing changed").arg(QString::fromStdString(sub)),
            5000);
        refresh();
        return;
    }
    if (m_replacer && m_replacer(index, sub)) {
        // what was guessed is settled for this one
        m_guesses.erase(std::remove_if(m_guesses.begin(), m_guesses.end(),
                                       [index](const TechDraw::ReferenceNameMatch& m) {
                                           return m.index == index;
                                       }),
                        m_guesses.end());
        if (m_guessesChanged) {
            m_guessesChanged();
        }
    }
    refresh();
}

#include "moc_TaskReferenceList.cpp"
