package com.lucyrobotics.lucy

import java.io.File

class Proot(private val libraries: File, private val image: UbuntuImage, private val cache: File) {
    private val sharedMemory = File(cache, "shm")

    fun command(program: List<String>): List<String> = listOf(
        File(libraries, "libproot.so").path,
        "-r", image.root.path,
        "-0", "--link2symlink", "--kill-on-exit",
        "-b", "/dev", "-b", "/proc", "-b", "/sys",
        "-b", "$sharedMemory:/dev/shm",
        "-b", "${image.home}:/root",
        "-w", "/root",
    ) + program

    fun environment(): Map<String, String> = mapOf(
        "PROOT_LOADER" to File(libraries, "libproot_loader.so").path,
        "PROOT_TMP_DIR" to cache.path,
        "ANDROID_ROOT" to "/system",
        "HOME" to "/root",
        "LANG" to "C.UTF-8",
        "PATH" to "/usr/bin:/bin",
        "TMPDIR" to "/tmp",
    )

    fun start(vararg program: String): Process {
        sharedMemory.deleteRecursively()
        sharedMemory.mkdirs()
        return ProcessBuilder(command(program.toList()))
            .redirectErrorStream(true)
            .apply {
                environment().clear()
                environment().putAll(this@Proot.environment())
            }
            .start()
    }
}
