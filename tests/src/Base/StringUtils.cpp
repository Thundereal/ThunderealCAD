// SPDX-License-Identifier: LGPL-2.1-or-later

/** Numbers of text, read and written without the locale of the process (register 1558).
 *
 * strtod, atof, stod and printf ask that locale for the decimal separator. Under the "C"
 * locale the functions here are to do what those do, word by word, and under any other what
 * they do under "C".
 */

#include <gtest/gtest.h>

#include <array>
#include <bit>
#include <cerrno>
#include <clocale>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iterator>
#include <limits>
#include <stdexcept>
#include <string>
#include <vector>

#include <Base/Parameter.h>
#include <Base/Quantity.h>
#include <Base/StringUtils.h>
#include <src/TempDirectory.h>

// NOLINTBEGIN(readability-magic-numbers)

namespace
{

class NumbersOfText: public ::testing::Test
{
protected:
    void SetUp() override
    {
        before = std::setlocale(LC_NUMERIC, nullptr);
        std::setlocale(LC_NUMERIC, "C");
    }

    void TearDown() override
    {
        std::setlocale(LC_NUMERIC, before.c_str());
    }

    /// A locale with a decimal comma, if this computer has one. en_DK is the one of a
    /// Linux system that has only the English ones.
    static bool comma()
    {
        for (const char* name : {"de_DE.UTF-8", "de_DE.utf8", "fr_FR.UTF-8", "fr_FR.utf8",
                                 "en_DK.UTF-8", "en_DK.utf8", "de-DE", "de_DE"}) {
            if (std::setlocale(LC_NUMERIC, name) && std::strtod("1,5", nullptr) == 1.5) {
                return true;
            }
        }
        std::setlocale(LC_NUMERIC, "C");
        return false;
    }

    static std::vector<std::string> words()
    {
        std::array<char, 400> most {};
        std::snprintf(most.data(), most.size(), "%.16f", std::numeric_limits<double>::max());
        return {"", " ", "0", "-0", "1", "1.5", "+1.5", "-1.5", "--1.5", "+-1", " 1.5", "\t\n1.5",
                "1.5 ", "1.5 mm", "1.5abc", "1,5", ",5", "1,", "1.234,5", "1,234.5", "1.5.5", ".5",
                "5.", ".", "-.5", "-", "+", "e5", "1e5", "1E5", "1e+5", "1e-5", "1e", "1e+", "1ee5",
                "1.5e1.5", "1d5", "1f", "1_000", "1'000", "0x", "0x10", "0X1F", "0x1.8p1", "-0x1p-3",
                "0x1p", "0x1,8p1", "0b1", "#10", "inf", "-inf", "+INF", "infinity", "Infinit", "nan",
                "-nan", "NAN(123)", "nan(ind)", "-nan(ind)", "1.#INF", "1e308", "1e309", "-1e309",
                "2.2250738585072014e-308", "2e-308", "5e-324", "1e-324", "1e-400", "0.1",
                "0.30000000000000004", "9007199254740993", "16777217", "3.4028236e38", "1e39", "1e-46",
                "123456789012345678901234567890", "2.750000000000", "2,750000000000",
                std::string(500, '9'), "0." + std::string(500, '3'), most.data()};
    }

private:
    std::string before;
};

std::uint64_t bits(double value)
{
    return std::bit_cast<std::uint64_t>(value);
}

std::uint32_t bits(float value)
{
    return std::bit_cast<std::uint32_t>(value);
}

/// All a conversion tells of a word
template<class Number, class Convert>
std::string told(const std::string& word, Convert convert)
{
    char* end = nullptr;
    errno = 0;
    const Number number = convert(word.c_str(), &end);
    const int error = errno;
    return std::to_string(bits(number)) + " to " + std::to_string(end - word.c_str()) + " errno "
        + std::to_string(error);
}

/// ... and one that throws
template<class Number, class Convert>
std::string thrown(const std::string& word, Convert convert)
{
    std::size_t length = 0;
    try {
        const Number number = convert(word, &length);
        return std::to_string(bits(number)) + " to " + std::to_string(length);
    }
    catch (const std::invalid_argument&) {
        return "no number";
    }
    catch (const std::out_of_range&) {
        return "out of range";
    }
}

using Base::StringUtils::printDouble;
using Base::StringUtils::stringToDouble;
using Base::StringUtils::stringToFloat;
using Base::StringUtils::toDouble;
using Base::StringUtils::toFloat;

}  // namespace

TEST_F(NumbersOfText, readAsTheCLibraryReadsThemWithoutALocale)
{
    // Made here, as long as the locale is the plain one
    const std::vector<std::string> all = words();
    std::vector<std::array<std::string, 4>> expected;
    for (const auto& word : all) {
        expected.push_back(
            {told<double>(word, [](const char* text, char** end) { return std::strtod(text, end); }),
             told<float>(word, [](const char* text, char** end) { return std::strtof(text, end); }),
             thrown<double>(word,
                            [](const std::string& text, std::size_t* length) {
                                return std::stod(text, length);
                            }),
             thrown<float>(word, [](const std::string& text, std::size_t* length) {
                 return std::stof(text, length);
             })});
        // atof() is strtod() without the end
        EXPECT_EQ(bits(toDouble(word.c_str())), bits(std::atof(word.c_str()))) << word;
    }
    auto check = [&](const char* where) {
        std::size_t i = 0;
        for (const auto& word : all) {
            const auto& each = expected[i++];
            EXPECT_EQ(told<double>(word, toDouble), each[0]) << where << word;
            EXPECT_EQ(told<float>(word, toFloat), each[1]) << where << word;
            EXPECT_EQ(thrown<double>(word, stringToDouble), each[2]) << where << word;
            EXPECT_EQ(thrown<float>(word, stringToFloat), each[3]) << where << word;
        }
    };
    check("C: ");
    if (!comma()) {
        GTEST_SKIP() << "This computer has no locale with a decimal comma";
    }
    check("comma: ");
}

TEST_F(NumbersOfText, writtenAsTheCLibraryWritesThemWithoutALocale)
{
    using Limits = std::numeric_limits<double>;
    const std::vector<double> numbers {0.0, -0.0, 1, 1.5, -2.75, 0.1, 1.0 / 3, 1e-6, 1e-12, 4e-13,
                                       5e-13, 1e-20, 1e15, 1e16, 1e22, 123456789.123456789, 1e100,
                                       1e300, Limits::max(), Limits::lowest(), Limits::min(),
                                       Limits::denorm_min(), Limits::infinity(), -Limits::infinity(),
                                       Limits::quiet_NaN()};
    struct Form
    {
        char kind;
        int digits;
        const char* format;
    };
    const std::vector<Form> forms {{'f', 12, "%.12f"}, {'f', 0, "%.0f"}, {'f', 17, "%.17f"},
                                   {'g', 15, "%.15g"}, {'g', 17, "%.17g"}, {'e', 6, "%.6e"}};
    std::vector<std::string> expected;
    for (const auto& form : forms) {
        for (double number : numbers) {
            std::array<char, 400> text {};
            std::snprintf(text.data(), text.size(), form.format, number);
            expected.emplace_back(text.data());
        }
    }
    auto check = [&](const char* where) {
        std::size_t i = 0;
        for (const auto& form : forms) {
            for (double number : numbers) {
                EXPECT_EQ(printDouble(form.kind, form.digits, number), expected[i++])
                    << where << form.format;
            }
        }
    };
    check("C: ");
    if (!comma()) {
        GTEST_SKIP() << "This computer has no locale with a decimal comma";
    }
    check("comma: ");
    // It is left as it was
    EXPECT_EQ(std::strtod("1,5", nullptr), 1.5);
}

// What a comma means to the parser of units is its own, and is the same everywhere
TEST_F(NumbersOfText, aQuantityIsReadAlikeInAnyLocale)
{
    struct Case
    {
        const char* text;
        double value;
    };
    const std::vector<Case> cases {{"1.5 mm", 1.5}, {"1,5 mm", 1.5}, {"1.5e1 mm", 15},
                                   {".5 mm", 0.5}, {",5 mm", 0.5}, {"0.75 in", 19.05},
                                   {"12", 12}, {"2.5 * 1.5", 3.75}};
    auto check = [&cases](const char* where) {
        for (const auto& each : cases) {
            EXPECT_DOUBLE_EQ(Base::Quantity::parse(each.text).getValue(), each.value)
                << where << each.text;
        }
    };
    check("C: ");
    if (!comma()) {
        GTEST_SKIP() << "This computer has no locale with a decimal comma";
    }
    check("comma: ");
}

// A preference was written with the comma of the locale until then. It was meant, if there
// is nothing in the text but digits around it, and everything else is read as it was. The
// reading alone writes nothing.
TEST_F(NumbersOfText, aPreferenceWrittenWithACommaIsReadAsItWasMeant)
{
    struct Case
    {
        const char* text;
        double value;
    };
    const std::vector<Case> cases {{"2,750000000000", 2.75}, {"-0,500000000000", -0.5},
                                   {"2.750000000000", 2.75}, {"1,2,3", 1}, {"1,5 mm", 1},
                                   {" 1,5", 1}, {"+1,5", 1}, {"--1,5", 0}, {"1,5e3", 1}, {"1,", 1},
                                   {",5", 0}, {"1.234,5", 1.234}, {"1,234.5", 1}, {"", 0},
                                   {"1e3", 1000}, {"0x10", 16}, {"inf", HUGE_VAL}, {"word", 0}};
    std::string file = "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"no\" ?>\n"
                       "<FCParameters>\n  <FCParamGroup Name=\"Root\">\n"
                       "    <FCParamGroup Name=\"Numbers\">\n";
    for (std::size_t i = 0; i < cases.size(); ++i) {
        file += "      <FCFloat Name=\"N" + std::to_string(i) + "\" Value=\"" + cases[i].text
            + "\"/>\n";
    }
    file += "    </FCParamGroup>\n  </FCParamGroup>\n</FCParameters>\n";
    const tests::TempDirectory folder("fc-preference-numbers");
    const std::string in = (folder.path() / "in.cfg").string();
    const std::string out = (folder.path() / "out.cfg").string();
    std::ofstream(in, std::ios::binary) << file;

    auto check = [&](const char* where) {
        ParameterManager::Init();
        auto manager = ParameterManager::Create();
        ASSERT_EQ(manager->LoadDocument(in.c_str()), 1);
        auto group = manager->GetGroup("Numbers");
        const auto all = group->GetFloats();
        const auto named = group->GetFloatMap();
        ASSERT_EQ(all.size(), cases.size());
        ASSERT_EQ(named.size(), cases.size());
        for (std::size_t i = 0; i < cases.size(); ++i) {
            const std::string name = "N" + std::to_string(i);
            EXPECT_EQ(group->GetFloat(name.c_str(), 7), cases[i].value) << where << cases[i].text;
            EXPECT_EQ(all[i], cases[i].value) << where << cases[i].text;
            EXPECT_EQ(named[i].second, cases[i].value) << where << cases[i].text;
        }
        manager->SaveDocument(out.c_str());
        std::ifstream saved(out, std::ios::binary);
        const std::string text {std::istreambuf_iterator<char>(saved), {}};
        for (const auto& each : cases) {
            EXPECT_NE(text.find("Value=\"" + std::string(each.text) + "\""), std::string::npos)
                << where << each.text;
        }
    };
    check("C: ");
    if (!comma()) {
        GTEST_SKIP() << "This computer has no locale with a decimal comma";
    }
    check("comma: ");
}

// NOLINTEND(readability-magic-numbers)
