package com.liberivixer.youtubeharvester.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.size
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Pause
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Close
import androidx.compose.material3.Icon
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.setValue
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.TextButton
import androidx.compose.material3.IconButton
import androidx.compose.foundation.layout.Column
import androidx.compose.ui.platform.LocalContext
import com.liberivixer.youtubeharvester.download.DownloadServiceController
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import com.liberivixer.youtubeharvester.R
import com.liberivixer.youtubeharvester.model.DownloadJob
import com.liberivixer.youtubeharvester.model.DownloadStatus

@Composable
fun DownloadJobControls(job: DownloadJob, onPause: (String) -> Unit, onResume: (String) -> Unit, onCancel: (String) -> Unit) {
    var confirmSkip by remember(job.jobId) { mutableStateOf(false) }
    val context = LocalContext.current
    if (confirmSkip) AlertDialog(
        onDismissRequest = { confirmSkip = false },
        title = { Text(stringResource(R.string.skip_title)) },
        confirmButton = {
            Column {
                TextButton(onClick = { confirmSkip = false; DownloadServiceController.skip(context, job.jobId, false) }) {
                    Text(stringResource(R.string.skip_later))
                }
                TextButton(onClick = { confirmSkip = false; DownloadServiceController.skip(context, job.jobId, true) }) {
                    Text(stringResource(R.string.skip_archive))
                }
            }
        },
        dismissButton = { TextButton(onClick = { confirmSkip = false }) { Text(stringResource(R.string.cancel)) } },
    )
    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        if (job.status.canPause) IconButton(onClick = { confirmSkip = true }) {
            Icon(Icons.Default.Close, stringResource(R.string.skip_title))
        }
        if (job.status.canPause || job.status.isResumable) {
            val retry = job.status == DownloadStatus.FAILED
            val resume = job.status.isResumable
            OutlinedButton(onClick = { if (resume) onResume(job.jobId) else onPause(job.jobId) }) {
                Icon(if (retry) Icons.Default.Refresh else if (resume) Icons.Default.PlayArrow else Icons.Default.Pause, null)
                Spacer(Modifier.size(6.dp))
                Text(stringResource(if (retry) R.string.download_retry else if (resume) R.string.download_resume else R.string.download_pause))
            }
        }
        OutlinedButton(onClick = { onCancel(job.jobId) }) {
            Icon(Icons.Default.Close, null)
            Spacer(Modifier.size(6.dp))
            Text(stringResource(R.string.cancel))
        }
    }
}
