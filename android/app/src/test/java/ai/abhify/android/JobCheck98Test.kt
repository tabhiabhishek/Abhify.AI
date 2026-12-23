package ai.abhify.android

import ai.abhify.android.learn.LearningCore
import ai.abhify.android.learn.SkillsCore
import ai.abhify.android.learn.StudyCore
import ai.abhify.android.ui.JobCheckView
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** 9.8 dev.4 Android: the job check on Career's saved job descriptions: My skills (and the resume only when chosen) against
 *  the job, each gap linked to the module that teaches it, and Learn / Practise / Plan into Study. */
class JobCheck98Test {
    private val tax = StudyCore.parseTaxonomy(File("src/main/assets/skills_taxonomy.json").readText())
    private val tracks = LearningCore.tracks(File("src/main/assets/study_tracks.json").readText())
    private val jd = "Senior GenAI Engineer. Required: Python, RAG, Large Language Models and Docker. Nice to have: Kubernetes and LangChain."

    @Test fun gapsFromMySkillsLinkToModules() {
        val rows = listOf(mapOf<String, Any?>("skill" to "Python", "score" to 85), mapOf<String, Any?>("skill" to "RAG", "score" to 50))
        val m = SkillsCore.jobMatch(jd, tax, rows, emptyList())
        val gaps = LearningCore.jobGaps(m, tracks, emptyList())
        assertTrue(gaps.none { it.skill == "Python" })                                              // strong in My skills
        val rag = gaps.first { it.skill == "RAG" }
        assertEquals("weak", rag.status); assertEquals("genai-rag", rag.link!!.module); assertNull(rag.courseId)
        assertEquals(gaps.map { it.required }, gaps.map { it.required }.sortedDescending())          // required first
        val withCourse = LearningCore.jobGaps(m, tracks, listOf(LearningCore.Course("c-1", "genai")))
        assertEquals("c-1", withCourse.first { it.skill == "RAG" }.courseId)
        val resume = StudyCore.findSkills("Five years with Docker.", tax)                             // the resume, only when chosen
        assertTrue(LearningCore.jobGaps(SkillsCore.jobMatch(jd, tax, rows, resume), tracks).none { it.skill == "Docker" })
    }

    @Test fun screenText() {
        assertEquals("You have 50% of the required skills (2 of 4).", JobCheckView.summary(mapOf("match" to 50,
            "required" to listOf(mapOf("status" to "have"), mapOf("status" to "have"), mapOf("status" to "weak"), mapOf("status" to "missing")))))
        assertEquals("No required skills were found in this job description.", JobCheckView.summary(mapOf("match" to null)))
        val link = LearningCore.Link("genai", "genai-rag", "Generative & Agentic AI Engineer", "RAG pipelines")
        assertEquals("required · developing (55) · RAG pipelines, Generative & Agentic AI Engineer (not started)",
            JobCheckView.gapLine(LearningCore.Gap("RAG", "weak", 55, true, link, null)))
        assertEquals("nice to have · not practised yet · no course module teaches this yet", JobCheckView.gapLine(LearningCore.Gap("X", "missing", null, false, null, null)))
        val career = File("src/main/java/ai/abhify/android/ui/CareerScreens.kt").readText()
        assertTrue(career.contains("SkillCheckCard(vm)") && career.contains("c.fromGap(\"practise\", g)") && career.contains("var useResume by rememberSaveable { mutableStateOf(false) }"))
        val study = File("src/main/java/ai/abhify/android/ui/StudyState.kt").readText()
        assertTrue(study.contains("fun fromJob(") && study.contains("service.courseMockStart(id, module, 4)"))
    }
}
