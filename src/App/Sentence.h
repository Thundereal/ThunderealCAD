// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef APP_SENTENCE_H
#define APP_SENTENCE_H

#include <string>
#include <vector>

#include <QtGlobal>   // QT_TRANSLATE_NOOP

#include <FCGlobal.h>

namespace App
{

/** A message for the user, in their language: one whole sentence, or some.
 *
 * `text` is marked where it is written, with this context:
 *     sentence(QT_TRANSLATE_NOOP("App", "Not saved: '%1' is there already"), {name})
 * Its places %1 to %9 take `values`, all at once, so that a value that holds a
 * "%1" itself stays as it is. A message is never joined from halves: another
 * language orders them otherwise. Where a number decides the form, %n takes
 * `count` (QT_TRANSLATE_N_NOOP).
 */
AppExport std::string sentence(const char* text, const std::vector<std::string>& values = {},
                               int count = -1);

/// Base::whyNotWhole() for the user, in their language
AppExport std::string whyNotWhole(int error);

}  // namespace App

#endif  // APP_SENTENCE_H
