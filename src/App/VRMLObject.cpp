/***************************************************************************
 *   Copyright (c) 2009 Werner Mayer <wmayer[at]users.sourceforge.net>     *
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
#include <algorithm>
#include <boost/filesystem.hpp>
#endif

#include "VRMLObject.h"
#include "Document.h"
#include "DocumentObjectPy.h"
#include "FileBlobManager.h"
#include "PropertyFile.h"
#include "UnreadAtOpening.h"
#include <Base/Console.h>
#include <Base/FileInfo.h>
#include <Base/InnerName.h>
#include <Base/Reader.h>
#include <Base/Stream.h>
#include <Base/Writer.h>


using namespace App;

PROPERTY_SOURCE(App::VRMLObject, App::GeoFeature)

namespace
{

/// "Scene/../sub.wrl" as "sub.wrl"
std::string withoutDots(std::string name)
{
    std::replace(name.begin(), name.end(), '\\', '/');
    return boost::filesystem::path(name).lexically_normal().generic_string();
}

}  // namespace


VRMLObject::VRMLObject()
{
    ADD_PROPERTY_TYPE(VrmlFile,(nullptr),"",Prop_None,"Included file with the VRML definition");
    ADD_PROPERTY_TYPE(Urls,(""),"",static_cast<PropertyType>(Prop_ReadOnly|Prop_Output|Prop_Transient),
        "Resource files loaded by the VRML file");
    ADD_PROPERTY_TYPE(Resources,(""),"",static_cast<PropertyType>(Prop_ReadOnly|Prop_Output),
        "Resource files loaded by the VRML file");
    Urls.setSize(0);
    Resources.setSize(0);
}

short VRMLObject::mustExecute() const
{
    return 0;
}

void VRMLObject::onChanged(const App::Property* prop)
{
    if (prop == &VrmlFile) {
        std::string orig = VrmlFile.getOriginalFileName();
        // (a restored one says its name alone)
        if (orig.find_first_of("/\\") != std::string::npos) {
            // store the path name of the VRML file
            Base::FileInfo fi(orig);
            this->vrmlPath = fi.dirPath();
        }
    }
    else if (prop == &Urls && !restoringUrls) {
        // A save takes these files into the document: from the sandbox, only
        // what the caller may read (register 1350)
        std::vector<std::string> given = Urls.getValues();
        bool left = false;
        for (auto& url : given) {
            try {
                checkFileGiven(Urls, url);
            }
            catch (const Base::Exception& e) {
                Base::Console().Error("%s: a file is not taken in: %s\n",
                                      getFullLabel().c_str(), e.what());
                url.clear();
                left = true;
            }
        }
        if (left) {
            restoringUrls = true;
            Urls.setValues(given);
            restoringUrls = false;
        }
        // save the relative paths to the resource files in the project file.
        // Not while a restore fills Urls with the transient copies: the
        // saved Resources stand, and deriving them again from those paths
        // dropped every one to `<Obj>/` (Urls.setSize() makes empty ones)
        // or flattened its subdirectories.
        Resources.setSize(Urls.getSize());
        const std::vector<std::string>& urls = Urls.getValues();
        int index=0;
        for (std::vector<std::string>::const_iterator it = urls.begin(); it != urls.end(); ++it, ++index) {
            std::string output = ownName(getRelativePath(this->vrmlPath, *it));
            Resources.set1Value(index, output);
        }
    }
    GeoFeature::onChanged(prop);
}

PyObject *VRMLObject::getPyObject()
{
    if (PythonObject.is(Py::_None())){
        // ref counter is set to 1
        PythonObject = Py::Object(new DocumentObjectPy(this),true);
    }
    return Py::new_reference_to(PythonObject); 
}

std::string VRMLObject::getRelativePath(const std::string& prefix, const std::string& resource) const
{
    std::string str;
    std::string intname = this->getNameInDocument();
    if (!prefix.empty()) {
        if (resource.substr(0, prefix.size()) == prefix) {
            std::string suffix = resource.substr(prefix.size());
            str = intname + suffix;
        }
    }

    if (str.empty()) {
        Base::FileInfo fi(resource);
        str = intname + "/" + fi.fileName();
    }

    return str;
}

std::string VRMLObject::fixRelativePath(const std::string& name, const std::string& resource) const
{
    // the part before the first '/' must match with object's internal name
    std::string::size_type pos = resource.find('/');
    if (pos != std::string::npos) {
        std::string prefix = resource.substr(0, pos);
        std::string suffix = resource.substr(pos);
        if (prefix != name) {
            return name + suffix;
        }
        return resource;
    }
    return name + "/" + resource;
}

void VRMLObject::makeDirectories(const std::string& path, const std::string& subdir)
{
    std::string::size_type pos = subdir.find('/');
    while (pos != std::string::npos) {
        std::string sub = subdir.substr(0, pos);
        std::string dir = path + "/" + sub;
        Base::FileInfo fi(dir);
        if (!fi.isDir() && !fi.createDirectory())
            break;
        pos = subdir.find('/', pos+1);
    }
}

bool VRMLObject::keepsItsName(const std::string& resource)
{
    // What a VRML Inline names, which Coin opens by its name
    static const char* const scenes[] = {"wrl", "wrz", "vrml", "iv", "x3d", "x3dv", "x3dz", "gz"};
    Base::FileInfo fi(resource);
    for (const char* ext : scenes) {
        if (fi.hasExtension(ext)) {
            return true;
        }
    }
    return false;
}

std::string VRMLObject::ownName(const std::string& resource)
{
    if (!Base::leavesItsFolder(resource)
        || (keepsItsName(resource) && !Base::leavesItsFolder(withoutDots(resource)))) {
        return resource;
    }
    return Base::innerNameEverywhere(resource);
}

std::string VRMLObject::storedName(const std::string& resource)
{
    const std::string own = ownName(resource);
    // Coin opens a scene by the name the VRML file has for it; the view
    // provider points a texture at its file, whatever that is called
    if (keepsItsName(own)) {
        const std::string name = withoutDots(own);
        return Base::isInnerName(name) ? name : Base::innerNameEverywhere(name);
    }
    return FileBlobManager::neutralName(Base::innerNameEverywhere(own));
}

std::string VRMLObject::storedPath(const std::string& resource) const
{
    const std::string path = getDocument()->TransientDir.getValue();
    const std::string name = storedName(resource);
    const std::string file = path + "/" + name;
    return Base::isInnerName(name) && Base::liesInFolder(path, file) ? file : std::string();
}

std::string VRMLObject::archiveName(const std::string& resource) const
{
    // Save always wrote `<this object's name>.<resource>`, the resource
    // starting with that name too (getRelativePath(), fixRelativePath()).
    // Read the name off the resource, so that an object restored under
    // another name still finds the entries saved under its old one.
    std::string::size_type pos = resource.find('/');
    std::string owner = pos != std::string::npos ? resource.substr(0, pos)
                                                 : std::string(getNameInDocument());
    return owner + "." + resource;
}

void VRMLObject::Save (Base::Writer &writer) const
{
    App::GeoFeature::Save(writer);

    // save also the inline files if there
    const std::vector<std::string>& urls = Resources.getValues();
    for (const auto & url : urls) {
        writer.addFile(archiveName(url).c_str(), this);
    }

    this->index = 0;
}

void VRMLObject::Restore(Base::XMLReader &reader)
{
    App::GeoFeature::Restore(reader);
    // Empty slots for RestoreDocFile() to fill, the saved Resources kept.
    // Urls are this session's own: none is taken from a file
    restoringUrls = true;
    Urls.setSize(0);
    Urls.setSize(Resources.getSize());
    restoringUrls = false;

    // restore also the inline files if there. Under the name Save wrote
    // them: they were registered by the bare resource before
    // (docs/HandsOnQueue.md entry 212), which matched no entry, so no
    // resource was ever restored.
    // An entry has its name in letters every system takes since 2026-08,
    // which is another one for some ("../maps/wood.png").
    std::string folder;
    if (auto* source = reader.getReader()) {
        folder = source->getDirectory();
    }
    const std::vector<std::string>& urls = Resources.getValues();
    for(const auto & url : urls) {
        const std::string name = archiveName(url);
        const std::string portable = Base::Writer::portableEntryName(name.c_str());
        const bool old = portable != name
            && (folder.empty()
                || (Base::isInnerName(name) && Base::FileInfo(folder + "/" + name).exists()));
        if (old) {
            reader.addFile(name.c_str(), this);
        }
        if (!old || folder.empty()) {
            reader.addFile(portable.c_str(), this);
        }
    }

    this->index = 0;
}

void VRMLObject::SaveDocFile (Base::Writer &writer) const
{
    // store the inline files of the VRML file
    if (this->index < Urls.getSize()) {
        std::string url = Urls[this->index];

        Base::FileInfo fi(url);
        // it can happen that the transient directory has changed after
        // saving the 'URLs' in RestoreDocFile() and then we have to
        // try again with the new transient directory -- under the neutral
        // name RestoreDocFile() gives a texture, or the resource's own.
        if (!fi.exists()) {
            fi.setFile(storedPath(Resources[this->index]));
        }

        auto kept = this->index < Resources.getSize() ? unread.find(Resources[this->index])
                                                      : unread.end();
        this->index++;
        if (kept != unread.end() && !fi.exists()) {
            writer.Stream().write(kept->second.data(),
                                  static_cast<std::streamsize>(kept->second.size()));
            return;
        }
        Base::ifstream file(fi, std::ios::in | std::ios::binary);
        if (file) {
            Base::copyWhole(file, writer.Stream(), fi);
        }
    }
}

void VRMLObject::RestoreDocFile(Base::Reader &reader)
{
    // Which resource this entry is: by its name, the order Save wrote them
    // in being the fallback
    const std::string entry = reader.getFileName();
    int which = -1;
    auto isEntry = [&entry](const std::string& name) {
        return entry.size() >= name.size()
            && entry.compare(entry.size() - name.size(), name.size(), name) == 0;
    };
    for (int i = 0; i < Resources.getSize(); ++i) {
        const std::string name = archiveName(Resources[i]);
        if (isEntry(name) || isEntry(Base::Writer::portableEntryName(name.c_str()))) {
            which = i;
            break;
        }
    }
    if (which < 0) {
        which = this->index;
    }
    if (which >= Resources.getSize()) {
        return;
    }

    std::string path = getDocument()->TransientDir.getValue();
    std::string url = Resources[which];
    std::string intname = this->getNameInDocument();
    url = fixRelativePath(intname, ownName(url));

    // A texture goes under a neutral name (docs/HandsOnQueue.md entries
    // 206, 212): the close deletes it with the directory. The view provider
    // points the scene at it.
    const std::string file = storedPath(url);
    if (file.empty()) {
        Base::Console().Error("%s: not a file of this document: %s\n",
                              getFullLabel().c_str(), url.c_str());
        if (++this->index == Urls.getSize()) {
            VrmlFile.touch();
        }
        return;
    }
    // The object's own too, for a scene named through it ("../sub.wrl")
    makeDirectories(path, intname + "/");
    makeDirectories(path, storedName(url));
    Base::FileInfo fi(file);
    restoringUrls = true;
    Resources.set1Value(which, url);
    Urls.set1Value(which, file);
    restoringUrls = false;
    this->index++;

    std::string kept;
    if (stageWhole(reader, fi, kept)) {
        unread.erase(url);
    }
    else {
        // Not a part of it for the resource: that would be saved next
        fi.deleteFile();
        unread[url] = std::move(kept);
        noteUnread(VrmlFile, "the file '" + Base::FileInfo(url).fileName() + "'");
    }

    // after restoring all inline files reload the VRML file
    if (this->index == Urls.getSize()) {
        VrmlFile.touch();
    }
}
