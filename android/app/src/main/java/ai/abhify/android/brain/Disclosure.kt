package ai.abhify.android.brain

/**
 * 7.3.2 (X2): what the user is told before data leaves the phone. Pure, so every wording rule is unit-tested.
 *
 * - Online AI: every provider that may receive the text is named, in the order they are tried (with "fallback providers" on, a
 *   failure continues to the next one, so naming only the first was incomplete).
 * - Backups: every external destination, what is sent and what happens. If the destination can't be identified, the operation
 *   is blocked instead of guessed.
 */
object Disclosure {

    /** One online destination as the user knows it, e.g. "Groq (llama-3.3-70b) with this phone's own key". */
    fun onlineProviders(destinations: List<String>): String = when (destinations.size) {
        0 -> "the online AI"
        1 -> destinations[0]
        else -> destinations[0] + "; if it fails, then " + destinations.drop(1).joinToString("; then ") +
            " (fallback providers are on, in Settings → AI providers)"
    }

    /** An external backup destination: a provider and the account it belongs to (null = unknown). */
    data class BackupDestination(val provider: String, val account: String?)

    sealed class BackupDecision {
        data class Ask(val title: String, val detail: String) : BackupDecision()
        data class Blocked(val reason: String) : BackupDecision()
        object Allowed : BackupDecision()
    }

    /**
     * Before an encrypted backup goes to external destinations. [granted]: the consent cell backup.cloud.online
     * (null = undecided). Unknown accounts block; a refusal blocks; undecided asks (naming every destination); granted proceeds.
     */
    fun backup(destinations: List<BackupDestination>, categories: List<String>, bytes: Long, encrypted: Boolean, granted: Boolean?, readable: Boolean = true): BackupDecision {
        if (!readable) return BackupDecision.Blocked("Your privacy settings couldn't be read, so nothing was uploaded. Open Settings → Privacy to reset them.")
        if (destinations.isEmpty()) return BackupDecision.Blocked("No backup destination is connected, so nothing was uploaded.")
        destinations.firstOrNull { it.account.isNullOrBlank() }?.let {
            return BackupDecision.Blocked("Abhify can't tell which ${it.provider} account would receive this backup, so nothing was uploaded. Connect the account again first.") }
        if (!encrypted) return BackupDecision.Blocked("A backup for an online service must be encrypted with your passphrase. Nothing was uploaded.")
        if (granted == false) return BackupDecision.Blocked("Backups to online services are off in Settings → Privacy (Encrypted backups to Google Drive). Nothing was uploaded.")
        if (granted == true) return BackupDecision.Allowed
        val where = destinations.joinToString("; ") { "${it.provider} (${it.account})" }
        return BackupDecision.Ask(
            if (destinations.size == 1) "Upload backups to ${destinations[0].provider}?" else "Upload backups to ${destinations.size} online services?",
            "Operation: upload a backup file you started to: $where. What is sent: one file of about ${"%,d".format(bytes)} bytes with " +
                categories.joinToString(", ") + ", encrypted on this phone with your passphrase (the service can't read it). " +
                "Your choice is remembered; turn it off any time in Settings → Privacy (Encrypted backups to Google Drive).")
    }
}
