/***************************************************************************
 *   Copyright (c) 2002 Jürgen Riegel <juergen.riegel@web.de>              *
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


#ifndef APP_PROPERTY_H
#define APP_PROPERTY_H

#include <Base/Exception.h>
#include <Base/Persistence.h>
#include <Base/Stream.h>
#if 0
#   include <boost/any.hpp>
#else
#   include "stx/any.hpp"
#endif
// The signals library (src/3rdParty/FastSignals). Included here rather than
// per site because this is where every DocumentObject-side file picks it up,
// which is what upstream's core headers do too.
#include <fastsignals/signal.h>
#include <bitset>
#include <string>
#include <utility>
#include <vector>
#include <FCGlobal.h>

// WARNING! define this to static thread_local if FreeCAD ever decides to use
// multi-threading recomputation.
#define FC_STATIC static

namespace Py {
class Object;
}

namespace App
{

class PropertyContainer;
class ObjectIdentifier;
namespace Anim
{
struct Layout;
}

/** Base class of all properties
 * This is the father of all properties. Properties are objects which are used
 * in the document tree to parametrize e.g. features and their graphical output.
 * They are also used to gain access from the scripting facility.
 * /par
 * This abstract base class defines all methods shared by all
 * possible properties. It is also possible to define user properties
 * and use them in the framework...
 */
class AppExport Property : public Base::Persistence
{
    TYPESYSTEM_HEADER_WITH_OVERRIDE();

public:
    enum Status
    {
        Touched = 0, // touched property
        Immutable = 1, // can't modify property
        ReadOnly = 2, // for property editor
        Hidden = 3, // for property editor
        Transient = 4, // for property container save
        MaterialEdit = 5, // to turn ON PropertyAppearance edit
        NoMaterialListEdit = 6, // to turn OFF PropertyAppearanceList edit
        Output = 7, // same effect as Prop_Output
        LockDynamic = 8, // prevent being removed from dynamic property
        NoModify = 9, // prevent causing Gui::Document::setModified()
        PartialTrigger = 10, // allow change in partial doc
        NoRecompute = 11, // touch owner for recompute on property change
        Single = 12, // for save/load of floating point numbers
        Ordered = 13, // for PropertyLists whether the order of the elements is
                      // relevant for the container using it
        EvalOnRestore = 14, // In case of expression binding, evaluate the
                            // expression on restore and touch the object on value change.
        Busy = 15, // internal use to avoid recursive signaling
        CopyOnChange = 16, // for Link to copy the linked object on change of the property with this flag
        UserEdit = 17, // cause property editor to create button for user defined editing
        Input = 18, // an independent parameter: the owning object's execute()
                    // never writes it. Enforced during recompute, so consumers
                    // may read it without an ordering dependency.
                    // See docs/InputProperties.md.
        Legacy = 19, // a compatibility name for a value that is really kept
                     // somewhere else: it is here so that old macros and old
                     // documents still land somewhere, and nothing new should
                     // be built on it. Hidden as a rule, and drawn in red
                     // italic under "Show all" so that a reader who goes
                     // looking knows what it is.
                     // See docs/MaterialStorage.md 15.6.

        PropOwnerValue = 20, // corresponding to Prop_OwnerValue; one of the
                             // static bits below, out of their run because
                             // the user bits end it

        // The following bits are corresponding to PropertyType set when the
        // property added. These types are meant to be static, and cannot be
        // changed in runtime. It is mirrored here to save the linear search
        // required in PropertyContainer::getPropertyType()
        //
        PropStaticBegin = 21,
        PropDynamic = 21, // indicating the property is dynamically added
        PropNoPersist = 22, // corresponding to Prop_NoPersist
        PropNoRecompute = 23, // corresponding to Prop_NoRecompute
        PropReadOnly = 24, // corresponding to Prop_ReadOnly
        PropTransient= 25, // corresponding to Prop_Transient
        PropHidden   = 26, // corresponding to Prop_Hidden
        PropOutput   = 27, // corresponding to Prop_Output
        PropStaticEnd = 28,

        User1 = 28, // user-defined status
        User2 = 29, // user-defined status
        User3 = 30, // user-defined status
        User4 = 31  // user-defined status
    };

    using StatusBits = std::bitset<32>;

    Property();
    ~Property() override;

    /// For safe deleting of a dynamic property
    static void destroy(Property *p);

    /** This method is used to get the size of objects
     * It is not meant to have the exact size, it is more or less an estimation
     * which runs fast! Is it two bytes or a GB?
     * This method is defined in Base::Persistence
     * @see Base::Persistence
     */
    unsigned int getMemSize () const override {
        // you have to implement this method in all property classes!
        return sizeof(father) + sizeof(StatusBits);
    }

    /** Get the name of this property in the belonging container
     * With \ref hasName() it can be checked beforehand if a valid name is set.
     * @note If no name is set this function returns an empty string, i.e. "".
     */
    const char* getName() const;
    /** Check if the property has a name set.
     * If no name is set then \ref getName() will return an empty string
     */
    bool hasName() const;
    /** Check if the passed name is valid.
     * If \a name is null or an empty string it's considered invalid,
     * and valid otherwise.
     */
    static bool isValidName(const char* name);

    /** Whether a property TYPE name marks a type internal to a container
     *
     * * Some property types are not values a user may add: they only work as
     * a member of one particular container, because they hold a reference to
     * a sibling property whose storage they really are (Gui::PropertyShapeColor
     * over the appearance, PartGui::PropertyDiffuseColor over its diffuse
     * field). Created standalone -- which is exactly what addDynamicProperty
     * does, and what an undo of a dynamic-property removal does again by
     * re-creating it -- such a property is wired to nothing, and nothing will
     * ever wire it: the owner does that in its own constructor, for its own
     * member.
     *
     * The type system has nowhere to record that (Base::Type carries a name,
     * a parent, a key and an instantiation method, and no flags), so the mark
     * is the NAME: a type whose class name begins with an underscore is
     * internal. Checked by DynamicProperty::addDynamicProperty and by the
     * "add property" dialog, which is where user-created properties come from.
     */
    static bool isInternalType(const char* typeName);

    /** Whether Python's PropertiesList leaves this property out, and Python
     * may not assign it: a class that is its owner's private keeping, not a
     * value of the object -- Part's shape cache, added on the first shape
     * asked with a subname (a selection), NoPersist. Listed, a loop copying
     * every property of one object onto another met it: a fresh object has
     * none (AttributeError), and its getter gives what its setter refuses
     * (TypeError), which stopped BIM_Unclone midway. Upstream has no such
     * properties. Not isInternalType(): such a class is still added as a
     * dynamic property, which an internal type cannot be. C++ and
     * getPropertyByName() see it as before, and `obj.<name>` still reads.
     */
    virtual bool isUnlisted() const { return false; }

    /** Return a fully qualified property name that include its own's name
     * @param python: if true, then return an expression for accessing this property in Python
     */
    virtual std::string getFullName(bool python=false) const;

    /** Return a file name suitable for saving this property
     *
     * `Object.Property`, and `Object.ViewObject.Property` for a view
     * provider's -- the document name is stripped, so the name survives a
     * save-as, and an object's internal name is immutable, so it does not
     * churn while the object lives. Public because it is not only the
     * property that names the property's file: FileBlobManager derives the
     * name of a shared file from its referrer, and has to spell it the same
     * way as a property that writes its own.
     */
    std::string getFileName(const char *postfix=nullptr, const char *prefix=nullptr) const;

    /** Name a property that no container registered
     *
     * For a property held inside another one, which is saved through it:
     * its file is named after it like any property's (getFileName()). \a
     * name must outlive this property.
     */
    void setNameInHolder(const char *name) { myName = name; }

    /// Get the class name of the associated property editor item
    virtual const char* getEditorName() const { return ""; }

    /// Get the type of the property in the container
    short getType() const;

    /// Get the group of this property
    const char* getGroup() const;

    /// Get the documentation of this property
    const char* getDocumentation() const;

    /// Is called by the framework to set the father (container)
    void setContainer(PropertyContainer *Father);

    /// Get a pointer to the PropertyContainer derived class the property belongs to
    PropertyContainer *getContainer() const {return father;}

    /// Set value of property
    virtual void setPathValue(const App::ObjectIdentifier & path, const App::any & value);

    /// Get value of property
    virtual App::any getPathValue(const App::ObjectIdentifier & path) const;

    /// Get Python value of property
    virtual bool getPyPathValue(const App::ObjectIdentifier &, Py::Object &) const {
        return false;
    }

    /// Set python value of property
    virtual bool setPyPathValue(const App::ObjectIdentifier &, const Py::Object &) {
        return false;
    }

    /// Convert p to a canonical representation of it
    virtual App::ObjectIdentifier canonicalPath(const App::ObjectIdentifier & p) const;

    /// Get valid paths for this property; used by auto completer
    virtual void getPaths(std::vector<App::ObjectIdentifier> & paths) const;

    /** Called at the beginning of Document::afterRestore()
     *
     * This function is called without dependency sorting, because some
     * types of link property can only reconstructs the linking information
     * inside this function.
     *
     * One example use case of this function is PropertyLinkSub that uses
     * afterRestore() to parse and restore subname references, which may
     * contain sub-object reference from external document, and there will be
     * special mapping required during object import.
     *
     * Another example is PropertyExpressionEngine which only parse the
     * restored expression in afterRestore(). The reason, in addition to
     * subname mapping like PropertyLinkSub, is that it can handle document
     * name adjustment as well. It internally relies on PropertyXLink to store
     * the external document path for external linking. When the external
     * document is restored, its internal name may change due to name conflict
     * with existing documents.  PropertyExpressionEngine can now auto adjust
     * external references without any problem.
     */
    virtual void afterRestore() {}

    /** A saved value of this property as the things it is made of
     * (docs/TransactionLogJournal.md sec 31.8): for a property that holds many
     * things each known by something of its own -- a sheet's cells by
     * their address, an object's expressions by their path, a list of
     * links by the object -- so that two branches that each changed
     * another of them need not be one value against the other.
     *
     * `fragment` is what Save() wrote. Each item is one thing: what it is
     * known by, and its saved text, which is all that is compared -- two
     * items of one key are the same thing when their text is. False for a
     * property that is one value, which is every property unless it says
     * otherwise, and for a value it cannot take apart (one that names
     * other documents, say).
     */
    using SavedElements = std::vector<std::pair<std::string, std::string>>;
    virtual bool splitSaved(const std::string &fragment, SavedElements &elements) const
    {
        (void)fragment;
        (void)elements;
        return false;
    }
    /// The saved value those things make, in that order.
    virtual bool joinSaved(const SavedElements &elements, std::string &fragment) const
    {
        (void)elements;
        (void)fragment;
        return false;
    }
    /// For splitSaved(): the elements `<tag .../>` of a saved value, each
    /// with the value of its attribute `key`, as written. Attribute values
    /// are written encoded, so there is no `"` or `>` inside one. False for
    /// a tag with no such attribute or no end.
    static bool savedTags(const std::string &fragment, const char *tag, const char *key,
                          SavedElements &elements);

    /** Called before calling DocumentObject::onDocumentRestored()
     *
     * This function is called after finished calling Property::afterRestore()
     * of all properties of objects. By then, the object dependency information
     * is assumed ready. So, unlike Property::afterRestore(), this function is
     * called on objects with dependency order.
     */
    virtual void onContainerRestored() {}

    /** @name Deferred archive-entry restore (docs/DocumentLoad.md §14)
     *
     * A property may opt in to having its RestoreDocFile() parked by
     * the restore and served lazily from the still-indexed document
     * archive. The property's own accessors are then responsible for
     * asking Document::restoreDeferredFile() before touching the value
     * (tracked through the pending flag below, which the document sets
     * when it parks the entry and clears when it serves it). Neither
     * state persists -- both describe this process, not the file.
     */
    //@{
    /// Whether this property's RestoreDocFile() may be parked.
    virtual bool canDeferRestore() const { return false; }
    /// Whether a parked entry has yet to be served.
    virtual bool isRestorePending() const { return false; }
    /// Set/clear the parked state; only the document and the property
    /// itself have business calling this.
    virtual void setRestorePending(bool) {}
    /** Whether there was no memory for it when it was last asked for. It is
     * pending still, and is no empty value (register 1405). Whoever needs the
     * value asks again; a timer or a drawing, which would do so for ever,
     * passes it over.
     */
    virtual bool isRestoreShort() const { return false; }
    /// Set by whoever serves it. The first time says so to the user
    /// `why`: what is said of it, where it is not that memory is short
    virtual void setRestoreShort(bool, const std::string& why = {}) { (void)why; }
    //@}

    /** Property status handling
     */
    //@{
    /// Set the property touched
    virtual void touch();
    /// Test if this property is touched
    virtual bool isTouched() const {
        return _StatusBits.test(Touched);
    }
    /// The Touched bit alone. isTouched() may say more: a link also reads
    /// as touched once its target's revision moved (PropertyLink::isTouched).
    bool hasTouchedBit() const {
        return _StatusBits.test(Touched);
    }
    /// Reset this property touched
    virtual void purgeTouched() {
        _StatusBits.reset(Touched);
    }
    /// return the status bits
    unsigned long getStatus() const;
    bool testStatus(const StatusBits &bits, const StatusBits &mask = StatusBits()) const;
    bool testStatus(Status pos) const;
    void setStatus(Status pos, bool on);
    void setStatusValue(unsigned long status);
    void setStatus(const StatusBits &bits, bool on);
    ///Sets property editable/grayed out in property editor
    void setReadOnly(bool readOnly);
    inline bool isReadOnly() const {
        return testStatus(App::Property::ReadOnly);
    }
    /// Sets precision of properties using floating point
    /// numbers to single, the default is double.
    void setSinglePrecision(bool single) {
        setStatus(App::Property::Single, single);
    }
    /// Gets precision of properties using floating point numbers
    inline bool isSinglePrecision() const {
        return testStatus(App::Property::Single);
    }
    //@}

    /// Returns a new copy of the property (mainly for Undo/Redo and transactions)
    virtual Property *Copy() const = 0;
    /// Paste the value from the property (mainly for Undo/Redo and transactions)
    virtual void Paste(const Property &from) = 0;

    /** Whether this value, a Copy(), may be written on another thread.
     *
     * The transaction log serialises the copies a commit takes on its
     * worker (docs/TransactionLogJournal.md sec 27.99). That is safe for a copy
     * that owns its value outright, which is the default. A copy that
     * shares data the main thread may still change in place answers false
     * and is serialised on the main thread as the commit takes it: a shape
     * whose TShapes are not frozen (ImmutableShapeValues off, or an OCCT
     * without the flag) shares them with the live value and every other
     * holder, so the worker would read them while the main thread edits
     * them -- a crash, or bytes that are not the committed value.
     */
    virtual bool canSaveOffThread() const { return true; }

    /** Holds, for a reader on another thread, what this value shares with
     * others that is not to change under that reader, until what is
     * returned is let go of -- on any thread. Asked on the main thread of a
     * value that answered yes to canSaveOffThread(), as it is handed over.
     * Null where there is nothing to hold, which is the default. A shape
     * holds its element map (docs/TransactionLogJournal.md sec 31.31).
     */
    virtual std::shared_ptr<void> holdForOffThread() const { return {}; }

    /** @name The animation codec (docs/Animation.md 3.12)
     *
     * A property that can be animated says what numbers its value is made of
     * and reads and writes its value as those numbers; curves run on the
     * numbers (App/AnimationCurve.h). One that cannot -- strings, links,
     * shapes -- answers false and is stepped from key to key.
     */
    //@{
    /** Fill in the groups of `layout` for the current value. The caller sets
     * `layout.rotation` first; a rotation is written in that mode. Lists
     * depend on their size. False: not animated by numbers.
     */
    virtual bool getAnimLayout(Anim::Layout &layout) const {
        (void)layout;
        return false;
    }
    /// The current value as the numbers of `layout`
    virtual bool getAnimValue(const Anim::Layout &layout, std::vector<double> &values) const {
        (void)layout;
        (void)values;
        return false;
    }
    /// Set the value from the numbers of `layout`, as an ordinary change
    virtual bool setAnimValue(const Anim::Layout &layout, const std::vector<double> &values) {
        (void)layout;
        (void)values;
        return false;
    }
    //@}

    /** Set the value between those of `from` and `to` by `t` (0 gives from, 1
     * gives to), through the animation codec. Stepped where the type has no
     * codec or the two values do not have the same layout: `from` below one
     * half, `to` from it on.
     */
    virtual void interpolate(const Property &from, const Property &to, float t);

    /// Called when a child property has changed value
    virtual void hasSetChildValue(Property &) {}
    /// Called before a child property changing value
    virtual void aboutToSetChildValue(Property &) {}

    /// Compare if this property has the same content as the given one
    virtual bool isSame(const Property &other) const = 0;
    /// Compare property by comparing their XML content
    bool isSameContent(const Property &other) const;

    /** Whether a shared class-default block may ever speak for this property.
     *
     * The default is no. A property type must opt in before a save is
     * allowed to leave it out in favour of a recorded class default, and
     * before a reader is allowed to paste such a default over it. The
     * opt-in belongs on cheap, deterministic value types only -- eliding a
     * property means serializing it for comparison against the record on
     * every save, and pasting it on any load whose build disagrees. A type
     * whose serialization is expensive (a shape), context-dependent (a
     * Python object), or nondeterministic by construction (a UUID) must
     * stay out, and with this polarity it stays out by doing nothing.
     *
     * This is the type-level gate; PropertyContainer::mustSave() remains
     * the container-level veto for properties whose *absence* from a file
     * carries meaning even though their type is cheap (a view provider's
     * Visibility). Both must agree before a property can be elided.
     */
    virtual bool canShareDefault() const { return false; }
    /** Returns a new copy before change of the property
     *
     * This function is used internally by property to detect changes.
     */
    virtual Property *copyBeforeChange(void) const {return nullptr;}

    void SetRestoreError(const char *) override;

    /** @name A value without its file
     *
     * The value is in a file of its own in the document, and may be without it,
     * or with one that cannot be read (register 1304, 1343, 1341). A property
     * of that kind overrides docFileNotThere(): it is empty then, and marked
     * (setLostDocFile()). The mark is of the value, not of the moment: gone
     * with the next one set, an empty one too, kept by a read, a touch or a
     * move. Its Save() asks for the file all the same, which is written as it
     * was found (Base::Writer::addFile()).
     */
    //@{
    const Base::LostDocFile *lostDocFile() const override
    {
        return isLost() ? _lostDocFile.get() : nullptr;
    }
    /// What a save writes in place of the value there is: that of one that could not
    /// be read (keepUnread()), or not all of it (keepPart()); null for others
    const Base::LostDocFile *unreadPiece() const
    {
        return _lostDocFile && _lostDocFile->xml ? _lostDocFile.get() : nullptr;
    }
    /** Whether `from` is without its file goes with a value taken from it with
     * Copy() or Paste(), as an undo does: called after them.
     */
    virtual void takeLostDocFile(const Property &from);
    /** The value stands in the XML and could not be read: it is lost, as one whose
     * file is, until it is given one, and `piece` is what a save writes for it
     * (App::keptPiece()). One without its text, where that could not be kept, is
     * lost all the same: nothing is made of the default it shows, and a save says
     * so in the file (`unread` on its `<Property>`).
     */
    void keepUnread(Base::LostDocFile piece);
    /** Of the value some was read, and that is there, to be seen and worked with. As
     * long as it is not changed a save writes `piece`, all that the file has.
     *
     * Nor may anything else its owner is made of have changed: lists go by each
     * other's numbers, as a sketch's constraints by its geometry, and those counted
     * in what was read are wrong beside all of it. `others` is what that was at the
     * open (App::inputsDigest()), compared by the save, so that an undo is one.
     */
    void keepPart(Base::LostDocFile piece);
    /// Puts on or takes off the mark of a value that is lost with all of its object, and
    /// changes nothing else
    void markLost(bool lost);
    void notePartOf(const std::string &others);
    /// Whose value is lost, and that it is, for who sees the document
    std::string whyLost() const;
    /// Whether any value ever was, or was read in part, in this process: what asks each
    /// object first
    static bool anyLost();
    /** Asked where the value is read: throws where it is lost and the reader is
     * an object being made anew (DocumentObject::executingObject()).
     */
    void checkRead() const
    {
        if (isLost())
            refuseRead(true);
    }
    /** As checkRead(), where the names of its elements are asked for: noted, and
     * nothing thrown. A link does that while it is being set.
     */
    void noteRead() const
    {
        if (isLost())
            refuseRead(false);
    }
    //@}

    /** Return a unique ID for the property
     *
     * The ID of a property is generated from a monotonically increasing
     * internal counter. The intention of the ID is to be used as a key for
     * mapping, instead of using the raw pointer. Because, it is possible for
     * the runtime memory allocator to reuse just deleted memory, which will
     * cause hard to debug problem if use pointer as key. 
     */
    int64_t getID() const {return _id;}

    /** Last chance to prepare for a save, before anything is written.
     *
     * The writer is the one the save is running through, so a property can
     * see what the document resolved -- the schema above all, which decides
     * whether a document-wide store is in play at all (docs/SharedShapeStorage.md).
     * Everything the save will write is still unwritten when this runs, so a
     * property may still stamp state onto others.
     */
    virtual void beforeSave(Base::Writer &writer) const
    {
        (void)writer;
    }

    friend class PropertyLists;  // reads old files in single precision
    friend class PropertyContainer;
    friend struct PropertyData;
    friend class DynamicProperty;
    /// Brackets a restore from a transaction-log value with aboutToSetValue()
    /// and hasSetValue() (docs/TransactionLogJournal.md sec 24.5).
    friend class PropertyValueRestorer;

private:
    /** Status bits of the property
     * The first 8 bits are used for the base system the rest can be used in
     * descendent classes to mark special statuses on the objects.
     * The bits and their meaning are listed below:
     * 0 - object is marked as 'touched'
     * 1 - object is marked as 'immutable'
     * 2 - object is marked as 'read-only' (for property editor)
     * 3 - object is marked as 'hidden' (for property editor)
     */
    StatusBits _StatusBits;

protected:
    /// Gets called by all setValue() methods after the value has changed
    virtual void hasSetValue();
    /// Gets called by all setValue() methods before the value has changed
    virtual void aboutToSetValue();

    /** Marks the value there is, the empty one, as lost; or takes the mark off.
     * Of a view's the user is told here: an object's and a document's are asked
     * for (Document::lostValues()).
     */
    void setLostDocFile(const Base::LostDocFile &file);
    /// What the user knows the value as: "its stored ... cannot be read"
    virtual std::string lostValueName() const;
    /** Whether the object it is in may not read it either while it is made
     * anew. So for what is given to it: made of nothing, its result would be a
     * guess. Not for what it makes itself, which it may look at first.
     */
    virtual bool isLostToItsOwner() const { return false; }

    /// Verify a path for the current property
    virtual void verifyPath(const App::ObjectIdentifier & p) const;

    // forbidden
    Property(const Property&) = delete;
    Property& operator = (const Property&) = delete;

    template<class T>
    const T *getOldValue() const {
        return static_cast<const T*>(_old.get());
    }

private:
    // Sync status with Property_Type
    void syncType(unsigned type);

    /** Enforce the Input status: throw if this write happened inside execute()
     *
     * Only called once the value is known to have actually changed. Latches the
     * violation on the owning object first, because the throw may be swallowed
     * by AtomicPropertyChange's destructor.
     * See docs/InputProperties.md section 6.
     */
    void checkInputViolation();

private:
    void refuseRead(bool raise) const;

private:
    std::unique_ptr<Base::LostDocFile> _lostDocFile;
    bool isLost() const
    {
        return _lostDocFile && !_lostDocFile->part;
    }
    PropertyContainer *father{nullptr};
    const char *myName{nullptr};
    std::unique_ptr<Property> _old;
    int64_t _id;

public:
    fastsignals::signal<void (const App::Property&)> signalChanged;
};


/** A template class that is used to inhibit multiple nested calls to aboutToSetValue/hasSetValue for properties.
 *
 * A template class that is used to inhibit multiple nested calls to
 * aboutToSetValue/hasSetValue for properties, and only invoke it on change and
 * last time it is needed. This is useful in cases where you want to change multiple
 * values in a property "atomically", using possibly multiple primitive functions
 * that normally would trigger aboutToSetValue/hasSetValue calls on their own.
 *
 * To use, inherit privately from the AtomicPropertyChangeInterface class, using
 * your class name as the template argument. In all cases where you normally would
 * call aboutToSetValue/hasSetValue before and after a change, create an
 * AtomicPropertyChange object. The default constructor assume you are about to
 * change the property and will call property's aboutToSetValue() if the
 * property has not been marked as changed before by any other
 * AtomicPropertyChange instances in current call stack. You can pass 'false'
 * as the a second argument to the constructor, and manually call
 * AtomicPropertyChange::aboutToChange() before actual change, this enables you
 * to prevent unnecessary property copy for undo/redo where there is actual
 * changes. AtomicPropertyChange will guaranetee calling hasSetValue() when the
 * last instance in the current call stack is destroyed.
 *
 * One thing to take note is that, because C++ does not allow throwing
 * exception in destructor, any exception thrown when calling property's
 * hasSetValue() will be caught and swallowed. To allow exception propagation,
 * you can manually call AtomicPropertyChange::tryInvoke(). If the condition is
 * satisfied, it will call hasSetValue() that allows exception propagation.
 */
template<class P> class AtomicPropertyChangeInterface {
protected:
    AtomicPropertyChangeInterface() = default;

public:

    class AtomicPropertyChange {
    public:
        /** Constructor
         *
         * @param prop: the property
         * @param markChange: If true, marks the property as changed if it
         *                    hasn't been marked before, and calls its
         *                    aboutToSetValue().
         */
        explicit AtomicPropertyChange(P & prop, bool markChange=true) : mProp(prop) {
            mProp.signalCounter++;
            if (markChange) {
                // A change refused before it is made (aboutToSetValue()
                // throws: a pinned version, a document still loading) must
                // not leave the count raised: this destructor does not run
                // for a constructor that throws, and a count that never
                // falls back to one silences every later change.
                try {
                    aboutToChange();
                }
                catch (...) {
                    mProp.signalCounter--;
                    throw;
                }
            }
        }

        /** Mark the property as changed
         *
         * It will mark the property as changed only if it has been marked
         * before, and only then will it call the property's aboutToSetValue().
         */
        void aboutToChange() {
            if (!mProp.hasChanged) {
                mProp.hasChanged = true;
                try {
                    mProp.aboutToSetValue();
                }
                catch (...) {
                    // refused before the change: nothing changed to signal
                    mProp.hasChanged = false;
                    throw;
                }
            }
        }

        /** Destructor
         *
         * If the property is marked as changed, and this is the last instance
         * of the class in current call stack, it will call property's
         * hasSetValue()
         */
        ~AtomicPropertyChange() {
            // Signal counter == 1? meaning we are the last one. Invoke
            // hasSetValue() before decrease counter to prevent recursive call
            // triggered by another AtomicPropertyChange created inside
            // hasSetValue(), as it has now been changed to a virtual function.
            if (mProp.signalCounter == 1 && mProp.hasChanged) {
                // Must make sure to not throw in a destructor
                try {
                    mProp.hasSetValue();
                } catch(Base::Exception &e) {
                    e.ReportException();
                } catch(...) {}
                mProp.hasChanged = false;
            }
            if (mProp.signalCounter>0)
                mProp.signalCounter--;
        }

        /** Check and invoke property's hasSetValue()
         *
         * Check if this is the last instance and the property has been marked
         * as changed. If so, invoke property's hasSetValue().
         */
        // Destructor cannot throw. So we provide this function to allow error
        // propagation.
        void tryInvoke() {
            if (mProp.signalCounter==1 && mProp.hasChanged) {
                mProp.hasSetValue();
                if (mProp.signalCounter>0)
                    --mProp.signalCounter;
                mProp.hasChanged = false;
            }
        }

    private:
        P & mProp; /**< Referenced to property we work on */
    };

protected:
    int signalCounter{0}; /**< Counter for invoking transaction start/stop */
    bool hasChanged{false};
};


/** Helper class to construct list like properties
 *
 * This class is not derived from Property so that we can have more that one
 * base class for list like properties, e.g. see PropertyList, and
 * PropertyLinkListBase
 */
class AppExport PropertyListsBase
{
public:
    virtual void setSize(int newSize)=0;
    virtual int getSize() const =0;

    const std::set<int> &getTouchList() const {
        return _touchList;
    }

    void clearTouchList() {
        _touchList.clear();
    }

protected:
    virtual void setPyValues(const std::vector<PyObject*> &vals, const std::vector<int> &indices) {
        (void)vals;
        (void)indices;
        THROW(Base::NotImplementedError);
    }
    void _setPyObject(PyObject *);

protected:
    std::set<int> _touchList;
};

/** Base class of all property lists.
 * The PropertyLists class is the base class for properties which can contain
 * multiple values, not only a single value.
 * All property types which may contain more than one value inherits this class.
 */
class AppExport PropertyLists : public Property, public PropertyListsBase

{
    TYPESYSTEM_HEADER_WITH_OVERRIDE();
public:
    void setPyObject(PyObject *obj) override {
        _setPyObject(obj);
    }

    // if the order of the elements in the list relevant?
    // if yes, certain operations, like restoring must make sure that the
    // order is kept despite errors.
    inline void setOrderRelevant(bool on) { this->setStatus(Status::Ordered,on); }
    inline bool isOrderRelevant() const { return this->testStatus(Status::Ordered);}

    virtual void Save(Base::Writer &writer) const override;
    virtual void Restore(Base::XMLReader &reader) override;
    virtual void SaveDocFile (Base::Writer &writer) const override;
    virtual void RestoreDocFile(Base::Reader &reader) override;
    void docFileNotThere(const Base::LostDocFile &file) override;

    /** What writing this property is about to cost, in bytes
     *
     * Save() weighs a list against the archive entry it would otherwise take
     * out, and getMemSize() answers that for every list whose stored form is
     * its written form. A list that stores itself more compactly than it
     * writes itself -- PropertyAppearanceList at a schema too old for the per
     * field encoding -- has to say so here, or a list that is small in memory
     * and enormous on disk lands inline in Document.xml.
     */
    virtual unsigned int getSaveSize(Base::Writer &writer) const {
        (void)writer;
        return getMemSize();
    }

protected:
    bool isLostToItsOwner() const override;

    /** Returns the XML element name when saving into document XML
     *
     * The default implementation here is the type name stripped with prefix 'Property'
     */
    virtual const char *xmlName() const;

    /// Called to restore the content from the document XML
    virtual void restoreXML(Base::XMLReader &) {
        THROW(Base::NotImplementedError);
    }
    /** Called to save the content from the document XML
     *
     * @return Return true if the current tag is closed with '/>'.
     *
     * Note that the on input, the current tag for storing this property is not
     * closed, i.e. without ending '>', so that the implementation can choose
     * whether to store value as attribute or child elements.
     */
    virtual bool saveXML(Base::Writer &) const {
        THROW(Base::NotImplementedError);
        return false;
    }

    /// Return whether allow to save content to a separate (file) stream
    virtual bool canSaveStream(Base::Writer &) const {
        return false;
    }

    /** What an item took in a file of its own while numbers were written there in
     * single precision, in bytes; 0 for a list which never was. See RestoreDocFile()
     */
    virtual unsigned singlePrecisionSize() const {
        return 0;
    }

    /// Called to save the content into a separate (file) stream
    virtual void restoreStream(Base::InputStream &s, unsigned count) {
        (void)s;
        (void)count;
        THROW(Base::NotImplementedError);
    }

    /// Called to restore the content from a separate (file) stream
    virtual void saveStream(Base::OutputStream &) const {
        THROW(Base::NotImplementedError);
    }
};

/** Helper class to implement PropertyLists */
template<class T, class ListT = std::vector<T>, class ParentT = PropertyLists >
class PropertyListsT: public ParentT
                    , public AtomicPropertyChangeInterface<PropertyListsT<T,ListT,ParentT> >
{
public:
    using const_reference = typename ListT::const_reference;
    using list_type = ListT;
    using parent_type = ParentT;
    using this_type = PropertyListsT<T, ListT, ParentT>;
    using atomic_change = typename AtomicPropertyChangeInterface<
        PropertyListsT<T,ListT,ParentT> >::AtomicPropertyChange;

    friend atomic_change;

    virtual void setSize(int newSize, const_reference def) {
        if(newSize != (int)_lValueList.size()) {
            atomic_change guard(*this);
            _lValueList.resize(newSize,def);
            ParentT::clearTouchList();
            guard.tryInvoke();
        }
    }

    virtual void setSize(int newSize) override {
        if(newSize != (int)_lValueList.size()) {
            atomic_change guard(*this);
            _lValueList.resize(newSize);
            ParentT::clearTouchList();
            guard.tryInvoke();
        }
    }

    int getSize() const override {
        return static_cast<int>(_lValueList.size());
    }

    void setValue(const_reference value) {
        ListT vals;
        vals.resize(1,value);
        setValues(std::move(vals));
    }

    virtual void setValues(ListT &&newValues) {
        atomic_change guard(*this);
        this->_touchList.clear();
        this->_lValueList = std::move(newValues);
        guard.tryInvoke();
    }

    void setValues(const ListT &newValues = ListT()) {
        setValues(ListT(newValues));
    }

    void setValue(const ListT &newValues = ListT()) {
        setValues(newValues);
    }

    const ListT &getValues() const{ParentT::checkRead(); return _lValueList;}

    // alias to getValues
    const ListT &getValue() const{return getValues();}

    const_reference operator[] (int idx) const {ParentT::checkRead(); return _lValueList[idx];}

    bool isSame(const Property &_other) const override {
        if (&_other == this)
            return true;
        auto other = Base::freecad_dynamic_cast<const this_type>(&_other);
        return other && this->getValues() == other->getValues();
    }

    Property *copyBeforeChange(void) const override {
        return this->Copy();
    }

    void setPyObject(PyObject *value) override {
        try {
            setValue(getPyValue(value));
            return;
        }catch(...){}
        parent_type::setPyObject(value);
    }

    virtual void set1Value(int index, const_reference value) {
        int size = getSize();
        if (index<-1 || index>size)
            THROWM(Base::RuntimeError, "index out of bound")

        atomic_change guard(*this, false);
        if (index==-1 || index == size) {
            guard.aboutToChange();
            index = size;
            setSize(index+1,value);
        } else if (value == _lValueList[index]) {
            return;
        } else {
            guard.aboutToChange();
            _lValueList[index] = value;
        }
        this->_touchList.insert(index);
        guard.tryInvoke();
    }

    virtual unsigned int getMemSize (void) const override {
        return static_cast<unsigned int>(_lValueList.size() * sizeof(T));
    }

    template<class F>
    int removeIf(F f) {
        ListT vals;
        int count=0;
        for(auto it=_lValueList.cbegin();it!=_lValueList.cend();++it) {
            const T &v = *it;
            if(f(v)) {
                if(!count)
                    vals.insert(vals.end(),_lValueList.cbegin(),it);
                ++count;
            } else if (count) {
                vals.push_back(v);
            }
        }
        if(count)
            setValues(std::move(vals));
        return count;
    }

protected:

    /** The list, for writing (docs/TransactionLogJournal.md 23.6).
     *
     * The one non-const path to the values, and it needs a live guard,
     * which it marks: the write is then bracketed by aboutToSetValue()
     * and hasSetValue() whatever the caller forgets. A write that
     * reaches the list any other way is invisible to undo, recompute,
     * the view provider and the transaction log, which is why the
     * member is private and this is the only door.
     */
    ListT& mutableValues(atomic_change& guard) {
        guard.aboutToChange();
        return _lValueList;
    }

    void setPyValues(const std::vector<PyObject*>& vals, const std::vector<int>& indices) override
    {
        if (indices.empty()) {
            ListT values {};
            values.reserve(vals.size());
            for (auto *valsContent : vals) {
                values.push_back(getPyValue(valsContent));
            }
            setValues(std::move(values));
            return;
        }
        assert(vals.size() == indices.size());
        atomic_change guard(*this);
        int i {0};
        for (auto index : indices) {
            set1Value(index, getPyValue(vals[i]));
            i++;
        }
        guard.tryInvoke();
    }

    virtual T getPyValue(PyObject* item) const = 0;

private:
    ListT _lValueList;
};

} // namespace App

#endif // APP_PROPERTY_H
