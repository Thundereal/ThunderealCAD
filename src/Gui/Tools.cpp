// SPDX-License-Identifier: LGPL-2.1-or-later

#include "PreCompiled.h"

#ifndef _PreComp_
#include <QAbstractSpinBox>
#include <QAction>
#include <QApplication>
#include <QComboBox>
#include <QLineEdit>
#include <QPlainTextEdit>
#include <QPointer>
#include <QTextEdit>
#endif

#include <App/DocumentObject.h>

#include "Tools.h"

using namespace Gui;

QString Gui::errorText(const char* text, const char* context)
{
    if (!text || !text[0]) {
        return {};
    }
    const QString kept = QString::fromUtf8(text);
    const QString said = QCoreApplication::translate("Exception", text);
    if (said == kept && context) {
        return QCoreApplication::translate(context, text);
    }
    return said;
}

QString Gui::statusText(const App::DocumentObject& obj)
{
    return errorText(obj.getStatusString(), obj.getTypeId().getName());
}

namespace {
#ifdef FC_OS_MACOSX
bool entersText(const QWidget* widget)
{
    auto combo = qobject_cast<const QComboBox*>(widget);
    return qobject_cast<const QLineEdit*>(widget) || qobject_cast<const QAbstractSpinBox*>(widget)
        || qobject_cast<const QTextEdit*>(widget) || qobject_cast<const QPlainTextEdit*>(widget)
        || (combo && combo->isEditable());
}
#endif

class DeleteKeyFilter: public QObject
{
public:
    DeleteKeyFilter(QWidget* list, QAction* action)
        : QObject(list)
        , action(action)
    {
        list->installEventFilter(this);
    }

    bool eventFilter(QObject* watched, QEvent* event) override
    {
        if (event->type() == QEvent::ShortcutOverride || event->type() == QEvent::KeyPress) {
            auto key = static_cast<QKeyEvent*>(event);
            if (action && action->isEnabled() && QtTools::isDeleteKey(key)
                && (key->modifiers() & ~Qt::KeypadModifier) == Qt::NoModifier) {
                key->accept();
                if (event->type() == QEvent::KeyPress) {
                    action->trigger();
                }
                return true;
            }
        }
        return QObject::eventFilter(watched, event);
    }

private:
    QPointer<QAction> action;
};
}  // namespace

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

void QtTools::deleteKeyTriggers(QWidget* list, QAction* action)
{
    action->setShortcutContext(Qt::WidgetShortcut);
    new DeleteKeyFilter(list, action);  // the list's child
}
