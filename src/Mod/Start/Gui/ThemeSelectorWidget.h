// SPDX-License-Identifier: LGPL-2.1-or-later
/****************************************************************************
 *                                                                          *
 *   Copyright (c) 2024 The FreeCAD Project Association AISBL               *
 *                                                                          *
 *   This file is part of FreeCAD.                                          *
 *                                                                          *
 *   FreeCAD is free software: you can redistribute it and/or modify it     *
 *   under the terms of the GNU Lesser General Public License as            *
 *   published by the Free Software Foundation, either version 2.1 of the   *
 *   License, or (at your option) any later version.                        *
 *                                                                          *
 *   FreeCAD is distributed in the hope that it will be useful, but         *
 *   WITHOUT ANY WARRANTY; without even the implied warranty of             *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU       *
 *   Lesser General Public License for more details.                        *
 *                                                                          *
 *   You should have received a copy of the GNU Lesser General Public       *
 *   License along with FreeCAD. If not, see                                *
 *   <https://www.gnu.org/licenses/>.                                       *
 *                                                                          *
 ***************************************************************************/

#ifndef FREECAD_START_THEMESELECTORWIDGET_H
#define FREECAD_START_THEMESELECTORWIDGET_H

#include <QIcon>
#include <QString>
#include <QWidget>
#include <vector>

class QLayout;
class QLabel;
class QToolButton;

namespace StartGui
{

class WrappedLabel;

/// A widget to allow selection of the UI theme (color scheme).
class ThemeSelectorWidget: public QWidget
{
    Q_OBJECT
public:
    explicit ThemeSelectorWidget(QWidget* parent = nullptr);
    bool eventFilter(QObject* object, QEvent* event) override;

    /// All themes beside each other, where there is room
    QSize sizeHint() const override;
    /// No narrower than one of them
    QSize minimumSizeHint() const override;

protected:
    bool event(QEvent* event) override;
    void resizeEvent(QResizeEvent* event) override;

    /** Apply a theme.
     * \param packName the preference pack to apply, empty for Match Desktop,
     *                 which resolves to whichever pack matches the desktop.
     */
    void themeChanged(const QString& packName);

private:
    void retranslateUi();
    void setupUi();
    void setupButtons();
    /// The themes in as few rows of as equal a length as there is room for
    void arrange();
    void setColumns(int columns);
    /// How wide so many themes beside each other are, with the page's margins
    int widthOf(int columns) const;
    void onLinkActivated(const QString& link);

    /// One button, and the theme pack it applies. An empty name is Match Desktop.
    struct ThemeButton
    {
        QString packName;
        QToolButton* button;
    };

    /// The picture for a theme: a shipped thumbnail where there is one, and
    /// otherwise a swatch drawn from the light or dark scheme the theme pins.
    static QIcon iconForTheme(const QString& packName);
    /// What a theme is called on this page.
    static QString displayName(const QString& packName);

    QLabel* _titleLabel;
    WrappedLabel* _descriptionLabel;
    std::vector<ThemeButton> _buttons;
    QLayout* _buttonLayout {nullptr};
    int _columns {0};
};

}  // namespace StartGui

#endif  // FREECAD_START_THEMESELECTORWIDGET_H
