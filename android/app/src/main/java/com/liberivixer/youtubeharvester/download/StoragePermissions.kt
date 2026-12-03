package com.liberivixer.youtubeharvester.download

import android.Manifest

internal fun legacyStoragePermissions(sdk: Int): List<String> =
    if (sdk <= 28) listOf(Manifest.permission.READ_EXTERNAL_STORAGE, Manifest.permission.WRITE_EXTERNAL_STORAGE)
    else emptyList()
