// SPDX-License-Identifier: LGPL-2.1-or-later

#include <gtest/gtest.h>

#include <filesystem>
#include <fstream>
#include <string>

#include <App/ProjectFile.h>

#include <src/App/InitApplication.h>
#include <src/TempDirectory.h>

/// A document as the Start page reads it, its label; with a document type
/// declared in front it is one that cannot be read (register 1412)
TEST(ProjectFile, aDocumentTypeIsNotSupported)
{
    tests::initApplication();
    const tests::TempDirectory folder("ProjectFile");
    const auto label = [&folder](const std::string& declared) -> std::string {
        std::ofstream out(std::filesystem::path(folder.string()) / "Document.xml");
        out << "<?xml version=\"1.0\"?>\n" << declared
            << "<Document><Properties Count=\"1\"><Property name=\"Label\">"
               "<String value=\"Some\"/></Property></Properties></Document>";
        out.close();
        App::ProjectFile file(folder.string());
        return file.loadDocument() ? file.getMetadata().label : "not read";
    };
    EXPECT_EQ(label(""), "Some");
    EXPECT_EQ(label("<!DOCTYPE Document [<!ELEMENT Document ANY>]>\n"), "not read");
}
