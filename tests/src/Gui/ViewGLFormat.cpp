/***************************************************************************
 *   Copyright (c) 2026 FreeCAD contributors                               *
 *                                                                         *
 *   This file is part of the FreeCAD CAx development system.              *
 *                                                                         *
 *   This library is free software; you can redistribute it and/or         *
 *   modify it under the terms of the GNU Library General Public           *
 *   License as published by the Free Software Foundation; either          *
 *   version 2 of the License, or (at your option) any later version.      *
 *                                                                         *
 *   This library  is distributed in the hope that it will be useful,      *
 *   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the         *
 *   GNU Library General Public License for more details.                  *
 *                                                                         *
 *   You should have received a copy of the GNU Library General Public     *
 *   License along with this library; see the file COPYING.LIB. If not,    *
 *   write to the Free Software Foundation, Inc., 59 Temple Place,         *
 *   Suite 330, Boston, MA  02111-1307, USA                                *
 *                                                                         *
 ***************************************************************************/

/// The GL format a 3D view asks for (src/Gui/Quarter/QuarterWidget.cpp).
///
/// Its callers build the format from scratch -- QtGLFormat(), a sample
/// count set on it -- so its renderable type was "default", and Qt's
/// Wayland plugin makes that OpenGL ES on NVIDIA's EGL while the
/// application's default format asks for desktop GL (Gui::preAppSetup). The
/// view's ES context then shared with nothing (the renderer's frame never
/// reached it: a black view) and gave Coin a GL version it read as 0.0 (a
/// null vertex array entry point called at the first draw). The widget now
/// takes the default format's renderable type when its caller left it
/// unset.
///
/// What a context the platform then makes is the platform's; what is
/// claimed here is what the widget ASKS for, which needs no display and no
/// GPU: the widgets are built and never shown, under the offscreen
/// platform, so a context is never made. That catches the format on every
/// box, where the context it leads to is seen only on NVIDIA under Wayland
/// (tests/gui/wayland-desktop-gl.py).

// First: on Windows it defines QUARTER_DLL (and COIN_DLL) for code outside
// those libraries; Quarter's Basic.h refuses to compile without one.
#include <FCConfig.h>

#include <gtest/gtest.h>

#include <array>
#include <memory>

#include <QApplication>
#include <QOpenGLWidget>
#include <QSurfaceFormat>

#include <Inventor/SoDB.h>

#include <App/Application.h>

#include <Gui/Quarter/Quarter.h>
#include <Gui/Quarter/QuarterWidget.h>

namespace
{

QApplication* app = nullptr;

class ViewGLFormatTest: public ::testing::Test
{
protected:
    static void SetUpTestSuite()
    {
        if (!SoDB::isInitialized()) {
            SoDB::init();
        }
        App::Application::Config()["ExeName"] = "ViewGLFormat_tests_run";
        int argc = 1;
        static std::array<char, 32> exename {"ViewGLFormat_tests_run"};
        std::array<char*, 2> argv {exename.data(), nullptr};
        App::Application::init(argc, argv.data());
        // no display, and none wanted: no widget here is shown
        qputenv("QT_QPA_PLATFORM", "offscreen");
        static int qargc = 1;
        static std::array<char, 32> qexe {"ViewGLFormat_tests_run"};
        static std::array<char*, 2> qargv {qexe.data(), nullptr};
        app = new QApplication(qargc, qargv.data());
        SIM::Coin3D::Quarter::Quarter::init(false);
    }

    void SetUp() override
    {
        saved = QSurfaceFormat::defaultFormat();
    }
    void TearDown() override
    {
        QSurfaceFormat::setDefaultFormat(saved);
    }

    static void setDefaultType(QSurfaceFormat::RenderableType type)
    {
        QSurfaceFormat fmt = QSurfaceFormat::defaultFormat();
        fmt.setRenderableType(type);
        QSurfaceFormat::setDefaultFormat(fmt);
    }

    /// what the view's GL widget asks for, built from `format` as a
    /// QuarterWidget caller builds it, and never shown
    static QSurfaceFormat requested(const QSurfaceFormat& format)
    {
        auto view = std::make_unique<SIM::Coin3D::Quarter::QuarterWidget>(format);
        auto gl = qobject_cast<QOpenGLWidget*>(view->viewport());
        return gl ? gl->format() : QSurfaceFormat();
    }

    QSurfaceFormat saved;
};

}  // namespace

TEST_F(ViewGLFormatTest, aFormatBuiltFromScratchTakesTheDefaultFormatsRenderableType)
{
    // as Gui::preAppSetup has it on Linux: desktop GL by name
    setDefaultType(QSurfaceFormat::OpenGL);
    // View3DInventor's: a format of its own, a sample count on it
    QSurfaceFormat withSamples;
    withSamples.setSamples(4);
    EXPECT_EQ(requested(withSamples).renderableType(), QSurfaceFormat::OpenGL);
    EXPECT_EQ(requested(withSamples).samples(), 4);
    // QuarterWidget's own default: QtGLFormat()
    EXPECT_EQ(requested(QSurfaceFormat()).renderableType(), QSurfaceFormat::OpenGL);
}

TEST_F(ViewGLFormatTest, aRenderableTypeTheCallerChoseIsKept)
{
    setDefaultType(QSurfaceFormat::OpenGL);
    QSurfaceFormat es;
    es.setRenderableType(QSurfaceFormat::OpenGLES);
    EXPECT_EQ(requested(es).renderableType(), QSurfaceFormat::OpenGLES);
}

TEST_F(ViewGLFormatTest, aDefaultFormatThatChoseNothingChangesNothing)
{
    // Windows and macOS: the default format names no type, and neither does
    // the view's
    setDefaultType(QSurfaceFormat::DefaultRenderableType);
    EXPECT_EQ(requested(QSurfaceFormat()).renderableType(),
              QSurfaceFormat::DefaultRenderableType);
}
