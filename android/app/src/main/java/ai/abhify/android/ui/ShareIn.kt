package ai.abhify.android.ui

/** 9.9 "Share to Abhify": the rules for what another app shares with Abhify (pure, tested). */
object ShareIn {
    /** While the first-run setup is open a share isn't taken (it would skip setup). */
    val ONBOARDING = setOf(AppViewModel.Route.WELCOME, AppViewModel.Route.PROFILE, AppViewModel.Route.LOGIN, AppViewModel.Route.REGISTER,
        AppViewModel.Route.FORGOT, AppViewModel.Route.LINK, AppViewModel.Route.SETUP)
    const val NOT_READY = "Finish setting up Abhify first, then share again."
    const val MAX_TEXT = 8000

    /** Shared text for the chat box: trimmed, at most [MAX_TEXT] characters; null when there is none. */
    fun text(t: String?): String? = t?.trim()?.take(MAX_TEXT)?.takeIf { it.isNotEmpty() }
}
