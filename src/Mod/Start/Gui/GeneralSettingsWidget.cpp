// SPDX-License-Identifier: LGPL-2.1-or-later
/****************************************************************************
 *                                                                          *
 *   Copyright (c) 2024 The FreeCAD Project Association AISBL               *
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

#include "PreCompiled.h"

#include <Gui/ViewParams.h>
#ifndef _PreComp_
#include <QApplication>
#include <QComboBox>
#include <QGridLayout>
#include <QHBoxLayout>
#include <QLabel>
#include <QLayout>
#include <QToolButton>
#include <QVBoxLayout>
#include <QWidget>
#endif

#include "GeneralSettingsWidget.h"
#include "MouseStyleWidget.h"
#include <App/Application.h>
#include <App/UnitsParams.h>
#include <Base/Parameter.h>
#include <Base/UnitsApi.h>
#include <Gui/Language/Translator.h>
#include <Gui/NavigationStyle.h>

using namespace StartGui;

namespace
{
constexpr int extraSpace {36};  // between one box and the next one's name
}

GeneralSettingsWidget::GeneralSettingsWidget(QWidget* parent)
    : QWidget(parent)
    , _languageLabel {nullptr}
    , _unitSystemLabel {nullptr}
    , _navigationStyleLabel {nullptr}
    , _languageComboBox {nullptr}
    , _unitSystemComboBox {nullptr}
    , _navigationStyleComboBox {nullptr}
    , _mouseStyleWidget {nullptr}
{
    setObjectName(QLatin1String("GeneralSettingsWidget"));
    setupUi();
    qApp->installEventFilter(this);
}

void GeneralSettingsWidget::setupUi()
{
    if (layout()) {
        qDeleteAll(findChildren<QWidget*>(QString(), Qt::FindDirectChildrenOnly));
        delete layout();
        _boxLayout = nullptr;
    }
    _languageLabel = new QLabel;
    _navigationStyleLabel = new QLabel;
    _unitSystemLabel = new QLabel;
    _mouseStyleWidget = new MouseStyleWidget;
    createLanguageComboBox();
    createUnitSystemComboBox();
    createNavigationStyleComboBox();
    auto outerLayout = new QVBoxLayout(this);
    outerLayout->addWidget(_mouseStyleWidget);
    setBeside(true);
    retranslateUi();
}

int GeneralSettingsWidget::widthOf(bool beside) const
{
    const int spacing = std::max(0, layout()->spacing());
    int row = 0;
    int widest = 0;
    for (const auto& [label, box] : {std::pair<QWidget*, QWidget*>(_languageLabel, _languageComboBox),
                                     std::pair<QWidget*, QWidget*>(_unitSystemLabel, _unitSystemComboBox),
                                     std::pair<QWidget*, QWidget*>(_navigationStyleLabel,
                                                                   _navigationStyleComboBox)}) {
        row += label->minimumSizeHint().width() + box->minimumSizeHint().width() + 2 * spacing;
        widest = std::max(widest, box->minimumSizeHint().width());
    }
    const int labels = std::max({_languageLabel->minimumSizeHint().width(),
                                 _unitSystemLabel->minimumSizeHint().width(),
                                 _navigationStyleLabel->minimumSizeHint().width()});
    const QMargins margins = layout()->contentsMargins();
    return margins.left() + margins.right()
        + (beside ? row - spacing + 2 * extraSpace : labels + spacing + widest);
}

QSize GeneralSettingsWidget::sizeHint() const
{
    const QSize hint = QWidget::sizeHint();
    return {std::max(hint.width(), widthOf(true)), hint.height()};
}

QSize GeneralSettingsWidget::minimumSizeHint() const
{
    const QMargins margins = layout()->contentsMargins();
    return {std::max(widthOf(false),
                     _mouseStyleWidget->minimumSizeHint().width() + margins.left()
                         + margins.right()),
            QWidget::minimumSizeHint().height()};
}

void GeneralSettingsWidget::arrange()
{
    if (_boxLayout && _mouseStyleWidget) {
        setBeside(widthOf(true) <= width());
    }
}

bool GeneralSettingsWidget::event(QEvent* event)
{
    if (event->type() == QEvent::LayoutRequest) {
        arrange();  // a look or a language has boxes of another size
    }
    return QWidget::event(event);
}

void GeneralSettingsWidget::resizeEvent(QResizeEvent* event)
{
    QWidget::resizeEvent(event);
    arrange();
}

void GeneralSettingsWidget::setBeside(bool beside)
{
    if (_boxLayout && beside == _beside) {
        return;
    }
    _beside = beside;
    delete _boxLayout;
    auto outerLayout = static_cast<QVBoxLayout*>(layout());
    if (!beside) {
        // the style above the band that shows it
        auto grid = new QGridLayout;
        grid->addWidget(_languageLabel, 0, 0);
        grid->addWidget(_languageComboBox, 0, 1);
        grid->addWidget(_unitSystemLabel, 1, 0);
        grid->addWidget(_unitSystemComboBox, 1, 1);
        grid->addWidget(_navigationStyleLabel, 2, 0);
        grid->addWidget(_navigationStyleComboBox, 2, 1);
        outerLayout->insertLayout(0, grid);
        _boxLayout = grid;
        return;
    }
    auto mainLayout = new QHBoxLayout;
    outerLayout->insertLayout(0, mainLayout);
    _boxLayout = mainLayout;
    mainLayout->addWidget(_languageLabel);
    mainLayout->addWidget(_languageComboBox);
    mainLayout->addSpacing(extraSpace);
    mainLayout->addWidget(_unitSystemLabel);
    mainLayout->addWidget(_unitSystemComboBox);
    mainLayout->addSpacing(extraSpace);
    mainLayout->addWidget(_navigationStyleLabel);
    mainLayout->addWidget(_navigationStyleComboBox);
}


QString GeneralSettingsWidget::createLabelText(const QString& translatedText) const
{
    static const auto h2Start = QLatin1String("<h2>");
    static const auto h2End = QLatin1String("</h2>");
    return h2Start + translatedText + h2End;
}

QComboBox* GeneralSettingsWidget::createLanguageComboBox()
{
    ParameterGrp::handle hGrp =
        App::GetApplication().GetParameterGroupByPath("User parameter:BaseApp/Preferences/General");
    auto langToStr = Gui::Translator::instance()->activeLanguage();
    QByteArray language = hGrp->GetASCII("Language", langToStr.c_str()).c_str();
    auto comboBox = new QComboBox;
    comboBox->addItem(QString::fromLatin1("English"), QByteArray("English"));
    Gui::TStringMap list = Gui::Translator::instance()->supportedLocales();
    int index {1};
    for (auto it = list.begin(); it != list.end(); ++it, ++index) {
        QByteArray lang = it->first.c_str();
        QString langname = QString::fromLatin1(lang.constData());

        if (it->second == "sr-CS") {
            // Qt does not treat sr-CS (Serbian, Latin) as a Latin-script variant by default: this
            // forces it to do so.
            it->second = "sr_Latn";
        }

        QLocale locale(QString::fromLatin1(it->second.c_str()));
        QString native = locale.nativeLanguageName();
        if (!native.isEmpty()) {
            if (native[0].isLetter()) {
                native[0] = native[0].toUpper();
            }
            langname = native;
        }

        comboBox->addItem(langname, lang);
        if (language == lang) {
            comboBox->setCurrentIndex(index);
        }
    }
    if (QAbstractItemModel* model = comboBox->model()) {
        model->sort(0);
    }
    _languageComboBox = comboBox;
    connect(_languageComboBox,
            qOverload<int>(&QComboBox::currentIndexChanged),
            this,
            &GeneralSettingsWidget::onLanguageChanged);
    return comboBox;
}

QComboBox* GeneralSettingsWidget::createUnitSystemComboBox()
{
    // Contents are created in retranslateUi()
    auto comboBox = new QComboBox;
    _unitSystemComboBox = comboBox;
    connect(_unitSystemComboBox,
            qOverload<int>(&QComboBox::currentIndexChanged),
            this,
            &GeneralSettingsWidget::onUnitSystemChanged);
    return comboBox;
}

QComboBox* GeneralSettingsWidget::createNavigationStyleComboBox()
{
    // Contents are created in retranslateUi()
    auto comboBox = new QComboBox;
    _navigationStyleComboBox = comboBox;
    connect(_navigationStyleComboBox,
            qOverload<int>(&QComboBox::currentIndexChanged),
            this,
            &GeneralSettingsWidget::onNavigationStyleChanged);
    return comboBox;
}

void GeneralSettingsWidget::onLanguageChanged(int index)
{
    if (index < 0) {
        return;  // happens when clearing the combo box in retranslateUi()
    }
    Gui::Translator::instance()->activateLanguage(
        _languageComboBox->itemData(index).toByteArray().data());
    ParameterGrp::handle hGrp =
        App::GetApplication().GetParameterGroupByPath("User parameter:BaseApp/Preferences/General");
    auto langToStr = Gui::Translator::instance()->activeLanguage();
    hGrp->SetASCII("Language", langToStr.c_str());
}

void GeneralSettingsWidget::onUnitSystemChanged(int index)
{
    if (index < 0) {
        return;  // happens when clearing the combo box in retranslateUi()
    }
    Base::UnitsApi::setSchema(static_cast<Base::UnitSystem>(index));
    App::UnitsParams::setUserSchema(index);
}

void GeneralSettingsWidget::onNavigationStyleChanged(int index)
{
    if (index < 0) {
        return;  // happens when clearing the combo box in retranslateUi()
    }
    auto navStyleName = _navigationStyleComboBox->itemData(index).toByteArray();
    ParameterGrp::handle hGrp =
        App::GetApplication().GetParameterGroupByPath("User parameter:BaseApp/Preferences/View");
    hGrp->SetASCII("NavigationStyle", navStyleName.constData());
    showMouseStyle();
}

void GeneralSettingsWidget::showMouseStyle()
{
    const QByteArray style = _navigationStyleComboBox->currentData().toByteArray();
    _mouseStyleWidget->setStyle(Base::Type::fromName(style.constData()));
}

bool GeneralSettingsWidget::eventFilter(QObject* object, QEvent* event)
{
    if (object == this && event->type() == QEvent::LanguageChange) {
        this->retranslateUi();
    }
    return QWidget::eventFilter(object, event);
}

void GeneralSettingsWidget::retranslateUi()
{
    _languageLabel->setText(createLabelText(tr("Language")));
    _unitSystemLabel->setText(createLabelText(tr("Unit System")));

    _unitSystemComboBox->clear();
    auto userSchema = App::UnitsParams::getUserSchema();
    int num = static_cast<int>(Base::UnitSystem::NumUnitSystemTypes);
    for (int i = 0; i < num; i++) {
        QString item = QString::fromStdString(Base::UnitsApi::getDescription(static_cast<Base::UnitSystem>(i)));
        _unitSystemComboBox->addItem(item, i);
    }
    _unitSystemComboBox->setCurrentIndex(userSchema);

    _navigationStyleLabel->setText(createLabelText(tr("Navigation Style")));
    _navigationStyleComboBox->clear();
    ParameterGrp::handle hGrpNav =
        App::GetApplication().GetParameterGroupByPath("User parameter:BaseApp/Preferences/View");
    auto navStyleName =
        hGrpNav->GetASCII("NavigationStyle", Gui::ViewParams::defaultNavigationStyle().c_str());
    std::map<Base::Type, std::string> styles = Gui::UserNavigationStyle::getUserFriendlyNames();
    for (const auto& style : styles) {
        QByteArray data(style.first.getName());
        QString name = QApplication::translate(style.first.getName(), style.second.c_str());
        _navigationStyleComboBox->addItem(name, data);
        if (navStyleName == style.first.getName()) {
            _navigationStyleComboBox->setCurrentIndex(_navigationStyleComboBox->count() - 1);
        }
    }
    showMouseStyle();
}
