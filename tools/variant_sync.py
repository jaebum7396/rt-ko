"""Option editions against the standard text: lines to look at again because the standard Korean changed (RTKO-47).

usage: variant_sync.py haebyeong                       list them: what changed, the English, the edition's own line
       variant_sync.py haebyeong --accept [GUID ...]   the edition fits again: record today's standard text (all lines, or these)

Run it after a review of the standard text and after every game update. Exit code 1 = there are lines to look at.
Fix a line in the edition's review.tsv (or have it redone), rebuild its overlay.tsv, then --accept. A GUID may be cut to its first 8 letters.
work/variants/<edition>/seen.tsv: GUID TAB the standard text this line of the edition was last matched to.
The edition's tool calls record() when it hands a line to a translator, so a change made while the translator works is listed too.
"""
from __future__ import annotations
import difflib, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from variant_common import GROUPS, W, lines  # noqa: E402

COVERS = {'haebyeong': ('astartes',), 'gyeongsang': tuple(GROUPS)}


def table(edition, name):
    path = os.path.join(W, 'variants', edition, name)
    if not os.path.exists(path):
        return {}
    return dict(ln.rstrip('\n').split('\t', 1) for ln in open(path, encoding='utf-8') if '\t' in ln and ln[0] != '#')


def record(edition, matched):
    """matched: GUID -> the standard text its line was written from, or was just compared with."""
    seen = dict(table(edition, 'seen.tsv'), **matched)
    with open(os.path.join(W, 'variants', edition, 'seen.tsv'), 'w', encoding='utf-8') as f:
        f.writelines('%s\t%s\n' % kv for kv in seen.items())


def changed(was, now):
    a, b = was.split(' '), now.split(' ')
    return ' | '.join('%s → %s' % (' '.join(a[i:j]) or '(없음)', ' '.join(b[k:n]) or '(뺌)')
                      for tag, i, j, k, n in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if tag != 'equal')


def main(edition, accept=False, only=()):
    std = {r.id: r for r in lines(COVERS[edition], with_unnamed=True)}
    ours, seen = table(edition, 'overlay.tsv'), table(edition, 'seen.tsv')
    here = [g for g in std if g in ours]
    if accept:
        picked = [g for g in here if not only or g.startswith(tuple(only))]
        record(edition, {g: std[g].korean for g in picked})
        return print('recorded', len(picked))
    moved = [g for g in here if g in seen and seen[g] != std[g].korean]
    for g in moved:
        r = std[g]
        print('%s  %s\n  바뀐 곳  %s\n  영어     %s\n  일반판   %s\n  이 판    %s\n' % (
            g, r.person or r.speaker, changed(seen[g], r.korean), r.english, r.korean, ours[g]))
    print('to look at', len(moved), '| no record yet', sum(g not in seen for g in here), '| not in this edition yet', len(std) - len(here))
    sys.exit(bool(moved))


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] in COVERS and sys.argv[2:3] in ([], ['--accept']):
        main(sys.argv[1], '--accept' in sys.argv, sys.argv[3:])
    else:
        print(__doc__)
