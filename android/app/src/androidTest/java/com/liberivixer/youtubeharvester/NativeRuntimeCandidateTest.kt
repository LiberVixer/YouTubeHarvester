package com.liberivixer.youtubeharvester

import android.util.Log
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.liberivixer.youtubeharvester.media.AndroidYtDlpRuntime
import java.io.File
import java.util.UUID
import java.util.concurrent.TimeUnit
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class NativeRuntimeCandidateTest {
    @RequiresExternalFixture
    @Test fun offlineCandidateMediaAndPythonModules() {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val context = instrumentation.targetContext
        val arguments = InstrumentationRegistry.getArguments()
        val expected = listOf("ffmpeg", "mutagen", "crypto").associateWith { name ->
            requireNotNull(arguments.getString("native.$name.version")) {
                "Provide native.$name.version for the exact candidate under test"
            }
        }
        AndroidYtDlpRuntime.ensure(context, requireFfmpeg = true)
        val workspace = File(context.cacheDir, "native-candidate-${UUID.randomUUID()}")
        check(workspace.mkdirs())
        val script = File(workspace, "probe.py")
        instrumentation.context.assets.open("native_candidate_probe.py").use { input ->
            script.outputStream().use { output -> input.copyTo(output) }
        }
        val report = File(workspace, "report.json")
        val transcript = File(workspace, "transcript.txt")
        val native = File(context.applicationInfo.nativeLibraryDir)
        val packages = File(context.noBackupFilesDir, "youtubedl-android/packages")
        val builder = ProcessBuilder(
            File(native, "libpython.so").absolutePath, "-B", script.absolutePath,
            "--ffmpeg", File(native, "libffmpeg.so").absolutePath,
            "--ffprobe", File(native, "libffprobe.so").absolutePath,
            "--workspace", workspace.absolutePath, "--report", report.absolutePath,
            "--ffmpeg-version", expected.getValue("ffmpeg"),
            "--mutagen-version", expected.getValue("mutagen"),
            "--crypto-version", expected.getValue("crypto"),
        ).redirectErrorStream(true).redirectOutput(transcript)
        builder.environment().putAll(mapOf(
            "LD_LIBRARY_PATH" to listOf(File(packages, "ffmpeg/usr/lib"), File(packages, "python/usr/lib"), native)
                .joinToString(":") { it.absolutePath },
            "PYTHONHOME" to File(packages, "python/usr").absolutePath,
            "HOME" to workspace.absolutePath,
            "TMPDIR" to workspace.absolutePath,
        ))
        val process = builder.start()
        try {
            val completed = process.waitFor(300, TimeUnit.SECONDS)
            assertTrue("Native probe timed out: ${transcript.readText()}", completed)
            assertEquals(transcript.readText(), 0, process.exitValue())
            val result = JSONObject(report.readText())
            assertTrue(result.toString(), result.getBoolean("passed"))
            assertEquals(expected.getValue("mutagen"), result.getString("mutagen"))
            assertEquals(expected.getValue("crypto"), result.getString("cryptodome"))
            result.remove("commands")
            Log.i("NativeCandidateProbe", result.toString())
        } finally {
            process.destroyForcibly()
        }
    }
}
