"""경상하이고딕판 (RTKO-48): astartes + sororitas + ecclesiarchy lines -> Astra shares -> overlay.tsv.

usage: variant_gyeongsang.py sample         write the sample shares (work/variants/gyeongsang/sample.tsv) under run/
       variant_gyeongsang.py prepare        write every share under run/
       variant_gyeongsang.py run [--jobs N] [share...]   run Astra on shares that have no out.tsv yet
       variant_gyeongsang.py collect        validate the share outputs and write overlay.tsv (GUID TAB escaped text)
       variant_gyeongsang.py page           write SAMPLE.md (has the English text: never commit it)

Lines that are narration only are not sent: this edition changes speech, so they keep the standard text.
"""
from __future__ import annotations
import collections, concurrent.futures as cf, os, re, subprocess, sys, threading, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from run_astra import DEFAULT_CODEX_HOME, NODE_BIN  # noqa: E402
from variant_check_gyeongsang import check, narration, speech  # noqa: E402
from variant_common import GROUPS, ROOT, W, lines, tags  # noqa: E402

V = os.path.join(W, 'variants', 'gyeongsang')
RUN = os.path.join(V, 'run')
BRIEF = os.path.join(ROOT, 'tools', 'variant_brief_gyeongsang.md')
SHARE = 40
LIMIT = re.compile(r'usage limit|rate limit reached|out of credits', re.I)


def todo():
    """Lines with something to say, in game order. A quote inside narration counts as speech."""
    for r in lines(tuple(GROUPS), with_unnamed=True):
        if re.search('[가-힣]', re.sub(r'\{[^}]*\}', '', speech(r.korean))) or any('""' in x for x in narration(r.korean)):
            yield r


def sample_ids():
    """[(GUID, part, what the line shows)] in the order of sample.tsv."""
    return [tuple(ln.rstrip('\n').split('\t')[:3]) for ln in open(os.path.join(V, 'sample.tsv'), encoding='utf-8')
            if ln.strip() and not ln.startswith('#')]


def write_share(name, rows):
    d = os.path.join(RUN, name)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, 'input.tsv'), 'w', encoding='utf-8') as f:
        f.write('id\twho\tstage\tscope\tenglish\tkorean\n')
        for r in rows:
            f.write('\t'.join((r.id, r.person or r.speaker, r.stage, r.scope, r.english, r.korean)) + '\n')
    with open(os.path.join(d, 'brief.md'), 'w', encoding='utf-8') as f:
        f.write(open(BRIEF, encoding='utf-8').read())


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


def prepare():
    rows = list(todo())
    for i in range(0, len(rows), SHARE):
        write_share('s%03d' % (i // SHARE + 1), rows[i:i + SHARE])
    print('lines', len(rows), 'shares', -(-len(rows) // SHARE), collections.Counter(r.stage for r in rows).most_common(),
          'mixed', sum(r.scope == 'mixed' for r in rows))


def run_one(name, stop):
    d = os.path.join(RUN, name)
    if stop.is_set():
        return name, 'skipped', 0
    env = dict(os.environ, CODEX_HOME=DEFAULT_CODEX_HOME, PATH=NODE_BIN + ':' + os.environ.get('PATH', ''))
    t0 = time.time()
    with open(os.path.join(d, 'brief.md'), 'rb') as bi, open(os.path.join(d, 'events.jsonl'), 'wb') as ev, \
            open(os.path.join(d, 'stderr.log'), 'wb') as er:
        subprocess.run(['codex', 'exec', '-C', d, '-m', 'gpt-6-astra', '-c', 'model_reasoning_effort="medium"', '--approve-for-me',
                        '--skip-git-repo-check', '--color', 'never', '--json', '-o', os.path.join(d, 'last.md'), '-'],
                       stdin=bi, stdout=ev, stderr=er, env=env, timeout=3600)
    events = open(os.path.join(d, 'events.jsonl'), encoding='utf-8', errors='replace').read()
    want, got = tsv(os.path.join(d, 'input.tsv')), tsv(os.path.join(d, 'out.tsv'))
    if '"turn.completed"' in events and len(set(want) & set(got)) == len(want) - 1:  # input.tsv has a header row
        return name, 'ok', int(time.time() - t0)
    failed = '\n'.join(x for x in events.split('\n') if '"turn.failed"' in x or '"type":"error"' in x)
    if LIMIT.search(failed):
        stop.set()  # out of quota: start nothing new, never switch models
        return name, 'LIMIT', int(time.time() - t0)
    return name, 'FAIL %d/%d lines' % (len(set(want) & set(got)), len(want) - 1), int(time.time() - t0)


def run(names, jobs):
    names = names or sorted(x for x in os.listdir(RUN) if not os.path.exists(os.path.join(RUN, x, 'out.tsv')))
    stop, bad = threading.Event(), 0
    with cf.ThreadPoolExecutor(jobs) as ex:
        for name, what, sec in ex.map(lambda n: run_one(n, stop), names):
            bad += what != 'ok'
            print(name, what, '%ds' % sec, flush=True)
    sys.exit(3 if stop.is_set() else 1 if bad else 0)


def outputs(prefix):
    """GUID -> new text for every share whose name starts with prefix; narration is put back if the model touched it."""
    std = {r.id: r for r in lines(tuple(GROUPS), with_unnamed=True)}
    good, bad, fixed, missing = {}, [], 0, []
    for d in sorted(x for x in os.listdir(RUN) if x.startswith(prefix)):
        got = tsv(os.path.join(RUN, d, 'out.tsv'))
        for gid in tsv(os.path.join(RUN, d, 'input.tsv')):
            if gid not in std:
                continue
            if gid not in got:
                missing.append(gid)
                continue
            text, ko = got[gid], std[gid].korean
            if narration(text) != narration(ko) and '""' not in ''.join(narration(ko)):
                parts = re.findall(r'\{n\}.*?\{/n\}', ko, flags=re.S)
                if len(parts) == len(re.findall(r'\{n\}.*?\{/n\}', text, flags=re.S)):
                    text, fixed = re.sub(r'\{n\}.*?\{/n\}', lambda m: parts.pop(0), text, flags=re.S), fixed + 1
            if tags(text) != tags(ko):
                bad.append(gid)  # markup changed -> the standard line stays
            else:
                good[gid] = text
    return good, bad, fixed, missing


def collect():
    good, bad, fixed, missing = outputs('s0')
    good.update({k: v for k, v in tsv(os.path.join(V, 'review.tsv')).items() if k in good})  # reviewed lines win
    with open(os.path.join(V, 'overlay.tsv'), 'w', encoding='utf-8') as f:
        f.writelines('%s\t%s\n' % kv for kv in good.items())
    print('overlay lines', len(good), '| markup changed (kept standard)', len(bad), '| narration restored', fixed, '| missing', len(missing))


def cell(t):
    """Escaped game text -> one Markdown table cell that shows what the player reads."""
    t = re.sub(r'\{(?:mf|rt_mf)\|([^|}]*)\|([^}]*)\}', lambda m: m.group(1) if m.group(1) == m.group(2) else '%s/%s' % m.groups(), t)
    t = re.sub(r'\{n\}(.*?)\{/n\}', r'<i>\1</i>', t, flags=re.S)
    t = re.sub(r'\{/?[gd](?:\|[^}]*)?\}', '', t)
    return t.replace('|', '\\|').replace('\\n', '<br>')


def page():
    want = sample_ids()
    std = {r.id: r for r in lines(tuple(GROUPS), with_unnamed=True)}
    new, bad, fixed, missing = outputs('sample-')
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
    out += ['## 검사', '', '`tools/variant_check_gyeongsang.py` 결과: %s. 서술을 되돌린 줄 %d, 태그가 달라진 줄 %d, 빠진 줄 %d.' % (
        ', '.join('%s %d' % kv for kv in marks.most_common()) or '걸린 것 없음', fixed, len(bad), len(missing)), '']
    open(os.path.join(V, 'SAMPLE.md'), 'w', encoding='utf-8').write('\n'.join(out))
    print('SAMPLE.md', len(want), 'lines', dict(marks), 'missing', len(missing))


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'run':
        args = sys.argv[2:]
        jobs = int(args[args.index('--jobs') + 1]) if '--jobs' in args else 6
        run([a for i, a in enumerate(args) if not a.startswith('--') and (i == 0 or args[i - 1] != '--jobs')], jobs)
    elif cmd in ('sample', 'prepare', 'collect', 'page'):
        globals()[cmd]()
    else:
        print(__doc__)
