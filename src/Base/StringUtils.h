// SPDX-License-Identifier: LGPL-2.1-or-later

#pragma once

#include <cstddef>
#include <string>
#include <string_view>

#include <FCGlobal.h>

namespace Base::StringUtils
{

/**
 * @brief Return a copy of value without leading or trailing C-locale whitespace.
 */
BaseExport std::string trimmed(std::string_view value);

/**
 * @brief Return a copy of value with ASCII uppercase letters converted to lowercase.
 *
 * Non-ASCII bytes are preserved unchanged.
 */
BaseExport std::string lowercaseAscii(std::string_view value);

/**
 * @brief Parse a whole string as a long integer using locale-independent C/POSIX rules.
 *
 * Leading and trailing whitespace is ignored. The parse fails if any non-whitespace text remains.
 */
BaseExport bool parseLong(std::string_view value, long& result);

/**
 * @brief Parse a whole string as a double using locale-independent C/POSIX rules.
 *
 * Uses "." as the decimal separator regardless of the user's system locale.
 * Leading and trailing whitespace is ignored. The parse fails if any non-whitespace text remains.
 */
BaseExport bool parseDouble(std::string_view value, double& result);

/**
 * @brief Parse a boolean value, ignoring leading/trailing whitespace and ASCII case.
 *
 * Accepted true values are "1", "true", "yes", and "on". Accepted false values are
 * "0", "false", "no", and "off".
 */
BaseExport bool parseBool(std::string_view value, bool& result);

/**
 * @brief Format a double using locale-independent C/POSIX rules.
 *
 * The returned string uses "." as the decimal separator, is the shortest representation that
 * can be passed to parseDouble() to recover the original finite value exactly.
 */
BaseExport std::string formatDouble(double value);

/**
 * @brief std::strtod(), but with "." as the decimal separator whatever locale the process has.
 *
 * strtod, atof, stod and printf ask the locale of the process for the separator, and a script or
 * a library can set one where it is a comma: "1.5" out of a file is 1 then. So whatever was
 * written by a program is to be read with this one. It reads what std::strtod() does under the
 * "C" locale: the same words, to the same end, with the same errno.
 */
BaseExport double toDouble(const char* text, char** end = nullptr);

/// std::strtof(), as toDouble() is std::strtod()
BaseExport float toFloat(const char* text, char** end = nullptr);

/// std::stod(), with its exceptions, as toDouble() is std::strtod()
BaseExport double stringToDouble(const std::string& text, std::size_t* length = nullptr);

/// std::stof(), with its exceptions, as toDouble() is std::strtod()
BaseExport float stringToFloat(const std::string& text, std::size_t* length = nullptr);

/**
 * @brief The text of printf("%.<digits><kind>"), but with "." as the decimal separator whatever
 * locale the process has.
 *
 * @param kind 'f', 'e' or 'g'
 * @param digits at most 17
 */
BaseExport std::string printDouble(char kind, int digits, double value);

}  // namespace Base::StringUtils
