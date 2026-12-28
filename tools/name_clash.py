#!/usr/bin/env python3
"""name_clash.py - 한 화면에 같이 나오는 이름이 한국어로 겹치는지 찾는다 (11/06).

같은 묶음(아키타입 하나, 배경 하나, 함선 능력, 기술 목록, 백과사전 장 하나) 안에서
영어 이름은 다른데 한국어가 같은 것을 보고한다. 계기: 대전략가 구역 Backline·Rear가 둘 다 '후방'.

  name_clash.py [--root DIR]     exit 0 = 겹침 없음, 1 = 겹침 있음
같은 GUID가 업데이트 묶음에도 있으면 나중 것만 본다. 지금 게임에서 없어진 GUID는 뺀다 — 보관한 원본
src/engb/<manifest source_build>/enGB.json 과 견준다 (그 파일이 없으면 빼지 않고 알린다).
Python 3.8, 표준 라이브러리만. 일부러 같게 둔 것은 아래 ALLOW에 이유와 함께 적는다.
"""
import collections
import glob
import json
import os
import re
import sys

from groups import family_order

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAME = re.compile(r'(DisplayName|_Title|Name_String|\.Name\.json)')
SCOPE = re.compile(r'Mechanics/Blueprints/(Classes/[^/]+|Backgrounds/[^/]+/[^/]+|Spacecombat/Abilities'
                   r'|Root/Strings/Glossaries|Encyclopedia/[^/]+)')
ALLOW = {
    ('Classes/Master', '재배치'): '까마귀·서보스컬이 같은 명령 (Relocate / Relocation)',
    ('Encyclopedia/MechanicalGlossary', '기절'): '같은 상태 (Stun / Stunned)',
    ('Encyclopedia/MechanicalGlossary', '사거리'): '지상·함선의 같은 개념 (Range / Firing Range)',
    ('Encyclopedia/Tutorial', '우선권'): '지상·함선의 같은 개념 (Initiative / Priority)',
}


def norm(e):
    e = re.sub(r'[^a-z0-9 ]+', ' ', e.lower().replace('&', 'and'))
    return re.sub(r's\b', '', re.sub(r'\s+', ' ', e).strip())


def tsv(path, cols):
    out = {}
    if os.path.exists(path):
        for ln in open(path, encoding='utf-8'):
            if ln.startswith('#'):
                continue
            p = ln.rstrip('\n').split('\t', cols - 1)
            if len(p) == cols:
                out[p[0]] = p[1:]
    return out


def live_guids(root):
    """지금 게임에 있는 GUID 집합. 보관한 원본이 없으면 None."""
    with open(os.path.join(root, 'work', 'manifest.json'), encoding='utf-8') as f:
        build = json.load(f).get('source_build') or ''
    path = os.path.join(ROOT, 'src', 'engb', build, 'enGB.json')
    if not build or not os.path.exists(path):
        print('보관한 원본이 없어 없어진 GUID를 거르지 못했다: %s' % path)
        return None
    with open(path, encoding='utf-8-sig') as f:
        return set(json.load(f)['strings'])


def names(root):
    """{GUID: (묶음 안 자리, 영어, 한국어)} — GUID마다 게임에 들어가는 번역 하나."""
    def order(keys):
        return family_order(os.path.basename(os.path.dirname(keys))), keys
    rows = {}
    for keys in sorted(glob.glob(os.path.join(root, 'work', 'chunks', '*', '*.keys.tsv')), key=order):
        grp, cid = os.path.basename(os.path.dirname(keys)), os.path.basename(keys)[:-len('.keys.tsv')]
        src = tsv(os.path.join(root, 'work', 'chunks', grp, cid + '.src.tsv'), 3)
        out = tsv(os.path.join(root, 'work', 'out', grp, cid + '.tsv'), 2)
        for n, (guid, path) in tsv(keys, 3).items():
            m = SCOPE.match(path)
            if m and NAME.search(path) and n in out and n in src:
                rows[guid] = (m.group(1), src[n][1], out[n][0].strip())
    live = live_guids(root)
    return rows if live is None else {g: r for g, r in rows.items() if g in live}


def main():
    root = sys.argv[sys.argv.index('--root') + 1] if '--root' in sys.argv else ROOT
    groups = collections.defaultdict(dict)
    for scope, en, ko in names(root).values():
        if ko and len(en) <= 60:
            groups[(scope, ko)].setdefault(norm(en), en)
    bad = [(k, v) for k, v in sorted(groups.items()) if len(v) > 1 and k not in ALLOW]
    for (scope, ko), ens in bad:
        print('%s  %s  <-  %s' % (scope, ko, ' / '.join(sorted(ens.values()))))
    print('겹침 %d건 (허용 %d건 제외)' % (len(bad), len(ALLOW)))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
