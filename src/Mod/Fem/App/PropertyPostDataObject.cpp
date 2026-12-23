/***************************************************************************
 *   Copyright (c) 2015 Stefan Tröger <stefantroeger@gmx.net>              *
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


#include <Python.h>
#include <algorithm>
#include <memory>
#include <vtkCompositeDataSet.h>
#include <vtkMultiBlockDataSet.h>
#include <vtkMultiPieceDataSet.h>
#include <vtkPolyData.h>
#include <vtkRectilinearGrid.h>
#include <vtkStructuredGrid.h>
#include <vtkUniformGrid.h>
#include <vtkUnstructuredGrid.h>
#include <vtkTable.h>
#include <vtkXMLTableWriter.h>
#include <vtkXMLDataObjectWriter.h>
#include <vtkXMLMultiBlockDataWriter.h>
#include <vtkXMLTableReader.h>
#include <vtkXMLMultiBlockDataReader.h>
#include <vtkXMLImageDataReader.h>
#include <vtkXMLPolyDataReader.h>
#include <vtkXMLRectilinearGridReader.h>
#include <vtkXMLStructuredGridReader.h>
#include <vtkXMLUnstructuredGridReader.h>


#ifdef FC_USE_VTK_PYTHON
# include <vtkPythonUtil.h>
#else
# include <Base/PyObjectBase.h>
#endif

#include <App/Application.h>
#include <App/DocumentObject.h>
#include <Base/Console.h>
#include <Base/FileInfo.h>
#include <Base/Reader.h>
#include <Base/Stream.h>
#include <Base/Writer.h>
#include <CXX/Objects.hxx>


#ifdef _MSC_VER
# include <zipios++/zipios-config.h>
#endif
#include <zipios++/zipoutputstream.h>
#include <zipios++/zipinputstream.h>

#include "PropertyPostDataObject.h"


using namespace Fem;

TYPESYSTEM_SOURCE(Fem::PropertyPostDataObject, App::Property)

PropertyPostDataObject::PropertyPostDataObject() = default;

PropertyPostDataObject::~PropertyPostDataObject() = default;

void PropertyPostDataObject::scaleDataObject(vtkDataObject* dataObject, double s)
{
    auto scalePoints = [](vtkPoints* points, double s) {
        for (vtkIdType i = 0; i < points->GetNumberOfPoints(); i++) {
            double xyz[3];
            points->GetPoint(i, xyz);
            for (double& j : xyz) {
                j *= s;
            }
            points->SetPoint(i, xyz);
        }
    };

    if (dataObject->GetDataObjectType() == VTK_POLY_DATA) {
        vtkPolyData* dataSet = vtkPolyData::SafeDownCast(dataObject);
        scalePoints(dataSet->GetPoints(), s);
    }
    else if (dataObject->GetDataObjectType() == VTK_STRUCTURED_GRID) {
        vtkStructuredGrid* dataSet = vtkStructuredGrid::SafeDownCast(dataObject);
        scalePoints(dataSet->GetPoints(), s);
    }
    else if (dataObject->GetDataObjectType() == VTK_UNSTRUCTURED_GRID) {
        vtkUnstructuredGrid* dataSet = vtkUnstructuredGrid::SafeDownCast(dataObject);
        scalePoints(dataSet->GetPoints(), s);
    }
    else if (dataObject->GetDataObjectType() == VTK_MULTIBLOCK_DATA_SET) {
        vtkMultiBlockDataSet* dataSet = vtkMultiBlockDataSet::SafeDownCast(dataObject);
        for (unsigned int i = 0; i < dataSet->GetNumberOfBlocks(); i++) {
            scaleDataObject(dataSet->GetBlock(i), s);
        }
    }
    else if (dataObject->GetDataObjectType() == VTK_MULTIPIECE_DATA_SET) {
        vtkMultiPieceDataSet* dataSet = vtkMultiPieceDataSet::SafeDownCast(dataObject);
        for (unsigned int i = 0; i < dataSet->GetNumberOfPieces(); i++) {
            scaleDataObject(dataSet->GetPiece(i), s);
        }
    }
}

void PropertyPostDataObject::scale(double s)
{
    if (m_dataObject) {
        aboutToSetValue();
        scaleDataObject(m_dataObject, s);
        hasSetValue();
    }
}

void PropertyPostDataObject::setValue(const vtkSmartPointer<vtkDataObject>& ds)
{
    aboutToSetValue();

    if (ds) {
        createDataObjectByExternalType(ds);
        m_dataObject->DeepCopy(ds);
    }
    else {
        m_dataObject = nullptr;
    }

    hasSetValue();
}

const vtkSmartPointer<vtkDataObject>& PropertyPostDataObject::getValue() const
{
    return m_dataObject;
}

bool PropertyPostDataObject::isComposite()
{

    return m_dataObject && !m_dataObject->IsA("vtkDataSet");
}

bool PropertyPostDataObject::isDataSet()
{

    return m_dataObject && m_dataObject->IsA("vtkDataSet");
}

int PropertyPostDataObject::getDataType()
{

    if (!m_dataObject) {
        return -1;
    }

    return m_dataObject->GetDataObjectType();
}


PyObject* PropertyPostDataObject::getPyObject()
{
#ifdef FC_USE_VTK_PYTHON
    // create a copy first
    auto copy = static_cast<PropertyPostDataObject*>(Copy());

    // get the data python wrapper
    PyObject* py_dataset = vtkPythonUtil::GetObjectFromPointer(copy->getValue());
    auto result = Py::new_reference_to(py_dataset);
    delete copy;

    return result;
#else
    PyErr_SetString(PyExc_NotImplementedError, "VTK python wrapper not available");
    Py_Return;
#endif
}

void PropertyPostDataObject::setPyObject([[maybe_unused]] PyObject* value)
{
#ifdef FC_USE_VTK_PYTHON
    vtkObjectBase* obj = vtkPythonUtil::GetPointerFromObject(value, "vtkDataObject");
    if (!obj) {
        THROWM(Base::TypeError, "Can only set vtkDataObject");
    }
    auto dobj = static_cast<vtkDataObject*>(obj);
    createDataObjectByExternalType(dobj);

    aboutToSetValue();
    m_dataObject->DeepCopy(dobj);
    hasSetValue();
#else
    THROW(Base::NotImplementedError);
#endif
}

App::Property* PropertyPostDataObject::Copy() const
{
    PropertyPostDataObject* prop = new PropertyPostDataObject();
    if (m_dataObject) {

        prop->createDataObjectByExternalType(m_dataObject);
        prop->m_dataObject->DeepCopy(m_dataObject);
    }

    return prop;
}

void PropertyPostDataObject::createDataObjectByExternalType(vtkSmartPointer<vtkDataObject> ex)
{

    switch (ex->GetDataObjectType()) {

        case VTK_POLY_DATA:
            m_dataObject = vtkSmartPointer<vtkPolyData>::New();
            break;
        case VTK_STRUCTURED_GRID:
            m_dataObject = vtkSmartPointer<vtkStructuredGrid>::New();
            break;
        case VTK_RECTILINEAR_GRID:
            m_dataObject = vtkSmartPointer<vtkRectilinearGrid>::New();
            break;
        case VTK_UNSTRUCTURED_GRID:
            m_dataObject = vtkSmartPointer<vtkUnstructuredGrid>::New();
            break;
        case VTK_UNIFORM_GRID:
            m_dataObject = vtkSmartPointer<vtkUniformGrid>::New();
            break;
        case VTK_COMPOSITE_DATA_SET:
            m_dataObject = vtkCompositeDataSet::New();
            break;
        case VTK_MULTIBLOCK_DATA_SET:
            m_dataObject = vtkSmartPointer<vtkMultiBlockDataSet>::New();
            break;
        case VTK_MULTIPIECE_DATA_SET:
            m_dataObject = vtkSmartPointer<vtkMultiPieceDataSet>::New();
            break;
        case VTK_TABLE:
            m_dataObject = vtkSmartPointer<vtkTable>::New();
            break;
        default:
            THROWM(Base::TypeError, "Unsupported VTK data type");
    };
}


void PropertyPostDataObject::Paste(const App::Property& from)
{
    aboutToSetValue();
    m_dataObject = dynamic_cast<const PropertyPostDataObject&>(from).m_dataObject;
    hasSetValue();
}

unsigned int PropertyPostDataObject::getMemSize() const
{
    return m_dataObject ? m_dataObject->GetActualMemorySize() : 0;
}

void PropertyPostDataObject::getPaths(std::vector<App::ObjectIdentifier>& /*paths*/) const
{
    /* paths.push_back(App::ObjectIdentifier(getContainer())
                       << App::ObjectIdentifier::Component::SimpleComponent(getName())
                       << App::ObjectIdentifier::Component::SimpleComponent(
                              App::ObjectIdentifier::String("ShapeType")));
       paths.push_back(App::ObjectIdentifier(getContainer())
                       << App::ObjectIdentifier::Component::SimpleComponent(getName())
                       << App::ObjectIdentifier::Component::SimpleComponent(
                              App::ObjectIdentifier::String("Orientation")));
       paths.push_back(App::ObjectIdentifier(getContainer())
                       << App::ObjectIdentifier::Component::SimpleComponent(getName())
                       << App::ObjectIdentifier::Component::SimpleComponent(
                              App::ObjectIdentifier::String("Length")));
       paths.push_back(App::ObjectIdentifier(getContainer())
                       << App::ObjectIdentifier::Component::SimpleComponent(getName())
                       << App::ObjectIdentifier::Component::SimpleComponent(
                              App::ObjectIdentifier::String("Area")));
       paths.push_back(App::ObjectIdentifier(getContainer())
                       << App::ObjectIdentifier::Component::SimpleComponent(getName())
                       << App::ObjectIdentifier::Component::SimpleComponent(
                              App::ObjectIdentifier::String("Volume")));
       */
}

void PropertyPostDataObject::Save(Base::Writer& writer) const
{
    std::string extension;
    if (!m_dataObject) {
        writer.Stream() << writer.ind() << "<Data/>\n";
        return;
    }

    bool forceXML = writer.isForceXML() > 1;
    if (!forceXML) {
        extension = ".";
    }

    switch (m_dataObject->GetDataObjectType()) {

        case VTK_POLY_DATA:
            extension += "vtp";
            break;
        case VTK_STRUCTURED_GRID:
            extension += "vts";
            break;
        case VTK_RECTILINEAR_GRID:
            extension += "vtr";
            break;
        case VTK_UNSTRUCTURED_GRID:
            extension += "vtu";
            break;
        case VTK_UNIFORM_GRID:
            extension += "vti";  // image data
            break;
        case VTK_MULTIBLOCK_DATA_SET:
            extension += "zip";
            break;
        case VTK_TABLE:
            extension += "vtt";
            break;
        default:
            break;
    };

    if (forceXML) {
        writer.Stream() << writer.ind() << "<Data cdata=\"" << extension << "\"/>\n";
        save(writer.beginCharStream() << '\n', writer);
        writer.endCharStream() << '\n' << writer.ind() << "</Data>\n";
    }
    else {
        writer.Stream() << writer.ind() << "<Data file=\""
                        << writer.addFile(getFileName(extension.c_str()), this) << "\"/>\n";
    }
}

void PropertyPostDataObject::Restore(Base::XMLReader& reader)
{
    reader.readElement("Data");

    std::string ext = reader.getAttribute("cdata", "");
    if (!ext.empty()) {
        restore(reader.beginCharStream(), ext);
        return;
    }
    if (!reader.hasAttribute("file")) {
        return;
    }

    std::string file(reader.getAttribute<const char*>("file"));
    if (!file.empty()) {
        // initiate a file read
        reader.addFile(file.c_str(), this);
    }
}

namespace
{

/// A file VTK wrote ends with this. Its writers say nothing of a full disk:
/// Write() returns 1 whatever was written (register 940).
bool isWhole(const Base::FileInfo& path)
{
    const std::string last = "</VTKFile>";
    Base::ifstream file(path, std::ios::in | std::ios::binary);
    if (!file.seekg(0, std::ios::end)) {
        return false;
    }
    const std::streamoff size = file.tellg();
    std::string end(static_cast<std::size_t>(std::min<std::streamoff>(size, 32)), ' ');
    file.seekg(size - static_cast<std::streamoff>(end.size()));
    file.read(end.data(), static_cast<std::streamsize>(end.size()));
    return file && end.find(last) != std::string::npos;
}

void add_to_zip(const Base::FileInfo& path, std::size_t zip_path_idx, zipios::ZipOutputStream& zip)
{
    if (path.isDir()) {
        std::vector<Base::FileInfo> files;
        if (!path.listDirectory(files)) {
            THROWM(Base::FileException, "A folder of results could not be listed", path);
        }
        for (const auto& file : files) {
            add_to_zip(file, zip_path_idx, zip);
        }
        return;
    }
    if (!isWhole(path)) {
        THROWM(
            Base::FileException,
            "Results are not written whole, the disk of the temporary files may be full",
            path
        );
    }
    zip.putNextEntry(path.filePath().substr(zip_path_idx));
    Base::ifstream file(path, std::ios::in | std::ios::binary);
    Base::copyWhole(file, zip, path);
}

/// A temporary folder for a data set of several files, of a name of its own:
/// another program of ours, a recompute worker for one, may do the same at
/// that moment (register 955). Gone afterwards, however that ends.
struct DataFolder
{
    Base::FileInfo folder;
    explicit DataFolder(const char* name)
        : folder(App::Application::getTempFileName(name))
    {
        folder.createDirectories();
    }
    ~DataFolder()
    {
        try {
            folder.deleteDirectoryRecursive();
        }
        catch (...) {
        }
    }
    DataFolder(const DataFolder&) = delete;
    DataFolder& operator=(const DataFolder&) = delete;
};

}  // namespace

void PropertyPostDataObject::SaveDocFile(Base::Writer& writer) const
{
    save(writer.Stream(), writer);
}

std::string PropertyPostDataObject::ownerLabel() const
{
    auto obj = freecad_cast<App::DocumentObject*>(getContainer());
    return obj ? obj->Label.getStrValue() : std::string(getName() ? getName() : "");
}

void PropertyPostDataObject::save(std::ostream& s, Base::Writer& writer) const
{
    // If the shape is empty we simply store nothing. The file size will be 0 which
    // can be checked when reading in the data.
    if (!m_dataObject) {
        return;
    }

    // Not asked for its piece: a grid that did not come from a reader or a
    // filter is none of one (-1), points or not, and was left out of the file
    // without a word (register 940)
    vtkUnstructuredGrid* dataGrid = vtkUnstructuredGrid::SafeDownCast(m_dataObject);
    if (dataGrid && dataGrid->GetNumberOfPoints() <= 0) {
        // Nothing is wrong: an empty result (a filter before its first
        // recompute, a re-solve under way) is written as none. std::cerr
        // is a red error in the GUI's report view, and an edit's undo
        // step writes this property too (register 767); a log line, as
        // FemPostPipeline says of an empty result mesh.
        Base::Console().log(
            "PropertyPostDataObject::SaveDocFile: ignore empty vtkUnstructuredGrid\n"
        );
        return;
    }

    auto setMode = [&](vtkXMLWriter* xmlWriter) {
        if (writer.isPreferBinary()) {
            xmlWriter->SetDataModeToBinary();
        }
        else {
            xmlWriter->SetDataModeToAscii();
        }
    };

    // Written in memory, not to a temporary file: where that cannot be
    // written the writer of an unstructured grid or of poly data reads a null
    // pointer (VTK 9.6, DeletePositionArrays), and the others take a part for
    // the whole (register 940)
    if (!m_dataObject->IsA("vtkMultiBlockDataSet")) {
        vtkSmartPointer<vtkXMLWriter> xmlWriter;
        if (m_dataObject->IsA("vtkTable")) {
            xmlWriter = vtkSmartPointer<vtkXMLTableWriter>::New();
        }
        else {
            // The type's own: vtkXMLDataSetWriter, which picks it, does not
            // hand on what it wrote to a string
            xmlWriter.TakeReference(
                vtkXMLDataObjectWriter::NewWriter(m_dataObject->GetDataObjectType())
            );
            if (!xmlWriter) {
                writer.addError("No writer for the result data of '" + ownerLabel() + "'");
                return;
            }
        }
        xmlWriter->SetInputDataObject(m_dataObject);
        setMode(xmlWriter);
        xmlWriter->WriteToOutputStringOn();
        const bool written = xmlWriter->Write() == 1;
        const std::string data = xmlWriter->GetOutputString();
        if (!written || data.empty()) {
            // The save fails with it, once every file is through
            const std::string what = "Cannot write the result data of '" + ownerLabel() + "'";
            Base::Console().error("%s\n", what.c_str());
            writer.addError(what);
        }
        s.write(data.data(), static_cast<std::streamsize>(data.size()));
        return;
    }

    // Several files, which VTK writes to a folder: a vtm file and a subfolder
    // with the data. Its writers do not read the null pointer above with the
    // data appended.
    DataFolder data("vtk_datadir");
    auto xmlWriter = vtkSmartPointer<vtkXMLMultiBlockDataWriter>::New();
    const std::string vtm = data.folder.filePath() + "/datafile.vtm";
    xmlWriter->SetInputDataObject(m_dataObject);
    xmlWriter->SetFileName(vtm.c_str());
    xmlWriter->SetDataModeToAppended();
    xmlWriter->EncodeAppendedDataOn();
    if (xmlWriter->Write() != 1) {
        THROWM(
            Base::FileException,
            "Results are not written whole, the disk of the temporary files may be full",
            data.folder
        );
    }

    // The zip file all of it is stored in
    Base::FileInfo fi(App::Application::getTempFileName(), true);
    Base::ofstream file(fi, std::ios::out | std::ios::binary);
    Base::WatchedStreambuf watch(file.rdbuf());
    std::ostream watched(&watch);
    {
        zipios::ZipOutputStream zip(watched);
        zip.putNextEntry("dummy");  // need to add a dummy first, as the read stream preloads
                                    // the first entry, and we cannot get the file name...
        add_to_zip(data.folder, data.folder.filePath().length(), zip);
        zip.close();
    }
    file.close();
    if (watch.failed() || !file) {
        THROWM(
            Base::FileException,
            "Results are not written whole, the disk of the temporary files may be full",
            fi
        );
    }
    Base::ifstream from(fi, std::ios::in | std::ios::binary);
    Base::copyWhole(from, s, fi);
}

void PropertyPostDataObject::RestoreDocFile(Base::Reader& reader)
{
    Base::FileInfo xml(reader.getFileName());
    restore(reader, xml.extension());
}

void PropertyPostDataObject::restore(std::istream& reader, const std::string& extension)
{
    // create a temporary file and copy the content from the zip stream
    Base::FileInfo fi(App::Application::getTempFileName());
    // what is unpacked of several files; gone at the end, after the reader
    std::unique_ptr<DataFolder> unpacked;

    // read in the ASCII file and write back to the file stream
    Base::ofstream file(fi, std::ios::out | std::ios::binary);
    unsigned long ulSize = 0;
    if (reader) {
        std::streambuf* buf = file.rdbuf();
        reader >> buf;
        file.flush();
        ulSize = buf->pubseekoff(0, std::ios::cur, std::ios::in);
    }
    file.close();

    // Read the data from the temp file
    if (ulSize > 0) {
        // TODO: read in of composite data structures need to be coded,
        // including replace of "GetOutputAsDataSet()"
        vtkSmartPointer<vtkXMLReader> xmlReader = nullptr;
        if (extension == "vtp") {
            xmlReader = vtkSmartPointer<vtkXMLPolyDataReader>::New();
        }
        else if (extension == "vts") {
            xmlReader = vtkSmartPointer<vtkXMLStructuredGridReader>::New();
        }
        else if (extension == "vtr") {
            xmlReader = vtkSmartPointer<vtkXMLRectilinearGridReader>::New();
        }
        else if (extension == "vtu") {
            xmlReader = vtkSmartPointer<vtkXMLUnstructuredGridReader>::New();
        }
        else if (extension == "vti") {
            xmlReader = vtkSmartPointer<vtkXMLImageDataReader>::New();
        }
        else if (extension == "vtt") {
            xmlReader = vtkSmartPointer<vtkXMLTableReader>::New();
        }
        else if (extension == "zip") {

            // first unzip the file into a datafolder
            zipios::ZipInputStream ZipReader(fi.filePath());
            unpacked = std::make_unique<DataFolder>("vtk_extract_datadir");
            const std::string folder = unpacked->folder.filePath();

            try {
                zipios::ConstEntryPointer entry = ZipReader.getNextEntry();
                while (entry->isValid()) {
                    Base::FileInfo entry_path(folder + entry->getName());
                    if (entry->isDirectory()) {
                        // seems not to be called
                        entry_path.createDirectories();
                    }
                    else {
                        auto entry_dir = Base::FileInfo(entry_path.dirPath());
                        if (!entry_dir.exists()) {
                            entry_dir.createDirectories();
                        }

                        Base::ofstream file(entry_path, std::ios::out | std::ios::binary);
                        std::streambuf* buf = file.rdbuf();
                        ZipReader >> buf;
                        file.flush();
                        file.close();
                    }
                    entry = ZipReader.getNextEntry();
                }
            }
            catch (const std::exception&) {
                // there is no further entry
            }

            // create the reader, and change the file for it to read. Also delete zip file, not
            // needed anymore
            fi.deleteFile();
            fi = Base::FileInfo(folder + "/datafile.vtm");
            xmlReader = vtkSmartPointer<vtkXMLMultiBlockDataReader>::New();
        }

        if (xmlReader) {
            xmlReader->SetFileName(fi.filePath().c_str());
            xmlReader->Update();

            if (!xmlReader->GetOutputDataObject(0)) {
                // Note: Do NOT throw an exception here because if the tmp. created file could
                // not be read it's NOT an indication for an invalid input stream 'reader'.
                // We only print an error message but continue reading the next files from the
                // stream...
                App::PropertyContainer* father = this->getContainer();
                if (father && father->isDerivedFrom<App::DocumentObject>()) {
                    App::DocumentObject* obj = static_cast<App::DocumentObject*>(father);
                    Base::Console().error(
                        "Dataset file '%s' with data of '%s' seems to be empty\n",
                        fi.filePath().c_str(),
                        obj->Label.getValue()
                    );
                }
                else {
                    Base::Console().warning(
                        "Loaded Dataset file '%s' seems to be empty\n",
                        fi.filePath().c_str()
                    );
                }
            }
            else {
                aboutToSetValue();
                createDataObjectByExternalType(xmlReader->GetOutputDataObject(0));
                m_dataObject->DeepCopy(xmlReader->GetOutputDataObject(0));
                hasSetValue();
            }
        }
        else {
            Base::Console().error(
                "Dataset file '%s' is of unsupported type: %s. Data not loaded.\n",
                fi.filePath().c_str(),
                extension
            );
        }
    }

    // delete the temp file
    fi.deleteFile();
}
