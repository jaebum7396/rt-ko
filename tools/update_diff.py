#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""update_diff.py -- 게임 업데이트 비교: 지금까지 번역한 청크(옛 영어 + 한국어) <-> 새 enGB.json (RTKO-44).

  python3 tools/update_diff.py --engb NEW/enGB.json --strings NEW/Strings [--dialog-map FILE] --out DIR

옛 영어 파일이 없어도 된다 — 옛 영어는 work/chunks/*/*.src.tsv 에, 지금 한국어는 work/out 에 있다.
같은 GUID가 여러 묶음에 있으면 groups.family_order 의 나중 것(업데이트 묶음)을 본다.

DIR 에 쓰는 파일 (게임 원문이 들어 있으니 저장소에 넣지 않는다):
  new.keys       새로 번역할 줄의 GUID (extract.py --keys)
  changed.keys   영어가 바뀐 줄의 GUID
  removed.tsv    guid, 청크, 경로 — 새 파일에 없는 줄
  prev.tsv       guid, 옛 영어, 지금 한국어 — 바뀐 줄 (extract.py --prev)
  context.tsv    guid, before|after, "[화자] 영어 -> 한국어" — 이미 번역된 대화에 끼어든 새 줄의 앞뒤 (extract.py --context)
Python 3.8, 표준 라이브러리만.
"""
import argparse
import collections
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import extract as X            # noqa: E402
from groups import family_order  # noqa: E402

BEFORE, AFTER = 2, 1           # 앞줄 · 뒷줄 수


def rows(path):
    return [ln for ln in X.read_text(path).split('\n') if ln.strip() and not ln.startswith('#')] if os.path.isfile(path) else []


def current(work):
    """guid -> dict(chunk, spk, en, ko, rel): 지금 배포판이 쓰는 줄."""
    out, root = {}, os.path.join(work, 'chunks')
    for g in sorted((d for d in os.listdir(root) if os.path.isdir(os.path.join(root, d))), key=family_order):
        for fn in sorted(os.listdir(os.path.join(root, g))):
            if not fn.endswith('.keys.tsv'):
                continue
            cid = fn[:-len('.keys.tsv')]
            src = {p[0]: p[1:] for p in (ln.split('\t', 2) for ln in rows(os.path.join(root, g, cid + '.src.tsv')))}
            ko = dict(ln.split('\t', 1) for ln in rows(os.path.join(work, 'out', g, cid + '.tsv')) if '\t' in ln)
            for ln in rows(os.path.join(root, g, fn)):
                n, guid, rel = ln.split('\t')[:3]
                out[guid] = dict(chunk=cid, spk=src[n][0], en=src[n][1], ko=ko.get(n, ''), rel=rel)      # en, ko = 이스케이프된 채
    return out


def main():
    ap = argparse.ArgumentParser(description='게임 업데이트 비교 (RTKO-44)')
    ap.add_argument('--engb', required=True)
    ap.add_argument('--strings', required=True)
    ap.add_argument('--dialog-map')
    ap.add_argument('--work', default=os.path.join(X.REPO, 'work'))
    ap.add_argument('--out', required=True)
    a = ap.parse_args()
    corpus = X.build_corpus(a.strings, a.engb, X.load_dialog_map(a.dialog_map))
    engb = X.load_engb(a.engb)
    now = {r.key: r for r in corpus.recs}
    old = current(a.work)
    new = [r for r in corpus.recs if r.key not in old]
    changed = [r for r in corpus.recs if r.key in old and X.esc(r.text) != old[r.key]['en']]
    removed = [(k, o) for k, o in old.items() if k not in now]
    os.makedirs(a.out, exist_ok=True)

    def put(name, lines):
        X.write_file(os.path.join(a.out, name), ''.join(ln + '\n' for ln in lines))
    put('new.keys', [r.key for r in new])
    put('changed.keys', [r.key for r in changed])
    put('removed.tsv', ['%s\t%s\t%s\t%s' % (k, o['chunk'], '파일에 없음' if k not in engb else '빈 글로 바뀜', o['rel']) for k, o in removed])
    put('prev.tsv', ['%s\t%s\t%s' % (r.key, old[r.key]['en'], old[r.key]['ko']) for r in changed])

    # 새 줄의 앞뒤: 같은 대화에서 이미 번역된 줄
    fresh = set(r.key for r in new)
    seq = collections.defaultdict(list)
    for r in corpus.recs:
        if r.dialog:
            seq[r.dialog].append(r)
    ctx = []

    def show(r):
        return '[%s] %s -> %s' % (r.spk, X.esc(r.text), old[r.key]['ko'])
    for d in sorted(seq):
        s = sorted(seq[d], key=lambda r: r.sk)
        for i, r in enumerate(s):
            if r.key not in fresh:
                continue
            if i and s[i - 1].key not in fresh:
                ctx += ['%s\tbefore\t%s' % (r.key, show(q)) for q in s[max(0, i - BEFORE):i] if q.key not in fresh]
            if i + 1 < len(s) and s[i + 1].key not in fresh:
                ctx += ['%s\tafter\t%s' % (r.key, show(q)) for q in s[i + 1:i + 1 + AFTER] if q.key not in fresh]
    put('context.tsv', ctx)

    def words(rs):
        return sum(r.words for r in rs)
    print('새 줄 %d (%d단어) · 영어가 바뀐 줄 %d (%d단어) · 없어진 줄 %d · 그대로 %d'
          % (len(new), words(new), len(changed), words(changed), len(removed), len(now) - len(new) - len(changed)))
    print('앞뒤 줄을 붙인 새 줄 %d' % len(set(ln.split('\t', 1)[0] for ln in ctx)))
    by = collections.defaultdict(lambda: [0, 0])
    for r in new:
        by[r.group][0] += 1
        by[r.group][1] += r.words
    for g in sorted(by, key=family_order):
        print('  %-14s %5d줄 %7d단어' % (g, by[g][0], by[g][1]))
    spk = collections.Counter('PLAYER' if r.spk == 'PLAYER' else '?' if r.spk == '?' else '이름' for r in new if r.spk != '-')
    print('새 대사의 화자: %s' % dict(spk))


if __name__ == '__main__':
    sys.exit(main())
