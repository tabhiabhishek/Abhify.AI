package ai.abhify.android

import ai.abhify.android.voice.VoiceErrors
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * 7.3.1 privacy hardening (Android): regression tests for the audit findings (docs/ABHIFY_AI_PRIVACY_ACCESS_MATRIX.md).
 * PRIV-A1 speech: the on-device recogniser never silently falls back to Android's standard (possibly online) recogniser.
 * PRIV-A2 Career "Suggest learning projects" asks before resume-derived skills go online.
 * PRIV-A3 the project-chat online consent names everything that is sent (incl. the project's instructions).
 */
class PrivacyHardening731Test {
    private fun src(rel: String) = File("src/main/java/ai/abhify/android/$rel").readText()

    @Test fun onDeviceFailureNeverSilentlyUsesTheStandardRecognizer() {
        // 7.3.2: the 7.3.1 opt-in became the consent cell voice.recognition.online (null = ask, false = refuse, true = use)
        for (e in VoiceErrors.ON_DEVICE_FALLBACK) {
            assertEquals(VoiceErrors.Start.REFUSE, VoiceErrors.failureDecision(e, grant = false, readable = true))
            assertEquals(VoiceErrors.Start.ASK, VoiceErrors.failureDecision(e, grant = null, readable = true))
            assertEquals(VoiceErrors.Start.STANDARD, VoiceErrors.failureDecision(e, grant = true, readable = true))
        }
        assertEquals(VoiceErrors.Start.ASK, VoiceErrors.failureDecision(null, null, true))                 // the recogniser couldn't be created
        assertEquals(null, VoiceErrors.failureDecision(VoiceErrors.NO_MATCH, false, true))                // ordinary "didn't hear": no switch
        assertTrue(VoiceErrors.ON_DEVICE_FAILED.contains("nothing was sent anywhere"))
    }

    @Test fun voiceWiringIsOptInAndHonest() {
        val v = src("voice/Voice.kt")
        assertTrue(v.contains("var onlineGrant: () -> Pair<Boolean, Boolean?> = { false to null }"))      // default: unreadable = stop
        assertFalse(v.contains("if (onDevice && error in VoiceErrors.ON_DEVICE_FALLBACK) { retryStandard(); return }"))   // the old silent switch
        assertTrue(v.contains("On-device recognition failed on this phone. Recognition now: \$activeMethod."))
        val vm = src("ui/AppViewModel.kt")
        assertTrue(vm.contains("gr?.get(\"voice.recognition.online\")"))
        assertTrue(src("ui/VoiceScreens.kt").contains("SwitchRow(\"Online speech recognition\""))
    }

    @Test fun careerSuggestionsAskBeforeResumeDataGoesOnline() {
        val c = src("ui/CareerState.kt")
        assertTrue(c.contains("vm.aiTask(\"suggest learning projects\", Studio.SYSTEM, prompt, \"the skills found in your resume and the job title\")"))
        assertFalse(c.contains("vm.aiTask(\"suggest learning projects\", Studio.SYSTEM, prompt, null)"))
    }

    @Test fun projectChatConsentNamesTheInstructions() {
        assertTrue(src("ui/AppViewModel.kt").contains("the project's name and instructions and the relevant notes, open tasks and linked documents"))
    }

    @Test fun onlineRoutesComeBeforeThePhoneSoAPhoneFailureCanNotSilentlyGoOnline() {
        // audit invariant behind aiTask's consent check (it asks when the FIRST planned route is online)
        val h = src("ai/HybridAi.kt")
        val auto = h.substringAfter("private fun auto(i: RouteInputs): List<Route> = buildList {").substringBefore("if (isEmpty()) add(Route.Unavailable")   // 9.0: extracted function
        assertTrue(auto.indexOf("add(Route.Personal(it))") < auto.indexOf("add(Route.Device)"))
        assertTrue(auto.indexOf("add(Route.Server)") < auto.indexOf("add(Route.Device)"))
    }

    @Test fun studyNeverUsesAnOnlineModel() {
        val s = src("ui/StudyState.kt")
        assertTrue(s.contains("private val deviceAi = StudyAi") && s.contains("g.engine.generate("))
        assertFalse(s.contains("g.hybrid."))
        assertFalse(src("learn/StudyAndroid.kt").contains("g.hybrid."))
    }
}
