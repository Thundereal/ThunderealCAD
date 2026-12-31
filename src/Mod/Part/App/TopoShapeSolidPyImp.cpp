/***************************************************************************
 *   Copyright (c) 2008 Jürgen Riegel <juergen.riegel@web.de>              *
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
# include <cmath>
# include <memory>
# include <BRepAdaptor_Surface.hxx>
# include <BRepBuilderAPI_MakeSolid.hxx>
# include <BRepCheck_Analyzer.hxx>
# include <BRepClass3d.hxx>
# include <BRepGProp.hxx>
# include <BRepLib.hxx>
# include <BRepOffset_Analyse.hxx>
# include <BRepOffset_Interval.hxx>
# include <BRepOffset_MakeOffset.hxx>
# include <GProp_GProps.hxx>
# include <GProp_PrincipalProps.hxx>
# include <Precision.hxx>
# include <TopExp.hxx>
# include <TopExp_Explorer.hxx>
# include <TopTools_DataMapOfShapeReal.hxx>
# include <TopTools_IndexedDataMapOfShapeListOfShape.hxx>
# include <TopTools_ListOfShape.hxx>
# include <TopoDS.hxx>
# include <TopoDS_CompSolid.hxx>
# include <TopoDS_Shell.hxx>
# include <TopoDS_Solid.hxx>
# include <gp_Ax1.hxx>
# include <gp_Dir.hxx>
# include <gp_Pnt.hxx>
# include <Standard_Failure.hxx>
# include <Standard_Version.hxx>
#endif

#include <Base/GeometryPyCXX.h>
#include <Base/VectorPy.h>

#include "OCCError.h"
#include "Tools.h"

// inclusion of the generated files (generated out of TopoShapeSolidPy.xml)
#include "TopoShapeShellPy.h"
#include "TopoShapeSolidPy.h"
#include "TopoShapeSolidPy.cpp"
#include "PartPyCXX.h"


using namespace Part;

// returns a string which represents the object e.g. when printed in python
std::string TopoShapeSolidPy::representation() const
{
    std::stringstream str;
    str << "<Solid object at " << getTopoShapePtr() << ">";

    return str.str();
}

PyObject *TopoShapeSolidPy::PyMake(struct _typeobject *, PyObject *, PyObject *)
{
    // create a new instance of TopoShapeSolidPy and the Twin object
    return new TopoShapeSolidPy(new TopoShape);
}

// constructor method
int TopoShapeSolidPy::PyInit(PyObject* args, PyObject* /*kwd*/)
{
    if (PyArg_ParseTuple(args, "")) {
        // Undefined Solid
        getTopoShapePtr()->setShape(TopoDS_Solid());
        return 0;
    }

    PyErr_Clear();
    PyObject *obj;
    if (!PyArg_ParseTuple(args, "O!", &(TopoShapePy::Type), &obj))
        return -1;

    try {
#ifndef FC_NO_ELEMENT_MAP
        getTopoShapePtr()->makESolid(*static_cast<TopoShapePy*>(obj)->getTopoShapePtr());
#else
        const TopoDS_Shape& shape = static_cast<TopoShapePy*>(obj)
            ->getTopoShapePtr()->getShape();
        //first, if we were given a compsolid, try making a solid out of it
        TopExp_Explorer CSExp (shape, TopAbs_COMPSOLID);
        TopoDS_CompSolid compsolid;
        int count=0;
        for (; CSExp.More(); CSExp.Next()) {
            ++count;
            compsolid = TopoDS::CompSolid(CSExp.Current());
            if (count > 1)
                break;
        }
        if (count == 0) {
            //no compsolids. Get shells...
            BRepBuilderAPI_MakeSolid mkSolid;
            TopExp_Explorer anExp (shape, TopAbs_SHELL);
            count=0;
            for (; anExp.More(); anExp.Next()) {
                ++count;
                mkSolid.Add(TopoDS::Shell(anExp.Current()));
            }

            if (count == 0)//no shells?
                throw Standard_Failure("No shells or compsolids found in shape");

            TopoDS_Solid solid = mkSolid.Solid();
            BRepLib::OrientClosedSolid(solid);
            getTopoShapePtr()->setShape(solid);
        } else if (count == 1) {
            BRepBuilderAPI_MakeSolid mkSolid(compsolid);
            TopoDS_Solid solid = mkSolid.Solid();
            getTopoShapePtr()->setShape(solid);
        } else /*if (count > 1)*/ {
            throw Standard_Failure("Only one compsolid can be accepted. Provided shape has more than one compsolid.");
        }

#endif
    } _PY_CATCH_OCC(return(-1))

    return 0;
}

Py::Object TopoShapeSolidPy::getMass() const
{
    GProp_GProps props;
    BRepGProp::VolumeProperties(getTopoShapePtr()->getShape(), props);
    double c = props.Mass();
    return Py::Float(c);
}

Py::Object TopoShapeSolidPy::getCenterOfMass() const
{
    GProp_GProps props;
    BRepGProp::VolumeProperties(getTopoShapePtr()->getShape(), props);
    gp_Pnt c = props.CentreOfMass();
    return Py::Vector(Base::Vector3d(c.X(),c.Y(),c.Z()));
}

Py::Object TopoShapeSolidPy::getMatrixOfInertia() const
{
    GProp_GProps props;
    BRepGProp::VolumeProperties(getTopoShapePtr()->getShape(), props);
    gp_Mat m = props.MatrixOfInertia();
    Base::Matrix4D mat;
    for (int i=0; i<3; i++) {
        for (int j=0; j<3; j++) {
            mat[i][j] = m(i+1,j+1);
        }
    }
    return Py::Matrix(mat);
}

Py::Object TopoShapeSolidPy::getStaticMoments() const
{
    GProp_GProps props;
    BRepGProp::VolumeProperties(getTopoShapePtr()->getShape(), props);
    Standard_Real lx,ly,lz;
    props.StaticMoments(lx,ly,lz);
    Py::Tuple tuple(3);
    tuple.setItem(0, Py::Float(lx));
    tuple.setItem(1, Py::Float(ly));
    tuple.setItem(2, Py::Float(lz));
    return tuple;
}

Py::Dict TopoShapeSolidPy::getPrincipalProperties() const
{
    GProp_GProps props;
    BRepGProp::VolumeProperties(getTopoShapePtr()->getShape(), props);
    GProp_PrincipalProps pprops = props.PrincipalProperties();

    Py::Dict dict;
    dict.setItem("SymmetryAxis", Py::Boolean(pprops.HasSymmetryAxis() ? true : false));
    dict.setItem("SymmetryPoint", Py::Boolean(pprops.HasSymmetryPoint() ? true : false));
    Standard_Real lx,ly,lz;
    pprops.Moments(lx,ly,lz);
    Py::Tuple tuple(3);
    tuple.setItem(0, Py::Float(lx));
    tuple.setItem(1, Py::Float(ly));
    tuple.setItem(2, Py::Float(lz));
    dict.setItem("Moments",tuple);
    dict.setItem("FirstAxisOfInertia",Py::Vector(Base::convertTo
        <Base::Vector3d>(pprops.FirstAxisOfInertia())));
    dict.setItem("SecondAxisOfInertia",Py::Vector(Base::convertTo
        <Base::Vector3d>(pprops.SecondAxisOfInertia())));
    dict.setItem("ThirdAxisOfInertia",Py::Vector(Base::convertTo
        <Base::Vector3d>(pprops.ThirdAxisOfInertia())));

    Standard_Real Rxx,Ryy,Rzz;
    pprops.RadiusOfGyration(Rxx,Ryy,Rzz);
    Py::Tuple rog(3);
    rog.setItem(0, Py::Float(Rxx));
    rog.setItem(1, Py::Float(Ryy));
    rog.setItem(2, Py::Float(Rzz));
    dict.setItem("RadiusOfGyration",rog);
    return dict;
}

Py::Object TopoShapeSolidPy::getOuterShell() const
{
    TopoDS_Shell shell;
    const TopoDS_Shape& shape = getTopoShapePtr()->getShape();
    if (!shape.IsNull() && shape.ShapeType() == TopAbs_SOLID)
        shell = BRepClass3d::OuterShell(TopoDS::Solid(shape));
#ifndef FC_NO_ELEMENT_MAP
    TopoShape res;
    res.setShape(shell);
    res.mapSubElement(*getTopoShapePtr());
    return shape2pyshape(res);
#else
    return Py::Object(new TopoShapeShellPy(new TopoShape(shell)),true);
#endif
}

PyObject* TopoShapeSolidPy::getMomentOfInertia(PyObject *args) const
{
    PyObject *p,*d;
    if (!PyArg_ParseTuple(args, "O!O!",&Base::VectorPy::Type,&p
                                      ,&Base::VectorPy::Type,&d))
        return nullptr;
    Base::Vector3d pnt = Py::Vector(p,false).toVector();
    Base::Vector3d dir = Py::Vector(d,false).toVector();

    try {
        GProp_GProps props;
        BRepGProp::VolumeProperties(getTopoShapePtr()->getShape(), props);
        double r = props.MomentOfInertia(gp_Ax1(Base::convertTo<gp_Pnt>(pnt),
                                                Base::convertTo<gp_Dir>(dir)));
        return PyFloat_FromDouble(r);
    } PY_CATCH_OCC
}

PyObject* TopoShapeSolidPy::getRadiusOfGyration(PyObject *args) const
{
    PyObject *p,*d;
    if (!PyArg_ParseTuple(args, "O!O!",&Base::VectorPy::Type,&p
                                      ,&Base::VectorPy::Type,&d))
        return nullptr;
    Base::Vector3d pnt = Py::Vector(p,false).toVector();
    Base::Vector3d dir = Py::Vector(d,false).toVector();

    try {
        GProp_GProps props;
        BRepGProp::VolumeProperties(getTopoShapePtr()->getShape(), props);
        double r = props.RadiusOfGyration(gp_Ax1(Base::convertTo<gp_Pnt>(pnt),
                                                Base::convertTo<gp_Dir>(dir)));
        return PyFloat_FromDouble(r);
    } PY_CATCH_OCC
}

namespace
{
/** Whether two faces that go on into each other smoothly at a common edge are to be moved
 * by different ways; `ways` has those given, any other is not moved. `planes`: and lie in
 * one plane.
 *
 * The kernel moves such faces as one, by the way of one of them or not at all, and calls
 * what comes of it valid (register 1624). Whether they do is what the builder asks too,
 * of the same tolerance and the offset it is given.
 */
bool movesPartOfASmoothSkin(const TopoDS_Shape& solid, const TopTools_DataMapOfShapeReal& ways,
                            bool& planes)
{
    const auto way = [&ways](const TopoDS_Shape& face) {
        return ways.IsBound(face) ? ways.Find(face) : 0.0;
    };
    const auto isPlane = [](const TopoDS_Shape& face) {
        return BRepAdaptor_Surface(TopoDS::Face(face), Standard_False).GetType() == GeomAbs_Plane;
    };
    const double angle = 4 * std::asin(Precision::Confusion() / (0.5 + Precision::Confusion()));
    std::unique_ptr<BRepOffset_Analyse> analysis;
    TopTools_IndexedDataMapOfShapeListOfShape edges;
    TopExp::MapShapesAndAncestors(solid, TopAbs_EDGE, TopAbs_FACE, edges);
    for (int i = 1; i <= edges.Extent(); ++i) {
        const TopTools_ListOfShape& faces = edges(i);
        if (faces.Extent() != 2
            || std::fabs(way(faces.First()) - way(faces.Last())) <= Precision::Confusion()) {
            continue;
        }
        if (!analysis) {
            analysis = std::make_unique<BRepOffset_Analyse>(solid, angle);
        }
        const auto& types = analysis->Type(TopoDS::Edge(edges.FindKey(i)));
        if (!types.IsEmpty() && types.First().Type() == ChFiDS_Tangential) {
            planes = isPlane(faces.First()) && isPlane(faces.Last());
            return true;
        }
    }
    return false;
}
}  // namespace

PyObject* TopoShapeSolidPy::offsetFaces(PyObject *args) const
{
    PyObject *obj;
    Standard_Real offset;

    const TopoDS_Shape& shape = getTopoShapePtr()->getShape();
    BRepOffset_MakeOffset builder;
    // Set here an offset value higher than the tolerance
    builder.Initialize(shape,1.0,Precision::Confusion(),BRepOffset_Skin,Standard_False,Standard_False,GeomAbs_Intersection);
    TopExp_Explorer xp(shape,TopAbs_FACE);
    while (xp.More()) {
        // go through all faces and set offset to zero
        builder.SetOffsetOnFace(TopoDS::Face(xp.Current()), 0.0);
        xp.Next();
    }

    // The builder takes a face for granted. Of one given twice both go by the last
    TopTools_DataMapOfShapeReal ways;
    const auto setOffset = [&builder, &ways](PyObject* item, double value) {
        if (PyObject_TypeCheck(item, &(Part::TopoShapePy::Type))) {
            const TopoDS_Shape& face = static_cast<TopoShapePy*>(item)->getTopoShapePtr()->getShape();
            if (!face.IsNull() && face.ShapeType() == TopAbs_FACE) {
                builder.SetOffsetOnFace(TopoDS::Face(face), value);
                ways.Bind(face, value);
                return true;
            }
        }
        PyErr_SetString(PyExc_TypeError, "Only faces can be moved: something given is not a face");
        return false;
    };

    bool paramOK = false;
    if (PyArg_ParseTuple(args, "Od", &obj,&offset)) {
        paramOK = true;
        Py::Sequence list(obj);
        for (Py::Sequence::iterator it = list.begin(); it != list.end(); ++it) {
            // set offset of the requested faces
            Py::Object pyItem(*it);
            if (!setOffset(pyItem.ptr(), offset)) {
                return nullptr;
            }
        }
    }

    PyErr_Clear();
    if (!paramOK && PyArg_ParseTuple(args, "O!", &PyDict_Type, &obj)) {
        paramOK = true;
        Py::Dict dict(obj);
        for (Py::Dict::iterator it = dict.begin(); it != dict.end(); ++it) {
            // set offset of the requested faces
            Standard_Real value = (double)Py::Float((*it).second.ptr());
            if (!setOffset((*it).first.ptr(), value)) {
                return nullptr;
            }
        }
    }

    if (!paramOK) {
        PyErr_SetString(PyExc_TypeError, "Wrong parameter");
        return nullptr;
    }

    try {
        bool planes = false;
        if (movesPartOfASmoothSkin(shape, ways, planes)) {
            std::string text = "Two of the faces go on into each other smoothly, and can only be "
                               "moved together, by the same distance.";
            if (planes) {
                text += " Or make them one face first (Refine shape).";
            }
            PyErr_SetString(PartExceptionOCCError, text.c_str());
            return nullptr;
        }
        builder.MakeOffsetShape();
        // Not done, there is an empty shape, or whatever it had come to (register 1624)
        std::string why;
        if (!builder.IsDone() || builder.Shape().IsNull()) {
            why = offsetErrorText(int(builder.Error()));
        }
        else if (!BRepCheck_Analyzer(builder.Shape()).IsValid()
                 && BRepCheck_Analyzer(shape).IsValid()) {
            // One that was not valid before may be no worse
            why = "what the kernel made of it is not valid";
        }
        if (!why.empty()) {
            PyErr_SetString(PartExceptionOCCError, ("Moving the faces failed: " + why).c_str());
            return nullptr;
        }
        const TopoDS_Shape& offsetshape = builder.Shape();
#ifndef FC_NO_ELEMENT_MAP
        TopoShape res;
        res.setShape(offsetshape);
        return Py::new_reference_to(shape2pyshape(res));
#else
        return new TopoShapeSolidPy(new TopoShape(offsetshape));
#endif
    } PY_CATCH_OCC
}

PyObject *TopoShapeSolidPy::getCustomAttributes(const char* /*attr*/) const
{
    return nullptr;
}

int TopoShapeSolidPy::setCustomAttributes(const char* /*attr*/, PyObject* /*obj*/)
{
    return 0;
}
