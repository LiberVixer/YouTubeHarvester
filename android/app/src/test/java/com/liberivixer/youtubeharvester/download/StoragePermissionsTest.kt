package com.liberivixer.youtubeharvester.download

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class StoragePermissionsTest {
    @Test fun legacyStorageNeedsBothReadAndWrite() {
        for (sdk in 26..28) {
            assertEquals(listOf("android.permission.READ_EXTERNAL_STORAGE",
                "android.permission.WRITE_EXTERNAL_STORAGE"), legacyStoragePermissions(sdk))
        }
    }

    @Test fun modernStorageDoesNotRequestLegacyPermissions() {
        for (sdk in listOf(29, 30, 35, 37)) {
            assertTrue(legacyStoragePermissions(sdk).isEmpty())
        }
    }
}
