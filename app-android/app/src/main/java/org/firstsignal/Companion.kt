package org.firstsignal

/** FR-24..FR-29. Fixed, pre-written steps only: NO free-form medical advice (FR-26). */
object FirstAid {
    val steps = mapOf(
        "en" to listOf("Breathe slowly. Help is coming.", "If something is bleeding, press on it firmly.", "Stay still. Do not get up.",
            "Keep your helmet on.", "If your neck or back hurts, do not move.", "Do not drink water."),
        "hi" to listOf("धीरे-धीरे सांस लें। मदद आ रही है।", "खून बह रहा हो तो उसे मजबूती से दबाएं।", "स्थिर रहें। उठने की कोशिश न करें।",
            "हेलमेट पहने रखें।", "गर्दन या पीठ में दर्द हो तो हिलें नहीं।", "पानी न पिएं।"),
        // Odia: on-screen text and buttons only, no speech (R-05). Have a native speaker verify before use.
        "or" to listOf("ଧୀରେ ଧୀରେ ନିଶ୍ୱାସ ନିଅନ୍ତୁ। ସାହାଯ୍ୟ ଆସୁଛି।", "ରକ୍ତ ବାହାରୁଥିଲେ ଦୃଢ଼ ଭାବରେ ଦବାନ୍ତୁ।", "ସ୍ଥିର ରୁହନ୍ତୁ। ଉଠିବାକୁ ଚେଷ୍ଟା କରନ୍ତୁ ନାହିଁ।",
            "ହେଲମେଟ ପିନ୍ଧି ରହନ୍ତୁ।", "ବେକ ବା ପିଠି ବିନ୍ଧୁଥିଲେ ହଲନ୍ତୁ ନାହିଁ।", "ପାଣି ପିଅନ୍ତୁ ନାହିଁ।"),
    )
    val questions = mapOf(
        "en" to listOf("What is your name?", "Can you move your fingers?", "Are you bleeding?"),
        "hi" to listOf("आपका नाम क्या है?", "क्या आप उंगलियां हिला सकते हैं?", "क्या खून बह रहा है?"),
        "or" to listOf("ଆପଣଙ୍କ ନାମ କଣ?", "ଆପଣ ଆଙ୍ଗୁଠି ହଲାଇ ପାରୁଛନ୍ତି କି?", "ରକ୍ତ ବାହାରୁଛି କି?"),
    )
    val speaksAloud = setOf("en", "hi")  // Odia: screen only
}

/**
 * Companion state machine, pure Kotlin. Caller supplies time and speech; it decides WHAT to say next.
 * Reports unresponsive after 60 s without any reply (FR-28).
 */
class CompanionScript(private val lang: String, private val onUnresponsive: () -> Unit) {
    private var lastReplyMs = 0L; private var lastPromptMs = -1L; private var q = 0; private var s = 0
    private var reported = false; var stopped = false
    fun start(nowMs: Long) { lastReplyMs = nowMs }
    fun onReply(nowMs: Long) { lastReplyMs = nowMs; reported = false }
    fun stop() { stopped = true }  // FR-29 (ambulance arrival)

    /** Returns the next line to say/show, or null if nothing is due. */
    fun next(nowMs: Long): String? {
        if (stopped) return null
        if (!reported && nowMs - lastReplyMs >= Thresholds.UNRESPONSIVE_REPORT_MS) { reported = true; onUnresponsive() }
        if (lastPromptMs >= 0 && nowMs - lastPromptMs < Thresholds.QUESTION_MIN_MS) return null
        lastPromptMs = nowMs
        val steps = FirstAid.steps.getValue(lang); val qs = FirstAid.questions.getValue(lang)
        return if (q % 2 == 0) qs[(q++ / 2) % qs.size] else steps[s++ % steps.size].also { q++ }
    }
}
