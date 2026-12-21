package com.lucyrobotics.lucy

object ProgramLauncher {
    init {
        System.loadLibrary("program_launcher")
    }

    external fun launch(command: Array<String>, sharedFd: Int): Int

    external fun awaitExit(pid: Int)
}
