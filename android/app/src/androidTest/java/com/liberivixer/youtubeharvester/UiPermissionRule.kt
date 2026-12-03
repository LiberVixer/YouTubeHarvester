package com.liberivixer.youtubeharvester

import android.Manifest
import android.os.Build
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.rules.ExternalResource

/** Grant app permissions before launching Compose, not over its first frame. */
class UiPermissionRule : ExternalResource() {
    override fun before() {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val permissions = buildList {
            if (Build.VERSION.SDK_INT <= 28) add(Manifest.permission.WRITE_EXTERNAL_STORAGE)
            if (Build.VERSION.SDK_INT >= 33) add(Manifest.permission.POST_NOTIFICATIONS)
        }
        for (permission in permissions) {
            if (androidx.core.content.ContextCompat.checkSelfPermission(
                    instrumentation.targetContext, permission,
                ) == android.content.pm.PackageManager.PERMISSION_GRANTED) continue
            android.os.ParcelFileDescriptor.AutoCloseInputStream(
                instrumentation.uiAutomation.executeShellCommand(
                    "pm grant ${instrumentation.targetContext.packageName} $permission",
                ),
            ).use { it.readBytes() }
        }
    }
}
