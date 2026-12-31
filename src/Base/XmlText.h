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

/// `text` with that done for all of it, for who keeps it in an XML of its own
BaseExport std::string fittingXml(const std::string& text);

/// Whether the beginning of an XML says that it is UTF-8, or says nothing else
BaseExport bool saysUtf8(const char* text, std::size_t size);

/** Makes a block of an XML one that a parser reads, in place: another program did not
 * look, and the parser refuses all of the text for one character. A control character
 * becomes a blank, U+FFFE and U+FFFF the mark for such, a byte that is no UTF-8 a
 * question mark. `size`: of the block; then without the beginning of a character at
 * its end, which is for the next one, unless this is the `last`. Whether it replaced any.
 */
BaseExport bool makeReadable(char* text, std::size_t& size, bool last);

/// How many inPlaceOf() has replaced on this thread
BaseExport std::size_t replacedInXml();

}  // namespace Base
