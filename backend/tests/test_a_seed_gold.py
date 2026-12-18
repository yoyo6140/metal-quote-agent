"""展示資料 gold test(檔名以 a 開頭,讓它在其他會新增單據的測試之前執行)。"""
import json

from gold.seed_stats import GOLD, collect, diff


def test_seed_matches_gold():
    problems = diff(json.loads(GOLD.read_text(encoding="utf-8")), collect())
    assert not problems, "\n".join(problems)
