# SPDX-License-Identifier: LGPL-2.1-or-later
# Unit tests of the PMI module (docs/GDandT.md)

from PMITests.TestModel import (  # noqa: F401
    TestAdvisor,
    TestAngleSide,
    TestApi,
    TestCheck,
    TestDatumLetter,
    TestDatumTarget,
    TestDimensionOn,
    TestEdges,
    TestFormedAngle,
    TestModel,
    TestPlacesPutBack,
    TestPresentation,
    TestQuery,
    TestRepair,
    TestTextHeight,
    TestUndone,
    TestView,
    TestViewObjects,
)
from PMITests.TestDrawing import (  # noqa: F401
    TestAngles,
    TestHoleDistances,
    TestImportModelAnnotations,
    TestMarksOnTheirOwnFace,
)
from PMITests.TestReferences import (  # noqa: F401
    TestOldFiles,
    TestOwnReferences,
    TestOwnRepair,
    TestOwnUndone,
)
from PMITests.TestStep import (  # noqa: F401
    TestNistSet,
    TestStepExport,
    TestStepImport,
    TestStepRoundTrip,
    TestStepSharedAspects,
    TestStepShapes,
)
