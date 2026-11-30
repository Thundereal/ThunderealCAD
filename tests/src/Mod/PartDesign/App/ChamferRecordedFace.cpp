// SPDX-License-Identifier: LGPL-2.1-or-later

// PartDesign::Chamfer::recordedFace: which of an edge's two faces the face a
// two-size chamfer keeps on record (_FirstFaces) is -- by name, or by the
// face's own tag, origin and type where a naming version renamed it
// (realthunder/FreeCAD#580), and that only when exactly one of the two faces
// matches.

#include <gtest/gtest.h>

#include <string>

#include <Mod/PartDesign/App/FeatureChamfer.h>

using PartDesign::Chamfer;
using Face = PartDesign::Chamfer::RecordedFace;

namespace
{

// #580's names: the pad's side face as naming 16 wrote it, as 17 writes it,
// and the base face
const std::string recorded16 = "#1b;:M;FUS;:H6ee:7,F";
const std::string side17 = "#1b;:H6ee,F";
const std::string base17 = "#19;:H6ee,F";

}  // namespace

TEST(ChamferRecordedFace, theNameItselfIsAMatch)
{
    bool byTag = true;
    EXPECT_EQ(Chamfer::recordedFace(side17, side17, base17, &byTag), Face::First);
    EXPECT_FALSE(byTag);
    EXPECT_EQ(Chamfer::recordedFace(side17, base17, side17, &byTag), Face::Last);
    EXPECT_FALSE(byTag);
}

TEST(ChamferRecordedFace, aRenamedFaceIsFoundByItsTag)
{
    // 8.0.1 lists the base first: the face on record is the edge's last
    bool byTag = false;
    EXPECT_EQ(Chamfer::recordedFace(recorded16, base17, side17, &byTag), Face::Last);
    EXPECT_TRUE(byTag);
    EXPECT_EQ(Chamfer::recordedFace(recorded16, side17, base17, &byTag), Face::First);
    EXPECT_TRUE(byTag);
    // and the other way: a record in naming 17's form, a face in 16's
    EXPECT_EQ(Chamfer::recordedFace(side17, base17, recorded16, &byTag), Face::Last);
    EXPECT_TRUE(byTag);
}

TEST(ChamferRecordedFace, bothFacesMatchingTheTagIsNoMatch)
{
    // two faces of the edge with the same tag, origin and type: which one
    // the record meant is not known, and a guess is not made
    bool byTag = true;
    EXPECT_EQ(Chamfer::recordedFace(recorded16, side17, "#1b;:M;CUT;:H6ee:7,F", &byTag),
              Face::Neither);
    EXPECT_FALSE(byTag);
}

TEST(ChamferRecordedFace, neitherFaceMatchingIsNoMatch)
{
    bool byTag = true;
    // another face's tag
    EXPECT_EQ(Chamfer::recordedFace("#2c;:M;FUS;:H6ee:7,F", base17, side17, &byTag),
              Face::Neither);
    EXPECT_FALSE(byTag);
    // the tag, from another object
    EXPECT_EQ(Chamfer::recordedFace("#1b;:M;FUS;:H6ef:7,F", base17, side17), Face::Neither);
    // the tag, of another type
    EXPECT_EQ(Chamfer::recordedFace("#1b;:M;FUS;:H6ee:7,E", base17, side17), Face::Neither);
    // nothing a tag can be read from
    EXPECT_EQ(Chamfer::recordedFace("no such face", base17, side17), Face::Neither);
    EXPECT_EQ(Chamfer::recordedFace("", base17, side17), Face::Neither);
}
