// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef BASE_UTF8FILENAMES_H
#define BASE_UTF8FILENAMES_H

#ifdef _WIN32
# include <clocale>
# include <locale.h>
# include <string>
#endif

namespace Base
{

/** While it lives, this thread's fopen() and std::ofstream take a narrow file
 * name as UTF-8.
 *
 * On Windows they take it in the code page of the C locale, and a library that
 * opens a file by the UTF-8 name we give it finds none, or makes another one,
 * where the name has a letter outside of ASCII. Put this around the call of
 * such a library, where it cannot be given a wide name or a stream.
 *
 * Only LC_CTYPE, and only of the thread that makes it: the others open their
 * files as before. It is for one scope of one thread. Where the system knows
 * no such locale (before Windows 10 1803) nothing is changed. Elsewhere than
 * on Windows it does nothing.
 */
class Utf8FileNames
{
public:
#ifdef _WIN32
    Utf8FileNames()
        : mode(_configthreadlocale(_ENABLE_PER_THREAD_LOCALE))
    {
        if (mode == -1) {
            return;
        }
        // copied: the next call may write over it
        if (const char* now = std::setlocale(LC_CTYPE, nullptr)) {
            before = now;
        }
        if (before.empty() || !std::setlocale(LC_CTYPE, ".UTF8")) {
            before.clear();
        }
    }

    ~Utf8FileNames()
    {
        if (!before.empty()) {
            std::setlocale(LC_CTYPE, before.c_str());
        }
        if (mode != -1) {
            _configthreadlocale(mode);
        }
    }
#else
    Utf8FileNames()
    {}

    ~Utf8FileNames()
    {}
#endif

    Utf8FileNames(const Utf8FileNames&) = delete;
    Utf8FileNames(Utf8FileNames&&) = delete;
    Utf8FileNames& operator=(const Utf8FileNames&) = delete;
    Utf8FileNames& operator=(Utf8FileNames&&) = delete;

#ifdef _WIN32
private:
    int mode;
    std::string before;
#endif
};

}  // namespace Base

#endif  // BASE_UTF8FILENAMES_H
