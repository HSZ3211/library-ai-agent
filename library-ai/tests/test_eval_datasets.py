"""留出集数据完整性测试：规模、ID、与开发集无重复问句、标注章节/关键词有效。"""

from __future__ import annotations

import json
import re
from pathlib import Path

from app.rag.retriever import load_chunks

ROOT = Path(__file__).resolve().parents[1]
EVAL = ROOT / "eval"
HELDOUT = EVAL / "heldout"

FILES = {
    "qa_set": ("qa_set.jsonl", "question"),
    "intent_set": ("intent_set.jsonl", "text"),
    "booking_tasks": ("booking_tasks.jsonl", "text"),
    "error_cases": ("error_cases.jsonl", "text"),
}


def _load(path: Path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _norm(text: str) -> str:
    return re.sub(r"\s+", "", str(text or "")).lower()


def test_heldout_set_size_and_no_overlap_with_dev():
    total = 0
    for filename, field in FILES.values():
        held = _load(HELDOUT / filename)
        dev = _load(EVAL / filename)
        total += len(held)
        assert held, filename
        assert len({item["id"] for item in held}) == len(held)
        dev_texts = {_norm(item[field]) for item in dev}
        overlap = dev_texts & {_norm(item[field]) for item in held}
        assert not overlap, f"{filename} 与开发集重复: {overlap}"
    assert 150 <= total <= 200
    assert total == 180


def test_heldout_ids_are_unique_across_files():
    ids = [item["id"] for filename, _ in FILES.values() for item in _load(HELDOUT / filename)]
    assert len(ids) == len(set(ids))


def test_heldout_qa_ground_truth_is_valid():
    chunks = load_chunks()
    sections = {(c.source, c.section.split(" > ")[-1]) for c in chunks}
    kb = _norm("\n".join(c.text + " " + c.section for c in chunks))
    for item in _load(HELDOUT / "qa_set.jsonl"):
        assert item["expected"], item["id"]
        for expected in item["expected"]:
            assert (expected["source"], expected["section"]) in sections, (item["id"], expected)
        assert item["keywords"], item["id"]
        for keyword in item["keywords"]:
            assert _norm(keyword) in kb, (item["id"], keyword)


def test_heldout_intent_labels_are_known():
    known = {
        "RULE_QA", "BOOK_SEARCH", "BORROW_STATUS", "CREDIT_QUERY", "SEAT_BOOKING",
        "SEAT_QUERY", "RESERVATION_STATUS", "CANCEL_RESERVATION", "GREETING", "OTHER",
    }
    for item in _load(HELDOUT / "intent_set.jsonl"):
        assert item["intent"] in known, item["id"]
