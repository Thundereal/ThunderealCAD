/***************************************************************************
 *   Copyright (c) 2006 Werner Mayer <wmayer[at]users.sourceforge.net>     *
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


#ifndef GUI_DIALOG_DLGMATERIALPROPERTIES_IMP_H
#define GUI_DIALOG_DLGMATERIALPROPERTIES_IMP_H

#include <QDialog>
#include <functional>
#include <memory>
#include <map>
#include <optional>
#include <utility>
#include <vector>
#include <QColor>
#include <QPointer>

#include <FCGlobal.h>
#include <App/AutoTransaction.h>

namespace App {
class MaterialAppearance;
class Property;
class PropertyAppearance;
class PropertyAppearanceList;
}

namespace Gui {
class ColorButton;
class View3DInventor;
class ViewProvider;

namespace Dialog {
class Ui_DlgMaterialProperties;

/** The appearance editor
 *
 * Edits the named material property -- ShapeAppearance's whole list, or a
 * plain PropertyAppearance like a colour plot's TextureMaterial -- across
 * every given view provider. Every edit applies as it is committed (a
 * colour picked, a spin box stepped), so the 3D view answers live; OK
 * keeps the result and Cancel restores the appearance the dialog opened
 * on. On a material list the shading model can be toggled between Phong
 * and PBR, converting the stored values so the look survives the switch.
 *
 * Where the document's active view is a realistic one, a Phong appearance is
 * shown as the PBR one it is drawn with there (RendererBridge::drawnWith).
 * It is changed over to that with the first edit, and not before: looking at
 * it changes nothing. All edits up to OK are one undo step, unless the caller
 * has one open.
 */
class GuiExport DlgMaterialPropertiesImp : public QDialog
{
    Q_OBJECT

public:
    explicit DlgMaterialPropertiesImp(const std::string& mat, QWidget* parent = nullptr, Qt::WindowFlags fl = Qt::WindowFlags());
    ~DlgMaterialPropertiesImp() override;
    void setViewProviders(const std::vector<Gui::ViewProvider*>&);
    /** Edit a material that is no view provider's property
     *
     * The look of one named face, say: a value its owner keeps where this
     * dialog cannot write. Each edit is announced by materialChanged(), and
     * getMaterial() is the value as it is then. Cancel puts back the one given
     * and announces that too. The shading model is the owner's, and is not
     * offered. With \a drawn, what the view draws the material with, that is
     * shown, and getMaterial() is of that model from the first edit on: the
     * owner then has the rest to change over as well.
     */
    //@{
    void setMaterial(const App::MaterialAppearance &mat,
                     const App::MaterialAppearance *drawn = nullptr);
    App::MaterialAppearance getMaterial() const;
    //@}
    QColor diffuseColor() const;

    /// What the realistic view \a view draws this material of \a vp with, as
    /// a PBR one. \a wholePart: the part has no other look beside it.
    static App::MaterialAppearance drawnWith(const App::MaterialAppearance &mat, bool wholePart,
                                             Gui::ViewProvider *vp, View3DInventor *view);
    /// The active view of the document \a vp is in, where it is a realistic one
    static View3DInventor *realisticView(Gui::ViewProvider *vp);

    void accept() override;
    void reject() override;

Q_SIGNALS:
    void materialChanged();

private:
    void setupConnections();
    /// An edit to the material given by setMaterial(), where there is one
    void editLoose(const std::function<void(App::PropertyAppearanceList &)> &edit);
    void onShadingModelActivated(int);
    void onAmbientColorChanged();
    void onDiffuseColorChanged();
    void onEmissiveColorChanged();
    void onSpecularColorChanged();
    void onShininessValueChanged(int);
    void onMetallicValueChanged(int);
    void onRoughnessValueChanged(int);

    App::PropertyAppearanceList* listProperty(Gui::ViewProvider*) const;
    App::PropertyAppearance* singleProperty(Gui::ViewProvider*) const;
    /// Relabel and show/hide the rows for the shading model
    void updateModeView(bool pbr);
    /// Refresh every control from the first object holding the property
    void syncFromProperty();
    /// Before an edit: open the undo step, and change over what is shown as it
    /// is drawn
    void beforeEdit();
    /// The same before a color, if that is another than the one shown: closing
    /// the color picker with Cancel announces the old one
    bool beforeColor(const ColorButton *button);
    /// The realistic view all the objects are shown in, if there is one
    View3DInventor *commonView() const;
    /// The object's own look as the dialog shows it
    App::MaterialAppearance shownLook(Gui::ViewProvider *vp,
                                      const App::PropertyAppearanceList &list) const;
    /// Has the list know which of its looks is the object's: one a script has
    /// assigned does not yet. Nothing that is drawn changes by it
    static void settleLook(Gui::ViewProvider *vp, const App::PropertyAppearanceList &list);

private:
    std::unique_ptr<Ui_DlgMaterialProperties> ui;
    std::string material;
    std::vector<Gui::ViewProvider*> Objects;
    /// What Cancel restores: the property as the dialog found it
    std::vector<std::pair<Gui::ViewProvider*, std::unique_ptr<App::Property>>> snapshots;
    /// The material of setMaterial(), a list of one so that every edit
    /// above is the same call on it; and as it was given, for Cancel
    std::unique_ptr<App::PropertyAppearanceList> loose;
    std::unique_ptr<App::PropertyAppearanceList> looseBefore;
    /// What the view draws that one with, until the first edit
    std::unique_ptr<App::MaterialAppearance> looseDrawn;
    /// The realistic view whose drawing is shown, if it is one
    QPointer<View3DInventor> drawnIn;
    /// The colors last shown in the buttons or taken from them
    std::map<const ColorButton*, QColor> shownColors;
    /// The undo step, where it is this dialog's
    std::optional<App::AutoTransaction> ownStep;
};

} // namespace Dialog
} // namespace Gui

#endif // GUI_DIALOG_DLGMATERIALPROPERTIES_IMP_H
