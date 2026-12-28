#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""variant_speakers.py -- 화자 칸이 빈 대사(`?` · `-`)에서 옵션판 대상 인물의 대사를 찾는다 (RTKO-50).

게임 자료는 대사 다섯 줄에 하나꼴로 화자 칸이 비어 있다. 블루프린트와 번들에서 그 줄을 말하는 유닛을 찾고(index),
그래도 모르는 줄만 대화 순서대로 읽어 정한다. 결과 work/variants/speakers/lines.tsv 는 두 옵션판이 함께 쓴다
(variant_common.unnamed).

  tar xf WhRtModificationTemplate.tar -C DIR                            템플릿은 비어 있는 새 폴더에 푼다
  python3 tools/variant_speakers.py index DIR/Blueprints DIR/Strings --bundles GAME/Bundles
                                                       게임 자료 색인. 템플릿이 바뀔 때만, 7분. --bundles 는 UnityPy 필요, 없어도 됨
읽는 길 하나: 직접 읽는다 (1차 목록은 이렇게 만들었다)
  python3 tools/variant_speakers.py read   [대상 …] -n 200    아직 안 정한 줄을 바로 앞 줄 · 게임이 말하는 유닛과 함께 보여 준다
  python3 tools/variant_speakers.py settle 답파일             "청크:줄,줄 화자이름 비고" → decisions.tsv. 적지 않은 줄은 대상 아님
읽는 길 둘: 아스트라에게 서로 다른 세션에서 두 번 읽힌다
  python3 tools/variant_speakers.py first  [대상 …]           1차 판정 (--dry-run 은 고른 장면 수와 분량만)
  python3 tools/variant_speakers.py second [대상 …]           후보가 있는 대화를 새 세션에서 2차 판정
끝맺기
  python3 tools/variant_speakers.py merge  [대상 …]           decisions.tsv + 게임 자료 + 두 판정 → lines.tsv, 못 정한 줄은 run/review.txt
  python3 tools/variant_speakers.py sample found|rest|unread [대상 …] -n 40    확인용 무작위 줄
  python3 tools/variant_speakers.py show 청크:줄 …            앞뒤 줄과 게임 자료의 화자

대상 = 묶음 이름(u172-dlc4) · 청크 이름(w2-act3-010) · 청크 폴더(work/chunks/u172-dlc4). 비우면 manifest 의 모든 청크.
같은 묶음을 다시 돌리면 이미 정한 줄은 건너뛰고, merge 는 대상 청크의 줄만 갈아 끼운다.

work/variants/speakers/
  lines.tsv      결과. 영어 원문 없음
  decisions.tsv  읽은 줄 모두의 판정 (group 이 none 이면 대상 아님, ? 이면 애매). 고칠 때는 이 파일을 고치고 merge 한다
  persons.tsv    게임의 유닛 이름이나 판정에 적힌 영어 이름 → 한국어 인물, 화자 이름. none 인 줄은 이름만 비슷하고 대상이 아닌 것
  run/           색인, 지시서, 답 (영어 원문이 들어 있어 커밋하지 않는다)
색인이 없어도 돌아간다. 그때는 줄 번호 순서로 읽히고 게임 자료의 화자는 비워 둔다. 아스트라 한도 규칙은 run_astra.py 와 같다.
"""
from __future__ import annotations
import argparse, collections, json, os, random, re, shutil, subprocess, sys, threading, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run_astra as ra  # noqa: E402
from variant_common import GROUPS, ROOT, UNNAMED, W  # noqa: E402

V = os.path.dirname(UNNAMED)
RUN = os.path.join(V, 'run')
BRIEF = os.path.join(ROOT, 'tools', 'variant_speakers_brief.md')
DECISIONS, BATCH = os.path.join(V, 'decisions.tsv'), os.path.join(RUN, 'batch.tsv')
HEAD = ('guid', 'group', 'person', 'speaker', 'scope', 'scene', 'note')
DECIDED = ('guid', 'group', 'person', 'speaker', 'scope', 'note', 'where')
WORDS, SPLIT = 9000, 12000          # words per share, words at which one conversation is cut in two
NEAR = 12                           # lines shown before and after a line to judge

# ---------------------------------------------------------------- what makes a scene worth reading

NAME = re.compile(r"ulfar|uralon|dark_?apostle|apostol|space_?(marine|wol)|regind|torbald|halbrandt|blood_?(raven|angel)|death_?watch"
                  r"|astartes|hel+_?brute|aurora|argenta|sororit|sister(?!s?_?hood)|bishop|hieronim|hieronym|zandor_?drusian|chaplain"
                  r"|(?<!tech)(?<!techno)(?<!tech[_ -])(?<!electro)(?<!electro[_ -])priest|preach|confess|cardinal|monk|missionar|abbot|cleric|zealot|ecclesi"
                  r"|zeke|ziek|hrotko|klotus|clotus|th?add?eus|(?<!ca)stella|bernart|lucius|pilgrim|penitent|repent|flagell", re.I)
TEXT = re.compile(r"\b(astartes|space (marine|wol(f|ves)|fleet russ)|fenri[sc]\w*|russ|allfather|sororitas|argenta|battle[- ]sisters?"
                  r"|sisters? of battle|ecclesiarch\w*|ministorum|uralon|ulfar|thorbald|regind|halbrandt|zorael|deathwatch|blood (raven|angel)s?"
                  r"|word bearers?|dark apostle|hel+brute|dreadnought|emperor's angels?|angels? of (death|the emperor)|aurora|hieronymus|doloroso"
                  r"|zandor|adalbert|zeke|ziek|hrotko|chaplain|confessors?|preachers?|bishop|cardinal|missionar(y|ies)|monks?|abbot|abbess|clerics?"
                  r"|clergy\w*|canoness|sermons?|homily|litany|flagellants?|redemptionists?|zealots?|fanatics?|drusian|cathedral|temple|shrine"
                  r"|stella|bernart|giant|power armou?r|ceramite)\b", re.I)
PLACE = re.compile(r"_mass(_|/|$)|sermon|pray|litany|liturg|chapel|cathedral|church|shrine|altar|temple|crypt|relic(?!t)|reliquar|faith|holy|saint", re.I)
PRIEST = re.compile(r"(?<!tech-)(?<!tech )(?<!electro-)(?<!enginseer-)\bpriest(s|hood|ess)?\b", re.I)
WRITTEN = re.compile(r"^(Root|Encyclopedia|TutorialWindows)/|/(Items?|Quests|Loot|Equipment)/|_(desc|description|name)[_ .]|\.(Description|DisplayName)", re.I)
NARR = re.compile(r"\{n\}.*?\{/n\}", re.S)
QUOTE = re.compile('["“]')
NAMED = {s: g for g, names in GROUPS.items() for s in names}

Line = collections.namedtuple('Line', 'chunk no group speaker text guid path scene')
Info = collections.namedtuple('Info', 'kind dialog rank parent how shown group memo')
NOTHING = Info('', '', '', '', '', '', '', '')


def judged(r):
    """A line without a speaker that has speech in it. Speech is always in quotes; the rest is narration, tasks and epilogues."""
    return r.speaker in ('?', '-') and bool(QUOTE.search(r.text))


def units(info):
    """Names in the game data. What stands before ' = ' is only the name of the spawner in the editor."""
    return [n.split(' = ')[-1] for n in info.shown.split(' | ')] if info.shown else []


def target_unit(info):
    """The name in the game data sounds like one of the three groups."""
    return bool(info.group or any(map(NAME.search, units(info))))


def known(info):
    """The game data has a unit, not just an object or a context like <SpawnedUnit>."""
    return bool(info.shown) and all(' = ' in n or '"' in n for n in info.shown.split(' | '))


def told(info):
    """The game data names who says this very line: its own portrait or unit, or the unit that shows a bark."""
    return known(info) and not re.search('starter|nobody', info.how)


def to_read(rows, eng):
    """GUIDs of a block that someone has to read. Left out: letters and labels, choices of the player, lines the game data
    settles, and lines of a conversation that another unit started when nothing around them is about our people."""
    ask = set()
    for k, r in enumerate(rows):
        i = eng.get(r.guid, NOTHING)
        if WRITTEN.search(r.path.split('Blueprints/')[-1]) or i.kind in ('answer', 'Answer'):
            continue
        if judged(r) and not told(i) and (not known(i) or target_unit(i) or
                                          any(TEXT.search(x.text) or PRIEST.search(x.text) for x in rows[max(0, k - 3):k + 4])):
            ask.add(r.guid)
    return ask


def reasons(rows, eng):
    """Why a scene is read; empty = not read."""
    w = set()
    for r in rows:
        if r.speaker in NAMED:
            w.add('speaker')
        if target_unit(eng.get(r.guid, NOTHING)):
            w.add('unit')
        if NAME.search(r.path) or PLACE.search(r.path):
            w.add('path')
        if TEXT.search(r.text) or PRIEST.search(r.text):
            w.add('text')
    return w


# ---------------------------------------------------------------- files

def read_rows(path, width):
    if not os.path.exists(path):
        return []
    with open(path, encoding='utf-8') as f:
        rows = [ln.rstrip('\n').split('\t') for ln in f if ln.strip() and not ln.startswith('#')]
    return [r + [''] * (width - len(r)) for r in rows]


def write_rows(path, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + '.tmp', 'w', encoding='utf-8', newline='\n') as f:
        f.writelines('\t'.join(str(c) for c in r) + '\n' for r in rows)
    os.replace(path + '.tmp', path)


def load(targets):
    """Lines of the chosen chunks in manifest order. Unknown names stop the run."""
    with open(os.path.join(W, 'manifest.json'), encoding='utf-8') as f:
        chunks = json.load(f)['chunks']
    want = {os.path.basename(os.path.normpath(t)) for t in targets}
    unknown = want - {c['group'] for c in chunks} - {c['id'] for c in chunks}
    if unknown:
        sys.exit('manifest 에 없는 대상: ' + ', '.join(sorted(unknown)))
    out = []
    for c in chunks:
        g, cid = c['group'], c['id']
        if want and not {g, cid} & want:
            continue
        base = os.path.join(W, 'chunks', g, cid)
        if not os.path.exists(base + '.src.tsv'):
            sys.exit('%s.src.tsv 가 없다. extract.py 로 청크를 먼저 만든다' % base)
        keys = {k[0]: k for k in read_rows(base + '.keys.tsv', 3)}
        scene = ''
        with open(base + '.src.tsv', encoding='utf-8') as f:
            for ln in f:
                ln = ln.rstrip('\n')
                if ln.startswith('#'):
                    if ln.startswith('# scene: '):
                        scene = re.sub(r' \(\d+부\)$', '', ln[9:])
                    continue
                no, speaker, text = ln.split('\t', 2)
                out.append(Line(cid, int(no), g, speaker, text, keys[no][1], keys[no][2], scene))
    return out


def load_index():
    return {r[0]: Info(*r[1:9]) for r in read_rows(os.path.join(RUN, 'engine.tsv'), 9)}


# ---------------------------------------------------------------- index: who speaks according to the blueprints

NODES = {'BlueprintDialog', 'BlueprintCue', 'BlueprintAnswer', 'BlueprintAnswersList', 'BlueprintCheck', 'BlueprintCueSequence',
         'BlueprintSequenceExit', 'BlueprintBookPage'}
STARTS = {'StartDialog': ('m_Dialogue', 'DialogueOwner'), 'CommandStartDialog': ('m_Dialog', 'Speaker'),
          'EtudeBracketOverrideDialog': ('Dialog', 'Unit')}
BARKS = {'CommandBarkUnit', 'CommandBarkEntity', 'ShowBark', 'ContextActionShowBark', 'EtudeBracketOverrideBark'}
CONTEXT = {'CasterUnit', 'ClickedUnit', 'FactOwner', 'ScriptZoneTriggeringUnit', 'SpawnedUnit', 'PetByOwner', 'PlayerStarship', 'PlayerCharacter'}


def ref(x):
    return x[4:] if isinstance(x, str) and x.startswith('!bp_') else (x or '')


def text_key(t):
    if not isinstance(t, dict):
        return ''
    return t.get('m_Key') or t.get('stringkey') or ((t.get('Shared') or {}).get('stringkey') if isinstance(t.get('Shared'), dict) else '') or ''


def type_of(o):
    return str(o.get('$type', '')).split(', ')[-1]


class Game(object):
    """Blueprints and Strings of the modification template."""

    def __init__(self, blueprints, strings):
        self.path, self.node, self.unit = {}, {}, {}
        self.starts, self.barks, self.uses = collections.defaultdict(list), collections.defaultdict(list), {}
        self.holders, self.clicked, self.spawned = collections.defaultdict(set), collections.defaultdict(list), {}   # see read_scenes
        self.strings = {}
        for root in strings:                                                        # a later folder wins
            for dp, _, fns in os.walk(root):
                for fn in fns:
                    if fn.endswith('.json'):
                        with open(os.path.join(dp, fn), encoding='utf-8-sig') as f:
                            j = json.load(f)
                        en = next((x['text'] for x in j['languages'] if x['locale'] == 'enGB'), '')
                        self.strings[j['key']] = (en, (j.get('languages_meta') or j).get('ownerGuid') or '')
        for dp, _, fns in os.walk(blueprints):
            for fn in fns:
                if fn.endswith('.jbp'):
                    p = os.path.join(dp, fn)
                    with open(p, encoding='utf-8-sig') as f:
                        j = json.load(f)
                    self.add(j['AssetId'], os.path.relpath(p, blueprints)[:-4].replace(os.sep, '/'), j.get('Data') or {})

    def add(self, g, path, d):
        t = type_of(d)
        self.path[g] = path
        if t in NODES:
            self.node[g] = (t[9:], d)
        elif t == 'Cutscene':                                                       # its commands lie in the same folder
            self.holders[g].add(os.path.dirname(path))
        elif t == 'BlueprintUnit':
            self.unit[g] = (text_key(d.get('LocalizedName')), ref(d.get('m_Race')), ref(d.get('m_Army')))
        if t == 'BlueprintBarkBanter':                                              # small talk: every reply has its own unit
            for x in d.get('FirstPhrase') or []:
                self.barks[text_key(x)].append(('banter', d.get('m_Unit'), None, ''))
            for x in d.get('Responses') or []:
                self.barks[text_key(x.get('Response'))].append(('banter', x.get('m_Unit'), None, ''))
        else:
            self.walk(d, None, (g, t))

    def walk(self, o, near, root):
        if isinstance(o, list):
            for x in o:
                self.walk(x, near, root)
        if not isinstance(o, dict):
            return
        if '$type' in o:
            near = o
            t = type_of(o)
            if t in STARTS:
                f, who = STARTS[t]
                self.starts[ref(o.get(f))].append((o.get(who), text_key(o.get('SpeakerName'))))
                if root[1] == 'ActionsHolder':
                    self.holders[root[0]].add(ref(o.get(f)))
        k = o.get('stringkey') or (o.get('m_Key') if 'm_JsonPath' in o or 'm_OwnerString' in o else '')
        if k and near is not None:
            t = type_of(near)
            if t in BARKS:
                who = near.get('Unit') or near.get('TargetUnit') or near.get('Entity') or near.get('TargetMapObject') or near.get('Target')
                custom = text_key(near.get('m_SpeakerName') or near.get('SpeakerName'))
                if k != custom:                                                     # `held` leads to the unit when `who` is only <SpawnedUnit>
                    held = root[0] if root[1] == 'ActionsHolder' else os.path.dirname(self.path[root[0]])
                    self.barks[k].append(('bark', who, custom, held))
                    if held == root[0]:
                        self.holders[held].add(held)
            else:
                self.uses.setdefault(k, root[1])
        for x in o.values():
            if isinstance(x, (dict, list)):
                self.walk(x, near, root)

    def read_scenes(self, folder):
        """What only the scene bundles know: the unit behind a spawner, and the unit or object that starts a conversation or says
        a line when it is clicked. Needs UnityPy (pip install UnityPy)."""
        import struct
        import UnityPy
        want = collections.defaultdict(set)                                         # GUID in a component -> what it starts
        for g, (t, _) in self.node.items():
            if t == 'Dialog':
                want[g].add(g)
        for g, started in self.holders.items():
            want[g] |= started
        spawners = set(re.findall(r"'_entity_id': '([^']+)'", repr([self.barks, self.starts])))
        loose = set(self.strings) - set(self.barks) - set(self.uses) - {text_key(d.get('Text')) for _, d in self.node.values()}
        for fn in sorted(os.listdir(folder)):
            if not fn.endswith('.scenes') or re.search(r'_(audio|light|static|(static_?)?(for)?_?art)\.scenes$', fn):
                continue
            files, texts = [], {}                                                   # texts: small assets that hold the key of one line
            for f in UnityPy.load(os.path.join(folder, fn)).assets:
                objects, units, hits, parts = {}, collections.defaultdict(list), [], []
                files.append((f, objects, units, hits, parts))
                for o in f.objects.values():
                    if o.type.name == 'GameObject':
                        objects[o.path_id] = o
                    elif o.type.name == 'MonoBehaviour':
                        raw = o.get_raw_data()                                      # starts with the pointer to its GameObject
                        at = struct.unpack_from('<iq', raw)[1]
                        ids = [x.decode() for x in re.findall(rb'[0-9a-f]{32}', raw)]
                        here = [x for x in ids if x in self.unit]
                        for x in re.findall(rb'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}', raw):
                            if here and x.decode() in spawners:
                                self.spawned[x.decode()] = here[0]
                            elif x.decode() in loose:
                                texts[f.name, o.path_id] = x.decode()
                        if at:
                            units[at] += here
                            hits += [(at, g) for x in ids for g in want.get(x, ())]
                            parts.append((at, o))
            for f, objects, units, hits, parts in files:
                names = [f.name] + [e.name for e in f.externals]                    # a pointer is (place in this list, path id)
                keys = {struct.pack('<iq', names.index(n), i): k for (n, i), k in texts.items() if n in names}
                if keys:
                    rx = re.compile(b'|'.join(map(re.escape, keys)))
                    hits += [(at, keys[m.group()]) for at, o in parts for m in rx.finditer(o.get_raw_data(), 12) if m.start() % 4 == 0]
                for at, g in hits:
                    self.clicked[g].append((units[at], objects[at].read().m_Name if at in objects else ''))

    def on_the_spot(self, g):
        """[(name, is a Space Marine)] of what is clicked for this conversation, actions holder or text"""
        spots = self.clicked.get(g, [])
        return [(self.unit_name(u), self.is_marine(u)) for us, _ in spots for u in us] or [('(%s)' % n, False) for _, n in spots if n]

    def english(self, key):
        return self.strings.get(key, ('', ''))[0]

    def unit_name(self, r):
        g = ref(r)
        n = os.path.basename(self.path.get(g, g))
        en = self.english(self.unit[g][0]) if g in self.unit else ''
        return n + (' "%s"' % en if en and en != n else '')

    def is_marine(self, r):
        g = ref(r)
        return g in self.unit and any('SpaceMarine' in self.path.get(x, '').rsplit('/', 1)[-1] for x in self.unit[g][1:])

    def who(self, e):
        """(names in a unit evaluator, is a Space Marine)"""
        if isinstance(e, str):
            return self.unit_name(e), self.is_marine(e)
        out, marine = [], [False]

        def walk(o):
            if isinstance(o, list):
                for x in o:
                    walk(x)
            elif isinstance(o, dict):
                if 'EntityNameInEditor' in o:
                    u = self.spawned.get(o.get('_entity_id'))
                    out.append((o['EntityNameInEditor'] or '') + (' = ' + self.unit_name(u) if u else ''))
                    marine[0] |= bool(u) and self.is_marine(u)
                if type_of(o) in CONTEXT:
                    out.append('<%s>' % type_of(o))
                for x in o.values():
                    if isinstance(x, str) and x.startswith('!bp_'):
                        out.append(self.unit_name(x))
                        marine[0] |= self.is_marine(x)
                    else:
                        walk(x)
        walk(e)
        return '+'.join(dict.fromkeys(x for x in out if x)), marine[0]

    def after(self, g):
        t, d = self.node[g]

        def cues(sel):
            return [ref(c) for c in ((sel or {}).get('Cues') or [])]
        if t in ('Cue', 'SequenceExit'):
            return [ref(a) for a in d.get('Answers') or []] + cues(d.get('Continue'))
        if t == 'AnswersList':
            return [ref(a) for a in d.get('Answers') or []]
        if t == 'Answer':
            return cues(d.get('NextCue'))
        if t == 'Check':
            return [ref(d.get('m_Success') or d.get('Success')), ref(d.get('m_Fail') or d.get('Fail'))]
        if t == 'CueSequence':
            return [ref(c) for c in d.get('Cues') or []] + [ref(d.get('m_Exit'))]
        if t == 'BookPage':
            return [ref(c) for c in d.get('Cues') or []] + [ref(a) for a in d.get('Answers') or []]
        return []

    def rows(self):
        place = collections.defaultdict(list)                                       # node -> [(dialog, rank, parent)]
        for dlg in sorted((g for g, (t, _) in self.node.items() if t == 'Dialog'), key=self.path.get):
            seen, n = set(), 0
            first = (self.node[dlg][1].get('FirstCue') or {}).get('Cues') or []
            stack = [(ref(c), '') for c in reversed(first)]
            while stack:                                                            # depth first: a choice, then its answer
                g, parent = stack.pop()
                if g in seen or g not in self.node:
                    continue
                seen.add(g)
                me = parent
                if self.node[g][0] in ('Cue', 'Answer'):
                    place[g].append((dlg, n, parent))
                    n, me = n + 1, g
                stack.extend((x, me) for x in reversed(self.after(g)))
        by_key = collections.defaultdict(list)
        for g, (t, d) in self.node.items():
            if t in ('Cue', 'Answer') and text_key(d.get('Text')):
                by_key[text_key(d['Text'])].append(g)
        for key, (_, owner) in self.strings.items():                                # text whose node now points elsewhere
            if key not in by_key and owner in self.node and self.node[owner][0] in ('Cue', 'Answer'):
                by_key[key] = [owner]
        for key, nodes in by_key.items():
            nodes.sort(key=lambda g: (g not in place, self.path[g]))
            t, d = self.node[nodes[0]]
            dlg, rank, parent = place[nodes[0]][0] if nodes[0] in place else ('', '', '')
            seen, marine = [], False
            for g in nodes:
                if self.node[g][0] == 'Cue':
                    for how, name, m in self.speaker(g, place.get(g, [])):
                        seen.append((how, name))
                        marine |= m
            seen = list(dict.fromkeys(seen))
            yield (key, t.lower(), self.path.get(dlg, ''), rank, text_key(self.node[parent][1].get('Text')) if parent else '',
                   '|'.join(h for h, _ in seen), ' | '.join(n for _, n in seen if n), 'astartes' if marine else '', d.get('Comment') or '')
        for key in list(self.barks) + [k for k in self.clicked if k in self.strings and k not in self.barks]:
            if key in by_key or not key:
                continue
            names, marine = {}, False                                               # one name per unit, however many spawners
            for how, e, custom, held in self.barks.get(key) or [('bark', '', None, key)]:
                n, m = self.who(e)
                for n, m in (self.on_the_spot(held) if '<' in n or not n else None) or [(n, m)]:
                    n += ' named "%s"' % self.english(custom) if custom and self.english(custom) else ''
                    names.setdefault(n.split(' = ')[-1], n)
                    marine |= m
            yield (key, 'bark', '', '', '', how, ' | '.join(n for n in names.values() if n), 'astartes' if marine else '', '')
        for key, t in self.uses.items():
            if key not in by_key and key not in self.barks and key not in self.clicked:
                yield key, t.replace('Blueprint', ''), '', '', '', '', '', '', ''

    def speaker(self, g, places):
        """The rule of the game: portrait, then unit, else the unit that started the conversation."""
        s = self.node[g][1].get('Speaker') or {}
        if s.get('m_SpeakerPortrait'):
            return [('portrait', self.unit_name(s['m_SpeakerPortrait']), self.is_marine(s['m_SpeakerPortrait']))]
        if s.get('NoSpeaker'):
            return [('nobody', '', False)]
        if s.get('m_Blueprint'):
            return [('unit', self.unit_name(s['m_Blueprint']), self.is_marine(s['m_Blueprint']))]
        out = []
        for dlg in dict.fromkeys(p[0] for p in places):
            found = []
            for e, custom in self.starts.get(dlg, []):
                n, m = self.who(e)
                n = self.english(custom) or n
                if n:
                    found.append(('starter', n, m))
            if not found or any('<' in n for _, n, _ in found):
                found = [('starter', n, m) for n, m in self.on_the_spot(dlg)] or found
            out += found
        return out or [('starter', '', False)]


def index(a):
    game = Game(a.blueprints, a.strings)
    if a.bundles:
        game.read_scenes(a.bundles)
    rows = [[re.sub(r'\s+', ' ', str(c)).strip() for c in r] for r in game.rows()]
    write_rows(os.path.join(RUN, 'engine.tsv'), rows)
    print('색인 %d줄' % len(rows), collections.Counter(r[1] for r in rows).most_common(8))


# ---------------------------------------------------------------- shares

Block = collections.namedtuple('Block', 'scene title rows ask')     # ask: GUIDs of the lines to judge


def scenes_of(lines):
    got = collections.OrderedDict()
    for r in lines:
        got.setdefault((r.group, r.scene), []).append(r)
    return got


def blocks_of(rows, eng, ask=None):
    """A scene as conversations in tree order, then folders of single lines."""
    got = collections.OrderedDict()
    for r in rows:
        i = eng.get(r.guid, NOTHING)
        talk = i.dialog or (os.path.dirname(r.path) if re.search(r'/(Cue|Answer)_[^/]*$', r.path) else '')
        got.setdefault((bool(talk), talk or os.path.dirname(r.path)), []).append(r)
    for (talk, title), rs in got.items():
        rs.sort(key=lambda r: int(eng.get(r.guid, NOTHING).rank or 10 ** 6))        # stable: no rank = file order, last
        yield Block(rows[0].scene, ('conversation ' if talk else 'files ') + title.split('Blueprints/')[-1], rs, (ask or to_read)(rs, eng))


def words(rows):
    return sum(len(r.text.split()) + 3 for r in rows if r)


def trim(b):
    """Only the neighbourhood of the lines to judge; None marks a gap."""
    n = NEAR if b.title.startswith('conversation') else 4
    keep = set()
    for k, r in enumerate(b.rows):
        if r.guid in b.ask:
            keep.update(range(max(0, k - n), min(len(b.rows), k + n + 1)))
    rows, last = [], -1
    for k in sorted(keep):
        rows += [None] * (k != last + 1) + [b.rows[k]]
        last = k
    return b._replace(rows=rows)


def cut(b):
    """A conversation that is too long is cut; the last lines of a part are repeated as context."""
    if words(b.rows) <= SPLIT:
        return [(b, 0)]
    parts, start = [], 0
    while start < len(b.rows):
        end, n = start, 0
        while end < len(b.rows) and n < WORDS:
            n += words(b.rows[end:end + 1])
            end += 1
        if words(b.rows[end:]) < WORDS // 5:
            end = len(b.rows)
        ctx = min(20, start)
        parts.append((b._replace(rows=b.rows[start - ctx:end]), ctx))
        start = end
    return parts


def pack(blocks):
    """[(block, context lines)] -> shares of about WORDS words, keeping the order."""
    shares, n = [[]], 0
    for b, ctx in blocks:
        w = words(b.rows)
        if shares[-1] and n + w > WORDS:
            shares.append([])
            n = 0
        shares[-1].append((b, ctx))
        n += w
    return [s for s in shares if s]


def cast(rows):
    c = collections.Counter(r.speaker for r in rows if r.speaker not in ('?', '-', 'PLAYER'))
    return ', '.join('%s %d' % x for x in c.most_common(14)) or 'nobody'


def write_share(d, share, step, eng, casts):
    """brief.md for Astra and map.tsv (number -> GUID of the lines to judge)."""
    head, first, second = re.split(r'<!-- (?:first|second) -->\n', open(BRIEF, encoding='utf-8').read())
    out, rows, no, scene = [head + (first if step == 'first' else second), '# The lines', ''], [], 0, None
    for k, (b, ctx) in enumerate(share, 1):
        if b.scene != scene:
            scene = b.scene
            out += ['', '=== SCENE %s' % scene, 'named in this scene: %s' % casts[scene]]
        out.append('--- B%d %s' % (k, b.title))
        at = {}
        for j, r in enumerate(b.rows):
            if r is None:
                out.append('…')
                continue
            no += 1
            at[r.guid] = no
            i = eng.get(r.guid, NOTHING)
            who = r.speaker
            if r.guid in b.ask and j >= ctx:
                who = '?'
                rows.append((no, r.guid, 'B%d' % k, r.chunk, r.no))
            elif judged(r):
                who = i.shown.split(' | ')[0].split(' = ')[-1] if known(i) else 'ctx'
            elif who == '?':
                who = 'narr'
            where = ''
            if i.dialog:
                if i.parent and at.get(i.parent, no - 1) != no - 1:
                    where = '^%d' % at[i.parent]
            elif not b.title.startswith('conversation'):
                where = re.sub(r'(_?String|_?Text)?_?(\.json)?$', '', os.path.basename(r.path))
            cells = [str(no), who, where]
            if step == 'second':
                unit = '%s: %s' % (i.how, i.shown) if who == '?' and i.shown else ''
                cells.append(unit + ('; ' if unit and i.memo else '') + ('memo: ' + i.memo if who == '?' and i.memo else ''))
            out.append('\t'.join(cells + [r.text]))
    os.makedirs(d, exist_ok=True)
    write_rows(os.path.join(d, 'map.tsv'), rows)
    with open(os.path.join(d, 'brief.md'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(out) + '\n')


Verdict = collections.namedtuple('Verdict', 'person group sure scope evidence note')   # group '' = not one of ours


def answers(d):
    """-> ({GUID: Verdict}, problem or '')"""
    p = os.path.join(d, 'last.md')
    if not os.path.exists(p):
        return {}, 'no answer'
    guid = {r[0]: r[1] for r in read_rows(os.path.join(d, 'map.tsv'), 5)}
    got, bad, done = {}, [], False
    with open(p, encoding='utf-8') as f:
        for ln in f:
            c = [x.strip() for x in ln.rstrip('\n').split('\t')]
            if c[0] == 'DONE':
                done = True
            elif c[0] in guid and len(c) >= 2:
                c = (c + [''] * 7)[:7]
                got[guid[c[0]]] = Verdict(c[1], c[2] if c[2] in GROUPS else '', *c[3:])
            elif c[0] and not c[0].startswith('@'):
                bad.append(ln.strip()[:60])
    missing = len(guid) - len(got)
    if not done:
        return got, 'no DONE'
    if missing > len(guid) // 50:
        return got, '%d of %d lines without a row' % (missing, len(guid))
    return got, 'unreadable rows: %s' % bad[:3] if len(bad) > 3 else ''


def step_dir(step):
    return os.path.join(RUN, step)


def shares_of(step):
    d = step_dir(step)
    return [os.path.join(d, x) for x in sorted(os.listdir(d))] if os.path.isdir(d) else []


def read_step(step):
    """Everything judged so far in this step: {GUID: Verdict}"""
    seen = {}
    for d in shares_of(step):
        got, problem = answers(d)
        if not problem:
            seen.update(got)
    return seen


def ours(v):
    """The reader gave the line to a group, or at least to a name that belongs to one."""
    return bool(v and (v.group or NAME.search(v.person)))


# ---------------------------------------------------------------- codex

def ask(d, a, env, running):
    """One codex session for one share. -> 'ok' | 'limit' | what went wrong"""
    cmd = ['codex', 'exec', '-C', d, '-m', a.model, '-c', 'model_reasoning_effort="%s"' % a.effort, '-s', 'read-only',
           '--skip-git-repo-check', '--color', 'never', '--json', '-o', os.path.join(d, 'last.md'), '-']
    with open(os.path.join(d, 'brief.md'), 'rb') as fin, open(os.path.join(d, 'events.jsonl'), 'wb') as fev, \
            open(os.path.join(d, 'stderr.log'), 'wb') as ferr:
        p = subprocess.Popen(cmd, stdin=fin, stdout=fev, stderr=ferr, cwd=d, env=env, start_new_session=True)
        running[d] = p
        try:
            p.wait(timeout=a.timeout)
        except subprocess.TimeoutExpired:
            ra.stop_process(p)
        finally:
            running.pop(d, None)
    ev = ra.parse_events(os.path.join(d, 'events.jsonl'))
    failed = ev['failed'] or ('' if ev['usage'] else ev['error'] or 'no turn.completed')
    if failed:
        return 'limit' if 'usage limit' in failed.lower() else failed[:160]
    return answers(d)[1] or 'ok'


def run(dirs, a):
    """Ask Astra about every share that has no good answer yet. Stops at the weekly limit. -> shares still open"""
    todo = collections.deque(d for d in dirs if answers(d)[1])
    total, tries, stop, hold, running, threads = len(todo), collections.Counter(), [''], [0.0], {}, []
    env = dict(os.environ, CODEX_HOME=ra.DEFAULT_CODEX_HOME, PATH=ra.NODE_BIN + os.pathsep + os.environ.get('PATH', ''))
    env['PATH'] = os.path.dirname(shutil.which('codex', path=env['PATH']) or '/') + os.pathsep + env['PATH']

    def work(d):
        t0 = time.time()
        res = ask(d, a, env, running)
        u = ra.parse_events(os.path.join(d, 'events.jsonl'))['usage'] or {}
        n = sum(1 for v in answers(d)[0].values() if ours(v))
        ra.log('%s %s | 후보 %d줄 | %ds | in %s out %s | 주간 %s' % (os.path.basename(d), res, n, time.time() - t0, u.get('input_tokens', '?'),
                                                           u.get('output_tokens', '?'), ra.fmt_pct(ra.weekly_status())))
        if res == 'limit':
            stop[0] = 'usage limit'
        elif res != 'ok':
            if '429' in res:                                    # too many requests at once: give the account a rest
                hold[0] = time.time() + 120
            tries[d] += 1
            if tries[d] < 3:
                todo.append(d)

    try:
        while (todo and not stop[0]) or any(t.is_alive() for t in threads):
            threads = [t for t in threads if t.is_alive()]
            w = ra.weekly_status()
            if w and not w.get('stale') and w['pct'] >= a.stop_at_pct:
                stop[0] = '주간 한도 %.1f%% (%g%% 에서 멈춤)' % (w['pct'], a.stop_at_pct)
            if todo and not stop[0] and time.time() > hold[0] and len(threads) < a.jobs and ra.count_codex_exec() < a.global_max:
                t = threading.Thread(target=work, args=(todo.popleft(),), daemon=True)
                t.start()
                threads.append(t)
                time.sleep(2)
            else:
                time.sleep(3)
    except BaseException:
        for p in list(running.values()):
            ra.stop_process(p)
        raise
    left = [d for d in dirs if answers(d)[1]]
    print('묶음 %d개 가운데 %d개 끝남%s' % (total, total - len(left), ' · 멈춤: ' + stop[0] if stop[0] else ''))
    return left


# ---------------------------------------------------------------- steps

def new_shares(step, blocks, eng, casts):
    shares = pack(sum((cut(trim(b)) for b in blocks), []))
    base = max([int(os.path.basename(d)[1:]) for d in shares_of(step)] or [0])
    dirs = [os.path.join(step_dir(step), 's%03d' % (base + i)) for i in range(1, len(shares) + 1)]
    for d, s in zip(dirs, shares):
        write_share(d, s, step, eng, casts)
    return dirs


def waiting(step):
    """(shares without a good answer, GUIDs they ask about)"""
    dirs = [d for d in shares_of(step) if answers(d)[1]]
    return dirs, {r[1] for d in dirs for r in read_rows(os.path.join(d, 'map.tsv'), 5)}


def read_blocks(step, scenes, eng, ask, a):
    """Shares for the blocks of these scenes that ask about lines nobody was asked about yet, after the unfinished ones."""
    dirs, asked = waiting(step)
    asked |= set(read_step(step))
    blocks = []
    for rows in scenes:
        blocks += [b._replace(ask=b.ask - asked) for b in blocks_of(rows, eng, ask) if b.ask - asked]
    print('새로 읽힐 줄 %d개 · 대화와 묶음 %d개 · 낱말 %d개, 앞서 못 끝낸 묶음 %d개' % (
        sum(len(b.ask) for b in blocks), len(blocks), sum(words(trim(b).rows) for b in blocks), len(dirs)))
    if not a.dry_run:
        run((dirs + new_shares(step, blocks, eng, {rows[0].scene: cast(rows) for rows in scenes}))[:a.max or None], a)


def first(a):
    lines, eng = load(a.targets), load_index()
    scenes, count = [], collections.Counter()
    for rows in scenes_of(lines).values():
        n = sum(map(judged, rows))
        if n:
            why = reasons(rows, eng)
            count.update(['까닭 ' + w for w in why] + ['장면 ' + ('읽음' if why else '안 읽음')])
            count['줄 ' + ('읽음' if why else '안 읽음')] += n
            scenes += [rows] if why else []
    print(dict(count))
    read_blocks('first', scenes, eng, None, a)


def second(a):
    """Lines that the first reading or the game data gives to a group, and the unsettled lines around them."""
    lines, eng, one, persons = load(a.targets), load_index(), read_step('first'), load_persons()
    cand = {r.guid for r in lines if judged(r) and (ours(one.get(r.guid)) or any(person_of(persons, u) for u in units(eng.get(r.guid, NOTHING))))}

    def ask(rows, eng):
        at = [k for k, r in enumerate(rows) if r.guid in cand]
        return {r.guid for k, r in enumerate(rows) if r.guid in cand or
                judged(r) and not told(eng.get(r.guid, NOTHING)) and any(abs(k - x) <= 8 for x in at)}
    print('후보 %d줄' % len(cand))
    read_blocks('second', [rows for rows in scenes_of(lines).values() if any(r.guid in cand for r in rows)], eng, ask, a)


# ---------------------------------------------------------------- reading by hand

def plain(text, n):
    """The text without link tags, cut to n characters."""
    t = re.sub(r'\{[gd]\|[^}]*\}|\{/[gd]\}|\{br\}|\\n', '', text).replace('{mf|Lordship|Ladyship}', 'L.')
    return t if len(t) <= n else t[:n] + '…'


def whole(text, n):
    """plain(), but a cut never hides speech: the whole text when another quote opens behind the cut."""
    t = plain(text, 10 ** 6)
    opened = len(QUOTE.findall(t[:n].replace('”', '"'))) % 2
    return t if len(QUOTE.findall(t[n:].replace('”', '"'))) > opened else plain(text, n)


def read(a):
    """The next lines that nobody settled yet, conversation by conversation, each with the line it answers to."""
    lines, eng = load(a.targets), load_index()
    done, by_guid = {r[0] for r in read_rows(DECISIONS, 7)}, {r.guid: r for r in lines}
    batch, left = [], 0
    for rows in scenes_of(lines).values():
        if not any(map(judged, rows)) or not reasons(rows, eng):
            continue
        for b in blocks_of(rows, eng):
            todo = [r for r in b.rows if r.guid in b.ask and r.guid not in done]
            if len(batch) >= a.n:
                left += len(todo)
                continue
            if not todo:
                continue
            batch += todo
            print('\n# %s  <%s>' % (re.sub('^(conversation|files) ', '', b.title)[-90:], cast(b.rows)[:150]))
            last = chunk = None
            for k, r in enumerate(b.rows):
                if r not in todo:
                    continue
                i = eng.get(r.guid, NOTHING)
                before = by_guid.get(i.parent) or (b.rows[k - 1] if i.dialog and k else None)
                if before and before is not last:
                    print('      ^%s: %s' % (before.speaker[:14], plain(before.text, 80)))
                name = '' if i.dialog else os.path.basename(r.path).split('.')[0]
                extra = ' '.join(x for x in ('' if re.match('(Cue|Answer|CommandBark|ShowBark|Bark)[_0-9]*$', name) else name[:40], i.shown[:60], i.memo[:50]) if x)
                print('%s:%d%s %s' % (r.chunk if r.chunk != chunk else '', r.no, ' [%s]' % extra if extra else '', whole(r.text, 130 if known(i) else a.width)))
                last, chunk = r, r.chunk
    write_rows(BATCH, [(r.guid, '%s:%d' % (r.chunk, r.no)) for r in batch])
    print('\n이번에 %d줄, 그 뒤에 %d줄' % (len(batch), left))


def settle(a):
    """Write the verdicts about the last batch into decisions.tsv; lines that are not in the answer belong to nobody of ours."""
    batch, persons, got = {r[1]: r[0] for r in read_rows(BATCH, 2)}, load_persons(), {}
    chunk = ''
    for ln in open(a.answer, encoding='utf-8') if a.answer != '-' else sys.stdin:
        if not ln.strip():
            continue
        where, speaker, note = (ln.split(None, 2) + ['', ''])[:3]
        chunk = where.rsplit(':', 1)[0] or chunk
        for n in where.rsplit(':', 1)[1].split(','):
            at = '%s:%s' % (chunk, n)
            if at not in batch:
                sys.exit('이번 묶음에 없는 줄: ' + at)
            who = ('?', '', '') if speaker == '?' else person_of(persons, speaker)
            if not who or who[0] == '?' and speaker != '?':
                sys.exit('persons.tsv 에 없는 화자: ' + speaker)
            got[at] = (who[0], who[1], '' if speaker == '?' else speaker, '', note.strip(), at)
    old = [r for r in read_rows(DECISIONS, 7) if r[0] != 'guid']
    write_rows(DECISIONS, [DECIDED] + old + [(g,) + got.get(at, ('none', '', '', '', '', at)) for at, g in batch.items()])
    os.remove(BATCH)
    print('%d줄 가운데 대상 %d줄' % (len(batch), len(got)), collections.Counter(x[2] or x[0] for x in got.values()).most_common())


# ---------------------------------------------------------------- merge

def scope_of(text, verdicts):
    """mixed = someone else's words or narration outside {n}…{/n} next to this person's speech"""
    if any(v and v.scope == 'mixed' for v in verdicts):
        return 'mixed'
    t = re.sub(r'\{[^{}]*\}|<[^<>]*>', '', NARR.sub('', text)).replace('\\n', ' ')
    rest = re.sub(r'"[^"]*("|$)|“[^”]*(”|$)', '', t)
    return 'mixed' if QUOTE.search(t) and re.search(r'\w', rest) else 'solo'


def load_persons():
    """[(group, pattern of the English name, Korean name, speaker name)]; group none = sounds like ours but is not"""
    return [(r[0], re.compile(r[1], re.I), r[2], r[3]) for r in read_rows(os.path.join(V, 'persons.tsv'), 4)]


def person_of(persons, name, group=None):
    """-> (group, Korean name, speaker name), None for nobody of ours. `group` is what a reader answered with the name."""
    if group == '':
        return None
    for g, rx, person, speaker in persons:
        if group in (None, g) and rx.search(name):
            return None if g == 'none' else (g, person, speaker)
    return ('?', name, '') if group or NAME.search(name) else None                  # belongs into persons.tsv


def short(path):
    return path.split('Blueprints/')[-1].rsplit('/', 1)[0]


def merge(a):
    lines, eng, persons = load(a.targets), load_index(), load_persons()
    one, two = read_step('first'), read_step('second')
    decided = {r[0]: r for r in read_rows(DECISIONS, 7) if r[0] != 'guid'}
    found, review, count = [], [], collections.Counter()
    for r in {x.guid: x for x in lines}.values():       # an updated line is in two chunks; the later one counts
        if r.guid in decided:
            _, group, person, speaker, scope, note = decided[r.guid][:6]
            count['애매 (넣지 않음)' if group == '?' else '읽고 정함'] += 1
            if group in GROUPS:
                found.append((r.guid, group, person, speaker, scope or scope_of(r.text, ()), short(r.path), note))
            continue
        if not judged(r):
            continue
        x, y, i = one.get(r.guid), two.get(r.guid), eng.get(r.guid, NOTHING)
        readers, game = [person_of(persons, v.person, v.group) for v in (x, y) if v], [person_of(persons, u) for u in units(i)]
        if not any(readers + game):
            continue
        # the unit that the game sets for this very line is enough; two readings have to name the same person.
        # In both cases nobody may name someone else, and neither reader may be guessing
        votes = [p and p[:2] for p in readers + (game if told(i) else [])]
        if (told(i) or len(readers) > 1) and len(set(votes)) == 1 and votes[0] and votes[0][0] in GROUPS \
                and 'maybe' not in [v.sure for v in (x, y) if v]:
            count['게임이 정함' if told(i) else '두 판정 일치'] += 1
            group, person, speaker = (readers + game)[0]
            same = [u.split(' "')[0] for u, p in zip(units(i), game) if p and p[:2] == votes[0]]
            speaker = next((u for u in same if NAMED.get(u) == group), speaker)     # the speaker name of the game, if the editions know it
            found.append((r.guid, group, person, speaker, scope_of(r.text, (x, y)), short(r.path), ''))
        else:
            count['못 정함'] += 1
            review.append((r, x, y, i))
    keep = [r[:7] for r in read_rows(UNNAMED, 7) if r[0] != 'guid' and r[0] not in {x.guid for x in lines}]
    if not a.dry_run:
        write_rows(UNNAMED, [HEAD] + keep + found)
    with open(os.path.join(RUN, 'review.txt'), 'w', encoding='utf-8') as f:
        for r, x, y, i in review:
            f.write('%s:%d %s\n  1차 %s\n  2차 %s\n  게임 %s %s %s\n  %s\n' % (r.chunk, r.no, r.guid, tuple(x) if x else '-', tuple(y) if y else '-',
                                                                       i.how, i.shown, i.memo, r.text))
    print(dict(count), '| lines.tsv 에 %d줄 (그 밖의 청크 %d줄은 그대로)' % (len(found), len(keep)))
    print(collections.Counter((x[1], x[2]) for x in found).most_common())
    if review:
        print('못 정한 줄 %d개는 run/review.txt 를 읽고 decisions.tsv 에 적은 뒤 다시 merge 한다' % len(review))


# ---------------------------------------------------------------- looking at lines

def around(r, rows, eng, n):
    """The line with its neighbours in the conversation."""
    b = next(b for b in blocks_of(rows, eng) if r in b.rows)
    k = b.rows.index(r)
    print('\n## %s:%d  %s  (%s)' % (r.chunk, r.no, b.title, r.scene))
    for x in b.rows[max(0, k - n):k + n + 1]:
        i = eng.get(x.guid, NOTHING)
        unit = ' [%s %s%s]' % (i.how, i.shown, ' / ' + i.memo if i.memo else '') if x.speaker in '?-' and (i.shown or i.memo) else ''
        print('%s %4d %s%s: %s' % ('>>' if x is r else '  ', x.no, x.speaker, unit, x.text if x is r else x.text[:260]))


def show(a):
    want = [t.rsplit(':', 1) for t in a.targets]
    eng = load_index()
    groups = {c.rsplit('-', 1)[0] for c, _ in want}
    scenes = scenes_of(load(sorted(groups)))
    at = {(r.chunk, r.no): (r, rows) for rows in scenes.values() for r in rows}
    for c, n in want:
        around(*at[c, int(n)], eng, a.context)


def sample(a):
    lines, eng = load(a.targets), load_index()
    listed = {r[0]: r for r in read_rows(UNNAMED, 7)}
    seen = set(read_step('first')) | set(read_step('second')) | set(listed) | {r[0] for r in read_rows(DECISIONS, 7)}
    pool = []
    for rows in scenes_of(lines).values():
        if a.kind == 'found':
            pool += [(r, rows) for r in rows if r.guid in listed]
        elif bool(reasons(rows, eng)) == (a.kind == 'unread'):
            pool += [(r, rows) for r in rows if judged(r) and r.guid not in seen]
    print('%d줄 가운데 %d줄' % (len(pool), min(a.n, len(pool))))
    for r, rows in random.Random(a.seed).sample(pool, min(a.n, len(pool))):
        around(r, rows, eng, a.context)
        if r.guid in listed:
            print('   => ' + ' · '.join(listed[r.guid][1:5] + [listed[r.guid][6]]))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('index')
    p.add_argument('blueprints')
    p.add_argument('strings', nargs='+', help='Strings 폴더. 여러 개면 뒤의 것이 이긴다')
    p.add_argument('--bundles', help='게임의 Bundles 폴더. 눌러서 시작하는 대화의 유닛까지 찾는다 (UnityPy 필요)')
    p.set_defaults(func=index)
    for name, func in (('first', first), ('second', second)):
        p = sub.add_parser(name)
        p.add_argument('targets', nargs='*')
        p.add_argument('--jobs', type=int, default=4)
        p.add_argument('--global-max', type=int, default=6, help='이 서버에서 함께 도는 codex exec 수')
        p.add_argument('--stop-at-pct', type=float, default=85, help='아스트라 주간 한도가 이만큼 차면 새로 시작하지 않는다')
        p.add_argument('--model', default='gpt-6-astra')
        p.add_argument('--effort', default='medium')
        p.add_argument('--timeout', type=int, default=1800)
        p.add_argument('--max', type=int, default=0, help='이만큼만 돌려 본다')
        p.add_argument('--dry-run', action='store_true')
        p.set_defaults(func=func)
    p = sub.add_parser('read')
    p.add_argument('targets', nargs='*')
    p.add_argument('-n', type=int, default=200)
    p.add_argument('--width', type=int, default=200, help='줄마다 보여 줄 글자 수')
    p.set_defaults(func=read)
    p = sub.add_parser('settle')
    p.add_argument('answer', help='"청크:줄,줄 화자이름 비고" 꼴의 파일. 화자 이름이 ? 이면 애매. - 이면 표준 입력')
    p.set_defaults(func=settle)
    p = sub.add_parser('merge')
    p.add_argument('targets', nargs='*')
    p.add_argument('--dry-run', action='store_true')
    p.set_defaults(func=merge)
    p = sub.add_parser('sample')
    p.add_argument('kind', choices=('found', 'rest', 'unread'), help='rest: 고르지 않은 장면, unread: 고른 장면에서 읽히지 않은 줄')
    p.add_argument('targets', nargs='*')
    p.add_argument('-n', type=int, default=40)
    p.add_argument('--seed', type=int, default=50)
    p.add_argument('-C', '--context', type=int, default=3)
    p.set_defaults(func=sample)
    p = sub.add_parser('show')
    p.add_argument('targets', nargs='+')
    p.add_argument('-C', '--context', type=int, default=6)
    p.set_defaults(func=show)
    a = ap.parse_args()
    a.func(a)


if __name__ == '__main__':
    main()
