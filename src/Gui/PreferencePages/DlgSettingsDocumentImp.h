/***************************************************************************
 *   Copyright (c) 2002 Jürgen Riegel <juergen.riegel@web.de>              *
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


#ifndef GUI_DIALOG_DLGSETTINGSDOCUMENT_IMP_H
#define GUI_DIALOG_DLGSETTINGSDOCUMENT_IMP_H

#include <Gui/PropertyPage.h>
#include <memory>
#include <fastsignals/signal.h>

namespace Gui {
class LibraryPathsEditor;
namespace Dialog {
class Ui_DlgSettingsDocument;

/**
 * The DlgSettingsDocumentImp class implements a preference page to change settings
 * for the document.
 * \author Jürgen Riegel
 */
class DlgSettingsDocumentImp : public PreferencePage
{
    Q_OBJECT

public:
    explicit DlgSettingsDocumentImp( QWidget* parent = nullptr );
    ~DlgSettingsDocumentImp() override;

    void saveSettings() override;
    void loadSettings() override;

protected Q_SLOTS:
    void onLicenseTypeChanged(int index);

protected:
    void changeEvent(QEvent *e) override;
    void addLicenseTypes();

private:
    std::unique_ptr<Ui_DlgSettingsDocument> ui;
    LibraryPathsEditor* libraryPaths = nullptr;
    /// Workers' Enabled set elsewhere (the status bar's button, Python):
    /// the page's checkbox follows
    fastsignals::scoped_connection workersSwitch;
    /// The per-kind worker switches greyed while the master one is off
    void showWorkersEnabled(bool on);
};

} // namespace Dialog
} // namespace Gui

#endif // GUI_DIALOG_DLGSETTINGSDOCUMENT_IMP_H
