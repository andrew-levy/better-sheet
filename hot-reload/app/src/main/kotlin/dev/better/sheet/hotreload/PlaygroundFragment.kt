package dev.better.sheet.hotreload

import android.os.Bundle
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import androidx.compose.ui.platform.ComposeView
import androidx.compose.ui.platform.ViewCompositionStrategy
import androidx.fragment.app.Fragment
import androidx.lifecycle.ViewModelProvider

class PlaygroundFragment : Fragment() {
    override fun onCreateView(
        inflater: LayoutInflater,
        container: ViewGroup?,
        savedInstanceState: Bundle?,
    ): View {
        val activity = requireActivity()
        val model = ViewModelProvider(activity)[PlaygroundModel::class.java]
        val activityId = System.identityHashCode(activity)
        val fragmentId = System.identityHashCode(this)
        return ComposeView(requireContext()).apply {
            setViewCompositionStrategy(ViewCompositionStrategy.DisposeOnViewTreeLifecycleDestroyed)
            setContent {
                ReloadPlayground(model, activityId, fragmentId, this@PlaygroundFragment::dispatchEvent)
            }
        }
    }

    private fun dispatchEvent() {
        val model = ViewModelProvider(requireActivity())[PlaygroundModel::class.java]
        model.handle(eventForClick())
    }

    private fun eventForClick(): PlaygroundEvent = PlaygroundEvent.Submit(EventMode.DRAFT)
}
