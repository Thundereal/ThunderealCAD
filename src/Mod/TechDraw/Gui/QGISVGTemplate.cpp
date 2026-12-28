/***************************************************************************
 *   Copyright (c) 2012-2014 Luke Parry <l.parry@warwick.ac.uk>            *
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

#include "PreCompiled.h"
#ifndef _PreComp_
# include <QDomDocument>
# include <QFile>
# include <QGraphicsColorizeEffect>
# include <QGraphicsEffect>
# include <QGraphicsSvgItem>
# include <QPen>
# include <QSvgRenderer>
# include <QRegularExpression>
# include <QRegularExpressionMatch>
#endif// #ifndef _PreComp_

#include <App/Application.h>
#include <Base/Console.h>
#include <Base/Parameter.h>
#include <Base/Tools.h>

#include <Mod/TechDraw/App/DrawSVGTemplate.h>
#include <Mod/TechDraw/App/DrawUtil.h>
#include <Mod/TechDraw/App/XMLQuery.h>

#include "QGISVGTemplate.h"
#include "PreferencesGui.h"
#include "QGSPage.h"
#include "Rez.h"
#include "TemplateTextField.h"
#include "ViewProviderPage.h"
#include "ZVALUE.h"


using namespace TechDrawGui;
using namespace TechDraw;

QGISVGTemplate::QGISVGTemplate(QGSPage* scene) : QGITemplate(scene)
{

    m_svgItem = new QGraphicsSvgItem(this);
    m_svgRender = new QSvgRenderer();

    m_svgItem->setSharedRenderer(m_svgRender);

    m_svgItem->setFlags(QGraphicsItem::ItemClipsToShape);
    m_svgItem->setCacheMode(QGraphicsItem::NoCache);

    addToGroup(m_svgItem);

    m_svgItem->setZValue(ZVALUE::SVGTEMPLATE);
    setZValue(ZVALUE::SVGTEMPLATE);
}

QGISVGTemplate::~QGISVGTemplate() { delete m_svgRender; }

void QGISVGTemplate::openFile(const QFile& file) { Q_UNUSED(file); }

namespace
{
// the factor text is drawn at inside a 1/kTextScale scale (register 578)
constexpr double kTextScale = 10.0;

const QRegularExpression& numberRx()
{
    // a number and its unit, as SVG writes lengths: "2.5px", "-3e2", "12"
    static const QRegularExpression rx(
        QStringLiteral("([-+]?(?:[0-9]+\\.?[0-9]*|\\.[0-9]+)(?:[eE][-+]?[0-9]+)?)([a-zA-Z%]*)"));
    return rx;
}

// each number in \a value times the scale; a relative one (%, em, ex) left as it is
QString scaledLengths(const QString& value)
{
    QString out;
    qsizetype last = 0;
    auto it = numberRx().globalMatch(value);
    while (it.hasNext()) {
        const QRegularExpressionMatch m = it.next();
        out += value.mid(last, m.capturedStart() - last);
        const QString unit = m.captured(2);
        if (unit == QLatin1String("%") || unit == QLatin1String("em")
            || unit == QLatin1String("ex")) {
            out += m.captured(0);
        }
        else {
            out += QString::number(m.captured(1).toDouble() * kTextScale, 'g', 12) + unit;
        }
        last = m.capturedEnd();
    }
    return out + value.mid(last);
}

// the lengths of a text or one of its parts: its position, its font size,
// spacing and stroke, as attributes and in its style
void scaleTextLengths(QDomElement& element)
{
    static const char* const positions[] = {"x", "y", "dx", "dy"};
    for (const char* name : positions) {
        const QString key = QString::fromLatin1(name);
        if (element.hasAttribute(key)) {
            element.setAttribute(key, scaledLengths(element.attribute(key)));
        }
    }
    static const char* const lengths[] = {"font-size", "letter-spacing", "word-spacing",
                                          "stroke-width"};
    for (const char* name : lengths) {
        const QString key = QString::fromLatin1(name);
        if (element.hasAttribute(key)) {
            element.setAttribute(key, scaledLengths(element.attribute(key)));
        }
    }
    QString style = element.attribute(QStringLiteral("style"));
    if (!style.isEmpty()) {
        static const QRegularExpression styleRx(QStringLiteral(
            "(font-size|letter-spacing|word-spacing|stroke-width|line-height)\\s*:\\s*([^;]+)"));
        QString out;
        qsizetype last = 0;
        auto it = styleRx.globalMatch(style);
        while (it.hasNext()) {
            const QRegularExpressionMatch m = it.next();
            out += style.mid(last, m.capturedStart(2) - last);
            const QString value = m.captured(2);
            // a unitless line height is a factor of the font size: as it is
            const bool factor = m.captured(1) == QLatin1String("line-height")
                && !value.contains(QRegularExpression(QStringLiteral("[a-zA-Z%]")));
            out += factor ? value : scaledLengths(value);
            last = m.capturedEnd(2);
        }
        element.setAttribute(QStringLiteral("style"), out + style.mid(last));
    }
    for (QDomElement child = element.firstChildElement(); !child.isNull();
         child = child.nextSiblingElement()) {
        scaleTextLengths(child);
    }
}

// the absolute font size \a element has from itself or what it is in, empty if none
QString inheritedFontSize(const QDomElement& element)
{
    static const QRegularExpression styleRx(
        QStringLiteral("font-size\\s*:\\s*([^;]+)"));
    for (QDomNode node = element; !node.isNull(); node = node.parentNode()) {
        const QDomElement e = node.toElement();
        if (e.isNull()) {
            continue;
        }
        QString size;
        const QRegularExpressionMatch m = styleRx.match(e.attribute(QStringLiteral("style")));
        if (m.hasMatch()) {
            size = m.captured(1).trimmed();
        }
        else if (e.hasAttribute(QStringLiteral("font-size"))) {
            size = e.attribute(QStringLiteral("font-size")).trimmed();
        }
        if (size.isEmpty()) {
            continue;
        }
        if (size.endsWith(QLatin1Char('%')) || size.endsWith(QLatin1String("em"))
            || size.endsWith(QLatin1String("ex"))) {
            return {};  // relative to what it is in: left as it is
        }
        return size;
    }
    return {};
}
// whether every part of \a element that holds characters has an absolute
// font size of its own, or from a part it is in below \a element
bool partsSized(const QDomElement& element, bool sized)
{
    static const QRegularExpression styleRx(
        QStringLiteral("font-size\\s*:\\s*([^;]+)"));
    QString size;
    const QRegularExpressionMatch m = styleRx.match(element.attribute(QStringLiteral("style")));
    if (m.hasMatch()) {
        size = m.captured(1).trimmed();
    }
    else if (element.hasAttribute(QStringLiteral("font-size"))) {
        size = element.attribute(QStringLiteral("font-size")).trimmed();
    }
    if (!size.isEmpty()) {
        sized = !(size.endsWith(QLatin1Char('%')) || size.endsWith(QLatin1String("em"))
                  || size.endsWith(QLatin1String("ex")));
    }
    for (QDomNode node = element.firstChild(); !node.isNull(); node = node.nextSibling()) {
        if (node.isText() && !node.nodeValue().trimmed().isEmpty() && !sized) {
            return false;
        }
        if (node.isElement() && !partsSized(node.toElement(), sized)) {
            return false;
        }
    }
    return true;
}
}  // namespace

QByteArray QGISVGTemplate::textAtItsSize(const QByteArray& svg)
{
    QDomDocument doc;
    if (!doc.setContent(svg)) {
        return svg;
    }
    QDomNodeList texts = doc.elementsByTagName(QStringLiteral("text"));
    bool changed = false;
    for (int i = 0; i < texts.size(); ++i) {
        QDomElement text = texts.at(i).toElement();
        // a text sized from what it is in, or whose every part with characters
        // is sized; one drawn at Qt's default size somewhere is left as it is
        const QString size = inheritedFontSize(text);
        if (size.isEmpty() && !partsSized(text, false)) {
            continue;
        }
        // the size it takes from what it is in, made its own before scaling
        if (!size.isEmpty() && !text.hasAttribute(QStringLiteral("font-size"))
            && !text.attribute(QStringLiteral("style")).contains(QStringLiteral("font-size"))) {
            text.setAttribute(QStringLiteral("font-size"), size);
        }
        scaleTextLengths(text);
        // after the text's own transform, so a rotation or a move of it stays
        const QString transform = text.attribute(QStringLiteral("transform"));
        const QString shrink = QStringLiteral("scale(%1)").arg(1.0 / kTextScale);
        text.setAttribute(QStringLiteral("transform"),
                          transform.isEmpty() ? shrink : transform + QLatin1Char(' ') + shrink);
        changed = true;
    }
    return changed ? doc.toByteArray() : svg;
}

void QGISVGTemplate::load(const QByteArray& svgCode)
{
    m_svgRender->load(textAtItsSize(svgCode));

    QSize size = m_svgRender->defaultSize();
    m_svgItem->setSharedRenderer(m_svgRender);

    // at each load: a field is as wide as its text is now (register 1303)
    createClickHandles();

    //convert from pixels or mm or inches in svg file to mm page size
    TechDraw::DrawSVGTemplate* tmplte = getSVGTemplate();
    double xaspect, yaspect;
    xaspect = tmplte->getWidth() / static_cast<double>(size.width());
    yaspect = tmplte->getHeight() / static_cast<double>(size.height());

    QTransform qtrans;
    qtrans.translate(0.0, Rez::guiX(-tmplte->getHeight()));
    qtrans.scale(Rez::guiX(xaspect), Rez::guiX(yaspect));
    m_svgItem->setTransform(qtrans);

    if (Preferences::lightOnDark()) {
        QColor color = PreferencesGui::getAccessibleQColor(QColor(Qt::black));
        QGraphicsColorizeEffect* colorizeEffect = new QGraphicsColorizeEffect();
        colorizeEffect->setColor(color);
        m_svgItem->setGraphicsEffect(colorizeEffect);
    }
    else {
        //remove and delete any existing graphics effect
        if (m_svgItem->graphicsEffect()) {
            m_svgItem->setGraphicsEffect(nullptr);
        }
    }
}

TechDraw::DrawSVGTemplate* QGISVGTemplate::getSVGTemplate()
{
    if (pageTemplate && pageTemplate->isDerivedFrom(TechDraw::DrawSVGTemplate::getClassTypeId())) {
        return static_cast<TechDraw::DrawSVGTemplate*>(pageTemplate);
    }
    else {
        return nullptr;
    }
}

void QGISVGTemplate::draw()
{
    TechDraw::DrawSVGTemplate* tmplte = getSVGTemplate();
    if (!tmplte) {
        THROWM(Base::RuntimeError, "Template Feature not set for QGISVGTemplate")
    }
    QString templateSvg = tmplte->processTemplate();
    load(templateSvg.toUtf8());
}

void QGISVGTemplate::updateView(bool update)
{
    Q_UNUSED(update);
    draw();
}

void QGISVGTemplate::createClickHandles()
{
    TechDraw::DrawSVGTemplate* svgTemplate = getSVGTemplate();
    if (svgTemplate->isRestoring()) {
        //the embedded file is not available yet, so just return
        return;
    }

    // The fields from \a first on go: what they are over is not drawn, and
    // they take the pointer and the click at all times (register 1303)
    auto dropFrom = [this](std::size_t first) {
        for (std::size_t i = first; i < textFields.size(); ++i) {
            delete textFields[i];
        }
        textFields.resize(std::min(first, textFields.size()));
    };

    QString templateFilename(QString::fromUtf8(svgTemplate->PageResult.getValue()));

    // no file, or none that can be read: nothing of it is drawn either
    if (templateFilename.isEmpty()) {
        dropFrom(0);
        return;
    }

    QFile file(templateFilename);
    if (!file.open(QIODevice::ReadOnly)) {
        Base::Console().Error(
            "QGISVGTemplate::createClickHandles - error opening template file %s\n",
            svgTemplate->PageResult.getValue());
        dropFrom(0);
        return;
    }

    QDomDocument templateDocument;
    if (!templateDocument.setContent(&file)) {
        Base::Console().Message("QGISVGTemplate::createClickHandles - xml loading error\n");
        dropFrom(0);
        return;
    }
    file.close();

    //TODO: Find location of special fields (first/third angle) and make graphics items for them

    double editClickBoxSize = Rez::guiX(PreferencesGui::templateClickBoxSize());
    QColor editClickBoxColor = PreferencesGui::templateClickBoxColor();

    auto textMap = svgTemplate->EditableTexts.getValues();
    // the fields there are, in the template's order: placed again, not made
    // again -- one of them may be the one whose click changed the text
    std::size_t at = 0;

    TechDraw::XMLQuery query(templateDocument);

    // XPath query to select all <text> nodes with "freecad:editable" attribute
    query.processItems(QString::fromUtf8("declare default element namespace \"" SVG_NS_URI "\"; "
                                         "declare namespace freecad=\"" FREECAD_SVG_NS_URI "\"; "
                                         "//text[@freecad:editable]"),
                       [&](QDomElement& textElement) -> bool {
        QString name = textElement.attribute(QString::fromUtf8("freecad:editable"));
        double x = Rez::guiX(
            textElement.attribute(QString::fromUtf8("x"), QString::fromUtf8("0.0")).toDouble());
        double y = Rez::guiX(
            textElement.attribute(QString::fromUtf8("y"), QString::fromUtf8("0.0")).toDouble());
        if (name.isEmpty()) {
            Base::Console().Warning(
                "QGISVGTemplate::createClickHandles - no name for editable text at %f, %f\n", x, y);
            return true;
        }
        std::string itemText = textMap[Base::Tools::toStdString(name)];

        // default box size
        double textHeight = editClickBoxSize;
        double charWidth = textHeight * 0.6;
        QString style = textElement.attribute(QString::fromUtf8("style"));
        if (!style.isEmpty()) {
            QRegularExpression rxFontSize(QString::fromUtf8("font-size:([0-9]*\\.?[0-9]*)px;"));
            QRegularExpression rxAnchor(QString::fromUtf8("text-anchor:(middle);"));
            QRegularExpressionMatch match;

            int pos{0};
            pos = style.indexOf(rxFontSize, pos, &match);
            if (pos != -1) {
                textHeight = match.captured(1).toDouble() * 10.0;
            }
            charWidth = textHeight * 0.6;
            pos = 0;
            pos = style.indexOf(rxAnchor, pos, &match);
            if (pos != -1) {
                x = x - itemText.length() * charWidth / 2;
            }
        }
        double textLength = itemText.length() * charWidth;
        textLength = std::max(charWidth, textLength);
        const bool known = at < textFields.size()
            && textFields[at]->isOf(svgTemplate, name.toStdString());
        if (!known) {
            // another template's: none of these is here
            dropFrom(at);
        }
        TemplateTextField* item = known
            ? textFields[at]
            : new TemplateTextField(this, svgTemplate, name.toStdString());

        double pad = 1.0;
        double top = Rez::guiX(-svgTemplate->getHeight()) + y - textHeight - pad;
        double bottom = top + textHeight + 2.0 * pad;
        double left = x - pad;
        item->setRectangle(QRectF(left, top,
                      textLength + 2.0 * pad, textHeight + 2.0 * pad));
        item->setLine(QPointF( left, bottom),
                      QPointF(left + textLength + 2.0 * pad, bottom));
        item->setLineColor(editClickBoxColor);
        ++at;
        if (known) {
            return true;
        }

        if (auto page = dynamic_cast<QGSPage*>(scene())) {
            item->setMarked(page->getViewProviderPage()->getFrameState());
        }
        item->setZValue(ZVALUE::SVGTEMPLATE + 1);
        addToGroup(item);

        textFields.push_back(item);
        return true;
    });

    // what an earlier file had beyond these
    dropFrom(at);
}

#include <Mod/TechDraw/Gui/moc_QGISVGTemplate.cpp>
