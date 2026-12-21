"""9.1 Adaptive AI: task categories (shared with Android TaskRouter) and the strength-aware pick on Windows."""
import json
from pathlib import Path

import adaptive_core as ac

DATA = json.loads((Path(__file__).parent / "data" / "task_cases.json").read_text(encoding="utf-8"))
SPEED = {"qwen2.5:7b": {"answers": 9, "tps": 22.0}, "llama3.2:3b": {"answers": 5, "tps": 30.0},
         "qwen2.5-coder:7b": {"answers": 4, "tps": 18.0}, "phi4-mini": {"answers": 3, "tps": 12.0}}
MODELS = [{"name": n, "params_b": 7.0} for n in SPEED]


def test_task_cases_match_the_reference():
    for c in DATA["tasks"]:
        assert ac.task_category(c["text"], c["focus"], c["attachment"]) == c["want"], c["text"]
    for name, traits in DATA["traits"].items():
        assert ac.model_traits(name) == traits


def test_everyday_questions_are_not_misread():
    assert ac.task_category("How are you today?") == "GENERAL"
    assert ac.task_category("भारत की राजधानी क्या है?") == "MULTILINGUAL"
    assert ac.task_category("mujhe batao kal ka mausam kaisa hai") == "MULTILINGUAL"
    assert ac.task_category("Translate 'thank you' into Hindi") == "TRANSLATION"


def test_hindi_goes_to_a_measured_multilingual_model_when_the_default_lacks_it():
    r = ac.adaptive_pick("mujhe batao yeh kaise kaam karta hai", None, "llama3.2:3b", MODELS, SPEED)
    assert r["model"] == "qwen2.5:7b" and r["task"] == "MULTILINGUAL" and "according to its publisher" in r["reason"]


def test_coding_prefers_the_coder_and_reasoning_a_reasoning_model():
    assert ac.adaptive_pick("fix this python bug", None, "llama3.2:3b", MODELS, SPEED)["model"] in {"qwen2.5-coder:7b"}
    assert ac.adaptive_pick("solve this equation step by step", None, "llama3.2:3b", MODELS, SPEED)["model"] == "phi4-mini"


def test_no_switch_when_the_default_already_has_the_strength_or_nothing_is_measured():
    assert ac.task_pick("aap kaise ho", None, "qwen2.5:7b", MODELS, SPEED) is None
    assert ac.task_pick("aap kaise ho", None, "llama3.2:3b", MODELS, {}) is None                 # speeds are never guessed
    slow = {**SPEED, "qwen2.5:7b": {"answers": 9, "tps": 2.0}, "qwen2.5-coder:7b": {"answers": 9, "tps": 1.0}}
    assert ac.task_pick("aap kaise ho", None, "llama3.2:3b", MODELS, slow) is None              # too slow here


def test_general_and_image_questions_keep_the_8_8_rules():
    assert ac.task_pick("hi", None, "llama3.2:3b", MODELS, SPEED) is None
    assert ac.task_pick("what is in this photo", None, "llama3.2:3b", MODELS, SPEED) is None  # no vision model installed
