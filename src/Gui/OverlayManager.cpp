/****************************************************************************
 *   Copyright (c) 2022 Zheng Lei (realthunder) <realthunder.dev@gmail.com> *
 *                                                                          *
 *   This file is part of the FreeCAD CAx development system.               *
 *                                                                          *
 *   This library is free software; you can redistribute it and/or          *
 *   modify it under the terms of the GNU Library General Public            *
 *   License as published by the Free Software Foundation; either           *
 *   version 2 of the License, or (at your option) any later version.       *
 *                                                                          *
 *   This library  is distributed in the hope that it will be useful,       *
 *   but WITHOUT ANY WARRANTY; without even the implied warranty of         *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the          *
 *   GNU Library General Public License for more details.                   *
 *                                                                          *
 *   You should have received a copy of the GNU Library General Public      *
 *   License along with this library; see the file COPYING.LIB. If not,     *
 *   write to the Free Software Foundation, Inc., 59 Temple Place,          *
 *   Suite 330, Boston, MA  02111-1307, USA                                 *
 *                                                                          *
 ****************************************************************************/

#include "PreCompiled.h"

#include <optional>

#ifndef _PreComp_
# include <QAction>
# include <QApplication>
# include <QComboBox>
# include <QDockWidget>
# include <QFile>
# include <QGraphicsView>
# include <QHeaderView>
# include <QKeyEvent>
# include <QMdiArea>
# include <QMenu>
# include <QPainter>
# include <QPointer>
# include <QTextStream>
# include <QTimerEvent>
# include <QToolTip>
# include <QScrollBar>
# include <QStyleHints>
#endif

#include <QGroupBox>
#include <QImage>
#include <QListView>
#include <QPainterPath>
#include <QStyleOptionGroupBox>
#include <QPropertyAnimation>
#include <QPushButton>
#include <QRegularExpression>
#include <QTabBar>
#include <QTableView>
#include <QTextBlock>
#include <QTextLayout>
#include <QTreeView>

#include <algorithm>
#include <array>
#include <cmath>
#include <unordered_map>
#include <vector>

#include "OverlayManager.h"

#include <Base/Console.h>
#include <Base/Parameter.h>
#include <Base/Tools.h>
#include <App/Application.h>
#include "Application.h"
#include "BitmapFactory.h"
#include "Control.h"
#include "MainWindow.h"
#include "MainWindowParams.h"
#include "MDIView.h"
#include "NaviCube.h"
#include "OverlayParams.h"
#include "OverlayScrollBars.h"
#include "StyleParameters/ParameterManager.h"
#include "OverlayWidgets.h"
#include "propertyeditor/PropertyEditor.h"
#include "TaskView/TaskPanelHost.h"
#include "TaskView/TaskView.h"
#include "Tree.h"
#include "TreeParams.h"
#include "View3DInventor.h"
#include "View3DInventorViewer.h"
#include "ViewParams.h"

FC_LOG_LEVEL_INIT("Dock", true, true);

using namespace Gui;

static std::array<OverlayTabWidget*, 4> _Overlays;

static inline OverlayTabWidget *findTabWidget(QWidget *widget=nullptr, bool filterDialog=false)
{
    if(!widget)
        widget = qApp->focusWidget();
    for(auto w=widget; w; w=w->parentWidget()) {
        auto tabWidget = qobject_cast<OverlayTabWidget*>(w);
        if(tabWidget) 
            return tabWidget;
        auto proxy = qobject_cast<OverlayProxyWidget*>(w);
        if(proxy)
            return proxy->getOwner();
        if(filterDialog && w->windowType() != Qt::Widget)
            break;
    }
    return nullptr;
}

class OverlayStyleSheet: public ParameterGrp::ObserverType {
public:

    OverlayStyleSheet() {
        handle = App::GetApplication().GetParameterGroupByPath(
            "User parameter:BaseApp/Preferences/MainWindow");
        
        update();

        seen = choice();
        handle->Attach(this);
    }

    static OverlayStyleSheet *instance() {
        static OverlayStyleSheet* instance;

        if (!instance) {
            instance = new OverlayStyleSheet;
        }

        return instance;
    }

    void OnChange(Base::Subject<const char*> &, const char* sReason) {
        if (!sReason) {
            return;
        }

        if (strcmp(sReason, "StyleSheet") == 0 ||
            strcmp(sReason, "OverlayActiveStyleSheet") == 0 ||
            strcmp(sReason, "ColorScheme") == 0) {
            // An observer of this kind is told of every WRITE of a key,
            // changed or not, and OK in the preferences writes all three:
            // the sheet was read from its file three times and set on every
            // overlay again, each row of each panel polished, for nothing.
            auto now = choice();
            if (now == seen) {
                return;
            }
            seen = now;
            OverlayManager::instance()->refresh(nullptr, true);
        }
    }

    /// The three keys the overlay's sheet is chosen by, as they are read
    std::array<std::string, 3> choice() const {
        return {handle->GetASCII("StyleSheet"),
                handle->GetASCII("OverlayActiveStyleSheet"),
                handle->GetASCII("ColorScheme", MainWindowParams::defaultColorScheme().c_str())};
    }

    void update() {
        const QString name = detectOverlayStyleSheetFileName();
        QString sheet = loadFromFile(name);

        // If after loading the result is still empty we need to apply some defaults
        if (sheet.isEmpty()) {
            sheet = _default;
        }
        activeText = textColour(sheet);
        activeStyleSheet = compose(sheet);

        otherStyleSheet.clear();
        otherText = QColor();
        sheet = loadFromFile(otherOfPair(name));
        if (!sheet.isEmpty()) {
            otherText = textColour(sheet);
            otherStyleSheet = compose(sheet);
        }
    }

    /** The sheet for an overlay over \a ground. The program's come
     * in pairs, one for a dark 3D view and one for a light. A theme names the
     * one for its own view, and over another a tree's names, a label or a tab
     * had the colour of what is behind them, 1.1 to 1, and the outline alone
     * to be read by, where there was one (register 923). Where the text of the
     * sheet in force is lost on the ground, the pair's other one. A sheet of
     * the user's own has no other. \a worn is the sheet the overlay has now:
     * the other one is kept until the first reads well again, or a small
     * change of a ground near the bound turned the whole panel over and back.
     */
    const QString &sheetOver(const QColor &ground, const QString &worn) const {
        // Over a middle grey, #8c8c8c, the dark sheets' text is 2.95 to 1: the
        // user saw it there and kept it (register 918). Back at #7d7d7d
        constexpr double Lost = 2.9;
        constexpr double Found = 3.6;
        if (otherStyleSheet.isEmpty() || !activeText.isValid() || !otherText.isValid()) {
            return activeStyleSheet;
        }
        const double read = OverlayManager::contrast(activeText, ground);
        const double bound = worn == otherStyleSheet ? Found : Lost;
        return read < bound && OverlayManager::contrast(otherText, ground) > read
            ? otherStyleSheet : activeStyleSheet;
    }

    /// The file of the pair's other sheet, or none
    static QString otherOfPair(const QString &name) {
        for (const auto &[dark, light] :
             {std::pair {"overlay:Dark-Outline.qss", "overlay:Light-Outline.qss"},
              std::pair {"overlay:Dark.qss", "overlay:Light.qss"}}) {
            if (name == QLatin1String(dark)) {
                return QString::fromLatin1(light);
            }
            if (name == QLatin1String(light)) {
                return QString::fromLatin1(dark);
            }
        }
        return {};
    }

    /// The sheet \a sheet with what the settings and the theme add to it
    QString compose(QString sheet) {
        // One sheet, Dark-Outline.qss, for a theme with a grey 3D view and one
        // with a blue: the second rows that show on the grey are a group's on
        // the blue (register 918)
        const QColor second = themeColour("OverlayAlternateBackgroundColor", QColor(50, 50, 50));
        sheet.replace(QLatin1String("@OverlayAlternateBackgroundColor"),
                      QStringLiteral("rgba(%1,%2,%3,120)")
                          .arg(second.red()).arg(second.green()).arg(second.blue()));

        // What the settings state goes in FRONT of the sheet: a sheet that
        // states its own for the same thing comes later and wins.
        const QColor sheetText = textColour(sheet);
        sheet.prepend(fromSettings(sheetText));
        sheet.prepend(disabledTextRule(sheetText));
        sheet = headerAtOverlayAlpha(sheet);
        // ... and these behind it: they are there only where the sheet's own
        // does not read
        sheet += buttonTextRules(sheetText);
        sheet += panelTextRules(sheetText);
        sheet += solverMessageRules();
        // ... but a popup is not over the view at all, whatever the sheet
        sheet += popupRules(sheetText);
        return sheet;
    }

    /** \a colour as it is seen on \a ground. macOS states its texts by their
     * opacity, a disabled one as black at a quarter, and the name of a colour
     * in a sheet has none: it was black, as an enabled one.
     */
    static QColor seenOn(const QColor &ground, const QColor &colour) {
        const double a = colour.alphaF();
        return QColor::fromRgbF(colour.redF() * a + ground.redF() * (1 - a),
                                colour.greenF() * a + ground.greenF() * (1 - a),
                                colour.blueF() * a + ground.blueF() * (1 - a));
    }

    /** The text of a button in an overlaid panel, where the sheet's own does
     * not read on it (register 944). A button's ground is the theme's: Classic,
     * a light theme with a dark overlay sheet, had near-white on its light
     * buttons, 1.2 to 1, in the transaction log and in any panel of an addon.
     * The title of a dock widget the same. In a task panel panelTextRules()
     * says it, for all that is there.
     *
     * The text of a button that is off is said in any case: the sheet's one
     * colour for "*" is for both, and where it reads one that is off looked
     * as one that is on. With its opacity: macOS draws such a button half
     * see-through, and what its text stands on is not the button's colour.
     * Windows 11's style leaves but a film of it, and the theme's grey was lost
     * on what is behind, 1.1 to 1: there it is the sheet's own text, dimmed
     * (register 1168).
     */
    QString buttonTextRules(const QColor &sheetText) const {
        const QPalette palette = qApp ? qApp->palette() : QPalette();
        const QColor button = themeColour("ButtonTopBackgroundColor",
                                          palette.color(QPalette::Button));
        const QColor text = themeColour("TextForegroundColor",
                                        palette.color(QPalette::ButtonText));
        if (!sheetText.isValid()) {
            return {};
        }
        const double read = OverlayManager::contrast(sheetText, button);
        const bool own = read >= Readable || OverlayManager::contrast(text, button) <= read;
        QColor disabled = themeColour(
            "TextDisabledColor", palette.color(QPalette::Disabled, QPalette::ButtonText));
        // Midway between the two that let the ground through: Windows 11's style
        // draws a button that is off at 0.30 in its light look (0.04 in the dark
        // one), macOS at 0.50. The other styles draw theirs solid
        if (disabledButtonOpacity() < 0.4) {
            // more than half of it: the film takes some of the contrast
            disabled = sheetText;
            disabled.setAlpha(160);
        }
        QString rules = QStringLiteral("\n");
        if (!own) {
            rules += QStringLiteral("QPushButton, QDockWidget { color: %1; }\n");
        }
        rules += QStringLiteral("QPushButton:disabled { color: %2; }\n");
        // Every tool button has a ground by a theme's sheet. By the style alone
        // one that raises itself has none until the pointer is on it, and the
        // sheet's text is right for it
        const QString tool = handle->GetASCII("StyleSheet").empty()
            ? QStringLiteral("QToolButton[autoRaise=\"false\"]")
            : QStringLiteral("QToolButton");
        if (!own) {
            rules += tool + QStringLiteral(" { color: %1; }\n");
        }
        rules += tool + QStringLiteral(":disabled { color: %2; }\n");
        return rules.replace(QLatin1String("%1"), text.name())
            .replace(QLatin1String("%2"), withOpacity(disabled));
    }

    /// How opaque the style in force draws a button that is off, 0 to 1
    static double disabledButtonOpacity() {
        QPushButton button;
        button.setEnabled(false);
        button.resize(64, 32);
        QImage image(button.size(), QImage::Format_ARGB32_Premultiplied);
        image.fill(Qt::transparent);
        button.render(&image, QPoint(), QRegion(), QWidget::DrawChildren);
        return qAlpha(image.pixel(image.width() / 2, image.height() / 2)) / 255.0;
    }

    /** The text of whatever is off in an overlaid panel: the sheet's own at
     * half its opacity. The sheet gives "*" one colour, on and off alike, and
     * a check box, a radio button or a label that is off looked as one that
     * is on (register 1130). Not the theme's colour for it, which is for the
     * theme's ground: here it is the 3D view's, any there is.
     */
    static QString disabledTextRule(const QColor &sheetText) {
        if (!sheetText.isValid()) {
            return {};
        }
        QColor half = sheetText;
        half.setAlpha(128);
        return QStringLiteral("*:disabled { color: %1; }\n").arg(withOpacity(half));
    }

    /// The name of a colour in a sheet, its opacity in it
    static QString withOpacity(const QColor &colour) {
        return QStringLiteral("rgba(%1,%2,%3,%4)")
            .arg(colour.red()).arg(colour.green()).arg(colour.blue()).arg(colour.alpha());
    }

    /// The colour a sheet gives every text, its rule for "*", or none
    static QColor textColour(const QString &sheet) {
        QString rules = sheet;
        static const QRegularExpression comment(QStringLiteral("/\\*.*?\\*/"),
                                                QRegularExpression::DotMatchesEverythingOption);
        rules.remove(comment);
        static const QRegularExpression all(QStringLiteral(
            "(?:^|\\})\\s*\\*\\s*\\{([^}]*)\\}"));
        static const QRegularExpression colour(QStringLiteral(
            "(?:^|;)\\s*color\\s*:\\s*(?:(#\\w+|[a-zA-Z]+)|rgb\\(\\s*(\\d+)\\s*,"
            "\\s*(\\d+)\\s*,\\s*(\\d+)\\s*\\))"));
        const auto found = colour.match(all.match(rules).captured(1));
        if (!found.hasMatch()) {
            return {};
        }
        if (!found.captured(1).isEmpty()) {
            return QColor(found.captured(1));
        }
        return QColor(found.captured(2).toInt(), found.captured(3).toInt(),
                      found.captured(4).toInt());
    }

    /// What WCAG 2 asks of a text of a panel's size
    static constexpr double Readable = 4.5;

    /** The text of an overlaid task panel, where the sheet's own does not read
     * on it (register 899). The panel's ground is the theme's
     * (docs/HandsOnQueue.md entry 69), the sheet's text is for what lies
     * behind the overlay, and the two need not go together: Classic is a
     * light theme that names a dark sheet, for its dark 3D view, and its task
     * panels had near-white text on light boxes and buttons, 1.0 to 1.2 to 1.
     * There the panel's text, its fields and its lists are the theme's, as in
     * a docked panel. Asked of the two colours, not of the theme's name: a
     * sheet somebody chose for another theme gets the same.
     */
    QString panelTextRules(const QColor &sheetText) {
        const QPalette palette = qApp ? qApp->palette() : QPalette();
        const QColor panel = themeColour("DialogBackgroundColor", palette.color(QPalette::Window));
        const QColor text = themeColour("TextForegroundColor", palette.color(QPalette::WindowText));
        const QColor field = themeColour("TextEditFieldBackgroundColor",
                                         palette.color(QPalette::Base));
        panelField = field;
        const double read = sheetText.isValid()
            ? OverlayManager::contrast(sheetText, panel) : Readable;
        if (read >= Readable || OverlayManager::contrast(text, panel) <= read) {
            return {};
        }
        const QColor disabled = themeColour(
            "TextDisabledColor",
            seenOn(panel, palette.color(QPalette::Disabled, QPalette::WindowText)));
        // the second rows of a list, and a group box's ground: the panel's
        // colour, a shade off the field's
        const QColor band = field.lightness() < 128 ? field.lighter(125) : field.darker(106);
        return QStringLiteral(
                   "\n"
                   "Gui--TaskView--TaskView QPushButton,"
                   " Gui--TaskView--TaskPanelHost QPushButton { color: %1; }\n"
                   "Gui--TaskView--TaskView QPushButton:disabled,"
                   " Gui--TaskView--TaskPanelHost QPushButton:disabled { color: %2; }\n"
                   "QSint--ActionGroup QToolButton[class=\"header\"] { color: %1; }\n"
                   "QSint--ActionGroup QFrame[class=\"content\"] * {"
                   " color: %1; alternate-background-color: %4; }\n"
                   "QSint--ActionGroup QFrame[class=\"content\"] QComboBox,"
                   " QSint--ActionGroup QFrame[class=\"content\"] QLineEdit,"
                   " QSint--ActionGroup QFrame[class=\"content\"] QAbstractSpinBox,"
                   " QSint--ActionGroup QFrame[class=\"content\"] QTextEdit,"
                   " QSint--ActionGroup QFrame[class=\"content\"] QPlainTextEdit,"
                   " QSint--ActionGroup QFrame[class=\"content\"] QAbstractItemView {"
                   " background-color: %3; }\n"
                   "QSint--ActionGroup QFrame[class=\"content\"] QTabBar::tab,"
                   " QSint--ActionGroup QFrame[class=\"content\"] QHeaderView::section {"
                   " color: %1; background-color: %4; }\n"
                   "QSint--ActionGroup QFrame[class=\"content\"] QTabBar::tab:selected {"
                   " background-color: %3; }\n"
                   "QSint--ActionGroup QFrame[class=\"content\"] *:disabled { color: %2; }\n")
            .arg(text.name(), disabled.name(), field.name(), band.name());
    }

    /** The solver's message in an overlaid task panel, in its state's colour
     * (register 1440). The theme's sheet gives it, but one colour for
     * everything in the overlay's own sheet hid it: a widget's sheet goes
     * before the program's, whatever the two rules are for. The panel's ground
     * is the theme's, and so are the colours; where the theme names none, those
     * of Light.yaml or Dark.yaml, whichever is for such a ground.
     */
    static QString solverMessageRules() {
        struct Message
        {
            const char *state;
            const char *name;
            const char *onLight;
            const char *onDark;
        };
        static const Message messages[] = {
            {"conflicting_constraints", "SketcherConflictingConstraintsColor", "#9d0000", "#fc6c6c"},
            {"malformed_constraints", "SketcherMalformedConstraintsColor", "#9d0000", "#fc6c6c"},
            {"redundant_constraints", "SketcherRedundantConstraintsColor", "#ab4d00", "#ffa256"},
            {"partially_redundant_constraints", "SketcherPartiallyRedundantConstraintsColor",
             "#005991", "#77cbff"},
            {"solver_failed", "SketcherSolverFailedColor", "#9d0000", "#ff9090"},
            {"fully_constrained", "SketcherFullyConstrainedColor", "#278100", "#8cff5b"},
        };
        const QPalette palette = qApp ? qApp->palette() : QPalette();
        const QColor panel = themeColour("DialogBackgroundColor", palette.color(QPalette::Window));
        const bool dark = panel.lightness() < 128;
        QString rules = QStringLiteral("\n");
        for (const Message &message : messages) {
            const QColor colour = themeColour(
                message.name, QColor(QLatin1String(dark ? message.onDark : message.onLight)));
            rules += QStringLiteral("QSint--ActionGroup QFrame[class=\"content\"]"
                                    " Gui--StatefulLabel[state=\"%1\"] { color: %2; }\n")
                         .arg(QLatin1String(message.state), colour.name());
        }
        return rules;
    }

    /** A popup of an overlaid panel, a frame of the class "popup" (register
     * 1121). It is a child of the panel, and took the sheet's text with it,
     * which is for what lies behind the overlay; but it is a window of its
     * own, on a ground of its own. In Classic, over a dark view, the names of
     * its check boxes were
     * near-white on light, 1.0 to 1; in every theme its disabled buttons
     * looked enabled, the sheet's text being one for both. So its ground and
     * its texts are from one hand, the theme's, or where that names none the
     * application's palette, as when the panel is docked.
     */
    QString popupRules(const QColor &sheetText) const {
        if (!sheetText.isValid()) {
            return {};
        }
        const QPalette palette = qApp ? qApp->palette() : QPalette();
        const QColor ground = themeColour("DialogBackgroundColor", palette.color(QPalette::Window));
        const QColor field = themeColour("TextEditFieldBackgroundColor",
                                         palette.color(QPalette::Base));
        const QColor text = themeColour("TextForegroundColor",
                                        seenOn(ground, palette.color(QPalette::WindowText)));
        const QColor disabled = themeColour(
            "TextDisabledColor",
            seenOn(ground, palette.color(QPalette::Disabled, QPalette::WindowText)));
        const QColor band = field.lightness() < 128 ? field.lighter(125) : field.darker(106);
        return QStringLiteral(
                   "\n"
                   "QFrame[class=\"popup\"] { background-color: %1; }\n"
                   "QFrame[class=\"popup\"] * { color: %2; alternate-background-color: %5; }\n"
                   "QFrame[class=\"popup\"] *:disabled { color: %3; }\n"
                   "QFrame[class=\"popup\"] QAbstractItemView,"
                   " QFrame[class=\"popup\"] QLineEdit { background-color: %4; }\n")
            .arg(ground.name(), text.name(), disabled.name(), field.name(), band.name());
    }

    /** A list's column header in an overlay (docs/HandsOnQueue.md entry
     * 138, the reporter 2026-10-16: "header background colour follow
     * stylesheet. alpha follow item background"): the sheet's colour for
     * QHeaderView::section, at View/DockOverlayAlpha -- the sheets carried
     * an opacity of their own, 10 of 255 in Dark-Outline.qss, and the
     * headers of the property and selection views were all but clear. The
     * selection view's "Picked object list" check box, on nothing of its
     * own, gets the same ground.
     */
    static QString headerAtOverlayAlpha(const QString &sheet) {
        static const QRegularExpression block(
            QStringLiteral("QHeaderView::section\\s*\\{[^}]*\\}"));
        static const QRegularExpression ground(QStringLiteral(
            "(background(?:-color)?\\s*:\\s*)rgba?\\(\\s*(\\d+)\\s*,\\s*(\\d+)\\s*,"
            "\\s*(\\d+)\\s*(?:,\\s*[\\d.]+\\s*)?\\)"));
        const int alpha = OverlayManager::overlayAlpha();
        QString out;
        QString colour;
        qsizetype last = 0;
        auto blocks = block.globalMatch(sheet);
        while (blocks.hasNext()) {
            const auto found = blocks.next();
            out += sheet.mid(last, found.capturedStart() - last);
            QString rule = found.captured(0);
            const auto first = ground.match(rule);
            if (first.hasMatch() && colour.isEmpty()) {
                colour = QStringLiteral("rgba(%1,%2,%3,%4)")
                             .arg(first.captured(2), first.captured(3), first.captured(4))
                             .arg(alpha);
            }
            rule.replace(ground, QStringLiteral("\\1rgba(\\2,\\3,\\4,%1)").arg(alpha));
            out += rule;
            last = found.capturedEnd();
        }
        out += sheet.mid(last);
        if (!colour.isEmpty()) {
            out += QStringLiteral("\nQCheckBox#SelectionViewPickList {"
                                  " background-color: %1; padding: 1px 4px; }\n")
                       .arg(colour);
        }
        return out;
    }

    /** The rules the settings make (docs/HandsOnQueue.md entry 69): a task
     * panel's ground, overlaid or shown in its view, is the theme's own
     * panel colour at View/DockOverlayAlpha. The sheets carried a grey of
     * their own for it, at an opacity of their own. What is inside the
     * panel has no second ground over that one.
     */
    static QString fromSettings(const QColor &sheetText) {
        const QPalette palette = qApp ? qApp->palette() : QPalette();
        const QColor panel = themeColour("DialogBackgroundColor", palette.color(QPalette::Window));
        const int alpha = OverlayManager::overlayAlpha();
        QString rules = QStringLiteral(
                   "QSint--ActionGroup QFrame[class=\"content\"] {"
                   " background-color: rgba(%1,%2,%3,%4); }\n"
                   "QSint--ActionGroup QFrame[class=\"content\"] > QWidget {"
                   " background-color: transparent; }\n"
                   // Deeper in the panel a theme's ground for every QWidget
                   // (Dark.qss #7F7F7F) is painted by what draws a styled
                   // ground of its own: a group box, a bare frame (entry
                   // 220, the reporter: "dimension edit panel groupbox has
                   // opaque background in overlay transparent mode"; Pad's,
                   // Hole's DrillFrame alike). ".QFrame" is that class only,
                   // not a label, a list or a text box.
                   "QSint--ActionGroup QFrame[class=\"content\"] QGroupBox,"
                   " QSint--ActionGroup QFrame[class=\"content\"] .QFrame {"
                   " background-color: transparent; }\n")
            .arg(panel.red())
            .arg(panel.green())
            .arg(panel.blue())
            .arg(alpha);

        // The lists of a task panel laid over the picture in its view, see-
        // through as an overlaid dock's (docs/HandsOnQueue.md entry 208, the
        // reporter: "See-through like dock"). The sheets say so for a
        // TaskView's lists (entry 184); the host holds no TaskView. This
        // sheet is on the host only while it is over the picture.
        rules += QStringLiteral(
                   "Gui--TaskView--TaskPanelHost QTreeView,"
                   " Gui--TaskView--TaskPanelHost QListView,"
                   " Gui--TaskView--TaskPanelHost QTableView {"
                   " background: rgba(0, 0, 0, 0.01); }\n");

        // A scroll bar of an overlaid panel (docs/HandsOnQueue.md entry 88):
        // nothing of it but the handle, in the theme's own colours for it at
        // View/DockOverlayAlpha, hovered and pressed too. The borders keep
        // their widths -- they are where the two ends are -- and lose their
        // colour.
        const QColor top = themeColour("ButtonTopBackgroundColor", palette.color(QPalette::Button));
        const QColor bottom = themeColour("ButtonBottomBackgroundColor", top);
        const QColor hover = themeColour("GeneralBackgroundHoverColor",
                                         palette.color(QPalette::Midlight));
        auto rgba = [alpha](const QColor &c) {
            return QStringLiteral("rgba(%1,%2,%3,%4)")
                .arg(c.red()).arg(c.green()).arg(c.blue()).arg(alpha);
        };
        rules += QStringLiteral(
                   "QScrollBar:horizontal, QScrollBar:vertical {"
                   " background-color: transparent; border-color: transparent; }\n"
                   "QScrollBar::add-page, QScrollBar::sub-page {"
                   " background-color: transparent; }\n"
                   "QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,"
                   " QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,"
                   " QScrollBar::add-line:horizontal:hover, QScrollBar::sub-line:horizontal:hover,"
                   " QScrollBar::add-line:vertical:hover, QScrollBar::sub-line:vertical:hover {"
                   " background-color: transparent; border-color: transparent; }\n"
                   "QScrollBar::left-arrow, QScrollBar::right-arrow,"
                   " QScrollBar::up-arrow, QScrollBar::down-arrow,"
                   " QScrollBar::left-arrow:hover, QScrollBar::right-arrow:hover,"
                   " QScrollBar::up-arrow:hover, QScrollBar::down-arrow:hover {"
                   " border-image: none; image: none; background-color: transparent; }\n"
                   "QScrollBar::handle:horizontal { border-color: transparent;"
                   " background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1,"
                   " stop:0 %1, stop:1 %2); }\n"
                   "QScrollBar::handle:vertical { border-color: transparent;"
                   " background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0,"
                   " stop:0 %1, stop:1 %2); }\n"
                   "QScrollBar::handle:horizontal:hover, QScrollBar::handle:vertical:hover,"
                   " QScrollBar::handle:horizontal:pressed, QScrollBar::handle:vertical:pressed {"
                   " border-color: transparent; background-color: %3; }\n")
            .arg(rgba(top), rgba(bottom), rgba(hover));

        // The selection view's lists on the ground the report view and the
        // console have overlaid -- the theme's for text views, as docked
        // (entry 121) -- and not the sheets' grey for trees, where the panel
        // is not see-through; see-through, a sheet's grounds are not painted
        // (docs/HandsOnQueue.md entry 140, the reporter 2026-10-15 13:58:
        // "make selection view background the same as others (python
        // console/report view) in non-transparent overlay mode")
        const QColor text = themeColour("TextEditFieldBackgroundColor",
                                        palette.color(QPalette::Base));
        // ... unless the sheet's text is lost on it: the sheet's own then
        if (sheetText.isValid() && OverlayManager::contrast(sheetText, text) < Readable) {
            return rules;
        }
        rules += QStringLiteral(
                   "Gui--DockWnd--SelectionView QTreeView {"
                   " background-color: rgb(%1,%2,%3); }\n")
            .arg(text.red())
            .arg(text.green())
            .arg(text.blue());
        return rules;
    }

    /// A colour of the theme in force, or \a fallback where the theme has none
    static QColor themeColour(const char *name, const QColor &fallback) {
        if (Application::Instance) {
            if (auto manager = Application::Instance->styleParameterManager()) {
                const Base::Color colour = manager->resolve(
                    StyleParameters::ParameterDefinition<Base::Color> {
                        name,
                        Base::Color(float(fallback.redF()), float(fallback.greenF()),
                                    float(fallback.blueF()), float(fallback.alphaF()))});
                return QColor::fromRgbF(colour.r, colour.g, colour.b, colour.a);
            }
        }
        return fallback;
    }

    ParameterGrp::handle handle;
    QString activeStyleSheet;
    /// The other sheet of the pair, for a view the active one's text is lost
    /// on (sheetOver()); empty for a sheet that has none
    QString otherStyleSheet;
    /// The text colours of the two
    QColor activeText;
    QColor otherText;
    /// The theme's ground for a list, for the ones of an overlaid task panel
    /// whose text does not read on the 3D view's colour (paintRowBands())
    QColor panelField;
    bool hideTab = false;
    std::array<std::string, 3> seen;

private:
    /// Whether the UI the overlay sits on is currently light.
    static bool isLightUi(const QString& mainStyleSheet) {
#if QT_VERSION >= QT_VERSION_CHECK(6, 5, 0)
        if (qApp) {
            // The scheme in effect: what MainWindow/ColorScheme pinned, or the
            // desktop's own setting when nothing is pinned.
            return qApp->styleHints()->colorScheme() == Qt::ColorScheme::Light;
        }
#endif
        // Nothing to ask: a theme carrying no stylesheet is the classic light one.
        return mainStyleSheet.isEmpty();
    }

    QString detectOverlayStyleSheetFileName() const {
        QString mainStyleSheet = QString::fromUtf8(handle->GetASCII("StyleSheet").c_str());
        QString overlayStyleSheet = QString::fromUtf8(handle->GetASCII("OverlayActiveStyleSheet").c_str());

        if (overlayStyleSheet.isEmpty()) {
            // User did not choose any stylesheet, so match the surrounding UI.
            // The stylesheet name alone cannot tell: a theme may ship none at all
            // (FreeCAD Classic) and still be light, because its palette is pinned
            // through MainWindow/ColorScheme. Ask for the scheme in effect, and
            // keep the name test for themes whose palette says nothing useful.
            if (mainStyleSheet.contains(QStringLiteral("light"), Qt::CaseInsensitive)
                || isLightUi(mainStyleSheet)) {
                overlayStyleSheet = QStringLiteral("overlay:Light-Outline.qss");
            }
            else {
                // by default FreeCAD uses somewhat dark background for 3D View.
                // if user has not explicitly selected light theme, the "Dark Outline" looks best
                overlayStyleSheet = QStringLiteral("overlay:Dark-Outline.qss");
            }
        }
        else if (!overlayStyleSheet.isEmpty() && !QFile::exists(overlayStyleSheet)) {
            // User did choose one of predefined stylesheets, we need to qualify it with namespace
            overlayStyleSheet = QStringLiteral("overlay:%1").arg(overlayStyleSheet);
        } 

        return overlayStyleSheet;
    }

    static QString loadFromFile(const QString& name) {
        if (name.isEmpty() || !QFile::exists(name)) {
            return {};
        }

        QFile file(name);

        if (file.open(QFile::ReadOnly)) {
            return QTextStream(&file).readAll();
        }
        return {};
    }

    static const QString _default;
};

const QString OverlayStyleSheet::_default = QStringLiteral(
        "* {alternate-background-color: rgba(250,250,250,120)}"

        // (not the text views: the report view and the console keep the
        // theme's ground, as docked -- docs/HandsOnQueue.md entry 121)
        "QComboBox, QComboBox:editable, QComboBox:!editable, QLineEdit,"
        "QAbstractSpinBox, QDateEdit, QDateTimeEdit,"
        "Gui--PropertyEditor--PropertyEditor QLabel "
            "{background : palette(base);}"

        "QScrollBar { background: rgba(0,0,0,10);}"
        "QTabWidget::pane { background-color: transparent; border: transparent }"
        "Gui--OverlayTabWidget { qproperty-effectColor: rgba(0,0,0,0) }"
        "Gui--OverlayTabWidget::pane { background-color: rgba(250,250,250,80) }"

        "QTabBar {border : none;}"
        "QTabBar::tab {color: palette(text);"
                        "background-color: rgba(100,100,100,50);"
                        "padding: 5px}"
        "QTabBar::tab:selected {background-color: rgba(250,250,250,80);}"
        "QTabBar::tab:hover {background-color: rgba(250,250,250,200);}"

        "QHeaderView { background:transparent }"
        "QHeaderView::section {color: palette(text);"
                                "background-color: rgba(250,250,250,50);"
                                "border: 1px solid palette(dark);"
                                "padding: 2px}"

        "QTreeView, QListView, QTableView {"
                    "background: rgb(250,250,250);"
                    "border: transparent;"
                    "selection-background-color: rgba(94, 144, 250, 0.7);}"
        "QListView::item:selected, QTreeView::item:selected {"
                    "background-color: rgba(94, 144, 250, 0.7);}"

        "Gui--PropertyEditor--PropertyEditor {"
                    "border: 1px solid palette(dark);"
                    "qproperty-groupTextColor: rgb(100, 100, 100);"
                    "qproperty-groupBackground: rgba(180, 180, 180, 0.7);}"

        "QToolTip {background-color: rgba(250,250,250,180);}"

        "Gui--TreeWidget QHeaderView:section {"
                    "height: 0px;"
                    "background-color: transparent;"
                    "padding: 0px;"
                    "border: transparent;}"

        "Gui--CallTipsList::item { background-color: rgba(200,200,200,200);}"
        "Gui--CallTipsList::item::selected { background-color: palette(highlight);}"

        "QPushButton { background: rgba(250,250,250,80);padding: 2px 4px;}"
        "QPushButton::hover { background: rgba(250,250,250,200);}"
        "QPushButton::focus { background: rgba(250,250,250,255);}"
        "QPushButton::pressed { background-color: #5e90fa;"
                                    "border: 1px inset palette(dark) }"
        "QPushButton::checked { background: rgba(100,100,100,100);"
                                    "border: 1px inset palette(dark) }"
        "QPushButton::checked:hover { background: rgba(150,150,150,200);"
                                            "border: 1px inset palette(dark) }"
        "Gui--OverlayToolButton { background: transparent; padding: 0px; border: none }"
        "Gui--OverlayTitleBar,"
        "Gui--OverlaySplitterHandle { background-color: rgba(200, 200, 200, 150); }"
        "QWidget#ClippingScrollAreaContents, "
        "QScrollArea#ClippingScrollArea { border: none; background-color: #a0e6e6e6; }"
        "Gui--PropertyEditor--PropertyEditor > QWidget > QPushButton {text-align:left;padding-left:2px;}"
    );

// -----------------------------------------------------------

struct OverlayInfo {
    const char *name;
    OverlayTabWidget *tabWidget;
    Qt::DockWidgetArea dockArea;
    std::unordered_map<QDockWidget*, OverlayInfo*> &overlayMap;
    ParameterGrp::handle hGrp;
    fastsignals::scoped_connection conn;
    /// "Show this task panel in its view", on this overlay's own title bar:
    /// shown while the Tasks are in this overlay and have a panel to send
    /// (OverlayManager::Private::syncTaskHostAction())
    QAction actTaskHost;

    OverlayInfo(QWidget *parent,
                const char *name,
                Qt::DockWidgetArea pos,
                std::unordered_map<QDockWidget*, OverlayInfo*> &map)
        : name(name), dockArea(pos), overlayMap(map)
    {
        tabWidget = new OverlayTabWidget(parent, dockArea);
        tabWidget->setObjectName(QString::fromUtf8(name));
        tabWidget->getProxyWidget()->setObjectName(tabWidget->objectName() + QStringLiteral("Proxy"));
        tabWidget->setMovable(true);
        hGrp = App::GetApplication().GetUserParameter().GetGroup("BaseApp")
                            ->GetGroup("MainWindow")->GetGroup("DockWindows")->GetGroup(name);
        conn = App::GetApplication().GetUserParameter().signalParamChanged.connect(
            [this](ParameterGrp *Param, ParameterGrp::ParamType, const char *Name, const char *) {
                if (hGrp == Param && Name && !tabWidget->isSaving()) {
                    // This will prevent saving settings which will mess up the
                    // just restored ones
                    tabWidget->restore(nullptr); 
                    OverlayManager::instance()->reload();
                }
            });
    }

    bool addWidget(QDockWidget *dock, bool forced=true) {
        if(!dock)
            return false;
        if(tabWidget->dockWidgetIndex(dock) >= 0)
            return false;
        overlayMap[dock] = this;
        bool visible = dock->isVisible();

        auto focus = qApp->focusWidget();
        if(focus && findTabWidget(focus) != tabWidget)
            focus = nullptr;

        tabWidget->addWidget(dock, dock->windowTitle());

        if(focus) {
            tabWidget->setCurrent(dock);
            focus = qApp->focusWidget();
            if(focus)
                focus->clearFocus();
        }

        if(forced) {
            auto mw = getMainWindow();
            for(auto d : mw->findChildren<QDockWidget*>()) {
                if(mw->dockWidgetArea(d) == dockArea
                        && d->toggleViewAction()->isChecked())
                {
                    addWidget(d, false);
                }
            }
            if(visible) {
                dock->show();
                tabWidget->setCurrent(dock);
            }
        } else
            tabWidget->saveTabs();
        return true;
    }

    void removeWidget() {
        if(!tabWidget->count())
            return;

        // The focus as it is, before the panel is hidden: hidden with the focus
        // in it, Qt hands the focus to the next widget in the window's chain --
        // the Start page, after a status bar toggled with no document open --
        // and the MDI area makes that view the active one, over which the
        // overlays then hide themselves (register 754). It goes to the active
        // view instead, and comes back to where it was below.
        QPointer<QWidget> focus = qApp->focusWidget();
        if (focus && tabWidget->isAncestorOf(focus)) {
            if (auto view = getMainWindow()->activeWindow())
                view->setFocus();
        }

        tabWidget->hide();

        QDockWidget *lastDock = tabWidget->currentDockWidget();
        if(lastDock)
            tabWidget->removeWidget(lastDock);
        while(tabWidget->count()) {
            QDockWidget *dock = tabWidget->dockWidget(0);
            if(!dock) {
                tabWidget->removeTab(0);
                continue;
            }
            tabWidget->removeWidget(dock, lastDock);
            lastDock = dock;
        }

        if(focus)
            focus->setFocus();

        tabWidget->saveTabs();
    }

    void save()
    {
    }

    void restore()
    {
        tabWidget->restore(hGrp);
        for(int i=0,c=tabWidget->count();i<c;++i) {
            auto dock = tabWidget->dockWidget(i);
            if(dock)
                overlayMap[dock] = this;
        }
    }
};

enum class ToggleMode {
    Unset,
    Set,
    Toggle,
    Transparent,
    Check,
};

namespace {
/// Tells the manager when something registered with addCover() changes what
/// it covers
class CoverWatch : public QObject
{
public:
    explicit CoverWatch(OverlayManager *manager)
        : QObject(manager), manager(manager)
    {}
    bool eventFilter(QObject *, QEvent *ev) override
    {
        switch (ev->type()) {
        case QEvent::Move:
        case QEvent::Resize:
        case QEvent::Show:
        case QEvent::Hide:
        case QEvent::ParentChange:
            Q_EMIT manager->coverChanged();
            break;
        default:
            break;
        }
        return false;
    }
    OverlayManager *manager;
};
} // anonymous namespace

class OverlayManager::Private {
public:

    QPointer<QWidget> lastIntercept;
    QTimer _timer;
    QTimer _reloadTimer;

    bool mouseTransparent = false;
    bool intercepting = false;

    std::unordered_map<QDockWidget*, OverlayInfo*> _overlayMap;
    /// A panel closed by the user while it was in an overlay: where it was,
    /// to go back to when it is opened again from the same entry
    struct ClosedMember {
        QPointer<QDockWidget> dock;
        OverlayInfo *overlay;
        int index;
        QList<int> sizes;
        QStringList members;
    };
    std::vector<ClosedMember> _closedMembers;
    OverlayInfo _left;
    OverlayInfo _right;
    OverlayInfo _top;
    OverlayInfo _bottom;
    std::array<OverlayInfo*,4> _overlayInfos;
    QCursor _cursor;

    // The cursor shown over a clear spot of a panel, where the mouse passes
    // through: the one of the widget under the panel the events go to, set
    // on the panel (its children with a cursor of their own keep theirs)
    QPointer<OverlayTabWidget> _cursorPanel;
    QPointer<QWidget> _cursorTarget;
    bool _panelHadCursor = false;
    QCursor _panelCursor;
    // a cursor set sends a CursorChange to the window too, an ancestor of
    // the target: not taken for the target's own change
    bool _settingCursor = false;

    QPoint _lastPos;

    QAction _actClose;
    QAction _actFloat;
    QAction _actOverlay;
    /// Where task panels are shown: checked while they are in their views
    QAction _actTaskHost;
    QList<QAction*> _actions;
    /// The title bar of the dock that holds the task view
    QList<QAction*> _taskActions;

    QPointer<QWidget> _trackingWidget;
    OverlayTabWidget *_trackingOverlay = nullptr;

    bool updateStyle = false;
    QTime wheelDelay;
    QPoint wheelPos;
    /// Where the wheel went while wheelDelay holds: to the view, under a
    /// panel or beside one (true), or to a panel (false). A wheel that goes
    /// on stays there wherever the pointer moves (docs/HandsOnQueue.md
    /// entry 150).
    bool wheelThrough = false;

    std::map<QString, OverlayTabWidget*> _dockWidgetNameMap;

    bool raising = false;
    /// The manager is made: set by its constructor's last line
    bool ready = false;

    /// What is laid over views beside the docks (OverlayManager::addCover),
    /// and the watcher that tells when one of them moves, shows or hides
    QList<QWidget*> covers;
    QObject *coverWatch = nullptr;

    OverlayManager::ReloadMode curReloadMode = OverlayManager::ReloadMode::ReloadPending;

    Private(OverlayManager *host, QWidget *parent)
        :_left(parent,"OverlayLeft", Qt::LeftDockWidgetArea,_overlayMap)
        ,_right(parent,"OverlayRight", Qt::RightDockWidgetArea,_overlayMap)
        ,_top(parent,"OverlayTop", Qt::TopDockWidgetArea,_overlayMap)
        ,_bottom(parent,"OverlayBottom",Qt::BottomDockWidgetArea,_overlayMap)
        ,_overlayInfos({&_left,&_right,&_top,&_bottom})
        ,_actions({&_actOverlay,&_actFloat,&_actClose})
    {
        _Overlays = {OverlayTabWidget::_LeftOverlay, 
                     OverlayTabWidget::_RightOverlay,
                     OverlayTabWidget::_TopOverlay,
                     OverlayTabWidget::_BottomOverlay};

        // Every pass of the layout, whichever way it ends, is told to
        // whoever lays itself out against the docks (occupied())
        connect(&_timer, &QTimer::timeout, [this, host](){
            onTimer();
            Q_EMIT host->layoutChanged();
            Q_EMIT host->coverChanged();
        });
        _timer.setSingleShot(true);

        coverWatch = new CoverWatch(host);

        _reloadTimer.setSingleShot(true);
        connect(&_reloadTimer, &QTimer::timeout, [this]() {
            for (auto &o : _overlayInfos) {
                o->tabWidget->restore(nullptr); // prevent saving setting first
                o->removeWidget();
            }
            // Each panel registers again every dock its members name, the
            // closed ones it leaves out included (register 755): one named
            // by a layout before and by none now is no panel's any more, and
            // opening it docks it.
            _dockWidgetNameMap.clear();
            for (auto &o : _overlayInfos)
                o->restore();
            // A dock the new layout puts in no panel -- Classic after a light
            // or dark theme -- is in none any more: still counted as in one,
            // it was passed over by every F4 after (register 931). After the
            // restore, which asks which docks were in a panel
            for (auto it = _overlayMap.begin(); it != _overlayMap.end();) {
                if (it->second->tabWidget->dockWidgetIndex(it->first) < 0)
                    it = _overlayMap.erase(it);
                else
                    ++it;
            }
            refresh();
        });

        connect(qApp, &QApplication::focusChanged, host, &OverlayManager::onFocusChanged);

        Application::Instance->signalActivateView.connect([this](const MDIView *) {
            refresh();
        });
        Application::Instance->signalInEdit.connect([this](const ViewProviderDocumentObject &) {
            refresh();
        });
        Application::Instance->signalResetEdit.connect([this](const ViewProviderDocumentObject &) {
            refresh();
        });

        _actOverlay.setData(QStringLiteral("OBTN Overlay"));
        _actFloat.setData(QStringLiteral("OBTN Float"));
        _actClose.setData(QStringLiteral("OBTN Close"));
        _actTaskHost.setData(QStringLiteral("OBTN TaskHost"));
        _taskActions = _actions;
        _taskActions.prepend(&_actTaskHost);
        QObject::connect(&_actTaskHost, &QAction::triggered, host, &OverlayManager::onAction);
        // The preference is the truth: whoever switched it, the button
        // shows it
        Control().signalHostChanged.connect([this]() {
            syncTaskHostAction();
        });
        // ... and so is the page the Tasks tab shows: asked a turn later,
        // when the task view has done showing it
        Control().signalDialogActivated.connect([this](const TaskOwner &) {
            QTimer::singleShot(0, &_actTaskHost, [this]() {
                syncTaskHostAction();
            });
        });

        retranslate();
        refreshIcons();

        for(auto action : _actions) {
            QObject::connect(action, &QAction::triggered, host, &OverlayManager::onAction);
        }
        for(auto o : _overlayInfos) {
            for(auto action : o->tabWidget->actions()) {
                QObject::connect(action, &QAction::triggered, host, &OverlayManager::onAction);
            }
            // An overlaid dock has no title bar of its own: the overlay's is
            // shared by the docks in it, and it did not carry the button that
            // shows a task panel in its view -- with the Tasks overlaid there
            // was no such button anywhere (docs/HandsOnQueue.md entry 103).
            // Each overlay has one, shown while the Tasks are in it.
            o->actTaskHost.setData(QStringLiteral("OBTN TaskHost"));
            o->actTaskHost.setIcon(_actTaskHost.icon());
            o->actTaskHost.setVisible(false);
            QObject::connect(&o->actTaskHost, &QAction::triggered, host, []() {
                if (auto taskView = Control().taskPanel())
                    taskView->sendShownToView();
            });
            o->tabWidget->setTitleBar(createTitleBar(o->tabWidget));
        }

        QIcon px = BitmapFactory().pixmap("cursor-through");
        _cursor = QCursor(px.pixmap(32,32), 10, 9);
    }

    void refreshIcons()
    {
        _actFloat.setIcon(BitmapFactory().pixmap("qss:overlay/float.svg"));
        _actOverlay.setIcon(BitmapFactory().pixmap("qss:overlay/overlay.svg"));
        _actClose.setIcon(BitmapFactory().pixmap("qss:overlay/close.svg"));
        _actTaskHost.setIcon(BitmapFactory().pixmap("qss:overlay/taskhost.svg"));
        for (auto o : _overlayInfos)
            o->actTaskHost.setIcon(_actTaskHost.icon());
        for (OverlayTabWidget *tabWidget : _Overlays) {
            tabWidget->refreshIcons();
            for (auto handle : tabWidget->findChildren<OverlaySplitterHandle*>())
                handle->refreshIcons();
        }
    }

    void interceptEvent(QWidget *, QEvent *);

    static QCursor effectiveCursor(QWidget *w)
    {
        for (; w; w = w->parentWidget()) {
            if (w->testAttribute(Qt::WA_SetCursor))
                return w->cursor();
        }
        return QCursor(Qt::ArrowCursor);
    }

    void showThroughCursor(OverlayTabWidget *panel, QWidget *target)
    {
        if (!panel || !target)
            return;
        if (_cursorPanel != panel) {
            restoreThroughCursor();
            _cursorPanel = panel;
            _panelHadCursor = panel->testAttribute(Qt::WA_SetCursor);
            _panelCursor = panel->cursor();
        }
        _cursorTarget = target;
        setPanelCursor(effectiveCursor(target));
    }

    void setPanelCursor(const QCursor &cursor)
    {
        if (!_cursorPanel || _settingCursor)
            return;
        if (_cursorPanel->testAttribute(Qt::WA_SetCursor) && _cursorPanel->cursor() == cursor)
            return;
        Base::StateLocker guard(_settingCursor);
        _cursorPanel->setCursor(cursor);
    }

    void restoreThroughCursor()
    {
        if (_cursorPanel && !_settingCursor) {
            Base::StateLocker guard(_settingCursor);
            if (_panelHadCursor)
                _cursorPanel->setCursor(_panelCursor);
            else
                _cursorPanel->unsetCursor();
        }
        _cursorPanel = nullptr;
        _cursorTarget = nullptr;
    }

    void setMouseTransparent(bool enabled)
    {
        if (mouseTransparent == enabled)
            return;
        mouseTransparent = enabled;
        for (OverlayTabWidget *tabWidget : _Overlays) {
            tabWidget->setAttribute(
                    Qt::WA_TransparentForMouseEvents, enabled);
            tabWidget->touch();
        }
        refresh();
        if(!enabled)
            qApp->restoreOverrideCursor();
        else
            qApp->setOverrideCursor(_cursor);
    }

    bool toggleOverlay(QDockWidget *dock, ToggleMode toggle, int dockPos=Qt::NoDockWidgetArea)
    {
        if(!dock)
            return false;

        auto it = _overlayMap.find(dock);
        if(it != _overlayMap.end()) {
            auto o = it->second;
            switch(toggle) {
            case ToggleMode::Transparent:
                o->tabWidget->setTransparent(!o->tabWidget->isTransparent());
                break;
            case ToggleMode::Unset:
            case ToggleMode::Toggle:
                _overlayMap.erase(it);
                o->tabWidget->removeWidget(dock);
                return false;
            default:
                break;
            }
            return true;
        }

        if(toggle == ToggleMode::Unset)
            return false;

        if(dockPos == Qt::NoDockWidgetArea)
            dockPos = getMainWindow()->dockWidgetArea(dock);
        OverlayInfo *o;
        switch(dockPos) {
        case Qt::LeftDockWidgetArea:
            o = &_left;
            break;
        case Qt::RightDockWidgetArea:
            o = &_right;
            break;
        case Qt::TopDockWidgetArea:
            o = &_top;
            break;
        case Qt::BottomDockWidgetArea:
            o = &_bottom;
            break;
        default:
            return false;
        }
        if(toggle == ToggleMode::Check && !o->tabWidget->count())
            return false;
        if(o->addWidget(dock)) {
            if(toggle == ToggleMode::Transparent)
                o->tabWidget->setTransparent(true);
        }
        refresh();
        return true;
    }

    void refresh(QWidget *widget=nullptr, bool refreshStyle=false)
    {
        // The Tasks may have been put into an overlay or taken out of one
        syncTaskHostAction();

        if(refreshStyle) {
            OverlayStyleSheet::instance()->update();
            updateStyle = true;
        }

        if(widget) {
            auto tabWidget = findTabWidget(widget);
            if(tabWidget && tabWidget->count()) {
                for(auto o : _overlayInfos) {
                    if(tabWidget == o->tabWidget) {
                        tabWidget->touch();
                        break;
                    }
                }
            }
        }
        _timer.start(OverlayParams::getDockOverlayDelay());
    }

    void save()
    {
        _left.save();
        _right.save();
        _top.save();
        _bottom.save();
    }

    void restore()
    {
        _left.restore();
        _right.restore();
        _top.restore();
        _bottom.restore();
        refresh();
    }

    void onTimer()
    {
        auto mdi = getMainWindow() ? getMainWindow()->getMdiArea() : nullptr;
        if(!mdi)
            return;

        auto focus = findTabWidget(qApp->focusWidget());
        if (focus && !focus->getSplitter()->isVisible())
            focus = nullptr;
        auto active = findTabWidget(qApp->widgetAt(pointerPos()));
        if (active && !active->getSplitter()->isVisible())
            active = nullptr;
        OverlayTabWidget *reveal = nullptr;

        bool updateFocus = false;
        bool updateActive = false;

        for(auto o : _overlayInfos) {
            if(o->tabWidget->isTouched() || updateStyle) {
                if(o->tabWidget == focus)
                    updateFocus = true;
                else if(o->tabWidget == active)
                    updateActive = true;
                else 
                    o->tabWidget->setOverlayMode(true);
            }
            if(!o->tabWidget->getRevealTime().isNull()) {
                if(o->tabWidget->getRevealTime()<= QTime::currentTime())
                    o->tabWidget->setRevealTime(QTime());
                else
                    reveal = o->tabWidget;
            }
        }
        updateStyle = false;

        if (focus) {
            if (focus->isOverlaid(OverlayTabWidget::QueryOption::TransparencyChanged) || updateFocus) {
                focus->setOverlayMode(false);
                focus->raise();
                if(reveal == focus)
                    reveal = nullptr;
            } else 
                focus->updateSplitterHandles();
        }

        if(active) {
            if(active != focus && (active->isOverlaid(OverlayTabWidget::QueryOption::TransparencyChanged) || updateActive)) 
                active->setOverlayMode(false);
            active->raise();
            if(reveal == active)
                reveal = nullptr;
        }

        if(reveal && !reveal->splitter->isVisible()) {
            reveal->setOverlayMode(false);
            reveal->raise();
        }

        for(auto o : _overlayInfos) {
            if(o->tabWidget != focus 
                    && o->tabWidget != active
                    && o->tabWidget != reveal
                    && o->tabWidget->count()
                    && !o->tabWidget->isOverlaid(OverlayTabWidget::QueryOption::TransparencyNotChanged))
            {
                o->tabWidget->setOverlayMode(true);
            }
        }

        int w = mdi->geometry().width();
        int h = mdi->geometry().height();
        auto tabbar = mdi->findChild<QTabBar*>();
        if(tabbar)
            h -= tabbar->height();

        // No room is left for a navigation cube any more: the cube moves
        // clear of what is laid over its view (covered(), and
        // docs/HandsOnQueue.md entry 76). The docks left a cube's width at
        // the corner the preference names, whatever lay under them -- a
        // TechDraw page, a cell with no cube.

        QRect rect;
        QRect rectBottom(0,0,0,0);

        rect = _bottom.tabWidget->getRect();

        QSize ofs = _bottom.tabWidget->getOffset();
        int delta = _bottom.tabWidget->getSizeDelta();
        h -= ofs.height();

        int bw = w-10-ofs.width()-delta;
        if(bw < 10)
            bw = 10;

        // Bottom width is maintain the same to reduce QTextEdit re-layout
        // which may be expensive if there are lots of text, e.g. for
        // ReportView or PythonConsole.
        _bottom.tabWidget->setRect(QRect(ofs.width(),h-rect.height(),bw,rect.height()));

        if (_bottom.tabWidget->count()
                && _bottom.tabWidget->isVisible() 
                && _bottom.tabWidget->getState() <= OverlayTabWidget::State::Normal)
            rectBottom = _bottom.tabWidget->getRect();

        QRect rectLeft(0,0,0,0);
        rect = _left.tabWidget->getRect();

        ofs = _left.tabWidget->getOffset();
        delta = _left.tabWidget->getSizeDelta()+rectBottom.height();
        int lh = std::max(h-ofs.width()-delta, 10);

        _left.tabWidget->setRect(QRect(ofs.height(),ofs.width(),rect.width(),lh));

        if (_left.tabWidget->count()
                && _left.tabWidget->isVisible() 
                && _left.tabWidget->getState() <= OverlayTabWidget::State::Normal)
            rectLeft = _left.tabWidget->getRect();

        QRect rectRight(0,0,0,0);
        rect = _right.tabWidget->getRect();

        ofs = _right.tabWidget->getOffset();
        delta = _right.tabWidget->getSizeDelta()+rectBottom.height();
        int rh = std::max(h-ofs.width()-delta, 10);
        w -= ofs.height();

        _right.tabWidget->setRect(QRect(w-rect.width(),ofs.width(),rect.width(),rh));

        if (_right.tabWidget->count()
                && _right.tabWidget->isVisible() 
                && _right.tabWidget->getState() <= OverlayTabWidget::State::Normal)
            rectRight = _right.tabWidget->getRect();

        rect = _top.tabWidget->getRect();

        ofs = _top.tabWidget->getOffset();
        delta = _top.tabWidget->getSizeDelta();
        int tw = w-rectLeft.width()-rectRight.width()-ofs.width()-delta;

        _top.tabWidget->setRect(QRect(rectLeft.width()-ofs.width(),ofs.height(),tw,rect.height()));
    }

    void setOverlayMode(OverlayMode mode)
    {
        switch(mode) {
        case OverlayManager::OverlayMode::DisableAll:
        case OverlayManager::OverlayMode::EnableAll: {
            auto docks = getMainWindow()->findChildren<QDockWidget*>();
            // put visible dock widget first
            std::sort(docks.begin(),docks.end(),
                [](const QDockWidget *a, const QDockWidget *b) {
                    return !a->visibleRegion().isEmpty() && b->visibleRegion().isEmpty();
                });
            for(auto dock : docks) {
                if(mode == OverlayManager::OverlayMode::DisableAll)
                    toggleOverlay(dock, ToggleMode::Unset);
                else
                    toggleOverlay(dock, ToggleMode::Set);
            }
            return;
        }
        case OverlayManager::OverlayMode::ToggleAll:
            // decided on the panels in the overlays, not on their tabs: a tab
            // left with no panel behind it made every F4 dock all (633)
            for(auto o : _overlayInfos) {
                if(o->tabWidget->getSplitter()->count()) {
                    setOverlayMode(OverlayManager::OverlayMode::DisableAll);
                    return;
                }
            }
            setOverlayMode(OverlayManager::OverlayMode::EnableAll);
            return;
        case OverlayManager::OverlayMode::TransparentAll: {
            bool found = false;
            for(auto o : _overlayInfos) {
                if(o->tabWidget->getSplitter()->count())
                    found = true;
            }
            if(!found)
                setOverlayMode(OverlayManager::OverlayMode::EnableAll);
        }
        // fall through
        case OverlayManager::OverlayMode::TransparentNone:
            for(auto o : _overlayInfos)
                o->tabWidget->setTransparent(mode == OverlayManager::OverlayMode::TransparentAll);
            refresh();
            return;
        case OverlayManager::OverlayMode::ToggleTransparentAll:
            for(auto o : _overlayInfos) {
                if(o->tabWidget->count() && o->tabWidget->isTransparent()) {
                    setOverlayMode(OverlayManager::OverlayMode::TransparentNone);
                    return;
                }
            }
            setOverlayMode(OverlayManager::OverlayMode::TransparentAll);
            return;
        case OverlayManager::OverlayMode::ToggleLeft:
            if (OverlayTabWidget::_LeftOverlay->isVisible())
                OverlayTabWidget::_LeftOverlay->setState(OverlayTabWidget::State::Hidden);
            else
                OverlayTabWidget::_LeftOverlay->setState(OverlayTabWidget::State::Showing);
            break;
        case OverlayManager::OverlayMode::ToggleRight:
            if (OverlayTabWidget::_RightOverlay->isVisible())
                OverlayTabWidget::_RightOverlay->setState(OverlayTabWidget::State::Hidden);
            else
                OverlayTabWidget::_RightOverlay->setState(OverlayTabWidget::State::Showing);
            break;
        case OverlayManager::OverlayMode::ToggleTop:
            if (OverlayTabWidget::_TopOverlay->isVisible())
                OverlayTabWidget::_TopOverlay->setState(OverlayTabWidget::State::Hidden);
            else
                OverlayTabWidget::_TopOverlay->setState(OverlayTabWidget::State::Showing);
            break;
        case OverlayManager::OverlayMode::ToggleBottom:
            if (OverlayTabWidget::_BottomOverlay->isVisible())
                OverlayTabWidget::_BottomOverlay->setState(OverlayTabWidget::State::Hidden);
            else
                OverlayTabWidget::_BottomOverlay->setState(OverlayTabWidget::State::Showing);
            break;
        default:
            break;
        }

        ToggleMode m;
        QDockWidget *dock = nullptr;
        for(auto w=qApp->widgetAt(pointerPos()); w; w=w->parentWidget()) {
            dock = qobject_cast<QDockWidget*>(w);
            if(dock)
                break;
            auto tabWidget = qobject_cast<OverlayTabWidget*>(w);
            if(tabWidget) {
                dock = tabWidget->currentDockWidget();
                if(dock)
                    break;
            }
        }
        if(!dock) {
            for(auto w=qApp->focusWidget(); w; w=w->parentWidget()) {
                dock = qobject_cast<QDockWidget*>(w);
                if(dock)
                    break;
            }
        }

        switch(mode) {
        case OverlayManager::OverlayMode::ToggleActive:
            m = ToggleMode::Toggle;
            break;
        case OverlayManager::OverlayMode::ToggleTransparent:
            m = ToggleMode::Transparent;
            break;
        case OverlayManager::OverlayMode::EnableActive:
            m = ToggleMode::Set;
            break;
        case OverlayManager::OverlayMode::DisableActive:
            m = ToggleMode::Unset;
            break;
        default:
            return;
        }
        toggleOverlay(dock, m);
    }

    void onToggleDockWidget(QDockWidget *dock, int checked)
    {
        if(!dock)
            return;

        auto it = _overlayMap.find(dock);
        if(it == _overlayMap.end())
            return;

        OverlayTabWidget *tabWidget = it->second->tabWidget;
        int index = tabWidget->dockWidgetIndex(dock);
        if(index < 0)
            return;
        auto sizes = tabWidget->getSplitter()->sizes();
        while(index >= sizes.size())
            sizes.append(0);

        if (checked < -1)
            checked = 0;
        else if (checked == 3) {
            checked = 1;
            sizes[index] = 0; // force expand the tab in full
        } else if (checked <= 1) {
            if (sizes[index] != 0 && tabWidget->isHidden())
                checked = 1;
            else {
                // child widget inside splitter by right shouldn't been hidden, so
                // we ignore the given toggle bit, but rely on its splitter size to
                // decide.
                checked = sizes[index] == 0 ? 1 : 0;
            }
        }
        if(sizes[index]==0) {
            if (!checked)
                return;
            tabWidget->setCurrent(dock);
            tabWidget->onCurrentChanged(tabWidget->dockWidgetIndex(dock));
        } else if (!checked) {
            if (sizes[index] > 0 && sizes.size() > 1) {
                int newtotal = 0;
                auto newsizes = sizes;
                newsizes[index] = 0;
                for (int i=0; i<sizes.size(); ++i) {
                    if (i != index) {
                        auto d = tabWidget->dockWidget(i);
                        auto it = tabWidget->_sizemap.find(d);
                        if (it == tabWidget->_sizemap.end())
                            newsizes[i] = 0;
                        else {
                            if (newtotal == 0)
                                tabWidget->setCurrent(d);
                            newsizes[i] = it->second;
                            newtotal += it->second;
                        }
                    }
                }
                if (!newtotal) {
                    int expand = 0;
                    for (int i=0; i<sizes.size(); ++i) {
                        if (i != index && sizes[i] > 0) {
                            ++expand;
                            break;
                        }
                    }
                    if (expand) {
                        int expansion = sizes[index];
                        int step = expansion / expand;
                        for (int i=0; i<sizes.size(); ++i) {
                            if (i == index)
                                newsizes[i] = 0;
                            else if (--expand) {
                                expansion -= step;
                                newsizes[i] += step;
                            } else {
                                newsizes[i] += expansion;
                                break;
                            }
                        }
                    }
                    newsizes[index] = 0;
                }
                tabWidget->splitter->setSizes(newsizes);
                tabWidget->saveTabs();
            }
        }
        for (int i=0; i<sizes.size(); ++i) {
            if (sizes[i])
                tabWidget->_sizemap[tabWidget->dockWidget(i)] = sizes[i];
        }
        if (checked)
            tabWidget->setRevealTime(QTime::currentTime().addMSecs(
                    OverlayParams::getDockOverlayRevealDelay()));
        refresh();
    }

    static QStringList memberNames(OverlayTabWidget *tab)
    {
        QStringList names;
        for (int i = 0, c = tab->count(); i < c; ++i) {
            auto dock = tab->dockWidget(i);
            names.append(dock ? dock->objectName() : QString());
        }
        return names;
    }

    /// The user's close or reopen of a panel -- View > Panels, or the
    /// panel's own toggle action -- while the panel is, or was, in an
    /// overlay. A close takes it out of its overlay and its tab, and it is
    /// closed as a docked panel is; the overlay's saved members follow. A
    /// reopen from the same entry puts it back where it was: the same
    /// overlay, the same place among its neighbours, the slots as they were.
    /// (Folding, which onToggleDockWidget() does, stays the overlay's own:
    /// a splitter dragged to nothing, a tab chosen, the Tasks shown and
    /// hidden with their panel.) The user's ruling, 2026-12-05.
    /// Returns false for anything else, left to the folding as before.
    bool closeOrReopen(QDockWidget *dock, bool checked)
    {
        if (!dock)
            return false;
        _closedMembers.erase(std::remove_if(_closedMembers.begin(), _closedMembers.end(),
                                            [](const ClosedMember &c) { return !c.dock; }),
                             _closedMembers.end());
        auto it = _overlayMap.find(dock);
        if (!checked && it != _overlayMap.end()) {
            OverlayInfo *o = it->second;
            auto tab = o->tabWidget;
            ClosedMember closed {dock, o, tab->dockWidgetIndex(dock), tab->getSplitter()->sizes(),
                                 memberNames(tab)};
            _overlayMap.erase(it);
            tab->removeWidget(dock);   // to the main window's dock area, and saved
            dock->hide();
            _closedMembers.erase(std::remove_if(_closedMembers.begin(), _closedMembers.end(),
                                                [dock](const ClosedMember &c) {
                                                    return c.dock == dock;
                                                }),
                                 _closedMembers.end());
            _closedMembers.push_back(std::move(closed));
            refresh();
            return true;
        }
        if (!checked || it != _overlayMap.end())
            return false;
        auto closed = std::find_if(_closedMembers.begin(), _closedMembers.end(),
                                   [dock](const ClosedMember &c) { return c.dock == dock; });
        if (closed == _closedMembers.end())
            return false;
        ClosedMember c = *closed;
        _closedMembers.erase(closed);
        // Overlays off since: the panel opens docked, as any does
        bool overlaid = false;
        for (auto o : _overlayInfos)
            overlaid = overlaid || o->tabWidget->count() > 0;
        if (!overlaid)
            return false;
        auto tab = c.overlay->tabWidget;
        c.overlay->addWidget(dock, false);
        const int from = tab->dockWidgetIndex(dock);
        const int to = std::min(c.index, tab->count() - 1);
        if (from >= 0 && to >= 0 && from != to)
            tab->tabBar()->moveTab(from, to);   // its tabMoved moves the splitter's member
        if (memberNames(tab) == c.members && c.sizes.size() == tab->count())
            tab->getSplitter()->setSizes(c.sizes);
        else
            onToggleDockWidget(dock, 3);   // shown in full
        dock->show();
        tab->saveTabs();
        refresh();
        return true;
    }

    /// A panel the user had closed when a theme's overlay layout or the
    /// Overlay preset named it (register 755): the reload left it closed and
    /// only registered it with its panel (OverlayTabWidget::restore()), so
    /// shown again -- View > Panels, or code that shows it, the report view
    /// on an error -- it goes there, as a panel made after the restore is put
    /// (initDockWidget()). Asked when the dock turns visible, a turn later.
    /// Overlays off since (Classic): it stays docked, as any does.
    void routeRegistered(QDockWidget *dock)
    {
        if (_routing || !dock || _overlayMap.count(dock))
            return;
        if (_dockWidgetNameMap.find(dock->objectName()) == _dockWidgetNameMap.end())
            return;
        QPointer<QDockWidget> guard(dock);
        QTimer::singleShot(0, getMainWindow(), [this, guard]() {
            QDockWidget *dock = guard.data();
            if (_routing || !dock || !dock->isVisible() || _overlayMap.count(dock))
                return;
            auto named = _dockWidgetNameMap.find(dock->objectName());
            if (named == _dockWidgetNameMap.end())
                return;
            bool overlaid = false;
            for (auto o : _overlayInfos)
                overlaid = overlaid || o->tabWidget->count() > 0;
            if (!overlaid)
                return;
            for (auto o : _overlayInfos) {
                if (o->tabWidget != named->second)
                    continue;
                // the add shows and moves the dock: its own visibility
                // changes are not routed again
                Base::StateLocker lock(_routing);
                o->addWidget(dock, false);
                onToggleDockWidget(dock, 3);   // shown in full
                dock->show();
                o->tabWidget->saveTabs();
                refresh();
                return;
            }
        });
    }
    bool _routing = false;

    void onFocusChanged(QWidget *, QWidget *) {
        refresh();
    }

    void setupTitleBar(QDockWidget *dock, QWidget *content = nullptr)
    {
        if(!dock->titleBarWidget()) {
            if (!content)
                content = dock->widget();
            bool task = content && (qobject_cast<TaskView::TaskView*>(content)
                                    || content->findChild<TaskView::TaskView*>());
            dock->setTitleBarWidget(createTitleBar(dock, task));
        }
    }

    QWidget *createTitleBar(QWidget *parent, bool task = false)
    {
        OverlayTitleBar *widget = new OverlayTitleBar(parent);
        widget->setObjectName(QStringLiteral("OverlayTitle"));
        QList<QAction*> actions;
        if (auto tabWidget = qobject_cast<OverlayTabWidget*>(parent)) {
            actions = tabWidget->actions();
            for (auto o : _overlayInfos) {
                if (o->tabWidget == tabWidget)
                    actions.prepend(&o->actTaskHost);
            }
        }
        else
            actions = task ? _taskActions : _actions;
        widget->setTitleItem(OverlayTabWidget::prepareTitleWidget(widget, actions));
        widget->setProperty("taskActions", task);
        return widget;
    }

    /** The title bar of the dock that holds the task view has the buttons of
     * a Tasks panel, the one that shows a panel in its view among them.
     *
     * setupTitleBar() decides that by what the dock holds when its bar is
     * made, and for docks put back into overlays at start-up that is before
     * the task view is in its dock: the bar was a plain dock's for good, and
     * the button never there (docs/HandsOnQueue.md entry 103).
     */
    void ensureTaskTitleBar(QWidget *taskView)
    {
        for (QWidget *w = taskView ? taskView->parentWidget() : nullptr; w; w = w->parentWidget()) {
            auto dock = qobject_cast<QDockWidget*>(w);
            if (!dock)
                continue;
            auto bar = qobject_cast<OverlayTitleBar*>(dock->titleBarWidget());
            if (bar && !bar->property("taskActions").toBool()) {
                dock->setTitleBarWidget(createTitleBar(dock, true));
                bar->deleteLater();
            }
            break;
        }
    }

    void syncTaskHostAction()
    {
        _actTaskHost.setToolTip(QObject::tr("Show this task panel in its view"));
        // Only while it has a panel to send: the Tasks tab also shows the
        // watchers' page, and dialogs no view owns, and the button did
        // nothing for those (docs/HandsOnQueue.md entry 73)
        // Not asked while this is being made: the dock window manager makes
        // the overlay manager from its own constructor, and asking for the
        // task view there asks for the dock window manager again, which is
        // not there yet and makes another -- without end. Nothing is shown
        // that early, so there is no panel to send.
        auto taskView = ready ? Control().taskPanel() : nullptr;
        ensureTaskTitleBar(taskView);
        const bool can = taskView && taskView->canSendShownToView();
        if (_actTaskHost.isVisible() != can)
            _actTaskHost.setVisible(can);
        // ... and on the title bar of the overlay the Tasks are in
        for (auto o : _overlayInfos) {
            const bool here = can && o->tabWidget->isAncestorOf(taskView);
            o->actTaskHost.setToolTip(_actTaskHost.toolTip());
            if (o->actTaskHost.isVisible() != here)
                o->actTaskHost.setVisible(here);
        }
    }

    void onAction(QAction *action) {
        if(action == &_actTaskHost) {
            // On the panel in front of it and on that panel's view alone
            // (docs/TaskPanelPerView.md sec 15.1): the view keeps the place,
            // and the panel comes back by the button of its own header
            if (auto taskView = Control().taskPanel())
                taskView->sendShownToView();
        } else if(action == &_actOverlay) {
            OverlayManager::instance()->setOverlayMode(OverlayManager::OverlayMode::ToggleActive);
        } else if(action == &_actFloat || action == &_actClose) {
            for(auto w=qApp->widgetAt(pointerPos());w;w=w->parentWidget()) {
                auto dock = qobject_cast<QDockWidget*>(w);
                if(!dock)
                    continue;
                setFocusView();
                if(action == &_actClose) {
                    dock->toggleViewAction()->activate(QAction::Trigger);
                } else {
                    auto it = _overlayMap.find(dock);
                    if(it != _overlayMap.end()) {
                        it->second->tabWidget->removeWidget(dock);
                        getMainWindow()->addDockWidget(it->second->dockArea, dock);
                        _overlayMap.erase(it);
                        dock->show();
                        dock->setFloating(true);
                        refresh();
                    } else 
                        dock->setFloating(!dock->isFloating());
                }
                return;
            }
        } else {
            auto tabWidget = qobject_cast<OverlayTabWidget*>(action->parent());
            if(tabWidget)
                tabWidget->onAction(action);
        }
    }

    void retranslate()
    {
        _actOverlay.setToolTip(QObject::tr("Toggle overlay"));
        _actFloat.setToolTip(QObject::tr("Toggle floating window"));
        _actClose.setToolTip(QObject::tr("Close dock window"));
        syncTaskHostAction();
    }

    void floatDockWidget(QDockWidget *dock)
    {
        setFocusView();
        auto it = _overlayMap.find(dock);
        if (it != _overlayMap.end()) {
            it->second->tabWidget->removeWidget(dock);
            _overlayMap.erase(it);
        }
        dock->setFloating(true);
        dock->show();
    }

    // Warning, the caller may be deleted during the call. So do not pass
    // parameter using reference, pass by value instead.
    void dragDockWidget(QPoint pos,
                        QWidget *srcWidget,
                        QPoint dragOffset,
                        QSize dragSize,
                        bool drop)
    {
        if (!getMainWindow())
            return;
        auto mdi = getMainWindow()->getMdiArea();
        if (!mdi)
            return;

        auto dock = qobject_cast<QDockWidget*>(srcWidget);
        if (dock && dock->isFloating())
            dock->move(pos - dragOffset);

        OverlayTabWidget *src = nullptr;
        int srcIndex = -1;
        if (dock) {
            auto it = _overlayMap.find(dock);
            if (it != _overlayMap.end()) {
                src = it->second->tabWidget;
                srcIndex = src->dockWidgetIndex(dock);
            }
        }
        else {
            src = qobject_cast<OverlayTabWidget*>(srcWidget);
            if (!src)
                return;
            for(int size : src->getSplitter()->sizes()) {
                ++srcIndex;
                if (size) {
                    dock = src->dockWidget(srcIndex);
                    break;
                }
            }
            if (!dock)
                return;
        }

        OverlayTabWidget *tabWidget = nullptr;
        int resizeOffset = 0;
        int index = -1;
        QRect rect;
        QRect rectMain(getMainWindow()->mapToGlobal(QPoint()),
                       getMainWindow()->size());
        QRect rectMdi(mdi->mapToGlobal(QPoint()), mdi->size());

        for (OverlayTabWidget *overlay : _Overlays) {
            rect = QRect(mdi->mapToGlobal(overlay->rectOverlay.topLeft()),
                                          overlay->rectOverlay.size());

            QSize size(rect.width()*3/4, rect.height()*3/4);
            QSize sideSize(rect.width()/4, rect.height()/4);

            int dockArea = overlay->getDockArea();

            if (dockArea == Qt::BottomDockWidgetArea) {
                if (pos.y() < rect.bottom() && rect.bottom() - pos.y() < sideSize.height()) {
                    rect.setTop(rect.bottom() - OverlayParams::getDockOverlayMinimumSize());
                    rect.setBottom(rectMain.bottom());
                    rect.setLeft(rectMdi.left());
                    rect.setRight(rectMdi.right());
                    tabWidget = overlay;
                    index = -2;
                    break;
                }
            }
            if (dockArea == Qt::LeftDockWidgetArea) {
                if (pos.x() >= rect.left() && pos.x() - rect.left() < sideSize.width()) {
                    rect.setRight(rect.left() + OverlayParams::getDockOverlayMinimumSize());
                    rect.setLeft(rectMain.left());
                    rect.setTop(rectMdi.top());
                    rect.setBottom(rectMdi.bottom());
                    tabWidget = overlay;
                    index = -2;
                    break;
                }
            }
            else if (dockArea == Qt::RightDockWidgetArea) {
                if (pos.x() < rect.right() && rect.right() - pos.x() < sideSize.width()) {
                    rect.setLeft(rect.right() - OverlayParams::getDockOverlayMinimumSize());
                    rect.setRight(rectMain.right());
                    rect.setTop(rectMdi.top());
                    rect.setBottom(rectMdi.bottom());
                    tabWidget = overlay;
                    index = -2;
                    break;
                }
            }
            else if (dockArea == Qt::TopDockWidgetArea) {
                if (pos.y() >= rect.top() && pos.y() - rect.top() < sideSize.height()) {
                    rect.setBottom(rect.top() + OverlayParams::getDockOverlayMinimumSize());
                    rect.setTop(rectMain.top());
                    rect.setLeft(rectMdi.left());
                    rect.setRight(rectMdi.right());
                    tabWidget = overlay;
                    index = -2;
                    break;
                }
            }

            switch(dockArea) {
            case Qt::LeftDockWidgetArea:
                rect.setWidth(size.width());
                break;
            case Qt::RightDockWidgetArea:
                rect.setLeft(rect.right() - size.width());
                break;
            case Qt::TopDockWidgetArea:
                rect.setHeight(size.height());
                break;
            default:
                rect.setTop(rect.bottom() - size.height());
                break;
            }

            if (!rect.contains(pos))
                continue;

            tabWidget = overlay;
            index = -1;
            int i = -1;

            for (int size : overlay->getSplitter()->sizes()) {
                ++i;
                auto handle = overlay->getSplitter()->handle(i);
                QWidget *w  = overlay->dockWidget(i);
                if (!handle || !w)
                    continue;
                if (handle->rect().contains(handle->mapFromGlobal(pos))) {
                    QPoint pt = handle->mapToGlobal(QPoint());
                    QSize s = handle->size();
                    if (!size)
                        size = OverlayParams::getDockOverlayMinimumSize();
                    if (tabWidget != src)
                        size /= 2;
                    if (overlay->getSplitter()->orientation() == Qt::Vertical)
                        s.setHeight(s.height() + size);
                    else
                        s.setWidth(s.width() + size);
                    rect = QRect(pt, s);
                    index = i;
                    break;
                }
                if (!size)
                    continue;
                if (w->rect().contains(w->mapFromGlobal(pos))) {
                    QPoint pt = overlay->getSplitter()->mapToGlobal(w->pos());
                    rect = QRect(pt, w->size());
                    if (tabWidget != src) {
                        if (overlay->getSplitter()->orientation() == Qt::Vertical) {
                            if (pos.y() > pt.y() + size/2) {
                                rect.setTop(rect.top() + size/2);
                                resizeOffset = -1;
                                ++i;
                            }
                            else 
                                rect.setHeight(size/2);
                        }
                        else if (pos.x() > pt.x() + size/2) {
                            rect.setLeft(rect.left() + size/2);
                            resizeOffset = -1;
                            ++i;
                        }
                        else
                            rect.setWidth(size/2);
                    }
                    index = i;
                    break;
                }
            }
            break;
        };

        OverlayTabWidget *dst = nullptr;
        int dstIndex = -1;
        QDockWidget *dstDock = nullptr;
        Qt::DockWidgetArea dstDockArea = Qt::LeftDockWidgetArea;

        if (!tabWidget) {
            rect = QRect(pos - dragOffset, dragSize);
            if (rect.width() < 50)
                rect.setWidth(50);
            if (rect.height() < 50)
                rect.setHeight(50);

            for(auto dockWidget : getMainWindow()->findChildren<QDockWidget*>()) {
                if (dockWidget == dock
                        || !dockWidget->isVisible()
                        || dockWidget->isFloating()
                        || _overlayMap.count(dockWidget))
                    continue;
                if (dockWidget->rect().contains(dockWidget->mapFromGlobal(pos))) {
                    dstDock = dockWidget;
                    dstDockArea = getMainWindow()->dockWidgetArea(dstDock);
                    rect = QRect(dockWidget->mapToGlobal(QPoint()),
                                dockWidget->size());
                    break;
                }
            }
        }
        else {
            dst = tabWidget;
            dstIndex = index;
            if (dstIndex == -1)
                rect = QRect(mdi->mapToGlobal(tabWidget->rectOverlay.topLeft()),
                             tabWidget->rectOverlay.size());
        }

        bool outside = false;
        if (!rectMain.contains(pos)) {
            outside = true;
            if (drop) {
                if (!dock->isFloating()) {
                    if (src) {
                        _overlayMap.erase(dock);
                        src->removeWidget(dock);
                    }
                    setFocusView();
                    dock->setFloating(true);
                    dock->move(pos - dragOffset);
                    dock->show();
                }
                OverlayTabWidget::dropDragFloating();
            } else if (!dock->isFloating()) {
                if (!OverlayTabWidget::_DragFloating) {
                    OverlayTabWidget::_DragFloating = new QDockWidget(getMainWindow());
                    OverlayTabWidget::_DragFloating->setFloating(true);
                }
                OverlayTabWidget::_DragFloating->resize(dock->size());
                OverlayTabWidget::_DragFloating->setWindowTitle(dock->windowTitle());
                OverlayTabWidget::_DragFloating->show();
                OverlayTabWidget::_DragFloating->move(pos - dragOffset);
            }
            if (OverlayTabWidget::_DragFrame)
                OverlayTabWidget::_DragFrame->hide();
            return;

        } else if (!drop && OverlayTabWidget::_DragFrame && !OverlayTabWidget::_DragFrame->isVisible()) {
            OverlayTabWidget::_DragFrame->raise();
            OverlayTabWidget::_DragFrame->show();
            // back over the window: made again if the drag goes out again
            OverlayTabWidget::dropDragFloating();
        }

        int insertDock = 0; // 0: tabify, -1: insert before, 1: insert after
        if (!dst && dstDock) {
            switch(dstDockArea) {
            case Qt::LeftDockWidgetArea:
            case Qt::RightDockWidgetArea:
                if (pos.y() < rect.top() + rect.height()/4) {
                    insertDock = -1;
                    rect.setBottom(rect.top() + rect.height()/2);
                }
                else if (pos.y() > rect.bottom() - rect.height()/4) {
                    insertDock = 1;
                    int height = rect.height();
                    rect.setTop(rect.bottom() - height/4);
                    rect.setHeight(height/2);
                }
                break;
            default:
                if (pos.x() < rect.left() + rect.width()/4) {
                    insertDock = -1;
                    rect.setRight(rect.left() + rect.width()/2);
                }
                else if (pos.x() > rect.right() - rect.width()/4) {
                    insertDock = 1;
                    int width = rect.width();
                    rect.setLeft(rect.right() - width/4);
                    rect.setWidth(width/2);
                }
                break;
            }
        }

        if (!drop) {
            if (!OverlayTabWidget::_DragFrame)
                OverlayTabWidget::_DragFrame = new OverlayDragFrame(getMainWindow());

            rect = QRect(getMainWindow()->mapFromGlobal(rect.topLeft()), rect.size());
            OverlayTabWidget::_DragFrame->setGeometry(rect);
            if (!outside && !OverlayTabWidget::_DragFrame->isVisible()) {
                OverlayTabWidget::_DragFrame->raise();
                OverlayTabWidget::_DragFrame->show();
            }
            return;
        }

        if (src && src == dst && dstIndex != -2){
            auto splitter = src->getSplitter();
            if (dstIndex == -1) {
                src->tabBar()->moveTab(srcIndex, 0);
                src->setCurrentIndex(0);
                src->onCurrentChanged(0);
            }
            else if (srcIndex != dstIndex) {
                auto sizes = splitter->sizes();
                src->tabBar()->moveTab(srcIndex, dstIndex);
                splitter->setSizes(sizes);
                src->onSplitterResize(dstIndex);
                src->saveTabs();
            }
            return;
        }

        if (src) {
            _overlayMap.erase(dock);
            src->removeWidget(dock);
        }

        setFocusView();
        if (!dst) {
            if (dstDock) {
                dock->setFloating(false);
                if(insertDock == 0)
                    getMainWindow()->tabifyDockWidget(dstDock, dock);
                else {
                    std::map<int, QDockWidget*> docks;
                    for(auto dockWidget : getMainWindow()->findChildren<QDockWidget*>()) {
                        if (dockWidget == dock
                                || !dockWidget->isVisible()
                                || getMainWindow()->dockWidgetArea(dockWidget) != dstDockArea)
                            continue;
                        auto pos = dockWidget->mapToGlobal(QPoint(0,0));
                        if (dstDockArea == Qt::LeftDockWidgetArea || dstDockArea == Qt::RightDockWidgetArea)
                            docks[pos.y()] = dockWidget;
                        else
                            docks[pos.x()] = dockWidget;
                    }
                    auto it = docks.begin();
                    for (;it != docks.end(); ++it) {
                        if (it->second == dstDock)
                            break;
                    }
                    if (insertDock > 0 && it != docks.end())
                        ++it;
                    for (auto iter = it; iter != docks.end(); ++iter)
                        getMainWindow()->removeDockWidget(iter->second);
                    getMainWindow()->addDockWidget(dstDockArea, dock);
                    dock->show();
                    for (auto iter = it; iter != docks.end(); ++iter) {
                        getMainWindow()->addDockWidget(dstDockArea, iter->second);
                        iter->second->show();
                    }
                }
            }
            else {
                dock->setFloating(true);
                if(OverlayTabWidget::_DragFrame)
                    dock->setGeometry(QRect(OverlayTabWidget::_DragFrame->mapToGlobal(QPoint()),
                                            OverlayTabWidget::_DragFrame->size()));
            }
            dock->show();
        }
        else if (dstIndex == -2) {
            getMainWindow()->addDockWidget(dst->getDockArea(), dock);
            dock->setFloating(false);
        }
        else {
            auto sizes = dst->getSplitter()->sizes();
            for (auto o : _overlayInfos) {
                if (o->tabWidget == dst) {
                    o->addWidget(dock, false);
                    break;
                }
            }
            index = dst->dockWidgetIndex(dock);
            if (index >= 0) {
                if (dstIndex < 0) {
                    dst->tabBar()->moveTab(index, 0);
                    dst->setCurrentIndex(0);
                    dst->onCurrentChanged(0);
                }
                else {
                    dst->tabBar()->moveTab(index, dstIndex);
                    int size = sizes[dstIndex + resizeOffset];
                    if (size) {
                        size /= 2;
                        sizes[dstIndex + resizeOffset] = size;
                    }
                    else
                        size = 50;
                    sizes.insert(dstIndex, size);
                    dst->setCurrentIndex(dstIndex);
                    dst->getSplitter()->setSizes(sizes);
                    dst->onSplitterResize(dstIndex);
                    dst->saveTabs();
                }
                dst->setRevealTime(QTime::currentTime().addMSecs(
                            OverlayParams::getDockOverlayRevealDelay()));
            }
        }

        refresh();
    }

    void raiseAll()
    {
        if (raising)
            return;
        Base::StateLocker guard(raising);
        for (OverlayTabWidget *tabWidget : _Overlays) {
            if (tabWidget->isVisible())
                tabWidget->raise();
        }
    }

    void registerDockWidget(const QString &name, OverlayTabWidget *widget) {
        if (name.size())
            _dockWidgetNameMap[name] = widget;
    }

    void unregisterDockWidget(const QString &name, OverlayTabWidget *widget) {
        auto it = _dockWidgetNameMap.find(name);
        if (it != _dockWidgetNameMap.end() && it->second == widget) 
            _dockWidgetNameMap.erase(it);
    }

    void reload(OverlayManager::ReloadMode mode) {
        if (mode == OverlayManager::ReloadMode::ReloadResume)
            curReloadMode = mode = OverlayManager::ReloadMode::ReloadPending;
        if (mode == OverlayManager::ReloadMode::ReloadPending) {
            if (curReloadMode != OverlayManager::ReloadMode::ReloadPause) {
                FC_LOG("reload pending");
                _reloadTimer.start(100);
            }
        }
        curReloadMode = mode;
        if (mode == OverlayManager::ReloadMode::ReloadPause) {
            FC_LOG("reload paused");
            _reloadTimer.stop();
        }
    }
};


static OverlayManager * _instance;

namespace
{
/// the position a test set for the overlays' pointer (setTestPointer)
std::optional<QPoint> testPointer;

/// Where the pointer was when the preselection was made, and the widget under it
/// (OverlayManager::preselectionMade())
QPoint preselectionPlace;
QPointer<QWidget> preselectionWidget;

/// It rests there since, over the same widget: what is entered now came to the pointer,
/// not the pointer to it, and it is what the preselection was made over
bool pointerRestsSincePreselection()
{
    const QPoint pos = OverlayManager::pointerPos();
    return preselectionWidget && preselectionPlace == pos
        && qApp->widgetAt(pos) == preselectionWidget;
}

/// Where a mouse, wheel or context menu event is, in global coordinates. Its own
/// place, not the pointer's: a finger's tap and a click sent by a program leave the
/// pointer where it is, and it may rest over a clear part of a panel (949)
QPoint placeOf(const QEvent* ev)
{
    if (ev->type() == QEvent::ContextMenu) {
        return static_cast<const QContextMenuEvent*>(ev)->globalPos();
    }
    return static_cast<const QSinglePointEvent*>(ev)->globalPosition().toPoint();
}
}  // namespace

QPoint OverlayManager::pointerPos()
{
    return testPointer ? *testPointer : QCursor::pos();
}

void OverlayManager::preselectionMade()
{
    // None in a process without windows
    if (!qobject_cast<QApplication*>(QCoreApplication::instance())) {
        return;
    }
    preselectionPlace = pointerPos();
    preselectionWidget = QApplication::widgetAt(preselectionPlace);
}

void OverlayManager::setTestPointer(bool set, const QPoint& pos)
{
    if (set) {
        testPointer = pos;
    }
    else {
        testPointer.reset();
    }
    // A real pointer refreshes the overlays from their enter and leave events
    // (OverlayTabWidget::enterEvent, leaveEvent); a set position brings none
    instance()->refresh();
}

OverlayManager* OverlayManager::instance()
{
    if ( _instance == 0 )
        _instance = new OverlayManager;
    return _instance;
}

void OverlayManager::destruct()
{
    delete _instance;
    _instance = 0;
}

OverlayManager::OverlayManager()
{
    d = new Private(this, getMainWindow());
    qApp->installEventFilter(this);
    d->ready = true;
}

OverlayManager::~OverlayManager()
{
    delete d;
}

void OverlayManager::setOverlayMode(OverlayMode mode)
{
    d->setOverlayMode(mode);
}


void OverlayManager::initDockWidget(QDockWidget *dw)
{
    QObject::connect(dw->toggleViewAction(), &QAction::triggered,
            this, &OverlayManager::onToggleDockWidget);
    QObject::connect(dw, &QDockWidget::visibilityChanged,
            this, &OverlayManager::onDockVisibleChange);
    if (auto widget = dw->widget()) {
        QObject::connect(widget, &QWidget::windowTitleChanged,
                this, &OverlayManager::onDockWidgetTitleChange);
    }

    QString name = dw->objectName();
    if (name.size()) {
        auto it = d->_dockWidgetNameMap.find(dw->objectName());
        if (it != d->_dockWidgetNameMap.end()) {
            for (auto o : d->_overlayInfos) {
                if (o->tabWidget == it->second) {
                    o->addWidget(dw, true);
                    d->onToggleDockWidget(dw, 3);
                    break;
                }
            }
            d->refresh();
        }
    }
}

void OverlayManager::setupDockWidget(QDockWidget *dw, int dockArea)
{
    (void)dockArea;
    d->setupTitleBar(dw);
}

void OverlayManager::unsetupDockWidget(QDockWidget *dw)
{
    d->toggleOverlay(dw, ToggleMode::Unset);
}

void OverlayManager::onToggleDockWidget(bool checked)
{
    auto action = qobject_cast<QAction*>(sender());
    if(!action)
        return;
    auto dock = qobject_cast<QDockWidget*>(action->parent());
    // The user's close and reopen through the panel's toggle action (View >
    // Panels triggers it) are honoured; folding stays the overlay's own
    if (d->closeOrReopen(dock, checked))
        return;
    d->onToggleDockWidget(dock, checked);
}

void OverlayManager::onDockVisibleChange(bool visible)
{
    auto dock = qobject_cast<QDockWidget*>(sender());
    if(!dock)
        return;
    FC_TRACE("dock " << dock->objectName().toUtf8().constData()
            << " visible change " << visible << ", " << dock->isVisible());
    // a closed panel a theme's overlay layout named, opened: to its overlay
    // (register 755)
    if (visible)
        d->routeRegistered(dock);
}

void OverlayManager::onTaskViewUpdate()
{
    auto taskview = qobject_cast<TaskView::TaskView*>(sender());
    if (!taskview)
        return;
    // A page shown now was not there when its overlay set its look on the
    // widgets it holds: touched, the overlay sets it again, the new page's
    // included (its lists' row bands, docs/HandsOnQueue.md entry 193)
    d->refresh(taskview);
    // an empty task panel is no cover for the scroll bars (coverRects()):
    // filled or emptied, they are placed again (entry 233)
    Q_EMIT coverChanged();
    QDockWidget *dock = nullptr;
    for (QWidget *w=taskview; w; w=w->parentWidget()) {
        if ((dock = qobject_cast<QDockWidget*>(w)))
            break;
    }
    if (dock) {
        auto it = d->_overlayMap.find(dock);
        if (it == d->_overlayMap.end()
                || it->second->tabWidget->count() < 2
                || it->second->tabWidget->getAutoMode() != OverlayTabWidget::AutoMode::TaskShow)
            return;
        d->onToggleDockWidget(dock, taskview->isEmpty() ? -2 : 2);
    }
}

void OverlayManager::onDockWidgetTitleChange(const QString &title)
{
    if (title.isEmpty())
        return;
    auto widget = qobject_cast<QWidget*>(sender());
    QDockWidget *dock = nullptr;
    for (QWidget *w=widget; w; w=w->parentWidget()) {
        if ((dock = qobject_cast<QDockWidget*>(w)))
            break;
    }
    if(!dock)
        return;
    auto tabWidget = findTabWidget(dock);
    if (!tabWidget)
        return;
    int index = tabWidget->dockWidgetIndex(dock);
    if (index >= 0)
        tabWidget->setTabText(index, title);
}

void OverlayManager::retranslate()
{
    d->retranslate();
}

void OverlayManager::refreshIcons()
{
    d->refreshIcons();
}

void OverlayManager::reload(ReloadMode mode)
{
    d->reload(mode);
}

void OverlayManager::raiseAll()
{
    d->raiseAll();
}

static inline bool
isNear(const QPoint &a, const QPoint &b, int tol = 16)
{
    QPoint d = a - b;
    return d.x()*d.x() + d.y()*d.y() < tol;
}

static void paintRowBands(QAbstractItemView *view, const QPaintEvent *ev);
static bool paintsBoxGround(const QWidget *widget);
static void paintBoxGround(QWidget *widget, const QPaintEvent *ev);
static void updateAreaScrollBars(QAbstractScrollArea *area);

bool OverlayManager::eventFilter(QObject *o, QEvent *ev)
{
    if (d->intercepting || !getMainWindow() || !o->isWidgetType())
        return false;
    auto mdi = getMainWindow()->getMdiArea();
    if (!mdi)
        return false;

    switch(ev->type()) {
    case QEvent::Leave:
        if (o == d->_cursorPanel)
            d->restoreThroughCursor();
        break;
    case QEvent::CursorChange:
        // a tool started by a key while the pointer rests over a clear spot
        if (d->_cursorPanel && d->_cursorTarget && !d->_settingCursor
                && !static_cast<QWidget*>(o)->isWindow()
                && (o == d->_cursorTarget
                    || static_cast<QWidget*>(o)->isAncestorOf(d->_cursorTarget)))
            d->setPanelCursor(Private::effectiveCursor(d->_cursorTarget));
        break;
    case QEvent::Enter:
        if (Selection().hasPreselection()
                && !qobject_cast<View3DInventorViewer*>(o)
                && !isUnderOverlay()
                && !pointerRestsSincePreselection())
        {
            Selection().rmvPreselect();
        }
        break;
    case QEvent::ZOrderChange: {
        if(!d->raising && getMainWindow() && o == mdi) {
            // On Windows, for some reason, it will raise mdi window on tab
            // change in any docked widget, which will then obscure any overlay
            // docked widget here.
            for (auto child : getMainWindow()->children()) {
                if (child == mdi || qobject_cast<QDockWidget*>(child)) {
                    QMetaObject::invokeMethod(this, "raiseAll", Qt::QueuedConnection);
                    break;
                }
                if (qobject_cast<OverlayTabWidget*>(child))
                    break;
            }
        }
        break;
    }
    case QEvent::Resize: {
        if(getMainWindow() && o == mdi)
            refresh();
        return false;
    }
    case QEvent::KeyPress: {
        QKeyEvent *ke = static_cast<QKeyEvent*>(ev);
        bool accepted = false;
        if (ke->modifiers() == Qt::NoModifier && ke->key() == Qt::Key_Escape) {
            if (d->mouseTransparent) {
                d->setMouseTransparent(false);
                accepted = true;
            } else if (OverlayTabWidget::_Dragging && OverlayTabWidget::_Dragging != o) {
                if (auto titleBar = qobject_cast<OverlayTitleBar*>(OverlayTabWidget::_Dragging))
                    titleBar->endDrag();
                else if (auto splitHandle = qobject_cast<OverlaySplitterHandle*>(OverlayTabWidget::_Dragging))
                    splitHandle->endDrag();
            }
            else if (!OverlayTabWidget::_Dragging) {
                for (OverlayTabWidget *tabWidget : _Overlays) {
                    if (tabWidget->onEscape())
                        accepted = true;
                }
            }
        }
        if (accepted) {
            ke->accept();
            return true;
        }
        break;
    }
    case QEvent::Show:
        // A list made in an overlaid panel after its walk: the thin bars too
        // (docs/HandsOnQueue.md entry 225)
        if (auto area = qobject_cast<QAbstractScrollArea*>(o))
            updateAreaScrollBars(area);
        break;
    case QEvent::Paint:
        if (auto widget = qobject_cast<QWidget*>(o)) {
            // A group box's ground in an overlaid panel, under what it paints
            // next (docs/HandsOnQueue.md entry 223)
            if (paintsBoxGround(widget))
                paintBoxGround(widget, static_cast<QPaintEvent*>(ev));
            auto view = qobject_cast<QAbstractItemView*>(widget->parentWidget());
            // The overlay's row bands, under what the view paints next
            // (docs/HandsOnQueue.md entry 193)
            if (view && view->viewport() == widget)
                paintRowBands(view, static_cast<QPaintEvent*>(ev));
            // QAbstractItemView optimize redraw using its item delegate's
            // visualRect(). However, if we are using QGraphicsEffects, the
            // effect may touch areas outside of visualRect(), so
            // OverlayTabWidget offers a timer for a delayed redraw.
            if(view) {
                auto tabWidget = findTabWidget(view, true);
                if (tabWidget)
                    tabWidget->scheduleRepaint();
            }
        }
        break;
    // case QEvent::NativeGesture:
    case QEvent::Wheel:
        if (!OverlayParams::getDockOverlayWheelPassThrough())
            return false;
        // fall through
    case QEvent::ContextMenu:
        // Asked of a context menu event alone. A wheel event falls through to
        // here, and read as a context menu event its "reason" is whatever a
        // wheel event holds at that place: where that is not 0 the wheel was
        // never passed on to the view under a see-through panel
        // (docs/HandsOnQueue.md entry 86).
        if (ev->type() == QEvent::ContextMenu
                && static_cast<QContextMenuEvent*>(ev)->reason() != QContextMenuEvent::Mouse)
            return false;
        // fall through
    case QEvent::MouseButtonDblClick:
    case QEvent::MouseButtonRelease:
    case QEvent::MouseButtonPress:
    case QEvent::MouseMove: {
        // The thin scroll bars near the pointer shown first, whatever is
        // decided below: a move passed through a see-through panel to the
        // view under it never reaches the panel's lists (docs/HandsOnQueue.md
        // entry 233, the reporter: "you need some code there to handle scroll
        // bar toggle before mouse pass through")
        if (ev->type() == QEvent::MouseMove)
            OverlayScrollBars::pointerMoved(
                static_cast<QMouseEvent*>(ev)->globalPosition().toPoint());
        // The pass-through cursor is kept only where the event is passed
        // through a clear spot below; every other way out restores the
        // panel's own
        bool keepCursor = false;
        struct CursorScope {
            bool &keep;
            OverlayManager::Private *d;
            ~CursorScope() { if (!keep) d->restoreThroughCursor(); }
        } cursorScope{keepCursor, d};
        if (OverlayTabWidget::_Dragging && OverlayTabWidget::_Dragging != o) {
            if (auto titleBar = qobject_cast<OverlayTitleBar*>(OverlayTabWidget::_Dragging))
                titleBar->endDrag();
            else if (auto splitHandle = qobject_cast<OverlaySplitterHandle*>(OverlayTabWidget::_Dragging))
                splitHandle->endDrag();
        }
        QWidget *grabber = QWidget::mouseGrabber();
        d->lastIntercept = nullptr;
        if (d->mouseTransparent || (grabber && grabber != d->_trackingOverlay))
            return false;
        if (qobject_cast<QAbstractButton*>(o))
            return false;
        if (ev->type() != QEvent::Wheel) {
            if (qobject_cast<OverlayTitleBar*>(o))
                return false;
            // A tab is a button too: a finger's tap brings no hover first, which
            // gives it a ground, and its text is clear between the letters
            if (auto bar = qobject_cast<QTabBar*>(o);
                bar && bar->tabAt(bar->mapFromGlobal(placeOf(ev))) >= 0)
                return false;
        } else if (qobject_cast<QScrollBar*>(o))
            return false;

        if (d->_trackingWidget) {
            keepCursor = true;
            if(!isTreeViewDragging()) {
                d->interceptEvent(d->_trackingWidget, ev);
                if (d->_cursorPanel)
                    d->showThroughCursor(d->_cursorPanel, d->lastIntercept);
            }
            if(isTreeViewDragging()
                    || ev->type() == QEvent::MouseButtonRelease
                    || QApplication::mouseButtons() == Qt::NoButton)
            {
                d->_trackingWidget = nullptr;
                if (d->_trackingOverlay == grabber
                        && ev->type() == QEvent::MouseButtonRelease)
                {
                    d->_trackingOverlay = nullptr;
                    // Must not release mouse here, because otherwise the event
                    // will find its way to the actual widget under cursor.
                    // Instead, return false here to let OverlayTabWidget::event()
                    // release the mouse.
                    return false;
                }
                if(d->_trackingOverlay && grabber == d->_trackingOverlay)
                    d->_trackingOverlay->releaseMouse();
                d->_trackingOverlay = nullptr;
            }
            // Must return true here to filter the event, otherwise ContextMenu
            // event may be routed to the actual widget. Other types of event
            // probably do not matter.
            return true;
        } else if (ev->type() != QEvent::MouseButtonPress
                && ev->type() != QEvent::MouseButtonDblClick
                && QApplication::mouseButtons() != Qt::NoButton)
            return false;

        if(isTreeViewDragging())
            return false;

        OverlayTabWidget *activeTabWidget = nullptr;
        int hit = 0;
        const QPoint pos = placeOf(ev);
        if (OverlayParams::getDockOverlayAutoMouseThrough()
                    && ev->type() != QEvent::Wheel
                    && pos == d->_lastPos)
        {
            hit = 1;
        } else if (ev->type() == QEvent::Wheel
                && !d->wheelDelay.isNull()
                && (isNear(pos, d->wheelPos) || d->wheelDelay > QTime::currentTime()))
        {
            d->wheelDelay = QTime::currentTime().addMSecs(
                    OverlayParams::getDockOverlayWheelDelay());
            d->wheelPos = pos;
            // A wheel that goes on goes where it went: a panel's scrolling
            // stays in the panel over its clear spots, and a zoom of the view
            // goes on over a panel -- it stopped there, and the tree under
            // the pointer scrolled instead (docs/HandsOnQueue.md entry 150)
            if (!d->wheelThrough)
                return false;
            activeTabWidget = findTabWidget(qApp->widgetAt(pos));
            if (!activeTabWidget)
                return false;
            hit = OverlayParams::getDockOverlayAutoMouseThrough();
        } else {
            for(auto widget=qApp->widgetAt(pos); widget ; widget=widget->parentWidget()) {
                int type = widget->windowType();
                if (type != Qt::Widget && type != Qt::Window) {
                    if (type != Qt::SubWindow)
                        hit = -1;
                    break;
                }
                if (ev->type() == QEvent::Wheel) {
                    if (qobject_cast<OverlayTitleBar*>(widget))
                        activeTabWidget = qobject_cast<OverlayTabWidget*>(widget->parentWidget());
                    else if (qobject_cast<OverlaySplitterHandle*>(widget)) {
                        auto parent = widget->parentWidget();
                        if (parent)
                            activeTabWidget = qobject_cast<OverlayTabWidget*>(parent->parentWidget());
                    }
                    if (activeTabWidget)
                        break;
                }
                if (auto tabWidget = qobject_cast<OverlayTabWidget*>(widget)) {
                    if (tabWidget->testAlpha(pos, ev->type() == QEvent::Wheel ? 4 : 1) == 0)
                        activeTabWidget = tabWidget;
                    break;
                }
            }
            if (activeTabWidget) {
                hit = OverlayParams::getDockOverlayAutoMouseThrough();
                d->_lastPos = pos;
            }
        }

        for (OverlayTabWidget *tabWidget : _Overlays) {
            if (tabWidget->getProxyWidget()->hitTest(pos) == OverlayProxyWidget::HitTest::HitInner) {
                if ((ev->type() == QEvent::MouseButtonRelease
                        || ev->type() == QEvent::MouseButtonPress)
                    && static_cast<QMouseEvent*>(ev)->button() == Qt::LeftButton)
                {
                    if (ev->type() == QEvent::MouseButtonRelease)
                        tabWidget->getProxyWidget()->onMousePress();
                    return true;
                }
            }
        }

        if (hit <= 0) {
            d->_lastPos.setX(INT_MAX);
            if (ev->type() == QEvent::Wheel) {
                d->wheelDelay = QTime::currentTime().addMSecs(OverlayParams::getDockOverlayWheelDelay());
                d->wheelPos = pos;
                // to a panel, or to whatever is under the pointer beside the
                // panels -- the view, for one
                d->wheelThrough = !findTabWidget(qApp->widgetAt(pos));
            }
            return false;
        }

        auto hitWidget = mdi->childAt(mdi->mapFromGlobal(pos));
        if (!hitWidget)
            return false;

        if (!activeTabWidget)
            activeTabWidget = findTabWidget(qApp->widgetAt(pos));
        // Passed on wherever the panel under the pointer has painted nothing,
        // its transparent mode on or not: the reporter's rule is the
        // background, "pass through on full transparent background". The mode
        // used to be asked here as well, and a task panel, whose own ground
        // is clear with the mode off too, passed nothing then
        // (docs/HandsOnQueue.md entry 86).
        if(!activeTabWidget)
            return false;

        // A release goes where its press went. One whose press was passed
        // on is handled above, by the widget tracked; any other release is
        // the widget's that took the press. A view cell's border dragged
        // and let go over a see-through panel had its release passed on to
        // the view under the panel: the border never saw it, the cell was
        // not closed, and the drag's frames stayed (docs/HandsOnQueue.md
        // entry 117).
        if (ev->type() == QEvent::MouseButtonRelease)
            return false;

        if (ev->type() == QEvent::Wheel) {
            // passed on to the view: the wheel stays the view's while it goes
            // on (entry 150)
            d->wheelDelay = QTime::currentTime().addMSecs(OverlayParams::getDockOverlayWheelDelay());
            d->wheelPos = pos;
            d->wheelThrough = true;
        }
        ev->accept();
        d->interceptEvent(hitWidget, ev);
        if (const QPoint pointer = pointerPos(); pointer != pos) {
            FC_LOG("overlay: event " << int(ev->type()) << " at " << pos.x() << "," << pos.y()
                   << " passed on through " << activeTabWidget->objectName().toUtf8().constData()
                   << " while the pointer is at " << pointer.x() << "," << pointer.y());
        }
        keepCursor = true;
        if (ev->type() != QEvent::Wheel && ev->type() != QEvent::ContextMenu)
            d->showThroughCursor(activeTabWidget, d->lastIntercept);
        if (ev->isAccepted() && ev->type() == QEvent::MouseButtonPress) {
            hitWidget->setFocus();
            d->_trackingWidget = hitWidget;
            d->_trackingOverlay = activeTabWidget;
            d->_trackingOverlay->grabMouse();
        }
        return true;
    }
    default:
        break;
    }
    return false;
}

namespace {
class  MouseGrabberGuard {
public:
    explicit MouseGrabberGuard(QWidget *grabber)
    {
        if (grabber && grabber == QWidget::mouseGrabber()) {
            _grabber = grabber;
            _grabber->releaseMouse();
        }
    }
    ~MouseGrabberGuard()
    {
        if (_grabber)
            _grabber->grabMouse();
    }

    QPointer<QWidget> _grabber;
};
}// anonymous namespace

void OverlayManager::Private::interceptEvent(QWidget *widget, QEvent *ev)
{
    Base::StateLocker guard(this->intercepting);
    MouseGrabberGuard grabberGuard(_trackingOverlay);

    lastIntercept = nullptr;
    auto getChildAt = [](QWidget *w, const QPoint &pos) {
        QWidget *res = w;
        for (; w; w = w->childAt(w->mapFromGlobal(pos))) {
            if (auto scrollArea = qobject_cast<QAbstractScrollArea*>(w)) {
                return scrollArea->viewport();
            }
            res = w;
        }
        return res;
    };

    switch(ev->type()) {
    case QEvent::MouseButtonRelease:
    case QEvent::MouseButtonPress:
    case QEvent::MouseMove:
    case QEvent::MouseButtonDblClick: {
        auto me = static_cast<QMouseEvent*>(ev);
#if QT_VERSION < QT_VERSION_CHECK(6,0,0)
        QPointF screenPos = me->screenPos();
        QPoint point = me->globalPos();
#else
        QPointF screenPos = me->globalPosition();
        QPoint point = screenPos.toPoint();
#endif
        lastIntercept = getChildAt(widget, point);
        QMouseEvent mouseEvent(ev->type(),
                            lastIntercept->mapFromGlobal(point),
                            screenPos,
                            me->button(),
                            me->buttons(),
                            me->modifiers());
        QApplication::sendEvent(lastIntercept, &mouseEvent);
        break;
    }
    case QEvent::Wheel: {
        auto we = static_cast<QWheelEvent*>(ev);
#if QT_VERSION < QT_VERSION_CHECK(5,15,0)
        QPoint globalPos = we->globalPos();
#else
        QPoint globalPos = we->globalPosition().toPoint();
#endif
        lastIntercept = getChildAt(widget, globalPos);

        // For some reason in case of 3D View we have to target it directly instead of targeting
        // the viewport of QAbstractScrollArea like it works for all other widgets of that kind.
        // That's why for this event we have to traverse up the widget tree to find if it is part
        // of the 3D view.
        for (auto parent = lastIntercept; parent; parent = parent->parentWidget()) {
            if (qobject_cast<View3DInventorViewer*>(parent)) {
                lastIntercept = parent;
                break;
            }
        }

#if QT_VERSION >= QT_VERSION_CHECK(5,12,0)
        QWheelEvent wheelEvent(lastIntercept->mapFromGlobal(globalPos),
                               globalPos,
                               we->pixelDelta(),
                               we->angleDelta(),
                               we->buttons(),
                               we->modifiers(),
                               we->phase(),
                               we->inverted(),
                               we->source());
#else
        QWheelEvent wheelEvent(lastIntercept->mapFromGlobal(globalPos),
                               globalPos,
                               we->pixelDelta(),
                               we->angleDelta(),
                               0,
                               Qt::Vertical,
                               we->buttons(),
                               we->modifiers(),
                               we->phase(),
                               we->source(),
                               we->inverted());
#endif
        QApplication::sendEvent(lastIntercept, &wheelEvent);
        break;
    }
    case QEvent::ContextMenu: {
        auto ce = static_cast<QContextMenuEvent*>(ev);
        lastIntercept = getChildAt(widget, ce->globalPos());
        QContextMenuEvent contextMenuEvent(ce->reason(), 
                                           lastIntercept->mapFromGlobal(ce->globalPos()),
                                           ce->globalPos());
        QApplication::sendEvent(lastIntercept, &contextMenuEvent);
        break;
    }
    default:
        break;
    }
}

void OverlayManager::refresh(QWidget *widget, bool refreshStyle)
{
    d->refresh(widget, refreshStyle);
}

void OverlayManager::setMouseTransparent(bool enabled)
{
    d->setMouseTransparent(enabled);
}

bool OverlayManager::isMouseTransparent() const
{
    return d->mouseTransparent;
}

int OverlayManager::overlayAlpha(int alpha)
{
    if (alpha < 0)
        alpha = int(OverlayParams::getDockOverlayAlpha());
    return std::clamp(alpha, 0, 255);
}

QColor OverlayManager::laidOver(const QBrush &top, const QColor &below)
{
    if (top.style() == Qt::NoBrush)
        return below;
    const QColor colour = top.color();
    const double a = colour.alphaF();
    return QColor::fromRgbF(float(colour.redF() * a + below.redF() * (1 - a)),
                            float(colour.greenF() * a + below.greenF() * (1 - a)),
                            float(colour.blueF() * a + below.blueF() * (1 - a)));
}

double OverlayManager::contrast(const QColor &a, const QColor &b)
{
    auto luminance = [](const QColor &c) {
        auto linear = [](double v) {
            return v <= 0.04045 ? v / 12.92 : std::pow((v + 0.055) / 1.055, 2.4);
        };
        return 0.2126 * linear(c.redF()) + 0.7152 * linear(c.greenF())
            + 0.0722 * linear(c.blueF());
    };
    const double la = luminance(a);
    const double lb = luminance(b);
    return (std::max(la, lb) + 0.05) / (std::min(la, lb) + 0.05);
}

QBrush OverlayManager::overlayHoverBackground(int alpha)
{
    auto manager = Application::Instance ? Application::Instance->styleParameterManager()
                                         : nullptr;
    if (!manager)
        return QBrush();
    // A theme that has no colour for it draws no bar under the pointer
    const auto value = manager->resolve(std::string("AccentHoverColor"));
    if (!value || !std::holds_alternative<Base::Color>(*value))
        return QBrush();
    const Base::Color colour = std::get<Base::Color>(*value);
    QColor hover = QColor::fromRgbF(colour.r, colour.g, colour.b);
    hover.setAlpha(overlayAlpha(alpha));
    return QBrush(hover);
}

void OverlayManager::paintTextGround(QPainter &painter, const QTextBlock &block,
                                     const QPointF &pos, const QBrush &ground)
{
    const QTextLayout *layout = block.layout();
    if (!layout || ground.style() == Qt::NoBrush)
        return;
    for (int i = 0, count = layout->lineCount(); i < count; ++i) {
        const QRectF text = layout->lineAt(i).naturalTextRect().translated(pos);
        // an empty line has no text to read and gets no ground
        if (text.width() > 0)
            painter.fillRect(text.adjusted(-2, 0, 2, 0), ground);
    }
}

QBrush OverlayManager::overlayTextGround(const QColor &own, const QWidget *where,
                                         const QColor &text)
{
    // The items' ground, followed by the theme or set -- "item background
    // color (when auto not enabled) shall apply to tree view and python
    // console and report view, and selection view" (docs/HandsOnQueue.md
    // entry 98, 2026-10-14)
    QBrush brush = overlayItemBackground(QBrush(), -1, where);
    // None set: the view's own background. Not its palette's: an overlay's
    // style sheet has made that one transparent.
    QColor colour = own.isValid() ? own : QApplication::palette().color(QPalette::Base);
    // The same where the text is lost on the items' ground: its colours are
    // made for the page it has when docked (register 923)
    constexpr double Lost = 2.9;
    if (brush.style() != Qt::NoBrush) {
        const double read = text.isValid()
            ? contrast(text, laidOver(brush, overlayViewGround(where))) : Lost;
        if (read >= Lost || contrast(text, colour) <= read)
            return brush;
    }
    colour.setAlpha(overlayAlpha());
    return QBrush(colour);
}

/// The overlay \a widget is in, or none
static const OverlayTabWidget *overlayOf(const QWidget *widget)
{
    for (const QWidget *w = widget; w; w = w->parentWidget()) {
        if (auto tab = qobject_cast<const OverlayTabWidget*>(w))
            return tab;
    }
    return nullptr;
}

bool OverlayManager::overlayOutlinesText(const QWidget *widget)
{
    auto tab = overlayOf(widget);
    return tab && tab->outlinesText();
}

/// The side of the main window the overlay of \a widget is on;
/// Qt::NoDockWidgetArea for a widget in no overlay
static Qt::DockWidgetArea overlaySideOf(const QWidget *widget)
{
    auto tab = overlayOf(widget);
    return tab ? tab->getDockArea() : Qt::NoDockWidgetArea;
}

static QColor packedColour(unsigned long packed)
{
    App::Color colour;
    colour.setPackedValue(static_cast<uint32_t>(packed));
    return QColor::fromRgbF(colour.r, colour.g, colour.b);
}

/** The radial background's colour at a point of its view, \a x and \a y from
 * -1 to 1 across it, as SoFCBackgroundGradient draws it: from the centre's
 * colour to the rim's on a circle of radius sqrt(2), through the middle's on
 * an oval 0.3 sqrt(2) by sqrt(1/2) where that one is used. Between the oval
 * and the circle a point of the oval runs to the point of the circle at the
 * same angle; how far along its point is, is found by halving.
 */
static void radialColourAt(double x, double y, const double centre[3], const double middle[3],
                           const double rim[3], bool useMiddle, double out[3])
{
    auto mix = [out](const double *a, const double *b, double t) {
        t = std::clamp(t, 0.0, 1.0);
        for (int i = 0; i < 3; ++i)
            out[i] = a[i] + (b[i] - a[i]) * t;
    };
    const double R = std::sqrt(2.0);
    if (!useMiddle) {
        mix(centre, rim, std::sqrt(x * x + y * y) / R);
        return;
    }
    const double a = 0.3 * std::sqrt(2.0);
    const double b = std::sqrt(0.5);
    const double inner = std::sqrt((x / a) * (x / a) + (y / b) * (y / b));
    if (inner <= 1.0) {
        mix(centre, middle, inner);
        return;
    }
    // outside the oval: the s of the ring through the point, oval at 0,
    // circle at 1
    double lo = 0.0;
    double hi = 1.0;
    for (int i = 0; i < 16; ++i) {
        const double s = (lo + hi) / 2;
        const double ra = a + (R - a) * s;
        const double rb = b + (R - b) * s;
        if ((x / ra) * (x / ra) + (y / rb) * (y / rb) > 1.0)
            lo = s;
        else
            hi = s;
    }
    mix(middle, rim, (lo + hi) / 2);
}

/** The radial background averaged over what the overlay of \a where covers
 * of the 3D view under it -- "suggest a way to calculate a better auto item
 * background color when radial background is enabled, so it blend in better"
 * (docs/HandsOnQueue.md entry 98, 2026-10-14; the average was the proposal,
 * agreed the same day). Invalid where no 3D view lies under the overlay.
 *
 * Asked by every item painted: worked out once for a place of the overlay
 * and of its view and the colours, and kept while those stay.
 */
static QColor radialAverageUnder(const QWidget *where)
{
    auto tab = overlayOf(where);
    if (!tab || !getMainWindow())
        return QColor();
    const QRect panel(tab->mapToGlobal(QPoint(0, 0)), tab->size());
    const unsigned long colours[3] = {ViewParams::getBackgroundColor2(),
                                      ViewParams::getBackgroundColor4(),
                                      ViewParams::getBackgroundColor3()};
    const bool useMiddle = ViewParams::getUseBackgroundColorMid();

    struct Kept {
        QPointer<QWidget> view;
        QRect panel;
        QRect viewRect;
        unsigned long colours[3];
        bool useMiddle;
        QColor result;
    };
    static std::vector<Kept> kept;
    auto viewRectOf = [](const QWidget *view) {
        return QRect(view->mapToGlobal(QPoint(0, 0)), view->size());
    };
    for (const Kept &k : kept) {
        if (k.view && k.view->isVisible() && k.panel == panel
                && k.viewRect == viewRectOf(k.view) && k.useMiddle == useMiddle
                && std::equal(colours, colours + 3, k.colours))
            return k.result;
    }

    // The 3D view the overlay covers most of: with the view split, the one
    // whose background the panel mostly lies on
    QWidget *view = nullptr;
    QRect area;
    qint64 best = 0;
    const auto views = getMainWindow()->findChildren<View3DInventor*>();
    for (View3DInventor *view3d : views) {
        QWidget *gl = view3d->getViewer() ? view3d->getViewer()->getGLWidget() : nullptr;
        if (!gl || !gl->isVisible() || gl->window() != tab->window())
            continue;
        const QRect common = panel.intersected(viewRectOf(gl));
        const qint64 size = qint64(common.width()) * common.height();
        if (size > best) {
            best = size;
            view = gl;
            area = common;
        }
    }
    if (!view)
        return QColor();

    double c[3][3];
    for (int i = 0; i < 3; ++i) {
        const QColor q = packedColour(colours[i]);
        c[i][0] = q.redF();
        c[i][1] = q.greenF();
        c[i][2] = q.blueF();
    }
    // an 8 by 8 grid over the part covered, each point in the middle of its
    // square
    const QRect viewRect = viewRectOf(view);
    const int n = 8;
    double sum[3] = {0, 0, 0};
    for (int j = 0; j < n; ++j) {
        for (int i = 0; i < n; ++i) {
            const double px = area.left() + (i + 0.5) * area.width() / n;
            const double py = area.top() + (j + 0.5) * area.height() / n;
            const double x = 2.0 * (px - viewRect.left()) / std::max(1, viewRect.width()) - 1.0;
            const double y = 1.0 - 2.0 * (py - viewRect.top()) / std::max(1, viewRect.height());
            double at[3];
            radialColourAt(x, y, c[0], c[1], c[2], useMiddle, at);
            for (int k = 0; k < 3; ++k)
                sum[k] += at[k];
        }
    }
    const QColor result = QColor::fromRgbF(float(sum[0] / (n * n)), float(sum[1] / (n * n)),
                                           float(sum[2] / (n * n)));

    // one kept for each overlay's place: four sides, and a few gone stale
    if (kept.size() >= 8)
        kept.erase(kept.begin());
    Kept k{view, panel, viewRect, {colours[0], colours[1], colours[2]}, useMiddle, result};
    kept.push_back(k);
    return result;
}

QColor OverlayManager::overlayViewGround(const QWidget *where)
{
    // The colour the 3D view has where the panel lies over it. A linear
    // gradient runs from its first colour at the top to its last at the
    // bottom; a radial one, averaged over what the panel covers of it, or
    // its rim's colour with no view under the panel. (Linear wins where
    // both are on, as in the view.)
    if (ViewParams::getGradient())
        return packedColour(overlaySideOf(where) == Qt::BottomDockWidgetArea
            ? ViewParams::getBackgroundColor3() : ViewParams::getBackgroundColor2());
    if (ViewParams::getRadialGradient()) {
        const QColor ground = radialAverageUnder(where);
        return ground.isValid() ? ground : packedColour(ViewParams::getBackgroundColor3());
    }
    return packedColour(ViewParams::getBackgroundColor());
}

QColor OverlayManager::overlayHintColour(const QColor &sheet, const QWidget *where)
{
    // The sheet's colour where it stands out from the view's ground; else a
    // light grey on a dark ground and a dark one on a light ground. The
    // Dark sheets' hint was a dark grey, lost on the Dark theme's view
    // (docs/HandsOnQueue.md entry 122: "make overlay auto hide hint color
    // theme aware, current color is not visible in dark theme").
    const QColor ground = overlayViewGround(where);
    auto luma = [](const QColor &c) {
        return 0.299 * c.redF() + 0.587 * c.greenF() + 0.114 * c.blueF();
    };
    if (sheet.isValid() && std::abs(luma(sheet) - luma(ground)) >= 0.3)
        return sheet;
    QColor colour = luma(ground) < 0.5 ? QColor(220, 220, 220) : QColor(50, 50, 50);
    colour.setAlpha(sheet.isValid() ? sheet.alpha() : 150);
    return colour;
}

QBrush OverlayManager::overlayItemBackground(const QBrush &own, int alpha, const QWidget *where)
{
    QBrush brush = own;
    if (brush.style() == Qt::NoBrush) {
        App::Color colour;
        if (!OverlayParams::getDockOverlayThemeItemColor()) {
            // The tree view's own colour, as stored: alpha and all, and none
            // at all while that setting is empty
            if (!TreeParams::getItemBackground())
                return QBrush();
            colour.setPackedValue(TreeParams::getItemBackground());
            return QBrush(QColor::fromRgbF(colour.r, colour.g, colour.b, colour.a));
        }
        brush = QBrush(overlayViewGround(where));
        alpha = overlayAlpha(alpha);
    }
    if (alpha >= 0) {
        QColor colour = brush.color();
        colour.setAlpha(std::min(alpha, 255));
        brush.setColor(colour);
    }
    return brush;
}

/// Whether \a view wears the overlay's look: in an overlaid dock, or in a task
/// panel laid over the picture of its view
static bool hasOverlayLook(const QWidget *view);

bool OverlayManager::hasOverlayRowBands(const QWidget *view)
{
    if (!view || !(qobject_cast<const QListView*>(view) || qobject_cast<const QTreeView*>(view)
                   || qobject_cast<const QTableView*>(view)))
        return false;
    // The model tree keeps its own: a ground behind each item's text alone,
    // by its own settings (entries 69, 87, 98; the reporter, entry 193)
    if (qobject_cast<const TreeWidget*>(view))
        return false;
    return hasOverlayLook(view);
}

static bool hasOverlayLook(const QWidget *view)
{
    if (!view)
        return false;
    const QWidget *tab = overlayOf(view);
    // A task panel laid over the picture in its view (TaskPanelHost, in
    // overlay mode) looks as an overlaid dock does, the same look set on
    // its page (OverlayTabWidget::applyOverlayLook()): its lists take the
    // bands too, or they stood on one opaque ground there (the user,
    // docs/HandsOnQueue.md entry 208)
    if (!tab) {
        auto host = TaskView::TaskPanelHost::hostAround(view);
        if (host && !host->isBeside())
            tab = host;
    }
    // a combo box's list is a window of its own
    if (!tab || view->window() != tab->window())
        return false;
    // The overlay look is set on each widget of the panel, but not inside a
    // task panel's boxes (OverlayTabWidget::setOverlayMode()): there the
    // widget the outermost box is in says
    const QWidget *decides = view;
    for (const QWidget *w = view; w && w != tab; w = w->parentWidget()) {
        if (qobject_cast<const TaskView::TaskBox*>(w))
            decides = w->parentWidget();
    }
    return decides && decides->testAttribute(Qt::WA_NoSystemBackground);
}

// The property OverlayManager::updateScrollBars() marks its own bars with
static const char *OverlayMadeBars = "_overlayMadeBars";

static bool wantsOverlayScrollBars(const QAbstractScrollArea *area)
{
    if (qobject_cast<const TreeWidget*>(area) && TreeParams::getHideScrollBarInOverlay())
        return false;
    if (qobject_cast<const PropertyEditor::PropertyEditor*>(area)
            && OverlayParams::getDockOverlayHidePropertyViewScrollBar())
        return false;
    return hasOverlayLook(area);
}

static void updateAreaScrollBars(QAbstractScrollArea *area)
{
    auto bars = OverlayScrollBars::of(area);
    if (bars && !bars->property(OverlayMadeBars).toBool())
        return;
    const bool want = wantsOverlayScrollBars(area);
    if (bars && !want) {
        bars->remove();
    }
    else if (!bars && want
             && (area->verticalScrollBarPolicy() != Qt::ScrollBarAlwaysOff
                 || area->horizontalScrollBarPolicy() != Qt::ScrollBarAlwaysOff)) {
        bars = new OverlayScrollBars(area);
        bars->setProperty(OverlayMadeBars, true);
    }
}

void OverlayManager::updateScrollBars(QWidget *widget)
{
    if (!widget)
        return;
    if (auto area = qobject_cast<QAbstractScrollArea*>(widget))
        updateAreaScrollBars(area);
    const auto areas = widget->findChildren<QAbstractScrollArea*>();
    for (auto area : areas)
        updateAreaScrollBars(area);
}

/** A group box, or a bare frame, in an overlaid task panel: the theme's
 * ground the settings' rules take away (entry 220) given back faint -- the
 * colour and the opacity of a list's second rows (paintRowBands()), so that
 * it still reads as a box (docs/HandsOnQueue.md entry 223, the reporter: "do
 * not make the group box background completely transparent ... Maybe like
 * the alternative item background, do that for all group box in overlay
 * panel"; "yes, include plain frames").
 */
static bool paintsBoxGround(const QWidget *widget)
{
    bool frame = false;
    if (!qobject_cast<const QGroupBox*>(widget)) {
        // a bare frame, that class only: a label, a list or a text box is a
        // frame too; a line between two parts of a panel is not a box
        auto f = qobject_cast<const QFrame*>(widget);
        if (!f || f->metaObject() != &QFrame::staticMetaObject
                || f->frameShape() == QFrame::HLine || f->frameShape() == QFrame::VLine)
            return false;
        frame = true;
    }
    // inside a task panel's content, not that frame itself; and in no box
    // that has a ground already -- two would add up to all but opaque
    // (Hole's DrillFrame, in its group box)
    bool inContent = false;
    for (auto p = widget->parentWidget(); p; p = p->parentWidget()) {
        if (qobject_cast<const QFrame*>(p) && p->property("class").toString() == QLatin1String("content")) {
            inContent = true;
            break;
        }
        if (qobject_cast<const QGroupBox*>(p))
            return false;
        auto pf = qobject_cast<const QFrame*>(p);
        if (pf && pf->metaObject() == &QFrame::staticMetaObject
                && pf->frameShape() != QFrame::HLine && pf->frameShape() != QFrame::VLine
                && !pf->property("class").isValid())
            return false;
    }
    if (!inContent || (frame && widget->property("class").isValid()))
        return false;
    return hasOverlayLook(widget);
}

static void paintBoxGround(QWidget *widget, const QPaintEvent *ev)
{
    QRect area = widget->rect();
    if (auto box = qobject_cast<QGroupBox*>(widget)) {
        // the box's frame, not the strip its title stands in above it
        struct BoxAccess : QGroupBox {
            using QGroupBox::initStyleOption;
        };
        QStyleOptionGroupBox opt;
        (box->*&BoxAccess::initStyleOption)(&opt);
        area = box->style()->subControlRect(QStyle::CC_GroupBox, &opt,
                                            QStyle::SC_GroupBoxFrame, box);
    }
    if (area.isEmpty())
        return;
    QColor ground = widget->palette().color(QPalette::AlternateBase);
    ground.setAlpha(OverlayManager::overlayAlpha());
    QPainter painter(widget);
    painter.setClipRegion(ev->region());
    painter.setRenderHint(QPainter::Antialiasing);
    painter.setPen(Qt::NoPen);
    painter.setBrush(ground);
    painter.drawRoundedRect(QRectF(area).adjusted(0.5, 0.5, -0.5, -0.5), 2.0, 2.0);
}

void OverlayManager::overlayRowBrushes(const QAbstractItemView *view, QBrush &even, QBrush &odd)
{
    // what a style sheet set on the view, as for its items (PropertyEditor,
    // TreeWidget): its overlayItemBackground and overlayAlpha
    QBrush own;
    int alpha = -1;
    const QVariant ownBrush = view->property("overlayItemBackground");
    if (ownBrush.canConvert<QBrush>())
        own = ownBrush.value<QBrush>();
    const QVariant ownAlpha = view->property("overlayAlpha");
    if (ownAlpha.isValid())
        alpha = ownAlpha.toInt();
    if (own.style() == Qt::NoBrush) {
        // A list in a task panel has the panel's text colour, which need not
        // read on the 3D view's: black on Classic's dark blue, or in the Light
        // theme on a dark background. The theme's ground for a list then
        // (register 899)
        using Sheet = OverlayStyleSheet;
        const QColor field = Sheet::instance()->panelField;
        const QColor text = view->palette().color(QPalette::Text);
        const QBrush items = OverlayManager::overlayItemBackground(own, alpha, view);
        const bool lost = field.isValid() && items.style() != Qt::NoBrush
            && OverlayManager::contrast(text, items.color()) < Sheet::Readable
            && OverlayManager::contrast(text, field)
                > OverlayManager::contrast(text, items.color());
        for (auto p = lost ? view->parentWidget() : nullptr; p; p = p->parentWidget()) {
            if (qobject_cast<QFrame*>(p)
                    && p->property("class").toString() == QLatin1String("content")) {
                own = QBrush(field);
                alpha = OverlayManager::overlayAlpha(alpha);
                break;
            }
        }
    }
    even = OverlayManager::overlayItemBackground(own, alpha, view);
    QColor second = view->palette().color(QPalette::AlternateBase);
    second.setAlpha(OverlayManager::overlayAlpha(alpha));
    odd = QBrush(second);
}

/// The overlay's row bands of \a view, painted on its viewport before its
/// items are (OverlayManager::hasOverlayRowBands()). Every second row shown,
/// counted by the rows shown above it as the style counts them -- in a tree
/// a row with a colour to show is taller than one with a number, and
/// collapsed rows do not count.
static void paintRowBands(QAbstractItemView *view, const QPaintEvent *ev)
{
    // The view's own alternate fill is the style sheet's, at its opacity
    // and no other: off while the bands are on, back after
    static const char *ownAlternate = "_fc_overlayOwnAlternate";
    if (!OverlayManager::hasOverlayRowBands(view)) {
        if (view->property(ownAlternate).toBool()) {
            view->setProperty(ownAlternate, QVariant());
            view->setAlternatingRowColors(true);
        }
        return;
    }
    if (view->alternatingRowColors()) {
        view->setProperty(ownAlternate, true);
        view->setAlternatingRowColors(false);
    }
    if (!view->model())
        return;
    // The rows as the view is about to paint them: its paint event lays out
    // what is pending first, and this runs before it -- a property view's
    // rows read here were those of before a row grew taller
    struct LayoutAccess : QAbstractItemView {
        using QAbstractItemView::executeDelayedItemsLayout;
    };
    (view->*&LayoutAccess::executeDelayedItemsLayout)();

    QBrush even, odd;
    OverlayManager::overlayRowBrushes(view, even, odd);

    QWidget *viewport = view->viewport();
    const int width = viewport->width();
    const int height = viewport->height();
    QPainter painter(viewport);
    painter.setClipRegion(ev->region());
    auto band = [&](int top, int rowHeight, int shown) {
        const QBrush &brush = (shown & 1) ? odd : even;
        if (brush.style() != Qt::NoBrush && brush.color().alpha() != 0)
            painter.fillRect(QRect(0, top, width, rowHeight), brush);
    };

    if (auto tree = qobject_cast<QTreeView*>(view)) {
        // a point past the indentation, in the first column shown
        auto properties = qobject_cast<PropertyEditor::PropertyEditor*>(tree);
        auto header = tree->header();
        const int first = header->logicalIndexAt(0) >= 0 ? header->logicalIndexAt(0) : 0;
        const int x = std::max(header->sectionViewportPosition(first)
                               + header->sectionSize(first) - 2, 0);
        QModelIndex index = tree->indexAt(QPoint(x, 0));
        if (!index.isValid())
            index = tree->indexAt(QPoint(x, 1));
        int shown = 0;
        for (QModelIndex i = tree->indexAbove(index); i.isValid(); i = tree->indexAbove(i))
            ++shown;
        for (; index.isValid(); index = tree->indexBelow(index), ++shown) {
            const QRect rect = tree->visualRect(index);
            if (rect.top() >= height)
                break;
            // a property view's group has a ground of its own over this one:
            // the same under each, or their names' colour could not be one
            // (PropertyEditor::overlayGroupText())
            band(rect.top(), rect.height(), properties && properties->isGroupRow(index) ? 0 : shown);
        }
    }
    else if (auto table = qobject_cast<QTableView*>(view)) {
        const int rows = table->model()->rowCount(table->rootIndex());
        int shown = 0;
        for (int row = 0; row < rows; ++row) {
            if (table->isRowHidden(row))
                continue;
            const int top = table->rowViewportPosition(row);
            if (top >= height)
                break;
            const int rowHeight = table->rowHeight(row);
            if (top + rowHeight > 0)
                band(top, rowHeight, shown);
            ++shown;
        }
    }
    else if (auto list = qobject_cast<QListView*>(view)) {
        // a list of rows, as a task panel's and the selection view's are
        if (list->viewMode() != QListView::ListMode || list->flow() != QListView::TopToBottom)
            return;
        const QModelIndex root = list->rootIndex();
        const int rows = list->model()->rowCount(root);
        int shown = 0;
        for (int row = 0; row < rows; ++row) {
            if (list->isRowHidden(row))
                continue;
            const QRect rect = list->visualRect(list->model()->index(row, list->modelColumn(), root));
            if (rect.top() >= height)
                break;
            if (rect.bottom() >= 0)
                band(rect.top(), rect.height(), shown);
            ++shown;
        }
    }
}

void OverlayManager::addCover(QWidget *cover)
{
    if (!cover || d->covers.contains(cover))
        return;
    d->covers.append(cover);
    cover->installEventFilter(d->coverWatch);
    connect(cover, &QObject::destroyed, this, [this](QObject *gone) {
        d->covers.removeAll(static_cast<QWidget*>(gone));
        Q_EMIT coverChanged();
    });
    Q_EMIT coverChanged();
}

static QVector<QRect> dockRects(const QWidget *widget, bool taskContent = false);

QRegion OverlayManager::covered(const QWidget *widget) const
{
    QRegion region;
    for (const QRect &r : coverRects(widget))
        region += r;
    return region;
}

QVector<QRect> OverlayManager::coverRects(const QWidget *widget, bool taskContent) const
{
    QVector<QRect> rects = dockRects(widget, taskContent);
    if (!widget || OverlayTabWidget::tearingDown())
        return rects;
    for (QWidget *cover : d->covers) {
        // nor what the widget itself sits in, as with the docks (dockRects())
        if (!cover->isVisible() || cover->window() != widget->window()
                || cover == widget || cover->isAncestorOf(widget))
            continue;
        const QRect local = QRect(widget->mapFromGlobal(cover->mapToGlobal(QPoint(0, 0))),
                                  cover->size()).intersected(widget->rect());
        if (!local.isEmpty())
            rects.push_back(local);
    }
    return rects;
}

QRegion OverlayManager::occupied(const QWidget *widget) const
{
    QRegion region;
    for (const QRect &r : dockRects(widget))
        region += r;
    return region;
}

/** Whether a see-through overlaid dock shows task views and nothing else;
 * if so, what they show -- the boxes in their task panels -- added to \a
 * content, in screen coordinates. A task panel's own ground is clear there:
 * an empty one covers nothing, one with a box at its top only that box
 * (docs/HandsOnQueue.md entry 233, the reporter: "if Task overlay panel is
 * empty, then do not slide out affected scroll bar").
 */
static bool taskContent(OverlayTabWidget *tabWidget, QVector<QRect> &content)
{
    if (!tabWidget->isTransparent())
        return false;
    QVector<QRect> found;
    bool tasks = false;
    QSplitter *splitter = tabWidget->getSplitter();
    for (int i = 0, c = splitter ? splitter->count() : 0; i < c; ++i) {
        QWidget *w = splitter->widget(i);
        if (!w || !w->isVisible())
            continue;
        auto taskView = w->findChild<TaskView::TaskView*>();
        if (!taskView || !taskView->isVisible())
            return false;
        tasks = true;
        for (auto panel : taskView->findChildren<TaskView::TaskPanel*>()) {
            if (!panel->isVisible())
                continue;
            for (QObject *child : panel->children()) {
                auto box = qobject_cast<QWidget*>(child);
                if (box && box->isVisible() && !box->isWindow())
                    found.push_back(QRect(box->mapToGlobal(QPoint(0, 0)), box->size()));
            }
        }
    }
    if (tasks)
        content += found;
    return tasks;
}

// The shown overlaid docks' rectangles in widget, one each; with taskContent,
// a see-through dock showing task views by what they show (taskContent())
static QVector<QRect> dockRects(const QWidget *widget, bool taskContent)
{
    QVector<QRect> rects;
    // the overlays half gone at the end: nothing to ask them (register 500)
    if (!widget || OverlayTabWidget::tearingDown())
        return rects;
    for (OverlayTabWidget *tabWidget : _Overlays) {
        // Not asked whether it isOverlaid(): that is its see-through look,
        // which the dock under the pointer and the one with the focus are
        // taken out of for as long as that lasts. It stands over the view
        // all the same, and a panel that took its strip for free then slid
        // under it at every hover (docs/HandsOnQueue.md entry 68).
        if (!tabWidget || !tabWidget->count() || !tabWidget->isVisible()
                || tabWidget->getState() > OverlayTabWidget::State::Normal)
            continue;
        // An area is never covered by its own panel (register 712). At rest
        // the panel spans the area from side to side and asked nothing of it;
        // while it slides in, the area is shifted inside it and the panel
        // covered only part of it -- a dock at one side, to the area's
        // scroll bars, which went to its middle and stayed there.
        if (tabWidget->isAncestorOf(widget))
            continue;
        QVector<QRect> content;
        if (taskContent && ::taskContent(tabWidget, content)) {
            for (const QRect &global : content) {
                const QRect local = QRect(widget->mapFromGlobal(global.topLeft()), global.size())
                    .intersected(widget->rect());
                if (!local.isEmpty())
                    rects.push_back(local);
            }
            continue;
        }
        const QRect global(tabWidget->mapToGlobal(QPoint(0, 0)), tabWidget->size());
        const QRect local = QRect(widget->mapFromGlobal(global.topLeft()), global.size())
            .intersected(widget->rect());
        if (!local.isEmpty())
            rects.push_back(local);
    }
    return rects;
}

bool OverlayManager::holdsDock(const QDockWidget *dock) const
{
    return d->_overlayMap.count(const_cast<QDockWidget*>(dock)) > 0;
}

bool OverlayManager::isUnderOverlay() const
{
    return OverlayParams::getDockOverlayAutoMouseThrough()
        && findTabWidget(qApp->widgetAt(pointerPos()), true);
}

void OverlayManager::save()
{
    d->save();
}

void OverlayManager::restore()
{
    d->restore();

    if (Control().taskPanel())
        connect(Control().taskPanel(), &TaskView::TaskView::taskUpdate,
                this, &OverlayManager::onTaskViewUpdate);
}

void OverlayManager::setupTitleBar(QDockWidget *dock, QWidget *content)
{
    d->setupTitleBar(dock, content);
}

void OverlayManager::onFocusChanged(QWidget *old, QWidget *now)
{
    d->onFocusChanged(old, now);
}

void OverlayManager::onAction()
{
    QAction *action = qobject_cast<QAction*>(sender());
    if(action)
        d->onAction(action);
}

void OverlayManager::dragDockWidget(const QPoint &pos,
                                    QWidget *src,
                                    const QPoint &offset,
                                    const QSize &size,
                                    bool drop)
{
    d->dragDockWidget(pos, src, offset, size, drop);
}

void OverlayManager::floatDockWidget(QDockWidget *dock)
{
    d->floatDockWidget(dock);
}

void OverlayManager::registerDockWidget(const QString &name, OverlayTabWidget *widget)
{
    d->registerDockWidget(name, widget);
}

void OverlayManager::unregisterDockWidget(const QString &name, OverlayTabWidget *widget)
{
    d->unregisterDockWidget(name, widget);
}

QWidget *OverlayManager::getLastMouseInterceptWidget() const
{
    return d->lastIntercept;
}

const QString &OverlayManager::getStyleSheet(const OverlayTabWidget *where) const
{
    auto sheets = OverlayStyleSheet::instance();
    if (!where)
        return sheets->activeStyleSheet;
    // Asked of one that is not see-through as well: with the eye off a panel
    // is opaque while the pointer is on it and see-through when it has gone,
    // and would turn from dark to light at each pass
    // What stands behind the texts: the items' ground over the view
    return sheets->sheetOver(laidOver(overlayItemBackground(QBrush(), -1, where),
                                      overlayViewGround(where)),
                             where->styleSheet());
}

void OverlayManager::followView()
{
    bool changed = false;
    for (auto o : d->_overlayInfos) {
        auto tab = o->tabWidget;
        if (tab->count() && !tab->styleSheet().isEmpty()
                && tab->styleSheet() != getStyleSheet(tab)) {
            tab->touch();
            changed = true;
        }
    }
    if (changed)
        d->refresh();
}

bool OverlayManager::getHideTab() const
{
    return OverlayStyleSheet::instance()->hideTab;
}

void OverlayManager::setFocusView()
{
    auto view = getMainWindow()->activeWindow();
    if (!view)
        view = Application::Instance->activeView();
    if (view)
        view->setFocus();
}

#include "moc_OverlayManager.cpp"
