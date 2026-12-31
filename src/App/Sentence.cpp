// SPDX-License-Identifier: LGPL-2.1-or-later

#include "PreCompiled.h"

#include <system_error>

#include <QCoreApplication>

#include <Base/Writer.h>

#include "Sentence.h"

std::string App::whyNotWhole(int error)
{
    const std::string english = Base::whyNotWhole(error);
    // What the system says of the error is in its own language
    const std::string system = std::generic_category().message(error);
    if (english == "it could not be written whole (" + system + ")") {
        return sentence(QT_TRANSLATE_NOOP("App", "it could not be written whole (%1)"), {system});
    }
    return sentence(english.c_str());
}

std::string App::sentence(const char* text, const std::vector<std::string>& values, int count)
{
    const std::string said = QCoreApplication::translate("App", text, nullptr, count).toStdString();
    std::string filled;
    for (std::size_t i = 0; i < said.size(); ++i) {
        const std::size_t place = said[i] == '%' && i + 1 < said.size() && said[i + 1] >= '1'
                && said[i + 1] <= '9'
            ? static_cast<std::size_t>(said[i + 1] - '0')
            : 0;
        if (place && place <= values.size()) {
            filled += values[place - 1];
            ++i;
        }
        else {
            filled += said[i];
        }
    }
    return filled;
}
