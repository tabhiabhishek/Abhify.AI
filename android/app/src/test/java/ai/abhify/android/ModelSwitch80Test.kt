package ai.abhify.android

import ai.abhify.android.ai.AiMode
import ai.abhify.android.ai.ModelChoices
import ai.abhify.android.ai.OnlineTarget
import ai.abhify.android.ai.Route
import ai.abhify.android.ai.RouteInputs
import ai.abhify.android.ai.RoutePolicy
import ai.abhify.android.providers.Provider
import org.junit.Assert.assertEquals
import org.junit.Test
import java.io.File

/** 8.0 reliability (Android model switching): Auto honours the provider the user selected (the picker promises "your selected
 *  online provider when available"), the Auto chip names who answers first, and Device/Online routing is unchanged. */
class ModelSwitch80Test {
    private fun inputs(mode: AiMode, target: OnlineTarget?, usable: List<Provider> = listOf(Provider.GEMINI, Provider.GROQ), fallback: Boolean = false) =
        RouteInputs(mode, online = true, onlineAllowed = true, signedIn = false, modelInstalled = true, usableProviders = usable, onlineTarget = target,
            fallbackToDevice = true, fallbackProviders = fallback)

    @Test fun autoTriesTheSelectedProviderFirst() {
        assertEquals(Route.Personal(Provider.GROQ), RoutePolicy.plan(inputs(AiMode.AUTO, OnlineTarget.Personal(Provider.GROQ))).first())
        assertEquals(listOf(Route.Personal(Provider.GROQ), Route.Personal(Provider.GEMINI), Route.Device),
            RoutePolicy.plan(inputs(AiMode.AUTO, OnlineTarget.Personal(Provider.GROQ), fallback = true)))
        // no selection, or the selected provider isn't ready: the priority order as before
        assertEquals(Route.Personal(Provider.GEMINI), RoutePolicy.plan(inputs(AiMode.AUTO, null)).first())
        assertEquals(Route.Personal(Provider.GEMINI), RoutePolicy.plan(inputs(AiMode.AUTO, OnlineTarget.Personal(Provider.GROQ), usable = listOf(Provider.GEMINI))).first())
    }

    @Test fun deviceAndOnlineRoutingAreUnchanged() {
        assertEquals(listOf(Route.Device), RoutePolicy.plan(inputs(AiMode.DEVICE, OnlineTarget.Personal(Provider.GROQ))))
        assertEquals(listOf(Route.Personal(Provider.GROQ)), RoutePolicy.plan(inputs(AiMode.ONLINE, OnlineTarget.Personal(Provider.GROQ))))
    }

    @Test fun autoChipNamesWhoAnswersFirst() {
        val cat = ai.abhify.android.model.ModelCatalog.parse(File("src/main/assets/model_catalog.json").readText())
        val dev = cat.models.first().id
        fun inp(providers: List<ModelChoices.ProviderInfo>, target: String?, allowed: Boolean = true) =
            ModelChoices.Inputs(AiMode.AUTO, cat.models, setOf(dev), dev, allowed, providers, target, false)
        val p = listOf(ModelChoices.ProviderInfo(Provider.GEMINI, "gemini-2.0-flash", true, null), ModelChoices.ProviderInfo(Provider.GROQ, "llama", true, null))
        assertEquals("Auto · Groq", ModelChoices.chipLabel(inp(p, "groq")))
        assertEquals("Auto · Google Gemini", ModelChoices.chipLabel(inp(p, null)))
        assertEquals("Auto · ${cat.models.first().name}", ModelChoices.chipLabel(inp(p, "groq", allowed = false)))   // online AI off: this phone
    }

    /** 8.0 Home recommendation: only a verified, comfortable, larger, not-installed catalog model; never on a phone without room. */
    @Test fun upgradeRecommendationIsDeviceSpecificAndConservative() {
        val cat = ai.abhify.android.model.ModelCatalog.parse(File("src/main/assets/model_catalog.json").readText())
        val small = cat.models.minByOrNull { it.minTotalRamMb }!!; val big = cat.models.filter { it.phoneValidated }.maxByOrNull { it.minTotalRamMb }!!   // 9.0: measured models only
        fun dev(total: Int, avail: Int, free: Long = 50_000, thermal: Int = 0) = ai.abhify.android.model.DeviceInfo(34, "14", "x", "y", "soc", listOf("arm64-v8a"),
            total, avail, false, false, free, 8, setOf("asimd", "asimddp"), null, thermal)
        val S = ai.abhify.android.model.ModelSelector
        assertEquals(big.id, S.upgrade(cat, dev(12_000, 9_000), setOf(small.id), small.id)?.id)           // roomy phone, small model active
        assertEquals(null, S.upgrade(cat, dev(12_000, 9_000), setOf(small.id, big.id), small.id))          // already installed
        assertEquals(null, S.upgrade(cat, dev(12_000, 9_000), setOf(big.id), big.id))                      // already the best
        assertEquals(null, S.upgrade(cat, dev(4_000, 2_000), setOf(small.id), small.id))                   // not enough RAM
        assertEquals(null, S.upgrade(cat, dev(12_000, 9_000, free = 100), setOf(small.id), small.id))      // no storage
        assertEquals(null, S.upgrade(cat, dev(12_000, 9_000, thermal = 4), setOf(small.id), small.id))     // overheating
        assertEquals(null, S.upgrade(cat, dev(12_000, 9_000), setOf(small.id), "unknown-model"))           // not in the catalog
    }

    @Test fun providerModelChangeRefreshesTheChip() {
        val vm = File("src/main/java/ai/abhify/android/ui/AppViewModel.kt").readText()
        assertEquals(true, vm.contains("fun setProviderModel(p: Provider, model: String) { g.providerStore.setModel(p, model); loadProviders(); modelRev.intValue++ }"))
    }
}
