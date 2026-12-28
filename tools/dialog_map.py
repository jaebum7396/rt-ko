#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""dialog_map.py -- 대화 블루프린트에서 줄(GUID)마다 화자 · 대화 · 읽는 순서를 뽑는다 (RTKO-44).

  python3 tools/dialog_map.py BLUEPRINTS_DIR [--out FILE] [--speakers glossary/dialog_speakers.tsv]

모드 템플릿 tar 의 Blueprints/**/*.jbp (Strings 와 따로 풀어야 한다)를 읽는다. Strings 는 화자가 비어 있는 대사가 많고
(1.7.2 기준 대사의 38%), 파일 번호가 대화 순서와 다르다. 블루프린트에는 화자와 대화 나무가 그대로 있다.

출력 (TSV, 영어 원문 없음): guid  speaker  dialog  rank  parent
  speaker  블루프린트의 화자 유닛 이름. 비어 있으면 dialog_speakers.tsv 의 값, 해설(NoSpeaker)이면 빈칸, 답변이면 PLAYER
  dialog   BlueprintDialog 경로 (확장자 뺀 것). 어느 대화에도 안 걸린 줄은 빈칸이고 rank 도 빈칸
  rank     대화를 첫 대사부터 깊이 우선으로 따라간 순서 (답변 바로 뒤에 그 답변이 부르는 대사가 온다)
  parent   그 줄 바로 앞 줄의 guid (첫 대사는 빈칸)
extract.py --dialog-map 이 이 파일을 읽는다. Python 3.8, 표준 라이브러리만.
"""
import argparse
import collections
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
KINDS = ('BlueprintDialog', 'BlueprintCue', 'BlueprintAnswer', 'BlueprintAnswersList', 'BlueprintCheck',
         'BlueprintCueSequence', 'BlueprintSequenceExit', 'BlueprintBookPage', 'BlueprintUnit')
TYPE = re.compile(rb'"\$type":\s*"[0-9a-f]+, (\w+)"')
ASSET = re.compile(rb'"AssetId":\s*"([0-9a-f]+)"')
GUID = re.compile(r'[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}')


def ref(x):
    return x[4:] if isinstance(x, str) and x.startswith('!bp_') else (x or '')


class Tree(object):
    def __init__(self, root):
        self.root, self.path, self.kind, self.cache = root, {}, {}, {}
        for dp, _, fns in os.walk(root):
            for fn in fns:
                if not fn.endswith('.jbp'):
                    continue
                p = os.path.join(dp, fn)
                with open(p, 'rb') as f:
                    head = f.read(700)
                a, t = ASSET.search(head), TYPE.search(head)
                if a and t:
                    g = a.group(1).decode()
                    self.path[g] = os.path.relpath(p, root).replace(os.sep, '/')
                    self.kind[g] = t.group(1).decode()

    def data(self, g):
        if g not in self.cache:
            p = self.path.get(g)
            d = {}
            if p:
                with open(os.path.join(self.root, p), 'rb') as f:
                    d = json.loads(f.read().decode('utf-8-sig')).get('Data') or {}
            self.cache[g] = d
        return self.cache[g]

    def name(self, g):
        return os.path.basename(self.path.get(g, ''))[:-len('.jbp')]

    def walk(self, dialog):
        """[(node, parent)] depth first; parent = the cue/answer that leads here."""
        out, seen = [], set()

        def cues(sel):
            return [ref(c) for c in ((sel or {}).get('Cues') or [])]

        def go(g, parent):
            stack = [(g, parent)]
            while stack:
                g, parent = stack.pop()
                if not g or g in seen or g not in self.path:
                    continue
                seen.add(g)
                b, k, nxt = self.data(g), self.kind[g], []
                me = parent
                if k in ('BlueprintCue', 'BlueprintAnswer'):
                    out.append((g, parent))
                    me = g
                if k in ('BlueprintCue', 'BlueprintSequenceExit'):
                    nxt = [ref(a) for a in b.get('Answers') or []] + cues(b.get('Continue'))
                elif k == 'BlueprintAnswersList':
                    nxt = [ref(a) for a in b.get('Answers') or []]
                elif k == 'BlueprintAnswer':
                    nxt = cues(b.get('NextCue'))
                elif k == 'BlueprintCheck':
                    nxt = [ref(b.get('m_Success') or b.get('Success')), ref(b.get('m_Fail') or b.get('Fail'))]
                elif k == 'BlueprintCueSequence':
                    nxt = [ref(c) for c in b.get('Cues') or []] + [ref(b.get('m_Exit'))]
                elif k == 'BlueprintBookPage':
                    nxt = [ref(c) for c in b.get('Cues') or []] + [ref(a) for a in b.get('Answers') or []]
                stack.extend((x, me) for x in reversed(nxt))
        for c in cues(self.data(dialog).get('FirstCue')):
            go(c, '')
        return out


def load_defaults(path):
    out = collections.defaultdict(dict)
    with open(path, encoding='utf-8') as f:
        for ln in f:
            p = ln.rstrip('\n').split('\t')
            if len(p) >= 3 and not ln.startswith('#') and p[0] != 'dialog':
                out[p[0]][p[1]] = p[2]
    return out


def main():
    ap = argparse.ArgumentParser(description='대화 블루프린트 -> GUID별 화자 · 순서 (RTKO-44)')
    ap.add_argument('blueprints')
    ap.add_argument('--out', default='dialog_map.tsv')
    ap.add_argument('--speakers', default=os.path.join(os.path.dirname(HERE), 'glossary', 'dialog_speakers.tsv'))
    a = ap.parse_args()
    t, defaults = Tree(a.blueprints), load_defaults(a.speakers)

    def key(g):                                        # m_Key 에 글이 그대로 든 것이 몇 줄 있다 -> 버린다
        x = t.data(g).get('Text') or {}
        k = x.get('m_Key') or (x.get('Shared') or {}).get('stringkey') or ''          # 공유 문자열은 Shared 에 있다
        return k if GUID.fullmatch(k) else ''
    place, stat, used = {}, collections.Counter(), set()
    for d in sorted((g for g, k in t.kind.items() if k == 'BlueprintDialog'), key=lambda g: t.path[g]):
        for i, (g, parent) in enumerate(t.walk(d)):
            place.setdefault(g, (d, i, parent))        # 여러 대화에 걸린 줄은 경로가 앞선 대화에 붙인다
    rows = []
    for g in sorted((g for g, k in t.kind.items() if k in ('BlueprintCue', 'BlueprintAnswer')), key=lambda g: t.path[g]):
        k = key(g)
        if not k:
            continue
        d, rank, parent = place.get(g, ('', '', ''))
        if t.kind[g] == 'BlueprintAnswer':
            spk = 'PLAYER'
        else:
            sp = t.data(g).get('Speaker') or {}
            unit = ref(sp.get('m_Blueprint'))
            spk = t.name(unit) if unit else ''
            if not spk and not sp.get('NoSpeaker') and d:
                table = defaults.get(t.name(d).strip(), {})
                cue = t.name(g) if t.name(g) in table else '*'
                spk = table.get(cue, '')
                if spk:
                    used.add((t.name(d).strip(), cue))
            stat['speaker' if spk else 'narration' if sp.get('NoSpeaker') else 'unknown'] += 1
        rows.append((k, spk, t.path[d][:-len('.jbp')] if d else '', str(rank), key(parent) if parent else ''))
    tmp = a.out + '.tmp'
    with open(tmp, 'w', encoding='utf-8', newline='\n') as f:
        f.write('guid\tspeaker\tdialog\trank\tparent\n')
        f.writelines('\t'.join(r) + '\n' for r in rows)
    os.replace(tmp, a.out)
    unused = [(d, c) for d, m in defaults.items() for c in m if (d, c) not in used]
    print('%s: %d줄 · 대사 화자 %s' % (a.out, len(rows), dict(stat)))
    if unused:
        print('안 쓰인 화자 줄 %d개: %s' % (len(unused), ', '.join('/'.join(x) for x in unused[:12])))


if __name__ == '__main__':
    sys.exit(main())
