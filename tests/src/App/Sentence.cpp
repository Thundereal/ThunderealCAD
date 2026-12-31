// SPDX-License-Identifier: LGPL-2.1-or-later

#include <gtest/gtest.h>

#include <cerrno>
#include <cstring>
#include <memory>
#include <system_error>

#include <QCoreApplication>
#include <QTranslator>

#include <App/Sentence.h>
#include <App/TransactionLog.h>
#include <Base/Writer.h>

// App::sentence(): the values of a message put into its places (register 1472)

TEST(Sentence, eachValueGoesToItsPlace)
{
    EXPECT_EQ(App::sentence("'%1' is open in part, so '%2' was not loaded. Close '%1'.", {"A", "B"}),
              "'A' is open in part, so 'B' was not loaded. Close 'A'.");
    EXPECT_EQ(App::sentence("%2 before %1", {"one", "two"}), "two before one");
}

TEST(Sentence, aValueThatLooksLikeAPlaceStaysAsItIs)
{
    EXPECT_EQ(App::sentence("'%1' and '%2'", {"50%2 off", "%1"}), "'50%2 off' and '%1'");
}

TEST(Sentence, whatHasNoValueStaysAsItIs)
{
    EXPECT_EQ(App::sentence("100 % of %1, %3 and %"), "100 % of %1, %3 and %");
    EXPECT_EQ(App::sentence("%1 and %3", {"one"}), "one and %3");
    EXPECT_EQ(App::sentence(""), "");
}

TEST(Sentence, aNumberIsPutIn)
{
    EXPECT_EQ(App::sentence("%n row(s) of '%1'", {"A"}, 3), "3 row(s) of 'A'");
}

namespace
{
/// A language that puts the second value first, and has a form of its own for one
class OtherOrder: public QTranslator
{
public:
    QString translate(const char* context, const char* text, const char*, int n) const override
    {
        if (std::strcmp(context, "App") != 0) {
            return {};
        }
        if (std::strcmp(text, "%1 is not read from %2") == 0) {
            return QStringLiteral("Aus %2 wird %1 nicht gelesen");
        }
        if (std::strcmp(text, "the disk is full") == 0) {
            return QStringLiteral("die Platte ist voll");
        }
        if (std::strcmp(text, "it could not be written whole (%1)") == 0) {
            return QStringLiteral("nicht ganz geschrieben: %1");
        }
        if (std::strcmp(text, "the disk is full (%1)") == 0
            || std::strcmp(text, "the disk of the temporary folder is full (%1)") == 0) {
            return QStringLiteral("die Platte ist voll, %1");
        }
        if (std::strcmp(text, "%n rows of %1") == 0) {
            return n == 1 ? QStringLiteral("eine Zeile von %1") : QStringLiteral("%n Zeilen von %1");
        }
        return {};
    }
    bool isEmpty() const override
    {
        return false;
    }
};
}  // namespace

namespace
{
/// As long as one is, the program speaks that language
class InOtherOrder
{
public:
    InOtherOrder()
    {
        if (!QCoreApplication::instance()) {
            app = std::make_unique<QCoreApplication>(argc, nullptr);
        }
        QCoreApplication::installTranslator(&other);
    }
    ~InOtherOrder()
    {
        QCoreApplication::removeTranslator(&other);
    }
    InOtherOrder(const InOtherOrder&) = delete;
    InOtherOrder& operator=(const InOtherOrder&) = delete;

private:
    int argc = 0;
    std::unique_ptr<QCoreApplication> app;
    OtherOrder other;
};
}  // namespace

TEST(Sentence, anotherLanguageHasItsOwnOrderAndForms)
{
    const InOtherOrder language;
    EXPECT_EQ(App::sentence("%1 is not read from %2", {"A", "B"}), "Aus B wird A nicht gelesen");
    EXPECT_EQ(App::sentence("%n rows of %1", {"A"}, 1), "eine Zeile von A");
    EXPECT_EQ(App::sentence("%n rows of %1", {"A"}, 3), "3 Zeilen von A");
    EXPECT_EQ(App::sentence("not in that language, %1", {"A"}), "not in that language, A");
}

TEST(Sentence, whyAFileIsNotWholeIsSaidInTheUsersLanguage)
{
    const std::string system = std::generic_category().message(EIO);
    EXPECT_EQ(App::whyNotWhole(ENOSPC), "the disk is full");
    EXPECT_EQ(App::whyNotWhole(EIO), "it could not be written whole (" + system + ")");
    const InOtherOrder language;
    EXPECT_EQ(Base::whyNotWhole(ENOSPC), "the disk is full");
    EXPECT_EQ(App::whyNotWhole(ENOSPC), "die Platte ist voll");
    EXPECT_EQ(App::whyNotWhole(EIO), "nicht ganz geschrieben: " + system);
}

// The disk is named for a full one, whichever language the reason is in: the
// database says it in English, a file not written in the user's
TEST(Sentence, aFullDiskIsKnownInBothLanguages)
{
    const std::string english = App::TransactionLog::plainReason("database or disk is full", {"."});
    EXPECT_NE(english.find("full (.)"), std::string::npos) << english;
    const InOtherOrder language;
    for (const std::string what :
         {std::string("database or disk is full"),
          "Nicht geschrieben: " + App::whyNotWhole(ENOSPC) + ". Datei"}) {
        EXPECT_EQ(App::TransactionLog::plainReason(what, {"."}), "die Platte ist voll, .") << what;
    }
}
