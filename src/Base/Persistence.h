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


#ifndef APP_PERSISTENCE_H
#define APP_PERSISTENCE_H

#include <atomic>
#include <cstdint>
#include <functional>
#include <memory>
#include <mutex>
#include <string>
#include <utility>

#include "BaseClass.h"

namespace Base
{
class Reader;
class Writer;
class XMLReader;

/** An entry of an archive as the archive has it, compressed or not. One that
 * cannot be read is kept so, and saved again as it was (register 1343).
 */
struct BaseExport StoredEntry
{
    /// Zip method: 0 stored, 8 deflate, 93 zstd.
    int method {0};
    /// Checksum and size of the content, as the archive says them.
    std::uint32_t crc {0};
    std::uint64_t size {0};
    std::string data;

    /// What became of asking for the bytes again
    enum class Fetched
    {
        Read,
        Refused,    ///< there, and not to be read now
        Gone        ///< not there any more, or another
    };
    /** Its bytes could not be read, as where the disk fails: neither lost nor damaged,
     * and asked for again by this when somebody needs them (fetch()). Fills in the
     * entry it is given.
     */
    void setLater(std::function<Fetched(StoredEntry&)> how);
    /// Whether the bytes are here, asked for again where they were not. From any thread:
    /// what is here once this said so changes no more
    bool fetch() const;
    /// Whether they are still to be read, after a fetch()
    bool isRefused() const;
    /// Whether any entry there is has bytes that are still to be read
    static bool anyLater();

    StoredEntry() = default;
    StoredEntry(const StoredEntry&) = delete;
    StoredEntry& operator=(const StoredEntry&) = delete;
    ~StoredEntry();

    /** Where a document is a folder, the file beside the one that has the name:
     * an archive of this entry alone. A file says nothing of what it should be.
     */
    static std::string folderName(const std::string& name)
    {
        return name + ".unread.zip";
    }

private:
    /// Taken again by fetch(), which drops the function at its end
    mutable std::recursive_mutex mutex;
    std::function<Fetched(StoredEntry&)> later;
    bool gone {false};
};

/// The file a value was in and is not read from: lost, or in the document and
/// unreadable.
struct LostDocFile
{
    LostDocFile() = default;
    LostDocFile(std::string name)  // NOLINT: a name alone is a file that is not there
        : name(std::move(name))
    {}
    LostDocFile(std::string name, std::shared_ptr<const StoredEntry> stored)
        : name(std::move(name))
        , unreadable(true)
        , stored(std::move(stored))
    {}
    bool empty() const
    {
        return name.empty();
    }

    std::string name;
    /// It is in the document, and could not be read
    bool unreadable {false};
    /// Then what is there, if that could be had
    std::shared_ptr<const StoredEntry> stored;
    /// It is no file: the value stands in the XML itself (register 1587)
    bool inXml {false};
    /// Some of it was read, and shows: the value is not lost, and a save writes what
    /// the file has as long as it is not changed
    bool part {false};
    /// Then what else its owner had as it was read (App::inputsDigest())
    std::string partOf;
    /// Then what is there, all inside its `<Property>`, which a save writes. Null
    /// where that could not be kept
    std::shared_ptr<const std::string> xml;
    /// The type `xml` has there, where the value is of another one now
    std::string xmlType;
    /// What `xml` names and is nothing without: files, strings (App::PieceNeeds)
    std::shared_ptr<const void> xmlNeeds;
};

/// Persistence class and root of the type system
class BaseExport Persistence: public BaseClass
{

    TYPESYSTEM_HEADER();

public:
    /** This method is used to get the size of objects
     * It is not meant to have the exact size, it is more or less an estimation
     * which runs fast! Is it two bytes or a GB?
     */
    virtual unsigned int getMemSize() const = 0;
    /** This method is used to save properties to an XML document.
     * A good example you'll find in PropertyStandard.cpp, e.g. the vector:
     * \code
     *  void PropertyVector::Save (Writer &writer) const
     *  {
     *     writer << writer.ind() << "<PropertyVector valueX=\"" <<  _cVec.x <<
     *                                            "\" valueY=\"" <<  _cVec.y <<
     *                                            "\" valueZ=\"" <<  _cVec.z <<"\"/>" << endl;
     *  }
     * \endcode
     * The writer.ind() expression writes the indentation, just for pretty printing of the XML.
     * As you see, the writing of the XML document is not done with a DOM implementation because
     * of performance reasons. Therefore the programmer has to take care that a valid XML document
     * is written. This means closing tags and writing UTF-8.
     * @see Base::Writer
     */
    virtual void Save(Writer& /*writer*/) const = 0;
    /** This method is used to restore properties from an XML document.
     * It uses the XMLReader class, which bases on SAX, to read the in Save()
     * written information. Again the Vector as an example:
     * \code
     * void PropertyVector::Restore(Base::XMLReader &reader)
     * {
     *   // read my Element
     *   reader.readElement("PropertyVector");
     *   // get the value of my Attribute
     *   _cVec.x = reader.getAttributeAsFloat("valueX");
     *   _cVec.y = reader.getAttributeAsFloat("valueY");
     *   _cVec.z = reader.getAttributeAsFloat("valueZ");
     * }
     * \endcode
     */
    virtual void Restore(XMLReader& /*reader*/) = 0;
    /** This method is used to save large amounts of data to a binary file.
     * Sometimes it makes no sense to write property data as XML. In case the
     * amount of data is too big or the data type has a more effective way to
     * save itself. In this cases it is possible to write the data in a separate file
     * inside the document archive. In case you want do so you have to re-implement
     * SaveDocFile(). First, you have to inform the framework in Save() that you want do so.
     * Here an example from the Mesh module which can save a (pontetionaly big) triangle mesh:
     * \code
     * void PropertyMeshKernel::Save (Base::Writer &writer) const
     * {
     *   if (writer.isForceXML())
     *   {
     *     writer << writer.ind() << "<Mesh>" << std::endl;
     *     MeshCore::MeshDocXML saver(*_pcMesh);
     *     saver.Save(writer);
     *   }else{
     *    writer << writer.ind() << "<Mesh file=\"" << writer.addFile("MeshKernel.bms", this) <<
     * "\"/>" << std::endl;
     * }
     * \endcode
     * The writer.isForceXML() is an indication to force you to write XML. Regardless of size and
     * effectiveness. The second part informs the Base::writer through
     * writer.addFile("MeshKernel.bms", this) that this object wants to write a file with the given
     * name. The method addFile() returns a unique name that then is written in the XML stream. This
     * allows your RestoreDocFile() method to identify and read the file again. Later your
     * SaveDocFile() method is called as many times as you issued the addFile() call: \code void
     * PropertyMeshKernel::SaveDocFile (Base::Writer &writer) const
     * {
     *     _pcMesh->Write( writer );
     * }
     * \endcode
     * In this method you can simply stream your content to the file (Base::Writer inheriting from
     * ostream).
     */
    virtual void SaveDocFile(Writer& /*writer*/) const;
    /** This method is used to restore large amounts of data from a file
     * In this method you simply stream in your SaveDocFile() saved data.
     * Again you have to apply for the call of this method in the Restore() call:
     * \code
     * void PropertyMeshKernel::Restore(Base::XMLReader &reader)
     * {
     *   reader.readElement("Mesh");
     *   std::string file (reader.getAttribute("file") );
     *
     *   if(file == "")
     *   {
     *     // read XML
     *     MeshCore::MeshDocXML restorer(*_pcMesh);
     *     restorer.Restore(reader);
     *   }else{
     *     // initiate a file read
     *     reader.addFile(file.c_str(),this);
     *  }
     * }
     * \endcode
     * After you issued the reader.addFile() your RestoreDocFile() is called:
     * \code
     * void PropertyMeshKernel::RestoreDocFile(Base::Reader &reader)
     * {
     *     _pcMesh->Read( reader );
     * }
     * \endcode
     * @see Base::Reader,Base::XMLReader
     */
    virtual void RestoreDocFile(Reader& /*reader*/);

    /** Told by the reader that a file asked for with XMLReader::addFile() is not
     * in the document, or cannot be read: then what the object took from it is
     * not its value either, and goes. An object whose value is that file
     * remembers it and answers lostDocFile() with it, until it is given a value
     * again (register 1304, 1343). One with several files, or that can do
     * without, need not.
     */
    virtual void docFileNotThere(const LostDocFile& /*file*/)
    {}
    /** The file the object's value was in, where that is not in the document or
     * cannot be read: the value reads as empty and is not. Null for any other
     * object. Writer::addFile() keeps the name, and writes for it what there is
     * of the file, or none.
     */
    virtual const LostDocFile* lostDocFile() const
    {
        return nullptr;
    }

    /// Called by reader to set restoring error
    virtual void SetRestoreError(const char *) {}

    /** Encodes an attribute upon saving. What an XML has no room for, a control
     * character or what is no UTF-8, is replaced (Base::inPlaceOf()).
     */
    static std::string encodeAttribute(const std::string&);

    // dump the binary persistence data into into the stream
    void dumpToStream(std::ostream& stream, int compression);

    // restore the binary persistence data from a stream. Must have the format used by dumpToStream
    void restoreFromStream(std::istream& stream);

private:
    /** This method is used at the end of restoreFromStream()
     * after all data files have been read in.
     * A subclass can set up some internals. The default
     * implementation does nothing.
     */
    virtual void restoreFinished()
    {}
};

}  // namespace Base


#endif  // APP_PERSISTENCE_H
