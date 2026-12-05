// SPDX-License-Identifier: LGPL-2.1-or-later
/****************************************************************************
 *                                                                          *
 *   Copyright (c) 2026 Zheng Lei <realthunder.dev@gmail.com>               *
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
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU       *
 *   Lesser General Public License for more details.                        *
 *                                                                          *
 *   You should have received a copy of the GNU Lesser General Public       *
 *   License along with FreeCAD. If not, see                                *
 *   <https://www.gnu.org/licenses/>.                                       *
 *                                                                          *
 ***************************************************************************/

/*
 * The generated MaterialX stage as Direct3D's compiler takes it
 * (docs/CyclesIntegration.md sec 6.10).
 *
 * The generator writes GLSL -- MaterialX's ESSL flavour and its genglsl
 * node library -- and bgfx's shaderc hands that text, through a page of
 * #defines, to every backend. For GLSL and ESSL that is the language it
 * is written in. SPIR-V, Metal and WGSL bgfx compiles from its HLSL
 * dialect, through glslang's HLSL front end, which is lenient: it
 * compiled the GLSL text before any of this, all but one thing --
 * atan(y, x), which it has no overload of. Those get the text as
 * generated with atan2 spelled for it -- which bgfx_shader.sh defines
 * back to atan for GLSL and ESSL, so they compile what they did before.
 *
 * Direct3D's compiler (HLSL, and PSSL) is strict, and five things GLSL
 * says compile there either not at all or to something else:
 *
 *  - a file-scope `const`. GLSL's is a constant; in HLSL every global
 *    is extern -- a uniform -- unless it is static, const or not. The
 *    generator writes each value the document states that way
 *    (`const float node1_base = 1.0;`), so on HLSL each read 0 from a
 *    constant buffer nothing writes, and every surface drew black. It
 *    becomes `static const`, which is what bgfx's own CONST() is there.
 *
 *  - a product with a matrix operand. GLSL's `*` between a matrix and a
 *    vector or matrix is the linear-algebra product; HLSL's is
 *    component-wise, and refuses a vector and a matrix outright. Every
 *    matrix in the generated text is BUILT there, from its components
 *    (a stated constant, a library local, mat3(X, Y, N)): no matrix is
 *    uploaded, the declared inputs arrive as vec4 lanes. A constructor
 *    fills COLUMNS in GLSL and ROWS in HLSL, so each such matrix is,
 *    on HLSL, the transpose of the one GLSL means -- consistently, so
 *    indexing (m[i] is the i-th constructor argument in both), element
 *    access, transpose() and determinant() all agree, and only the
 *    product differs. With every operand transposed, GLSL's A * B is
 *    HLSL's mul(B, A): v * M -> mul(M, v), M * v -> mul(v, M),
 *    M1 * M2 -> mul(M2, M1). That covers the library's mx_matrix_mul in
 *    its three forms and the raw `m * p` in mx_flake alike.
 *  - a vector constructor with one argument. GLSL's vec3(x) splats a
 *    scalar, copies a vec3 and truncates a vec4; HLSL takes as many
 *    components as the vector has and nothing else. The call goes to an
 *    overload set (fcVec3 and kin, below) that does what GLSL does for
 *    each argument type, so no type has to be known here.
 *  - atan(y, x), which HLSL spells atan2 -- as the text calls it, through
 *    MaterialX's own `#define mx_atan atan`, too.
 *  - a name the text declares that is an HLSL intrinsic bgfx's macros
 *    call: mx_hextile's `vec2 ddx = dFdx(coord);` is, after dFdx's
 *    #define, a variable called as a function (X3005). The name is
 *    renamed, every use of it.
 *
 * The rewrite recognises those by their exact shape and leaves anything
 * it is not sure of as it is, reporting it, so that a library text this
 * does not know fails at compile, by name, rather than drawing wrong:
 * a product with a matrix operand that is not a plain name of a known
 * vector or matrix on both sides, a matrix uniform, a one-argument
 * matrix or bool/unsigned vector constructor, a GLSL array constructor,
 * and a call to inverse() or floatBitsToInt(), which HLSL has no form of
 * (the library's matrix divide and invertmatrix nodes call inverse).
 */

#include "PreCompiled.h"

#include <algorithm>
#include <cctype>
#include <map>
#include <set>
#include <string>
#include <tuple>
#include <vector>

#include "MaterialXSupport.h"

namespace Render::MaterialX {

namespace {

struct Token
{
    enum Kind { Ident, Number, Punct } kind;
    std::size_t pos;
    std::size_t len;
};

bool identStart(char c)
{
    return std::isalpha(static_cast<unsigned char>(c)) || c == '_';
}

bool identChar(char c)
{
    return std::isalnum(static_cast<unsigned char>(c)) || c == '_';
}

/// The tokens of the text outside comments and preprocessor lines.
std::vector<Token> tokenize(const std::string &s)
{
    std::vector<Token> out;
    bool lineStart = true;
    std::size_t i = 0;
    const std::size_t n = s.size();
    while (i < n) {
        const char c = s[i];
        if (c == '\n') {
            lineStart = true;
            ++i;
            continue;
        }
        if (c == ' ' || c == '\t' || c == '\r') {
            ++i;
            continue;
        }
        if (c == '#' && lineStart) {
            // to the end of the line, and of its continuations
            while (i < n && s[i] != '\n') {
                if (s[i] == '\\' && i + 1 < n && s[i + 1] == '\n')
                    ++i;
                ++i;
            }
            continue;
        }
        lineStart = false;
        if (c == '/' && i + 1 < n && s[i + 1] == '/') {
            while (i < n && s[i] != '\n')
                ++i;
            continue;
        }
        if (c == '/' && i + 1 < n && s[i + 1] == '*') {
            const std::size_t end = s.find("*/", i + 2);
            i = end == std::string::npos ? n : end + 2;
            continue;
        }
        if (identStart(c)) {
            std::size_t j = i + 1;
            while (j < n && identChar(s[j]))
                ++j;
            out.push_back({Token::Ident, i, j - i});
            i = j;
            continue;
        }
        if (std::isdigit(static_cast<unsigned char>(c))
            || (c == '.' && i + 1 < n && std::isdigit(static_cast<unsigned char>(s[i + 1])))) {
            std::size_t j = i + 1;
            while (j < n) {
                const char d = s[j];
                if (identChar(d) || d == '.') {
                    ++j;
                }
                else if ((d == '+' || d == '-') && (s[j - 1] == 'e' || s[j - 1] == 'E')) {
                    ++j;
                }
                else {
                    break;
                }
            }
            out.push_back({Token::Number, i, j - i});
            i = j;
            continue;
        }
        out.push_back({Token::Punct, i, 1});
        ++i;
    }
    return out;
}

struct Edit
{
    std::size_t pos;
    std::size_t len;
    std::string text;
};

class Rewriter
{
public:
    /// `hlsl`: every rule, for HLSL and PSSL. Otherwise only atan(y, x)
    /// is spelled atan2, for the rest of the HLSL-dialect family.
    Rewriter(const std::string &text, bool hlsl)
        : s(text)
        , t(tokenize(text))
        , hlsl(hlsl)
    {}

    std::string run()
    {
        if (hlsl)
            scopes();
        for (std::size_t k = 0; k < t.size(); ++k) {
            if (t[k].kind == Token::Ident) {
                atan(k);
                if (!hlsl)
                    continue;
                if (renamed.count(text(k))) {
                    edits.push_back({t[k].pos, t[k].len, name(k)});
                    continue;
                }
                constructor(k);
                matrixUniform(k);
                notInHlsl(k);
                globalConst(k);
            }
            else if (!hlsl) {
                continue;
            }
            else if (t[k].kind == Token::Punct && s[t[k].pos] == '*') {
                product(k);
            }
            else if (t[k].kind == Token::Punct && s[t[k].pos] == '[') {
                arrayConstructor(k);
            }
        }
        // in text order; at one position the longer edit first, so a
        // product's mul() wins over the rename of its left operand, which
        // it spells renamed itself
        std::stable_sort(edits.begin(), edits.end(), [](const Edit &a, const Edit &b) {
            return a.pos != b.pos ? a.pos < b.pos : a.len > b.len;
        });
        std::string out;
        std::size_t at = 0;
        for (const Edit &e : edits) {
            if (e.pos < at)
                continue;  // inside an edit already made
            out.append(s, at, e.pos - at);
            out += e.text;
            at = e.pos + e.len;
        }
        out.append(s, at, std::string::npos);
        return out;
    }

    std::vector<std::string> unsure;

private:
    const std::string &s;
    std::vector<Token> t;
    const bool hlsl;
    std::vector<Edit> edits;

    /// Names the text declares that are HLSL intrinsics, which bgfx's
    /// macros call (dFdx is ddx(), fract is frac(), ...): HLSL takes
    /// `vec2 ddx = dFdx(coord);`, as mx_hextile.glsl writes it, as a
    /// variable called as a function (X3005). Every use is renamed.
    std::set<std::string> renamed;
    static bool intrinsicName(const std::string &n)
    {
        static const std::set<std::string> names = {
            "ddx", "ddy", "ddx_fine", "ddy_fine", "ddx_coarse", "ddy_coarse", "frac",
            "lerp", "rsqrt", "fmod", "saturate", "mul", "atan2", "rcp", "clip"};
        return names.count(n) != 0;
    }
    std::string name(std::size_t k) const
    {
        const std::string n = text(k);
        return renamed.count(n) ? "fc_" + n : n;
    }

    /// The declarations with a vector or matrix type, per function (by
    /// the index of its first token), and at file scope.
    struct Scope
    {
        std::size_t begin = 0, end = 0;  // token range [begin, end]
        std::map<std::string, std::string> names;
    };
    std::vector<Scope> functions;
    std::map<std::string, std::string> globals;

    std::string text(std::size_t k) const
    {
        return k < t.size() ? s.substr(t[k].pos, t[k].len) : std::string();
    }
    bool punct(std::size_t k, char c) const
    {
        return k < t.size() && t[k].kind == Token::Punct && s[t[k].pos] == c;
    }

    static bool isVector(const std::string &type)
    {
        return type == "vec2" || type == "vec3" || type == "vec4";
    }
    static bool isMatrix(const std::string &type)
    {
        return type == "mat2" || type == "mat3" || type == "mat4";
    }
    static bool isDeclType(const std::string &type)
    {
        return isVector(type) || isMatrix(type) || type == "float" || type == "int"
            || type == "ivec2" || type == "ivec3" || type == "ivec4" || type == "bool";
    }

    /// The line a token is on, trimmed, for a report.
    std::string lineOf(std::size_t k) const
    {
        const std::size_t pos = t[k].pos;
        std::size_t b = s.rfind('\n', pos);
        b = b == std::string::npos ? 0 : b + 1;
        std::size_t e = s.find('\n', pos);
        if (e == std::string::npos)
            e = s.size();
        std::string line = s.substr(b, e - b);
        const std::size_t f = line.find_first_not_of(" \t");
        const std::size_t l = line.find_last_not_of(" \t\r");
        return f == std::string::npos ? std::string() : line.substr(f, l - f + 1);
    }
    void report(std::size_t k, const std::string &what)
    {
        unsure.push_back(what + ": " + lineOf(k));
    }

    /// Function bodies, and the vector and matrix names each declares
    /// (its parameters included) and the file declares.
    void scopes()
    {
        int depth = 0;
        std::size_t sigBegin = 0;
        Scope *current = nullptr;
        for (std::size_t k = 0; k < t.size(); ++k) {
            if (punct(k, '{')) {
                if (depth == 0) {
                    functions.push_back(Scope());
                    current = &functions.back();
                    current->begin = sigBegin;
                }
                ++depth;
                continue;
            }
            if (punct(k, '}')) {
                if (depth > 0 && --depth == 0 && current) {
                    current->end = k;
                    current = nullptr;
                    sigBegin = k + 1;
                }
                continue;
            }
            if (depth == 0 && punct(k, ';')) {
                sigBegin = k + 1;
                continue;
            }
            // a type, then a name not followed by '(' (which would make
            // the name a function's)
            if (t[k].kind == Token::Ident && isDeclType(text(k)) && k + 1 < t.size()
                && t[k + 1].kind == Token::Ident && !punct(k + 2, '(')) {
                if (intrinsicName(text(k + 1)))
                    renamed.insert(text(k + 1));
                if (depth == 0) {
                    // a function's parameter list is at depth 0 too: it
                    // belongs to the function whose body follows, which
                    // has no scope yet -- held until then
                    pending.emplace_back(k, text(k + 1), text(k));
                }
                else if (current) {
                    current->names[text(k + 1)] = text(k);
                }
            }
        }
        // Attribute the depth-0 declarations: inside a function's
        // signature range they are its parameters, else they are file
        // scope.
        for (const auto &p : pending) {
            bool placed = false;
            for (Scope &f : functions) {
                if (std::get<0>(p) >= f.begin && std::get<0>(p) <= f.end) {
                    f.names[std::get<1>(p)] = std::get<2>(p);
                    placed = true;
                    break;
                }
            }
            if (!placed)
                globals[std::get<1>(p)] = std::get<2>(p);
        }
    }
    std::vector<std::tuple<std::size_t, std::string, std::string>> pending;

    /// The vector or matrix type a plain name has where token k is.
    std::string typeOf(std::size_t k) const
    {
        const std::string name = text(k);
        for (const Scope &f : functions) {
            if (k >= f.begin && k <= f.end) {
                auto it = f.names.find(name);
                if (it != f.names.end())
                    return it->second;
                break;
            }
        }
        auto it = globals.find(name);
        return it != globals.end() ? it->second : std::string();
    }

    /// The token after the ')' that closes the '(' at k, and the number
    /// of top-level arguments between them.
    std::size_t closing(std::size_t open, int &args) const
    {
        int depth = 0;
        args = 0;
        bool any = false;
        for (std::size_t k = open; k < t.size(); ++k) {
            const char c = t[k].kind == Token::Punct ? s[t[k].pos] : 0;
            if (c == '(' || c == '[') {
                ++depth;
                if (k == open)
                    continue;
            }
            else if (c == ')' || c == ']') {
                if (--depth == 0) {
                    if (any)
                        ++args;
                    return k;
                }
            }
            else if (c == ',' && depth == 1) {
                ++args;
                any = false;
                continue;
            }
            if (k != open)
                any = true;
        }
        return t.size();
    }

    /// A plain name as the operand of a product: not a member, an
    /// element, a call or a swizzle of something.
    bool plainLeft(std::size_t k) const
    {
        if (t[k].kind != Token::Ident || k == 0)
            return false;
        const std::size_t p = k - 1;
        if (t[p].kind == Token::Ident)
            return text(p) == "return";
        if (t[p].kind != Token::Punct)
            return false;
        const char c = s[t[p].pos];
        return c == '=' || c == '(' || c == ',' || c == '{' || c == ';' || c == '?' || c == ':';
    }
    bool plainRight(std::size_t k) const
    {
        if (t[k].kind != Token::Ident || k + 1 >= t.size())
            return false;
        const char c = t[k + 1].kind == Token::Punct ? s[t[k + 1].pos] : 0;
        return c == ';' || c == ')' || c == ',';
    }

    void product(std::size_t k)
    {
        if (k == 0 || k + 1 >= t.size())
            return;
        const bool compound = punct(k + 1, '=');
        const std::size_t l = k - 1;
        const std::size_t r = compound ? k + 2 : k + 1;
        const std::string lt = t[l].kind == Token::Ident ? typeOf(l) : std::string();
        const std::string rt = r < t.size() && t[r].kind == Token::Ident ? typeOf(r)
                                                                         : std::string();
        // A member, element or call result next to the '*' is not a
        // plain name; a matrix among those is not known to be one, so
        // only names are judged, and a name is a matrix only by its
        // declaration.
        const bool lMat = isMatrix(lt) && !punct(l - 1, '.');
        const bool rMat = isMatrix(rt) && !punct(r + 1, '.') && !punct(r + 1, '[')
            && !punct(r + 1, '(');
        if (!lMat && !rMat)
            return;
        if (compound) {
            report(k, "a matrix in a compound product (*=) is left as GLSL wrote it");
            return;
        }
        auto scalar = [this](std::size_t k, const std::string &type) {
            return t[k].kind == Token::Number || type == "float" || type == "int";
        };
        if ((lMat && scalar(r, rt)) || (rMat && scalar(l, lt)))
            return;  // a matrix times a scalar is component-wise in both
        if (plainLeft(l) && plainRight(r) && (isVector(lt) || isMatrix(lt))
            && (isVector(rt) || isMatrix(rt)) && !(isVector(lt) && isVector(rt))) {
            // GLSL's A * B, with both built transposed on HLSL
            edits.push_back({t[l].pos, t[r].pos + t[r].len - t[l].pos,
                             "mul(" + name(r) + ", " + name(l) + ")"});
            return;
        }
        report(k, "a product with a matrix operand that is not a plain vector or matrix "
                  "name on both sides is left as GLSL wrote it");
    }

    void constructor(std::size_t k)
    {
        const std::string name = text(k);
        if (!punct(k + 1, '('))
            return;
        if (k > 0 && punct(k - 1, '.'))
            return;
        static const std::map<std::string, std::string> helpers = {
            {"vec2", "fcVec2"}, {"vec3", "fcVec3"}, {"vec4", "fcVec4"},
            {"ivec2", "fcIvec2"}, {"ivec3", "fcIvec3"}, {"ivec4", "fcIvec4"}};
        const bool helped = helpers.count(name) != 0;
        const bool other = name == "mat2" || name == "mat3" || name == "mat4"
            || name == "bvec2" || name == "bvec3" || name == "bvec4" || name == "uvec2"
            || name == "uvec3" || name == "uvec4";
        if (!helped && !other)
            return;
        int args = 0;
        closing(k + 1, args);
        if (args != 1)
            return;
        if (helped) {
            edits.push_back({t[k].pos, t[k].len, helpers.at(name)});
            return;
        }
        report(k, "a one-argument " + name + " constructor is left as GLSL wrote it");
    }

    void atan(std::size_t k)
    {
        // atan itself, or MaterialX's spelling of it: the text calls
        // mx_atan, which its own `#define mx_atan atan` maps
        if ((text(k) != "atan" && text(k) != "mx_atan") || !punct(k + 1, '('))
            return;
        if (k > 0 && punct(k - 1, '.'))
            return;
        int args = 0;
        closing(k + 1, args);
        if (args == 2)
            edits.push_back({t[k].pos, t[k].len, "atan2"});
    }

    void globalConst(std::size_t k)
    {
        // A file-scope `const` is a constant in GLSL and a uniform in
        // HLSL -- every global there is extern unless it says static,
        // const or not -- so each value the document states, which the
        // generator writes as `const float node1_base = 1.0;`, read 0
        // from a constant buffer nothing writes, and every surface drew
        // black. bgfx's own CONST() is `static const` there for the same
        // reason.
        if (text(k) != "const" || (k > 0 && text(k - 1) == "static"))
            return;
        for (const Scope &f : functions) {
            if (k >= f.begin && k <= f.end)
                return;  // a local or a parameter: a constant in both
        }
        edits.push_back({t[k].pos, t[k].len, "static const"});
    }

    void notInHlsl(std::size_t k)
    {
        // GLSL functions HLSL has no form of, which bgfx_shader.sh does
        // not supply either: inverse() (the invertmatrix node) and
        // floatBitsToInt() -- each also called by MaterialX's own spelling
        static const std::set<std::string> names = {
            "inverse", "mx_inverse", "floatBitsToInt", "mx_float_bits_to_int"};
        if (names.count(text(k)) && punct(k + 1, '(') && !(k > 0 && punct(k - 1, '.')))
            report(k, "HLSL has no " + text(k) + "(), left as GLSL wrote it");
    }

    void matrixUniform(std::size_t k)
    {
        if (text(k) == "uniform" && k + 1 < t.size() && isMatrix(text(k + 1)))
            report(k, "a matrix uniform is not built transposed, and its products are left "
                      "as GLSL wrote them");
    }

    void arrayConstructor(std::size_t k)
    {
        // `float[](...)`: GLSL's array constructor, which HLSL has no
        // form of
        if (k > 0 && t[k - 1].kind == Token::Ident && punct(k + 1, ']') && punct(k + 2, '('))
            report(k, "a GLSL array constructor is left as GLSL wrote it");
    }
};

/// What GLSL's one-argument vector constructors do, by argument type.
const char *const kHelpers =
    "vec2 fcVec2(float _x) { return vec2(_x, _x); }\n"
    "vec2 fcVec2(int _x) { return vec2(float(_x), float(_x)); }\n"
    "vec2 fcVec2(vec2 _v) { return _v; }\n"
    "vec2 fcVec2(vec3 _v) { return _v.xy; }\n"
    "vec2 fcVec2(vec4 _v) { return _v.xy; }\n"
    "vec2 fcVec2(ivec2 _v) { return vec2(float(_v.x), float(_v.y)); }\n"
    "vec3 fcVec3(float _x) { return vec3(_x, _x, _x); }\n"
    "vec3 fcVec3(int _x) { return vec3(float(_x), float(_x), float(_x)); }\n"
    "vec3 fcVec3(vec3 _v) { return _v; }\n"
    "vec3 fcVec3(vec4 _v) { return _v.xyz; }\n"
    "vec3 fcVec3(ivec3 _v) { return vec3(float(_v.x), float(_v.y), float(_v.z)); }\n"
    "vec4 fcVec4(float _x) { return vec4(_x, _x, _x, _x); }\n"
    "vec4 fcVec4(int _x) { return vec4(float(_x), float(_x), float(_x), float(_x)); }\n"
    "vec4 fcVec4(vec4 _v) { return _v; }\n"
    "vec4 fcVec4(ivec4 _v) { return vec4(float(_v.x), float(_v.y), float(_v.z), "
    "float(_v.w)); }\n"
    "ivec2 fcIvec2(int _x) { return ivec2(_x, _x); }\n"
    "ivec2 fcIvec2(float _x) { return ivec2(int(_x), int(_x)); }\n"
    "ivec2 fcIvec2(ivec2 _v) { return _v; }\n"
    "ivec2 fcIvec2(vec2 _v) { return ivec2(int(_v.x), int(_v.y)); }\n"
    "ivec3 fcIvec3(int _x) { return ivec3(_x, _x, _x); }\n"
    "ivec3 fcIvec3(float _x) { return ivec3(int(_x), int(_x), int(_x)); }\n"
    "ivec3 fcIvec3(ivec3 _v) { return _v; }\n"
    "ivec3 fcIvec3(vec3 _v) { return ivec3(int(_v.x), int(_v.y), int(_v.z)); }\n"
    "ivec4 fcIvec4(int _x) { return ivec4(_x, _x, _x, _x); }\n"
    "ivec4 fcIvec4(float _x) { return ivec4(int(_x), int(_x), int(_x), int(_x)); }\n"
    "ivec4 fcIvec4(ivec4 _v) { return _v; }\n"
    "ivec4 fcIvec4(vec4 _v) { return ivec4(int(_v.x), int(_v.y), int(_v.z), int(_v.w)); }\n"
    "// --\n";

}  // namespace

BackendTexts backendTexts(const std::string &generated)
{
    BackendTexts out;
    Rewriter hlsl(generated, true);
    out.hlsl = std::string(kHelpers) + hlsl.run();
    out.unsure = std::move(hlsl.unsure);
    out.other = Rewriter(generated, false).run();
    return out;
}

std::string forEveryBackend(const BackendTexts &texts)
{
    std::string out =
        "#if BGFX_SHADER_LANGUAGE_HLSL || BGFX_SHADER_LANGUAGE_PSSL\n";
    out += texts.hlsl;
    if (!out.empty() && out.back() != '\n')
        out += '\n';
    out += "#else\n";
    out += texts.other;
    if (!out.empty() && out.back() != '\n')
        out += '\n';
    out += "#endif\n";
    return out;
}

}  // namespace Render::MaterialX
