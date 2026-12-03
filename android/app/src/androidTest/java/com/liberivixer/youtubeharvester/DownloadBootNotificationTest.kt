package com.liberivixer.youtubeharvester

import android.app.Notification
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Intent
import androidx.test.core.app.ApplicationProvider
import com.liberivixer.youtubeharvester.download.DownloadBootNotification
import com.liberivixer.youtubeharvester.download.DownloadForegroundService
import com.liberivixer.youtubeharvester.ui.LocaleController
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.Test
import org.junit.Rule

class DownloadBootNotificationTest {
    @get:Rule val permissions = UiPermissionRule()
    @Test fun recoveryNotificationOffersForegroundResumeWithoutOpeningActivity() {
        val context = ApplicationProvider.getApplicationContext<android.content.Context>()
        val manager = context.getSystemService(NotificationManager::class.java)
        assumeTrue(manager.areNotificationsEnabled())
        try {
            DownloadBootNotification.show(context)
            awaitNotificationState { manager.activeNotifications.any { it.id == 25002 } }
            val notification = manager.activeNotifications.single { it.id == 25002 }.notification
            val action = notification.actions.single()
            val expected = PendingIntent.getForegroundService(context, 25002,
                Intent(context, DownloadForegroundService::class.java)
                    .setAction(DownloadForegroundService.ACTION_RUN),
                PendingIntent.FLAG_NO_CREATE or PendingIntent.FLAG_IMMUTABLE)
            assertNotNull("Existing foreground-service PendingIntent", expected)
            assertEquals(expected, action.actionIntent)
            assertEquals(context.packageName, action.actionIntent.creatorPackage)
            assertEquals(action.actionIntent, notification.contentIntent)
            assertEquals(LocaleController.wrap(context).getString(R.string.download_recovery_title),
                notification.extras.getCharSequence(Notification.EXTRA_TITLE).toString())
            DownloadBootNotification.clear(context)
            awaitNotificationState { manager.activeNotifications.none { it.id == 25002 } }
            assertFalse(manager.activeNotifications.any { it.id == 25002 })
        } finally { DownloadBootNotification.clear(context) }
    }

    private fun awaitNotificationState(condition: () -> Boolean) {
        val deadline = android.os.SystemClock.elapsedRealtime() + 5000
        while (!condition() && android.os.SystemClock.elapsedRealtime() < deadline) {
            Thread.sleep(20)
        }
        assertTrue("Notification state did not settle", condition())
    }
}
