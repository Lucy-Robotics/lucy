package com.lucyrobotics.lucy

import android.util.Log
import java.io.File
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.TimeUnit
import kotlin.concurrent.thread

class LucyStack(private val proot: Proot, image: UbuntuImage) {
    private val pidFile = File(image.root, "tmp/lucy.pid")

    @Volatile
    private var process: Process? = null

    @Volatile
    var lastLine = ""
        private set

    var backend: Backend? = null
        private set

    val running get() = process?.isAlive == true

    fun start(backend: Backend, onStep: (StartStep) -> Unit, onExit: (exitCode: Int) -> Unit) {
        pidFile.delete()
        val started = proot.start("/opt/lucy/start", backend.launchName, if (BuildConfig.SIMULATION_ONLY) "simulation-only" else "")
        process = started
        this.backend = backend
        thread(name = "lucy-log") {
            try {
                started.inputStream.bufferedReader().forEachLine {
                    lastLine = it
                    Log.i(TAG, it)
                    StartStep.shownBy(it)?.let(onStep)
                }
            } catch (e: IOException) {
                Log.w(TAG, "Lucy's output was cut", e)
            }
            val exitCode = started.waitFor()
            if (process === started) onExit(exitCode)
        }
    }

    fun awaitRobot(givenUp: () -> Boolean): Boolean {
        val wait = RobotWait(JOINTS_SECONDS * 1000)
        while (running && !givenUp()) {
            if (wait.over(ask("api/robot/joints"), System.nanoTime() / 1_000_000)) return true
            Thread.sleep(POLL_MS)
        }
        return false
    }

    fun stop() {
        val stopping = process ?: return
        process = null
        backend = null
        launchPid()?.let { android.os.Process.sendSignal(it, SIGINT) }
        if (!stopping.waitFor(STOP_SECONDS, TimeUnit.SECONDS)) {
            Log.w(TAG, "Lucy did not stop in $STOP_SECONDS s, killing it")
            stopping.destroyForcibly().waitFor()
        }
    }

    private fun launchPid(): Int? =
        runCatching { pidFile.readText().trim().toInt() }.getOrNull()

    private fun ask(path: String): String? = runCatching {
        val connection = URL("$PANEL_URL$path").openConnection() as HttpURLConnection
        connection.connectTimeout = TIMEOUT_MS
        connection.readTimeout = TIMEOUT_MS
        try {
            connection.inputStream.bufferedReader().readText()
        } finally {
            connection.disconnect()
        }
    }.getOrNull()

    companion object {
        const val PANEL_URL = "http://localhost:4004/"
        private const val TAG = "Lucy"
        private const val SIGINT = 2
        private const val STOP_SECONDS = 15L
        private const val POLL_MS = 500L
        private const val TIMEOUT_MS = 2000
        private const val JOINTS_SECONDS = 30L
    }
}
