"""경상하이고딕판 (RTKO-48): astartes + sororitas + ecclesiarchy lines -> Astra shares -> overlay.tsv.

usage: variant_gyeongsang.py prepare [--base]   put every line without a current result into new shares s001, s002, ...,
                                                or r001, ... if only a part of its standard text has changed since
                                                (--base: named speakers of the base game only, the 1.7.2 update,
                                                DLC 4 and work/variants/speakers/lines.tsv come later)
       variant_gyeongsang.py run [--jobs N] [share...]   run Astra on the shares without a result, check each as it ends
       variant_gyeongsang.py redo               lines that fail the check, and the ones in redo.tsv, into new shares r001, ...
       variant_gyeongsang.py ok GUID...         a reader passes these lines (the first letters of the GUID are enough)
       variant_gyeongsang.py take FILE          lines a reviewer rewrote (GUID TAB text): kept like a second-pass share
       variant_gyeongsang.py collect            merge the results and write overlay.tsv (GUID TAB escaped text) anew:
                                                a change made in overlay.tsv itself is lost, use take
       variant_gyeongsang.py stats              how often curses, call words and endings come up, by person and by scene
       variant_gyeongsang.py sample | page      the sample shares (sample.tsv) and SAMPLE.md

A result counts only while the standard line is the one it was made from: when a line is retranslated, prepare sends it
again (seen.tsv: the standard text each line of overlay.tsv was made from, for variant_sync.py and for a computer without
run/). redo.tsv holds lines a reader sent back (GUID, reason); ok.tsv holds what the checker marks and a reader found right
(GUID, the checker's message). run/ and SAMPLE.md have the English text: never commit them.
Lines that are narration only are not sent: this edition changes speech, so they keep the standard text.
"""
from __future__ import annotations
import collections, concurrent.futures as cf, difflib, os, re, signal, subprocess, sys, threading, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import unify  # noqa: E402
from run_astra import DEFAULT_CODEX_HOME, NODE_BIN  # noqa: E402
from variant_check_gyeongsang import HAO_YO, check, glossary, narration, speech, variants  # noqa: E402
from variant_common import GROUPS, ROOT, W, lines, tags  # noqa: E402
from variant_sync import changed, record, table  # noqa: E402

V = os.path.join(W, 'variants', 'gyeongsang')
RUN = os.path.join(V, 'run')
BRIEF = os.path.join(ROOT, 'tools', 'variant_brief_gyeongsang.md')
REDO, OK = os.path.join(V, 'redo.tsv'), os.path.join(V, 'ok.tsv')
NAMES = unify.load_table()
SHARE = {'s': 80, 'r': 40}   # lines in one share: first pass, second pass
LIMIT = re.compile(r'usage limit|rate limit reached|out of credits', re.I)
ANSWERED = 8       # codex runs the account answers at once; what is above that waits and ends in 429 (see run_astra.py)
TRIES, PAUSE = 20, 60   # a share that ends in 429 is started again after a pause
AGAIN = """## 이 몫은 다시 쓰는 줄이다
`input.tsv`에 열이 둘 더 있다. `before`는 지난번에 쓴 글이고 `why`는 고칠 점이다. `why`에 적힌 곳을 반드시 고친다. 그 문장은 새로 짜도 된다. 멀쩡한 문장은 그대로 두고, 고치면서 위 규칙을 새로 어기지 않는다.

"""


def todo():
    """Lines with something to say, in game order. A quote inside narration counts as speech."""
    for r in lines(tuple(GROUPS), with_unnamed=True):
        if re.search('[가-힣]', re.sub(r'\{[^}]*\}', '', speech(r.korean))) or any('""' in x for x in narration(r.korean)):
            yield r


def sample_ids():
    """[(GUID, part, what the line shows)] in the order of sample.tsv."""
    return [tuple(ln.rstrip('\n').split('\t')[:3]) for ln in open(os.path.join(V, 'sample.tsv'), encoding='utf-8')
            if ln.strip() and not ln.startswith('#')]


def write_share(name, rows, again=None):
    """again: {GUID: (text of last time, what to fix)} for a redo share."""
    d = os.path.join(RUN, name)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, 'input.tsv'), 'w', encoding='utf-8') as f:
        f.write('\t'.join(['id', 'who', 'stage', 'scope', 'english', 'korean'] + (['before', 'why'] if again else [])) + '\n')
        for r in rows:
            f.write('\t'.join((r.id, r.person or r.speaker, r.stage, r.scope, r.english, r.korean) + (again[r.id] if again else ())) + '\n')
    text = open(BRIEF, encoding='utf-8').read()
    if again:
        text = text.replace('## 지킬 것', AGAIN + '## 지킬 것')
    with open(os.path.join(d, 'brief.md'), 'w', encoding='utf-8') as f:
        f.write(text)


def inputs(name):
    """GUID -> the row the share was given."""
    path = os.path.join(RUN, name, 'input.tsv')
    rows = [ln.rstrip('\n').split('\t') for ln in open(path, encoding='utf-8')][1:] if os.path.exists(path) else []
    return {r[0]: r for r in rows}


def shares(kind='sr'):
    """Shares of the full run: s001 ..., then r001 ... (a later result replaces an earlier one)."""
    return [x for k in kind for x in sorted(os.listdir(RUN)) if re.match(k + r'\d{3}$', x)]


def new_shares(kind, rows, again=None):
    first = max([int(x[1:]) for x in shares(kind)] or [0]) + 1
    size = SHARE[kind]
    names = ['%s%03d' % (kind, first + i) for i in range(-(-len(rows) // size))]
    for i, name in enumerate(names):
        write_share(name, rows[i * size:(i + 1) * size], again)
    print('lines', len(rows), 'shares', ' '.join(names) or '-', '|', collections.Counter(r.stage for r in rows).most_common(),
          '| mixed', sum(r.scope == 'mixed' for r in rows))
    return names


def tsv(path):
    got = {}
    if os.path.exists(path):
        for ln in open(path, encoding='utf-8'):
            p = ln.rstrip('\n').split('\t', 1)
            if len(p) == 2:
                got[p[0]] = p[1]
    return got


def sample():
    want = sample_ids()
    by_id = {r.id: r for r in lines(tuple(GROUPS), with_unnamed=True)}
    for part in dict.fromkeys(p for _, p, _ in want):
        rows = [by_id[g] for g, p, _ in want if p == part]
        write_share('sample-' + part, rows)
        print('sample-' + part, len(rows))


def prepare(base=False):
    rows, named = list(todo()), set().union(*GROUPS.values())
    if base:
        rows = [r for r in rows if r.speaker in named and not r.source.startswith('u172')]
    std, waiting, made = {r.id: r for r in rows}, set(), collections.defaultdict(list)   # made: GUID -> [(standard text, our text)]
    for g, text in table('gyeongsang', 'overlay.tsv').items():
        made[g].append((table('gyeongsang', 'seen.tsv').get(g, ''), text))
    for d in shares():
        new = tsv(os.path.join(RUN, d, 'out.tsv'))
        waiting |= {g for g, r in inputs(d).items() if g in std and g not in new and fits(std[g], r[5])}
        for g, r in inputs(d).items():
            if g in new:
                made[g].append((renamed(r[5], r[4]), renamed(new[g], r[4])))
    done, near = set(kept(std)) | set(results(shares(), std)) | waiting, {}
    for r in rows:
        if r.id not in done and made[r.id]:
            alike, _, was, text = max((difflib.SequenceMatcher(None, was, r.korean, autojunk=False).ratio(), i, was, text)
                                      for i, (was, text) in enumerate(made[r.id]))   # as alike: the later one
            if alike >= 0.6:
                near[r.id] = text, '일반판이 바뀌었다(%s). 바뀐 곳만 새 일반판에 맞춰 고치고 나머지는 그대로 둔다' % changed(was, r.korean)
    new_shares('s', [r for r in rows if r.id not in done and r.id not in near])
    new_shares('r', [std[g] for g in near], near)


def keep_narration(text, ko):
    """The new line with the narration of the standard line put back, if the model touched it."""
    if narration(text) != narration(ko) and '""' not in ''.join(narration(ko)):
        parts = re.findall(r'\{n\}.*?\{/n\}', ko, flags=re.S)
        if len(parts) == len(re.findall(r'\{n\}.*?\{/n\}', text, flags=re.S)):
            return re.sub(r'\{n\}.*?\{/n\}', lambda m: parts.pop(0), text, flags=re.S)
    return text


def after(final):
    """Behind a syllable with this final consonant (4 ㄴ, 8 ㄹ) and a space."""
    return '(?<=[%s] )' % ''.join(chr(c) for c in range(0xAC00, 0xD7A4) if (c - 0xAC00) % 28 == final)


# One ending, one spelling: the shares write '-ㄹ 낍니더' also as '-ㄹ 깁니더' and '-ㄹ 겁니더'.
SPELL = [(re.compile(rx), to) for rx, to in (
    (after(8) + r'[깁겁]니(?=[더꺼])', '낍니'), (after(8) + r'[기거]다(?=[,.!?…"]|$)', '끼다'), (after(8) + r'거요(?=[,.!?…"]|$)', '끼요'),
    (r'아니에예(?=[\s,.!?…"]|$)', '아이라예'), (r'이에예(?=[\s,.!?…"]|$)', '이라예'), (r'(?<![가-힣])우찌(?![가-힣])', '우째'), (r'(?<=[가-힣]) 맨치로(?![가-힣])', '맨치로'), (after(4) + r'겁니(?=[더꺼])', '깁니'), (after(4) + r'거다(?=[,.!?…"]|$)', '기다'))]


def spell(text, r):
    """In a mixed line only the polite endings, which nobody but this edition's people use. The two 하오체 speakers
    write '-오' after a vowel, which the shares also spell '-요' (잘 지내요 = 잘 지내오)."""
    out = []
    for part in re.split(r'(\{n\}.*?\{/n\})', text, flags=re.S):
        for rx, to in SPELL if not part.startswith('{n}') else ():
            if r.scope != 'mixed' or '더꺼' in rx.pattern:
                part = rx.sub(to, part)
        if r.stage in ('chaplain', 'claudius') and r.scope != 'mixed' and not part.startswith('{n}'):
            part = HAO_YO.sub(r'\1오', part)
        out.append(part)
    return ''.join(out)


def renamed(text, english):
    """With the names spelled as glossary/unify.tsv has them: a line whose names alone changed since the run keeps its text."""
    return unify.apply(text, english, NAMES)


def fits(r, was):
    """The standard line is the one a text was made from, but for names and narration: those are put right without a new run."""
    now, was = renamed(r.korean, r.english), renamed(was, r.english)
    bare = lambda t: re.sub(r'\{n\}.*?\{/n\}', '{n}', t, flags=re.S)  # noqa: E731
    return now == was or bare(now) == bare(was) and not any('""' in x for x in narration(now) + narration(was))


def results(names, std):
    """GUID -> new text, for the lines whose standard text is still the one the share was given."""
    got = {}
    for d in names:
        new = tsv(os.path.join(RUN, d, 'out.tsv'))
        got.update((g, spell(keep_narration(renamed(new[g], std[g].english), std[g].korean), std[g])) for g, r in inputs(d).items()
                   if g in new and g in std and fits(std[g], r[5]))
    return got


def kept(std):
    """GUID -> text of overlay.tsv, for the lines whose standard text is still the one in seen.tsv: run/ is on one computer only."""
    seen = table('gyeongsang', 'seen.tsv')
    return {g: keep_narration(renamed(t, std[g].english), std[g].korean) for g, t in table('gyeongsang', 'overlay.tsv').items()
            if g in std and fits(std[g], seen.get(g, ''))}


def marks(r, text, terms):
    """What the checker says about a new line, without what a reader has already passed."""
    passed = {ln.rstrip('\n').split('\t')[1] for ln in open(OK, encoding='utf-8') if ln.startswith(r.id)} if os.path.exists(OK) else ()
    return [m for m in check(text, r.korean, r.group, r.scope, r.stage, r.english, terms) if m[2] not in passed]


def ok(ids):
    std = {r.id: r for r in lines(tuple(GROUPS), with_unnamed=True)}
    got, terms = results(shares(), std), glossary()
    with open(OK, 'a', encoding='utf-8') as f:
        for g in (g for g in got if g.startswith(tuple(ids))):
            for _, code, detail in marks(std[g], got[g], terms):
                f.write('%s\t%s\n' % (g, detail))
                print(g[:8], code, detail)


def redo():
    std = {r.id: r for r in lines(tuple(GROUPS), with_unnamed=True)}
    got, terms = results(shares(), std), glossary()
    tried = collections.Counter((g, r[7]) for d in shares('r') for g, r in inputs(d).items())
    asked = {g: why for g, why in tsv(REDO).items() if not tried[g, why]}
    again, left = {}, []
    for g, text in got.items():
        r = std[g]
        why = asked.get(g) or ' / '.join(dict.fromkeys(d if len(d) > 8 else '%s: %s' % (c, d) for _, c, d in marks(r, text, terms)))
        if why and tried[g, why] < 2:
            again[g] = text, why
        elif why:
            left.append(g)
    new_shares('r', [std[g] for g in std if g in again], again)
    print('still marked after two tries (read them):', len(left), *left)


def take(path):
    std = {r.id: r for r in todo()}
    got, new = results(shares(), std), {g: t for g, t in tsv(path).items() if g in std}
    for name in new_shares('r', [std[g] for g in new], {g: (got.get(g, ''), 'review') for g in new}):
        with open(os.path.join(RUN, name, 'out.tsv'), 'w', encoding='utf-8') as f:
            f.writelines('%s\t%s\n' % (g, new[g]) for g in inputs(name))


def run_one(name, stop):
    d = os.path.join(RUN, name)
    if stop.is_set():
        return name, 'skipped', 0
    env = dict(os.environ, CODEX_HOME=DEFAULT_CODEX_HOME, PATH=NODE_BIN + ':' + os.environ.get('PATH', ''))
    t0 = time.time()
    for old in ('out.tsv', 'last.md'):
        if os.path.exists(os.path.join(d, old)):
            os.remove(os.path.join(d, old))
    with open(os.path.join(d, 'brief.md'), 'rb') as bi, open(os.path.join(d, 'events.jsonl'), 'wb') as ev, \
            open(os.path.join(d, 'stderr.log'), 'wb') as er:
        p = subprocess.Popen(['codex', 'exec', '-C', d, '-m', 'gpt-6-astra', '-c', 'model_reasoning_effort="medium"', '--approve-for-me',
                              '--skip-git-repo-check', '--color', 'never', '--json', '-o', os.path.join(d, 'last.md'), '-'],
                             stdin=bi, stdout=ev, stderr=er, env=env, start_new_session=True)
        while p.poll() is None:
            time.sleep(5)
            last = (open(os.path.join(d, 'events.jsonl'), encoding='utf-8', errors='replace').read().rstrip().split('\n') or [''])[-1]
            if '429 Too Many Requests' in last or time.time() - t0 > 3600:  # codex would sit out ten minutes; a new start is sooner
                os.killpg(p.pid, signal.SIGTERM)
                p.wait()
    events = open(os.path.join(d, 'events.jsonl'), encoding='utf-8', errors='replace').read()
    want, got = tsv(os.path.join(d, 'input.tsv')), tsv(os.path.join(d, 'out.tsv'))
    if '"turn.completed"' in events and len(set(want) & set(got)) == len(want) - 1:  # input.tsv has a header row
        return name, 'ok', int(time.time() - t0)
    failed = '\n'.join(x for x in events.split('\n') if '"turn.failed"' in x or '"type":"error"' in x)
    if LIMIT.search(failed):
        stop.set()  # out of quota: start nothing new, never switch models
        return name, 'LIMIT', int(time.time() - t0)
    return name, 'FAIL %d/%d lines' % (len(set(want) & set(got)), len(want) - 1), int(time.time() - t0)


def running(where=''):
    """Codex runs under way on this computer, or only those in a folder."""
    return int(subprocess.run(['pgrep', '-fc', r'^node [^ ]*/codex exec ' + where], stdout=subprocess.PIPE).stdout or 0)


class Room:
    """Lets a share start while the account has room. run/JOBS (a number) changes the number of jobs during a run;
    it counts the shares of every `run` command, so a second one can be started while the first still works."""
    def __init__(self, jobs):
        self.jobs, self.last, self.lock = jobs, 0, threading.Lock()

    def wait(self):
        while True:
            with self.lock:
                path = os.path.join(RUN, 'JOBS')
                jobs = int(open(path).read()) if os.path.exists(path) else self.jobs
                mine = running('-C ' + RUN)
                if time.time() - self.last > 5 and mine < jobs and (mine < 2 or running() < ANSWERED):
                    self.last = time.time()  # the next one waits until this run shows up in pgrep
                    return
            time.sleep(7)


def run(names, jobs):
    names = names or [x for x in sorted(os.listdir(RUN)) if os.path.exists(os.path.join(RUN, x, 'input.tsv'))
                      and not os.path.exists(os.path.join(RUN, x, 'out.tsv'))]
    std, terms = {r.id: r for r in lines(tuple(GROUPS), with_unnamed=True)}, glossary()
    stop, room, bad = threading.Event(), Room(jobs), 0

    def work(name):
        for n in range(TRIES):
            room.wait()
            what, sec = run_one(name, stop)[1:]
            if not what.startswith('FAIL') or stop.is_set():
                break
            print(time.strftime('%H:%M'), name, what, '%ds, try %d' % (sec, n + 1), flush=True)
            time.sleep(PAUSE)
        return name, what, sec

    with cf.ThreadPoolExecutor(32) as ex:
        for f in cf.as_completed([ex.submit(work, n) for n in names]):
            name, what, sec = f.result()
            bad += what != 'ok'
            found = collections.Counter(level + ' ' + code for g, t in results([name], std).items() for level, code, _ in marks(std[g], t, terms))
            print(time.strftime('%H:%M'), name, what, '%ds' % sec, dict(found) or 'clean', flush=True)
    sys.exit(3 if stop.is_set() else 1 if bad else 0)


def collect():
    std = {r.id: r for r in lines(tuple(GROUPS), with_unnamed=True)}
    want = [r.id for r in todo()]
    got = dict(kept(std), **results(shares(), std))
    good = {g: got[g] for g in want if g in got and tags(got[g]) == tags(std[g].korean)}
    with open(os.path.join(V, 'overlay.tsv'), 'w', encoding='utf-8') as f:
        f.writelines('%s\t%s\n' % kv for kv in good.items())
    record('gyeongsang', {g: std[g].korean for g in good})
    print('overlay lines', len(good), '| markup changed (standard line stays)', sum(g in got for g in want) - len(good),
          '| not done yet', sum(g not in got for g in want))


# What a reader gets tired of when it comes too often: 100 lines of one person, or one scene.
WORDS = {k: re.compile(v) for k, v in {
    '새끼': r'새끼', '지랄': r'지랄', '존나': r'존나', '미친놈': r'미친\s?(?:놈|년|것|새끼)', '썩을': r'썩을', '빌어묵을': r'빌어묵을', '망할': r'망할',
    '아가리': r'아가리', '대가리': r'대가리', '주디': r'주디', '모가지': r'모가지', '꼬라지': r'꼬라지', '글마': r'글마|점마|일마',
    '마': r'(?<![가-힣])마(?=[\s,!.?])', '어이': r'(?<![가-힣])어이(?=[\s,!])', '보소': r'(?<![가-힣])보소', '-다 아이가(요)': r'다 아이[가요]|다 아입니꺼', '카이': r'카이(?![가-힣])',
    '임자말 뒤로': r', (?:내는|내도|내가|내를|니는|니가|니도|글마는|우리는|지는|저는|저도)(?=[.!?"])', '말이다 · 말입니더': r'말이다|말입니더|말이요',
    '맞제': r'맞제|맞지예|맞지요', '글체 · 안 글나': r'글체|안 글나|안 그렇', '택도 없다': r'택도 없', '단디': r'단디', '억수로': r'억수로', '퍼뜩': r'퍼뜩',
    '고마': r'(?<![가-힣])고마(?=[\s,])', '싹 다': r'싹 다', '참말로': r'참말', '하여튼': r'하여튼', '쪼매': r'쪼매', '-데이': r'데이(?=[\s,.!?"]|$)',
    '-래이': r'래이(?=[\s,.!?"]|$)', '-는 기라': r'기라(?=[\s,.!?"]|$)', '-제': r'[가-힣]제(?=[,.!?"]|$)', '-ㄹ 끼다': r'끼다', '-뿌다': r'뿌|뿟|뿐다|뿔',
}.items()}


def stats():
    """Lines per 100 with each word, by person; then the scenes where one word sits in half of a person's lines."""
    std = {r.id: r for r in lines(tuple(GROUPS), with_unnamed=True)}
    new = tsv(os.path.join(V, 'overlay.tsv'))
    who, scene = collections.defaultdict(list), collections.defaultdict(list)
    for g, t in new.items():
        say = speech(next(variants(t)))
        has = {k for k, rx in WORDS.items() if rx.search(say)}
        for key in (std[g].stage, '전체'):
            who[key].append(has)
        scene[os.path.dirname(std[g].scene), std[g].stage].append(has)
    for key, rows in sorted(who.items(), key=lambda kv: -len(kv[1])):
        n = collections.Counter(w for has in rows for w in has)
        print('%s (%d줄)\t%s' % (key, len(rows), ' · '.join('%s %.0f' % (w, 100 * k / len(rows)) for w, k in n.most_common() if k >= 2 and 100 * k / len(rows) >= 1)))
    print('--- 한 장면에 몰린 말')
    for (path, st), rows in scene.items():
        n = collections.Counter(w for has in rows for w in has)
        for w, k in n.items():
            if k >= 4 and k >= 0.4 * len(rows):
                print('%s\t%s\t%s %d/%d' % (st, path, w, k, len(rows)))


def cell(t):
    """Escaped game text -> one Markdown table cell that shows what the player reads."""
    t = re.sub(r'\{(?:mf|rt_mf)\|([^|}]*)\|([^}]*)\}', lambda m: m.group(1) if m.group(1) == m.group(2) else '%s/%s' % m.groups(), t)
    t = re.sub(r'\{n\}(.*?)\{/n\}', r'<i>\1</i>', t, flags=re.S)
    t = re.sub(r'\{/?[gd](?:\|[^}]*)?\}', '', t)
    return t.replace('|', '\\|').replace('\\n', '<br>')


def page():
    want = sample_ids()
    std = {r.id: r for r in lines(tuple(GROUPS), with_unnamed=True)}
    new = results(['sample-astartes', 'sample-church'], std)
    hb = tsv(os.path.join(W, 'variants', 'haebyeong', 'overlay.tsv'))
    titles = {'astartes': '아스타르테스', 'sororitas': '아뎁타 소로리타스', 'ecclesiarchy': '제국교'}
    out = ['# 경상하이고딕판 예문', '',
           '아스트라(gpt-6-astra, medium)가 `tools/variant_brief_gyeongsang.md`만 보고 쓴 그대로다. 손으로 고친 문장은 없다. '
           '기울인 글씨는 서술이라 일반판과 같다. 영어 원문이 들어 있어 커밋하지 않는다.', '']
    marks = collections.Counter()
    for group in GROUPS:
        rows = [(g, what) for g, _, what in want if std[g].group == group]
        if not rows:
            continue
        with_hb = group == 'astartes'
        out += ['## %s %d줄' % (titles[group], len(rows)), '',
                '| 장면 | 영어 | 일반판 | %s경상하이고딕판 |' % ('해병문학체판 | ' if with_hb else ''), '|---|---|---|---|' + ('---|' if with_hb else '')]
        for g, what in rows:
            r = std[g]
            for level, code, detail in check(new.get(g, r.korean), r.korean, r.group, r.scope):
                marks['%s %s' % (level, code)] += 1
            cols = [what, r.english, r.korean] + ([hb.get(g, '')] if with_hb else []) + [new.get(g, '(없음)')]
            out.append('| ' + ' | '.join(cell(c) for c in cols) + ' |')
        out.append('')
    extra = os.path.join(V, 'sample_notes.md')  # 높낮이 두 안 비교처럼 표 뒤에 붙일 글
    if os.path.exists(extra):
        out.append(open(extra, encoding='utf-8').read().rstrip() + '\n')
    out += ['## 검사', '', '`tools/variant_check_gyeongsang.py` 결과: %s.' % (', '.join('%s %d' % kv for kv in marks.most_common()) or '걸린 것 없음'), '']
    open(os.path.join(V, 'SAMPLE.md'), 'w', encoding='utf-8').write('\n'.join(out))
    print('SAMPLE.md', len(want), 'lines', dict(marks), 'missing', sum(g not in new for g, _, _ in want))


if __name__ == '__main__':
    cmd, args = (sys.argv[1:] or [''])[0], sys.argv[2:]
    if cmd == 'run':
        n = args.index('--jobs') if '--jobs' in args else None
        jobs = 4 if n is None else int(args[n + 1])
        run(args if n is None else args[:n] + args[n + 2:], jobs)
    elif cmd == 'prepare':
        prepare('--base' in args)
    elif cmd == 'ok':
        ok(args)
    elif cmd == 'take' and args:
        take(args[0])
    elif cmd in ('sample', 'redo', 'collect', 'stats', 'page'):
        globals()[cmd]()
    else:
        print(__doc__)
