"""해병문학체 option (RTKO-38, RTKO-47): Astartes lines -> Astra shares; `--collect` builds work/variants/haebyeong/overlay.tsv.

usage: variant_haebyeong.py             put the lines that no share has yet into new shares (run/s09, run/s10, ...)
       variant_haebyeong.py --redo      put the lines of run/redo.tsv (GUID TAB what to fix) into new shares
       variant_haebyeong.py --run [sNN ...]    run Astra on the shares without a result, two at a time
       variant_haebyeong.py --check [sNN ...]  list what a person must look at in these shares (all lines when none is named)
       variant_haebyeong.py --collect   validate share outputs and write overlay.tsv (GUID TAB escaped text)

A share is never written twice: new lines get the next number, and a later share replaces what an earlier one said.
review.tsv (lines fixed by hand or in review) wins over every share.
stages.tsv: GUID, stage, note. Who the line is spoken to, read from its scene; without a row the rule in variant_common decides.
run/ holds the English text: never commit it.
When the standard text changes later, tools/variant_sync.py lists the lines to look at again (seen.tsv).
"""
from __future__ import annotations
import collections, concurrent.futures as cf, os, re, signal, subprocess, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import variant_common  # noqa: E402
from variant_common import ROOT, W, tags  # noqa: E402
from variant_sync import record  # noqa: E402

V = os.path.join(W, 'variants', 'haebyeong')
BRIEF = os.path.join(ROOT, 'tools', 'variant_brief_haebyeong.md')
SHARE = 40          # 110 up to s08: the review then had to fix 30% of the lines
TRIES, PAUSE = 6, 90   # codex runs of one account share a rate limit: after a 429 wait, then go on one at a time
STOP_AT = 85        # weekly quota in %, the account is shared


def tsv(name):
    """First column -> rest of the row, of a file under work/variants/haebyeong."""
    got, path = {}, os.path.join(V, name)
    if os.path.exists(path):
        for ln in open(path, encoding='utf-8'):
            p = ln.rstrip('\n').split('\t', 1)
            if len(p) == 2 and ln[0] != '#':
                got[p[0]] = p[1]
    return got


def lines():
    """(Line, note) of every Astartes line in game order."""
    told = tsv('stages.tsv')
    for r in variant_common.lines(('astartes',), with_unnamed=True):
        stage, _, note = told.get(r.id, r.stage).partition('\t')
        yield r._replace(stage=stage), ('다른 사람의 말이 섞인 줄. ' if r.scope == 'mixed' else '') + note


def shares():
    run = os.path.join(V, 'run')
    return sorted(d for d in os.listdir(run) if os.path.isdir(os.path.join(run, d))) if os.path.isdir(run) else []


def inputs(share):
    return [g for g in tsv('run/%s/input.tsv' % share) if g != 'id']


def left(share):
    return set(inputs(share)) - set(tsv('run/%s/out.tsv' % share))


def results(std):
    """GUID -> text whose markup is right. Starts from overlay.tsv, so a clone without run/ keeps the lines it has."""
    good = tsv('overlay.tsv')
    for got in [tsv('run/%s/out.tsv' % d) for d in shares()] + [tsv('review.tsv')]:
        for g, t in got.items():
            if g in std and tags(t) == tags(std[g]):
                good[g] = t
    return {g: t for g, t in good.items() if g in std and tags(t) == tags(std[g])}


def new_shares(rows, again=None):
    """rows: [(Line, note)]; again: GUID -> (text of last time, what to fix)."""
    brief = open(BRIEF, encoding='utf-8').read()
    first = max([int(d[1:]) for d in shares()] or [0]) + 1
    n = -(-len(rows) // SHARE)
    for i in range(n):
        name = 's%02d' % (first + i)
        d = os.path.join(V, 'run', name)
        os.makedirs(d)  # an existing share is an error, not something to overwrite
        part = rows[i * len(rows) // n:(i + 1) * len(rows) // n]
        with open(os.path.join(d, 'input.tsv'), 'w', encoding='utf-8') as f:
            f.write('\t'.join(['id', 'speaker', 'stage', 'english', 'korean', 'note'] + (['before', 'why'] if again else [])) + '\n')
            for r, note in part:
                f.write('\t'.join((r.id, r.person or r.speaker, r.stage, r.english, r.korean, note) + (again[r.id] if again else ())) + '\n')
        with open(os.path.join(d, 'brief.md'), 'w', encoding='utf-8') as f:
            f.write(brief)
        print(name, len(part), collections.Counter(r.stage for r, _ in part).most_common())
    record('haebyeong', {r.id: r.korean for r, _ in rows})
    print('lines', len(rows), 'shares', n)


def prepare():
    have = set(tsv('overlay.tsv')).union(*[inputs(d) for d in shares()])
    rows = [x for x in lines() if x[0].id not in have]
    unknown = [r.id for r, _ in rows if r.stage == 'other']
    if unknown:
        sys.exit('who are these nameless marines talking to? put them into stages.tsv: ' + ' '.join(unknown))
    new_shares(rows)


def redo():
    rows, want = list(lines()), tsv('run/redo.tsv')
    last = results({r.id: r.korean for r, _ in rows})
    new_shares([x for x in rows if x[0].id in want], {g: (last.get(g, ''), why) for g, why in want.items()})


def run_one(share):
    from run_astra import DEFAULT_CODEX_HOME, NODE_BIN, weekly_status
    w = weekly_status()
    if w and not w.get('stale') and w['pct'] >= STOP_AT:
        sys.exit('weekly quota %.0f%%: %s not started' % (w['pct'], share))
    d = os.path.join(V, 'run', share)
    env = dict(os.environ, CODEX_HOME=DEFAULT_CODEX_HOME, PATH=NODE_BIN + ':' + os.environ.get('PATH', ''))
    t0 = time.time()
    say = lambda: open(os.path.join(d, 'events.jsonl'), encoding='utf-8', errors='replace').read()  # noqa: E731
    with open(os.path.join(d, 'brief.md'), 'rb') as bi, open(os.path.join(d, 'events.jsonl'), 'wb') as ev, \
            open(os.path.join(d, 'stderr.log'), 'wb') as er:
        p = subprocess.Popen(['codex', 'exec', '-C', d, '-m', 'gpt-6-astra', '-c', 'model_reasoning_effort="medium"', '--approve-for-me',
                              '--skip-git-repo-check', '--color', 'never', '--json', '-o', os.path.join(d, 'last.md'), '-'],
                             stdin=bi, stdout=ev, stderr=er, env=env, start_new_session=True)
        while p.poll() is None:
            time.sleep(5)
            # after a 429 codex itself waits ten minutes between its tries: a new session after a short pause gets through sooner
            if time.time() - t0 > 3600 or ('429' in say() and 'item.completed' not in say()):
                os.killpg(p.pid, signal.SIGTERM)
                p.wait()
    events = say()
    ok = '"turn.completed"' in events and not left(share)
    print(time.strftime('%H:%M:%S'), share, 'done' if ok else 'FAILED (%d lines missing%s)' % (len(left(share)), ', 429' if '429' in events else ''),
          '%ds' % (time.time() - t0), flush=True)
    return ok


def run(names):
    todo = [d for d in names or shares() if left(d)]
    for n in range(TRIES):
        with cf.ThreadPoolExecutor(1 if n else 2) as ex:
            todo = [d for d, ok in zip(todo, list(ex.map(run_one, todo))) if not ok]
        if not todo:
            return
        time.sleep(PAUSE)
    sys.exit('gave up: ' + ' '.join(todo))


STYLE = r'악!|기합|기열|찐빠|짜세|아쎄이|해병|용서|실시|따흐|새끼|긴빠이|수육|역돌격|전우|군기|집합|복창|하달|돌격|전원|시었|아니던가|것이 아닌가|않겠습니까|되겠습니까'
OLD = r'자네|[가-힣](?:(?<!자기)네|걸세|일세|나니|노라|느니라|(?<!싸)구려|하오|(?<!십)시오|겠소|았소|었소)(?=[.!?,…"\s]|$)|[가-힣]하게(?=[.!?…"]|$)'
NEVER = (r'쌔끼|똥(?!구멍)|오줌|배설|대변|소변|항문|사정하|정액|성교|섹스|좆|자지|보지(?=[는를가에])|포신|삽입|'
         r'황근출|무모칠|박철곤|마철두|톤톤정|변왕추|김평걸|손수잘|조조팔|대갈똘빡|쾌흥태|견쌍섭|곽말풍|진떡팔|이육구|하사날')
POLITE = ('superior', 'ally', 'reverent')   # 다나까 to the Rogue Trader (or the daemon); every other stage speaks down
B = ''.join(chr(c) for c in range(0xAC00, 0xD7A4) if (c - 0xAC00) % 28 == 17)   # syllables that end in ㅂ: 합니다, not 아니다 or 하니까
HIGH = r'[%s]니[다까](?=[.!?…,"\s]|$)|십시오|[아어여해지네데세에까래게돼와워봐줘]요(?=[.!?…,"\s]|$)' % B


def check(names):
    """Hints for a reader, not a verdict: markup, names, numbers, register, length, banned words, lines left close to the standard."""
    from variant_check_gyeongsang import glossary, lost_terms, speech, variants
    std, terms = {r.id: r for r, _ in lines()}, glossary()
    raw = {g: t for d in names or shares() for g, t in tsv('run/%s/out.tsv' % d).items()}
    text = raw if names else dict(raw, **results({g: r.korean for g, r in std.items()}))
    codes = collections.Counter()
    for g, t in text.items():
        r = std[g]
        new, old = next(variants(t)), next(variants(r.korean))
        say, was = next(variants(speech(t))), next(variants(speech(r.korean)))
        plain = lambda s: re.sub(r'[^가-힣A-Za-z0-9 ]', ' ', s).split()  # noqa: E731
        kept = sum(w in plain(new) for w in plain(old)) / max(len(plain(old)), 1)
        high = bool(re.search(HIGH, say))
        found = [('태그', '')] * (tags(t) != tags(r.korean))
        found += [('이름', x) for x in lost_terms(t, r.korean, r.english, terms) if x.replace(' 형제', ' 해병') not in new]
        found += [('숫자', x) for x in sorted(set(re.findall(r'\d+', old)) - set(re.findall(r'\d+', new)))]
        found += [('금지', x) for x in sorted(set(re.findall(NEVER, new)) - set(re.findall(NEVER, old)))]
        found += [('옛말투', x.group()) for x in re.finditer(OLD, say)]
        found += [('높임', '다나까가 없다')] * (r.stage in POLITE and len(plain(say)) > 2 and not high)
        found += [('높임', '%s인데 높임말' % r.stage)] * (r.stage not in POLITE and high)
        found += [('길이', '%.1f배' % (len(new) / len(old)))] * (len(old) > 14 and len(new) > 1.8 * len(old))
        found += [('약함', '일반판 어절 %d%%' % (100 * kept))] * (len(plain(old)) > 4 and kept >= 0.6)
        found += [('약함', '해병문학 낱말 없음')] * (not re.search(STYLE, new))
        for code, detail in found:
            codes[code] += 1
            print('\t'.join((code, g, r.person or r.speaker, r.stage, detail, new[:90])))
    print('lines', len(text), dict(codes.most_common()) or 'clean')


def collect():
    std = {r.id: r.korean for r, _ in lines()}
    good = results(std)
    asked = [g for d in shares() for g in inputs(d) if g in std]
    done = {g for d in shares() for g in tsv('run/%s/out.tsv' % d)}
    with open(os.path.join(V, 'overlay.tsv'), 'w', encoding='utf-8') as f:
        f.writelines('%s\t%s\n' % kv for kv in good.items())
    print('overlay lines', len(good), '| markup changed (kept standard)', len({g for g in asked if g in done and g not in good}),
          '| missing', len({g for g in asked if g not in done}))


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd in ('--run', '--check'):
        {'--run': run, '--check': check}[cmd](sys.argv[2:])
    elif cmd in ('', '--redo', '--collect'):
        {'': prepare, '--redo': redo, '--collect': collect}[cmd]()
    else:
        print(__doc__)
