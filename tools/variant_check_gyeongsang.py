"""경상하이고딕판 검사 (RTKO-48): 의문사 없는 '-노', 금지어, 태그 · 서술 보존, 높낮이, 길이.

usage: variant_check_gyeongsang.py FILE.tsv...   check `GUID<TAB>text` files against the standard edition
       variant_check_gyeongsang.py               check work/variants/gyeongsang/overlay.tsv
       variant_check_gyeongsang.py --show-no [FILE.tsv...]   also print every sentence with '-노', for a person to read
       variant_check_gyeongsang.py --self-test

E = must be fixed before release (exit status 1), W = a person looks at it.
"""
from __future__ import annotations
import collections, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from variant_common import GROUPS, W, lines, tags  # noqa: E402

OVERLAY = os.path.join(W, 'variants', 'gyeongsang', 'overlay.tsv')

# --- '-노' ---------------------------------------------------------------------------------------------------------
# 표준 번역 전체에서 '노'로 끝나는 말은 이 명사들뿐이다. 그 밖의 '…노'는 의문형 어미로 본다.
NO_NOUNS = ('분노', '격노', '진노', '농노', '인페르노', '모노', '마그노', '로노', '카르노', '골디노', '라에타노', '제노',
            '카지노', '피아노', '나노', '도미노')
NU_NOUNS = ('비누', '누누', '카누')
# 의문사로 시작하는 어절. '머리 · 머물다 · 누나 · 언제나 · 누군가 · 와락' 같은 말은 뺀다.
WH = re.compile(
    r'^(?:(?:머|뭐)(?![리물금나뭇무슴저잖]|지\s*않|지않)|뭘|뭔|멀(?=$|로|라꼬)|머를|무슨|무신|무엇|무어|무얼|문\s?일'
    r'|와(?=$|이리|이래|이라|이카|그리|그래|그라|그카|저래|저라|저카|안$|안\s|하필|요$|예$|노$)'
    r'|왜|우째|우짜|우짤|우예|우얄|어째|어쩌|어쩐|어찌|어떻|어떤|어떠|어데|어디|어딨|어뎄|어느'
    r'|언제(?!나|든|고$)|누(?=$|가|구|굴|군|를|한테|더러|보고|하고|랑|고$|꼬$|라꼬|라고|십니|신교|신지|인지)(?!구나|구든|군가|가\s*됐든)'
    r'|몇|얼마|얼매|얼만|만다꼬|말라꼬|뭐할라꼬|머할라꼬)')
ANY = re.compile(r'^(?:누|어데|어디|언제|머|뭐|무엇|무어|어느).*(?:나|도)$')
CONCEDE = re.compile(r'(?:든|든지|든가|든동|더라도|[어아여해라]도)$')
# '이지스는 와... 속이 안 시원하노?', '와 그리... 심각하노?' are one question
PAUSE = re.compile(r'(?<![가-힣])((?:와|왜|우째|머|누가|어데|언제|무신)(?:\s[가-힣]*[^\s노고나가다더꺼제라예요.]){0,2}|(?:와|왜)[,\s][^.!?…"]*[^\s노고나가다더꺼제라예요.,])(?:\.{3}|…)\s+(?=[^.!?…"]*\?)')
SENT = re.compile(r'(?<=[.!?…])["\'”’)]*\s+|\\n|\n|["“”]')

# --- 금지어 --------------------------------------------------------------------------------------------------------
BANNED = [
    ('일베말', r'(?<![가-힣])이기야|이기이기|(?<![가-힣])노무(?!자|관리)|(?<![가-힣])운지|응디|일게이|게이야|앙망|홍어|슨상|통구이|부엉이\s*바위|재기해'),
    ('영화대사', r'시다바리|하와이|마이\s*(?:무따|묵었다|뭇다)|아부지\s*(?:머|뭐)\s*하시노|느그\s*서장|살아\s*있네'),
    ('영상유행어', r'마따\s*마따|맞다\s*맞다|라이라이|차차차|춘식|달콤한\s*로우\s*고딕|철의\s*축복이다|할\s*건\s*해야'),
    ('해병문학', r'아쎄이|기열|찐빠|짜세|따흐|긴빠이|역돌격|해병수육|오도해병'),
    ('비하', r'문디|빙시|병신|등신|벙어리|귀머거리|절름발이|곰보|언청이|가시나|(?:잡|썅|쌍|미친|망할)\s?년(?!\s?(?:동안|간|전|뒤|후))|염병|깜둥이|짱깨|쪽바리'),
    ('성적인 욕', r'씨발|씨팔|씨바|시발(?!점)|씨부랄|씹(?:새|할|팔|창)|(?<![가-힣])좆|니미|니기미|느금|(?<![가-힣])[니너지]\s?(?:애미|에미)|창녀'),
    ('비속어로 읽힘', r'(?<![가-힣])(?:지|내|니|제|네|저|그)\s(?:보지|자지)(?![가-힣])'),
]
CURSE = re.compile(r'새끼|지랄|존나|미친\s?(?:놈|년|것|새끼|소리)|썩을|빌어묵을|(?<![가-힣])망할(?!\s?(?:끼|거|기|것|수|낀|뿐|판|리|때|테))|아가리')  # 지시서의 '거친 말'
OTHER_DIALECT = [
    ('전라', r'당께|랑께|긍께|거시기|허벌나|겁나게|아따|오메|(?<![가-힣])시방|부렀|부러야|잉[.!?~]'),
    ('충청', r'[했었았겠됐]어유|이유[.!]|[가-힣]구먼유|뭐여|그려[.!?]|[가-힣]겨\?'),
    ('경북', r'니껴|이껴|(?<![가-힣])마카(?![가-힣])|(?<![가-힣])우예|에나로|(?<![가-힣])에나(?![가-힣])'),
    ('강원 · 제주 · 북녘', r'드래요|하영|혼저|수다[.!]|갔수|았수|었수|간나|(?<![가-힣])내래(?!이)|합네다|습네다'),
]

HIM = r'(?<![가-힣])(?:글마|점마|절마|일마)'

# --- 높낮이 --------------------------------------------------------------------------------------------------------
HAO_VERBS = ('보소', '하소', '가소', '오소', '두소', '마소', '주소', '드소', '으소')

HAO_YO = re.compile(r'([가-힣]*(?<!눈)(?:되|보|주|꾸|시|히|하|지내|떠나|모자라|달래|깨|모르|부르|아프|(?<![누내니])가|오|기다리|드리|버리|시키|여기|가르치|치)|(?<![가-힣])[아비])요(?=[\s,.!?…"]|$)')


def batchim(ch):
    """Index of the final consonant (0 none, 4 ㄴ, 17 ㅂ, 20 ㅆ ...)."""
    return (ord(ch) - 0xAC00) % 28 if '가' <= ch <= '힣' else 0


def level(w):
    """'high' 하십시오체 · 해요체, 'mid' 하오체, 'both' 합시다, '' anything else. Standard and Gyeongsang endings."""
    if len(w) < 2:
        return ''
    before, last = w[-3] if len(w) > 2 else '', w[-1]
    if w.endswith(('니다', '니까', '니더', '니꺼')):
        return 'high' if before and batchim(before) == 17 else ''    # 합니다 · 합니꺼, not 그러니까 · 니꺼
    if w.endswith(('십시오', '심더', '심꺼', '이소', '죠')):
        return 'high'
    if w.endswith(('시다', '시더')) and before and batchim(before) == 17:
        return 'both'
    if len(w) > 2 and w.endswith(('거요', '끼요', '기요', '이요')) or w in ('거요', '끼요', '기요'):
        return 'mid'
    if w == '아요':    # 하오체 '안다' ('내도 아요'); 해요체 is 알아요 · 압니더
        return 'mid'
    if last in '요예' and w != '아예' and w[-2] in '아어여해지네데세에까래게돼와워봐줘겨라군고나':
        return 'high'
    if len(w) > 2 and last == '예' and not w.endswith(('노예', '명예', '공예', '무예', '기예', '곡예', '후예')):    # 그럼예, 말입니더예
        return 'high'
    if last == '오' and w[-2] in '하가보주되이마시리으니르크쓰' and not w.endswith(('라디오', '시나리오', '비디오', '피델리오')):
        return 'mid'
    if last == '소' and (batchim(w[-2]) in (6, 7, 9, 10, 11, 15, 18, 19, 20, 22, 25, 26, 27) or w.endswith(HAO_VERBS)):
        return 'mid'
    if w.endswith('구려') or (last == '교' and w[-2] in '능는인은던큰된'):
        return 'mid'
    return ''


def levels(t, hao=False):
    """hao: the speaker uses 하오체, where '-요' after a vowel is the dialect of '-오' (안 떠나요 = 안 떠나오)."""
    return {'mid' if hao and w.endswith('요') and level(w) else level(w)
            for v in variants(speech(t)) for s in SENT.split(v) for w in words(s or '')} - {''}


def variants(t):
    """The line as each player gender reads it, other markup removed."""
    for k in (0, 1):
        s = re.sub(r'\{(?:mf|rt_mf|nc)\|([^|}]*)\|([^}]*)\}', lambda m: m.group(k + 1), t)
        yield re.sub(r'\{/?[ngd](?:\|[^}]*)?\}|\{(?!name)[^}]*\}|<[^>]*>', '', s)


def words(sentence):
    # '먼 지랄이고?' = 무슨 지랄이냐. 먼 also means 'far', so it is a question word only before these nouns.
    sentence = re.sub(r'(?<![가-힣])먼(?=\s(?:지랄|소리|일|말|짓|수작|헛소리|개소리))', '무신', sentence)
    return [w for w in (x.strip('.,!?…~—-:;\'"“”‘’()[]') for x in re.split(r'\s+', sentence)) if w]


def asks(asked, w):
    """Is a question word in force after reading w? '어데든 · 누구한테나 · 머가 오든 · 우째 해도' ask nothing."""
    if ANY.search(w) or CONCEDE.search(w):
        return False
    return asked or bool(WH.match(w))


def stray_no(t):
    """Words ending in '-노' whose sentence has no question word before them."""
    bad = []
    for v in dict.fromkeys(variants(t)):
        for s in SENT.split(PAUSE.sub(r'\1 ', v)):
            asked = False
            for w in words(s or ''):
                asked = asks(asked, w)
                if w.endswith('노') and w != '노' and not asked and not w.endswith(NO_NOUNS):    # '노' alone is an oar
                    bad.append(w)
                elif w.endswith('누') and not w.endswith(NU_NOUNS) and w != '누':
                    bad.append(w)
    return list(dict.fromkeys(bad))


INNER = re.compile(r'(?:[는은인던을할될갈올볼줄쓸란진한운긴킨]지|건지|[냐노라다가]고|[냐노라다가]꼬)(?:도|는|를|만)?$')  # '무슨 짓을 했는지 아나?'


def endings(t):
    """(word, has question word, is a question, the question word belongs to an inner clause) for the last word of every sentence."""
    for v in dict.fromkeys(variants(t)):
        for m in re.finditer(r'[^.!?…\n"“”]+[.!?…]*', v.replace('\\n', '\n')):
            ws = words(m.group())
            if ws:
                at = [i for i, w in enumerate(ws) if WH.match(w)]
                yield ws[-1], bool(at), '?' in m.group(), bool(at) and any(INNER.search(w) for w in ws[at[-1]:-1])


def speech(t):
    return re.sub(r'\{n\}.*?\{/n\}', ' ', t, flags=re.S)


def narration(t):
    """Narration segments, with quotes inside them blanked (a quote there is somebody speaking)."""
    return [re.sub(r'"[^"]*"', '""', x) for x in re.findall(r'\{n\}(.*?)\{/n\}', t, flags=re.S)]


# a syllable ending in ㄴ or ㄹ, as before '것': 중요한 (기는), 묵을 (기를); not '이 기'
ADNOMINAL = '[%s]' % ''.join(chr(c) for c in range(0xAC00, 0xD7A4) if (c - 0xAC00) % 28 in (4, 8))
# nouns that also make a verb: 'X와 Y' must not turn into 'X하고 Y'
HADA = (r'(용맹|용기|기억|존경|분노|증오|복수|기도|배교|반역|배신|타락|정화|전쟁|전투|저주|심판|회개|찬양|맹세|명령|희생|헌신|봉사|고백|참회|파괴|학살'
        r'|약탈|의심|사랑|행복|절망|승리|패배|신뢰|충성|복종|순종|경배|숭배|구원|지배|통치|교만|오만|순결|고결|비겁|강인|위대|신성|불결|추악|나약|무지)')


def glossary():
    """[(English pattern, Korean)] of names and setting terms. A name counts only in its capitalised form: 'crushing blow' is not Crushing Blow."""
    out = {}
    for name in ('names', 'dlc4', 'terms.override', 'setting'):
        path = os.path.join(os.path.dirname(W), 'glossary', name + '.tsv')
        for ln in open(path, encoding='utf-8') if os.path.exists(path) else ():
            q = ln.rstrip('\n').split('\t')
            if len(q) > 1 and ln[0] != '#' and len(q[0]) > 2 and len(q[1]) > 1 and re.search('[가-힣]', q[1]):
                out[q[0], q[1]] = re.compile(r'(?<![A-Za-z])%s(?![A-Za-z])' % re.escape(q[0]), re.I if name == 'setting' else 0)
    return [(rx, ko) for (_, ko), rx in out.items()]


def lost_terms(text, std, english, terms):
    """Glossary names and terms of the standard line that the new line no longer has."""
    # word by word, without particles: '풋폴의 그림자 구역' may become '풋폴 그림자 구역'
    lost = {ko for rx, ko in terms if ko in std and ko not in text and rx.search(english)
            and any(w not in text for w in (re.sub(r'(?<=.)(?:들의|들|의|께서)$', '', w) for w in ko.split()) if w not in ('친히', '이자'))}
    return sorted(k for k in lost if not any(k != x and k in x for x in lost))


# '세 번 · 열두 명 · 수천 년': the numeral before a counter ('한 번' often becomes '함' and is left out)
NUMERAL = ('수십|수백|수천|수만|몇십|몇백|몇천|두|세|네|다섯|여섯|일곱|여덟|아홉|열한|열두|열세|열네|열다섯|열여섯|열일곱|열여덟|열아홉|열|스물\\S?|스무|서른|마흔|쉰'
           '|예순|일흔|여든|아흔|[이삼사오육칠팔구]?십[일이삼사오육칠팔구]?|[이삼사오육칠팔구]?백|[이삼사오육칠팔구]?천|[이삼사오육칠팔구]?만(?!날|해)|둘|셋|넷')
COUNTER = '번|명|년|개(?!골)|달|날|시간|척|마리|배|걸음|곳|대|세기|분|초|주|가지|발|사람|놈|형제|킬로|미터|일|세대|전쟁|째|자루|갈래|해|살|밤|행성|교단|챕터'
SAME = {'두': '둘', '세': '셋', '네': '넷', '스무': '스물', '몇십': '수십', '몇백': '수백', '몇천': '수천', '서': '셋', '너': '넷'}


def numerals(t):
    found = re.findall(r'(?<![가-힣])(%s|서|너)\s?(?:번째|%s)' % (NUMERAL, COUNTER), t) + re.findall(r'(?<![가-힣])(둘(?!러|\s(?:수|순|생각|작정|것|테|리|걸))|셋|넷|다섯|여섯|일곱|여덟|아홉|수백|수천|수만(?!은|\s없)|수십)', t)
    if not re.search(r'(?<![가-힣])네\s?(?:번|명|개|척|마리|시간|곳|가지|달)|넷', t):
        found = [x for x in found if x != '네']  # '네 형제' = your brother
    return {SAME.get(x, x) for x in found}


# prayers, hymns and battle cries stay as they are
LITURGY = re.compile(r'(?:소서|나이다|리이다|니이다|기를|길|위하여|영광을?|찬미하라|보우하\S*|이여|자여)(?=[\s.,!…"]|$)|노라|리니|느니|헤이두르|당신을 뵙')


STANDARD_END = ('니다', '니까', '십시오', '군요', '네요', '세요', '까요', '래요', '나요', '예요', '죠')


def untouched(text, std):
    """Sentences of the standard line that the new line keeps word for word, or nearly so."""
    def sentences(t):
        for v in dict.fromkeys(variants(speech(t))):
            for s in SENT.split(v):
                if s and words(s):
                    yield s.strip(), words(s)
    new, kept = [w for s, w in sentences(text)], []
    for s, ws in sentences(std):
        best = max((sum(w in n for w in ws) / len(ws) for n in new), default=0)
        if not LITURGY.search(s) and (best == 1 and len(ws) >= 3 or best >= 0.8 and len(ws) >= 5):
            kept.append(s)
    return list(dict.fromkeys(kept))


def check(text, std, group='astartes', scope='solo', stage='', english='', terms=()):
    out = []
    for s in untouched(text, std) if scope != 'mixed' else ():
        out.append(('W', '약함', '일반판 문장이 거의 그대로다: ' + s[:40]))
    for ko in lost_terms(text, std, english, terms):
        out.append(('W', '용어', '일반판의 말이 없다: ' + ko))
    for d in set(re.findall(r'\d+', speech(std))) - set(re.findall(r'\d+', speech(text))):
        out.append(('W', '숫자', '일반판의 수가 없다: ' + d))
    for n in sorted(numerals(speech(std)) - numerals(speech(text))):
        out.append(('W', '숫자', '일반판의 수가 없다: ' + n))
    say = speech(text)
    plain = ' '.join(dict.fromkeys(variants(text)))
    std_plain = ' '.join(dict.fromkeys(variants(std)))
    for name in ('이지스', '스텔라'):    # '내'를 이름으로 바꾸면 말하는 사람이 달라진다
        if max(v.count(name) for v in variants(text)) > max(v.count(name) for v in variants(std)):
            out.append(('W', '이름', '일반판에 없는 이름을 넣었다: %s' % name))
    aside = re.sub(r'\{(?:mf|rt_mf)\|[^}]*\}', ' ', speech(english))
    if re.search(r'\{(?:mf|rt_mf)\|[^}]*%s' % HIM, text) or (re.search(HIM, say) and re.search(r'\b(?:she|her|hers|herself)\b', aside, re.I)
                                                          and not re.search(r'\b(?:he|him|his|himself|they|them|their)\b', aside, re.I)):
        out.append(('W', '남녀', "'글마 · 점마 · 일마'는 남자한테 쓰는 말이다"))
    for w in stray_no(text):
        out.append(('E', '노', w))
    for name, rx in BANNED:
        for m in re.finditer(rx, plain):
            if m.group() not in std_plain:
                out.append(('E', name, m.group()))
    if tags(text) != tags(std):
        out.append(('E', '태그', '%s != %s' % (tags(text), tags(std))))
    elif narration(text) != narration(std):
        out.append(('E', '서술', '서술이 일반판과 다르다'))
    for name, rx in OTHER_DIALECT:
        for m in re.finditer(rx, plain):
            if m.group() not in std_plain:
                out.append(('W', '다른 지역 말 (%s)' % name, m.group()))
    hao = stage in ('chaplain', 'claudius')
    now, was = levels(text, hao), levels(std)
    if now and not was and not (now == {'mid'} and hao):  # '-지 · -겠지' in a 하오체 line reads as no level
        out.append(('E' if group == 'astartes' else 'W', '높임', '일반판은 낮춤인데 높였다'))
    if was and not now:
        out.append(('W', '낮춤', '일반판은 높임인데 낮췄다'))
    if was == {'mid'} and 'high' in now or was == {'high'} and now == {'mid'}:
        out.append(('W', '높낮이', '하오체와 하십시오체가 바뀌었다'))
    if hao:
        for w in dict.fromkeys(HAO_YO.findall(say)):
            out.append(('W', '높낮이', '하오체 말끝이 해요체로 읽힌다: %s요 → %s오' % (w, w)))
    for w, asked, question, inner in endings(say):
        if question and asked and not inner and re.search(r'[하가있없었았했겠되오보자사]나$', w) and not re.search(r'(?:거|이|언제|누구)나$', w):
            out.append(('W', '의문형', '의문사가 있는데 -나: ' + w))
        if question and w.endswith('냐') and len(w) > 1:
            out.append(('W', '의문형', '표준어 -냐가 남았다: ' + w))
        if question and not asked and re.search(r'[가-힣]고$', w) and not re.search(r'(?:[다라자냐]|그리|하)고$', w):
            out.append(('W', '의문형', '의문사가 없는데 -고: ' + w))
    for rx, why in ((r'\s맨치로', '맨치로는 붙여 쓴다'), (r'[가-힣]*(?<!들)' + ADNOMINAL + r'(?<!들)\s기[는를](?![가-힣])', "'기'는 '것이'다: 기는 → 거는, 기를 → 거를"), (r'[어아여해러겨져려켜] 도(?=[,.!?\s"])', "'-어 도'는 글로 못 알아본다"), (r'(?:이에|예)예(?=[\s,.!?…"]|$)', "'이다'는 -이라예로 쓴다"),
                    (r'는 자네[.,!?]', "'…하는 자네'는 '너'로 읽힌다")):
        if re.search(rx, say) and not re.search(rx, speech(std)):
            out.append(('W', '표기', why))
    for noun in dict.fromkeys(re.findall(HADA + r'(?:와|과) ', std_plain)):
        if re.search(noun + r'하고 (?!있|싶|나[서면])', say) and not re.search(noun + '하고', std_plain):
            out.append(('W', '표기', "'%s하고'가 동사로 읽힌다" % noun))
    flat, std_flat = ' '.join(variants(say)), ' '.join(variants(speech(std)))
    # '지랄하네 · 웃기고 자빠졌네' is a jeer, not a leftover 하게체 ending
    if len(re.findall(r'(?<!자빠졌)(?<!앉았)(?<!지랄하)(?<!기가 차)(?<!부었)(?<!갑)네(?=[.!,…"]|$)', flat)) > len(re.findall(r'(?:군|구나|구먼|로다|네요|걸)(?=[.!,…"]|$)', std_flat)):
        out.append(('W', '말끝', "하게체 '-네'가 남았다"))
    if len(re.findall(r'시더(?=[\s,.!?…"]|$)', flat)) > len(re.findall(r'(?:시다|시지요|시죠|지요|까요|시겠습니까|[^하]자|야 합니다|야 하오|야 하네|야 한다)(?=[\s,.!?…"]|$)', std_flat)):
        out.append(('W', '말끝', "시키는 말(-십시오)이 권하는 말(-ㅂ시더)로 바뀌었다"))
    left = STANDARD_END if hao else STANDARD_END + ('지요', '아요', '어요', '해요', '워요', '여요', '와요', '봐요', '져요', '려요', '줘요', '돼요', '데요', '거든요', '에요')
    ends = [(s, words(s)[-1]) for v in dict.fromkeys(variants(say)) for s in SENT.split(v) if s and words(s)] if scope != 'mixed' else ()
    left = dict.fromkeys(w for s, w in ends if w.endswith(left) and level(w) == 'high' and not LITURGY.search(s))
    if left:
        out.append(('W', '말끝', '표준어 말끝이 남았다: ' + ' · '.join(left)))
    if re.search(r'니까 그래(?=[.,!?"]|$)', say):
        out.append(('W', '말끝', "'-으니까 그래'로 맺었다"))
    curses = [re.sub(r'\s', '', m) for m in CURSE.findall(next(variants(say))) if m not in std]  # '대적의 아가리' stands in the standard line
    if curses and group != 'astartes' and stage != 'stella' and now & {'high', 'mid'}:
        out.append(('W', '욕', '높임말로 하는 말에 욕이 있다: ' + ' · '.join(dict.fromkeys(curses))))
    rough = re.findall(r'새끼|지랄|존나|미친|썩을|빌어묵을|망할|대가리|주디|아가리|낯짝|모가지|글마|점마|일마|디지|택도 없|(?<![가-힣])마(?=[\s,!.])', say) if stage == 'child' else ()
    if rough:
        out.append(('W', '욕', '아이 말에 거친 말이 있다: ' + ' · '.join(dict.fromkeys(rough))))
    for m, n in collections.Counter(curses).items():
        if n > 1:
            out.append(('W', '되풀이', '%s ×%d' % (m, n)))
    if re.search(r'단디 (?:잘못|틀|미쳤|미치|속|화)', say):
        out.append(('W', '말뜻', "'단디'는 제대로 · 조심해서의 뜻이다"))
    a, b = len(re.sub(r'\{[^}]*\}|\s', '', say)), len(re.sub(r'\{[^}]*\}|\s', '', speech(std)))
    if b >= 12 and a > 1.4 * b:
        out.append(('W', '길이', '%.2f배' % (a / b)))
    for rx, most in ((r'(?<![가-힣])마(?=[\s,!.])', 1), (r'아이가', 1), (r'데이(?=[\s,.!?"]|$)', 2), (r'기라(?=[\s,.!?"]|$)', 2),
                     (r'단디', 1), (r'억수로', 1), (r'싹 다', 1), (r'퍼뜩', 1),
                     (ADNOMINAL + r'\s(?:기다|기라|깁니더|거요|거라)(?=[\s,.!?…"]|$)', 2)):
        n = len(re.findall(rx, say))
        if n > most:
            out.append(('W', '되풀이', '%s ×%d' % ('-는 기다' if ADNOMINAL in rx else re.sub(r'[^가-힣]', '', re.sub(r'\(.*?\)|\[.*?\]', '', rx)) or '마', n)))
    return out


ENDINGS = (('-는 기라', r'기라(?=[\s,.!?"]|$)'), ('-데이', r'데이(?=[\s,.!?"]|$)'), ('-래이', r'래이(?=[\s,.!?"]|$)'), ('-제', r'[가-힣]제(?=[,.!?"]|$)'),
           ('아이가', r'아이가'), ('-ㄹ 끼다', r'끼다'), ('마', r'(?<![가-힣])마(?=[\s,!.?])'))


TESTS = [  # (text, words the '-노' rule must catch)
    ('니가 누라꼬 내를 돕겠노?', []),
    ('"니 거서 머 하노?"', []), ('"와 이리 말이 많노!"', []), ('"우째 알았노, 필멸자."', []), ('"어데 있었노?"', []),
    ('"누가 그라드노?"', []), ('"언제까지 기다리야 되노?"', []), ('"이 도끼가 얼매나 무겁노?"', []), ('"무신 말이 그래 많노?"', []),
    ('"누더러 약하다 카노?"', []), ('"몇 놈이나 남았노?"', []), ('"몇이나 남았노?"', []), ('"얼매나 좋노!"', []), ('"머가 오든 와 겁을 내노?"', []),
    ('"어데든 잘 가노."', ['가노']), ('"누구한테나 잘하노."', ['잘하노']), ('"머가 기다리든 잘 싸우노!"', ['싸우노']), ('"우째 해도 잘 되노."', ['되노']),
    ('"{name}, 와 그라노?"', []), ('"이기 다 무슨 소리고?"', []), ('"뭘 보노?"', []),
    ('"날씨 좋노."', ['좋노']), ('"에트바테르, 잘 싸우노!"', ['싸우노']), ('"맞노?"', ['맞노']), ('"머리가 좋노."', ['좋노']),
    ('"머물 데가 있노."', ['있노']), ('"누나가 오노."', ['오노']), ('"언제나 이기노."', ['이기노']), ('"누군가 오노."', ['오노']),
    ('"머 하나? 잘 싸우노."', ['싸우노']), ('"와락 달려드노."', ['달려드노']), ('"내 분노는 안 식는다."', []), ('"이기 내 분노!"', []),
    ('"인페르노!"', []), ('"그 농노, 살려 줘라."', []), ('"내 명하노라."', []), ('"그분께 비노니, 지켜 주소서."', []),
    ('"{mf|가노|간다}."', ['가노']), ('{n}울파르가 웃는다.{/n} "잘 싸우누."', ['싸우누']), ('"맹세하노\\n머 하노"', ['맹세하노']),
    ('"이지스는 와... 속이 안 시원하노?"', []), ('"와... 잘 싸우노!"', ['싸우노']), ('"머... 잘 싸우노. 맞나?"', ['싸우노']),
    ('"노 젤 잘 젓는 놈을 내보낼 끼가?"', []), ('"와 그리... 심각하노?"', []), ('"와, {name}, 저놈이 저... 더러운 주디 놀리게 놔두노?"', []), ('"{name}, 와 저 빌어묵을 놈이 저... 더러운 주디 놀리게 놔두노?"', []), ('"와 이라노... 잘 싸우노?"', ['싸우노']),
    ('"어느 놈이 {g|Encyclopedia:Xenos}제노스{/g} 편을 드노?"', []), ('"{g|Encyclopedia:Xenos}제노스{/g}가 많노."', ['많노']),
]
RULES = [  # (text, standard, group, codes expected)
    ('"가자."', '"가세."', 'astartes', set()),
    ('"가입시더."', '"가세."', 'astartes', {'높임', '말끝'}),
    ('"가입시더, 로드 캡틴."', '"갑시다, 로드 캡틴."', 'sororitas', set()),
    ('"맹세합니더."', '"맹세합니다."', 'sororitas', set()),
    ('"맹세한데이."', '"맹세합니다."', 'sororitas', {'낮춤'}),
    ('"보소, 각하."', '"보시오, 각하."', 'ecclesiarchy', set()),
    ('"고마워요. 와 줬네예."', '"고마워요. 와 줬군요."', 'ecclesiarchy', {'말끝'}),
    ('"내도 그렇게 생각하요. 아능교?"', '"나도 그렇게 생각하오. 아시오?"', 'ecclesiarchy', set()),
    ('"내가 맡겠심더."', '"내가 맡겠소."', 'ecclesiarchy', {'높낮이'}),
    ('"피델리오가 받을 끼요."', '"피델리오가 받을 거요."', 'ecclesiarchy', set()),
    ('"손님 두고 한 말은 아니었소."', '"손님을 두고 한 말은 아니오."', 'ecclesiarchy', set()),
    ('"몬 찾았을 끼다."', '"못 찾았을 거요."', 'ecclesiarchy', {'낮춤'}),
    ('"그라이까네 성소가 필요하다."', '"그러니까 성소가 필요하네."', 'astartes', set()),
    ('"이기야!"', '"이것이다!"', 'astartes', {'일베말'}),
    ('"무거운지 들어 봐라."', '"무거운지 들어 보게."', 'astartes', set()),
    ('"아쎄이!"', '"필멸자!"', 'astartes', {'해병문학'}),
    ('{n}웃는 기라.{/n} "가자."', '{n}웃는다.{/n} "가세."', 'astartes', {'서술'}),
    ('"{g|A}제국{/g}이다."', '"{g|B}제국{/g}이네."', 'astartes', {'태그'}),
    ('"머 하나?"', '"무엇을 하나?"', 'astartes', {'의문형'}),
    ('"니 늑대고?"', '"자네 늑대인가?"', 'astartes', {'의문형'}),
    ('"긍께 가자."', '"그러니 가세."', 'astartes', {'다른 지역 말 (전라)'}),
    ('"겁쟁이 맨치로 숨었다."', '"겁쟁이처럼 숨었네."', 'astartes', {'표기'}),
    ('"장례 치러 도, 에트바테르."', '"장례를 치러 주게, 에트바테르."', 'astartes', {'표기'}),
    ('"충성하는 자네."', '"충성하는 자로군."', 'astartes', {'표기'}),
    ('"그래 해 도 된다."', '"그렇게 해도 되네."', 'astartes', {'표기'}),
    ('"그분은 신이 아이네."', '"그분은 신이 아니네."', 'astartes', {'말끝'}),
    ('"그분은 신이 아이다."', '"그분은 신이 아니네."', 'astartes', set()),
    ('"겁이 없네, 니."', '"겁이 없군, 자네."', 'astartes', set()),
    ('"단디 잘못 짚었다."', '"단단히 잘못 짚었네."', 'astartes', {'말뜻'}),
    ('"이기 먼 지랄이고?"', '"이게 무슨 짓이냐?"', 'astartes', set()),
    ('"그 먼 데까지 잘도 갔노."', '"그 먼 곳까지 잘도 갔군."', 'astartes', {'노'}),
    ('"그거는 내도 아요."', '"그건 나도 알고 있소."', 'ecclesiarchy', set()),
    ('"웃기고 자빠졌네! 기가 차네."', '"우습다!"', 'astartes', set()),
    ('"받아들이기야 어렵겠다마는."', '"받아들이기야 어렵겠지만."', 'astartes', set()),
    ('"배교하고 반역에 맞서 싸운다."', '"배교와 반역에 맞서 싸우네."', 'astartes', {'표기'}),
    ('"배교하고 도망쳤다."', '"배교하고 도망쳤네."', 'astartes', set()),
    ('"중요한 기는 그거 하나다."', '"중요한 것은 그것 하나네."', 'astartes', {'표기'}),
    ('"묵을 기를 내놔라."', '"먹을 것을 내놓게."', 'astartes', {'표기'}),
    ('"이 기를 받아라. 중요한 기 하나 있다. 싸우기는 싫다."', '"이 기를 받게. 중요한 것이 하나 있네. 싸우기는 싫네."', 'astartes', set()),
    ('"쓸데없다 카셨습니꺼?"', '"필요 없으시다고요?"', 'sororitas', set()),
    ('"그분께서 제 손을 이끄시기를. 저는 그분의 분노를 담아 복수하는 자입니다!"', '"그분께서 제 손을 이끄시기를. 저는 그분의 분노를 담아 복수하는 자입니다!"', 'sororitas', {'약함', '말끝'}),
    ('"세 번은 봐줬다. 천 년 전 일이다."', '"두 번은 봐주었네. 천 년 전 일일세."', 'astartes', {'숫자'}),
    ('"둘이가 가라. 몇천 년도 더 됐다."', '"두 명이 가게. 수천 년도 더 되었네."', 'astartes', set()),
    ('"내 말이 무신 뜻인지 알겠나?"', '"무슨 뜻인지 이해했나?"', 'astartes', set()),
    ('"와 그런 말을 하나?"', '"왜 그런 말을 하는가?"', 'astartes', {'의문형'}),
    ('"신앙의 불부터 붙이십시더."', '"신앙의 불길을 지피십시오."', 'sororitas', {'말끝'}),
    ('"그래 결판내십시더."', '"그렇게 해결합시다."', 'sororitas', set()),
    ('"황제의 빛이 우리 길을 밝혀 주시기를."', '"황제의 빛이 우리 길을 밝혀 주시기를."', 'sororitas', set()),
    ('"잘 지내요, 각하. 그기 되요?"', '"잘 있소, 각하. 그것이 되오?"', 'ecclesiarchy', {'높낮이', '낮춤'}, 'chaplain'),
    ('"날이 아이요. 참 고마운 일이요."', '"날이 아니오. 참 고마운 일이오."', 'ecclesiarchy', set(), 'claudius'),
    ('"글마가 내를 발로 찼다. 지랄이다."', '"그 사람이 나를 발로 찼어."', 'ecclesiarchy', {'욕'}, 'child'),
    ('"인자 머리 고마 자르믄 안 되나? 아프다."', '"이제 머리 그만 자르면 안 돼? 아파."', 'ecclesiarchy', set(), 'child'),
    ('"여는 이지스 영역이다."', '"여기는 내 영역이야."', 'ecclesiarchy', {'이름'}),
    ('"니도 그러냐?"', '"너도 그런가?"', 'astartes', {'의문형'}),
    ('"글마가 죄를 마이 지었다 카더군요."', '"그가 큰 죄를 저질렀다더군요."', 'ecclesiarchy', {'말끝'}),
    ('"글마가 죄를 마이 지었다 캅디더. 와 그랬겠습니꺼?"', '"그가 큰 죄를 저질렀다더군요. 왜 그랬겠습니까?"', 'ecclesiarchy', set()),
    ('"그럼예, {name}."', '"물론이에요, {name}."', 'ecclesiarchy', set()),
    ('"그기 제 일이에예."', '"그게 제 일이에요."', 'ecclesiarchy', {'표기'}),
    ('"몬 버티시믄 다 망할 끼요."', '"못 버티시면 다 망할 거요."', 'ecclesiarchy', set()),
    ('"내 보지 마라."', '"날 보지 말게."', 'astartes', {'비속어로 읽힘'}),
    ('"내를 보지 마라. 내 보고 있을 끼다."', '"날 보지 말게. 보고 있겠네."', 'astartes', set()),
    ('"명예롭게 죽었으니까 그래."', '"명예롭게 죽었으니."', 'astartes', {'말끝'}),
    ('"수백 년 동안 미친 듯이 싸웠다."', '"수백 년을 정신없이 싸웠네."', 'astartes', set()),
    ('"이 새끼, 지랄하지 마라."', '"이놈, 허튼소리 마라."', 'astartes', set()),
    ('"이 새끼, 저 새끼!"', '"이놈, 저놈!"', 'astartes', {'되풀이'}),
    ('"저 썩을 놈을 잡겠심더."', '"저놈을 잡겠습니다."', 'sororitas', {'욕'}),
    ('"아가리 닥치라, 썩을 놈아!"', '"닥쳐라, 이놈!"', 'sororitas', set()),
    ('"가시나야!"', '"여인이여!"', 'astartes', {'비하'}),
    ('"{mf|글마|글마} 농담하는 거 맞제?"', '"{mf|저 친구|저 친구} 농담하는 거지?"', 'astartes', {'남녀'}),
    ('"단디 봐라. 단디 들어라."', '"잘 보게. 잘 듣게."', 'astartes', {'되풀이'}),
]


def self_test():
    bad = 0
    for t, want in TESTS:
        got = stray_no(t)
        if got != want:
            bad += 1
            print('FAIL -노', t, 'want', want, 'got', got)
    for t, std, group, want, *stage in RULES:
        got = {c for _, c, _ in check(t, std, group, stage=(stage or [''])[0])}
        if got != want:
            bad += 1
            print('FAIL', t, 'want', want, 'got', got)
    print('self-test: %d cases, %d failed' % (len(TESTS) + len(RULES), bad))
    return bad


def main():
    if '--self-test' in sys.argv:
        sys.exit(1 if self_test() else 0)
    files = [a for a in sys.argv[1:] if not a.startswith('-')] or [OVERLAY]
    std = {r.id: r for r in lines(tuple(GROUPS), with_unnamed=True)}
    show = '--show-no' in sys.argv
    terms = glossary()
    n, asked, codes, ends = 0, 0, collections.Counter(), collections.Counter()
    for path in files:
        for ln in open(path, encoding='utf-8'):
            gid, _, text = ln.rstrip('\n').partition('\t')
            if gid not in std or not text:
                continue
            n += 1
            r = std[gid]
            asked += sum(w.endswith('노') and not w.endswith(NO_NOUNS) for v in list(variants(text))[:1] for s in SENT.split(v) for w in words(s or ''))
            if show:
                for s in SENT.split(next(variants(text))):
                    if any(w.endswith('노') and not w.endswith(NO_NOUNS) for w in words(s or '')):
                        print('노', gid, r.speaker, s.strip(), sep='\t')
            ends.update(name for name, rx in ENDINGS if re.search(rx, speech(text)))
            for level, code, detail in check(text, r.korean, r.group, r.scope, r.stage, r.english, terms):
                codes[level + ' ' + code] += 1
                print('\t'.join((level, code, gid, r.speaker, detail)))
    print('lines %d | question words ending in -노 %d, without a question word %d | %s' % (
        n, asked, codes['E 노'], dict(codes.most_common()) or 'clean'))
    print('말끝이 나오는 줄: ' + ' · '.join('%s %d%%' % (k, 100 * v / max(n, 1)) for k, v in ends.most_common()))
    sys.exit(1 if any(k.startswith('E') for k in codes) else 0)


if __name__ == '__main__':
    main()
