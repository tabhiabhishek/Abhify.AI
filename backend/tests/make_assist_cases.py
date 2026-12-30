"""10.3: writes backend/tests/data/assist_cases.json and vocab_cases.json from assist_core / vocab_core (the references);
frontend/assist-core.js, frontend/vocab-core.js and Android AssistCore.kt / VocabCore.kt must reproduce them exactly.
Hand-checked expectations are asserted first. Run: python backend/tests/make_assist_cases.py"""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import assist_core as ac  # noqa: E402
import vocab_core as vc  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
D = json.loads((HERE.parent / "destinations.json").read_text(encoding="utf-8"))["destinations"]
CTX = {"names": ["Jarvis"], "apps": [{"id": "youtube", "label": "YouTube", "words": ["youtube", "you tube"]},
                                     {"id": "spotify", "label": "Spotify", "words": ["spotify"]}], "media": True}
CTX_DESKTOP = {"names": [], "apps": [], "media": False}

# (text, ctx name, category, confidence floor/ceiling check, extra fields to check)
EXPECT = [
    # wake words and punctuation, typed or spoken alike
    ("Abhi, open my calendar.", "phone", "open_page", {"target": "calendar"}),
    ("Hey Abhi! open the Transcripts page", "phone", "open_page", {"target": "transcripts"}),
    ("Jarvis: show me news", "phone", "open_page", {"target": "news"}),
    ("abhify, go to settings", "desktop", "open_page", {"target": "settings"}),
    ("calendar kholo", "desktop", "open_page", {"target": "calendar"}),
    # search: personal, web, knowledge, ambiguous
    ("find my notes on Kubernetes", "desktop", "personal_search", {"query": "Kubernetes", "scope": "notes"}),
    ("Find documents about RAG", "desktop", "personal_search", {"query": "RAG", "scope": "documents"}),
    ("where did I note the wifi password?", "desktop", "personal_search", {"scope": "notes"}),
    ("search for my saved recipes", "desktop", "personal_search", {"scope": "all"}),
    ("look up the capital of France", "desktop", "knowledge", {}),
    ("find the latest news on OpenAI", "desktop", "web_search", {}),
    ("search the web for llama 3 benchmarks", "desktop", "web_search", {"query": "llama 3 benchmarks"}),
    ("google weather in Pune", "desktop", "web_search", {"query": "weather in Pune"}),
    ("search for vector databases", "desktop", "personal_search", {"confidence": 0.5}),
    # questions stay answers
    ("what is RAG?", "desktop", "knowledge", {}),
    ("what did I note about the wifi?", "desktop", "conversation", {"personal": True}),
    ("Abhi, which one is faster?", "desktop", "knowledge", {}),
    ("tell me a joke", "desktop", "conversation", {}),
    ("abhi time kya hai", "desktop", "conversation", {}),
    ("hello", "desktop", "conversation", {}),
    # notes, reminders
    ("take a note: buy milk", "phone", "create_note", {"body": "buy milk"}),
    ("note down", "phone", "create_note", {"confidence": 0.5}),
    ("Add a reminder to study tomorrow", "desktop", "create_task", {"title": "study", "when": "tomorrow"}),
    ("remind me to call the bank at 5 pm", "phone", "create_task", {"title": "call the bank", "when": "at 5 pm"}),
    ("add a task to renew the passport", "phone", "create_task", {"title": "renew the passport"}),
    ("doodh lena yaad dilana", "phone", "create_task", {"title": "doodh lena"}),
    # delete: never done by the assistant
    ("Abhi, delete my old note.", "desktop", "personal_data", {"op": "delete", "kind": "note", "target": "old"}),
    ("remove the task called dentist", "phone", "personal_data", {"kind": "task", "target": "dentist"}),
    ("clear all my chats", "desktop", "personal_data", {"kind": "chat", "every": True}),
    ("delete everything", "desktop", "personal_data", {"confidence": 0.4}),
    ("purana note hata do", "phone", "personal_data", {"kind": "note"}),
    # apps, media, system, unsupported
    ("Hey Abhi, open YouTube", "phone", "open_app", {"app": "youtube"}),
    ("open whatsapp app", "phone", "unsupported", {}),
    ("play some music", "phone", "media", {}),
    ("play some music", "desktop", "unsupported", {}),
    ("next song", "phone", "media", {}),
    ("turn off wifi", "phone", "system", {"supported": False}),
    ("call mom", "phone", "unsupported", {}),
    ("order a pizza", "desktop", "unsupported", {}),
    # the 10.0 proposals keep working
    ("start an AI task to summarise this week's news", "desktop", "ai_task", {}),
    ("create a project called Thesis", "desktop", "project", {}),
    ("make me a study plan on Kubernetes over 3 weeks", "desktop", "study_plan", {}),
]

ANSWER = ("Good options for this PC:\n1. **Llama 3.2 3B** — fast on CPU\n2. **Qwen 2.5 7B**: better reasoning\n3. Mistral 7B - balanced\n\n"
          "All three run offline.")
FOLLOW = [
    ("Which one is faster?", "Find a good local AI model", ANSWER, {"rewritten": "Which is faster: Llama 3.2 3B, Qwen 2.5 7B or Mistral 7B?"}),
    ("tell me more about the second one", "Find a good local AI model", ANSWER, {"pick": "Qwen 2.5 7B", "rewritten": "tell me more about Qwen 2.5 7B"}),
    ("doosra wala kaisa hai", "Find a good local AI model", ANSWER, {"pick": "Qwen 2.5 7B"}),
    ("and the last one?", "Find a good local AI model", ANSWER, {"pick": "Mistral 7B"}),
    ("what about option 5", "Find a good local AI model", ANSWER, {"ambiguous": True}),
    ("is it free?", "Find a good local AI model", ANSWER, {"rewritten": 'is it free? (about: "Find a good local AI model")'}),
    ("explain transformers", "Find a good local AI model", ANSWER, {"follow_up": False}),
    ("which one is faster?", None, None, {"ambiguous": True}),
    ("the second one", None, None, {"ambiguous": True}),
    ("is it raining?", None, None, {"follow_up": False}),
    ("which language is best for ML?", None, None, {"follow_up": False}),
    ("Which of them needs less RAM?", "Compare models", "Use **Phi-3 Mini** or **Gemma 2 2B** on 8 GB.", {"items": ["Phi-3 Mini", "Gemma 2 2B"]}),
]

VOCAB = [{"term": "PyTorch", "sounds_like": ["pie torch", "pi torch"], "lang": "en"},
         {"term": "Kubernetes", "sounds_like": "cooper netties, kuber nettis", "lang": "en"},
         {"term": "Ravi", "sounds_like": ["robbie"], "lang": "en"},
         {"term": "Rabi", "sounds_like": ["robbie"], "lang": "en"},
         {"term": "Abhify", "sounds_like": ["a bify"], "lang": "hinglish"},
         {"term": "बेंगलुरु", "sounds_like": ["बंगलौर"], "lang": "hi"},
         {"term": "LangGraph", "sounds_like": ["lang graph", "long graph"], "lang": "en"}]
VOCAB_TEXTS = ["I use pie torch and pytorch, also cooper netties.", "robbie said pie, torch", "मैं बंगलौर में हूँ", "open a bify now", "Pie torch!",
               "build it with long graph and Lang Graph", "nothing to change here", "", "PI TORCH is great"]
VALIDATE = [{"term": "X", "sounds_like": ["the"]}, {"term": "  ", "sounds_like": []}, {"term": "Neha", "sounds_like": ["neha", "nayha"], "lang": "zz"},
            {"term": "Gemma", "sounds_like": "jemma, gemma, Jemma"}, {"term": "Very long one", "sounds_like": ["a b c d e f g"]},
            {"term": "हाँ जी", "sounds_like": ["हाँ"]}]


def main() -> None:
    ctxs = {"phone": CTX, "desktop": CTX_DESKTOP}
    cases = []
    for text, cname, cat, extra in EXPECT:
        r = ac.understand(text, D, ctxs[cname])
        assert r["category"] == cat, (text, r)
        for k, v in extra.items():
            assert r.get(k) == v, (text, k, r)
        cases.append({"text": text, "ctx": cname, "result": r, "clarify_needed": ac.needs_clarify(r)})
    follows = []
    for q, pq, pa, extra in FOLLOW:
        r = ac.resolve_followup(q, pq, pa)
        for k, v in extra.items():
            assert r.get(k) == v, (q, k, r)
        follows.append({"q": q, "prev_question": pq, "prev_answer": pa, "result": r})
    (HERE / "data" / "assist_cases.json").write_text(json.dumps(
        {"about": "10.3 P5-P7 rules. Generated by tests/make_assist_cases.py from assist_core.py and destinations.json; JS and Kotlin must match.",
         "clarify_below": ac.CLARIFY_BELOW, "ctx": ctxs, "cases": cases, "followups": follows}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    corr = []
    for t in VOCAB_TEXTS:
        r = vc.correct(t, VOCAB)
        corr.append({"text": t, "result": r, "explain": vc.explain(r)})
    assert corr[0]["result"]["text"] == "I use PyTorch and PyTorch, also Kubernetes."
    assert corr[1]["result"]["text"] == "robbie said pie, torch" and corr[1]["result"]["skipped"][0]["options"] == ["Rabi", "Ravi"]
    assert corr[2]["result"]["text"] == "मैं बेंगलुरु में हूँ"
    val = []
    for e in VALIDATE:
        c, err = vc.validate(e)
        val.append({"entry": e, "clean": c, "error": err})
    assert val[0]["error"] and val[1]["error"] and val[2]["clean"]["lang"] == "en" and val[2]["clean"]["sounds_like"] == ["nayha"]
    assert val[3]["clean"]["sounds_like"] == ["jemma"] and val[4]["error"] and val[5]["error"]
    (HERE / "data" / "vocab_cases.json").write_text(json.dumps(
        {"about": "10.3 P1 Personal Vocabulary rules. Generated by tests/make_assist_cases.py from vocab_core.py; JS and Kotlin must match.",
         "entries": VOCAB, "clean": vc.clean_list(VOCAB), "hint_terms": vc.hint_terms(VOCAB), "corrections": corr, "validate": val},
        ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {len(cases)} assist cases, {len(follows)} follow-ups, {len(corr)} corrections, {len(val)} validations")


if __name__ == "__main__":
    main()
