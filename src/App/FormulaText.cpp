// SPDX-License-Identifier: LGPL-2.1-or-later
/****************************************************************************
 *                                                                          *
 *   Copyright (c) 2027 Zheng Lei (realthunder) <realthunder.dev@gmail.com> *
 *                                                                          *
 *   This file is part of FreeCAD.                                          *
 *                                                                          *
 *   FreeCAD is free software: you can redistribute it and/or modify it     *
 *   under the terms of the GNU Lesser General Public License as            *
 *   published by the Free Software Foundation, either version 2.1 of the   *
 *   License, or (at your option) any later version.                        *
 *                                                                          *
 *   FreeCAD is distributed in the hope that it will be useful, but         *
 *   WITHOUT ANY WARRANTY; without even the implied warranty of             *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU      *
 *   Lesser General Public License for more details.                        *
 *                                                                          *
 *   You should have received a copy of the GNU Lesser General Public       *
 *   License along with FreeCAD. If not, see                                *
 *   <https://www.gnu.org/licenses/>.                                       *
 *                                                                          *
 ***************************************************************************/

#include "PreCompiled.h"

#include <algorithm>
#include <array>
#include <string_view>

#include "FormulaText.h"

using namespace App;

namespace
{

bool isDigit(char c)
{
    return c >= '0' && c <= '9';
}

/// Of a name, a unit or a cell: letters of other scripts are bytes above 127
bool isNameChar(char c)
{
    return isDigit(c) || (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '_' || c == '$'
        || static_cast<unsigned char>(c) > 127;
}

bool startsWith(std::string_view text, std::size_t at, std::string_view what)
{
    return text.substr(at, what.size()) == what;
}

/// A formula in its pieces, each of one kind
class Scanner
{
public:
    enum Kind
    {
        End,
        Number,     ///< digits, with a decimal sign or not
        Comma,      ///< one that is no decimal sign
        Semicolon,
        Other       ///< copied as it is: names, texts, comments, operators
    };

    Scanner(std::string_view text, char decimal, bool stored)
        : text(text)
        , decimal(decimal)
        , stored(stored)
    {}

    Kind next()
    {
        start = end;
        if (start >= text.size()) {
            return End;
        }
        const char c = text[start];
        if (isDigit(c) || (signAt(start) && !operand && isDigitAt(start + 1))) {
            return number();
        }
        end = start + 1;
        switch (c) {
            case ' ':
            case '\t':
            case '\n':
            case '\r':
                return Other;
            case ',':
                operand = false;
                return Comma;
            case ';':
                operand = false;
                return Semicolon;
            case '(':
            case '[':
            case '{':
                ++depth;
                operand = false;
                return Other;
            case ')':
            case ']':
            case '}':
                --depth;
                operand = true;
                return Other;
            case '#':
                // a program is no formula: always with a point
                if (startsWith(text, start, "#@pybegin")) {
                    constexpr std::string_view close = "#@pyend";
                    end = text.find(close, start);
                    end = end == std::string_view::npos ? text.size() : end + close.size();
                    operand = true;
                    return Other;
                }
                // a comment; else it is between a document and its object
                if (end >= text.size() || text[end] == ' ' || text[end] == '\t'
                    || text[end] == '\n') {
                    end = std::min(text.find('\n', start), text.size());
                }
                else {
                    operand = false;
                }
                return Other;
            default:
                break;
        }
        if (startsWith(text, start, "<<")) {
            return quoted(">>", 2);
        }
        if (startsWith(text, start, "'''") || startsWith(text, start, "\"\"\"")) {
            return quoted(text.substr(start, 3), 3);
        }
        if (c == '\'' || c == '"') {
            operand = true;  // feet and inches
            return Other;
        }
        if (startsWith(text, start, "\xe2\x88\x92")) {
            end = start + 3;  // a typographic minus
            operand = false;
            return Other;
        }
        if (isNameChar(c)) {
            return name();
        }
        if (c == '.' && operand) {
            // a property of something: what follows is its name, digits or not
            while (end < text.size() && isNameChar(text[end])) {
                ++end;
            }
            return Other;
        }
        operand = false;
        return Other;
    }

    std::string_view piece() const
    {
        return text.substr(start, end - start);
    }

    bool isDigitAt(std::size_t at) const
    {
        return at < text.size() && isDigit(text[at]);
    }

    std::string_view text;
    std::size_t start = 0;
    std::size_t end = 0;
    int depth = 0;
    /// Where the decimal sign of the number found stands, npos if it has none
    std::size_t sign = std::string::npos;

private:
    /// Whether a decimal sign may stand here
    bool signAt(std::size_t at) const
    {
        if (at >= text.size()) {
            return false;
        }
        if (text[at] == '.') {
            return true;
        }
        // in brackets a comma is between values, unless it is the sign set; outside
        // of them 1,5 is a number, and the wrong one where the point is set
        return text[at] == ',' && !stored && (decimal == ',' || depth <= 0);
    }

    Kind number()
    {
        sign = std::string::npos;
        while (isDigitAt(end)) {
            ++end;
        }
        // 1. is a number, 1, is one and a separator
        if (signAt(end) && (text[end] == '.' || isDigitAt(end + 1))) {
            sign = end++;
            while (isDigitAt(end)) {
                ++end;
            }
        }
        if (end < text.size() && (text[end] == 'e' || text[end] == 'E')) {
            std::size_t at = end + 1;
            if (at < text.size() && (text[at] == '+' || text[at] == '-')) {
                ++at;
            }
            if (isDigitAt(at)) {
                end = at;
                while (isDigitAt(end)) {
                    ++end;
                }
            }
        }
        operand = true;
        return Number;
    }

    Kind name()
    {
        while (end < text.size() && isNameChar(text[end])) {
            // the minus above may follow a name
            if (startsWith(text, end, "\xe2\x88\x92")) {
                break;
            }
            ++end;
        }
        // words a value follows
        constexpr std::array<std::string_view, 12> words {"and", "or", "not", "in", "is", "if",
                                                          "else", "elif", "return", "while",
                                                          "lambda", "for"};
        operand = true;
        for (std::string_view word : words) {
            if (piece() == word) {
                operand = false;
            }
        }
        return Other;
    }

    Kind quoted(std::string_view close, std::size_t length)
    {
        end = start + length;
        while (end < text.size() && !startsWith(text, end, close)) {
            end += text[end] == '\\' ? 2 : 1;
        }
        end = std::min(end + length, text.size());
        operand = true;
        return Other;
    }

    char decimal;
    bool stored;
    /// Whether what came last is a value, behind which no number can begin
    bool operand = false;
};

/// The place \a position in the piece just copied to the end of \a out
void follow(const Scanner& scan, std::size_t before, std::size_t after, std::size_t* position,
            std::size_t& moved)
{
    if (position && *position >= scan.start && *position < scan.end) {
        moved = std::min(before + (*position - scan.start), after);
    }
}

} // namespace

FormulaText FormulaText::fromTyped(const std::string& typed, char decimal, std::size_t* position)
{
    FormulaText result;
    std::string& out = result.stored;
    Scanner scan(typed, decimal, false);
    std::size_t moved = std::string::npos;
    const auto refuse = [&](Refusal why, std::string_view example) {
        if (result.refusal == None) {
            result.refusal = why;
            result.example = example;
            result.at = scan.start;
        }
    };
    bool decimals = false;  // the piece before is a number with a decimal comma
    while (true) {
        const auto kind = scan.next();
        if (kind == Scanner::End) {
            break;
        }
        const std::size_t before = out.size();
        std::string piece(scan.piece());
        bool withDecimals = false;
        if (kind == Scanner::Number && scan.sign != std::string::npos) {
            const std::size_t at = scan.sign - scan.start;
            if (piece[at] != decimal) {
                std::string example = piece;
                example[at] = decimal;
                refuse(Sign, example);
            }
            withDecimals = decimal == ',';
            piece[at] = '.';
        }
        else if (kind == Scanner::Comma) {
            const bool digit = scan.isDigitAt(scan.end);
            if (decimal == ',' && decimals && digit) {
                refuse(Separator,
                       typed.substr(0, scan.start) + "; " + typed.substr(scan.end));
            }
            if (digit) {
                piece = ", ";  // the parser reads ,5 as a number
            }
        }
        else if (kind == Scanner::Semicolon && scan.depth > 0) {
            piece = scan.isDigitAt(scan.end) ? ", " : ",";
        }
        decimals = withDecimals;
        out += piece;
        follow(scan, before, out.size(), position, moved);
    }
    if (position) {
        *position = moved == std::string::npos ? out.size() : moved;
    }
    return result;
}

std::string FormulaText::toShown(const std::string& stored, char decimal, std::size_t* position)
{
    if (decimal != ',') {
        return stored;
    }
    std::string out;
    Scanner scan(stored, decimal, true);
    std::size_t moved = std::string::npos;
    while (true) {
        const auto kind = scan.next();
        if (kind == Scanner::End) {
            break;
        }
        const std::size_t before = out.size();
        std::string piece(scan.piece());
        if (kind == Scanner::Number && scan.sign != std::string::npos) {
            const std::size_t at = scan.sign - scan.start;
            // 1. has nothing behind its sign, and 1, would be a separator
            piece[at] = ',';
            if (at + 1 == piece.size() || !isDigit(piece[at + 1])) {
                piece.insert(at + 1, "0");
            }
        }
        else if (kind == Scanner::Comma && scan.depth > 0) {
            piece = ";";
        }
        out += piece;
        follow(scan, before, out.size(), position, moved);
    }
    if (position) {
        *position = moved == std::string::npos ? out.size() : moved;
    }
    return out;
}
