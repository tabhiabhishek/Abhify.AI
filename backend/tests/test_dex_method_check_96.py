"""9.6: packaging/release/dex_method_check.py reads method sizes from dexdump headers (no SDK needed for this test)."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load():
    spec = importlib.util.spec_from_file_location("dex_method_check", ROOT / "packaging" / "release" / "dex_method_check.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


DUMP = """Class #0            -
  Class descriptor  : 'Lai/abhify/android/ui/AppViewModel$answer$1;'
  Virtual methods   -
    #0              : (in Lai/abhify/android/ui/AppViewModel$answer$1;)
      name          : 'invokeSuspend'
      type          : '(Ljava/lang/Object;)Ljava/lang/Object;'
      code          -
      registers     : 394
      ins           : 2
      insns size    : 76318 16-bit code units
    #1              : (in Lai/abhify/android/ui/AppViewModel$answer$1;)
      name          : 'create'
      code          -
      registers     : 4
      insns size    : 12 16-bit code units
Class #1            -
  Class descriptor  : 'Lai/abhify/android/chat/DbSafety;'
    #0              : (in Lai/abhify/android/chat/DbSafety;)
      name          : 'stamp'
      registers     : 6
      insns size    : 40 16-bit code units
"""


def test_parses_class_method_registers_and_size():
    m = _load().methods(DUMP)
    assert m[0] == {"class": "Lai/abhify/android/ui/AppViewModel$answer$1;", "method": "invokeSuspend", "registers": 394, "units": 76318}
    assert [(x["method"], x["units"]) for x in m] == [("invokeSuspend", 76318), ("create", 12), ("stamp", 40)]
    assert m[2]["class"] == "Lai/abhify/android/chat/DbSafety;"


def test_run_checks_runs_it_on_the_debug_apk():
    s = (ROOT / "packaging" / "release" / "run_checks.sh").read_text(encoding="utf-8")
    assert 'dex_method_check.py" "$OUT/app-debug.apk"' in s
