package com.lucyrobotics.lucy

import java.io.ByteArrayOutputStream
import java.io.File
import java.io.IOException
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import org.tukaani.xz.LZMA2Options
import org.tukaani.xz.XZOutputStream

class UbuntuImageTest {
    @get:Rule
    val folder = TemporaryFolder()

    private fun packed(name: String): ByteArray {
        val source = folder.newFolder()
        File(source, name).writeText("lucy")
        val tar = ProcessBuilder("tar", "cf", "-", "-C", source.path, ".").start()
        val packed = ByteArrayOutputStream()
        XZOutputStream(packed, LZMA2Options()).use { tar.inputStream.copyTo(it) }
        return packed.toByteArray()
    }

    private fun image(version: String, content: ByteArray) = UbuntuImage(
        folder.root, version, content.size.toLong(), { content.inputStream() },
        { listOf("tar", "xf", "-", "-C", it.path) },
    )

    @Test
    fun `the same image is only unpacked once`() {
        val progress = mutableListOf<Int>()
        image("1", packed("first")).install(progress::add)
        assertEquals(100, progress.last())
        assertTrue(File(folder.root, "ubuntu/first").isFile)

        progress.clear()
        image("1", packed("ignored")).install(progress::add)
        assertTrue(progress.isEmpty())
    }

    @Test
    fun `a new image replaces the old one and keeps the user's files`() {
        val old = image("1", packed("old")).apply { install {} }
        File(old.home, "calibration").writeText("mine")

        image("2", packed("new")).install {}

        assertFalse(File(folder.root, "ubuntu/old").exists())
        assertTrue(File(folder.root, "ubuntu/new").isFile)
        assertEquals("mine", File(old.home, "calibration").readText())
    }

    @Test
    fun `a broken image is unpacked again at the next start`() {
        assertThrows(IOException::class.java) { image("1", "not a tar".toByteArray()).install {} }

        image("1", packed("good")).install {}

        assertTrue(File(folder.root, "ubuntu/good").isFile)
    }
}
