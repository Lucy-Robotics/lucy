package com.lucyrobotics.lucy

import java.io.File
import java.io.IOException
import java.io.InputStream

class NotEnoughSpace(val neededGb: Int) : IOException("$neededGb GB of free storage needed")

class UbuntuImage(
    private val filesDir: File,
    private val version: String,
    private val packedSize: Long,
    private val open: () -> InputStream,
    private val unpackCommand: (File) -> List<String> = { listOf("/system/bin/tar", "xzf", "-", "-C", it.path) },
) {
    val root = File(filesDir, "ubuntu")
    val home = File(filesDir, "home")
    private val installedVersion = File(filesDir, "ubuntu.version")

    fun install(onProgress: (Int) -> Unit) {
        home.mkdirs()
        if (installedVersion.isFile && installedVersion.readText() == version) return
        onProgress(0)
        installedVersion.delete()
        root.deleteRecursively()
        root.mkdirs()
        if (filesDir.usableSpace < UNPACKED_BYTES) throw NotEnoughSpace(NEEDED_GB)
        unpack(onProgress)
        installedVersion.writeText(version)
    }

    private fun unpack(onProgress: (Int) -> Unit) {
        val tar = ProcessBuilder(unpackCommand(root)).redirectErrorStream(true).start()
        val copied = runCatching {
            open().use { image ->
                tar.outputStream.use { sink ->
                    val buffer = ByteArray(1 shl 20)
                    var done = 0L
                    while (true) {
                        val count = image.read(buffer)
                        if (count < 0) break
                        sink.write(buffer, 0, count)
                        done += count
                        onProgress((100 * done / packedSize).toInt())
                    }
                }
            }
        }
        val messages = tar.inputStream.bufferedReader().readText()
        if (tar.waitFor() != 0) throw IOException("unpacking failed: ${messages.takeLast(200)}")
        copied.getOrThrow()
    }

    private companion object {
        const val NEEDED_GB = 2
        const val UNPACKED_BYTES = 1_600_000_000L
    }
}
