package com.lucyrobotics.lucy

enum class StartStep(private val sign: String?, val label: Int) {
    LAUNCHING(null, R.string.starting),
    MODULES("lucy.launch: robot_package=", R.string.starting_modules),
    CONFIGURATION("Calibration ready", R.string.starting_configuration),
    PANEL("/config/get is up", R.string.starting_panel),
    ARM("Control Panel: http", R.string.starting_arm),
    ;

    val percent get() = 100 * (ordinal + 1) / (entries.size + 1)

    companion object {
        fun shownBy(line: String): StartStep? = entries.firstOrNull { it.sign != null && it.sign in line }
    }
}
