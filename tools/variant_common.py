"""Shared by the option editions: who is covered, how each speaker stands to the player, which lines to rewrite.

해병문학체판 (RTKO-38) rewrites `astartes` only, 경상하이고딕판 (RTKO-48) all three groups.
Named speakers are listed below. Spoken lines whose speaker column is empty (`?`) come from
work/variants/speakers/lines.tsv (RTKO-50) when that file is there; without it only named speakers are used.
"""
from __future__ import annotations
import collections, json, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W = os.path.join(ROOT, 'work')
UNNAMED = os.path.join(W, 'variants', 'speakers', 'lines.tsv')  # GUID, group, person, speaker name, solo/mixed, scene, note

HIERONYMUS = {'FootfallZandorDrusian', 'FootfallZandorDrusian_Hieronimus_Ch04', 'Bishop'}  # Bishop = 대관식의 히에로니무스
CHAPLAIN = {'SideQuestChaplain', 'Footfall_Chaplain_Ch04'}
STELLA = {'StellaCompanion', 'StellaCompanion_AZ_Spikes', 'StellaCompanion_AZ_DoorAppear', 'Sisterling'}  # DLC 4 동료 스텔라, 한 몸의 이지스
LUCIUS = {'Lucius_Neutral_BloodAngelsShip', 'Lucius_Neutral_AnomalyZone', 'Lucius_Support_NPC', 'Lucius_Neutral_BAT',
          'Lucius_MeleeRanged_Teleportarium'}                                                # DLC 4 청종자를 이끄는 루시우스
BERNART = {'DLC4_Bernart', 'ST_Bernart'}                                                     # DLC 4 고해사제
CLAUDIUS = {'BA_Claudius'}                                                                   # DLC 4 늙은 고해사제
PRIESTS = {'hieronymus': HIERONYMUS, 'chaplain': CHAPLAIN, 'stella': STELLA, 'lucius': LUCIUS, 'bernart': BERNART, 'claudius': CLAUDIUS}
GROUPS = {
    'astartes': {'UlfarCompanion', 'UlfarInPrison', 'UlfarNPC_Naked', 'Torbald_WarCouncil', 'Uralon_Companion', 'Blood_Raven',
                 'DarkApostleVision', 'DarkApostleMob', 'RegindSpacewolfMarine_Ranged', 'RegindSpacewolfMarine_Melee',
                 'HalbrandtSpacewolfMarine_WarCouncilKTC', 'HalbrandtSpacewolfMarine', 'ChaosSpacemarine_Preacher_Ranged',
                 'HellBrute_UlfarQuest', 'UlfarCompanion_Level47_ExportedPregen'},
    'sororitas': {'ArgentaCompanion', 'ArgentaCompanion_2lvl', 'SororitasCompanion'},
    'ecclesiarchy': set().union(*PRIESTS.values()) | {
        'ShipConfessorPeaceful', 'HumanPreacher_Ranged_VoidshipTempleAmbush', 'Priest',       # 고해사제 아달베르트
        'HumanZeke_MeleeRanged_VoidshipTempleAmbush', 'TheAlly_MeleeRanged_VoidshipTempleAmbush',  # 성소 수련자 지크 · 흐로트코
        'FW_HideAndSeek3_TruePriest_Male', 'FW_HideAndSeek3_FakePriest_Male',                 # 봉건 세계 사제 둘
        'SoulMark_Faith_Cardinal', 'VC_CardinalWitness_male', 'APA_ServoSkullScriptor',       # 추기경들
        'VC_ZealotWitness_female', 'Confessor_Chaos', 'Confessor_Death'},                     # 시스터 주쓰 · 고해사제들
}
MISLABELLED = {  # GUID -> who really speaks, by the portrait the game shows
    '787e56a8-9823-4fe7-9f4c-9ad3c2a3bb77': 'DLC4_Bernart', 'bc240dd1-be92-4a6f-85dd-36e950a9a6fd': 'DLC4_Bernart',  # not Stella
    '18ba9258-d2ff-4e0c-8da3-7c67fff4d14a': 'DLC4_Bernart', '4a72cabb-2123-4586-94bf-61d339812916': 'DLC4_Bernart',  # not Idira
    '240cee1c-815d-406a-87a5-0e7f761c091e': 'StellaCompanion',                                                       # her voice, not Jae's
    '6b5d27a0-5baf-4e12-83bc-4214a062ae79': 'UlfarCompanion',                                                        # not Vigdis
    '088263c4-ac60-49a0-a8c2-94ad9bd5e189': 'Lucius_Neutral_BloodAngelsShip',                                        # not Bernart
    '5caa6640-ac0b-4a48-97d8-1920a2e6af8f': 'Lucius_Neutral_BloodAngelsShip',                                        # not Claudius
    'b0a69be0-3225-429a-a6eb-fa2e3bc5e3e4': 'GW_Bonesinger',                                                         # an Aeldari, not Stella
}

FIRST_SCENES = ('Ch3/Chasm/UlfarPrison', 'Ch3/CommorraghStreets/UlfarWhatTheHell')
SCORN = re.compile(r"\b(mortal|pup|whelp|cub|little one|reek|corrupt|heretic|traitor|unwise|warned you|threat|insult|do not utter|comeuppance|arrogant)\b", re.I)
HOSTILE_SCENES = ('ConfrontCorruption',)  # Ulfar turns on a corrupted Rogue Trader


def stage(speaker, path, english):
    """Relationship of the Astartes speaker to the Rogue Trader for this line (drives 반말 vs 다나까)."""
    if speaker.startswith('Ulfar'):
        if speaker == 'UlfarInPrison' or any(x in path for x in FIRST_SCENES):
            return 'first'
        return 'scorn' if SCORN.search(english) or any(x in path for x in HOSTILE_SCENES) else 'superior'
    if speaker.startswith(('Torbald', 'Regind', 'Halbrandt')):
        return 'ally'
    if speaker == 'Blood_Raven':
        return 'aloof'
    if speaker == 'Uralon_Companion':
        return 'reverent'
    return 'hostile'

CHILD = re.compile(r'/AZ_StellaRedZone_dialogue/(?!Cue_(?:0014|0056|0061|0062|0063|0064|0065|0066|55|66|67|69)_)')  # a child speaks there, but for these cues


def role(group, speaker, path, english):
    """`stage` for every group: Sisters and each named priest have one manner, whoever they talk to."""
    if group == 'astartes':
        return stage(speaker, path, english) if speaker in GROUPS['astartes'] else 'other'  # RTKO-50 line of a nameless marine
    if group == 'sororitas':
        return 'sister'
    if speaker in STELLA and CHILD.search(path):
        return 'child'
    return next((k for k, names in PRIESTS.items() if speaker in names), 'priest')


Line = collections.namedtuple('Line', 'id group speaker stage scope person scene english korean source')  # source = chunk group


def unnamed():
    """GUID -> (group, person, speaker name of the same person, 'solo'|'mixed') from RTKO-50; {} while there is no file."""
    got = {}
    if os.path.exists(UNNAMED):
        for ln in open(UNNAMED, encoding='utf-8'):
            p = [c.strip() for c in ln.rstrip('\n').split('\t')]
            if len(p) >= 5 and p[1] in GROUPS:  # skips comments and the header row
                got[p[0]] = (p[1], p[2], p[3], 'mixed' if p[4] == 'mixed' else 'solo')
    return got


def lines(groups, with_unnamed=False):
    """Translated lines of these groups in game order. scope 'mixed' = other people's words or narration share the line.

    A chunk without an out/ file is not translated yet: skipped. When a game update sends a line through a second
    chunk (work/chunks/u172-edit), the later translation replaces the earlier one, as in build.py.
    """
    group_of = {s: g for g in groups for s in GROUPS[g]}
    extra = unnamed() if with_unnamed else {}
    m = json.load(open(os.path.join(W, 'manifest.json'), encoding='utf-8'))
    found = collections.OrderedDict()
    for c in m['chunks']:
        g, cid = c['group'], c['id']
        out = os.path.join(W, 'out', g, cid + '.tsv')
        if not os.path.exists(out):
            continue
        src = {}
        for ln in open(os.path.join(W, 'chunks', g, cid + '.src.tsv'), encoding='utf-8'):
            if not ln.startswith('#'):
                p = ln.rstrip('\n').split('\t', 2)
                src[p[0]] = (p[1], p[2])
        kl = [ln.rstrip('\n').split('\t') for ln in open(os.path.join(W, 'chunks', g, cid + '.keys.tsv'), encoding='utf-8')]
        keys = {r[0]: r[1] for r in kl}
        paths = {r[0]: r[2] for r in kl if len(r) > 2}
        for ln in open(out, encoding='utf-8'):
            p = ln.rstrip('\n').split('\t', 1)
            if len(p) != 2 or p[0] not in src or p[0] not in keys:
                continue
            (speaker, english), gid, path = src[p[0]], keys[p[0]], paths.get(p[0], '')
            speaker = MISLABELLED.get(gid, speaker)
            group, person, same, scope = extra.get(gid, ('', '', '', 'solo'))
            if speaker in group_of:
                group, same = group_of[speaker], speaker
            if group in groups:
                found[gid] = Line(gid, group, speaker, role(group, same, path, english), scope, person, path, english, p[1], g)
    return list(found.values())


def tags(t):
    t = re.sub(r'\{(mf|rt_mf|nc)\|[^}]*\}', r'{\1}', t)
    return sorted(re.findall(r'\{[^}]*\}|<[^>]*>', t)), t.count('\\n')
