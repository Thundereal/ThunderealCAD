// SPDX-License-Identifier: LGPL-2.1-or-later

#include "PreCompiled.h"

#include <Python.h>

#include <array>
#include <cstddef>
#include <string>
#include <utility>

#include "PyText.h"

namespace
{

/// Keeps a text for the caller to use, as long as a few dozen others have come
const char* kept(std::string text)
{
    constexpr std::size_t many = 64;
    thread_local std::array<std::string, many> texts;
    thread_local std::size_t next = 0;
    std::string& place = texts[next++ % many];
    place = std::move(text);
    return place.c_str();
}

/// `text` as bytes, with what Python calls `errors` for what does not go; false where
/// that does not either. No error is left
bool encoded(PyObject* text, const char* errors, std::string& bytes)
{
    PyObject* made = PyUnicode_AsEncodedString(text, "utf-8", errors);
    if (!made) {
        PyErr_Clear();
        return false;
    }
    bytes.assign(PyBytes_AS_STRING(made), static_cast<std::size_t>(PyBytes_GET_SIZE(made)));
    Py_DECREF(made);
    return true;
}

}  // namespace

const char* Base::pyUtf8(PyObject* text)
{
    if (!text || !PyUnicode_Check(text)) {
        return "";
    }
    if (const char* as = PyUnicode_AsUTF8(text)) {
        return as;
    }
    PyErr_Clear();
    std::string bytes;
    if (!encoded(text, "surrogatepass", bytes)) {
        return "";
    }
    // Half a pair is three bytes, of which the first two are none of a character
    std::string whole;
    for (std::size_t i = 0; i < bytes.size(); ++i) {
        if (bytes[i] == '\xED' && i + 2 < bytes.size()
            && static_cast<unsigned char>(bytes[i + 1]) >= 0xA0) {
            whole += "\xEF\xBF\xBD";
            i += 2;
        }
        else {
            whole += bytes[i];
        }
    }
    return kept(std::move(whole));
}

const char* Base::pyFileName(PyObject* name)
{
#ifndef FC_OS_WIN32
    if (name && PyUnicode_Check(name)) {
        if (const char* as = PyUnicode_AsUTF8(name)) {
            return as;
        }
        PyErr_Clear();
        std::string bytes;
        if (encoded(name, "surrogateescape", bytes)) {
            return kept(std::move(bytes));
        }
    }
#endif
    return pyUtf8(name);
}
