#include <gtest/gtest.h>

#include <Base/NumberSigns.h>
#include <Base/Quantity.h>
#include <Base/UnitsSchema.h>

#include <unicode/locid.h>
#include <unicode/utypes.h>

#include <string>

namespace
{
class ScopedIcuLocale
{
public:
    explicit ScopedIcuLocale(const char* name)
        : previous {icu::Locale::getDefault()}
    {
        UErrorCode status = U_ZERO_ERROR;
        icu::Locale::setDefault(icu::Locale(name), status);
    }

    ~ScopedIcuLocale()
    {
        UErrorCode status = U_ZERO_ERROR;
        icu::Locale::setDefault(previous, status);
    }

    ScopedIcuLocale(const ScopedIcuLocale&) = delete;
    ScopedIcuLocale(ScopedIcuLocale&&) = delete;
    ScopedIcuLocale& operator=(const ScopedIcuLocale&) = delete;
    ScopedIcuLocale& operator=(ScopedIcuLocale&&) = delete;

private:
    icu::Locale previous;
};

Base::UnitsSchema makeNoTranslationSchema()
{
    Base::UnitsSchemaSpec spec {};
    spec.num = 0;
    spec.name = "TestSchema";
    spec.basicLengthUnitStr = "mm";
    spec.description = "Test schema";
    spec.isDefault = true;
    return Base::UnitsSchema(std::move(spec));
}

std::string translateValue(const double value, const Base::QuantityFormat& fmt)
{
    Base::Quantity q(value);
    q.setFormat(fmt);

    auto schema = makeNoTranslationSchema();
    double factor = 0.0;
    std::string unitString;
    return schema.translate(q, factor, unitString);
}
}  // namespace

TEST(UnitsSchemaFormatTest, fixed_uses_precision_and_trailing_zeroes)
{
    ScopedIcuLocale locale("en_US");

    Base::QuantityFormat fmt(Base::QuantityFormat::Fixed, 2);
    fmt.option = Base::QuantityFormat::None;

    EXPECT_EQ(translateValue(123.0, fmt), "123.00");
}

TEST(UnitsSchemaFormatTest, scientific_uses_exponent_and_precision)
{
    ScopedIcuLocale locale("en_US");

    Base::QuantityFormat fmt(Base::QuantityFormat::Scientific, 2);
    fmt.option = Base::QuantityFormat::None;

    const std::string s = translateValue(123.0, fmt);

    const auto ePos = s.find_first_of("eE");
    ASSERT_NE(ePos, std::string::npos);

    const auto dotPos = s.find('.');
    ASSERT_NE(dotPos, std::string::npos);
    ASSERT_LT(dotPos, ePos);
    EXPECT_EQ(ePos - dotPos - 1, 2U);
}

TEST(UnitsSchemaFormatTest, default_matches_qt_general_scientific_thresholds)
{
    ScopedIcuLocale locale("en_US");

    Base::QuantityFormat fmt(Base::QuantityFormat::Default, 6);
    fmt.option = Base::QuantityFormat::None;

    EXPECT_EQ(translateValue(1e9, fmt), "1e+09");
    EXPECT_EQ(translateValue(1e6, fmt), "1e+06");
    EXPECT_EQ(translateValue(1e-6, fmt), "1e-06");
}

TEST(UnitsSchemaFormatTest, omit_group_separator_option_removes_grouping)
{
    ScopedIcuLocale locale("en_US");

    Base::QuantityFormat fmtGroup(Base::QuantityFormat::Default, 0);
    fmtGroup.option = Base::QuantityFormat::None;

    Base::QuantityFormat fmtNoGroup(Base::QuantityFormat::Default, 0);
    fmtNoGroup.option = Base::QuantityFormat::OmitGroupSeparator;

    const std::string withGrouping = translateValue(12345.0, fmtGroup);
    const std::string noGrouping = translateValue(12345.0, fmtNoGroup);

    EXPECT_NE(withGrouping.find(','), std::string::npos);
    EXPECT_EQ(noGrouping.find(','), std::string::npos);
}

namespace
{
std::string writtenWith(const Base::NumberSigns& signs, const double value, const int option)
{
    Base::setNumberSigns(signs);
    Base::QuantityFormat fmt(Base::QuantityFormat::Fixed, 2);
    fmt.option = static_cast<Base::QuantityFormat::NumberOption>(option);
    std::string written = translateValue(value, fmt);
    Base::resetNumberSigns();
    return written;
}
}  // namespace

// The signs the program reads numbers with, not the operating system's (1726)
TEST(UnitsSchemaFormatTest, writes_with_the_signs_told)
{
    ScopedIcuLocale system("en_US");
    const int grouped = Base::QuantityFormat::None;
    const int plain = Base::QuantityFormat::OmitGroupSeparator;

    EXPECT_EQ(writtenWith({"de", ",", "."}, 1234.5, plain), "1234,50");
    EXPECT_EQ(writtenWith({"de", ",", "."}, 1234.5, grouped), "1.234,50");
    EXPECT_EQ(writtenWith({"de-CH", ".", "\xe2\x80\x99"}, 1234.5, grouped), "1\xe2\x80\x99" "234.50");
    EXPECT_EQ(writtenWith({"en-US", ".", ","}, 1234.5, grouped), "1,234.50");
    // the sign changed in the system's region settings
    EXPECT_EQ(writtenWith({"de", ".", ","}, 1234.5, plain), "1234.50");
    // again the system's own once nothing is told
    Base::QuantityFormat fmt(Base::QuantityFormat::Fixed, 2);
    fmt.option = Base::QuantityFormat::OmitGroupSeparator;
    EXPECT_EQ(translateValue(1234.5, fmt), "1234.50");
}

TEST(UnitsSchemaFormatTest, tiny_and_huge_numbers_have_the_sign_told)
{
    ScopedIcuLocale system("en_US");
    Base::setNumberSigns({"de", ",", "."});
    const Base::QuantityFormat fmt(Base::QuantityFormat::Default, 3);
    const std::string tiny = translateValue(0.00000125, fmt);
    Base::resetNumberSigns();

    EXPECT_EQ(tiny, "1,25e-06");
}

// What no reader takes is not written: other digits than 0 to 9, another minus
TEST(UnitsSchemaFormatTest, writes_digits_and_a_minus_that_are_read)
{
    ScopedIcuLocale system("en_US");
    const int plain = Base::QuantityFormat::OmitGroupSeparator;

    EXPECT_EQ(writtenWith({"ar-EG", ".", ","}, -3.5, plain), "-3.50");
    EXPECT_EQ(writtenWith({"fa", ".", ","}, -3.5, plain), "-3.50");
    EXPECT_EQ(writtenWith({"sv", ",", " "}, -3.5, plain), "-3,50");
    EXPECT_EQ(writtenWith({"no such language", ",", "."}, -3.5, plain), "-3,50");
}

// What another process is told, to write as this one does
TEST(UnitsSchemaFormatTest, says_the_signs_told)
{
    EXPECT_FALSE(Base::toldNumberSigns());
    Base::setNumberSigns({"de", ",", "."});
    const auto told = Base::toldNumberSigns();
    Base::resetNumberSigns();
    ASSERT_TRUE(told);
    EXPECT_EQ(told->language + told->decimal + told->group, "de,.");
    EXPECT_FALSE(Base::toldNumberSigns());
}
