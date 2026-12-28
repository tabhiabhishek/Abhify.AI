"""Synthetic cases for the AI Privacy Firewall, shared by Windows (privacy_firewall.py, the reference), Web
(frontend/privacy-core.js) and Android (privacy/PrivacyFirewall.kt). Fabricated data only: no real person, key or address.
Run: python tests/make_firewall_cases.py  (writes tests/data/firewall_cases.json; each case states the verdict the owner's
brief requires, and the reference must agree)."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent))
import privacy_firewall as pf  # noqa: E402

U = lambda t: {"source": "user_message", "text": t}            # noqa: E731
P, N, X = pf.PUBLIC, pf.UNCERTAIN, pf.PRIVATE
TERMS = ["Riya Testwala", "ZephyrLedger", "TESTPC-7731"]

# (name, items, terms, allowed, classification): the owner's 22 required checks are tagged R1..R22 where they apply here
CASES = [
    ("R1_public_generic", [U("Explain how gradient descent works in machine learning.")], [], True, P),
    ("public_code", [U("Write a Python function that reverses a linked list.")], [], True, P),
    ("public_news", [U("What are the latest AI news today?")], [], True, P),
    ("public_weather_city", [U("What's the weather in Pune tomorrow?")], [], True, P),
    ("public_today_word_not_proof", [U("Explain what 'today' means in SQL date functions.")], [], True, P),
    ("public_first_person_learning", [U("I want to learn PyTorch. Where should I start?")], [], True, P),
    ("public_year", [U("Which GPUs were released in 2026?")], [], True, P),
    ("R2_email", [U("Send the summary to riya.test@example.com please")], [], False, X),
    ("R3_phone_in", [U("Call me on +91 98765 43210 after the meeting")], [], False, X),
    ("R3_phone_plain10", [U("my number 9876543210")], [], False, X),
    ("R4_address_flat", [U("Deliver it to Flat 12B, Lotus Residency, Pune")], [], False, X),
    ("R4_address_street", [U("I live at 221 Baker Street near the station")], [], False, X),
    ("R4_pincode", [U("Is pin code 411001 in my delivery zone?")], [], False, X),
    ("R5_api_key", [U("Why does my key sk-or-v1-FAKE0001 fail?")], [], False, X),
    ("R5_groq_key", [U("gsk_ABCDEFGH12345678 is not working")], [], False, X),
    ("R5_password", [U("My wifi password is Tiger@1234, is it strong?")], [], False, X),
    ("R5_jwt", [U("Decode eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.sig")], [], False, X),
    ("card_number", [U("Is 4111 1111 1111 1111 a valid card?")], [], False, X),
    ("id_aadhaar_shape", [U("Check 1234 5678 9012 for me")], [], False, X),
    ("id_pan", [U("Is ABCDE1234F a valid PAN?")], [], False, X),
    ("account_number", [U("Transfer to account number 001122334455")], [], False, X),
    ("local_path", [U("Open C:\\Users\\riya\\Documents\\salary.xlsx")], [], False, X),
    ("health_personal", [U("I have diabetes, what should I eat?")], [], False, X),
    ("finance_personal", [U("My salary is low, how do I ask for a raise?")], [], False, X),
    ("health_public", [U("What are the symptoms of diabetes in general?")], [], True, P),
    ("personal_term_name", [U("What does Riya Testwala usually order?")], TERMS, False, X),
    ("personal_term_project", [U("Summarise the ZephyrLedger roadmap")], TERMS, False, X),
    ("personal_term_machine", [U("Why is TESTPC-7731 slow?")], TERMS, False, X),
    ("R6_history", [U("And one more example?"), {"source": "history", "text": "Earlier we talked about recursion."}], [], False, X),
    ("R7_memory", [U("What is recursion?"), {"source": "memory", "text": "The user likes chess."}], [], False, X),
    ("R8_document", [U("Summarise this"), {"source": "document", "text": "Quarterly plan draft."}], [], False, X),
    ("R8_attachment", [U("What is in the file?"), {"source": "attachment", "text": "Invoice 42"}], [], False, X),
    ("knowledge", [U("Explain this"), {"source": "knowledge", "text": "Notes about neural nets."}], [], False, X),
    ("profile", [U("Hello"), {"source": "profile", "text": "Name: Riya"}], [], False, X),
    ("tool_args", [U("Search it"), {"source": "tool", "text": "{\"q\": \"x\"}"}], [], False, X),
    ("R9_mixed_public_private", [U("Explain recursion."), {"source": "memory", "text": "Lives in Pune"}, {"source": "public_live", "text": "Recursion is a function calling itself."}], [], False, X),
    ("R10_uncertain_boss", [U("What should I tell my boss tomorrow?")], [], False, N),
    ("R10_uncertain_prior", [U("What did I tell you about the trip?")], [], False, N),
    ("uncertain_my_project", [U("How is my project going?")], [], False, N),
    ("uncertain_remind", [U("Remind me to submit the form")], [], False, N),
    ("unknown_source", [U("Hi"), {"source": "plugin_payload", "text": "x"}], [], False, N),
    ("empty_payload", [], [], False, N),
    ("public_live_ok", [{"source": "system_generic", "text": "You are Abhi, a helpful assistant."}, {"source": "public_live", "text": "[W1] Contact press@company.example for details."}, U("What did the company announce?")], [], True, P),
    ("public_live_with_secret", [{"source": "public_live", "text": "token sk-FAKE_TEST_ONLY_0001"}, U("What is this?")], [], False, X),
    ("approved_setting_place", [U("What's the weather?"), {"source": "approved_setting", "text": "Pune", "approved": True}], [], True, P),
    ("unapproved_setting", [U("What's the weather?"), {"source": "approved_setting", "text": "Pune"}], [], False, N),
    ("system_personal", [U("Hi"), {"source": "system_personal", "text": "The user's name is Riya."}], [], False, X),
    ("media_transcript", [U("Summarise this"), {"source": "transcript", "text": "[00:01:05] Riya: the budget is final."}], [], False, X),
    ("media_image_text", [U("What does it say?"), {"source": "image", "text": "Invoice 42, total 1,200"}], [], False, X),
    ("media_audio", [U("What did I say?"), {"source": "audio", "text": "Call the bank tomorrow."}], [], False, X),
    ("system_generic_with_name", [{"source": "system_generic", "text": "You are Abhi. The user is Riya Testwala."}, U("Hi")], TERMS, False, X),
]


def run(case):
    name, items, terms, _, _ = case
    d = pf.decide([pf.ContextItem(i["source"], i["text"], approved_external=i.get("approved", False)) for i in items], terms)
    return d.allowed, d.classification


def main():
    out, bad = [], []
    for c in CASES:
        allowed, cls = run(c)
        if (allowed, cls) != (c[3], c[4]):
            bad.append(f"{c[0]}: got {(allowed, cls)}")
        out.append({"name": c[0], "items": c[1], "terms": c[2], "allowed": c[3], "classification": c[4]})
    assert not bad, "reference disagrees with the brief: " + "; ".join(bad)
    (HERE / "data" / "firewall_cases.json").write_text(json.dumps({"rule": "privacy firewall 9.0", "cases": out}, ensure_ascii=False, indent=1) + "\n",
                                                       encoding="utf-8", newline="\n")
    body = json.dumps({"rule": "privacy firewall 9.0", "cases": out}, ensure_ascii=False, indent=1) + "\n"
    root = HERE.parent.parent
    (root / "backend" / "privacy_cases.json").write_text(body, encoding="utf-8", newline="\n")             # Windows self-test (shipped)
    (root / "frontend" / "privacy-cases.json").write_text(body, encoding="utf-8", newline="\n")             # Web self-test
    (root / "android" / "app" / "src" / "main" / "assets" / "privacy_cases.json").write_text(body, encoding="utf-8", newline="\n")   # Android
    print(f"{len(out)} cases written")


if __name__ == "__main__":
    main()
