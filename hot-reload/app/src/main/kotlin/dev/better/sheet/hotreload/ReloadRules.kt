package dev.better.sheet.hotreload

import kotlinx.coroutines.delay

internal class ReloadRules {
    fun pointsPerTap(): Int = 1

    fun label(): String = "Rule baseline"

    fun makeListener(prefix: String): () -> String = { "$prefix baseline" }

    suspend fun jobLabel(): String {
        delay(300)
        return "Job baseline"
    }
}
