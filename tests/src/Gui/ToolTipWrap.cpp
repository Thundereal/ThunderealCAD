// SPDX-License-Identifier: LGPL-2.1-or-later

/// Every plain-text tooltip is wrapped at show time, whatever shows it
/// (Gui::installToolTipWrapping(), register 471): a tip asked for directly,
/// an item view's ToolTipRole, a tool bar action. Rich text and text that
/// fits are left as Qt lays them out; the label keeps the text it was given,
/// so a tip shown again with the same text stays where it is. Under the
/// offscreen platform.

#include <FCConfig.h>

#include <gtest/gtest.h>

#include <QAction>
#include <QApplication>
#include <QCursor>
#include <QFontDatabase>
#include <QHelpEvent>
#include <QLabel>
#include <QScreen>
#include <QStandardItemModel>
#include <QTest>
#include <QToolBar>
#include <QToolButton>
#include <QToolTip>
#include <QTreeView>
#include <QWidget>

#include <Gui/Widgets.h>

namespace
{

QApplication* app = nullptr;
// The family of the font every row measures with (SetUpTestSuite)
QString testFont;

// Some 200 characters, wider than the offscreen screen: Qt wraps it itself
const QString longText =
    QStringLiteral("Store one copy of parts that are the same shape in different places, with "
                   "each copy's relative placement recorded. A copy is shared only after it has "
                   "been checked to match exactly, so a mirrored part is saved in full.");

// Wider than the line limit, narrower than the offscreen screen: Qt shows
// it as one line, unwrapped (midTextIsOneLineForQt() checks)
const QString midText =
    QStringLiteral("Saves one copy of a part that appears several times, with each copy's "
                   "relative placement. Smaller files.");

QLabel* shownTip()
{
    for (QWidget* w : QApplication::topLevelWidgets()) {
        if (w->inherits("QTipLabel") && w->isVisible()) {
            return static_cast<QLabel*>(w);
        }
    }
    return nullptr;
}

// wrapToolTip()'s width: 70 'x' of the tooltip font
int lineLimit()
{
    return 70 * QFontMetrics(QToolTip::font()).horizontalAdvance(QLatin1Char('x'));
}

class ToolTipWrap: public ::testing::Test
{
protected:
    static void SetUpTestSuite()
    {
        qputenv("QT_QPA_PLATFORM", "offscreen");
        static int qargc = 1;
        static char name[] = "ToolTipWrap_tests_run";
        static char* qargv[] = {name, nullptr};
        app = new QApplication(qargc, qargv);
        // One font, at one pixel size, wherever this runs: the rows measure
        // the texts below against the 800 wide offscreen screen, and what the
        // platform offers differs. The test font used to stand in only where
        // the platform found none -- on Windows it finds none -- and at its
        // default 12 pt (16 px) it measured midText 738 wide there, past
        // the 700 midTextIsOneLineForQt() allows. Wider than the room right
        // of the cursor, Qt put the tip left of it, against the screen's
        // edge, and the rows that read where Qt put a tip failed with it.
        // At 12 px midText measures 577 against a line limit of 420 (Windows,
        // offscreen): wider than the limit, and it fits right of the cursor.
        const int id = QFontDatabase::addApplicationFont(QStringLiteral(FC_TEST_FONT));
        const QStringList families = QFontDatabase::applicationFontFamilies(id);
        if (!families.isEmpty()) {
            QFont font(families.front());
            font.setPixelSize(12);
            QApplication::setFont(font);
            QToolTip::setFont(font);
            testFont = font.family();
        }
        Gui::installToolTipWrapping();
    }

    void SetUp() override
    {
        ASSERT_FALSE(testFont.isEmpty()) << "the test font did not load: " << FC_TEST_FONT;
        ASSERT_GT(lineLimit(), 0) << "no font to measure with";
        host = std::make_unique<QWidget>();
        host->setGeometry(100, 100, 400, 300);
        host->show();
        ASSERT_TRUE(QTest::qWaitForWindowExposed(host.get()));
    }

    void TearDown() override
    {
        QToolTip::hideText();
        (void)QTest::qWaitFor(
            [] {
                return !shownTip();
            },
            3000);
        host.reset();
    }

    QRect screenArea() const
    {
        return host->screen()->geometry();
    }

    // A tip at a point of the host, the cursor there as a mouse puts it
    void showAt(const QPoint& local, const QString& text, const QRect& rect = QRect())
    {
        const QPoint global = host->mapToGlobal(local);
        QCursor::setPos(global);
        QToolTip::showText(global, text, host.get(), rect);
    }

    std::unique_ptr<QWidget> host;
};

TEST_F(ToolTipWrap, midTextIsOneLineForQt)
{
    // Else the rows below would pass without the wrapping
    const QFontMetrics fm(QToolTip::font());
    EXPECT_GT(fm.horizontalAdvance(midText), lineLimit() + 60);
    EXPECT_LT(fm.horizontalAdvance(midText), screenArea().width() - 100);
}

TEST_F(ToolTipWrap, aTipWiderThanTheScreenIsWrappedAtTheLimitToo)
{
    // Qt wraps it to a width of its own; the limit is kept
    showAt(QPoint(50, 50), longText);
    QLabel* tip = shownTip();
    ASSERT_NE(tip, nullptr);
    EXPECT_EQ(tip->text(), longText);
    EXPECT_TRUE(tip->wordWrap());
    EXPECT_LE(tip->width(), lineLimit() + 40);
    EXPECT_GE(tip->width(), lineLimit() * 3 / 4);
    EXPECT_GE(tip->height(), tip->heightForWidth(tip->width()));
}

TEST_F(ToolTipWrap, aLongPlainTipIsWrappedWithinTheWidth)
{
    // Where Qt puts a tip at this cursor, read off a short one that nothing
    // wraps: QTipLabel::placeTip() moves its frame to cursor + 2. The
    // wrapped tip is to stay there. The offscreen platforms give a tip a
    // 2 px frame, and the Windows one makes it known only after the tip is
    // shown: there a wrapped tip whose geometry was set at show time landed
    // 2 px up and left of where Qt put it, on Linux it did not.
    const QPoint cursor = host->mapToGlobal(QPoint(50, 50));
    showAt(QPoint(50, 50), QStringLiteral("Short"));
    QLabel* plain = shownTip();
    ASSERT_NE(plain, nullptr);
    const QPoint qtPlaced = plain->pos();
    QToolTip::hideText();
    ASSERT_TRUE(QTest::qWaitFor(
        [] {
            return !shownTip();
        },
        3000));

    showAt(QPoint(50, 50), midText);
    QLabel* tip = shownTip();
    ASSERT_NE(tip, nullptr);
    // Where Qt put it: right of the cursor and below it
    EXPECT_EQ(tip->pos(), qtPlaced);
    EXPECT_GE(tip->x(), cursor.x());
    EXPECT_GT(tip->y(), cursor.y());
    EXPECT_TRUE(tip->wordWrap());
    EXPECT_LE(tip->width(), lineLimit() + 40);
    EXPECT_GE(tip->width(), lineLimit() * 3 / 4);
    // The text as given; two lines at least
    EXPECT_EQ(tip->text(), midText);
    EXPECT_GE(tip->height(), 2 * tip->fontMetrics().lineSpacing());
    // Every line shown: the label is as tall as its text needs at its width
    EXPECT_GE(tip->height(), tip->heightForWidth(tip->width()));
}

TEST_F(ToolTipWrap, aTipThatFitsIsLeftAlone)
{
    const QString lines = Gui::wrapToolTip(midText, true);
    ASSERT_TRUE(lines.contains(QLatin1Char('\n')));
    showAt(QPoint(50, 50), lines);
    QLabel* tip = shownTip();
    ASSERT_NE(tip, nullptr);
    EXPECT_FALSE(tip->wordWrap());
    EXPECT_EQ(tip->text(), lines);
}

TEST_F(ToolTipWrap, richTextIsLeftAsQtLaysItOut)
{
    const QString rich = QStringLiteral("<b>Repeated parts</b> ") + midText + midText;
    showAt(QPoint(50, 50), rich);
    QLabel* tip = shownTip();
    ASSERT_NE(tip, nullptr);
    EXPECT_EQ(tip->text(), rich);
    // QTipLabel::updateSize(): its size hint, one pixel wider
    const QSize hint = tip->sizeHint();
    EXPECT_EQ(tip->width(), hint.width() + 1);
}

TEST_F(ToolTipWrap, aReusedTipIsWrappedAndPlacedByQt)
{
    showAt(QPoint(50, 50), QStringLiteral("short"));
    ASSERT_NE(shownTip(), nullptr);
    showAt(QPoint(60, 60), midText);
    QLabel* tip = shownTip();
    ASSERT_NE(tip, nullptr);
    EXPECT_EQ(tip->text(), midText);
    EXPECT_TRUE(tip->wordWrap());
    EXPECT_LE(tip->width(), lineLimit() + 40);
    EXPECT_GE(tip->height(), tip->heightForWidth(tip->width()));
}

TEST_F(ToolTipWrap, theSameTipShownAgainStaysWhereItIs)
{
    // An item view shows its tip again at every move within the item
    const QRect item(40, 40, 200, 20);
    showAt(QPoint(50, 50), midText, item);
    QLabel* tip = shownTip();
    ASSERT_NE(tip, nullptr);
    const QRect first = tip->geometry();
    for (int x = 52; x < 100; x += 4) {
        showAt(QPoint(x, 51), midText, item);
        QCoreApplication::processEvents();
    }
    ASSERT_EQ(shownTip(), tip);
    EXPECT_EQ(tip->geometry(), first);
}

TEST_F(ToolTipWrap, aTipAtTheBottomOfTheScreenStaysOnIt)
{
    const QRect area = screenArea();
    const QPoint low(area.left() + 300, area.bottom() - 30);
    QCursor::setPos(low);
    QToolTip::showText(low, midText, host.get());
    QLabel* tip = shownTip();
    ASSERT_NE(tip, nullptr);
    EXPECT_TRUE(tip->wordWrap());
    EXPECT_TRUE(area.contains(tip->geometry()))
        << "tip at " << tip->geometry().x() << "," << tip->geometry().y() << " " << tip->width()
        << "x" << tip->height();
}

TEST_F(ToolTipWrap, anItemViewsTipIsWrapped)
{
    QStandardItemModel model;
    auto* item = new QStandardItem(QStringLiteral("Repeated parts"));
    item->setToolTip(midText);
    model.appendRow(item);
    QTreeView view(host.get());
    view.setModel(&model);
    view.setGeometry(0, 0, 400, 300);
    view.show();
    const QRect rect = view.visualRect(model.index(0, 0));
    const QPoint at = rect.center();
    QHelpEvent help(QEvent::ToolTip, at, view.viewport()->mapToGlobal(at));
    QCoreApplication::sendEvent(view.viewport(), &help);
    QLabel* tip = shownTip();
    ASSERT_NE(tip, nullptr);
    EXPECT_EQ(tip->text(), midText);
    EXPECT_TRUE(tip->wordWrap());
    EXPECT_LE(tip->width(), lineLimit() + 40);
    EXPECT_GE(tip->height(), tip->heightForWidth(tip->width()));
}

TEST_F(ToolTipWrap, aToolBarActionsTipIsWrapped)
{
    QToolBar bar(host.get());
    QAction* action = bar.addAction(QStringLiteral("Save"));
    action->setToolTip(midText);
    bar.setGeometry(0, 0, 400, 40);
    bar.show();
    auto* button = qobject_cast<QToolButton*>(bar.widgetForAction(action));
    ASSERT_NE(button, nullptr);
    const QPoint at = button->rect().center();
    QHelpEvent help(QEvent::ToolTip, at, button->mapToGlobal(at));
    QCoreApplication::sendEvent(button, &help);
    QLabel* tip = shownTip();
    ASSERT_NE(tip, nullptr);
    EXPECT_EQ(tip->text(), midText);
    EXPECT_TRUE(tip->wordWrap());
    EXPECT_LE(tip->width(), lineLimit() + 40);
    EXPECT_GE(tip->height(), tip->heightForWidth(tip->width()));
}

}  // namespace
