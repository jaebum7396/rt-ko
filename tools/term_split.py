#!/usr/bin/env python3
"""term_split.py - 영어 이름 하나가 한국어 여러 표기로 갈린 곳을 센다 (RTKO-46).

  term_split.py [--out FILE] [--min 5] [--all] [--root DIR]   전체 검사. 갈림이 있으면 exit 1
  term_split.py --show TERM [TERM ...]                        이름 하나를 표기별로, 줄 자리(청크:번호)까지 보여 준다

보는 것 넷:
  1 낱말  용어집(glossary/*.tsv)의 고유명사, 문장 가운데서 대문자로 5번 넘게 나오는 영어 낱말 · 구절, 그리고
          한국어로 소리를 따라 적은 소문자 낱말(mon-keigh, shuttle …).
          그 영어가 있는 줄에만 유난히 자주 나오는 한국어를 으뜸 표기로 잡고, 으뜸 표기가 없는 줄에서 둘째 · 셋째
          표기를 같은 방법으로 찾는다. 영어와 소리가 맞거나 으뜸 표기와 닮은 것은 한 줄만 있어도 잡는다("소리").
          소리가 다른 것은 세 줄부터 잡는다("뜻": 쉬운 낱말이 문맥에 따라 달리 옮겨진 것이 섞여 있어 참고만 한다).
  2 이름표 영어가 같은 이름표(아이템 · 기술 · 유닛 · 장소)인데 한국어 이름표가 서로 다른 것.
  3 본문  이름표의 이름이 본문(대사 · 설명)에서 이름표와 다르게 불리는 것.
  4 빠짐  열 줄 가운데 아홉 줄 넘게 한 표기로 옮긴 이름인데 그 표기가 없는 몇 줄. 줄에 하나뿐인 다른 표기는
          여기서만 보인다(대아귀가 한 줄에서만 "아가리"인 것). 대명사로 옮긴 줄도 섞여 있다.
화면에는 소리 · 이름표만 찍고 이 둘이 0이면 exit 0이다. 나머지는 --all이나 --out으로 본다.

까닭이 있어 갈린 것은 glossary/split_ok.tsv (영어, 허용하는 표기 '/'로, 까닭)에 적는다. 거기 적힌 표기는 세지 않는다.
같은 GUID가 여러 청크에 있으면 게임에 들어가는 나중 묶음의 번역만 본다 (build.py와 같다).
Python 3.8, 표준 라이브러리만. 전체 검사가 1분 안에 끝난다.
"""
import argparse
import array
import collections
import gc
import glob
import os
import re
import sys
import time

from groups import family_order

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GLOSSARIES = ('setting', 'system', 'system.w1', 'dlc4', 'dlc4.w1', 'terms.override')
NAME = re.compile(r'(DisplayName|_Title|Name_String|_name_(?:[Ii]tem_)?String|\.Name\.json|LocalizedName)')
TAG = re.compile(r'\{(?:mf|rt_mf|nc)\|([^{}|]*)\|([^{}|]*)\}|\{[^{}]*\}|<[^<>]*>|\\n')
EWORD = re.compile(r"[A-Za-z0-9]+(?:['\u2019\-][A-Za-z0-9]+)*")
POSS = re.compile(r"['\u2019]s$|['\u2019]$")
SENT = re.compile(r'(?:^|[.!?:"\u201c\u201d\u2026\u2014\[(]|\.\.\.)\s*["\u201c\'\u2018(\[]*$')
LINK = {'of', 'the', 'von', 'van', 'de', 'af', 'ap', 'and', 'in', 'for', 'to', 'on'}
KWORD = re.compile(r"[가-힣A-Za-z0-9]+(?:[\-'][가-힣A-Za-z0-9]+)*")
JOSA = sorted(set('''은 는 이 가 을 를 와 과 의 에 에서 에게 에게서 께 께서 께서는 로 으로 로서 으로서 로써 으로써 도 만 까지 부터
조차 마저 처럼 보다 라고 이라고 라는 이라는 이다 다 입니다 이여 여 아 야 이나 나 이든 든 이며 며 이자 자 이란 란 에는 에도 에서는
에서도 에게는 에게도 로는 으로는 로도 으로도 와는 과는 만은 만이 만을 까지는 까지도 이었다 였다 인 일 이고 고 이라 라 이라면 라면
이라도 라도 이지만 지만 이요 요 이오 오 이지 지 였습니다 이었습니다 입니까 이군 군 이네 네 이야 이시여 시여 이니 니 이든지 든지
이랑 랑 하고 한테 한테서 마다 밖에 뿐 뿐만 뿐이다 뿐입니다 대로 같은 같이 님 님이 님은 님을 님의 님께 님께서 들 들이 들은 들을 들의
들에게 들과 들도 들이다 들입니다 씨 호 호는 호가 호의 호를 호에'''.split()), key=len, reverse=True)
COMMON = set('''A An The And Or But If Of In On At To For With By From As Is Be Are Was Were This That These Those It Its He Him His She
Her Hers They Them Their You Your We Our Us I Me My Mine Up Down Out Over Under All Any Some One Two Three More Most No Not Yes What
Who Why How When Where Which There Here Now Then So Such Very Well Oh Ah Perhaps Even Every Each Do Does Did Have Has Had Will Would
Can Could Should Shall May Might Must Only Didn't Don't Doesn't Isn't Aren't Wasn't Won't Can't I'm I'll I've You're We're Let Get Go Come See Say Look Take Give Make Tell Ask Lie Mr Sir Lord Lady Captain Master Mistress'''.split())

Row = collections.namedtuple('Row', 'chunk n guid path speaker en ko')


# ---------------------------------------------------------------- 읽기

def plain(s):
    def sub(m):
        if m.group(1) is not None:
            return ' %s / %s ' % (m.group(1), m.group(2))
        return '' if m.group(0)[0] in '{<' else ' '
    return TAG.sub(sub, s)


def tsv(path, cols):
    if os.path.exists(path):
        with open(path, encoding='utf-8') as f:
            for ln in f:
                if ln.strip() and not ln.startswith('#'):
                    p = ln.rstrip('\n').split('\t', cols - 1)
                    if len(p) == cols:
                        yield p


def load_rows(root):
    """게임에 들어가는 줄 하나씩 (같은 GUID는 나중 묶음)."""
    def order(keys):
        return family_order(os.path.basename(os.path.dirname(keys))), keys
    rows = collections.OrderedDict()
    for keys in sorted(glob.glob(os.path.join(root, 'work', 'chunks', '*', '*.keys.tsv')), key=order):
        grp, cid = os.path.basename(os.path.dirname(keys)), os.path.basename(keys)[:-len('.keys.tsv')]
        src = {p[0]: p[1:] for p in tsv(os.path.join(root, 'work', 'chunks', grp, cid + '.src.tsv'), 3)}
        out = {p[0]: p[1] for p in tsv(os.path.join(root, 'work', 'out', grp, cid + '.tsv'), 2)}
        for n, guid, path in tsv(keys, 3):
            if n in src and n in out:
                rows[guid] = Row(cid, int(n), guid, path, src[n][0], src[n][1], out[n])
    return list(rows.values())


def load_glossary(root):
    terms = collections.OrderedDict()
    for name in GLOSSARIES:
        for p in tsv(os.path.join(root, 'glossary', name + '.tsv'), 3):
            if p[0] != 'english':
                v = terms.setdefault(p[0].strip(), [])
                v.extend(x.strip() for x in p[1].split('/') if x.strip() and x.strip() not in v)
    return terms


def load_ok(root):
    ok = {}
    for p in tsv(os.path.join(root, 'glossary', 'split_ok.tsv'), 3):
        if p[0] != 'english':
            ok.setdefault(p[0].strip(), []).extend(x.strip().replace(' ', '') for x in p[1].split('/') if x.strip())
    return ok


# ---------------------------------------------------------------- 소리 비교

ECLASS = {}
for cls, chars in (('K', 'kgcqx'), ('T', 'td'), ('P', 'pbfv'), ('S', 'szj'), ('N', 'n'), ('M', 'm'), ('L', 'rl'), ('H', 'h')):
    for ch in chars:
        ECLASS[ch] = cls
CHO = 'KKNTTLMPPSS SSSKTPH'
JONG = ' KKKNNNTLKMPLLPLMPPTTNSSKTPH'


def eskel(word):
    """영어 낱말의 자음 뼈대 (Solomorne -> SLMLN)."""
    w = word.lower().replace('ch', 's').replace('sh', 's').replace('th', 's').replace('ph', 'p').replace('ck', 'k').replace('qu', 'k')
    out = []
    for ch in w:
        c = ECLASS.get(ch)
        if c and (not out or out[-1] != c):
            out.append(c)
    return ''.join(out)


_kskel = {}


def kskel(word):
    s = _kskel.get(word)
    if s is None:
        out = []
        for ch in word:
            c = ord(ch) - 0xAC00
            if 0 <= c < 11172:
                for x in (CHO[c // 588], JONG[c % 28]):
                    if x != ' ' and (not out or out[-1] != x):
                        out.append(x)
        s = _kskel[word] = ''.join(out)
    return s


_lcs = {}


def lcs(a, b):
    if (a, b) in _lcs:
        return _lcs[a, b]
    prev = [0] * (len(b) + 1)
    for x in a:
        cur = [0]
        for j, y in enumerate(b, 1):
            cur.append(prev[j - 1] + 1 if x == y else max(prev[j], cur[-1]))
        prev = cur
    r = _lcs[a, b] = prev[-1] / float(max(len(a), len(b), 1))
    return r


def sounds(eng, ko):
    """영어와 한국어의 소리가 맞는 정도 0~1 (자음 뼈대의 가장 긴 공통 부분)."""
    a, b = eskel(eng), kskel(ko)
    return lcs(a, b) if len(a) >= 2 and len(b) >= 2 else 0.0


_jamo = {}


def jamo(s):
    j = _jamo.get(s)
    if j is None:
        out = []
        for ch in s:
            c = ord(ch) - 0xAC00
            if 0 <= c < 11172:
                out += [c // 588, 100 + c % 588 // 28]
                if c % 28:
                    out.append(200 + c % 28)
            elif ch != ' ':
                out.append(ord(ch))
        j = _jamo[s] = (out, frozenset(out))
    return j


def alike(a, b, need=0.6):
    """두 한국어 표기가 닮은 정도 (자모 편집 거리). 못 미칠 것이 뻔하면 0."""
    (x, sx), (y, sy) = jamo(a), jamo(b)
    if not x or not y or min(len(x), len(y)) < need * max(len(x), len(y)) or len(sx & sy) < 0.5 * min(len(sx), len(sy)):
        return 0.0
    prev = list(range(len(y) + 1))
    for i, p in enumerate(x, 1):
        cur = [i]
        for j, q in enumerate(y, 1):
            cur.append(min(prev[j] + 1, cur[-1] + 1, prev[j - 1] + (p != q)))
        prev = cur
    return 1 - prev[-1] / float(max(len(x), len(y)))


# ---------------------------------------------------------------- 색인

class Index(object):
    def __init__(self, rows):
        self.rows = rows
        self.en = [plain(r.en) for r in rows]
        self.ko = [plain(r.ko) for r in rows]
        self.flat = [k.replace(' ', '') for k in self.ko]
        self.vocab, self.words = {}, []
        self.feats, self.df = [], collections.Counter()
        self._stems = {}
        self.index_korean()
        self.post, self.mid, self.low = collections.defaultdict(set), collections.Counter(), collections.Counter()
        self.lpost = collections.defaultdict(set)    # 소문자 낱말
        self.index_english()

    def vid(self, s):
        i = self.vocab.get(s)
        if i is None:
            i = self.vocab[s] = len(self.words)
            self.words.append(s)
        return i

    def stems(self, t):
        """어절에서 조사를 떼어 본 꼴들 (어절 자체 포함)."""
        s = self._stems.get(t)
        if s is None:
            s = [t]
            for j in JOSA:
                if t.endswith(j) and len(t) > len(j):
                    s.append(t[:-len(j)])
            s = self._stems[t] = tuple(dict.fromkeys(s))
        return s

    def index_korean(self):
        vid, stems = self.vid, self.stems
        for k in self.ko:
            f, prev = set(), None
            for t in KWORD.findall(k):
                ss = stems(t)
                for s in ss:
                    if len(s) >= 2:
                        f.add(vid(s))
                    if prev:
                        f.add(vid(prev + ' ' + s))
                prev = t
            self.feats.append(array.array('I', f))
            self.df.update(f)

    def index_english(self):
        post = self.post
        for i, e in enumerate(self.en):
            ms = list(EWORD.finditer(e))
            j = 0
            while j < len(ms):
                w = ms[j].group()
                if not self.proper(w):
                    if w.islower():
                        self.low[w] += 1
                        if len(w) >= 4:
                            self.lpost[POSS.sub('', w)].add(i)
                    j += 1
                    continue
                k = last = j
                while k + 1 < len(ms) and k - j < 6 and e[ms[k].end():ms[k + 1].start()] == ' ':
                    nx = ms[k + 1].group()
                    if self.proper(nx):
                        last = k + 1
                    elif nx not in LINK or POSS.search(ms[k].group()) and nx not in ('of', 'the'):
                        break
                    k += 1
                run = [m.group() for m in ms[j:last + 1]]
                for a in range(len(run)):
                    if not self.proper(run[a]):
                        if run[a].islower():
                            self.low[run[a]] += 1
                        continue
                    one = POSS.sub('', run[a])
                    post[one].add(i)
                    if not SENT.search(e[:ms[j + a].start()]):
                        self.mid[one] += 1
                    for b in range(a + 1, len(run)):
                        if self.proper(run[b]):
                            post[POSS.sub('', ' '.join(run[a:b + 1]))].add(i)
                j = last + 1

    @staticmethod
    def proper(w):
        return w[:1].isupper() and not (len(w) > 1 and w.isupper())


# ---------------------------------------------------------------- 갈림 찾기

def candidates(ix, glossary, least):
    """검사할 영어 이름들."""
    out = set()
    for t, rows in ix.post.items():
        words = t.split()
        if words[0] in COMMON and (len(words) == 1 or words[0] in ('The', 'A', 'An', 'And', 'But', 'If', 'In', 'For', 'To', 'Oh', 'Yes', 'No', 'So',
                                                                  'Your', 'My', 'Our', 'Their', 'His', 'Her', 'This', 'That', 'What', 'Let', 'Only', "Didn't", "Don't",
                                                                  'When', 'As', 'By', 'Forget')):
            if t not in glossary:
                continue
        if t in glossary:
            if len(rows) >= 2:
                out.add(t)
        elif len(rows) >= least and (len(words) > 1 or ix.mid[t] >= least and ix.mid[t] >= ix.low[t.lower()]):
            out.add(t)
    return out


def lower_words(ix, least, most=3000):
    """소리를 따라 적은 한국어가 짝인 소문자 낱말. 대문자로 쓴 줄(문장 첫머리)도 같이 센다."""
    out = {}
    for w, rows in ix.lpost.items():
        size = len(eskel(w))
        if not least <= len(rows) <= most or size < 2:
            continue
        rows = rows | ix.post.get(w[0].upper() + w[1:], set())
        cnt, part = collections.Counter(), some(sorted(rows), 300)
        for i in part:
            cnt.update(ix.feats[i])
        n, times = len(part), len(rows) / float(len(part))
        for f, c in cnt.items():
            if c * 5 >= n and c * times * 2 >= ix.df[f] and size * 3 <= len(kskel(ix.words[f])) * 4 <= size * 6 and sounds(w, ix.words[f]) >= 0.75:
                out[w] = rows
                break
    return out


def some(rows, most):
    """많으면 고르게 덜어 낸 줄 (으뜸 표기는 표본만 봐도 같다)."""
    return rows if len(rows) <= most else rows[::len(rows) // most + 1]


def primary(ix, rows, glossary_ko):
    """그 영어가 있는 줄에 유난히 자주 나오는 한국어 (표기, 줄 수). 용어집 표기가 절반 넘게 맞으면 그것."""
    rows = list(rows)
    best, n = None, len(rows)
    for v in glossary_ko:
        c = sum(v.replace(' ', '') in ix.flat[i] for i in rows)
        if c * 2 >= n and (best is None or c > best[1]):
            best = (v, c)
    if best:
        return best
    cnt, part = collections.Counter(), some(sorted(rows), 300)
    for i in part:
        cnt.update(ix.feats[i])
    top, n = [], len(part)
    for f, c in cnt.items():
        if c * 8 >= n:
            top.append((c * c * c * len(rows) / (float(ix.df[f]) * n * n * n), c, ix.words[f]))
    if not top:
        return None
    top.sort(key=lambda x: (-x[0], len(x[2])))
    score, c, word = top[0]
    if score < 0.05:
        return None
    for s, c2, w in top[:12]:                    # 조사가 붙은 꼴이 뽑혔으면 줄기로
        if w != word and word.startswith(w) and word[len(w):] in JOSA and c2 >= c:
            word, c = w, c2
    return word, sum(word.replace(' ', '') in ix.flat[i] for i in rows)


def bare(ix, s):
    """낱말마다 조사를 뗀 꼴 ("카발의 아콘"과 "카발 아콘의"는 같은 표기)."""
    return ''.join(min((x for x in ix.stems(w) if len(x) > 1), key=len, default=w) for w in s.split())


def variants(ix, term, rows, first, by_row, prim, ok):
    """으뜸 표기가 없는 줄에서 다른 표기를 차례로 찾는다 -> ([(표기, [줄]…)], 남은 줄)."""
    flat = ix.flat
    done = [first.replace(' ', '')] + ok
    rest = [i for i in rows if not any(d in flat[i] for d in done)]
    found, n = [], len(rows)
    eng = term.replace(' of ', ' ').replace(' the ', ' ')
    lower = eng.islower()
    ek = eskel(eng)
    by_sound = sounds(eng, first) >= (0.75 if lower else 0.6) and not (lower and ' ' in first and '-' not in eng)
    head, bone = first.split()[0], bare(ix, first)
    letters = set(first.replace(' ', ''))
    long = not lower and len(letters) >= 5        # 뜻으로 옮긴 긴 이름은 한두 글자만 다른 것을 찾는다
    if len(first.split()) == 1:                   # "한이"(한 + 이)처럼 줄기가 한 글자면 머리글자로 견준다
        stem = min(ix.stems(first), key=len)
        head = stem if len(stem) == 1 else ''
    while rest and len(found) < 8:
        cnt = collections.Counter()
        for i in rest:
            cnt.update(ix.feats[i])
        cand = []
        for f, c in cnt.items():
            df = ix.df[f]
            if c * 10 < df * 3:
                continue
            w = ix.words[f]
            if first in w:
                continue
            p = c / float(df)
            near = 0.0
            if len(w) <= len(first) + 3 and w.count(' ') <= first.count(' '):
                same = head and w.startswith(head) or lower and w[:2] == first[:2]    # 뒷말이나 말끝만 다르다
                if not same and (by_sound or long and len(letters.intersection(w)) * 2 >= len(letters)) and bare(ix, w) != bone:
                    near = alike(w, first)
                    if near < 0.65:
                        near = sounds(eng, w) if by_sound and len(ek) >= 3 and abs(len(w) - len(first)) <= 2 and near >= 0.25 else 0.0
                        near = near if near >= 0.8 else 0.0
            if w in first and (not near or lower):
                continue
            if near >= 0.65:
                cand.append((c * p * near * 3, c, w, True))
            elif c >= 3 and p >= 0.6 or c == 2 and c * 10 >= n and p >= 0.8:
                cand.append((c * p, c, w, False))
        cand.sort(key=lambda x: (-x[0], len(x[2]), x[2]))
        pick = None
        for _, c, w, near in cand[:25]:
            key = w.replace(' ', '')
            hit = [i for i in rest if key in flat[i]]
            other = 0                             # 그 줄에 있는 다른 이름의 표기면 갈림이 아니다
            for i in hit:
                for u in by_row[i]:
                    if u != term and u not in term and term not in u and u in prim:
                        q = prim[u].replace(' ', '')
                        if q in key or key in q:
                            other += 1
                            break
            if hit and other * 2 <= len(hit):
                pick = (w, hit, near)
                break
        if not pick:
            break
        found.append(pick)
        key = pick[0].replace(' ', '')
        rest = [i for i in rest if key not in flat[i]]
    return found, rest


def check_terms(ix, glossary, ok, least):
    post = {t: ix.post[t] for t in candidates(ix, glossary, least)}
    for t, rows in lower_words(ix, least).items():
        post.setdefault(t, rows)
    prim, by_row = {}, collections.defaultdict(list)
    count = {}
    for t in post:
        p = primary(ix, post[t], glossary.get(t, []))
        if p:
            prim[t], count[t] = p
            for i in post[t]:
                by_row[i].append(t)
    out = []
    for t in sorted(prim):
        rows = sorted(post[t])
        if count[t] == len(rows):
            continue
        found, rest = variants(ix, t, rows, prim[t], by_row, prim, ok.get(t, []))
        if found:
            out.append((t, len(rows), prim[t], count[t], found, rest))
    out.sort(key=lambda x: (-max(near for _, _, near in x[4]), -sum(len(h) for _, h, _ in x[4]), x[0]))
    return out, {t: (post[t], prim[t]) for t in prim}


def check_labels(ix, ok):
    """영어가 같은 이름표의 한국어 이름표가 둘 이상인 것."""
    labels = collections.defaultdict(lambda: collections.defaultdict(list))
    for i, r in enumerate(ix.rows):
        if NAME.search(r.path) and len(r.en) <= 60 and ix.ko[i].strip():
            labels[' '.join(ix.en[i].split()).lower()][' '.join(ix.ko[i].split())].append(i)
    out = []
    for en, kos in labels.items():
        allowed = ok.get(en, []) or next((v for k, v in ok.items() if k.lower() == en), [])
        left = {k: v for k, v in kos.items() if k.replace(' ', '') not in allowed}
        if len({k.replace(' ', '') for k in left}) > 1 or (left and len(left) < len(kos)):
            out.append((en, sorted(kos.items(), key=lambda kv: -len(kv[1]))))
    out.sort(key=lambda x: (-sum(len(v) for _, v in x[1]), x[0]))
    return out, labels


def check_missing(ix, glossary, ok, terms):
    """거의 늘 한 표기로 옮긴 이름인데 그 표기가 없는 몇 줄."""
    out = []
    for t, (rows, first) in terms.items():
        if t.islower() or len(rows) < 8 or not (t in glossary or sounds(t, first) >= 0.6):
            continue
        keys = [first.replace(' ', '')] + [k.replace(' ', '') for k in glossary.get(t, [])] + ok.get(t, [])
        left = [i for i in rows if not any(k in ix.flat[i] for k in keys)]
        if left and len(left) <= 8 and len(left) * 10 <= len(rows):
            out.append((t, len(rows), first, left))
    out.sort(key=lambda x: (len(x[3]) / float(x[1]), x[0]))
    return out


def check_body(ix, labels, glossary, ok):
    """이름표의 이름이 본문에서 다르게 불리는 것."""
    by_en = {}
    for i, r in enumerate(ix.rows):
        if NAME.search(r.path):
            by_en.setdefault(' '.join(ix.en[i].split()), set()).add(i)
    out = []
    for en, own in by_en.items():
        words = en.split()
        if en not in ix.post or len(words) == 1 and (ix.mid[en] < 3 or ix.mid[en] < 3 * ix.low[en.lower()]):
            continue
        kos = {k.replace(' ', '') for k in labels[en.lower()]} | {k.replace(' ', '') for k in glossary.get(en, [])} | set(ok.get(en, []))
        body = [i for i in ix.post[en] if i not in own and not NAME.search(ix.rows[i].path)]
        miss = [i for i in body if not any(k in ix.flat[i] for k in kos)]
        if miss:
            out.append((en, ' / '.join(sorted(labels[en.lower()])), len(body), miss))
    out.sort(key=lambda x: (-len(x[3]), x[0]))
    return out


# ---------------------------------------------------------------- 보여 주기

def where(ix, hits, k=3):
    return ' '.join('%s:%d' % (ix.rows[i].chunk, ix.rows[i].n) for i in hits[:k])


def show(ix, glossary, ok, names):
    for t in names:
        rows = sorted(ix.post.get(t, set()) | ix.lpost.get(t, set()) | (ix.post.get(t[0].upper() + t[1:], set()) if t.islower() else set()))
        p = primary(ix, rows, glossary.get(t, [])) if rows else None
        if not p:
            print('%s: 줄 %d, 으뜸 표기를 못 찾음' % (t, len(rows)))
            continue
        found, rest = variants(ix, t, rows, p[0], collections.defaultdict(list), {}, [])
        print('%s: 줄 %d · 으뜸 %s %d · 용어집 %s' % (t, len(rows), p[0], p[1], '/'.join(glossary.get(t, [])) or '없음'))
        for w, hit, near in found:
            print('  %s %d%s  %s' % (w, len(hit), ' (소리)' if near else '', where(ix, hit, 8)))
        if rest:
            print('  표기를 못 찾은 줄 %d  %s' % (len(rest), where(ix, rest, 8)))


def main():
    ap = argparse.ArgumentParser(add_help=True, description='영어 이름 하나가 한국어 여러 표기로 갈린 곳을 센다')
    ap.add_argument('--root', default=ROOT)
    ap.add_argument('--out', help='전체 결과를 TSV로 (갈래, 영어, 줄 수, 표기와 줄 수, 남은 줄, 자리)')
    ap.add_argument('--min', type=int, default=5, help='용어집에 없는 대문자 낱말을 검사할 최소 줄 수')
    ap.add_argument('--all', action='store_true', help='뜻이 다른 갈림(소리가 안 맞는 것)과 본문 갈림도 화면에 다 찍는다')
    ap.add_argument('--show', nargs='+', metavar='TERM')
    a = ap.parse_args()
    t0 = time.time()
    gc.disable()                                  # 큰 색인을 한 번 만들고 끝나므로 쓰레기 모으기가 시간만 든다
    ix = Index(load_rows(a.root))
    glossary, ok = load_glossary(a.root), load_ok(a.root)
    if a.show:
        show(ix, glossary, ok, a.show)
        return 0
    splits, terms = check_terms(ix, glossary, ok, a.min)
    labels, table = check_labels(ix, ok)
    body = check_body(ix, table, glossary, ok)
    seen = {t for t, _, _, _, _, _ in splits}
    missing = check_missing(ix, glossary, ok, {t: v for t, v in terms.items() if t not in seen})
    lines = []
    for t, n, first, c, found, rest in splits:
        kind = '소리' if any(near for _, _, near in found) else '뜻'
        lines.append((kind, t, n, ' · '.join(['%s %d' % (first, c)] + ['%s %d%s' % (w, len(h), '~' if near else '') for w, h, near in found]),
                      len(rest), ' | '.join(where(ix, h) for _, h, _ in found)))
    for en, kos in labels:
        lines.append(('이름표', en, sum(len(v) for _, v in kos), ' · '.join('%s %d' % (k, len(v)) for k, v in kos), 0,
                      ' | '.join(where(ix, v, 2) for _, v in kos)))
    for en, ko, n, miss in body:
        lines.append(('본문', en, n, '%s %d' % (ko, n - len(miss)), len(miss), where(ix, miss, 5)))
    for t, n, first, left in missing:
        lines.append(('빠짐', t, n, '%s %d' % (first, n - len(left)), len(left), where(ix, left, 8)))
    if a.out:
        with open(a.out, 'w', encoding='utf-8') as f:
            f.write('kind\tenglish\tlines\tkorean\tleft\twhere\n')
            f.writelines('\t'.join(str(x) for x in r) + '\n' for r in lines)
    count = collections.Counter(r[0] for r in lines)
    for r in lines:
        if a.all or r[0] in ('소리', '이름표'):
            print('%s  %s (%d줄)  %s%s' % (r[0], r[1], r[2], r[3], '  · 못 찾은 줄 %d' % r[4] if r[4] else ''))
    print('이름 %s개 검사 · 소리 갈림 %d · 뜻 갈림 %d · 이름표 갈림 %d · 본문 갈림 %d · 빠짐 %d · %.0f초'
          % (format(len(terms), ','), count['소리'], count['뜻'], count['이름표'], count['본문'], count['빠짐'], time.time() - t0))
    return 1 if count['소리'] or count['이름표'] else 0


if __name__ == '__main__':
    sys.exit(main())
