package com.lucyrobotics.lucy

import java.io.File
import java.io.FilterInputStream
import java.io.IOException
import java.io.InputStream
import org.tukaani.xz.XZInputStream

class NotEnoughSpace(val neededGb: Int) : IOException("$neededGb GB of free storage needed")

class UbuntuImage(
    private val filesDir: File,
    private val version: String,
    private val packedSize: Long,
    private val open: () -> InputStream,
    private val unpackCommand: (File) -> List<String> = { listOf("/system/bin/tar", "xf", "-", "-C", it.path) },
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
            val packed = CountedInput(open())
            tar.outputStream.use { sink ->
                XZInputStream(packed).use { image ->
                    val buffer = ByteArray(1 shl 20)
                    while (true) {
                        val count = image.read(buffer)
                        if (count < 0) break
                        sink.write(buffer, 0, count)
                        onProgress((100 * packed.count / packedSize).toInt())
                    }
                }
            }
        }
        val messages = tar.inputStream.bufferedReader().readText()
        if (tar.waitFor() != 0) throw IOException("unpacking failed: ${messages.takeLast(200)}")
        copied.getOrThrow()
    }

    private class CountedInput(input: InputStream) : FilterInputStream(input) {
        var count = 0L
            private set

        override fun read(): Int = super.read().also { if (it >= 0) count++ }

        override fun read(buffer: ByteArray, offset: Int, length: Int): Int =
            super.read(buffer, offset, length).also { if (it > 0) count += it }
    }

    private companion object {
        const val NEEDED_GB = 1
        const val UNPACKED_BYTES = 600_000_000L
    }
}
