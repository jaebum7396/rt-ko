"""해병문학체 option (RTKO-38): Astartes lines -> Astra shares; `--collect` builds work/variants/haebyeong/overlay.tsv.

usage: variant_haebyeong.py           write shares under work/variants/haebyeong/run/
       variant_haebyeong.py --collect  validate share outputs and write overlay.tsv (GUID TAB escaped text)
"""
from __future__ import annotations
import collections, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import variant_common  # noqa: E402
from variant_common import ROOT, W, stage, tags  # noqa: E402,F401  (variant_review.py takes stage and tags from here)

V = os.path.join(W, 'variants', 'haebyeong')
SHARE = 110


def lines():
    for r in variant_common.lines(('astartes',)):
        yield r.id, r.speaker, r.english, r.korean, r.stage


def main():
    if '--collect' in sys.argv:
        std = {g: (e, k) for g, s, e, k, st in lines()}
        ids = {}
        for d in sorted(x for x in os.listdir(os.path.join(V, 'run')) if os.path.isdir(os.path.join(V, 'run', x))):
            for ln in open(os.path.join(V, 'run', d, 'input.tsv'), encoding='utf-8'):
                p = ln.rstrip('\n').split('\t')
                if p[0] != 'id':
                    ids[p[0]] = p[0]
        good, bad, missing = {}, 0, 0
        for d in sorted(x for x in os.listdir(os.path.join(V, 'run')) if os.path.isdir(os.path.join(V, 'run', x))):
            out = os.path.join(V, 'run', d, 'out.tsv')
            got = {}
            if os.path.exists(out):
                for ln in open(out, encoding='utf-8'):
                    p = ln.rstrip('\n').split('\t', 1)
                    if len(p) == 2:
                        got[p[0]] = p[1]
            for ln in open(os.path.join(V, 'run', d, 'input.tsv'), encoding='utf-8'):
                gid = ln.split('\t')[0]
                if gid == 'id':
                    continue
                if gid not in got:
                    missing += 1
                elif tags(got[gid]) != tags(std[gid][1]):
                    bad += 1  # markup changed -> keep the standard line
                else:
                    good[gid] = got[gid]
        rp = os.path.join(V, 'review.tsv')  # lines fixed in review (RTKO-41) win over the share outputs
        if os.path.exists(rp):
            for ln in open(rp, encoding='utf-8'):
                p = ln.rstrip('\n').split('\t', 1)
                if len(p) == 2 and p[0] in good and tags(p[1]) == tags(std[p[0]][1]):
                    good[p[0]] = p[1]
        with open(os.path.join(V, 'overlay.tsv'), 'w', encoding='utf-8') as f:
            for gid, t in good.items():
                f.write('%s\t%s\n' % (gid, t))
        print('overlay lines', len(good), '| markup changed (kept standard)', bad, '| missing', missing)
        return
    rows = list(lines())
    run = os.path.join(V, 'run')
    os.makedirs(run, exist_ok=True)
    brief = open(os.path.join(ROOT, 'tools', 'variant_brief_haebyeong.md'), encoding='utf-8').read()
    for i in range(0, len(rows), SHARE):
        d = os.path.join(run, 's%02d' % (i // SHARE + 1))
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, 'input.tsv'), 'w', encoding='utf-8') as f:
            f.write('id\tspeaker\tstage\tenglish\tkorean\n')
            for g, s, e, k, st in rows[i:i + SHARE]:
                f.write('%s\t%s\t%s\t%s\t%s\n' % (g, s, st, e, k))
        open(os.path.join(d, 'brief.md'), 'w', encoding='utf-8').write(brief)
    print('lines', len(rows), 'shares', -(-len(rows) // SHARE), collections.Counter(st for *_, st in rows).most_common())


if __name__ == '__main__':
    main()
