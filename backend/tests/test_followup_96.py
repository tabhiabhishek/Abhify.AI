"""9.6 dev.1: Hindi / Hinglish follow-ups are recognised (retrieval then also searches the active topic)."""
import companion_ai as c

H = [{"role": "user", "content": "Python mein list comprehension kya hai?"}, {"role": "assistant", "content": "..."}]


def test_hinglish_and_hindi_follow_ups():
    for q in ["aur?", "kyon?", "kaise?", "iska example do", "matlab?", "और?", "क्यों?", "इसका उदाहरण दो", "phir kya karein"]:
        assert c.is_follow_up(q, H), q
    assert "list comprehension" in c.retrieval_query("iska example do", H)


def test_new_questions_are_not_follow_ups():
    for q in ["How do I use pandas for CSV files?", "Mujhe JavaScript seekhni hai, kahan se shuru karun aur kya padhun pehle?",
              "पायथन क्या है और यह किस काम आता है, विस्तार से समझाओ अभी"]:
        assert not c.is_follow_up(q, H), q
    assert not c.is_follow_up("aur?", [])                                    # nothing asked yet
