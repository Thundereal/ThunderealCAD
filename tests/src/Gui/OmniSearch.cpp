// SPDX-License-Identifier: LGPL-2.1-or-later

#include <QCheckBox>
#include <QComboBox>
#include <QDoubleSpinBox>
#include <QFontMetrics>
#include <QLineEdit>
#include <QSpinBox>
#include <QTest>
#include <QToolTip>

#include <memory>

#include <algorithm>
#include <cctype>
#include <regex>
#include <set>
#include <string>
#include <utility>
#include <vector>

#include <App/Application.h>
#include <App/Document.h>
#include <App/DocumentObject.h>
#include <App/ParamRegistry.h>
#include <App/PropertyStandard.h>

#include "Gui/Application.h"
#include "Gui/OmniSearch.h"
#include "Gui/PrefWidgets.h"
#include "Gui/ThemeParams.h"
#include "Gui/Widgets.h"
#include <src/App/InitApplication.h>

using namespace Gui::OmniSearch;
using App::ParamInfo;
using App::ParamRegistry;

// The search layer without the box: the grammar, object resolution, the
// parameter search and the editor factory. Commands need a Gui::Application
// and are exercised by hand through the box (docs/OmniSearch.md).
class testOmniSearch: public QObject
{
    Q_OBJECT

public:
    testOmniSearch()
    {
        tests::initApplication();
    }

private Q_SLOTS:

    void init()
    {
        doc = App::GetApplication().newDocument("OmniSearchTest");
        auto a = doc->addObject("App::DocumentObjectGroup", "GroupA");
        a->Label.setValue("First group");
        auto b = doc->addObject("App::DocumentObjectGroup", "GroupB");
        b->Label.setValue("Second group");
        doc->recompute();
    }

    void cleanup()
    {
        App::GetApplication().closeDocument(doc->getName());
        doc = nullptr;
    }

    void test_parseInput()  // NOLINT
    {
        Input in = parseInput(QStringLiteral("/"));
        QCOMPARE(in.mode, Mode::Chooser);
        QCOMPARE(in.offset, 0);
        QVERIFY(!in.withObjects);

        // The beginning of a keyword is the chooser, and as likely the
        // beginning of an object's name: both are listed
        in = parseInput(QStringLiteral("/cm"));
        QCOMPARE(in.mode, Mode::Chooser);
        QVERIFY(in.withObjects);
        QCOMPARE(in.objectQuery, QStringLiteral("cm"));
        in = parseInput(QStringLiteral("/P"));
        QCOMPARE(in.mode, Mode::Chooser);
        QVERIFY(in.withObjects);
        QCOMPARE(in.objectQuery, QStringLiteral("P"));

        // A keyword in full is the keyword
        for (const char *full : {"/cmd", "/param", "/key", "/error"}) {
            in = parseInput(QString::fromLatin1(full));
            QCOMPARE(in.mode, Mode::Chooser);
            QVERIFY(!in.withObjects);
        }

        // Anything else after the slash is an object query, no space needed
        in = parseInput(QStringLiteral("/Box.Length"));
        QCOMPARE(in.mode, Mode::Object);
        QCOMPARE(in.query, QStringLiteral("Box.Length"));
        QCOMPARE(in.offset, 1);
        in = parseInput(QStringLiteral("/cmdx"));
        QCOMPARE(in.mode, Mode::Object);
        QCOMPARE(in.query, QStringLiteral("cmdx"));
        in = parseInput(QStringLiteral("/c d"));
        QCOMPARE(in.mode, Mode::Object);
        QCOMPARE(in.query, QStringLiteral("c d"));

        // ... and the space is how to ask for an object named like a keyword
        in = parseInput(QStringLiteral("/ cmd"));
        QCOMPARE(in.mode, Mode::Object);
        QCOMPARE(in.query, QStringLiteral("cmd"));
        QCOMPARE(in.offset, 2);

        in = parseInput(QStringLiteral("/ Box"));
        QCOMPARE(in.mode, Mode::Object);
        QCOMPARE(in.query, QStringLiteral("Box"));
        QCOMPARE(in.offset, 2);

        in = parseInput(QStringLiteral("/cmd draw style"));
        QCOMPARE(in.mode, Mode::Command);
        QCOMPARE(in.query, QStringLiteral("draw style"));
        QCOMPARE(in.offset, 5);

        in = parseInput(QStringLiteral("/param "));
        QCOMPARE(in.mode, Mode::Param);
        QCOMPARE(in.query, QString());
        QCOMPARE(in.offset, 7);

        // a command, by its shortcut (register 1234)
        in = parseInput(QStringLiteral("/key ctrl+n"));
        QCOMPARE(in.mode, Mode::Key);
        QCOMPARE(in.query, QStringLiteral("ctrl+n"));
        QCOMPARE(in.offset, 5);
        in = parseInput(QStringLiteral("/ key"));
        QCOMPARE(in.mode, Mode::Object);
        QCOMPARE(in.query, QStringLiteral("key"));

        // the objects in error (docs/HandsOnQueue.md entry 165)
        in = parseInput(QStringLiteral("/error <<Box"));
        QCOMPARE(in.mode, Mode::Error);
        QCOMPARE(in.query, QStringLiteral("<<Box"));
        QCOMPARE(in.offset, 7);
        in = parseInput(QStringLiteral("/err"));
        QCOMPARE(in.mode, Mode::Chooser);
        QVERIFY(in.withObjects);
        QCOMPARE(in.objectQuery, QStringLiteral("err"));

        // no prefix: an object query as typed
        in = parseInput(QStringLiteral("Box.Length"));
        QCOMPARE(in.mode, Mode::Object);
        QCOMPARE(in.query, QStringLiteral("Box.Length"));
        QCOMPARE(in.offset, 0);

        QCOMPARE(QString::fromLatin1(modePrefix(Mode::Command)), QStringLiteral("/cmd "));
    }

    void test_resolveObject()  // NOLINT
    {
        auto owner = doc->getObject("GroupA");
        QVERIFY(owner);
        ObjectMatch m;

        QVERIFY(resolveObject(QStringLiteral("GroupB"), owner, m));
        QVERIFY(m.obj.getObject() == doc->getObject("GroupB"));
        QVERIFY(m.prop == nullptr);

        // by label
        QVERIFY(resolveObject(QStringLiteral("<<Second group>>"), owner, m));
        QVERIFY(m.obj.getObject() == doc->getObject("GroupB"));

        // a property
        QVERIFY(resolveObject(QStringLiteral("GroupB.Label"), owner, m));
        QVERIFY(m.obj.getObject() == doc->getObject("GroupB"));
        QVERIFY(m.prop == &doc->getObject("GroupB")->Label);

        QVERIFY(!resolveObject(QStringLiteral("NoSuchObject"), owner, m));
        QVERIFY(!resolveObject(QStringLiteral("GroupB.NoSuchProperty"), owner, m));
        QVERIFY(!resolveObject(QStringLiteral(""), owner, m));
        QVERIFY(!resolveObject(QStringLiteral("GroupB"), nullptr, m));
    }

    void test_resolveLocalProperty()  // NOLINT
    {
        auto a = doc->getObject("GroupA");
        auto b = doc->getObject("GroupB");
        ObjectMatch m;

        // no locals: '.' is the owner, as in an expression
        QVERIFY(resolveObject(QStringLiteral(".Label"), a, m));
        QVERIFY(m.prop == &a->Label);
        QCOMPARE(m.props.size(), size_t(1));

        // locals given but empty: '.' names nothing
        std::vector<App::DocumentObject*> none;
        QVERIFY(!resolveObject(QStringLiteral(".Label"), a, m, &none));
        // ... while a full path still resolves
        QVERIFY(resolveObject(QStringLiteral("GroupB.Label"), a, m, &none));
        QCOMPARE(m.props.size(), size_t(1));
        // the owner too, by its name; nobody chose it, so a text that names
        // no object is not about it (register 1267)
        for (auto text : {"GroupA.Label", "#GroupA.Label", "<<First group>>.Label"}) {
            QVERIFY2(resolveObject(QString::fromLatin1(text), a, m, &none), text);
            QVERIFY2(m.prop == &a->Label, text);
        }
        for (auto text : {"Label", "#Label", "_self", "<<>>", "$"}) {
            QVERIFY2(!resolveObject(QString::fromLatin1(text), a, m, &none), text);
            QVERIFY2(!m.obj.getObject() && !m.prop && m.props.empty(), text);
        }
        // one selected: such a text is about that one, as it was
        std::vector<App::DocumentObject*> one{a};
        QVERIFY(resolveObject(QStringLiteral("Label"), a, m, &one));
        QVERIFY(m.prop == &a->Label);

        // two locals: the property of both, owner first
        std::vector<App::DocumentObject*> both{a, b};
        QVERIFY(resolveObject(QStringLiteral(".Label"), a, m, &both));
        QVERIFY(m.prop == &a->Label);
        QCOMPARE(m.props.size(), size_t(2));
        QVERIFY(m.props[0] == &a->Label);
        QVERIFY(m.props[1] == &b->Label);

        // a property only the owner has is edited alone
        auto prop = a->addDynamicProperty("App::PropertyInteger", "OnlyA");
        QVERIFY(prop);
        QVERIFY(resolveObject(QStringLiteral(".OnlyA"), a, m, &both));
        QCOMPARE(m.props.size(), size_t(1));
    }

    void test_resolveDocumentMember()  // NOLINT
    {
        auto a = doc->getObject("GroupA");
        ObjectMatch m;

        // '#.' is the owner's document
        QVERIFY(resolveObject(QStringLiteral("#.Comment"), a, m));
        QVERIFY(m.doc == doc);
        QVERIFY(m.prop == &doc->Comment);
        QCOMPARE(m.props.size(), size_t(1));
        QVERIFY(m.obj.getObject() == nullptr);

        // by name and by label
        doc->Label.setValue("Omni test");
        QVERIFY(resolveObject(QStringLiteral("OmniSearchTest#.Comment"), a, m));
        QVERIFY(m.prop == &doc->Comment);
        QVERIFY(resolveObject(QStringLiteral("<<Omni test>>#.Comment"), a, m));
        QVERIFY(m.prop == &doc->Comment);

        // another document, while the owner stays in this one
        auto other = App::GetApplication().newDocument("OmniSearchOther");
        QVERIFY(resolveObject(QStringLiteral("OmniSearchOther#.Comment"), a, m));
        QVERIFY(m.doc == other);
        QVERIFY(m.prop == &other->Comment);
        App::GetApplication().closeDocument(other->getName());

        // '#Obj' is an object of the owner's document
        QVERIFY(resolveObject(QStringLiteral("#GroupB"), a, m));
        QVERIFY(m.obj.getObject() == doc->getObject("GroupB"));
        QVERIFY(m.prop == nullptr);
        QVERIFY(resolveObject(QStringLiteral("#GroupB.Label"), a, m));
        QVERIFY(m.prop == &doc->getObject("GroupB")->Label);

        // misses: no such document, property or view (no Gui here)
        QVERIFY(!resolveObject(QStringLiteral("NoSuchDoc#.Comment"), a, m));
        QVERIFY(!resolveObject(QStringLiteral("#.NoSuchProperty"), a, m));
        QVERIFY(!resolveObject(QStringLiteral("#.ActiveView.DrawStyle"), a, m));
        QVERIFY(!resolveObject(QStringLiteral("#.View1.DrawStyle"), a, m));
        QVERIFY(!resolveObject(QStringLiteral("#"), a, m));
        QVERIFY(!resolveObject(QStringLiteral("#."), a, m));

        // a pseudo property is not a property: "_self" names the object, as
        // in the tree search; ViewObject needs a view provider
        QVERIFY(resolveObject(QStringLiteral("GroupB._self"), a, m));
        QVERIFY(m.prop == nullptr);
        QVERIFY(m.obj.getObject() == doc->getObject("GroupB"));
        QVERIFY(!resolveObject(QStringLiteral("GroupB.ViewObject"), a, m));
        QVERIFY(!resolveObject(QStringLiteral("GroupB.ViewObject.Visibility"), a, m));
    }

    // Asked of a document there is no owner: its first object only stands in
    // for one, and nothing is taken from it that the text does not say
    void test_resolveInDocument()  // NOLINT
    {
        auto a = doc->getObject("GroupA");
        auto b = doc->getObject("GroupB");
        QVERIFY(doc->getObjects().front() == a);
        b->Label.setValue("Rear");
        ObjectMatch m;

        // the first object by its own name, and any other
        for (auto text : {"GroupA", "#GroupA", "OmniSearchTest#GroupA", "<<First group>>", "GroupA."}) {
            QVERIFY2(resolveInDocument(QString::fromLatin1(text), doc, m), text);
            QVERIFY2(m.obj.getObject() == a && !m.prop, text);
        }
        for (auto text : {"GroupB", "#GroupB", "OmniSearchTest#GroupB", "<<Rear>>", "Rear"}) {
            QVERIFY2(resolveInDocument(QString::fromLatin1(text), doc, m), text);
            QVERIFY2(m.obj.getObject() == b && !m.prop, text);
        }
        for (auto text : {"GroupA.Label", "#GroupA.Label", "OmniSearchTest#GroupA.Label",
                          "<<First group>>.Label"}) {
            QVERIFY2(resolveInDocument(QString::fromLatin1(text), doc, m), text);
            QVERIFY2(m.prop == &a->Label, text);
        }
        for (auto text : {"GroupB.Label", "<<Rear>>.Label", "Rear.Label"}) {
            QVERIFY2(resolveInDocument(QString::fromLatin1(text), doc, m), text);
            QVERIFY2(m.prop == &b->Label, text);
        }
        // a leading dot is the first object's member, as the header says
        QVERIFY(resolveInDocument(QStringLiteral(".Label"), doc, m));
        QVERIFY(m.prop == &a->Label);
        QVERIFY(resolveInDocument(QStringLiteral("#.Comment"), doc, m));
        QVERIFY(m.prop == &doc->Comment);

        // these name no object
        for (auto text : {"Label", "#Label", "_self", "<<>>", "<<>>.Label", "$", "$$$$",
                          "OmniSearchTest#<<>>", "OmniSearchTest#Label"}) {
            QVERIFY2(!resolveInDocument(QString::fromLatin1(text), doc, m), text);
            QVERIFY2(!m.obj.getObject() && !m.prop && m.props.empty(), text);
        }

        // an object is not hidden by a property the first one has
        auto c = doc->addObject("App::DocumentObjectGroup", "Label");
        QVERIFY(resolveInDocument(QStringLiteral("Label"), doc, m));
        QVERIFY(m.obj.getObject() == c);
        QVERIFY(!m.prop);
    }

    void test_documentMembers()  // NOLINT
    {
        auto a = doc->getObject("GroupA");
        auto members = documentMembers(QStringLiteral("#."), a);
        QVERIFY(!members.empty());
        bool comment = false;
        for (auto &m : members) {
            QVERIFY(!m.name.endsWith(QLatin1Char('.')));  // no view without a Gui
            if (m.name == QStringLiteral("Comment"))
                comment = true;
        }
        QVERIFY(comment);
        QVERIFY(documentMembers(QStringLiteral("OmniSearchTest#."), a).size() == members.size());
        QVERIFY(documentMembers(QStringLiteral("NoSuchDoc#."), a).empty());
        QVERIFY(documentMembers(QStringLiteral("#.ActiveView."), a).empty());
        QVERIFY(documentMembers(QStringLiteral("#.View1."), a).empty());
        QVERIFY(documentMembers(QStringLiteral("#.Comment"), a).empty());
        QVERIFY(documentMembers(QStringLiteral("GroupB."), a).empty());

        QString head, tail;
        QVERIFY(splitMemberQuery(QStringLiteral("#.Com"), head, tail));
        QCOMPARE(head, QStringLiteral("#."));
        QCOMPARE(tail, QStringLiteral("Com"));
        QVERIFY(splitMemberQuery(QStringLiteral("<<A#B>>#.ActiveView.Draw"), head, tail));
        QCOMPARE(head, QStringLiteral("<<A#B>>#.ActiveView."));
        QCOMPARE(tail, QStringLiteral("Draw"));
        QVERIFY(splitMemberQuery(QStringLiteral("#.View2."), head, tail));
        QCOMPARE(head, QStringLiteral("#.View2."));
        QCOMPARE(tail, QString());
        QVERIFY(splitMemberQuery(QStringLiteral("Doc#."), head, tail));
        QCOMPARE(tail, QString());
        QVERIFY(!splitMemberQuery(QStringLiteral("Doc#Box"), head, tail));
        QVERIFY(!splitMemberQuery(QStringLiteral("#.View2.Placement.Base"), head, tail));
        QVERIFY(!splitMemberQuery(QStringLiteral("Box.Length"), head, tail));
    }

    void test_searchParams()  // NOLINT
    {
        auto hits = searchParams(QStringLiteral("preferences/document checkextension"));
        QCOMPARE(hits.size(), size_t(1));
        QCOMPARE(hits[0].info->name, "CheckExtension");
        QVERIFY(hits[0].value == ParamRegistry::instance().getValue(*hits[0].info));

        QVERIFY(searchParams(QStringLiteral("nothing-matches-this-anywhere")).empty());
        QVERIFY(searchParams(QString()).size() == ParamRegistry::instance().entries().size());
    }

    // The accent colours' defaults are written twice: in ThemeParams, which
    // the omni search and the Theme page show, and as constants of
    // Gui::Application, which the style sheet substitution and the Start
    // page use. They used to be four different answers.
    void test_accentDefaultsAreOne()  // NOLINT
    {
        QCOMPARE(Gui::ThemeParams::defaultThemeAccentColor1(), Gui::Application::DefaultAccentColor1);
        QCOMPARE(Gui::ThemeParams::defaultThemeAccentColor2(), Gui::Application::DefaultAccentColor2);
        QCOMPARE(Gui::ThemeParams::defaultThemeAccentColor3(), Gui::Application::DefaultAccentColor3);
    }

    // As ParamRegistryTest.everySettingIsDocumentedBriefly, with the Gui
    // classes registered: every setting says what it is, in a few lines.
    void test_everySettingIsDocumentedBriefly()  // NOLINT
    {
        const std::size_t maxLength = 400;
        QStringList undocumented;
        QStringList tooLong;
        for (const ParamInfo* info : ParamRegistry::instance().entries()) {
            const std::string doc = info->doc ? info->doc : "";
            if (doc.empty()) {
                undocumented << QString::fromStdString(info->fullName());
            }
            else if (doc.size() > maxLength) {
                tooLong << QStringLiteral("%1 (%2)")
                               .arg(QString::fromStdString(info->fullName()))
                               .arg(doc.size());
            }
        }
        QVERIFY2(undocumented.isEmpty(),
                 qPrintable(QStringLiteral("no documentation: ") + undocumented.join(QStringLiteral(", "))));
        QVERIFY2(tooLong.isEmpty(),
                 qPrintable(QStringLiteral("over %1 characters: ").arg(maxLength)
                            + tooLong.join(QStringLiteral(", "))));
    }

    // As BaseTests.ParamRegistryTestCase.testDocsAreWrittenForUsers, with the
    // Gui classes registered (register 384): a setting's title and doc name no
    // docs or source file, section or register number, C++ scope, function
    // call, test talk or session name.
    void test_docsAreWrittenForUsers()  // NOLINT
    {
        static const std::vector<std::pair<const char*, std::regex>> forbidden {
            {"a docs or source file", std::regex(R"(docs/|\b\w+\.(md|cpp|h)\b)")},
            {"a section number", std::regex(R"(\bsec\.? ?\d)")},
            {"a register or landing number", std::regex(R"(\b(register|landing) \d)")},
            {"a C++ scope", std::regex(R"(::)")},
            {"a function call", std::regex(R"(\b[A-Za-z_]\w*\(\))")},
            {"test talk", std::regex(R"(\bfail-first\b)", std::regex::icase)},
            {"test talk", std::regex(R"(^Test only\b)")},
            {"a session name",
             std::regex(R"(\b(dwin|oplab|g1pro|opwin|dell|mini|occt)\b|\bfcad-)")},
        };
        QStringList bad;
        for (const ParamInfo* info : ParamRegistry::instance().entries()) {
            const std::string path = info->displayPath();
            const std::string doc = info->doc ? info->doc : "";
            const std::string title = info->title ? info->title : "";
            for (const auto& [what, pattern] : forbidden) {
                if (std::regex_search(doc, pattern) || std::regex_search(title, pattern)) {
                    bad << QStringLiteral("%1: not written for users -- it names %2")
                               .arg(QString::fromStdString(path), QLatin1String(what));
                }
            }
        }
        // what the author of a setting this test stops is told to do
        const QString rule = QStringLiteral(
            "A setting's title and doc are read by its user in the preferences, the parameter "
            "editor and the omni search: say what the value does to their model, view or file, "
            "its unit and range, and when to change it. Name no docs or source file, section, "
            "register, class, function or session. A setting only for testing or diagnosis "
            "opens 'For testing: ... Leave it at its default.'");
        QVERIFY2(bad.isEmpty(),
                 qPrintable(bad.join(QStringLiteral("\n")) + QStringLiteral("\n") + rule));
    }

    // As BaseTests' testQuotedSettingTitlesExist, with the Gui classes
    // registered: a doc that names another setting as "the 'Its title'
    // setting" (or "the 'A' and 'B' settings") names a title some setting
    // has; a unit in parentheses at the end of a title may be left out.
    void test_quotedSettingTitlesExist()  // NOLINT
    {
        auto norm = [](std::string title) {
            title = std::regex_replace(title, std::regex(R"(\s*\([^)]*\)\s*$)"), "");
            std::transform(title.begin(), title.end(), title.begin(), [](unsigned char c) {
                return static_cast<char>(std::tolower(c));
            });
            return title;
        };
        std::set<std::string> titles;
        for (const ParamInfo* info : ParamRegistry::instance().entries()) {
            titles.insert(norm(info->title ? info->title : ""));
        }
        const std::regex quoted(R"(((?:'[^']+'(?:, | and | or ))*'[^']+') settings?\b)");
        const std::regex one(R"('([^']+)')");
        QStringList missing;
        for (const ParamInfo* info : ParamRegistry::instance().entries()) {
            const std::string doc = info->doc ? info->doc : "";
            for (auto m = std::sregex_iterator(doc.begin(), doc.end(), quoted);
                 m != std::sregex_iterator();
                 ++m) {
                const std::string list = (*m)[1].str();
                for (auto t = std::sregex_iterator(list.begin(), list.end(), one);
                     t != std::sregex_iterator();
                     ++t) {
                    if (!titles.count(norm((*t)[1].str()))) {
                        missing << QStringLiteral("%1: '%2'")
                                       .arg(QString::fromStdString(info->displayPath()),
                                            QString::fromStdString((*t)[1].str()));
                    }
                }
            }
        }
        QVERIFY2(missing.isEmpty(), qPrintable(missing.join(QStringLiteral("\n"))));
    }

    void test_shortcutsMatch()  // NOLINT
    {
        const auto matches = [](const char *shortcut, const char *query) {
            const auto keys = ParamRegistry::splitKeywords(
                shortcutQuery(QString::fromLatin1(query)).toStdString());
            return matchShortcut(QString::fromLatin1(shortcut), keys);
        };
        QVERIFY(matches("Ctrl+N", "ctrl+n"));
        QVERIFY(matches("V, F", "v,f"));
        QVERIFY(matches("V, F", "v , f"));
        QVERIFY(matches("Ctrl+N", ""));
        QVERIFY(!matches("Ctrl+N", "ctrl+m"));
        QVERIFY(!matches("", ""));
    }

    void test_paramListModelAndFilter()  // NOLINT
    {
        Gui::ParamListModel model;
        QCOMPARE(model.rowCount(), int(ParamRegistry::instance().entries().size()));

        Gui::KeywordFilterModel filter;
        filter.setSourceModel(&model);
        filter.setKeywords(QStringLiteral("Preferences/Document CheckExtension"));
        QCOMPARE(filter.rowCount(), 1);
        auto index = filter.index(0, 0);
        auto info = Gui::ParamListModel::infoOf(index);
        QVERIFY(info);
        QCOMPARE(info->name, "CheckExtension");
        QCOMPARE(index.data(Qt::DisplayRole).toString(), QStringLiteral("Preferences/Document/CheckExtension"));
        QCOMPARE(index.data(ParamPathRole).toString(),
                 QStringLiteral("User parameter:BaseApp/Preferences/Document/CheckExtension"));
        QVERIFY(!index.data(ParamValueRole).toString().isEmpty());

        filter.setKeywords(QString());
        QCOMPARE(filter.rowCount(), model.rowCount());
    }

    // A doc's tooltip, a parameter's row and its editor's tip, as the
    // "/param" completer shows them (register 384): every line of a tip at
    // most some 70 characters wide (Gui::wrapToolTip's bound), the doc's
    // own line breaks read as spaces; the row is the doc's first sentence,
    // whole, not its first line.
    static int tipLimit()
    {
        return 70 * QFontMetrics(QToolTip::font()).horizontalAdvance(QLatin1Char('x'));
    }

    static QString widestLine(const QString& text)
    {
        const QFontMetrics fm(QToolTip::font());
        QString widest;
        for (const QString& line : text.split(QLatin1Char('\n'))) {
            if (fm.horizontalAdvance(line) > fm.horizontalAdvance(widest)) {
                widest = line;
            }
        }
        return widest;
    }

    static QModelIndex rowOf(Gui::ParamListModel& model, const ParamInfo* info)
    {
        for (int row = 0; row < model.rowCount(); ++row) {
            auto index = model.index(row, 0);
            if (Gui::ParamListModel::infoOf(index) == info) {
                return index;
            }
        }
        return {};
    }

    static const ParamInfo* describe(const char* entry, const char* doc)
    {
        App::ParamSpec spec;
        spec.path = "User parameter:BaseApp/Preferences/Document";
        spec.entry = entry;
        spec.type = ParamInfo::Bool;
        spec.defaultValue = "false";
        spec.doc = doc;
        auto& reg = ParamRegistry::instance();
        auto info = reg.find(spec.path.c_str(), entry);
        return info ? info : reg.add(spec);
    }

    void test_docTipsAreWrapped()  // NOLINT
    {
        // one long line, as a property's doc or a rewritten setting's is
        QString longDoc;
        while (longDoc.size() < 390) {
            longDoc +=
                QStringLiteral("the value decides how the view draws a part while it moves ");
        }
        longDoc = longDoc.left(390).trimmed() + QLatin1Char('.');
        auto info = describe("OmniSearchTestLongDoc", qPrintable(longDoc));
        QVERIFY(info);
        Gui::ParamListModel model;
        auto index = rowOf(model, info);
        QVERIFY(index.isValid());
        const QFontMetrics fm(QToolTip::font());
        const QString tip = index.data(Qt::ToolTipRole).toString();
        // the path is the tip's first line and may be longer; the doc is not
        const QString docPart = tip.section(QStringLiteral("\n\n"), 1);
        QVERIFY2(fm.horizontalAdvance(widestLine(docPart)) <= tipLimit(),
                 qPrintable(QStringLiteral("%1 px > %2: %3")
                                .arg(fm.horizontalAdvance(widestLine(docPart)))
                                .arg(tipLimit())
                                .arg(widestLine(docPart))));
        QCOMPARE(QString(docPart).replace(QLatin1Char('\n'), QLatin1Char(' ')), longDoc);

        // the editor the completer opens has the same tip
        QWidget parent;
        std::unique_ptr<QWidget> editor(createParamEditor(*info, &parent));
        QVERIFY(editor);
        QVERIFY2(fm.horizontalAdvance(widestLine(editor->toolTip())) <= tipLimit(),
                 qPrintable(widestLine(editor->toolTip())));

        // a table's hand-broken doc reads as one paragraph: no line ends
        // where the table broke it unless the wrap does
        auto color = ParamRegistry::instance().find("User parameter:BaseApp/Preferences/MainWindow",
                                                    "ColorScheme");
        QVERIFY(color);
        const QString colorTip =
            rowOf(model, color).data(Qt::ToolTipRole).toString().section(QStringLiteral("\n\n"), 1);
        const QString wrapped = Gui::wrapToolTip(
            QString::fromUtf8(color->doc).replace(QLatin1Char('\n'), QLatin1Char(' ')),
            true);
        QCOMPARE(colorTip, wrapped);
    }

    void test_rowIsTheFirstSentence()  // NOLINT
    {
        Gui::ParamListModel model;
        auto color = ParamRegistry::instance().find("User parameter:BaseApp/Preferences/MainWindow",
                                                    "ColorScheme");
        QVERIFY(color);
        const QString row = rowOf(model, color).data(DescriptionRole).toString();
        QVERIFY2(row.endsWith(
                     QStringLiteral("Palette the interface is drawn with: Light, Dark, or empty to "
                                    "follow the desktop.")),
                 qPrintable(row));

        // "e.g. ", "i.e. " and a number such as 0.5 do not end it
        auto abbr = describe("OmniSearchTestAbbreviations",
                             "Step of a drag, e.g. 0.5 mm, i.e. half a millimetre. "
                             "Takes effect at once.");
        model.refresh();
        QCOMPARE(rowOf(model, abbr).data(DescriptionRole).toString(),
                 QStringLiteral("Step of a drag, e.g. 0.5 mm, i.e. half a millimetre."));

        // a very long sentence is cut at a space, and says so
        QString sentence = QStringLiteral("A sentence");
        while (sentence.size() < 200) {
            sentence += QStringLiteral(" that goes on");
        }
        sentence += QStringLiteral(". Second.");
        auto longRow = describe("OmniSearchTestLongSentence", qPrintable(sentence));
        model.refresh();
        const QString cut = rowOf(model, longRow).data(DescriptionRole).toString();
        QVERIFY2(cut.endsWith(QStringLiteral("...")) && cut.size() <= 120, qPrintable(cut));
        QVERIFY(sentence.startsWith(cut.left(cut.size() - 3)));
    }

    // The tree's and the DAG view's tips keep what Gui::wrapToolTip did
    // before register 384: the lines the text came with stay lines.
    void test_treeTipsKeepTheirLines()  // NOLINT
    {
        const QString text = QStringLiteral("Recompute failed\nshort line\nanother");
        QCOMPARE(Gui::wrapToolTip(text, true), text);
        QString longLine;
        while (longLine.size() < 250) {
            longLine += QStringLiteral("word ");
        }
        const QString wrapped =
            Gui::wrapToolTip(QStringLiteral("head\n") + longLine.trimmed(), true);
        QVERIFY(wrapped.startsWith(QStringLiteral("head\n")));
        QVERIFY(wrapped.count(QLatin1Char('\n')) >= 4);
        const QFontMetrics fm(QToolTip::font());
        QVERIFY(fm.horizontalAdvance(widestLine(wrapped)) <= tipLimit());
    }

    void test_createParamEditorByProxy()  // NOLINT
    {
        const char *path = "User parameter:BaseApp/Preferences/OmniSearchTest";
        QWidget parent;

        ParamInfo combo("T", "C", path, "Combo", "Combo", ParamInfo::Int, 1);
        combo.setProxy("ComboBox").setItems({{"Zero", "", nullptr}, {"One", "", nullptr}}, false, false);
        auto w = createParamEditor(combo, &parent);
        auto cb = qobject_cast<Gui::PrefComboBox*>(w);
        QVERIFY(cb);
        QCOMPARE(cb->count(), 2);
        QCOMPARE(cb->entryName(), QByteArray("Combo"));

        ParamInfo spin("T", "C", path, "Spin", "Spin", ParamInfo::Int, 5);
        spin.setProxy("SpinBox").setRange(0, 10, 2, 0);
        w = createParamEditor(spin, &parent);
        auto sb = qobject_cast<Gui::PrefSpinBox*>(w);
        QVERIFY(sb);
        QCOMPARE(sb->maximum(), 10);
        QCOMPARE(sb->singleStep(), 2);

        ParamInfo fspin("T", "C", path, "FSpin", "FSpin", ParamInfo::Float, 0.5);
        fspin.setProxy("SpinBox").setRange(0, 1, 0.1, 2);
        w = createParamEditor(fspin, &parent);
        auto dsb = qobject_cast<Gui::PrefDoubleSpinBox*>(w);
        QVERIFY(dsb);
        QCOMPARE(dsb->decimals(), 2);

        ParamInfo color("T", "C", path, "Color", "Color", ParamInfo::Hex, 0xFF0000FFu);
        color.setProxy("Color").setTransparency(true);
        QVERIFY(qobject_cast<Gui::PrefColorButton*>(createParamEditor(color, &parent)));

        ParamInfo file("T", "C", path, "File", "File", ParamInfo::String, "");
        file.setProxy("File");
        QVERIFY(qobject_cast<Gui::PrefFileChooser*>(createParamEditor(file, &parent)));

        ParamInfo accel("T", "C", path, "Accel", "Accel", ParamInfo::String, "");
        accel.setProxy("ShortcutEdit");
        QVERIFY(qobject_cast<Gui::PrefAccelLineEdit*>(createParamEditor(accel, &parent)));

        ParamInfo pattern("T", "C", path, "Pattern", "Pattern", ParamInfo::Int, 0);
        pattern.setProxy("LinePattern");
        QVERIFY(qobject_cast<Gui::PrefLinePattern*>(createParamEditor(pattern, &parent)));
    }

    void test_createParamEditorByType()  // NOLINT
    {
        const char *path = "User parameter:BaseApp/Preferences/OmniSearchTest";
        QWidget parent;
        auto &reg = ParamRegistry::instance();

        ParamInfo b("T", "C", path, "Flag", "Flag", ParamInfo::Bool, true);
        reg.reset(b);
        auto cb = qobject_cast<Gui::PrefCheckBox*>(createParamEditor(b, &parent));
        QVERIFY(cb);
        QVERIFY(cb->isChecked());
        reg.setValue(b, "false");
        cb = qobject_cast<Gui::PrefCheckBox*>(createParamEditor(b, &parent));
        QVERIFY(cb);
        QVERIFY(!cb->isChecked());
        reg.reset(b);

        ParamInfo i("T", "C", path, "Count", "Count", ParamInfo::Int, -3);
        reg.reset(i);
        auto sb = qobject_cast<Gui::PrefSpinBox*>(createParamEditor(i, &parent));
        QVERIFY(sb);
        QCOMPARE(sb->value(), -3);

        ParamInfo u("T", "C", path, "UCount", "UCount", ParamInfo::UInt, 7u);
        reg.reset(u);
        sb = qobject_cast<Gui::PrefSpinBox*>(createParamEditor(u, &parent));
        QVERIFY(sb);
        QCOMPARE(sb->minimum(), 0);

        // a custom proxy the registry cannot describe falls back to the type
        ParamInfo custom("T", "C", path, "Custom", "Custom", ParamInfo::Float, 1.25);
        custom.setProxy("AnimationCurve");
        reg.reset(custom);
        auto dsb = qobject_cast<Gui::PrefDoubleSpinBox*>(createParamEditor(custom, &parent));
        QVERIFY(dsb);
        QCOMPARE(dsb->value(), 1.25);

        ParamInfo s("T", "C", path, "Name", "Name", ParamInfo::String, "abc");
        reg.reset(s);
        auto le = qobject_cast<Gui::PrefLineEdit*>(createParamEditor(s, &parent));
        QVERIFY(le);
        QCOMPARE(le->text(), QStringLiteral("abc"));

        // an editor saves through the same group the registry reads
        le->setText(QStringLiteral("xyz"));
        le->onSave();
        QVERIFY(reg.getValue(s) == "xyz");
        reg.reset(s);
    }

    // The items last confirmed in the box: the newest first, each once, ten
    // at most, and kept in the user parameters.
    void test_recentItems()  // NOLINT
    {
        auto group = App::GetApplication().GetParameterGroupByPath(
            "User parameter:BaseApp/Preferences/OmniSearch/Recent");
        group->Clear();
        QVERIFY(recentItems().empty());

        addRecentItem(Mode::Command, QStringLiteral("Std_New"));
        addRecentItem(Mode::Param, QStringLiteral("User parameter:BaseApp/Preferences/View/X"));
        addRecentItem(Mode::Object, QStringLiteral("/GroupA.Label"));
        auto items = recentItems();
        QCOMPARE(int(items.size()), 3);
        QCOMPARE(items[0].mode, Mode::Object);
        QCOMPARE(items[0].key, QStringLiteral("/GroupA.Label"));
        QCOMPARE(items[1].mode, Mode::Param);
        QCOMPARE(items[2].mode, Mode::Command);
        QCOMPARE(items[2].key, QStringLiteral("Std_New"));

        // confirmed again: to the front, and there once
        addRecentItem(Mode::Command, QStringLiteral("Std_New"));
        items = recentItems();
        QCOMPARE(int(items.size()), 3);
        QCOMPARE(items[0].key, QStringLiteral("Std_New"));
        QCOMPARE(items[1].key, QStringLiteral("/GroupA.Label"));

        // the same key in another mode is another item
        addRecentItem(Mode::Object, QStringLiteral("Std_New"));
        QCOMPARE(int(recentItems().size()), 4);

        // nothing to keep
        addRecentItem(Mode::Chooser, QStringLiteral("/"));
        addRecentItem(Mode::Command, QString());
        addRecentItem(Mode::Command, QStringLiteral("  "));
        QCOMPARE(int(recentItems().size()), 4);

        // ten at most: the oldest goes
        for (int i = 0; i < MaxRecentItems + 3; ++i)
            addRecentItem(Mode::Command, QStringLiteral("Cmd%1").arg(i));
        items = recentItems();
        QCOMPARE(int(items.size()), MaxRecentItems);
        QCOMPARE(items.front().key, QStringLiteral("Cmd%1").arg(MaxRecentItems + 2));
        QCOMPARE(items.back().key, QStringLiteral("Cmd3"));
        QCOMPARE(int(group->GetASCIIs().size()), MaxRecentItems);

        // what is stored and is no item is passed over
        group->SetASCII("Item0", "nonsense");
        group->SetASCII("Item1", "what:ever");
        QCOMPARE(int(recentItems().size()), MaxRecentItems - 2);
        group->Clear();
    }

private:
    App::Document *doc = nullptr;
};

QTEST_MAIN(testOmniSearch)

#include "OmniSearch.moc"
