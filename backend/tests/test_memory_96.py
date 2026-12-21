"""9.6 dev.1 (B1): an expired memory is kept (and shown in Memory) but never used by ANY answer path,
including the model's own search_memory tool, which used to return it."""


def test_search_memory_tool_never_returns_an_expired_memory(migrated):
    import agent
    import memory_service as mem
    keep = mem.add_memory("Goa trip packing list KEEP-96", category="fact")
    old = mem.add_memory("Goa trip hotel booking EXPIRED-96", category="fact")
    mem.set_meta(old["id"], expires_at=1)                                    # expired long ago
    out = agent.search_memory.invoke({"query": "Goa trip"})
    assert "KEEP-96" in out and "EXPIRED-96" not in out
    assert mem.get_memory(old["id"]) is not None                             # kept, never deleted automatically
    assert mem.get_memory(keep["id"]) is not None


def test_search_memory_recent_fallback_skips_expired_too(migrated):
    import agent
    import memory_service as mem
    old = mem.add_memory("Old phone number EXPIRED-FALLBACK-96", category="fact")
    mem.set_meta(old["id"], expires_at=1)
    out = agent.search_memory.invoke({"query": "zzz nothing matches this"})  # no match -> most recent memories
    assert "EXPIRED-FALLBACK-96" not in out


def test_usable_is_the_one_rule_for_answers(migrated):
    import memory_service as mem
    a = mem.add_memory("Usable memory USABLE-96")
    b = mem.add_memory("Expired memory GONE-96")
    mem.set_meta(b["id"], expires_at=1)
    ids = {m["id"] for m in mem.usable(mem.list_memories())}
    assert a["id"] in ids and b["id"] not in ids
    assert "GONE-96" not in mem.memory_context("memory")


# ---------------------------------------------------------------- B3: Hindi words stay whole in keyword matching
def test_word_splitter_keeps_devanagari_words_whole():
    import textwords
    assert textwords.words("मुझे पायथन समझना है, Python sikhna") == ["मुझे", "पायथन", "समझना", "है", "Python", "sikhna"]
    assert textwords.words("I use c++ and node.js", extra="+#.-") == ["use", "c++", "and", "node.js"]
    assert textwords.words("a b") == []                                       # min_len 2


def test_hindi_memory_is_found_by_a_hindi_question(migrated):
    import memory_service as mem
    for i in range(10):                                                       # > SMALL_MEMORY: only relevant ones are used
        mem.add_memory(f"Unrelated filler memory number {i}")
    mem.add_memory("मेरी बहन का नाम प्रिया है HINDI-96", category="fact")
    mem.add_memory("Mera favourite khana rajma chawal hai HINGLISH-96", category="preference")
    assert any("HINDI-96" in m["content"] for m in mem.search_memories("मेरी बहन का नाम क्या है?"))
    assert "HINDI-96" in mem.memory_context("मेरी बहन का नाम क्या है?")
    assert "HINGLISH-96" in mem.memory_context("mera favourite khana kya hai")
    assert "HINDI-96" not in mem.memory_context("what is the weather like")


def test_semantic_keyword_fallback_matches_hindi():
    import semantic_search as s
    items = {"a": {"text": "मुझे पायथन समझना है"}, "b": {"text": "Weekly grocery list"}}
    assert [i for i, _ in s._keyword(items, "पायथन कैसे समझना", 5)] == ["a"]
    assert s._keyword(items, "grocery", 5)[0][0] == "b"
