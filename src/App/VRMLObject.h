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


#ifndef APP_VRMLOROBJECT_H
#define APP_VRMLOROBJECT_H

#include <map>
#include <string>

#include "GeoFeature.h"
#include "PropertyFile.h"


namespace App
{

class AppExport VRMLObject : public GeoFeature
{
    PROPERTY_HEADER_WITH_OVERRIDE(App::VRMLObject);

public:
    /// Constructor
    VRMLObject();

    /// returns the type name of the ViewProvider
    const char* getViewProviderName() const override {
        return "Gui::ViewProviderVRMLObject";
    }
    DocumentObjectExecReturn *execute() override {
        return DocumentObject::StdReturn;
    }
    short mustExecute() const override;
    PyObject *getPyObject() override;
    void Save (Base::Writer &writer) const override;
    void Restore(Base::XMLReader &reader) override;
    void SaveDocFile (Base::Writer &writer) const override;
    void RestoreDocFile(Base::Reader &reader) override;

    //NOLINTBEGIN
    PropertyFileIncluded VrmlFile;
    PropertyStringList Urls;
    PropertyStringList Resources;
    //NOLINTEND

    /** @name Resources in the transient directory (docs/HandsOnQueue.md
     * entries 206, 212)
     *
     * A restore writes each resource under the transient directory, which
     * a close deletes, and a ransomware guard watches the delete of an image
     * file: a texture is written as `<resource>.blob`. A scene file a VRML
     * Inline names (.wrl, .iv, ...) keeps its name, since Coin opens it by
     * that; none of those is a guarded type.
     */
    //@{
    /// The directory the VRML file was included from, empty if unknown.
    const std::string& getVrmlPath() const
    {
        return vrmlPath;
    }
    /// True if \a resource keeps its own name in the transient directory.
    static bool keepsItsName(const std::string& resource);
    /// \a resource as one of the document's own files. A VRML file may name
    /// one beside its folder ("../maps/wood.png"): what leads out is put in
    /// other letters ("__/maps/wood.png"). A scene keeps its name as long as
    /// that ends up in the document's folder, since Coin follows it.
    static std::string ownName(const std::string& resource);
    /// The file \a resource has under the transient directory, relative to
    /// it: `<resource>.blob` for a texture, in letters every system takes.
    static std::string storedName(const std::string& resource);
    /// The archive entry of \a resource, `<Obj>.<Obj>/<path>`: the object
    /// named by the resource's own first segment, as Save always wrote it
    /// (this object's name for one with no segment).
    std::string archiveName(const std::string& resource) const;
    //@}

protected:
    void onChanged(const App::Property*) override;
    /// The name of \a resource among the resources, below the object's own
    /// name; its place under \a prefix where it lies there, else its bare name.
    std::string getRelativePath(const std::string& prefix, const std::string& resource) const;
    /// The names of the files in Urls, each one of its own
    std::vector<std::string> resourceNames() const;
    std::string fixRelativePath(const std::string&, const std::string&) const;
    void makeDirectories(const std::string&, const std::string&);
    /// The resource's file in the transient directory, empty where it would
    /// not lie in there
    std::string storedPath(const std::string& resource) const;

private:
    mutable std::string vrmlPath;
    mutable int index{0};
    /// Set while a restore fills Urls: Resources are the saved ones then,
    /// not to be derived again from the transient paths.
    bool restoringUrls{false};
    /// What the document's file has of a resource the opening could not
    /// write whole to the transient directory, by the resource (register 1223)
    std::map<std::string, std::string> unread;
};

} //namespace App


#endif // APP_INVENTOROBJECT_H
