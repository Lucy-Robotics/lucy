package com.lucyrobotics.lucy

enum class StartStep(private val sign: String?, val label: Int) {
    LAUNCHING(null, R.string.starting),
    PANEL("Opening the Control Panel", R.string.starting_panel),
    ARM("Starting the arm", R.string.starting_arm),
    ;

    val percent get() = 100 * (ordinal + 1) / (entries.size + 1)

    companion object {
        fun shownBy(line: String): StartStep? = entries.firstOrNull { it.sign != null && it.sign in line }
    }
}
