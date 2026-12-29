/***************************************************************************
 *   Copyright (c) 2011 Jürgen Riegel <juergen.riegel@web.de>              *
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

#include <xercesc/parsers/XercesDOMParser.hpp>
#include <xercesc/sax2/LexicalHandler.hpp>
#include <xercesc/sax2/SAX2XMLReader.hpp>
#include <xercesc/util/SecurityManager.hpp>
#include <xercesc/util/XMLUni.hpp>

#include "XMLTools.h"

using namespace Base;
XERCES_CPP_NAMESPACE_USE

std::unique_ptr<XMLTranscoder> XMLTools::transcoder;  // NOLINT

namespace
{

/// For every parser, which does not own it: it outlives them
SecurityManager* noExpansion()
{
    static SecurityManager* manager = [] {
        auto* made = new SecurityManager;
        made->setEntityExpansionLimit(0);
        return made;
    }();
    return manager;
}

[[noreturn]] void refuseDocumentType()
{
    THROWM(Base::XMLParseException,
           "The file declares a document type, which is not supported")
}

/// Is told of a document type before anything declared in it is read
class NoDocumentType: public LexicalHandler
{
public:
    void startDTD(const XMLCh* const /*name*/,
                  const XMLCh* const /*publicId*/,
                  const XMLCh* const /*systemId*/) override
    {
        refuseDocumentType();
    }
    void endDTD() override
    {}
    void comment(const XMLCh* const /*chars*/, const XMLSize_t /*length*/) override
    {}
    void startCDATA() override
    {}
    void endCDATA() override
    {}
    void startEntity(const XMLCh* const /*name*/) override
    {}
    void endEntity(const XMLCh* const /*name*/) override
    {}
};

}  // namespace

void XMLTools::onlyTheText(XercesDOMParser& parser)
{
    parser.setDisableDefaultEntityResolution(true);
    parser.setLoadExternalDTD(false);
    parser.setSecurityManager(noExpansion());
}

void XMLTools::onlyTheText(SAX2XMLReader& parser)
{
    // With validation on, an external DTD is loaded whatever is said of it
    parser.setFeature(XMLUni::fgSAX2CoreValidation, false);
    parser.setFeature(XMLUni::fgXercesDisableDefaultEntityResolution, true);
    parser.setFeature(XMLUni::fgXercesLoadExternalDTD, false);
    parser.setProperty(XMLUni::fgXercesSecurityManager, noExpansion());
    static NoDocumentType noDocumentType;
    parser.setLexicalHandler(&noDocumentType);
}

PlainXMLParser::PlainXMLParser()
{
    XMLTools::onlyTheText(*this);
}

void PlainXMLParser::doctypeDecl(const DTDElementDecl& /*root*/,
                                 const XMLCh* const /*publicId*/,
                                 const XMLCh* const /*systemId*/,
                                 const bool /*hasIntSubset*/,
                                 const bool /*hasExtSubset*/)
{
    refuseDocumentType();
}

void XMLTools::initialize()
{
    if (!transcoder) {
        XMLTransService::Codes res {};
        transcoder.reset(XMLPlatformUtils::fgTransService->makeNewTranscoderFor(
            XMLRecognizer::UTF_8,
            res,
            4096,
            XMLPlatformUtils::fgMemoryManager));
        if (res != XMLTransService::Ok) {
            THROWM(Base::UnicodeError, "Can't create transcoder")
        }
    }
}

std::string XMLTools::toStdString(const XMLCh* const toTranscode)
{
    std::string str;

    initialize();

    // char outBuff[128];
    static XMLByte outBuff[128];
    XMLSize_t outputLength = 0;
    XMLSize_t eaten = 0;
    XMLSize_t offset = 0;
    XMLSize_t inputLength = XMLString::stringLen(toTranscode);

    while (inputLength) {
        outputLength = transcoder->transcodeTo(toTranscode + offset,
                                               inputLength,
                                               outBuff,
                                               128,
                                               eaten,
                                               XMLTranscoder::UnRep_RepChar);
        // NOLINTNEXTLINE(cppcoreguidelines-pro-type-reinterpret-cast)
        str.append(reinterpret_cast<const char*>(outBuff), outputLength);
        offset += eaten;
        inputLength -= eaten;

        //  Bail out if nothing more was produced
        if (outputLength == 0) {
            break;
        }
    }

    return str;
}

std::basic_string<XMLCh> XMLTools::toXMLString(const char* const fromTranscode)
{
    std::basic_string<XMLCh> str;
    if (!fromTranscode) {
        return str;
    }

    initialize();

    static XMLCh outBuff[128];
    // NOLINTNEXTLINE(cppcoreguidelines-pro-type-reinterpret-cast)
    const XMLByte* xmlBytes = reinterpret_cast<const XMLByte*>(fromTranscode);
    XMLSize_t outputLength = 0;
    XMLSize_t eaten = 0;
    XMLSize_t offset = 0;
    XMLSize_t inputLength = std::string(fromTranscode).size();

    unsigned char* charSizes = new unsigned char[inputLength];
    while (inputLength) {
        outputLength = transcoder->transcodeFrom(xmlBytes + offset,
                                                 inputLength,
                                                 outBuff,
                                                 128,
                                                 eaten,
                                                 charSizes);
        str.append(outBuff, outputLength);
        offset += eaten;
        inputLength -= eaten;

        //  Bail out if nothing more was produced
        if (outputLength == 0) {
            break;
        }
    }

    delete[] charSizes;
    return str;
}

void XMLTools::terminate()
{
    transcoder.reset();
}
