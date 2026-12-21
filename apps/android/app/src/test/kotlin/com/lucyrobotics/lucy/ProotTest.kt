package com.lucyrobotics.lucy

import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class ProotTest {
    private val image = UbuntuImage(File("/data/files"), "1", 0, { error("not read") })
    private val proot = Proot(File("/app/lib"), image, File("/data/cache"))

    @Test
    fun `the program runs in the image with the user's files as its home`() {
        val command = proot.command(listOf("/opt/lucy/start", "hardware"))

        assertEquals("/app/lib/libproot.so", command.first())
        assertEquals(listOf("/opt/lucy/start", "hardware"), command.takeLast(2))
        assertTrue(command.windowed(2).contains(listOf("-r", "/data/files/ubuntu")))
        assertTrue(command.windowed(2).contains(listOf("-b", "/data/files/home:/root")))
    }

    @Test
    fun `Lucy is told that it runs on Android`() {
        assertEquals("/system", proot.environment()["ANDROID_ROOT"])
    }
}
