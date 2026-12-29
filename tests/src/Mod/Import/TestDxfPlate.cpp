// SPDX-License-Identifier: LGPL-2.1-or-later

#include <gtest/gtest.h>

#include <chrono>
#include <cstdlib>
#include <string>
#include <thread>

#ifdef _WIN32
# include <windows.h>
#else
# include <sys/resource.h>
#endif

#include <Base/Exception.h>
#include <Base/FileInfo.h>
#include <Base/Stream.h>
#include <Mod/Import/App/dxf/dxf.h>

// The boiler plate files a DXF is written round (Mod/Import/DxfPlate). One
// that is there and can not be read was read for ever: the loop asked for the
// end of the file, which a read that fails never comes to, and added a line to
// the text each time (register 1364).

namespace
{

/// Ends this process with 9 after a while, and gives it no more than 2 GB: a
/// read that does not end takes all the memory there is
void bound()
{
#ifdef _WIN32
    JOBOBJECT_EXTENDED_LIMIT_INFORMATION info {};
    info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_PROCESS_MEMORY;
    info.ProcessMemoryLimit = SIZE_T(2) << 30;
    HANDLE job = CreateJobObjectW(nullptr, nullptr);
    if (!job || !SetInformationJobObject(job, JobObjectExtendedLimitInformation, &info, sizeof(info))
        || !AssignProcessToJobObject(job, GetCurrentProcess())) {
        std::_Exit(8);
    }
#elif defined(__linux__)
    const rlimit limit {rlim_t(2) << 30, rlim_t(2) << 30};
    if (setrlimit(RLIMIT_DATA, &limit) != 0) {
        std::_Exit(8);
    }
#endif
    std::thread([] {
        std::this_thread::sleep_for(std::chrono::seconds(10));
        std::_Exit(9);
    }).detach();
}

class PlateWriter: public CDxfWrite
{
public:
    using CDxfWrite::CDxfWrite;
    using CDxfWrite::getPlateFile;
};

class DxfPlateTest: public ::testing::Test
{
protected:
    void SetUp() override
    {
        name = Base::FileInfo::getTempFileName("fc_dxf_plate");
    }

    void TearDown() override
    {
        Base::FileInfo(name).deleteFile();
        Base::FileInfo(name + ".dxf").deleteFile();
        Base::FileInfo(name + ".rub").deleteFile();
        Base::FileInfo(name + ".dir").deleteDirectory();
    }

    std::string plate(const std::string& file) const
    {
        return PlateWriter((name + ".dxf").c_str()).getPlateFile(file);
    }

    std::string name;
};

}  // namespace

TEST_F(DxfPlateTest, aPlateIsCopiedLineByLine)
{
    const std::string file = name + ".rub";
    {
        Base::ofstream out(Base::FileInfo(file), std::ios::out | std::ios::binary);
        out << "  0\nSECTION\n\n  2\nHEADER\n";
    }
    EXPECT_EQ(plate(file), "  0\nSECTION\n\n  2\nHEADER\n");
}

// It was left out with no word
TEST_F(DxfPlateTest, aLastLineWithNoLineEndIsCopied)
{
    const std::string file = name + ".rub";
    {
        Base::ofstream out(Base::FileInfo(file), std::ios::out | std::ios::binary);
        out << "  0\nENDSEC\n  0\nEOF";
    }
    EXPECT_EQ(plate(file), "  0\nENDSEC\n  0\nEOF\n");
}

// The reader asks whether the last read went well before each record. A last
// line with no line end has been read well.
TEST_F(DxfPlateTest, aFileWithNoLineEndIsReadToItsLastLine)
{
    const std::string file = name + ".dxf";
    const std::string text = "0\nSECTION\n2\nENTITIES\n0\nLINE\n10\n1\n20\n2\n0\nENDSEC";
    for (const char* end : {"", "\n", "\n0\nEOF", "\n0\nEOF\n"}) {
        {
            Base::ofstream out(Base::FileInfo(file), std::ios::out | std::ios::binary);
            out << text << end;
        }
        // a section with no ENDSEC is refused
        CDxfRead reader(file);
        EXPECT_NO_THROW(reader.DoRead()) << "ending in '" << end << "'";
    }
    {
        Base::ofstream out(Base::FileInfo(file), std::ios::out | std::ios::binary);
        out << text.substr(0, text.size() - 7);
    }
    CDxfRead reader(file);
    EXPECT_THROW(reader.DoRead(), Base::Exception);
}

TEST_F(DxfPlateTest, aPlateOfNothingAndNoneAreNothing)
{
    const std::string file = name + ".rub";
    EXPECT_EQ(plate(file), "");
    {
        Base::ofstream out(Base::FileInfo(file), std::ios::out | std::ios::binary);
    }
    EXPECT_EQ(plate(file), "");
}

// A folder is there and may be read, as far as is asked before, and no line of
// it can be: on Windows it does not open, elsewhere the first read fails. In a
// process of its own, held to a time and to a size.
TEST_F(DxfPlateTest, aPlateThatCannotBeReadEnds)
{
    GTEST_FLAG_SET(death_test_style, "threadsafe");
    const std::string folder = name + ".dir";
    EXPECT_EXIT(
        {
            Base::FileInfo(folder).createDirectory();
            if (!Base::FileInfo(folder).isReadable()) {
                std::_Exit(7);
            }
            bound();
            const bool nothing = plate(folder).empty();
            Base::FileInfo(folder).deleteDirectory();
            std::_Exit(nothing ? 0 : 6);
        },
        ::testing::ExitedWithCode(0),
        "");
}
