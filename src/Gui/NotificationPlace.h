// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef GUI_NOTIFICATIONPLACE_H
#define GUI_NOTIFICATIONPLACE_H

#include <QPoint>
#include <QRect>
#include <QSize>
#include <QVector>

namespace Gui
{

/// A screen as a notice is placed on it
struct NotificationScreen
{
    QRect whole;
    /// Without the system's bars
    QRect free;
};

/** Which of \a screens a notice asked for at \a pos goes to: the one \a pos is
 * on; where it is on none, the one with the most of \a window; where that is on
 * none either, the first, which is the primary one. -1 with no screens.
 */
inline int notificationScreen(const QPoint& pos,
                              const QRect& window,
                              const QVector<NotificationScreen>& screens)
{
    for (int i = 0; i < screens.size(); ++i) {
        if (screens[i].whole.contains(pos)) {
            return i;
        }
    }
    int best = screens.isEmpty() ? -1 : 0;
    qint64 most = 0;
    for (int i = 0; i < screens.size(); ++i) {
        const QRect part = screens[i].whole & window;
        const qint64 area = part.isEmpty() ? 0 : qint64(part.width()) * part.height();
        if (area > most) {
            most = area;
            best = i;
        }
    }
    return best;
}

/** Where the upper left corner of a notice of \a size goes that is asked for at
 * \a pos, the bell's place (register 1313).
 *
 * It keeps to \a window -- a null one: to nothing but the screen -- as far as that
 * is in the free area of the one screen the notice goes to, so that it never lies
 * half on each of two. Where less of the window is there than the notice takes, it
 * keeps to the screen's free area alone.
 *
 * Header only, on QtCore alone, so that a test needs neither Gui nor two screens
 * (tests/src/Gui/NotificationPlace.cpp).
 */
inline QPoint notificationPlace(const QPoint& pos,
                                const QSize& size,
                                const QRect& window,
                                const QVector<NotificationScreen>& screens)
{
    const int cursorSize = 16;
    // an arrow's shape: beside the cursor where it is much larger than the notice
    QPoint p = pos
        + (cursorSize > 2 * size.height() ? QPoint(cursorSize / 2, 0) : QPoint(2, cursorSize));

    const int screen = notificationScreen(pos, window, screens);
    if (screen < 0) {
        return p;
    }
    QRect limit = screens[screen].free;
    if (!window.isNull()) {
        const QRect part = limit & window;
        if (part.width() >= size.width() && part.height() >= size.height()) {
            limit = part;
        }
    }

    const int paddingX = 4;
    const int paddingY = 24;
    const int right = limit.x() + limit.width();
    const int bottom = limit.y() + limit.height();
    if (p.x() + size.width() > right) {
        p.rx() -= paddingX + size.width();
    }
    if (p.y() + paddingY + size.height() > bottom) {
        p.ry() -= paddingY + size.height();
    }
    // The far edges first: of a notice larger than the screen its beginning shows
    p.setX(qMax(limit.x(), qMin(p.x(), right - size.width())));
    p.setY(qMax(limit.y(), qMin(p.y(), bottom - size.height())));
    return p;
}

}  // namespace Gui

#endif  // GUI_NOTIFICATIONPLACE_H
