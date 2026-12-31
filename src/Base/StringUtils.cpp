// SPDX-License-Identifier: LGPL-2.1-or-later

#include "StringUtils.h"

#include <algorithm>
#include <array>
#include <cerrno>
#include <charconv>
#include <cctype>
#include <clocale>
#include <cstdio>
#include <cstdlib>
#include <iomanip>
#include <limits>
#include <locale>
#include <sstream>
#include <stdexcept>
#if defined(__APPLE__)
# include <xlocale.h>
#elif !defined(_WIN32)
# include <locale.h>
#endif

std::string Base::StringUtils::trimmed(std::string_view value)
{
    const auto begin = std::find_if_not(value.begin(), value.end(), [](unsigned char ch) {
        return std::isspace(ch) != 0;
    });
    const auto end = std::find_if_not(value.rbegin(), value.rend(), [](unsigned char ch) {
                         return std::isspace(ch) != 0;
                     }).base();

    if (begin >= end) {
        return {};
    }
    return {begin, end};
}

std::string Base::StringUtils::lowercaseAscii(std::string_view value)
{
    std::string result(value);
    std::transform(result.begin(), result.end(), result.begin(), [](unsigned char ch) {
        if (ch >= 'A' && ch <= 'Z') {
            return static_cast<char>(ch - 'A' + 'a');
        }
        return static_cast<char>(ch);
    });
    return result;
}

bool Base::StringUtils::parseLong(std::string_view value, long& result)
{
    std::istringstream stream(trimmed(value));
    stream.imbue(std::locale::classic());
    stream >> result;
    return !stream.fail() && stream.eof();
}

bool Base::StringUtils::parseDouble(std::string_view value, double& result)
{
    std::istringstream stream(trimmed(value));
    stream.imbue(std::locale::classic());
    stream >> result;
    return !stream.fail() && stream.eof();
}

bool Base::StringUtils::parseBool(std::string_view value, bool& result)
{
    const auto lowered = lowercaseAscii(trimmed(value));
    if (lowered == "1" || lowered == "true" || lowered == "yes" || lowered == "on") {
        result = true;
        return true;
    }
    if (lowered == "0" || lowered == "false" || lowered == "no" || lowered == "off") {
        result = false;
        return true;
    }
    return false;
}

namespace
{
// Never destroyed: another thread may still read while the process exits
#ifdef _WIN32
_locale_t plainLocale()
{
    static const _locale_t plain = _create_locale(LC_ALL, "C");
    return plain;
}
#else
locale_t plainLocale()
{
    static const locale_t plain = newlocale(LC_ALL_MASK, "C", nullptr);
    return plain;
}
#endif

// What std::stod() makes of strtod()
template<class Number>
Number whole(const char* name,
             const std::string& text,
             std::size_t* length,
             Number (*convert)(const char*, char**))
{
    char* end = nullptr;
    const int before = errno;
    errno = 0;
    const Number number = convert(text.c_str(), &end);
    const bool outOfRange = errno == ERANGE;
    errno = before;
    if (end == text.c_str()) {
        throw std::invalid_argument(name);
    }
    if (outOfRange) {
        throw std::out_of_range(name);
    }
    if (length) {
        *length = static_cast<std::size_t>(end - text.c_str());
    }
    return number;
}
}  // namespace

double Base::StringUtils::toDouble(const char* text, char** end)
{
#ifdef _WIN32
    return _strtod_l(text, end, plainLocale());
#else
    return strtod_l(text, end, plainLocale());
#endif
}

float Base::StringUtils::toFloat(const char* text, char** end)
{
#ifdef _WIN32
    return _strtof_l(text, end, plainLocale());
#else
    return strtof_l(text, end, plainLocale());
#endif
}

double Base::StringUtils::stringToDouble(const std::string& text, std::size_t* length)
{
    return whole<double>("stringToDouble", text, length, &toDouble);
}

float Base::StringUtils::stringToFloat(const std::string& text, std::size_t* length)
{
    return whole<float>("stringToFloat", text, length, &toFloat);
}

std::string Base::StringUtils::printDouble(char kind, int digits, double value)
{
    // The largest number without an exponent has 309 digits before the point
    std::array<char, 400> buffer {};
    const char* format = kind == 'f' ? "%.*f" : kind == 'e' ? "%.*e" : "%.*g";
#ifdef _WIN32
    _snprintf_l(buffer.data(), buffer.size() - 1, format, plainLocale(), digits, value);
#else
    // That of this thread only
    const locale_t before = uselocale(plainLocale());
    std::snprintf(buffer.data(), buffer.size(), format, digits, value);
    uselocale(before);
#endif
    return buffer.data();
}

std::string Base::StringUtils::formatDouble(double value)
{
    std::array<char, 64> buffer;
    const auto [end, error] = std::to_chars(buffer.data(), buffer.data() + buffer.size(), value);
    if (error == std::errc {}) {
        return {buffer.data(), end};
    }

    std::ostringstream stream;
    stream.imbue(std::locale::classic());
    stream << std::setprecision(std::numeric_limits<double>::max_digits10) << value;
    return stream.str();
}
