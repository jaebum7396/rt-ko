#!/usr/bin/env python3
"""표기 통일표 glossary/unify.tsv를 "id 탭 글" TSV에 적용한다. 받침이 달라지면 바로 뒤 조사도 함께 바꾼다.

  tools/unify.py FILE …            파일을 고친다: work/out의 청크, 옵션판 overlay.tsv, 그 밖의 "id 탭 글" TSV
  tools/unify.py --old | --new     u172-* 말고 전부 | u172-* 전부 (work/out)
  tools/unify.py --dry …           고치지 않고 바뀔 줄만 보여 준다
  tools/unify.py --log LOG.tsv …   바꾼 줄을 남긴다 (청크나 파일, id, GUID, 고치기 전, 고친 뒤)
  tools/unify.py --josa …          고치지 않고, 표의 새 표기 뒤에 붙은 조사가 받침과 맞는지만 본다

표의 열: 옛 표기(정규식) · 새 표기 · 조건(영어 줄에 맞아야 하는 정규식, 없으면 -) · 메모. 위에서 아래로 적용한다.
id는 GUID, 청크 번호(파일 이름이 청크 이름일 때), "청크:번호" 가운데 하나다. 영어를 못 찾은 줄에는 조건 없는 규칙만 적용한다.
태그의 식별자({g|…}의 콜론 뒤 따위)는 영문이라 한글 표기에 걸리지 않고, 바뀌면 멈춘다.
exit 0 = 끝까지 돌았음(--josa는 어긋난 조사가 없을 때만 0).
"""
import argparse, glob, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TABLE = os.path.join(ROOT, 'glossary', 'unify.tsv')
CLOSE = re.compile(r"(?:\{/[a-z]+\}|</[a-z]+>|['\"’”)\]»])*")  # 이름과 조사 사이에 낄 수 있는 닫는 기호
TAG = re.compile(r'\{/?[a-z_]+\||\{/?[a-z_]+\}|\|[A-Za-z][\w:.\-]*\}|</?[^<>]*>|\{[^{}|가-힣]*\}')
HAN = r'[가-힣]'

# 받침 없는 말 뒤 → 받침 있는 말 뒤. 긴 것부터 본다. (로 → 으로는 ㄹ 받침이면 그대로)
TO_CLOSED = [(a, b) for a, b in (
    ('예요', '이에요'), ('로다', '이로다'), ('로', '으로'), ('론', '으론'), ('는', '은'), ('가', '이'), ('를', '을'), ('와', '과'),
    ('라', '이라'), ('란', '이란'), ('랑', '이랑'), ('나마', '이나마'), ('나', '이나'), ('며', '이며'), ('든', '이든'), ('였', '이었'),
    ('여', '이여'), ('시여', '이시여'), ('다', '이다'), ('지', '이지'), ('죠', '이죠'), ('군', '이군'), ('네', '이네'), ('니', '이니'),
    ('냐', '이냐'), ('자', '이자'), ('고', '이고'), ('구나', '이구나'), ('야', '아'))]
TO_OPEN = [(a, b) for a, b in (
    ('이에요', '예요'), ('으로', '로'), ('으론', '론'), ('은', '는'), ('을', '를'), ('과', '와'), ('이라', '라'), ('이란', '란'),
    ('이랑', '랑'), ('이나', '나'), ('이든', '든'), ('이었', '였'), ('이시여', '시여'), ('이여', '여'), ('이다', '다'), ('이냐', '냐'),
    ('이야', '야'), ('아', '야'))]
ALONE = {'가', '나', '든', '야', '아', '와', '과', '여', '자', '고', '지', '네', '군', '니', '냐', '다', '며', '론', '으론', '란', '이란'}  # 뒤에 한글이 이어지면 다른 말일 수 있다
FOLLOW = {'나': '마', '든': '지가', '와': '의도는', '과': '의도는', '지': '만요', '네': '요', '군': '요', '니': '까', '고': '요', '다': '는면', '며': '',
          '가': '', '야': '', '아': '', '여': '', '자': '', '냐': '고는', '론': '', '으론': '', '란': '', '이란': ''}


SAME = re.compile('의|에|도|만|께|까지|부터|보다|처럼|같|들|님|씨|뿐|한테|하고|입|인|일|임|조차|마저|밖|쪽|측|이[며자지고니오신셨시기군네던]')  # 받침과 상관없는 말


def jong(word):
    """마지막 글자의 받침: 0 없음, 1 ㄹ, 2 그 밖. 한글로 끝나지 않으면 None."""
    c = word[-1:] and ord(word[-1]) - 0xAC00
    return None if not word or not 0 <= c < 11172 else {0: 0, 8: 1}.get(c % 28, 2)


def josa(tail, a, b):
    """받침이 a에서 b로 바뀔 때 이름 뒤 글(tail)의 조사를 고쳐 (먹은 길이, 새 조사)로 돌려준다. 바꿀 것이 없으면 (0, '')."""
    if a is None or b is None or a == b:
        return 0, ''
    if a and b:                                   # 받침끼리: ㄹ ↔ 그 밖
        if b == 1 and tail.startswith('으로'):
            return 2, '로'
        return (1, '으로') if a == 1 and re.match(r'로(?!드|그)', tail) else (0, '')
    if b == 0 and re.match(r'이(?!%s)' % HAN, tail):
        return 1, '가'
    for old, new in sorted(TO_CLOSED if b else TO_OPEN, key=lambda p: -len(p[0])):
        if not tail.startswith(old):
            continue
        after = tail[len(old):len(old) + 1]
        if old in ALONE and re.match(HAN, after) and after not in FOLLOW.get(old, ''):
            continue
        if old in ('로', '으로') and (a == 1 or b == 1):
            return (len(old), '로') if old == '으로' else (0, '')
        return len(old), new
    return 0, ''


def bad_josa(text, name):
    """이름 뒤 조사가 받침과 어긋난 자리들."""
    j, out = jong(name), []
    if j is None:
        return out
    for m in re.finditer(re.escape(name), text):
        at = CLOSE.match(text, m.end()).end()
        t = text[at:at + 4]
        if j == 0:
            wrong = re.match(r'은(?!%s)|을(?!%s)|과(?!%s)|이(?!%s)|으로|이었|이라[고는]' % ((HAN,) * 4), t)
        else:
            wrong = re.match(r'는(?!%s)|를(?!%s)|와(?!%s)|가(?!%s)|였|라[고는]' % ((HAN,) * 4), t)
            wrong = wrong or (re.match(r'로(?!드|그)', t) if j == 2 else re.match('으로', t))
        if wrong:
            out.append(text[max(0, m.start() - 8):at + 6])
    return out


def load_table(path=TABLE):
    rules = []
    for ln in open(path, encoding='utf-8'):
        if ln.strip() and not ln.startswith('#'):
            old, new, cond = (ln.rstrip('\n').split('\t') + ['-'])[:3]
            rules.append((re.compile(old), new, None if cond in ('-', '') else re.compile(cond)))
    return rules


def swap(text, rx, new, notes=None):
    """rx에 걸린 말을 new로 바꾸고 뒤 조사를 맞춘다."""
    out, pos = [], 0
    while True:
        m = rx.search(text, pos)
        if not m or m.end() == m.start():
            return ''.join(out) + text[pos:]
        to = m.expand(new) if '\\' in new else new
        end = CLOSE.match(text, m.end()).end()
        n, josa_new = josa(text[end:end + 4], jong(m.group()), jong(to))
        if notes is not None and not n and jong(m.group()) != jong(to) and re.match(HAN, text[end:end + 1]) \
                and not SAME.match(text, end) and not (text.startswith('로', end) and jong(to) == 1):
            notes.append('%s→%s | %s' % (m.group(), to, text[max(0, m.start() - 6):end + 8]))
        out += [text[pos:m.start()], to, text[m.end():end], josa_new]
        pos = end + n


def apply(text, english, rules, notes=None):
    new = text
    for rx, to, cond in rules:
        if rx.search(new) and (cond is None or english is not None and cond.search(english)):
            new = swap(new, rx, to, notes)
    if TAG.findall(new) != TAG.findall(text):
        sys.exit('태그가 바뀌었다:\n%s\n%s' % (text, new))
    return new


class English:
    """GUID · 청크 번호 → 영어 줄. 처음 쓸 때 한 번만 읽는다."""
    def __init__(self, root=ROOT):
        self.root, self.guid, self.num = root, {}, {}

    def load(self):
        for src in glob.glob(os.path.join(self.root, 'work', 'chunks', '*', '*.src.tsv')):
            chunk, en = os.path.basename(src)[:-8], {}
            for ln in open(src, encoding='utf-8'):
                p = ln.rstrip('\n').split('\t')
                if len(p) >= 3 and p[0].isdigit():
                    en[p[0]] = p[2]
            for ln in open(src[:-8] + '.keys.tsv', encoding='utf-8'):
                p = ln.rstrip('\n').split('\t')
                if len(p) >= 2 and p[0] in en:
                    self.num[chunk, p[0]] = en[p[0]], p[1]
                    self.guid[p[1].lower()] = en[p[0]]
        return self

    def find(self, stem, key):
        """(영어, GUID). 모르면 (None, '')."""
        if not self.num:
            self.load()
        if (stem, key) in self.num:
            return self.num[stem, key]
        if ':' in key and tuple(key.rsplit(':', 1)) in self.num:
            return self.num[tuple(key.rsplit(':', 1))]
        return (self.guid[key.lower()], key) if key.lower() in self.guid else (None, '')


def files(args):
    got = list(args.files)
    for d in sorted(glob.glob(os.path.join(ROOT, 'work', 'out', '*'))):
        new = os.path.basename(d).startswith('u172-')
        if args.new and new or args.old and not new:
            got += sorted(glob.glob(os.path.join(d, '*.tsv')))
    return got


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('files', nargs='*')
    for f in ('old', 'new', 'dry', 'josa'):
        ap.add_argument('--' + f, action='store_true')
    ap.add_argument('--log')
    ap.add_argument('--table', default=TABLE)
    a = ap.parse_args()
    rules, english, changed, notes, wrong, unknown = load_table(a.table), English(), [], [], [], 0
    names = {to for _, to, _ in rules if '\\' not in to}
    todo = files(a)
    if not todo:
        ap.error('고칠 파일이 없다')
    for path in todo:
        stem = os.path.basename(path)[:-4]
        raw = open(path, encoding='utf-8', newline='').read()
        lines = raw.split('\n')
        for i, ln in enumerate(lines):
            key, tab, text = ln.partition('\t')
            if not tab or key.startswith('#'):
                continue
            if a.josa:
                wrong += ['%s:%s  %s' % (stem, key, w) for n in names if n in text for w in bad_josa(text, n)]
                continue
            if not any(rx.search(text) for rx, _, _ in rules):
                continue
            en, guid = english.find(stem, key)
            unknown += en is None
            here = []
            new = apply(text, en, rules, here)
            if new != text:
                lines[i] = key + '\t' + new
                changed.append((stem if (stem, key) in english.num else path, key, guid, text, new))
                notes += ['%s:%s  %s' % (stem, key, x) for x in here]
        if not a.dry and not a.josa and '\n'.join(lines) != raw:
            with open(path, 'w', encoding='utf-8', newline='') as f:
                f.write('\n'.join(lines))
    if a.josa:
        print('\n'.join(wrong + ['조사가 받침과 어긋난 자리 %d곳 (파일 %d개)' % (len(wrong), len(todo))]))
        return 1 if wrong else 0
    if a.dry:
        for c, k, _, x, y in changed:
            print('%s:%s\n  - %s\n  + %s' % (c, k, x, y))
    if a.log:
        with open(a.log, 'a', encoding='utf-8') as f:
            f.writelines('\t'.join(r) + '\n' for r in changed)
    for x in notes:
        print('조사 확인: ' + x)
    print('파일 %d개에서 %d줄 %s%s' % (len(todo), len(changed), '바뀔 것이다' if a.dry else '고쳤다',
                                   ' · 영어를 못 찾은 줄 %d개(조건 없는 규칙만 적용)' % unknown if unknown else ''))
    return 0


if __name__ == '__main__':
    sys.exit(main())
