# SPDX-License-Identifier: MIT
# Copyright (c) 2026 silesfly (card-cultivation-korean-patch 이어받기판)
"""게임 업데이트 뒤 새로 생기거나 원문이 바뀐 항목만 번역 청크로 만든다.

python update_chunks.py <이전 textmapper.json> <단계 이름>
  예: git show HEAD:source/textmapper.json > /tmp/old.json   (extract.py 로 새 원문을 뽑기 전, 커밋된 원문)
      python update_chunks.py /tmp/old.json p5

- <이전 textmapper.json> 은 지금까지의 번역(translation/raw/)이 기준으로 삼은 원문, 즉 직전 업데이트 때
  커밋한 source/textmapper.json 이어야 한다. 업데이트 한 번에 단계 하나만 쓰고, 번역을 마치면 새 원문과
  함께 커밋한다. (같은 이전 원문으로 다시 돌리면 이번 단계에서 번역한 항목이 또 뽑힌다.)
- <단계 이름> 은 translation/raw/ 의 모든 파일보다 이름순으로 뒤에 와야 한다 (merge.py 가 이름순으로
  적용해 나중 파일이 앞 파일을 덮어쓰므로). 예: p1~p4 다음은 p5. p10 은 p1 앞에 정렬되므로 쓸 수 없다.
- 대상: (1) 번역이 없는 원문, (2) 이전 원문과 중국어 원문이 달라진 항목,
  (3) 대표 키의 원문이 바뀌어 번역을 잃게 되는 원문
- 같은 중국어 원문은 한 번만 넣는다 (merge.py 가 같은 원문의 모든 키로 펼친다)
- 원문이 바뀐 항목에는 이전 원문(old_zh)과 이전 번역(old_ko)을 함께 넣어 표현을 이어 가게 한다
- 결과: work/<단계>/NN.json  {"glossary": {중: 한}, "rows": [{id, zh, en[, old_zh, old_ko]}]}
  번역 결과는 translation/raw/<단계>_NN.json ({키: 한국어}) 으로 저장하고 merge.py 를 돌린다.
"""
import json
import sys
from collections import defaultdict

from chunks import SHORT
from common import ROOT, SOURCE_DIR, TRANS_DIR

CHUNK_CHARS = 5000  # 청크당 중국어 글자 수
WORK = ROOT / "work"


def check_phase(phase):
    names = sorted(p.name for p in (TRANS_DIR / "raw").glob("*.json"))
    used = [n for n in names if n.startswith(f"{phase}_")]
    if used:  # 기존 단계 접두어를 다시 쓰면 그 번역 파일을 덮어쓰게 된다
        sys.exit(f"'{phase}' 단계는 이미 translation/raw/ 에 있습니다 ({', '.join(used[:3])} ...). 새 접두어를 쓰세요.")
    if names and f"{phase}_00.json" < names[-1]:
        sys.exit(f"'{phase}_00.json' 은 이름순으로 '{names[-1]}' 보다 앞이라 merge.py 에서 이전 번역에 덮어써집니다. "
                 f"더 뒤에 정렬되는 이름을 쓰세요.")


def main(old_path, phase):
    check_phase(phase)
    old = {r["key"]: r for r in json.loads(open(old_path, encoding="utf-8").read())}
    rows = json.loads((SOURCE_DIR / "textmapper.json").read_text(encoding="utf-8"))
    ko = json.loads((TRANS_DIR / "ko.json").read_text(encoding="utf-8"))
    new_zh = {r["key"]: r["zh"] for r in rows}
    keys_of = defaultdict(list)
    for r in rows:
        keys_of[r["zh"]].append(r["key"])

    def unchanged(k):
        return k in new_zh and k in old and old[k]["zh"] == new_zh[k]

    # merge.py 는 raw 의 대표 키 → 그 키의 '현재' 원문으로 번역을 펼친다. 그래서 대표 키의 원문이 바뀌면
    # 같은 옛 원문을 쓰던 다른 키들은 번역을 잃는다 (예: 震霄 의 대표 키 CardBell003_1 이 雷殛巨钟 으로 바뀜).
    # 원문이 그대로인 대표 키가 있고, 실제로 ko.json 에 반영된(태그 오류로 빠지지 않은) 원문만 '번역됨' 으로 본다.
    raw = {}
    for p in sorted((TRANS_DIR / "raw").glob("*.json")):
        raw[p.name] = json.loads(p.read_text(encoding="utf-8"))
    covered = {new_zh[k] for d in raw.values() for k in d
               if unchanged(k) and any(x in ko for x in keys_of[new_zh[k]])}

    seen, todo = set(), []
    for r in sorted(rows, key=lambda r: r["key"]):
        k, zh = r["key"], r["zh"]
        if not zh or zh in seen:
            continue
        prev = old.get(k)
        changed = prev is not None and prev["zh"] and prev["zh"] != zh
        if zh in covered and not changed:
            continue
        seen.add(zh)
        row = {"id": k, "zh": zh, "en": r["en"]}
        if changed:
            row["old_zh"], row["old_ko"] = prev["zh"], ko.get(k, "")
        todo.append(row)

    # 용어집: 1단계(짧은 용어) 번역 → 기존 번역 전체의 짧은 원문 순으로 모은다.
    # 원문이 바뀐 키의 번역은 옛 원문의 번역이므로 쓰지 않는다 (예: 白龙 ← 옛 '백룡의 분신').
    def term_ok(zh):
        return 2 <= len(zh) <= SHORT and "<" not in zh and "{" not in zh

    g = {}
    for name, d in raw.items():
        if name.startswith("p1_"):
            for k, v in d.items():
                if v and unchanged(k) and term_ok(new_zh[k]):
                    g.setdefault(new_zh[k], v)
    for r in rows:
        k, zh = r["key"], r["zh"]
        if k in ko and unchanged(k) and term_ok(zh):
            g.setdefault(zh, ko[k])
    terms = sorted(g, key=len, reverse=True)

    chunks, cur, size = [], [], 0
    for row in todo:
        cur.append(row)
        size += len(row["zh"])
        if size >= CHUNK_CHARS:
            chunks.append(cur)
            cur, size = [], 0
    if cur:
        chunks.append(cur)

    d = WORK / phase
    d.mkdir(parents=True, exist_ok=True)
    for i, c in enumerate(chunks):
        text = "\n".join(r["zh"] + r.get("old_zh", "") for r in c)
        hits = {}
        for t in terms:
            if t in text:
                hits[t] = g[t]
                text = text.replace(t, "\0")  # 긴 용어 우선, 부분 중복 방지
        (d / f"{i:02d}.json").write_text(
            json.dumps({"glossary": hits, "rows": c}, ensure_ascii=False, indent=1), encoding="utf-8")
    n_changed = sum(1 for r in todo if "old_zh" in r)
    print(f"번역 대상 {len(todo)}개 (원문 변경 {n_changed}개), "
          f"중국어 {sum(len(r['zh']) for r in todo)}자 → {len(chunks)}개 청크 {d}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
