// SPDX-License-Identifier: LGPL-2.1-or-later

#include "App/MappedName.h"
#include "gtest/gtest.h"

#include <limits>
#include <sstream>

#include <App/DocumentParams.h>
#include <App/StringHasher.h>
#include <App/StringHasherPy.h>
#include <App/StringIDPy.h>
#include <Base/Reader.h>
#include <Base/Writer.h>
#include <src/App/InitApplication.h>

#include <Base/Reader.h>
#include <Base/Writer.h>

#include <QCryptographicHash>
#include <algorithm>
#include <array>
#include <chrono>
#include <iostream>
#include <map>
#include <string>
#include <vector>
#include <sstream>

class StringIDTest: public ::testing::Test
{
protected:
    // void SetUp() override {}
    // void TearDown() override {}

    static App::StringID givenFlaggedStringID(App::StringID::Flag flag)
    {
        const long value {42};
        const QByteArray data {"data", 4};
        return App::StringID {value, data, flag};
    }
};

TEST_F(StringIDTest, stringIDManualConstructionNoFlags)  // NOLINT
{
    // Arrange
    const long expectedValue {42};
    const QByteArray expectedData {"data", 4};

    // Act
    auto id = App::StringID(expectedValue, expectedData);

    // Assert
    EXPECT_EQ(expectedValue, id.value());
    EXPECT_EQ(expectedData, id.data());
    EXPECT_FALSE(id.isBinary());
}

TEST_F(StringIDTest, stringIDManualConstructionWithFlag)  // NOLINT
{
    // Arrange
    const long expectedValue {42};
    const QByteArray expectedData {"data", 4};
    const App::StringID::Flags expectedFlags {App::StringID::Flag::Binary};

    // Act
    auto id = App::StringID(expectedValue, expectedData, expectedFlags);

    // Assert
    EXPECT_EQ(expectedValue, id.value());
    EXPECT_EQ(expectedData, id.data());
    EXPECT_TRUE(id.isBinary());
}

TEST_F(StringIDTest, stringIDDefaultConstruction)  // NOLINT
{
    // Arrange & Act
    auto id = App::StringID();

    // Assert
    EXPECT_EQ(0, id.value());
}

TEST_F(StringIDTest, value)  // NOLINT
{
    // Arrange
    const long expectedValueA {0};
    auto idA = App::StringID(expectedValueA, nullptr);
    const long expectedValueB {42};
    auto idB = App::StringID(expectedValueB, nullptr);
    const long expectedValueC {314159};
    auto idC = App::StringID(expectedValueC, nullptr);

    // Act
    auto valueA = idA.value();
    auto valueB = idB.value();
    auto valueC = idC.value();

    // Assert
    EXPECT_EQ(expectedValueA, valueA);
    EXPECT_EQ(expectedValueB, valueB);
    EXPECT_EQ(expectedValueC, valueC);
}

TEST_F(StringIDTest, relatedIDs)  // NOLINT
{
    // Nothing to test -- relatedIDs are storage-only in this class
}

TEST_F(StringIDTest, isBinary)  // NOLINT
{
    // Arrange
    auto flaggedID = givenFlaggedStringID(App::StringID::Flag::Binary);
    auto controlID = App::StringID {};

    // Act & Assert
    EXPECT_TRUE(flaggedID.isBinary());
    EXPECT_FALSE(controlID.isBinary());
}

TEST_F(StringIDTest, isHashed)  // NOLINT
{
    // Arrange
    auto flaggedID = givenFlaggedStringID(App::StringID::Flag::Hashed);
    auto controlID = App::StringID {};

    // Act & Assert
    EXPECT_TRUE(flaggedID.isHashed());
    EXPECT_FALSE(controlID.isHashed());
}

TEST_F(StringIDTest, isPostfixed)  // NOLINT
{
    // Arrange
    auto flaggedID = givenFlaggedStringID(App::StringID::Flag::Postfixed);
    auto controlID = App::StringID {};

    // Act & Assert
    EXPECT_TRUE(flaggedID.isPostfixed());
    EXPECT_FALSE(controlID.isPostfixed());
}

TEST_F(StringIDTest, isPostfixEncoded)  // NOLINT
{
    // Arrange
    auto flaggedID = givenFlaggedStringID(App::StringID::Flag::PostfixEncoded);
    auto controlID = App::StringID {};

    // Act & Assert
    EXPECT_TRUE(flaggedID.isPostfixEncoded());
    EXPECT_FALSE(controlID.isPostfixEncoded());
}

TEST_F(StringIDTest, isIndexed)  // NOLINT
{
    // Arrange
    auto flaggedID = givenFlaggedStringID(App::StringID::Flag::Indexed);
    auto controlID = App::StringID {};

    // Act & Assert
    EXPECT_TRUE(flaggedID.isIndexed());
    EXPECT_FALSE(controlID.isIndexed());
}

TEST_F(StringIDTest, isPrefixID)  // NOLINT
{
    // Arrange
    auto flaggedID = givenFlaggedStringID(App::StringID::Flag::PrefixID);
    auto controlID = App::StringID {};

    // Act & Assert
    EXPECT_TRUE(flaggedID.isPrefixID());
    EXPECT_FALSE(controlID.isPrefixID());
}

TEST_F(StringIDTest, isPrefixIDIndex)  // NOLINT
{
    // Arrange
    auto flaggedID = givenFlaggedStringID(App::StringID::Flag::PrefixIDIndex);
    auto controlID = App::StringID {};

    // Act & Assert
    EXPECT_TRUE(flaggedID.isPrefixIDIndex());
    EXPECT_FALSE(controlID.isPrefixIDIndex());
}

TEST_F(StringIDTest, isMarked)  // NOLINT
{
    // Arrange
    auto flaggedID = givenFlaggedStringID(App::StringID::Flag::Marked);
    auto controlID = App::StringID {};

    // Act & Assert
    EXPECT_TRUE(flaggedID.isMarked());
    EXPECT_FALSE(controlID.isMarked());
}

TEST_F(StringIDTest, isPersistent)  // NOLINT
{
    // Arrange
    auto flaggedID = givenFlaggedStringID(App::StringID::Flag::Persistent);
    auto controlID = App::StringID {};

    // Act & Assert
    EXPECT_TRUE(flaggedID.isPersistent());
    EXPECT_FALSE(controlID.isPersistent());
}

TEST_F(StringIDTest, isFromSameHasher)  // NOLINT
{
    // Nothing to test except when used by StringHasher
}

TEST_F(StringIDTest, getHasher)  // NOLINT
{
    // Nothing to test except when used by StringHasher
}

TEST_F(StringIDTest, data)  // NOLINT
{
    // Arrange
    QByteArray expectedData {"data", 4};
    auto id = App::StringID(1, expectedData);

    // Act
    auto data = id.data();

    // Assert
    EXPECT_EQ(expectedData, data);
}

TEST_F(StringIDTest, postfix)  // NOLINT
{
    // Nothing to test except when used by StringHasher
}

TEST_F(StringIDTest, getPyObject)  // NOLINT
{
    // Arrange
    Py_Initialize();
    auto id = new App::StringID(1, nullptr);
    id->ref();

    // Act
    Py::Object py(id->getPyObject(), true);
    id->unref();

    // Assert
    EXPECT_TRUE(PyObject_TypeCheck(py.ptr(), &App::StringIDPy::Type));
}

TEST_F(StringIDTest, getPyObjectWithIndex)  // NOLINT
{
    // Arrange
    Py_Initialize();
    auto id = new App::StringID(1, nullptr);
    id->ref();

    // Act
    Py::Object py(id->getPyObjectWithIndex(2), true);
    id->unref();

    // Assert
    ASSERT_TRUE(PyObject_TypeCheck(py.ptr(), &App::StringIDPy::Type));
}

TEST_F(StringIDTest, toStringWithoutIndex)  // NOLINT
{
    // Arrange
    const long bigHex = 0xfcad10;
    auto idA = App::StringID(1, QByteArray {"data", 4});
    auto idB = App::StringID(bigHex, QByteArray {"data", 4});

    // Act
    auto resultA = idA.toString(0);
    auto resultB = idB.toString(0);

    // Assert
    EXPECT_EQ(std::string("#1"), resultA);
    EXPECT_EQ(std::string("#fcad10"), resultB);  // Make sure result is in hex
}

TEST_F(StringIDTest, toStringWithIndex)  // NOLINT
{
    // Arrange
    const long bigHex = 0xfcad10;
    auto id = App::StringID(1, QByteArray {"data", 4});

    // Act
    auto resultA = id.toString(bigHex);
    auto resultB = id.toString(0);

    // Assert
    EXPECT_EQ(std::string("#1:fcad10"), resultA);
    EXPECT_EQ(std::string("#1"), resultB);
}

TEST_F(StringIDTest, fromStringWithEOFAndLengthGood)  // NOLINT
{
    // Arrange
    const std::string testString {"#1:fcad"};

    // Act
    auto result =
        App::StringID::fromString(testString.c_str(), true, static_cast<int>(testString.length()));

    // Assert
    EXPECT_EQ(result.id, 1);
    EXPECT_EQ(result.index, 0xfcad);
}

TEST_F(StringIDTest, fromStringExtraData)  // NOLINT
{
    // Arrange
    const std::string testString {"#1:fcad#2:bad"};

    // Act
    auto trueResult =
        App::StringID::fromString(testString.c_str(), true, static_cast<int>(testString.length()));
    auto falseResult =
        App::StringID::fromString(testString.c_str(), false, static_cast<int>(testString.length()));

    // Assert
    EXPECT_EQ(trueResult.id, -1);
    EXPECT_EQ(falseResult.id, 1);
}

TEST_F(StringIDTest, fromStringLengthUnspecified)  // NOLINT
{
    // Arrange
    const std::string testString {"#1:fcad#2:bad"};

    // Act
    auto trueResult = App::StringID::fromString(testString.c_str(), true);
    auto falseResult = App::StringID::fromString(testString.c_str(), false);

    // Assert
    EXPECT_EQ(trueResult.id, -1);
    EXPECT_EQ(falseResult.id, 1);
}

TEST_F(StringIDTest, fromStringShorterLength)  // NOLINT
{
    // Arrange
    const int dataLength {7};
    const std::string testString {"#1:fcad#2:bad"};

    // Act
    auto trueResult = App::StringID::fromString(testString.c_str(), true, dataLength);
    auto falseResult = App::StringID::fromString(testString.c_str(), false, dataLength);

    // Assert
    EXPECT_EQ(trueResult.id, 1);
    EXPECT_EQ(falseResult.id, 1);
}

TEST_F(StringIDTest, fromStringNoHashtag)  // NOLINT
{
    // Arrange
    const std::string testString {"1:fcad"};

    // Act
    auto result = App::StringID::fromString(testString.c_str(), true);

    // Assert
    EXPECT_EQ(result.id, -1);
}

TEST_F(StringIDTest, fromStringNotHex)  // NOLINT
{
    // Arrange
    const std::string testStringA {"1:freecad"};
    const std::string testStringB {"zoink:2"};

    // Act
    auto resultA = App::StringID::fromString(testStringA.c_str(), false);
    auto resultB = App::StringID::fromString(testStringB.c_str(), false);

    // Assert
    EXPECT_EQ(resultA.id, -1);
    EXPECT_EQ(resultB.id, -1);
}

TEST_F(StringIDTest, fromStringQByteArray)  // NOLINT
{
    // Arrange
    const QByteArray testString {"#1:fcad", 7};

    // Act
    auto result = App::StringID::fromString(testString, true);

    // Assert
    EXPECT_EQ(result.id, 1);
    EXPECT_EQ(result.index, 0xfcad);
}

TEST_F(StringIDTest, dataToTextHashed)  // NOLINT
{
    // Arrange
    QByteArray buffer {"120ca87015d849dbea060eaf2295fcc4ee981427", 40};  // NOLINT
    auto id = App::StringID(1, buffer, App::StringID::Flag::Hashed);

    // Act
    auto result = id.dataToText(0);

    // Assert
    EXPECT_EQ(result, buffer.toBase64().constData());
}

TEST_F(StringIDTest, dataToTextBinary)  // NOLINT
{
    // Arrange
    QByteArray buffer {"120ca87015d849dbea060eaf2295fcc4ee981427", 40};  // NOLINT
    auto id = App::StringID(1, buffer, App::StringID::Flag::Binary);

    // Act
    auto result = id.dataToText(0);

    // Assert
    EXPECT_EQ(result, buffer.toBase64().constData());
}

TEST_F(StringIDTest, dataToTextNoIndex)  // NOLINT
{
    // Arrange
    QByteArray data {"data", 4};
    auto id = App::StringID(1, data);

    // Act
    auto result = id.dataToText(0);

    // Assert
    EXPECT_EQ(result, "data");
}

TEST_F(StringIDTest, dataToTextWithIndex)  // NOLINT
{
    // Arrange
    QByteArray data {"data", 4};
    auto id = App::StringID(1, data);

    // Act
    auto resultA = id.dataToText(1);
    auto resultB = id.dataToText(1024);  // NOLINT

    // Assert
    EXPECT_EQ(resultA, "data1");
    EXPECT_EQ(resultB, "data1024");  // Not hex!
}

TEST_F(StringIDTest, dataToTextWithPostfix)  // NOLINT
{
    // Arrange
    QByteArray data {"data", 4};
    QByteArray postfix {"postfix", 7};  // NOLINT
    auto id = App::StringID(1, data);
    id.setPostfix(postfix);

    // Act
    auto result = id.dataToText(1);

    // Assert
    EXPECT_EQ(result, "data1postfix");
}

TEST_F(StringIDTest, dataToBytesNoIndex)  // NOLINT
{
    // Arrange
    QByteArray data {"data", 4};
    auto id = App::StringID(1, data);

    // Act
    auto result = id.dataToBytes();

    // Assert
    EXPECT_EQ(data, result);
}

TEST_F(StringIDTest, dataToBytesWithIndex)  // NOLINT
{
    // Arrange
    QByteArray data {"data", 4};
    const int index {1234};
    auto id = App::StringID(1, data);

    // Act
    auto result = id.dataToBytes(index);

    // Assert
    EXPECT_EQ(data + QByteArray::number(index), result);
}

TEST_F(StringIDTest, dataToBytesWithPostfix)  // NOLINT
{
    // Arrange
    QByteArray data {"data", 4};
    QByteArray postfix {"postfix", 7};  // NOLINT
    auto id = App::StringID(1, data);
    id.setPostfix(postfix);

    // Act
    auto result = id.dataToBytes();

    // Assert
    EXPECT_EQ(data + postfix, result);
}

TEST_F(StringIDTest, dataToBytesWithIndexAndPostfix)  // NOLINT
{
    // Arrange
    QByteArray data {"data", 4};
    QByteArray postfix {"postfix", 7};  // NOLINT
    const int index {1234};
    auto id = App::StringID(1, data);
    id.setPostfix(postfix);

    // Act
    auto result = id.dataToBytes(index);

    // Assert
    EXPECT_EQ(data + QByteArray::number(index) + postfix, result);
}

TEST_F(StringIDTest, mark)  // NOLINT
{
    // Arrange
    QByteArray data {"data", 4};
    auto id = App::StringID(1, data);
    ASSERT_FALSE(id.isMarked());

    // Act
    id.mark();

    // Assert
    EXPECT_TRUE(id.isMarked());
}

TEST_F(StringIDTest, setPersistent)  // NOLINT
{
    // Arrange
    QByteArray data {"data", 4};
    auto id = App::StringID(1, data);
    ASSERT_FALSE(id.isPersistent());

    // Act
    id.setPersistent(true);

    // Assert
    EXPECT_TRUE(id.isPersistent());
}

TEST_F(StringIDTest, operatorLessThan)  // NOLINT
{
    // Can't test without a _hasher
}

TEST_F(StringIDTest, compare)  // NOLINT
{
    // Can't test without a _hasher
}

TEST_F(StringIDTest, IndexIDBooleanConversion)  // NOLINT
{
    // Arrange
    const long id {42};
    const int index {123};
    App::StringID::IndexID indexIdTrue {id, index};
    App::StringID::IndexID indexIdFalse {0, index};

    // Act & Assert
    EXPECT_TRUE(indexIdTrue);
    EXPECT_FALSE(indexIdFalse);
}

TEST_F(StringIDTest, IndexIDStreamInsertionOperator)  // NOLINT
{
    // Arrange
    const long id {42};
    const int index {123};
    App::StringID::IndexID indexIdNonZero {id, index};
    App::StringID::IndexID indexIdZero {id, 0};
    std::ostringstream stream;

    // Act
    stream << indexIdNonZero << " " << indexIdZero;

    // Assert
    EXPECT_EQ("42:123 42", stream.str());
}


class StringIDRefTest: public ::testing::Test
{
protected:
    // void SetUp() override {}
    // void TearDown() override {}

    App::StringID* createStringID() const
    {
        return new App::StringID {_id, _data};
    }

private:
    QByteArray _data {"data", 4};
    int _id {1};
};


TEST_F(StringIDRefTest, defaultConstructor)  // NOLINT
{
    // Arrange & Act
    auto idRef = App::StringIDRef();

    // Assert
    EXPECT_FALSE(idRef);
}

TEST_F(StringIDRefTest, constructFromNewStringID)  // NOLINT
{
    // Arrange & Act
    auto idRef = App::StringIDRef(createStringID());

    // Assert
    EXPECT_TRUE(idRef);
    EXPECT_EQ(1, idRef.getRefCount());

    // NOTE: the dynamically-allocated StringID is automatically deallocated by the StringIDRef
    // when its destructor is called (upon exit from this test function).
}

TEST_F(StringIDRefTest, constructFromStringIDAndIndex)  // NOLINT
{
    // Arrange
    const int index {42};

    // Act
    auto idRef = App::StringIDRef(createStringID(), index);

    // Assert
    EXPECT_TRUE(idRef);
    EXPECT_EQ(1, idRef.getRefCount());
    EXPECT_EQ(index, idRef.getIndex());

    // NOTE: the dynamically-allocated StringID is automatically deallocated by the StringIDRef
    // when its destructor is called (upon exit from this test function).
}

TEST_F(StringIDRefTest, copyConstructor)  // NOLINT
{
    // Arrange
    const int index {42};
    auto idRef = App::StringIDRef(createStringID(), index);

    // Act
    auto newIdRef = App::StringIDRef(idRef);

    // Assert
    EXPECT_TRUE(newIdRef);
    EXPECT_EQ(2, newIdRef.getRefCount());
    EXPECT_EQ(index, idRef.getIndex());
    EXPECT_EQ(index, newIdRef.getIndex());
}

TEST_F(StringIDRefTest, copyConstructorWithIndex)  // NOLINT
{
    // Arrange
    const int index {42};
    const int otherIndex {12345};
    auto idRef = App::StringIDRef(createStringID(), index);

    // Act
    auto newIdRef = App::StringIDRef(idRef, otherIndex);

    // Assert
    EXPECT_TRUE(newIdRef);
    EXPECT_EQ(2, newIdRef.getRefCount());
    EXPECT_EQ(index, idRef.getIndex());
    EXPECT_EQ(otherIndex, newIdRef.getIndex());
}

TEST_F(StringIDRefTest, moveConstructor)  // NOLINT
{
    // Arrange
    auto idRef = App::StringIDRef(createStringID());

    // Act
    auto newIdRef = App::StringIDRef(std::move(idRef));

    // Assert
    EXPECT_EQ(1, newIdRef.getRefCount());
}

TEST_F(StringIDRefTest, destructor)  // NOLINT
{
    // Arrange
    auto idRef = App::StringIDRef(createStringID());

    {
        auto newIdRef = App::StringIDRef(idRef);
        ASSERT_EQ(2, idRef.getRefCount());  // Verify the test setup

        // Act
        // The scope ends, causing newIdRef destructor execution
    }

    // Assert
    EXPECT_EQ(1, idRef.getRefCount());
}

TEST_F(StringIDRefTest, reset)  // NOLINT
{
    // Arrange
    auto idRef = App::StringIDRef(createStringID());

    // Act
    idRef.reset();

    // Assert
    EXPECT_FALSE(idRef);
}

TEST_F(StringIDRefTest, resetWithStringID)  // NOLINT
{
    // Arrange
    const int index {42};
    auto idRef = App::StringIDRef(createStringID(), index);

    // Act
    idRef.reset(createStringID());

    // Assert
    EXPECT_TRUE(idRef);
    EXPECT_NE(index, idRef.getIndex());
}

TEST_F(StringIDRefTest, resetWithStringIDAndIndex)  // NOLINT
{
    // Arrange
    const int indexA {42};
    const int indexB {12345};
    auto idRef = App::StringIDRef(createStringID(), indexA);

    // Act
    idRef.reset(createStringID(), indexB);

    // Assert
    EXPECT_TRUE(idRef);
    EXPECT_EQ(indexB, idRef.getIndex());
}

TEST_F(StringIDRefTest, swap)  // NOLINT
{
    // Arrange
    const int indexA {42};
    const int indexB {12345};
    auto idRefA = App::StringIDRef(createStringID(), indexA);
    auto idRefB = App::StringIDRef(createStringID(), indexB);

    // Act
    idRefA.swap(idRefB);

    // Assert
    EXPECT_EQ(indexB, idRefA.getIndex());
    EXPECT_EQ(indexA, idRefB.getIndex());
}

#if defined(__clang__)
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wself-assign-overloaded"
#endif

TEST_F(StringIDRefTest, assignmentFromSelf)  // NOLINT
{
    // Arrange
    auto idRef = App::StringIDRef(createStringID());

    // Act
    idRef = idRef;

    // Assert
    EXPECT_EQ(1, idRef.getRefCount());
}

#if defined(__clang__)
#pragma clang diagnostic pop
#endif

TEST_F(StringIDRefTest, assignmentToEmptyFromStringID)  // NOLINT
{
    // Arrange
    Py_Initialize();
    auto idRef = App::StringIDRef();
    ASSERT_FALSE(idRef);  // Verify setup

    // Act
    idRef = createStringID();

    // Assert
    EXPECT_TRUE(idRef);
}

TEST_F(StringIDRefTest, assignmentFromStringIDRef)  // NOLINT
{
    // Arrange
    auto firstIdRef = App::StringIDRef(createStringID());
    auto firstIdRefExtra = firstIdRef;
    auto secondIdRef = App::StringIDRef(createStringID());

    // Act
    firstIdRef = secondIdRef;

    // Assert
    EXPECT_EQ(2, secondIdRef.getRefCount());
    EXPECT_EQ(2, firstIdRef.getRefCount());
    EXPECT_EQ(1, firstIdRefExtra.getRefCount());
}

TEST_F(StringIDRefTest, moveAssignmentFromStringIDRef)  // NOLINT
{
    auto emptyIdRef = App::StringIDRef();
    auto goodIdRef = App::StringIDRef(createStringID());
    ASSERT_FALSE(emptyIdRef);  // Verify setup

    // Act
    emptyIdRef = std::move(goodIdRef);

    // Assert
    EXPECT_TRUE(emptyIdRef);
    EXPECT_EQ(1, emptyIdRef.getRefCount());
}

TEST_F(StringIDRefTest, operatorLess)  // NOLINT
{
    // Arrange
    auto emptySIDA = App::StringIDRef();
    auto emptySIDB = App::StringIDRef();
    auto lowID = App::StringIDRef(new App::StringID {1, nullptr});
    auto highID = App::StringIDRef(new App::StringID {2, nullptr});

    // Act & Assert
    EXPECT_FALSE(emptySIDA < emptySIDB);
    EXPECT_FALSE(emptySIDB < emptySIDA);
    EXPECT_TRUE(emptySIDA < lowID);
    EXPECT_TRUE(emptySIDA < highID);
    EXPECT_TRUE(lowID < highID);
    EXPECT_FALSE(highID < lowID);

    // NOTE: Cannot test the impact of hasher without a StringHasher
}

TEST_F(StringIDRefTest, operatorEquality)  // NOLINT
{
    // Arrange
    auto emptySIDA = App::StringIDRef();
    auto emptySIDB = App::StringIDRef();
    auto nonEmptyA = App::StringIDRef(new App::StringID {1, nullptr});
    auto nonEmptyB = App::StringIDRef(new App::StringID {1, nullptr});
    auto nonEmptyOther = App::StringIDRef(new App::StringID {2, nullptr});

    // Act & Assert
    EXPECT_TRUE(emptySIDA == emptySIDB);
    EXPECT_TRUE(nonEmptyA == nonEmptyB);
    EXPECT_FALSE(emptySIDA == nonEmptyA);
    EXPECT_FALSE(nonEmptyA == nonEmptyOther);
}

TEST_F(StringIDRefTest, operatorInequality)  // NOLINT
{
    // Arrange
    auto emptySIDA = App::StringIDRef();
    auto emptySIDB = App::StringIDRef();
    auto nonEmptyA = App::StringIDRef(new App::StringID {1, nullptr});
    auto nonEmptyB = App::StringIDRef(new App::StringID {1, nullptr});
    auto nonEmptyOther = App::StringIDRef(new App::StringID {2, nullptr});

    // Act & Assert
    EXPECT_FALSE(emptySIDA != emptySIDB);
    EXPECT_FALSE(nonEmptyA != nonEmptyB);
    EXPECT_TRUE(emptySIDA != nonEmptyA);
    EXPECT_TRUE(nonEmptyA != nonEmptyOther);
}

TEST_F(StringIDRefTest, booleanConversion)  // NOLINT
{
    // Arrange
    auto emptySID = App::StringIDRef();
    auto nonEmpty = App::StringIDRef(new App::StringID {1, nullptr});

    // Act & Assert
    EXPECT_FALSE(emptySID);
    EXPECT_TRUE(nonEmpty);
}

TEST_F(StringIDRefTest, getRefCount)  // NOLINT
{
    // Arrange
    auto stringID = createStringID();
    auto stringIDRef = App::StringIDRef(stringID);

    // Act
    auto firstCount = stringIDRef.getRefCount();
    auto stringIDRef2 = App::StringIDRef(stringID);
    auto secondCount = stringIDRef.getRefCount();

    // Assert
    EXPECT_EQ(1, firstCount);
    EXPECT_EQ(2, secondCount);
}

TEST_F(StringIDRefTest, toString)  // NOLINT
{
    // Arrange
    auto emptySID = App::StringIDRef();
    auto nonEmpty = App::StringIDRef(createStringID());

    // Act
    auto empty = emptySID.toString();
    auto nonempty = nonEmpty.toString();

    // Assert
    // Only confirm that the function call is passed along: the real test is in the StringID class
    EXPECT_TRUE(empty.empty());
    EXPECT_FALSE(nonempty.empty());
}

TEST_F(StringIDRefTest, dataToText)  // NOLINT
{
    // Arrange
    auto emptySID = App::StringIDRef();
    auto nonEmpty = App::StringIDRef(createStringID());

    // Act
    auto empty = emptySID.dataToText();
    auto nonempty = nonEmpty.dataToText();

    // Assert
    // Only confirm that the function call is passed along: the real test is in the StringID class
    EXPECT_TRUE(empty.empty());
    EXPECT_FALSE(nonempty.empty());
}

TEST_F(StringIDRefTest, constData)  // NOLINT
{
    // Arrange
    auto sid = App::StringIDRef(createStringID());

    // Act
    auto constData = sid.constData();

    // Assert
    ASSERT_NE(constData, nullptr);
    EXPECT_STREQ(constData, "data");
}

TEST_F(StringIDRefTest, deref)  // NOLINT
{
    // Arrange
    auto sid = createStringID();
    auto ref = App::StringIDRef(sid);

    // Act & Assert
    EXPECT_EQ(sid, &(ref.deref()));
}

TEST_F(StringIDRefTest, value)  // NOLINT
{
    // Arrange
    auto empty = App::StringIDRef();
    auto nonEmpty = App::StringIDRef(createStringID());

    // Act
    auto emptyValue = empty.value();
    auto nonEmptyValue = nonEmpty.value();

    // Assert
    EXPECT_EQ(0, emptyValue);
    EXPECT_NE(0, nonEmptyValue);
}

TEST_F(StringIDRefTest, relatedIDs)  // NOLINT
{
    // Nothing to test without a StringHasher
}

TEST_F(StringIDRefTest, isBinary)  // NOLINT
{
    // Arrange
    auto nothing = App::StringIDRef();
    auto binary = App::StringIDRef(new App::StringID {1, nullptr, App::StringID::Flag::Binary});
    auto nonBinary = App::StringIDRef(new App::StringID {1, nullptr, App::StringID::Flag::None});

    // Act & Assert
    EXPECT_FALSE(nothing.isBinary());
    EXPECT_TRUE(binary.isBinary());
    EXPECT_FALSE(nonBinary.isBinary());
}

TEST_F(StringIDRefTest, isHashed)  // NOLINT
{
    // Arrange
    auto nothing = App::StringIDRef();
    auto hashed = App::StringIDRef(new App::StringID {1, nullptr, App::StringID::Flag::Hashed});
    auto nonHashed = App::StringIDRef(new App::StringID {1, nullptr, App::StringID::Flag::None});

    // Act & Assert
    EXPECT_FALSE(nothing.isHashed());
    EXPECT_TRUE(hashed.isHashed());
    EXPECT_FALSE(nonHashed.isHashed());
}

TEST_F(StringIDRefTest, toBytes)  // NOLINT
{
    // Arrange
    QByteArray byteStorage;
    auto ref = App::StringIDRef(createStringID());

    // Act
    ref.toBytes(byteStorage);

    // Assert
    EXPECT_FALSE(byteStorage.isNull());
}

TEST_F(StringIDRefTest, getPyObject)  // NOLINT
{
    // Arrange
    auto ref = App::StringIDRef(createStringID());
    auto empty = App::StringIDRef();

    // Act
    Py::Object pyObject(ref.getPyObject(), true);
    Py::Object none(empty.getPyObject(), true);

    // Assert
    EXPECT_TRUE(PyObject_TypeCheck(pyObject.ptr(), &App::StringIDPy::Type));
    EXPECT_EQ(none.ptr(), Py_None);
}

TEST_F(StringIDRefTest, mark)  // NOLINT
{
    // Arrange
    auto ref = App::StringIDRef(createStringID());
    ASSERT_FALSE(ref.isMarked());

    // Act
    ref.mark();

    // Assert
    EXPECT_TRUE(ref.isMarked());
}

TEST_F(StringIDRefTest, isMarked)  // NOLINT
{
    // Arrange
    auto marked = App::StringIDRef(new App::StringID(1, nullptr, App::StringID::Flag::Marked));
    auto notMarked = App::StringIDRef(createStringID());

    // Act & Assert
    EXPECT_TRUE(marked.isMarked());
    EXPECT_FALSE(notMarked.isMarked());
}

TEST_F(StringIDRefTest, isFromSameHasher)  // NOLINT
{
    // Nothing to test, requires a StringHasher
}

TEST_F(StringIDRefTest, getHasher)  // NOLINT
{
    // Nothing to test, requires a StringHasher
}

TEST_F(StringIDRefTest, setPersistent)  // NOLINT
{
    // Arrange
    auto persistent = App::StringIDRef(createStringID());
    ASSERT_FALSE(persistent.deref().isPersistent());

    // Act
    persistent.setPersistent(true);

    // Assert
    ASSERT_TRUE(persistent.deref().isPersistent());
}


class StringHasherTest: public ::testing::Test
{
protected:
    // getID() reads DocumentParams, which needs the application: without
    // this a suite run on its own crashed on a null Application.
    static void SetUpTestSuite()
    {
        tests::initApplication();
    }

    void SetUp() override
    {
        Py_Initialize();
        _hasher = Base::Reference<App::StringHasher>(new App::StringHasher);
    }

    void TearDown() override
    {
        _hasher->clear();
    }

    Base::Reference<App::StringHasher> Hasher()
    {
        return _hasher;
    }

    static Data::MappedName givenMappedName(const char* name, const char* postfix = nullptr)
    {
        QByteArray expectedPrefix {name, static_cast<int>(std::strlen(name))};
        Data::MappedName mappedName(expectedPrefix);
        if (postfix) {
            QByteArray expectedPostfix {postfix, static_cast<int>(std::strlen(postfix))};
            Data::MappedName mappedNameA(mappedName, expectedPostfix.data());
            return mappedNameA;
        }
        return mappedName;
    }

    /// Put a couple of things into the hash table: at the end of this call the size of the table
    /// is 2, one postfix string and one prefix+postfix combination.
    App::StringIDRef givenSomeHashedValues()
    {
        const std::string prefix {"Test1"};
        const std::string postfix {";:M;FUS;:Hb:7,F"};
        auto mappedName = givenMappedName(prefix.c_str(), postfix.c_str());
        QVector<App::StringIDRef> sids;
        auto ID = Hasher()->getID(mappedName, sids);
        ID.mark();  // count(), and so getMemSize(), include only marked entries
        return ID;
    }

private:
    Base::Reference<App::StringHasher> _hasher;
};

TEST_F(StringHasherTest, defaultConstructor)  // NOLINT
{
    // Arrange
    // Done in Setup()

    // Act
    // Done in Setup()

    // Assert
    EXPECT_EQ(0, Hasher()->size());
}

TEST_F(StringHasherTest, getMemSize)  // NOLINT
{
    // Arrange
    givenSomeHashedValues();

    // Act
    auto result = Hasher()->getMemSize();

    // Assert
    // getMemSize is advisory only, so the only thing we can confidently assert is that it is larger
    // than the number of values in the hash table.
    EXPECT_LT(Hasher()->size(), result);
}

namespace
{
/// A hasher holding one element name with a trailing index, hashed in the
/// given mode and marked so that it is saved
Base::Reference<App::StringHasher> givenIndexableName(bool indexedNames)
{
    Base::Reference<App::StringHasher> hasher(new App::StringHasher);
    hasher->setIndexedNames(indexedNames);
    Data::MappedName name(Data::MappedName("Face3"), ";:M;FUS;:Hb:7,F");
    QVector<App::StringIDRef> sids;
    hasher->getID(name, sids).mark();
    return hasher;
}

std::string saveHasher(const App::StringHasher& hasher)
{
    Base::StringWriter writer;
    hasher.Save(writer);
    return writer.getString();
}

/// What a document saved before the mode was stored has
std::string withoutMode(std::string xml)
{
    for (const char* attr : {" indexed=\"0\"", " indexed=\"1\""}) {
        auto pos = xml.find(attr);
        if (pos != std::string::npos) {
            xml.erase(pos, std::strlen(attr));
        }
    }
    return xml;
}

Base::Reference<App::StringHasher> restoreHasher(const std::string& xml)
{
    std::istringstream stream(R"(<?xml version="1.0" encoding="UTF-8"?><document>)" + xml
                              + "</document>");
    Base::XMLReader reader("Document.xml", stream);
    Base::Reference<App::StringHasher> hasher(new App::StringHasher);
    hasher->Restore(reader);
    return hasher;
}
}  // namespace

TEST_F(StringHasherTest, indexedNamesSplitTheTrailingIndex)  // NOLINT
{
    // Arrange
    Data::MappedName name(Data::MappedName("Face3"), ";:M;FUS;:Hb:7,F");
    QVector<App::StringIDRef> sids;
    Base::Reference<App::StringHasher> whole(new App::StringHasher);
    whole->setIndexedNames(false);
    Hasher()->setIndexedNames(true);

    // Act
    auto indexedID = Hasher()->getID(name, sids);
    auto wholeID = whole->getID(name, sids);

    // Assert: upstream's encoding, "Face" plus index 3, against the whole
    // name; the same name either way
    EXPECT_TRUE(indexedID.deref().isIndexed());
    EXPECT_EQ(3, indexedID.getIndex());
    EXPECT_FALSE(wholeID.deref().isIndexed());
    EXPECT_EQ(indexedID.dataToText(), wholeID.dataToText());
    whole->clear();
}

TEST_F(StringHasherTest, indexedNamesLeaveAStringIdWhole)  // NOLINT
{
    // Arrange: a name built on a string id, as a binder's name of an element
    // taken from another document is. Its digits are no element index.
    Data::MappedName name(Data::MappedName("#22"), ";:X;BND:0:0;:H1f4:b,F");
    QVector<App::StringIDRef> sids;
    Hasher()->setIndexedNames(true);

    // Act
    auto first = Hasher()->getID(name, sids);
    auto again = Hasher()->getID(name, sids);

    // Assert: unindexed, and the same name when asked again -- it was "#N:16"
    // the first time and "#N" after, so a recompute renamed the element
    EXPECT_EQ(0, first.getIndex());
    EXPECT_EQ(first.toString(), again.toString());
}

namespace
{
/// The indexes of register 1024: below ten, where hex and decimal part, and
/// where the decimal of one is the hex of another (16 and 0x10, 18 and 0x12)
const std::array<int, 6> readBackIndexes {9, 10, 15, 16, 18, 255};

/// "Face<index>" and a postfix: in a table that indexes names, the string
/// "Face" and the number
Data::MappedName faceName(int index)
{
    const std::string face = "Face" + std::to_string(index);
    return Data::MappedName(Data::MappedName(face.c_str()), ";:M;FUS;:Hb:7,F");
}

std::string bytesOf(const App::StringIDRef& sid)
{
    QByteArray bytes;
    sid.toBytes(bytes);
    return {bytes.constData(), static_cast<std::size_t>(bytes.size())};
}
}  // namespace

TEST_F(StringHasherTest, anElementIndexReadsBackInDecimal)  // NOLINT
{
    // Arrange
    Hasher()->setIndexedNames(true);

    for (int index : readBackIndexes) {
        // Act
        const Data::MappedName name = faceName(index);
        QVector<App::StringIDRef> sids;
        auto sid = Hasher()->getID(name, sids);

        // Assert: "Face" + 12 is "Face12", the element's own number
        ASSERT_TRUE(sid.deref().isIndexed()) << index;
        EXPECT_EQ(index, sid.getIndex());
        EXPECT_EQ(name.toString(), sid.dataToText()) << index;
        EXPECT_EQ(name.toString(), bytesOf(sid)) << index;
    }
}

TEST_F(StringHasherTest, aNameBuiltOnAnIndexedIdReadsBackAsWritten)  // NOLINT
{
    // Arrange: the name a later step gives an element -- the id of the name
    // it had, with its number as that name spells it ("#1a:c", hex), and a
    // postfix. The table keeps "#1a:" and the number beside it.
    Hasher()->setIndexedNames(true);

    for (int index : readBackIndexes) {
        QVector<App::StringIDRef> sids;
        auto first = Hasher()->getID(faceName(index), sids);
        const Data::MappedName built(Data::MappedName(first.toString().c_str()), ";:Hc,F");
        QVector<App::StringIDRef> held {first};

        // Act
        auto second = Hasher()->getID(built, held);

        // Assert: read back it is the name that was hashed, by either
        // function and by the way an element's history reads it. It was
        // "#1a:12" for "#1a:c": the number in decimal, which is the name of
        // the eighteenth (register 1024).
        ASSERT_TRUE(second.deref().isPrefixIDIndex()) << index;
        EXPECT_EQ(index, second.getIndex());
        EXPECT_EQ(built.toString(), second.dataToText()) << index;
        EXPECT_EQ(built.toString(), bytesOf(second)) << index;
        const Data::MappedName hashed(second.toString().c_str());
        EXPECT_EQ(built.toString(), hashed.dehashElementName(Hasher()).toString()) << index;
    }
}

TEST_F(StringHasherTest, aNameBuiltOnAnIdNotHeldReadsBackAsWritten)  // NOLINT
{
    // Arrange: the same where the name comes without the string it is built
    // on among those it holds. The number is still taken off, with no flag
    // to say so.
    Hasher()->setIndexedNames(true);

    for (int index : readBackIndexes) {
        QVector<App::StringIDRef> sids;
        auto first = Hasher()->getID(faceName(index), sids);
        const Data::MappedName built(Data::MappedName(first.toString().c_str()), ";:Hd,F");
        QVector<App::StringIDRef> none;

        // Act
        auto second = Hasher()->getID(built, none);

        // Assert
        EXPECT_EQ(index, second.getIndex());
        EXPECT_EQ(built.toString(), second.dataToText()) << index;
        EXPECT_EQ(built.toString(), bytesOf(second)) << index;
    }
}

TEST_F(StringHasherTest, aNameBuiltOnAnIndexedIdReadsBackFromAFile)  // NOLINT
{
    // Arrange: such names in a table that is saved and read again
    Hasher()->setIndexedNames(true);
    std::map<std::string, std::string> written;  // the hashed name, what it was made of
    for (int index : readBackIndexes) {
        QVector<App::StringIDRef> sids;
        auto first = Hasher()->getID(faceName(index), sids);
        const Data::MappedName built(Data::MappedName(first.toString().c_str()), ";:Hc,F");
        QVector<App::StringIDRef> held {first};
        auto second = Hasher()->getID(built, held);
        second.mark();
        // What the name is made of, down to its text: the ids are the
        // table's and need not be the same in the one read back
        written[second.toString()] = faceName(index).toString() + ";:Hc,F";
    }

    // Act
    auto back = restoreHasher(saveHasher(*Hasher()));

    // Assert: each name read back in the table that was read is built on a
    // name that reads "Face<index>" there
    ASSERT_FALSE(written.empty());
    for (const auto& [hashed, text] : written) {
        const Data::MappedName name(hashed.c_str());
        const Data::MappedName once = name.dehashElementName(back);
        ASSERT_NE(name.toString(), once.toString()) << hashed;
        int len = 0;
        ASSERT_GE(once.findTagInElementName(nullptr, &len), 0) << once.toString();
        const Data::MappedName twice = Data::MappedName(once, 0, len).dehashElementName(back);
        EXPECT_EQ(text, twice.toString() + once.toString(len)) << hashed;
    }
    back->clear();
}

TEST_F(StringHasherTest, Save)  // NOLINT
{
    // Arrange
    auto indexed = givenIndexableName(true);
    auto whole = givenIndexableName(false);

    // Act
    auto indexedXml = saveHasher(*indexed);
    auto wholeXml = saveHasher(*whole);

    // Assert: the mode is saved with the table
    EXPECT_NE(std::string::npos, indexedXml.find(" indexed=\"1\""));
    EXPECT_NE(std::string::npos, wholeXml.find(" indexed=\"0\""));
    indexed->clear();
    whole->clear();
}

TEST_F(StringHasherTest, Restore)  // NOLINT
{
    // Arrange
    auto indexed = givenIndexableName(true);
    auto whole = givenIndexableName(false);
    // A stored mode is taken as it is, whatever the entries say
    std::string overridden = saveHasher(*indexed);
    overridden.replace(overridden.find(" indexed=\"1\""), 12, " indexed=\"0\"");

    // Act
    auto indexedBack = restoreHasher(saveHasher(*indexed));
    auto wholeBack = restoreHasher(saveHasher(*whole));
    auto overriddenBack = restoreHasher(overridden);

    // Assert
    EXPECT_TRUE(indexedBack->getIndexedNames());
    EXPECT_EQ(indexed->size(), indexedBack->size());
    EXPECT_FALSE(wholeBack->getIndexedNames());
    EXPECT_FALSE(overriddenBack->getIndexedNames());
    for (auto hasher : {indexed, whole, indexedBack, wholeBack, overriddenBack}) {
        hasher->clear();
    }
}

TEST_F(StringHasherTest, restoreWithoutModeTakesTheTableOne)  // NOLINT
{
    // Arrange: tables saved before the mode was, one per encoding, and one
    // with no name that the two encodings would write differently
    auto indexed = givenIndexableName(true);
    auto whole = givenIndexableName(false);
    QVector<App::StringIDRef> sids;
    Hasher()->getID(givenMappedName("SomeTestName", ";:M;FUS;:Hb:7,F"), sids).mark();

    // Act
    auto indexedBack = restoreHasher(withoutMode(saveHasher(*indexed)));
    auto wholeBack = restoreHasher(withoutMode(saveHasher(*whole)));
    auto neutralBack = restoreHasher(withoutMode(saveHasher(*Hasher())));

    // Assert
    EXPECT_TRUE(indexedBack->getIndexedNames());
    EXPECT_FALSE(wholeBack->getIndexedNames());
    EXPECT_EQ(App::DocumentParams::getHashIndexedName(), neutralBack->getIndexedNames());
    for (auto hasher : {indexed, whole, indexedBack, wholeBack, neutralBack}) {
        hasher->clear();
    }
}

TEST_F(StringHasherTest, SaveDocFile)  // NOLINT
{
    // Arrange
    givenSomeHashedValues();
    Base::StringWriter writer;

    // Act
    Hasher()->SaveDocFile(writer);

    // Assert: the stream is the new format, and says so, or RestoreDocFile()
    // hands it to the legacy parser
    EXPECT_EQ(0, writer.getString().rfind("StringTableStart v1 ", 0));
}

TEST_F(StringHasherTest, RestoreDocFile)  // NOLINT
{
    // Arrange
    auto id = givenSomeHashedValues();
    Base::StringWriter writer;
    Hasher()->SaveDocFile(writer);
    std::istringstream stream(writer.getString());
    Base::Reader reader(stream, "StringHasher.Table");
    Base::Reference<App::StringHasher> restored(new App::StringHasher);

    // Act
    restored->RestoreDocFile(reader);

    // Assert: what was saved comes back, with its data. The index of an
    // indexed name is the reference's, not the entry's.
    EXPECT_GT(Hasher()->count(), 0);
    EXPECT_EQ(Hasher()->count(), restored->size());
    auto back = restored->getID(id.value(), id.getIndex());
    ASSERT_TRUE(back);
    EXPECT_EQ(id.dataToText(), back.dataToText());
}

TEST_F(StringHasherTest, setPersistenceFileName)  // NOLINT
{
    // Arrange
    // Act
    // Assert
}

TEST_F(StringHasherTest, getPersistenceFileName)  // NOLINT
{
    // Arrange
    // Act
    // Assert
}

TEST_F(StringHasherTest, getIDFromQByteArrayShort)  // NOLINT
{
    // Arrange
    const std::array<char, 5> string {"data"};
    QByteArray qba(string.data(), string.size());
    Hasher()->setThreshold(string.size() + 1);

    // Act
    auto id = Hasher()->getID(qba, App::StringHasher::Option::Hashable);

    // Assert
    EXPECT_STREQ(string.data(), id.constData());
    EXPECT_FALSE(id.isHashed());
    EXPECT_NE(qba.constData(), id.constData());  // A copy was made, the pointers differ
    EXPECT_EQ(2, id.getRefCount());
}

TEST_F(StringHasherTest, getIDFromQByteArrayLongHashable)  // NOLINT
{
    // Arrange
    const std::array<char, 47> string {"data that is longer than our hasher threshold"};
    QByteArray qba(string.data(), string.size());
    Hasher()->setThreshold(string.size() - 1);

    // Act
    auto id = Hasher()->getID(qba, App::StringHasher::Option::Hashable);

    // Assert
    EXPECT_STRNE(string.data(), id.constData());
    EXPECT_TRUE(id.isHashed());
    EXPECT_NE(qba.constData(), id.constData());  // A copy was made, the pointers differ
}

TEST_F(StringHasherTest, getIDFromQByteArrayLongUnhashable)  // NOLINT
{
    // Arrange
    const std::array<char, 47> string {"data that is longer than our hasher threshold"};
    QByteArray qba(string.data(), string.size());
    Hasher()->setThreshold(string.size() - 1);

    // Act
    auto id = Hasher()->getID(qba, App::StringHasher::Option::None);

    // Assert
    EXPECT_STREQ(string.data(), id.constData());
    EXPECT_FALSE(id.isHashed());
    EXPECT_NE(qba.constData(), id.constData());  // A copy was made, the pointers differ
}

TEST_F(StringHasherTest, getIDFromQByteArrayNoCopy)  // NOLINT
{
    // Arrange
    const std::array<char, 5> string {"data"};
    QByteArray qba(string.data(), string.size());
    Hasher()->setThreshold(string.size() + 1);

    // Act
    auto id = Hasher()->getID(qba, App::StringHasher::Option::NoCopy);

    // Assert
    EXPECT_STREQ(string.data(), id.constData());
    EXPECT_EQ(qba.constData(), id.constData());  // No copy was made, the pointers are the same
}

TEST_F(StringHasherTest, getIDFromQByteArrayTwoDifferentStrings)  // NOLINT
{
    // Arrange
    const std::array<char, 6> stringA {"dataA"};
    QByteArray qbaA(stringA.data(), stringA.size());
    const std::array<char, 6> stringB {"dataB"};
    QByteArray qbaB(stringB.data(), stringB.size());

    // Act
    auto idA = Hasher()->getID(qbaA);
    auto idB = Hasher()->getID(qbaB);

    // Assert
    EXPECT_NE(idA.dataToText(), idB.dataToText());
}

TEST_F(StringHasherTest, getIDFromQByteArrayTwoIdenticalStrings)  // NOLINT
{
    // Arrange
    const std::array<char, 5> stringA {"data"};
    QByteArray qbaA(stringA.data(), stringA.size());
    const std::array<char, 5> stringB {"data"};
    QByteArray qbaB(stringB.data(), stringB.size());

    // Act
    auto idA = Hasher()->getID(qbaA);
    auto idB = Hasher()->getID(qbaB);

    // Assert
    EXPECT_EQ(idA.dataToText(), idB.dataToText());
}

TEST_F(StringHasherTest, getIDFromQByteArrayBinaryFlag)  // NOLINT
{
    // Arrange
    const std::array<char, 5> string {"data"};
    QByteArray qba(string.data(), string.size());

    // Act
    auto id = Hasher()->getID(qba, App::StringHasher::Option::Binary);

    // Assert
    EXPECT_TRUE(id.isBinary());
}

TEST_F(StringHasherTest, getIDFromCString)  // NOLINT
{
    // Arrange
    // Act
    // Assert
}

/*
 * Things that have to be tested for getIDFromMappedName:
 *   1. With and without postfix (every other path must test both)
 *   2. Existing entry: short circuits
 *   3. Raw data and non-raw
 *   4. Postfix contains # and not
 *   5. Indexed name and not
 *   6. sids empty and sids with content
 *   7. sids whose hasher==this and whose hasher is something else
 *   8. If sids.size() > 10, duplicates get removed
 */

TEST_F(StringHasherTest, getIDFromMappedNameWithoutPostfixWithoutIndex)  // NOLINT
{
    // Arrange
    const char* name {"Face"};
    QByteArray expectedPrefix {name, static_cast<int>(std::strlen(name))};
    Data::MappedName mappedName1(expectedPrefix);
    QVector<App::StringIDRef> sids;

    // Act
    auto id = Hasher()->getID(mappedName1, sids);

    // Assert
    EXPECT_EQ(id.dataToText(), mappedName1.toString());
}

TEST_F(StringHasherTest, getIDFromMappedNameWithoutPostfixWithIndex)  // NOLINT
{
    // Arrange
    const char* expectedName {"Face"};
    QByteArray expectedPrefix {expectedName, static_cast<int>(std::strlen(expectedName))};
    const char* name {"Face3"};
    QByteArray prefix {name, static_cast<int>(std::strlen(name))};
    Data::MappedName mappedName1(prefix);
    QVector<App::StringIDRef> sids;

    // Act
    auto id = Hasher()->getID(mappedName1, sids);

    // Assert
    EXPECT_EQ(id.dataToText(), mappedName1.toString());
}

TEST_F(StringHasherTest, getIDFromMappedNameWithoutIndexWithPostfix)  // NOLINT
{
    // Arrange
    const char* name {"Face"};
    QByteArray expectedPrefix {name, static_cast<int>(std::strlen(name))};
    const char* postfix {";:M;FUS;:Hb:7,F"};
    QByteArray expectedPostfix {postfix, static_cast<int>(std::strlen(postfix))};
    Data::MappedName mappedName1(expectedPrefix);
    Data::MappedName mappedName2(mappedName1, expectedPostfix.data());
    QVector<App::StringIDRef> sids;

    // Act
    auto id = Hasher()->getID(mappedName2, sids);

    // Assert
    EXPECT_EQ(expectedPrefix, id.deref().data());
    EXPECT_EQ(expectedPostfix, id.deref().postfix());
}

TEST_F(StringHasherTest, getIDFromMappedNameWithIndexWithPostfix)  // NOLINT
{
    // Arrange
    const char* name {"Face3"};
    QByteArray expectedPrefix {name, static_cast<int>(std::strlen(name))};
    const char* postfix {";:M;FUS;:Hb:7,F"};
    QByteArray expectedPostfix {postfix, static_cast<int>(std::strlen(postfix))};
    Data::MappedName mappedName1(expectedPrefix);
    Data::MappedName mappedName2(mappedName1, expectedPostfix.data());
    QVector<App::StringIDRef> sids;

    // Act
    auto id = Hasher()->getID(mappedName2, sids);

    // Assert
    EXPECT_EQ(id.dataToText(), mappedName2.toString());
}

TEST_F(StringHasherTest, getIDFromMappedNameExistingNameNoIndex)  // NOLINT
{
    // Arrange
    Data::MappedName mappedName1 = givenMappedName("SomeTestName");
    QVector<App::StringIDRef> sids;
    auto firstIDInserted = Hasher()->getID(mappedName1, sids);
    ASSERT_EQ(1, Hasher()->size());

    // Act
    auto secondIDInserted = Hasher()->getID(mappedName1, sids);

    // Assert
    EXPECT_EQ(secondIDInserted.dataToText(), mappedName1.toString());
}

TEST_F(StringHasherTest, getIDFromMappedNameExistingNameWithIndex)  // NOLINT
{
    // Arrange
    auto mappedNameA = givenMappedName("Test1");
    auto mappedNameB = givenMappedName("Test2");
    QVector<App::StringIDRef> sids;
    auto firstIDInserted = Hasher()->getID(mappedNameA, sids);

    // Act
    auto secondIDInserted = Hasher()->getID(mappedNameB, sids);

    // Assert
    EXPECT_EQ(firstIDInserted.dataToText(), mappedNameA.toString());
    EXPECT_EQ(secondIDInserted.dataToText(), mappedNameB.toString());
}

TEST_F(StringHasherTest, getIDFromMappedNameExistingNameWithIndexAndPostfix)  // NOLINT
{
    // Arrange
    auto mappedNameA = givenMappedName("Test1", ";:M;FUS;:Hb:7,F");
    auto mappedNameB = givenMappedName("Test2", ";:M;FUS;:Hb:7,F");
    QVector<App::StringIDRef> sids;
    auto firstIDInserted = Hasher()->getID(mappedNameA, sids);

    // Act
    auto secondIDInserted = Hasher()->getID(mappedNameB, sids);

    // Assert
    EXPECT_EQ(firstIDInserted.dataToText(), mappedNameA.toString());
    EXPECT_EQ(secondIDInserted.dataToText(), mappedNameB.toString());
}

TEST_F(StringHasherTest, getIDFromMappedNameDuplicateWithEncodedPostfix)  // NOLINT
{
    // Arrange
    auto mappedNameA = givenMappedName("Test1", ";:M;FUS;:Hb:7,F");
    auto mappedNameB = givenMappedName("Test1", "#1");
    QVector<App::StringIDRef> sids;
    auto firstIDInserted = Hasher()->getID(mappedNameA, sids);

    // Act
    auto secondIDInserted = Hasher()->getID(mappedNameB, sids);

    // Assert
    EXPECT_EQ(firstIDInserted.dataToText(), mappedNameA.toString());
    EXPECT_EQ(secondIDInserted.dataToText(), mappedNameB.toString());
}

TEST_F(StringHasherTest, getIDFromMappedNameAskedTwiceIsOneString)  // NOLINT
{
    // With names indexed, a name built on another string's id is kept with
    // its number taken off the text ("#1:5" as "#1:" and an index), which is
    // not the form it is asked by: with one string allowed under two ids
    // (docs/TransactionLogJournal.md sec 27.41 Q2) the table took it again at every
    // asking, and every rebuild renamed every element.
    // Arrange
    const bool was = App::DocumentParams::getHashIndexedName();
    App::DocumentParams::setHashIndexedName(true);
    QVector<App::StringIDRef> sids;
    sids.push_back(Hasher()->getID("g;SKT"));
    auto built = "#" + std::to_string(sids[0].value()) + ":5";
    auto first = Hasher()->getID(givenMappedName(built.c_str(), ";:G;XTR;:Hb:7,F"), sids);
    auto size = Hasher()->size();

    // Act
    auto second = Hasher()->getID(givenMappedName(built.c_str(), ";:G;XTR;:Hb:7,F"), sids);
    App::DocumentParams::setHashIndexedName(was);

    // Assert
    EXPECT_EQ(first.getIndex(), 5);
    EXPECT_EQ(first.value(), second.value());
    EXPECT_EQ(second.getIndex(), 5);
    EXPECT_EQ(Hasher()->size(), size);
}

TEST_F(StringHasherTest, getIDFromIntegerIDNoSuchID)  // NOLINT
{
    // Arrange
    // Do nothing, so the hash table is empty

    // Act
    auto result = Hasher()->getID(1);

    // Assert
    EXPECT_FALSE(result);
}

TEST_F(StringHasherTest, getIDFromIntegerIDBadID)  // NOLINT
{
    // Arrange
    const std::string prefix {"Test1"};
    auto mappedName = givenMappedName(prefix.c_str());
    QVector<App::StringIDRef> sids;
    auto inserted = Hasher()->getID(mappedName, sids);
    ASSERT_EQ(1, Hasher()->size());

    // Act
    auto result = Hasher()->getID(-1);

    // Assert
    EXPECT_FALSE(result);
}


TEST_F(StringHasherTest, getIDMap)  // NOLINT
{
    // Arrange
    givenSomeHashedValues();

    // Act
    auto map = Hasher()->getIDMap();

    // Assert
    EXPECT_GT(map.size(), 0);
}

TEST_F(StringHasherTest, clear)  // NOLINT
{
    // Arrange
    givenSomeHashedValues();

    // Act
    Hasher()->clear();

    // Assert
    EXPECT_EQ(0, Hasher()->size());
}

TEST_F(StringHasherTest, size)  // NOLINT
{
    // Arrange
    givenSomeHashedValues();

    // Act
    auto result = Hasher()->size();

    // Assert
    EXPECT_GT(result, 0);
}

TEST_F(StringHasherTest, count)  // NOLINT
{
    // Arrange
    givenSomeHashedValues();

    // Act
    auto result = Hasher()->count();

    // Assert
    EXPECT_GT(result, 0);
}

TEST_F(StringHasherTest, getPyObject)  // NOLINT
{
    // Arrange - done in setUp()

    // Act
    Py::Object py(Hasher()->getPyObject(), true);

    // Assert
    EXPECT_TRUE(PyObject_TypeCheck(py.ptr(), &App::StringHasherPy::Type));
}

TEST_F(StringHasherTest, setGetSaveAll)  // NOLINT
{
    // Arrange - done by setUp()

    // Act
    Hasher()->setSaveAll(true);
    bool expectedTrue = Hasher()->getSaveAll();
    Hasher()->setSaveAll(false);
    bool expectedFalse = Hasher()->getSaveAll();

    // Assert
    EXPECT_TRUE(expectedTrue);
    EXPECT_FALSE(expectedFalse);
}

TEST_F(StringHasherTest, setGetThreshold)  // NOLINT
{
    // Arrange
    const int expectedThreshold {42};

    // Act
    Hasher()->setThreshold(expectedThreshold);
    auto foundThreshold = Hasher()->getThreshold();

    // Assert
    EXPECT_EQ(expectedThreshold, foundThreshold);
}

TEST_F(StringHasherTest, clearMarks)  // NOLINT
{
    // Arrange
    auto ref = givenSomeHashedValues();
    ref.mark();
    ASSERT_TRUE(ref.isMarked());

    // Act
    Hasher()->clearMarks();

    // Assert
    ASSERT_FALSE(ref.isMarked());
}

TEST_F(StringHasherTest, compact)  // NOLINT
{
    // Arrange
    givenSomeHashedValues();

    // Act
    Hasher()->compact();

    // Assert
    EXPECT_EQ(0, Hasher()->count());
}

TEST_F(StringHasherTest, mergeTakesInAnotherTable)  // NOLINT
{
    // docs/TransactionLogJournal.md sec 27.40 item 2: a table read on its own
    // joins the file's under its own ids, references remapped.
    Base::Reference<App::StringHasher> other(new App::StringHasher);
    auto a = other->getID("A");
    auto b = other->getID("B");
    QVector<App::StringIDRef> sids {a, b};
    auto c = other->getID(Data::MappedName("C"), sids);
    auto here = Hasher()->getID("A");
    ASSERT_EQ(here.value(), a.value());

    std::size_t aliased = 1;
    EXPECT_TRUE(Hasher()->merge(*other, &aliased));
    EXPECT_EQ(aliased, 0u);
    EXPECT_EQ(Hasher()->getID(a.value()), here);   // shared, not replaced
    auto c2 = Hasher()->getID(c.value());
    ASSERT_TRUE(c2);
    EXPECT_EQ(c2.dataToText(), c.dataToText());
    auto related = c2.relatedIDs();
    ASSERT_EQ(related.size(), 2);
    EXPECT_TRUE(related[0].isFromSameHasher(Hasher()));
    EXPECT_EQ(related[1].value(), b.value());
    // New ids go on past everything taken in.
    EXPECT_GT(Hasher()->getID("D").value(), c.value());
}

TEST_F(StringHasherTest, mergeRefusesAnIdThatMeansSomethingElse)  // NOLINT
{
    Base::Reference<App::StringHasher> other(new App::StringHasher);
    other->getID("A");
    other->getID("B");
    Hasher()->getID("A");
    Hasher()->getID("X");   // id 2 is "X" here, "B" there
    const auto size = Hasher()->size();
    EXPECT_FALSE(Hasher()->merge(*other));
    EXPECT_EQ(Hasher()->size(), size);
}

TEST_F(StringHasherTest, mergeKeepsOneStringUnderTwoIds)  // NOLINT
{
    // Sec 27.41 Q2: a string this table has under another id comes in
    // under its own as well; both find it.
    Hasher()->getID("A");
    Hasher()->getID("W");
    auto b3 = Hasher()->getID("B");   // 3 here
    Base::Reference<App::StringHasher> other(new App::StringHasher);
    auto a = other->getID("A");
    auto w = other->getID("W");
    other->getID("Q");                // 3 there, dropped below
    auto b4 = other->getID("B");      // 4 there
    other->compact();
    ASSERT_FALSE(other->getID(3));
    std::size_t aliased = 0;
    EXPECT_TRUE(Hasher()->merge(*other, &aliased));
    EXPECT_EQ(aliased, 1u);
    EXPECT_EQ(Hasher()->getID(b4.value()).dataToText(), "B");
    EXPECT_EQ(Hasher()->getID(b3.value()).dataToText(), "B");
    EXPECT_EQ(Hasher()->getID("B").dataToText(), "B");
}

TEST_F(StringHasherTest, lastIdSurvivesASave)  // NOLINT
{
    // Sec 27.40 item 2: an id the saved state no longer uses is not handed
    // out again after a restore.
    Hasher()->getID("kept").mark();
    const long dropped = Hasher()->getID("dropped").value();
    Base::StringWriter writer;
    writer.Stream() << "<Root>\n";
    Hasher()->Save(writer);
    writer.Stream() << "</Root>\n";
    std::istringstream stream(writer.getString());
    Base::XMLReader reader("hasher", stream);
    reader.readElement("Root");
    Base::Reference<App::StringHasher> restored(new App::StringHasher);
    restored->Restore(reader);
    EXPECT_EQ(restored->size(), 1u);
    EXPECT_GT(restored->getID("new").value(), dropped);
}

TEST_F(StringHasherTest, wholeTableRoundTrips)  // NOLINT
{
    // docs/TransactionLogJournal.md sec 27.50 item 1: the file's member holds
    // every string, marked or not, and reads back under the same ids.
    auto a = Hasher()->getID("A");
    auto b = Hasher()->getID("B");
    QVector<App::StringIDRef> sids {a, b};
    auto c = Hasher()->getID(Data::MappedName("Edge1;:H1,E"), sids);
    Hasher()->getID("unmarked, unheld").mark();
    const std::string bytes = Hasher()->saveTable();
    std::istringstream in(bytes);
    Base::Reference<App::StringHasher> restored(new App::StringHasher);
    restored->restoreTable(in);
    ASSERT_EQ(restored->size(), Hasher()->size());
    for (const auto& v : Hasher()->getIDMap()) {
        auto there = restored->getID(v.first);
        ASSERT_TRUE(there);
        EXPECT_EQ(there.dataToText(), v.second.dataToText());
        EXPECT_EQ(there.relatedIDs().size(), v.second.relatedIDs().size());
    }
    EXPECT_EQ(restored->getID(c.value()).relatedIDs()[0].value(),
              c.relatedIDs()[0].value());
}

TEST_F(StringHasherTest, rowsTakenInElsewhere)  // NOLINT
{
    // Sec 27.50 item 2: the rows the log keeps give back the same strings,
    // and a row already held is left alone -- or counted when it differs.
    auto a = Hasher()->getID("A");
    auto b = Hasher()->getID("B");
    QVector<App::StringIDRef> sids {a, b};
    auto c = Hasher()->getID(Data::MappedName("Face2;:M#1;FUS"), sids);
    const auto rows = Hasher()->rows();
    ASSERT_EQ(rows.size(), Hasher()->size());
    EXPECT_EQ(Hasher()->rows(a.value()).size(), rows.size() - 1);

    Base::Reference<App::StringHasher> other(new App::StringHasher);
    std::size_t conflicts = 1;
    EXPECT_EQ(other->insertRows(rows, &conflicts), rows.size());
    EXPECT_EQ(conflicts, 0u);
    EXPECT_EQ(other->getID(c.value()).dataToText(), c.dataToText());
    EXPECT_EQ(other->insertRows(rows, &conflicts), 0u);
    EXPECT_EQ(conflicts, 0u);
    auto changed = rows;
    changed.front().data = "Z";
    other->insertRows(changed, &conflicts);
    EXPECT_EQ(conflicts, 1u);
    EXPECT_GT(other->getID("new").value(), c.value());
}

TEST_F(StringHasherTest, compactKeepsWhatHistoryUses)  // NOLINT
{
    // Sec 27.50 item 4: a string nothing in memory holds stays when the
    // history uses it, and so does what it is built from; the rest goes.
    long a = 0, b = 0, c = 0, d = 0;
    {
        auto ra = Hasher()->getID("A");
        auto rb = Hasher()->getID("B");
        QVector<App::StringIDRef> sids {ra, rb};
        auto rc = Hasher()->getID(Data::MappedName("Edge3;:H2,E"), sids);
        auto rd = Hasher()->getID("D");
        a = ra.value();
        b = rb.value();
        c = rc.value();
        d = rd.value();
    }
    const auto dropped = Hasher()->compact([c](long id) { return id == c; });
    EXPECT_TRUE(Hasher()->hasID(c));
    EXPECT_TRUE(Hasher()->hasID(a));
    EXPECT_TRUE(Hasher()->hasID(b));
    EXPECT_FALSE(Hasher()->hasID(d));
    EXPECT_NE(std::find(dropped.begin(), dropped.end(), d), dropped.end());
    Hasher()->compact();
    EXPECT_EQ(Hasher()->size(), 0u);
    EXPECT_GT(Hasher()->getID("new").value(), d);
}

TEST_F(StringHasherTest, compactDropsWhatAStringNamesTwice)  // NOLINT
{
    // A string's list of what it is built from may name one string twice
    // -- an edge named from two faces takes the ids of both, and both hold
    // the sketch edge they came from (docs/TopoNamingEnhance.md sec 9.11).
    // The string holds it twice then, and it goes with the string all the
    // same.
    long a = 0, c = 0;
    {
        auto ra = Hasher()->getID("A");
        QVector<App::StringIDRef> sids {ra, ra};
        auto rc = Hasher()->getID(Data::MappedName("Edge3;:H2,E"), sids);
        a = ra.value();
        c = rc.value();
    }
    Hasher()->compact();
    EXPECT_FALSE(Hasher()->hasID(c));
    EXPECT_FALSE(Hasher()->hasID(a));
    EXPECT_EQ(Hasher()->size(), 0u);
}

TEST_F(StringHasherTest, collectorListsItsHashersIds)  // NOLINT
{
    // Sec 27.49, 27.50 item 4: with a collector on the thread, an element
    // map lists the ids of the collector's hasher, marked or not.
    auto a = Hasher()->getID("A");
    Base::Reference<App::StringHasher> other(new App::StringHasher);
    auto foreign = other->getID("F");
    foreign.mark();
    EXPECT_FALSE(App::StringIDCollector::take(a));
    EXPECT_TRUE(App::StringIDCollector::take(foreign));
    App::StringIDCollector collector(Hasher());
    EXPECT_TRUE(App::StringIDCollector::take(a));
    EXPECT_TRUE(App::StringIDCollector::take(a));
    EXPECT_FALSE(App::StringIDCollector::take(foreign));
    EXPECT_EQ(collector.sortedIds(), std::vector<long> {a.value()});
}

TEST_F(StringHasherTest, usedRangesRoundTrip)  // NOLINT
{
    // Sec 27.50 item 4: the ids a save marked, on the element naming the
    // table, as ranges; read back by the version a later open records.
    Base::StringWriter writer;
    Hasher()->saveReference(writer, "StringTable.txt", "abc", 9, {1, 2, 3, 7, 9, 10});
    std::vector<std::pair<long, long>> ranges;
    ASSERT_TRUE(App::StringHasher::parseUsed(writer.getString(), ranges));
    EXPECT_EQ(ranges, (std::vector<std::pair<long, long>> {{1, 3}, {7, 7}, {9, 10}}));
    Base::StringWriter none;
    Hasher()->saveReference(none, "StringTable.txt", "", 0, {});
    ASSERT_TRUE(App::StringHasher::parseUsed(none.getString(), ranges));
    EXPECT_TRUE(ranges.empty());
    EXPECT_FALSE(App::StringHasher::parseUsed("<StringHasher2 count=\"3\">", ranges));
}

namespace
{
/// `text` with every `#id` replaced by what `hasher` holds under it, all the
/// way down: what a string says, whichever table it is in.
std::string expandIds(const App::StringHasherRef& hasher, const QByteArray& text)
{
    std::string out;
    for (int i = 0; i < text.size();) {
        if (text[i] != '#') {
            out += text[i++];
            continue;
        }
        int end = i + 1;
        while (end < text.size() && std::isxdigit(static_cast<unsigned char>(text[end]))) {
            ++end;
        }
        if (end == i + 1) {
            out += text[i++];
            continue;
        }
        // The number the text spells (docs/StringTableContentIds.md sec 10)
        const std::int64_t id = text.mid(i + 1, end - i - 1).toLongLong(nullptr, 16);
        auto sid = hasher->getIDBySpelling(id);
        out += sid ? expandIds(hasher, sid.deref().data() + sid.deref().postfix())
                   : std::string("<missing>");
        i = end;
    }
    return out;
}
}  // namespace

TEST_F(StringHasherTest, importRewritesEveryIdItsTextNames)  // NOLINT
{
    // Sec 27.76 item 1, 27.77: a string of another table comes in by
    // content, and an id is rewritten wherever its text names one -- the
    // prefix reference, a '#' inside a postfix, the names of a combo string,
    // which has no related ids at all.
    Base::Reference<App::StringHasher> other(new App::StringHasher);
    // Ids here are not the other's, so a copied number would name another
    // string.
    for (const char* s : {"one", "two", "three", "four"}) {
        Hasher()->getID(s);
    }
    Data::MappedName first("Edge1");
    first += ";:G;XTR;:H12:7";
    Data::ElementIDRefs sids;
    Data::MappedName hashed = first.hashElementName(other, sids);
    auto combo = other->getID(("(" + hashed.toString() + ";:K2;:H5,E)").c_str());
    Data::MappedName second = hashed;
    second += (";:M" + combo.toString() + ";FLT;:H13:9").c_str();
    sids.push_back(combo);
    Data::MappedName top = second.hashElementName(other, sids);
    auto theirs = other->getID(App::StringID::fromString(top.toRawBytes()));
    ASSERT_TRUE(theirs);

    auto before = Hasher()->size();
    EXPECT_FALSE(Hasher()->lookupID(theirs));
    EXPECT_EQ(Hasher()->size(), before);

    auto here = Hasher()->importID(theirs);
    ASSERT_TRUE(here);
    EXPECT_TRUE(here.isFromSameHasher(Hasher()));
    auto say = [](const App::StringIDRef& sid) {
        return sid.deref().data() + sid.deref().postfix();
    };
    EXPECT_EQ(expandIds(Hasher(), say(here)), expandIds(other, say(theirs)));
    EXPECT_EQ(expandIds(Hasher(), say(here)).find("<missing>"), std::string::npos);
    // The strings it names are here, and held by it.
    for (const auto& sid : here.relatedIDs()) {
        EXPECT_TRUE(sid.isFromSameHasher(Hasher()));
    }
    // Once in, the same string: import and lookup both find it.
    EXPECT_EQ(Hasher()->importID(theirs), here);
    EXPECT_EQ(Hasher()->lookupID(theirs), here);
    // A name comes across with its text and its ids.
    Data::MappedName name = top;
    name += ";:H14,E";
    Data::ElementIDRefs nameIds {theirs};
    Data::MappedName imported;
    App::StringHasher::ImportMemo memo;
    ASSERT_TRUE(Hasher()->importName(name, *other, imported, nameIds, memo));
    EXPECT_EQ(expandIds(Hasher(), imported.toBytes()), expandIds(other, name.toBytes()));
    ASSERT_FALSE(nameIds.isEmpty());
    for (const auto& sid : nameIds) {
        EXPECT_TRUE(sid.isFromSameHasher(Hasher()));
    }
}

TEST_F(StringHasherTest, importFailsOnAnIdItsTableLacks)  // NOLINT
{
    // A text naming an id its own table does not have cannot be imported:
    // any number copied would mean something else here.
    Base::Reference<App::StringHasher> other(new App::StringHasher);
    auto broken = other->getID("(#7f;:K2;:H5,E)");
    EXPECT_FALSE(Hasher()->importID(broken));
    EXPECT_EQ(Hasher()->size(), 0U);
}

TEST_F(StringHasherTest, lookupTextFindsByContentAndTakesNothingIn)  // NOLINT
{
    // A reference into another document stores its name in its own table
    // and looks it up in the target's (docs/TransactionLogJournal.md sec 27.76 item
    // 5): the text comes back in the target's ids when the target has every
    // string it names, and the lookup never adds one.
    Base::Reference<App::StringHasher> other(new App::StringHasher);
    Data::MappedName first("Edge1");
    first += ";:G;XTR;:H12:7";
    Data::ElementIDRefs sids;
    Data::MappedName hashed = first.hashElementName(other, sids);
    QByteArray text = (hashed.toString() + ";:M;FLT;:H13:7,F").c_str();

    QByteArray stored;
    QVector<App::StringIDRef> held;
    App::StringHasher::ImportMemo memo;
    ASSERT_TRUE(Hasher()->importText(text, *other, stored, &held, memo));
    ASSERT_FALSE(held.isEmpty());

    // Back into the table it came from: the same text.
    QByteArray working;
    App::StringHasher::ImportMemo lookup;
    ASSERT_TRUE(other->lookupText(stored, *Hasher(), working, lookup));
    EXPECT_EQ(working, text);

    // A table without the string: no text, nothing taken in.
    Base::Reference<App::StringHasher> fresh(new App::StringHasher);
    App::StringHasher::ImportMemo none;
    EXPECT_FALSE(fresh->lookupText(stored, *Hasher(), working, none));
    EXPECT_EQ(fresh->size(), 0U);
}

// docs/WorkerProcess.md sec 15: ids leased to a worker, its strings taken
// back under them.

namespace
{
/// A worker's table: the pool's as it stands, and the lease it was given
Base::Reference<App::StringHasher> workerOf(App::StringHasher& pool, long count)
{
    Base::Reference<App::StringHasher> worker(new App::StringHasher);
    // Spelling as its pool does, as a worker's setup says (WorkerProcess sec 20)
    worker->setContentIds(pool.getContentIds());
    worker->insertRows(pool.rows());
    auto lease = std::make_shared<App::StringIDLease>();
    lease->add(pool.reserveBlock(count), count);
    worker->setLease(lease);
    return worker;
}
}  // namespace

TEST_F(StringHasherTest, aReservedBlockIsNeverGivenHere)  // NOLINT
{
    const long before = Hasher()->getID("A").value();
    const long first = Hasher()->reserveBlock(10);
    EXPECT_EQ(first, before + 1);
    EXPECT_EQ(Hasher()->lastID(), before + 10);
    EXPECT_GT(Hasher()->getID("B").value(), before + 10);
    EXPECT_EQ(Hasher()->reserveBlock(0), 0);
    EXPECT_EQ(Hasher()->reserveBlock(std::numeric_limits<long>::max()), 0);

    // Nor after a save and a restore
    Hasher()->getID("A").mark();
    Base::StringWriter writer;
    writer.Stream() << "<Root>\n";
    Hasher()->Save(writer);
    writer.Stream() << "</Root>\n";
    std::istringstream stream(writer.getString());
    Base::XMLReader reader("hasher", stream);
    reader.readElement("Root");
    Base::Reference<App::StringHasher> restored(new App::StringHasher);
    restored->Restore(reader);
    EXPECT_GT(restored->getID("C").value(), before + 10);
}

TEST_F(StringHasherTest, aLeaseGivesItsIdsThenAsksForMore)  // NOLINT
{
    auto lease = std::make_shared<App::StringIDLease>();
    lease->add(100, 2);
    int asked = 0;
    lease->more = [&asked](long& first, long& count) {
        if (asked++) {
            return false;
        }
        first = 200;
        count = 2;
        return true;
    };
    Hasher()->setLease(lease);
    EXPECT_EQ(Hasher()->getID("A").value(), 100);
    EXPECT_EQ(Hasher()->getID("B").value(), 101);
    EXPECT_EQ(Hasher()->getID("A").value(), 100);  // found, not given again
    EXPECT_EQ(Hasher()->getID("C").value(), 200);
    EXPECT_EQ(Hasher()->getID("D").value(), 201);
    EXPECT_EQ(lease->ranges, 2);
    EXPECT_THROW(Hasher()->getID("E"), Base::RuntimeError);
    EXPECT_EQ(Hasher()->size(), 4u);
    Hasher()->setLease(nullptr);
    EXPECT_EQ(Hasher()->getID("E").value(), 202);
}

TEST_F(StringHasherTest, aWorkersStringsComeBackUnderTheirIds)  // NOLINT
{
    auto a = Hasher()->getID("A");
    auto worker = workerOf(*Hasher(), 16);
    auto b = worker->getID("B");
    QVector<App::StringIDRef> sids {worker->getID("A"), b};
    auto c = worker->getID(Data::MappedName("Face1;:M#1;CUT"), sids);
    // The pool goes on giving ids of its own meanwhile
    auto d = Hasher()->getID("D");
    EXPECT_GT(d.value(), c.value());

    // What a value naming c needs: c, and what it refers to
    auto rows = worker->rowsOf({c.value()});
    ASSERT_GE(rows.size(), 3u);
    EXPECT_EQ(rows.front().id, a.value());
    EXPECT_EQ(rows.back().id, c.value());

    std::string why;
    std::size_t taken = 0;
    ASSERT_TRUE(Hasher()->takeRows(rows, &why, &taken)) << why;
    EXPECT_EQ(taken, rows.size() - 1);  // a was held as it is
    auto here = Hasher()->getID(c.value());
    ASSERT_TRUE(here);
    EXPECT_EQ(here.dataToText(), c.dataToText());
    EXPECT_EQ(Hasher()->getID("B").value(), b.value());  // found, not made again
    // Taken twice, nothing changes
    EXPECT_TRUE(Hasher()->takeRows(rows, &why, &taken));
    EXPECT_EQ(taken, 0u);
    // Below what the pool gave since: the log has to look back to it
    EXPECT_EQ(Hasher()->takeLowTaken(), b.value());
    EXPECT_EQ(Hasher()->takeLowTaken(), 0);
}

TEST_F(StringHasherTest, takingRowsInIsAllOrNone)  // NOLINT
{
    // Counted ids: a content held here under another id is refused (one
    // that spells digests takes it, rowsOfAContentHeldUnderOtherIds...)
    Hasher()->setContentIds(false);
    Hasher()->getID("A");
    auto worker = workerOf(*Hasher(), 16);
    auto b = worker->getID("B");
    auto c = worker->getID("C");
    const auto rows = worker->rowsOf({b.value(), c.value()});
    const auto size = Hasher()->size();
    std::string why;

    // An id held here with another string
    auto clash = rows;
    clash.front().id = 1;  // "A" here
    EXPECT_FALSE(Hasher()->takeRows(clash, &why));
    EXPECT_EQ(Hasher()->size(), size);

    // A reference to what is neither here nor sent
    auto orphan = rows;
    orphan.back().sids.emplace_back(9999, 0);
    EXPECT_FALSE(Hasher()->takeRows(orphan, &why));
    EXPECT_EQ(Hasher()->size(), size);

    // Out of order
    std::vector<App::StringHasher::Row> backwards(rows.rbegin(), rows.rend());
    EXPECT_FALSE(Hasher()->takeRows(backwards, &why));

    // A string made here meanwhile, which the row would spell another way
    Hasher()->getID("C");
    EXPECT_FALSE(Hasher()->takeRows(rows, &why));
    EXPECT_NE(why.find("held here"), std::string::npos) << why;
    EXPECT_EQ(Hasher()->size(), size + 1);
    EXPECT_FALSE(Hasher()->getID(b.value()));
}

TEST_F(StringHasherTest, rowsRoundTripAsBytes)  // NOLINT
{
    auto a = Hasher()->getID("A");
    QVector<App::StringIDRef> sids {a};
    Hasher()->getID(Data::MappedName("Edge2;:H1,E"), sids);
    const auto rows = Hasher()->rows();
    std::stringstream bytes;
    App::StringHasher::writeRows(bytes, rows);
    std::vector<App::StringHasher::Row> back;
    ASSERT_TRUE(App::StringHasher::readRows(bytes, back, 1 << 20));
    ASSERT_EQ(back.size(), rows.size());
    for (std::size_t i = 0; i < rows.size(); ++i) {
        EXPECT_EQ(back[i].id, rows[i].id);
        EXPECT_EQ(back[i].flags, rows[i].flags);
        EXPECT_EQ(back[i].sids, rows[i].sids);
        EXPECT_EQ(back[i].data, rows[i].data);
        EXPECT_EQ(back[i].postfix, rows[i].postfix);
    }
    std::istringstream cut(bytes.str().substr(0, 12));
    EXPECT_FALSE(App::StringHasher::readRows(cut, back, 1 << 20));
}

// Not a check: the cost of one call into the table, for a decision
// (docs/TransactionLogJournal.md sec 31.30). Run with
// --gtest_also_run_disabled_tests --gtest_filter='StringHasherCost.*'.
TEST(StringHasherCost, DISABLED_aCallIntoTheTable)  // NOLINT
{
    using Clock = std::chrono::steady_clock;
    constexpr int count = 200000;
    constexpr int rounds = 5;
    Base::Reference<App::StringHasher> hasher(new App::StringHasher);
    std::vector<std::string> texts;
    texts.reserve(count);
    for (int i = 0; i < count; ++i) {
        texts.push_back("Face" + std::to_string(i) + ";:M;CUT;:H1a:7,F");
    }
    std::vector<App::StringIDRef> held;
    held.reserve(count);
    auto start = Clock::now();
    for (const auto& text : texts) {
        held.push_back(hasher->getID(text.c_str(), static_cast<int>(text.size())));
    }
    const double made =
        std::chrono::duration<double, std::nano>(Clock::now() - start).count() / count;
    double found = 1e30;
    double byId = 1e30;
    long sum = 0;
    for (int round = 0; round < rounds; ++round) {
        start = Clock::now();
        for (const auto& text : texts) {
            sum += hasher->getID(text.c_str(), static_cast<int>(text.size())).value();
        }
        found = std::min(
            found,
            std::chrono::duration<double, std::nano>(Clock::now() - start).count() / count);
        start = Clock::now();
        for (int i = 1; i <= count; ++i) {
            sum += hasher->getID(static_cast<long>(i)).value();
        }
        byId = std::min(
            byId,
            std::chrono::duration<double, std::nano>(Clock::now() - start).count() / count);
    }
    std::cout << "COST new string " << made << " ns, string found " << found << " ns, by id "
              << byId << " ns (" << sum << ")\n";
    EXPECT_EQ(hasher->size(), static_cast<std::size_t>(count));
}

// docs/StringTableContentIds.md sec 3.1: a string's digest, of its content
// with every reference by the digest of the string referred to.

namespace
{
/// A table's strings for a mapped name built on another by its spelled id:
/// "Edge1" with a postfix, then "Face2" whose postfix spells Edge1's id. A
/// table given `fillers` strings first gives them other ids.
struct Built
{
    App::StringIDRef edge;
    App::StringIDRef face;
    App::StringIDRef plain;
};

Built buildNames(App::StringHasher& hasher, int fillers)
{
    for (int i = 0; i < fillers; ++i) {
        hasher.getID(("filler" + std::to_string(i)).c_str());
    }
    Built b;
    b.edge = hasher.getID(Data::MappedName(Data::MappedName("Edge1"), ";:M;FUS;:Hb:7,F"),
                          QVector<App::StringIDRef>());
    const std::string spelled = b.edge.toString();
    const std::string postfix = ";:G" + spelled + ";FUS;:Hb:7,F";
    b.face = hasher.getID(Data::MappedName(Data::MappedName("Face2"), postfix.c_str()),
                          QVector<App::StringIDRef> {b.edge});
    b.plain = hasher.getID("abc");
    return b;
}

std::string digestOf(const App::StringIDRef& sid)
{
    return sid.deref().digestText();
}
}  // namespace

TEST_F(StringHasherTest, digestIsPinnedToItsFormat)  // NOLINT
{
    // Python: hashlib.blake2s(b"FCSID1\0" + b"\0" + len + data + len + postfix,
    // digest_size=16), lengths 32-bit little-endian
    Hasher()->setIndexedNames(false);
    EXPECT_EQ(digestOf(Hasher()->getID("abc")), "9ee414cb60187da18cf78a5b919107bb");
    auto edge = Hasher()->getID(Data::MappedName(Data::MappedName("Edge1"), ";:M;FUS;:Hb:7,F"),
                                QVector<App::StringIDRef>());
    // Its postfix a string of its own, referred to by its digest
    ASSERT_TRUE(edge.deref().isPostfixEncoded());
    EXPECT_EQ(digestOf(edge.relatedIDs()[0]), "15eaa19f5fae36f1cd79c6f2351804a4");
    EXPECT_EQ(digestOf(edge), "f45aa4481ab5301c4f33215fa1012fce");
}

TEST_F(StringHasherTest, oneContentOneDigestUnderOtherIds)  // NOLINT
{
    for (bool indexed : {false, true}) {
        Base::Reference<App::StringHasher> a(new App::StringHasher);
        Base::Reference<App::StringHasher> b(new App::StringHasher);
        a->setIndexedNames(indexed);
        b->setIndexedNames(indexed);
        const Built x = buildNames(*a, 0);
        const Built y = buildNames(*b, 7);
        ASSERT_NE(x.edge.value(), y.edge.value());
        ASSERT_NE(x.face.value(), y.face.value());
        EXPECT_EQ(digestOf(x.plain), digestOf(y.plain));
        EXPECT_EQ(digestOf(x.edge), digestOf(y.edge)) << indexed;
        // Built on Edge1 by its spelled id, which differs: one digest still
        EXPECT_EQ(digestOf(x.face), digestOf(y.face)) << indexed;
        EXPECT_NE(digestOf(x.edge), digestOf(x.face));
        EXPECT_NE(digestOf(x.plain), digestOf(x.edge));
    }
}

TEST_F(StringHasherTest, aTableReadBackKeepsEveryDigest)  // NOLINT
{
    // Read back, an encoded postfix holds the referred string's text where
    // the string made here holds its id: one content, one digest
    for (bool indexed : {false, true}) {
        Base::Reference<App::StringHasher> made(new App::StringHasher);
        made->setIndexedNames(indexed);
        buildNames(*made, 3);
        const std::string bytes = made->saveTable();
        std::istringstream in(bytes);
        Base::Reference<App::StringHasher> restored(new App::StringHasher);
        restored->restoreTable(in);
        ASSERT_EQ(restored->size(), made->size());
        for (const auto& v : made->getIDMap()) {
            auto there = restored->getID(v.first);
            ASSERT_TRUE(there);
            EXPECT_EQ(digestOf(there), digestOf(v.second)) << v.first << " " << indexed;
        }
        EXPECT_TRUE(restored->duplicates().empty());
    }
}

TEST_F(StringHasherTest, duplicatesFindsOneContentUnderTwoIds)  // NOLINT
{
    // Another table's strings taken in under their own ids, where this one
    // holds the same content under others: what a worker's result did
    // (its ids from a block this one does not give, as a worker's lease)
    // In a table of counted ids: one that spells digests holds the content
    // once (aContentComingInUnderAnotherIdIsHeldOnce)
    Base::Reference<App::StringHasher> there(new App::StringHasher);
    there->setContentIds(false);
    Hasher()->setContentIds(false);
    const long block = there->reserveBlock(1000);
    buildNames(*there, 0);
    buildNames(*Hasher(), 0);
    EXPECT_TRUE(Hasher()->duplicates().empty());
    const auto rows = there->rows();
    EXPECT_EQ(Hasher()->insertRows(rows), rows.size());
    const auto groups = Hasher()->duplicates();
    EXPECT_EQ(groups.size(), there->size());
    for (const auto& group : groups) {
        ASSERT_EQ(group.size(), 2u);
        // This table's own, then the other's, after the block
        EXPECT_LT(group[0], block + 1000);
        EXPECT_GE(group[1], block + 1000);
    }
}

// docs/StringTableContentIds.md sec 3.2: names spell a string by a prefix of
// its digest, in a table that spells digests.

TEST_F(StringHasherTest, contentIdsSpellOneContentAlikeInTwoTables)  // NOLINT
{
    for (bool indexed : {false, true}) {
        Base::Reference<App::StringHasher> a(new App::StringHasher);
        Base::Reference<App::StringHasher> b(new App::StringHasher);
        for (auto h : {a, b}) {
            h->setIndexedNames(indexed);
            h->setContentIds(true);
        }
        const Built x = buildNames(*a, 0);
        const Built y = buildNames(*b, 7);
        ASSERT_NE(x.face.value(), y.face.value());
        // One spelling: the names built on them are the same text
        EXPECT_EQ(x.plain.toString(), y.plain.toString());
        EXPECT_EQ(x.edge.toString(), y.edge.toString()) << indexed;
        EXPECT_EQ(x.face.toString(), y.face.toString()) << indexed;
        EXPECT_EQ(x.face.deref().postfix(), y.face.deref().postfix()) << indexed;
        // Each found by the number it is spelled by
        for (const auto& sid : {x.plain, x.edge, x.face}) {
            auto found = a->getIDBySpelling(sid.spelled());
            ASSERT_TRUE(found);
            EXPECT_EQ(found.value(), sid.value());
            auto parsed = App::StringID::fromString(sid.toString().c_str());
            EXPECT_EQ(a->getID(parsed).value(), sid.value());
        }
    }
}

TEST_F(StringHasherTest, aTableOfCountedIdsSpellsItsIds)  // NOLINT
{
    Hasher()->setContentIds(false);
    const Built x = buildNames(*Hasher(), 2);
    for (const auto& sid : {x.plain, x.edge, x.face}) {
        EXPECT_EQ(sid.spelled(), sid.value());
        EXPECT_EQ(Hasher()->getIDBySpelling(sid.spelled()).value(), sid.value());
    }
}

TEST_F(StringHasherTest, contestedSpellingsMoveUpAndStay)  // NOLINT
{
    // Four bits at the first level: 60 contents contest most of them
    App::StringHasher::setSpellingBitsForTesting(4);
    struct Reset
    {
        ~Reset()
        {
            App::StringHasher::setSpellingBitsForTesting(0);
        }
    } reset;
    Base::Reference<App::StringHasher> made(new App::StringHasher);
    made->setContentIds(true);
    std::vector<App::StringIDRef> held;
    std::map<std::int64_t, std::string> byspelling;
    int above = 0;
    for (int i = 0; i < 60; ++i) {
        auto sid = made->getID(("content " + std::to_string(i)).c_str());
        held.push_back(sid);
        auto res = byspelling.emplace(sid.spelled(), sid.deref().digestText());
        EXPECT_TRUE(res.second) << "spelling given twice: " << sid.toString();
        above += sid.spelled() >= (std::int64_t(1) << 60) ? 1 : 0;
    }
    EXPECT_GT(above, 0);
    EXPECT_FALSE(made->spellingRegistry().empty());
    // Made again, one content keeps its spelling
    EXPECT_EQ(made->getID("content 17").spelled(), held[17].spelled());

    // Read back on its own: the mode, the registry, every spelling
    const std::string bytes = made->saveTable();
    std::istringstream in(bytes);
    Base::Reference<App::StringHasher> restored(new App::StringHasher);
    restored->restoreTable(in);
    EXPECT_TRUE(restored->getContentIds());
    EXPECT_EQ(restored->spellingRegistry(), made->spellingRegistry());
    for (const auto& sid : held) {
        auto there = restored->getID(sid.value());
        ASSERT_TRUE(there);
        EXPECT_EQ(there.spelled(), sid.spelled()) << sid.toString();
    }

    // A table that had only the contested ones' later contents, the earlier
    // gone, still spells them as the registry says
    Base::Reference<App::StringHasher> later(new App::StringHasher);
    later->setContentIds(true);
    later->takeRegistry(made->spellingRegistry());
    for (int i = 59; i >= 0; --i) {
        auto sid = later->getID(("content " + std::to_string(i)).c_str());
        EXPECT_EQ(sid.spelled(), held[static_cast<std::size_t>(i)].spelled()) << i;
    }
}

TEST_F(StringHasherTest, namesSpellingDigestsSortByTheirStringsAge)  // NOLINT
{
    // ElementNameComp puts the name of the older string first, which a
    // table of counted ids gives by its numbers; one that spells digests
    // gives no such numbers, and orders by the strings' ids instead while an
    // ElementNameOrder names it (docs/StringTableContentIds.md)
    Base::Reference<App::StringHasher> table(new App::StringHasher);
    table->setContentIds(true);
    std::vector<App::StringIDRef> made;
    for (int i = 0; i < 12; ++i) {
        made.push_back(table->getID(("edge " + std::to_string(i)).c_str()));
    }
    // Two whose spellings go the other way from their age
    const App::StringIDRef* older = nullptr;
    const App::StringIDRef* newer = nullptr;
    for (std::size_t i = 0; i + 1 < made.size() && !older; ++i) {
        for (std::size_t j = i + 1; j < made.size(); ++j) {
            if (made[i].spelled() > made[j].spelled()) {
                older = &made[i];
                newer = &made[j];
                break;
            }
        }
    }
    ASSERT_TRUE(older);
    const Data::MappedName a((older->toString() + ";:H1,E").c_str());
    const Data::MappedName b((newer->toString() + ";:H1,E").c_str());
    Data::ElementNameComp comp;
    // By their text, the newer first
    EXPECT_TRUE(comp(b, a));
    {
        Data::ElementNameOrder order(table.get());
        EXPECT_TRUE(comp(a, b));
        EXPECT_FALSE(comp(b, a));
        // One string: by the rest
        const Data::MappedName c((older->toString() + ";:H2,E").c_str());
        EXPECT_TRUE(comp(a, c));
    }
    EXPECT_TRUE(comp(b, a));
}

TEST_F(StringHasherTest, rowsOfAContentHeldUnderOtherIdsComeInSpelledAlike)  // NOLINT
{
    // A worker's result (docs/WorkerProcess.md sec 15, 19): its strings under
    // the ids leased it. Where this table holds the same content under its
    // own ids, a table of counted ids refuses them -- every name would be
    // spelled two ways; one that spells digests takes them, the names alike.
    for (bool content : {false, true}) {
        Base::Reference<App::StringHasher> here(new App::StringHasher);
        Base::Reference<App::StringHasher> worker(new App::StringHasher);
        here->setContentIds(content);
        worker->setContentIds(content);
        const Built mine = buildNames(*here, 0);
        worker->reserveBlock(1000);
        const Built theirs = buildNames(*worker, 0);
        std::string why;
        const bool taken = here->takeRows(worker->rows(), &why);
        EXPECT_EQ(taken, content) << why;
        if (content) {
            // The worker's id reads as the string here, held once
            auto face = here->getID(theirs.face.value());
            ASSERT_TRUE(face);
            EXPECT_EQ(face.spelled(), mine.face.spelled());
            EXPECT_EQ(face.value(), mine.face.value());
            EXPECT_TRUE(here->duplicates().empty());
            EXPECT_EQ(here->aliases().size(), worker->size());
        }
    }
}

// docs/StringTableContentIds.md sec 15: one content, one entry.

TEST_F(StringHasherTest, aContentComingInUnderAnotherIdIsHeldOnce)  // NOLINT
{
    Base::Reference<App::StringHasher> here(new App::StringHasher);
    Base::Reference<App::StringHasher> worker(new App::StringHasher);
    here->setContentIds(true);
    worker->setContentIds(true);
    const Built mine = buildNames(*here, 0);
    worker->reserveBlock(1000);
    const Built theirs = buildNames(*worker, 0);
    // And one string this table does not have, built on one it has
    const auto before = worker->size();
    auto more = worker->getID(Data::MappedName("Face9;:M;CUT"),
                              QVector<App::StringIDRef> {theirs.face});
    const auto fresh = worker->size() - before;
    const auto size = here->size();
    const auto rows = worker->rows();
    std::string why;
    std::size_t taken = 0;
    ASSERT_TRUE(here->takeRows(rows, &why, &taken)) << why;
    EXPECT_EQ(taken, rows.size());
    // The new one alone is an entry, what it is built on the entry here
    EXPECT_EQ(here->size(), size + fresh);
    EXPECT_TRUE(here->duplicates().empty());
    const auto aliases = here->aliases();
    EXPECT_EQ(aliases.size(), rows.size() - fresh);
    ASSERT_EQ(aliases.count(theirs.face.value()), 1u);
    EXPECT_EQ(aliases.at(theirs.face.value()), mine.face.value());
    auto taken9 = here->getID(more.value());
    ASSERT_TRUE(taken9);
    EXPECT_EQ(taken9.value(), more.value());
    bool onFace = false;
    for (const auto& ref : taken9.relatedIDs()) {
        onFace = onFace || ref.value() == mine.face.value();
    }
    EXPECT_TRUE(onFace);
    EXPECT_TRUE(here->hasID(theirs.edge.value()));
    // An id given once is not given again
    EXPECT_GT(here->getID("fresh").value(), more.value());
    // The same rows again change nothing: each id is held as it came
    ASSERT_TRUE(here->takeRows(rows, &why, &taken)) << why;
    EXPECT_EQ(taken, 0u);
    EXPECT_EQ(here->aliases().size(), aliases.size());
}

TEST_F(StringHasherTest, anEntryTakesTheLowerOfItsIds)  // NOLINT
{
    // The lower id is the older string: what names are ordered by, and
    // what a save writes. A reference held to the entry follows it.
    Base::Reference<App::StringHasher> here(new App::StringHasher);
    Base::Reference<App::StringHasher> worker(new App::StringHasher);
    here->setContentIds(true);
    worker->setContentIds(true);
    const Built theirs = buildNames(*worker, 0);
    here->reserveBlock(1000);
    const Built mine = buildNames(*here, 0);
    const long was = mine.face.value();
    ASSERT_GT(was, theirs.face.value());
    const auto size = here->size();
    std::string why;
    ASSERT_TRUE(here->takeRows(worker->rows(), &why)) << why;
    EXPECT_EQ(here->size(), size);
    EXPECT_EQ(mine.face.value(), theirs.face.value());
    bool onEdge = false;
    for (const auto& ref : mine.face.relatedIDs()) {
        onEdge = onEdge || ref.value() == theirs.edge.value();
    }
    EXPECT_TRUE(onEdge);
    auto old = here->getID(was);
    ASSERT_TRUE(old);
    EXPECT_EQ(old.value(), theirs.face.value());
    EXPECT_EQ(here->aliases().at(was), theirs.face.value());
    EXPECT_EQ(here->getIDBySpelling(mine.face.spelled()).value(), theirs.face.value());
    // Found by its content as before, not made again
    EXPECT_EQ(here->getID("abc").value(), theirs.plain.value());
    EXPECT_EQ(here->size(), size);
}

TEST_F(StringHasherTest, theOtherIdsOfAStringGoAsRowsAndNotIntoASave)  // NOLINT
{
    Base::Reference<App::StringHasher> here(new App::StringHasher);
    Base::Reference<App::StringHasher> worker(new App::StringHasher);
    here->setContentIds(true);
    worker->setContentIds(true);
    const Built mine = buildNames(*here, 0);
    worker->reserveBlock(1000);
    const Built theirs = buildNames(*worker, 0);
    ASSERT_TRUE(here->takeRows(worker->rows()));
    const auto aliases = here->aliases();
    ASSERT_FALSE(aliases.empty());

    // As rows: every id, in id order, and a table filled from them reads
    // each as this one does
    const auto rows = here->rows();
    EXPECT_EQ(rows.size(), here->size() + aliases.size());
    for (std::size_t i = 1; i < rows.size(); ++i) {
        EXPECT_LT(rows[i - 1].id, rows[i].id);
    }
    Base::Reference<App::StringHasher> filled(new App::StringHasher);
    filled->setContentIds(true);
    EXPECT_EQ(filled->insertRows(rows), rows.size());
    EXPECT_EQ(filled->size(), here->size());
    EXPECT_EQ(filled->aliases(), aliases);
    EXPECT_EQ(filled->getID(theirs.face.value()).value(), mine.face.value());
    // The rows a value naming the other id needs come under that id
    const auto needed = here->rowsOf({theirs.face.value()});
    ASSERT_FALSE(needed.empty());
    EXPECT_EQ(needed.back().id, theirs.face.value());
    EXPECT_EQ(needed.back().data, mine.face.deref().data());

    // A saved table holds each string once, under the id it is held by
    std::istringstream in(here->saveTable());
    Base::Reference<App::StringHasher> restored(new App::StringHasher);
    restored->restoreTable(in);
    EXPECT_EQ(restored->size(), here->size());
    EXPECT_TRUE(restored->aliases().empty());
    EXPECT_TRUE(restored->getID(mine.face.value()));
    EXPECT_FALSE(restored->getID(theirs.face.value()));
}

TEST_F(StringHasherTest, aStringBuiltOnOneOfAHigherIdIsSavedAndReadBack)  // NOLINT
{
    // A worker's string, its id from a lease given early, built on a string
    // this table made after: the reference is to a higher id
    Base::Reference<App::StringHasher> here(new App::StringHasher);
    here->setContentIds(true);
    const long block = here->reserveBlock(16);
    for (int i = 0; i < 40; ++i) {
        here->getID(("filler" + std::to_string(i)).c_str());
    }
    auto later = here->getID("later");
    ASSERT_GT(later.value(), block + 16);
    App::StringHasher::Row row;
    row.id = block + 1;
    row.flags = 0;
    row.data = "built";
    row.sids.emplace_back(later.value(), 0);
    ASSERT_EQ(here->insertRows({row}), 1u);
    auto built = here->getID(block + 1);
    ASSERT_TRUE(built);
    std::istringstream in(here->saveTable());
    Base::Reference<App::StringHasher> restored(new App::StringHasher);
    ASSERT_NO_THROW(restored->restoreTable(in));
    auto back = restored->getID(block + 1);
    ASSERT_TRUE(back);
    ASSERT_EQ(back.relatedIDs().size(), 1);
    EXPECT_EQ(back.relatedIDs()[0].value(), later.value());
}

TEST_F(StringHasherTest, aTableSavedInIdOrderWithAReferenceForwardIsRead)  // NOLINT
{
    // What a build before the references were written ahead saved: the
    // rows in id order, one referring to a row after it. Made here by
    // putting the rows of a saved table, each said in full, back in that
    // order.
    const bool relative = App::DocumentParams::getRelativeStringID();
    App::DocumentParams::setRelativeStringID(false);
    Base::Reference<App::StringHasher> here(new App::StringHasher);
    here->setContentIds(true);
    const long block = here->reserveBlock(16);
    auto later = here->getID(Data::MappedName(Data::MappedName("Edge1"), ";:M;FUS;:Hb:7,F"),
                             QVector<App::StringIDRef>());
    const std::string postfix = ";:G" + later.toString() + ";FUS;:Hb:7,F";
    App::StringHasher::Row row;
    row.id = block + 1;
    row.flags = static_cast<int>(App::StringID::Flag::Postfixed);
    row.data = "Face2";
    row.postfix = postfix.c_str();
    row.sids.emplace_back(later.value(), 0);
    ASSERT_EQ(here->insertRows({row}), 1u);
    const std::string saved = here->saveTable();
    App::DocumentParams::setRelativeStringID(relative);

    std::istringstream lines(saved);
    std::string header;
    std::getline(lines, header);
    std::vector<std::pair<long, std::string>> rows;
    std::string trailer;
    for (std::string line; std::getline(lines, line);) {
        if (line.rfind("StringTable", 0) == 0 || !trailer.empty()) {
            trailer += line + "\n";
            continue;
        }
        rows.emplace_back(std::strtol(line.c_str(), nullptr, 16), line);
    }
    ASSERT_EQ(rows.size(), here->size());
    // Written ahead of the row that refers to it ...
    bool ahead = false;
    for (std::size_t i = 1; i < rows.size(); ++i) {
        ahead = ahead || rows[i].first < rows[i - 1].first;
    }
    EXPECT_TRUE(ahead);
    // ... and as it was before: in id order
    std::sort(rows.begin(), rows.end());
    std::string old = header + "\n";
    for (const auto& r : rows) {
        old += r.second + "\n";
    }
    old += trailer;
    std::istringstream in(old);
    Base::Reference<App::StringHasher> restored(new App::StringHasher);
    ASSERT_NO_THROW(restored->restoreTable(in));
    EXPECT_EQ(restored->size(), here->size());
    auto back = restored->getID(block + 1);
    ASSERT_TRUE(back);
    EXPECT_EQ(back.deref().postfix(), row.postfix);
    EXPECT_EQ(back.deref().digestText(), here->getID(block + 1).deref().digestText());
}

TEST_F(StringHasherTest, rowsReferringToOneFurtherOnComeIn)  // NOLINT
{
    // As rows, in id order, the reference forward
    Base::Reference<App::StringHasher> made(new App::StringHasher);
    made->setContentIds(true);
    const long block = made->reserveBlock(16);
    auto later = made->getID("later");
    App::StringHasher::Row row;
    row.id = block + 1;
    row.data = "built";
    row.sids.emplace_back(later.value(), 0);
    ASSERT_EQ(made->insertRows({row}), 1u);
    const auto rows = made->rows();
    ASSERT_EQ(rows.size(), 2u);
    ASSERT_EQ(rows.front().id, block + 1);

    Base::Reference<App::StringHasher> filled(new App::StringHasher);
    filled->setContentIds(true);
    std::size_t conflicts = 0;
    EXPECT_EQ(filled->insertRows(rows, &conflicts), 2u);
    EXPECT_EQ(conflicts, 0u);
    ASSERT_TRUE(filled->getID(block + 1));
    EXPECT_EQ(filled->getID(block + 1).relatedIDs()[0].value(), later.value());

    Base::Reference<App::StringHasher> took(new App::StringHasher);
    took->setContentIds(true);
    std::string why;
    EXPECT_TRUE(took->takeRows(rows, &why)) << why;
    EXPECT_EQ(took->size(), 2u);

    Base::Reference<App::StringHasher> merged(new App::StringHasher);
    merged->setContentIds(true);
    EXPECT_TRUE(merged->merge(*made));
    EXPECT_EQ(merged->size(), 2u);
    // One that refers to nothing given is still left out
    row.id = block + 2;
    row.data = "orphan";
    row.sids = {{9999, 0}};
    EXPECT_EQ(filled->insertRows({row}, &conflicts), 0u);
    EXPECT_EQ(conflicts, 1u);
}

TEST_F(StringHasherTest, aLeaseBelowAnIdTakenInSinceIsLetGo)  // NOLINT
{
    // A worker's ids come from a range leased it once. Its pool goes on
    // giving ids above that range, and the worker reads those strings at
    // its next job: an id of the old range for a string built on one of
    // them would be below what it refers to, which a table cannot be read
    // back with. The rest of the range is let go and another asked for.
    auto worker = workerOf(*Hasher(), 16);
    auto lease = worker->lease();
    ASSERT_TRUE(lease);
    int asked = 0;
    bool stale = false;
    lease->more = [&](long& first, long& count) {
        ++asked;
        stale = lease->stale;
        count = 16;
        first = Hasher()->reserveBlock(count);
        return first > 0;
    };
    auto first = worker->getID("W1");
    EXPECT_EQ(asked, 0);
    auto later = Hasher()->getID("later");
    ASSERT_GT(later.value(), first.value());
    // Nothing above it read yet: the range goes on
    auto second = worker->getID("W2");
    EXPECT_EQ(second.value(), first.value() + 1);
    EXPECT_EQ(asked, 0);
    // The pool's strings read, as at a move
    worker->insertRows(Hasher()->rows());
    auto built = worker->getID(Data::MappedName("Face1;:M;CUT"),
                               QVector<App::StringIDRef> {worker->getID("later")});
    EXPECT_EQ(asked, 1);
    EXPECT_TRUE(stale);
    EXPECT_FALSE(lease->stale);
    EXPECT_EQ(lease->dropped, 1);
    EXPECT_GT(built.value(), later.value());
    for (const auto& ref : built.relatedIDs()) {
        EXPECT_LT(ref.value(), built.value());
    }
    // And on from there, nothing asked
    EXPECT_GT(worker->getID("W3").value(), built.value());
    EXPECT_EQ(asked, 1);
}

TEST_F(StringHasherTest, compactLetsGoTheOtherIdsNothingKeptUses)  // NOLINT
{
    Base::Reference<App::StringHasher> here(new App::StringHasher);
    Base::Reference<App::StringHasher> worker(new App::StringHasher);
    here->setContentIds(true);
    worker->setContentIds(true);
    Built mine = buildNames(*here, 0);
    worker->reserveBlock(1000);
    const Built theirs = buildNames(*worker, 0);
    ASSERT_TRUE(here->takeRows(worker->rows()));
    const long face = mine.face.value();
    const long edge = mine.edge.value();
    const long otherFace = theirs.face.value();
    const long otherEdge = theirs.edge.value();
    ASSERT_EQ(here->aliases().count(otherFace), 1u);

    // Used by what memory does not hold (a value of the log) under the
    // other id of the face: that id stays, the others go, their strings
    // staying while a reference holds them
    auto dropped = here->compact([otherFace](long id) { return id == otherFace; });
    EXPECT_EQ(here->aliases().size(), 1u);
    EXPECT_TRUE(here->hasID(otherFace));
    EXPECT_FALSE(here->hasID(otherEdge));
    EXPECT_NE(std::find(dropped.begin(), dropped.end(), otherEdge), dropped.end());
    EXPECT_EQ(std::find(dropped.begin(), dropped.end(), otherFace), dropped.end());
    EXPECT_TRUE(here->hasID(face));

    // No reference left: the string stays for its other id's sake, and
    // what it is built from with it
    mine = Built();
    dropped = here->compact([otherFace](long id) { return id == otherFace; });
    EXPECT_TRUE(here->hasID(face));
    EXPECT_TRUE(here->hasID(edge));
    EXPECT_EQ(here->getID(otherFace).value(), face);

    // Nothing uses it: the string and its other id go together
    dropped = here->compact();
    EXPECT_FALSE(here->hasID(face));
    EXPECT_FALSE(here->hasID(otherFace));
    EXPECT_TRUE(here->aliases().empty());
    EXPECT_NE(std::find(dropped.begin(), dropped.end(), otherFace), dropped.end());
    EXPECT_NE(std::find(dropped.begin(), dropped.end(), face), dropped.end());
}
