#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""release.py -- 릴리스: 세 판을 빌드해 압축하고, 압축에서 꺼낸 글을 게임 원본과 대조한다 (RTKO-49).

  release.py build 1.1.0 --game 1.7.2.2549   세 판 빌드 -> build/1.1.0/<판>/enGB.json, build/rt-ko-<이름>-v1.1.0.zip
  release.py check 1.1.0 --game 1.7.2.2549   압축 세 개를 원본과 대조. 하나라도 어긋나면 종료 코드 1
  release.py gate  --game 1.7.2.2549         push 전: origin/main..HEAD에 더해진 글에 게임 영어 원문이나 접속 정보가 있는지

영어 원본은 src/engb/<게임 버전>/enGB.json (저장소에 없음). Python 3.8, 표준 라이브러리만.
"""
import argparse
import collections
import json
import os
import re
import subprocess
import sys
import zipfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EDITIONS = (('standard', '일반판', None),
            ('haebyeong', '해병문학체판', 'work/variants/haebyeong/overlay.tsv'),
            ('gyeongsang', '경상하이고딕판', 'work/variants/gyeongsang/overlay.tsv'))
TAG = re.compile(r'\{/?([a-zA-Z_]+)(?:\|([^}|]*))?')
KEEP_ARG = ('g', 'd', 'uip', 'unit_stat', 'bind')          # 첫 칸이 이름이라 번역하면 안 되는 태그
HTML = re.compile(r'</?(?:b|i|u|s|size|color|indent|nobr|sprite|link|align|br|line-height|mark|sup|sub|smallcaps|uppercase|voffset|space|'
                  r'pos|cspace|font|alpha|gradient|material|style|page|width|margin|rotate|noparse)(?=[\s=>/])[^>]*>', re.I)
SECRET = re.compile(r'192\.168\.|/home/\w+|/tmp/|ghp_|sk-[A-Za-z0-9]{10}|비밀번호|BEGIN [A-Z ]*PRIVATE|(?:password|passwd|token|secret)\s*[=:]', re.I)
WORD = re.compile(r"[A-Za-z']+")
GRAM = 7                                                    # 영어 낱말이 이만큼 이어지면 원문으로 본다


def original(game):
    with open(os.path.join(REPO, 'src/engb', game, 'enGB.json'), 'rb') as f:
        return json.loads(f.read().decode('utf-8'))['strings']


def zip_path(name, ver):
    return os.path.join(REPO, 'build', 'rt-ko-%s-v%s.zip' % (name, ver))


def run_all(cmds):
    """명령을 한꺼번에 돌리고, 하나라도 실패하면 그 출력과 함께 멈춘다."""
    ps = [subprocess.Popen(c, cwd=REPO, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) for c in cmds]
    for c, p in zip(cmds, ps):
        out = p.communicate()[0].decode('utf-8', 'replace')
        if p.returncode:
            sys.exit('실패: %s\n%s' % (' '.join(c), out))
        print(out.strip().split('\n')[0])


def cmd_build(a):
    orig = 'src/engb/%s/enGB.json' % a.game
    out = {name: 'build/%s/%s/enGB.json' % (a.version, ko) for name, ko, _ in EDITIONS}
    for p in out.values():
        os.makedirs(os.path.join(REPO, os.path.dirname(p)), exist_ok=True)
    tool = [sys.executable, 'tools/build.py']
    run_all([tool + ['enGB', '--orig', orig, '--fallback', 'english', '--out', out[name]] + (['--overlay', ov] if ov else [])
             for name, _, ov in EDITIONS])
    run_all([tool + ['zip', '--no-font', '--engb', out[name], '--out', zip_path(name, a.version), '--edition', ko] for name, ko, _ in EDITIONS])


def tags(t):
    c = collections.Counter((m.group(1), (m.group(2) or '') if m.group(1) in KEEP_ARG else '') for m in TAG.finditer(t))
    c.update(('html', x) for x in HTML.findall(t))
    c['줄바꿈'] = t.count('\n')
    return c


def cmd_check(a):
    en, text, ok = original(a.game), {}, True
    for name, ko, _ in EDITIONS:
        with zipfile.ZipFile(zip_path(name, a.version)) as z:
            broken, data = z.testzip(), z.read('enGB.json')
        s = text[name] = json.loads(data.decode('utf-8'))['strings']
        moved = [k for k in en if s[k]['Text'] != en[k]['Text']]
        bad = dict(압축=int(broken is not None), 차례=int(list(s) != list(en)),
                   위치=sum(s[k]['Offset'] != en[k]['Offset'] for k in en),
                   태그=sum(tags(s[k]['Text']) != tags(en[k]['Text']) for k in moved),
                   빈글=sum(not s[k]['Text'].strip() for k in moved),
                   파일꼴=int(data[:3] == b'\xef\xbb\xbf' or data.count(b'\r\n') != data.count(b'\n')))
        ok &= not any(bad.values())
        print('%-10s %s  줄 %d · 번역 %d · 어긋남 %s' % (name, ko, len(s), len(moved), bad))
    for name, ko, ov in EDITIONS:
        if ov:
            with open(os.path.join(REPO, ov), encoding='utf-8') as f:
                own = {x.split('\t', 1)[0] for x in f if '\t' in x and not x.startswith('#')}
            diff = {k for k in en if text[name][k]['Text'] != text['standard'][k]['Text']}
            ok &= not diff - own
            print('%-10s 옵션 %d줄 · 일반판과 다른 줄 %d · 옵션에 없는데 다른 줄 %d' % (name, len(own), len(diff), len(diff - own)))
    print('통과' if ok else '실패')
    return not ok


def cmd_gate(a):
    def clean(t):
        t = re.sub(r'\{(?:g|d)\|[^}]*\}|\{/[a-z]+\}|\{(?:uip|unit_stat|bind|br|n|name)[^}]*\}|<[^>]*>|\\n|\n', ' ', t)
        return [w.lower() for w in WORD.findall(re.sub(r'[0-9a-f]{8}-[0-9a-f-]{27}|[0-9a-f]{32}|Mechanics/\S+', ' ', t))]
    known = set()
    for v in original(a.game).values():
        w = clean(v['Text'])
        known.update(hash(tuple(w[i:i + GRAM])) for i in range(len(w) - GRAM + 1))
    diff = subprocess.run(['git', 'diff', '-U0', '--no-color', a.base, 'HEAD'], cwd=REPO, stdout=subprocess.PIPE).stdout.decode('utf-8', 'replace')
    old = subprocess.run(['git', 'grep', '-hI', '', a.base], cwd=REPO, stdout=subprocess.PIPE).stdout.decode('utf-8', 'replace')
    old_words = clean(' '.join(x for x in old.split('\n') if WORD.search(x)))
    seen = set(hash(tuple(old_words[i:i + GRAM])) for i in range(len(old_words) - GRAM + 1))        # 이미 공개된 인용
    cur, hits = '', []
    for x in diff.split('\n'):
        if x.startswith('+++ '):
            cur = x[6:]
        elif x.startswith('+'):
            w = clean(x[1:])
            g = [hash(tuple(w[i:i + GRAM])) for i in range(len(w) - GRAM + 1)]
            if any(h in known and h not in seen for h in g):
                hits.append(('영어 원문', cur, x[1:120]))
            if SECRET.search(x) and cur != 'tools/release.py':
                hits.append(('접속 정보', cur, x[1:120]))
    for h in hits[:40]:
        print('%s  %s  %s' % h)
    print('걸린 줄 %d' % len(hits))
    return bool(hits)


def main():
    ap = argparse.ArgumentParser(description='릴리스 빌드와 대조 (RTKO-49)')
    sub = ap.add_subparsers(dest='cmd', required=True)
    for name, fn in (('build', cmd_build), ('check', cmd_check), ('gate', cmd_gate)):
        p = sub.add_parser(name)
        if name == 'gate':
            p.add_argument('--base', default='origin/main')
        else:
            p.add_argument('version')
        p.add_argument('--game', required=True, help='게임 버전 (src/engb/<버전>)')
        p.set_defaults(fn=fn)
    a = ap.parse_args()
    return a.fn(a)


if __name__ == '__main__':
    sys.exit(main())
