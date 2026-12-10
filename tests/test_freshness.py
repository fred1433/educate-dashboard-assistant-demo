"""Synthetic freshness test (labelled as such: the edit is invented, the source has one edition only).

A recorded plan is run on the database, then on an in-memory copy where one count was changed. The answer must
follow the data at once: no cache, no retraining, the model is not called. Run: python3 tests/test_freshness.py
"""
import sqlite3, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import semantic  # noqa: E402

plan = {"intent": "vs_national", "metric": {"measure": "share", "division": "1-4"},
        "vs_national": {"direction": "below", "within": "Northern", "output": "list"}}
before = semantic.execute(plan)
mem = sqlite3.connect(":memory:")
semantic.connect().backup(mem)
# synthetic edit: 60 ARUA candidates moved from Division U to Division 4
mem.execute("UPDATE district_results SET div4_total = div4_total + 60, divu_total = divu_total - 60 WHERE district = 'ARUA'")
after = semantic.execute(plan, mem)
print("before:", len(before["names"]), "districts; after the synthetic edit:", len(after["names"]))
assert "ARUA" in before["names"] and "ARUA" not in after["names"], "the answer did not follow the edited data"
print("ok   the same plan follows the edited data, with no model call")
