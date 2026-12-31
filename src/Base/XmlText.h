// SPDX-License-Identifier: LGPL-2.1-or-later

#pragma once

#include <cstddef>
#include <string>

#include <FCGlobal.h>

/** What of a text an XML has room for (register 1608).
 *
 * XML 1.0 knows no control characters but the tab and the line's ends, not even
 * escaped, nor U+FFFE and U+FFFF, and its text is UTF-8. One of them in a label,
 * pasted out of another program, makes the whole document one that no parser reads.
 */
namespace Base
{

/// How long the UTF-8 character at `at` is, 0 where there is none. `cut`: the text
/// ends in the middle of one that may be
BaseExport std::size_t utf8Character(const char* at, const char* end, bool* cut = nullptr);

/// Whether an XML has room for a character, `length` bytes at `at`
BaseExport bool fitsXml(const char* at, std::size_t length);

/** What stands for the character or the byte at `at`, which it has no room for: a
 * line's end for a vertical tab and a form feed, which some programs have for one,
 * else U+FFFD. Counted (replacedInXml()).
 */
BaseExport const char* inPlaceOf(const char* at);

/// How many inPlaceOf() has replaced on this thread
BaseExport std::size_t replacedInXml();

}  // namespace Base
