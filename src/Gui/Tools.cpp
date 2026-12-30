// SPDX-License-Identifier: LGPL-2.1-or-later

#include "PreCompiled.h"

#ifndef _PreComp_
#include <QAbstractSpinBox>
#include <QApplication>
#include <QComboBox>
#include <QLineEdit>
#include <QPlainTextEdit>
#include <QTextEdit>
#endif

#include "Tools.h"

using namespace Gui;

#ifdef FC_OS_MACOSX
namespace {
bool entersText(const QWidget* widget)
{
    auto combo = qobject_cast<const QComboBox*>(widget);
    return qobject_cast<const QLineEdit*>(widget) || qobject_cast<const QAbstractSpinBox*>(widget)
        || qobject_cast<const QTextEdit*>(widget) || qobject_cast<const QPlainTextEdit*>(widget)
        || (combo && combo->isEditable());
}
}  // namespace
#endif

bool QtTools::isDeleteKey(const QKeyEvent* ke)
{
    if (ke->key() == Qt::Key_Delete) {
        return true;
    }
#ifdef FC_OS_MACOSX
    return ke->key() == Qt::Key_Backspace && ke->modifiers() == Qt::NoModifier
        && !entersText(QApplication::focusWidget());
#else
    return false;
#endif
}
