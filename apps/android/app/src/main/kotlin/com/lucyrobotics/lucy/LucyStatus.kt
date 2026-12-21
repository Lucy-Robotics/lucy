package com.lucyrobotics.lucy

sealed interface LucyStatus {
    data class Installing(val percent: Int) : LucyStatus
    data class Starting(val step: StartStep) : LucyStatus
    data class Ready(val backend: Backend) : LucyStatus
    data object Stopped : LucyStatus
    data class Failed(val reason: String) : LucyStatus
    data class NoSpace(val neededGb: Int) : LucyStatus
}

enum class Backend(val launchName: String) {
    EMULATOR("emulator"),
    HARDWARE("hardware"),
}
