package dev.better.sheet.hotreload

internal class ReloadRules {
    fun pointsPerTap(): Int = 1

    fun label(): String = "Rule baseline"

    fun makeListener(prefix: String): () -> String = { "$prefix baseline" }

    suspend fun jobLabel(waitForSignal: suspend () -> Unit): String {
        waitForSignal()
        return "Job baseline"
    }
}
