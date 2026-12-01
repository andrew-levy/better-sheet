package dev.better.sheet.hotreload

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.ViewModel
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.cancel
import kotlinx.coroutines.launch

class PlaygroundModel : ViewModel() {
    private val scope = CoroutineScope(Dispatchers.Main)
    private val rules = ReloadRules()
    private val listener = rules.makeListener("Listener")
    var draft by mutableStateOf("")
    var points by mutableIntStateOf(0)
        private set
    var measurements by mutableIntStateOf(0)
        private set
    var outcome by mutableStateOf("Ready")
        private set

    fun award() {
        points += rules.pointsPerTap()
    }

    fun evaluate() {
        outcome = rules.label()
    }

    fun invokeListener() {
        outcome = listener()
    }

    fun runJob() {
        outcome = "Running"
        scope.launch { outcome = rules.jobLabel() }
    }

    fun measureAgain() {
        measurements++
    }

    override fun onCleared() {
        scope.cancel()
    }
}
