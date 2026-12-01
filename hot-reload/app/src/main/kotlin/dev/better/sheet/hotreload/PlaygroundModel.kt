package dev.better.sheet.hotreload

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.ViewModel
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.cancel
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.launch

class PlaygroundModel : ViewModel() {
    private val scope = CoroutineScope(Dispatchers.Main)
    private val rules = ReloadRules()
    private val listener = rules.makeListener("Listener")
    private val signature = SignatureCaller()
    private val fieldRules = FieldRules()
    private val resumeSignal = Channel<Unit>()
    private var pendingJob: Job? = null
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

    internal fun handle(event: PlaygroundEvent) {
        outcome = when (event) {
            is PlaygroundEvent.Submit -> event.label()
        }
    }

    fun invokeListener() {
        outcome = listener()
    }

    fun evaluateSignature() {
        outcome = signature.invoke()
    }

    fun runJob() {
        if (pendingJob?.isActive == true) return
        outcome = "Running"
        pendingJob = scope.launch { outcome = rules.jobLabel { resumeSignal.receive() } }
    }

    fun resumeJob() {
        resumeSignal.trySend(Unit)
    }

    fun measureAgain() {
        measurements++
        outcome = fieldRules.next()
    }

    override fun onCleared() {
        scope.cancel()
    }
}
