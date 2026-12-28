# 번역 파이프라인 규격 (RTKO-8) — 모든 도구가 따르는 공용 계약

## 폴더
| 경로 | 내용 | git |
|---|---|---|
| `src/` → `/data2/rt-ko` | `game/`, `engb/<게임 버전>/`(보관한 영어 enGB.json · Version.info), `template*/Strings/`, `ref/korean-patch/` | 제외 |
| `tools/groups.py` | 경로 → 묶음 (정본), 묶음의 앞뒤 (`family_order`) | O |
| `glossary/*.tsv` | `setting.tsv`, `system.tsv`, `voices.tsv`, `names.tsv`, `dlc4.tsv` … | O |
| `glossary/<버전>.notes.md` | 업데이트 청크 지시서에 넣는 줄거리 · 인물 설명 (청크 이름 앞머리가 같은 것) | O |
| `glossary/dialog_speakers.tsv`, `bark_speakers.tsv` | 원본에 화자가 비어 있는 대화 · 외침의 화자 | O |
| `work/chunks/<묶음>/<청크>.src.tsv` | 아스트라 입력 | 제외 |
| `work/chunks/<묶음>/<청크>.keys.tsv` | 줄 번호 → GUID | O |
| `work/chunks/<묶음>/<청크>.terms.tsv` | 청크에 나오는 용어만 | 제외 |
| `work/chunks/<묶음>/<청크>.prev.tsv` | 영어가 바뀐 줄의 옛 영어 · 지금 한국어 (업데이트 청크) | 제외 |
| `work/manifest.json` | 청크 목록·상태 | O |
| `work/out/<묶음>/<청크>.tsv` | 아스트라 출력 (번역 결과) | O |
| `work/check/` | 검사 결과 | O |
| `work/retry/` | 재번역 입력·답 (check.py `--retry`/`--merge`) | 제외 |
| `work/run/<청크>/` | 아스트라 작업 폴더·로그 | 제외 |
| `build/` | 만든 enGB.json·설치 zip | 제외 |

청크 이름: `<묶음>-<3자리 번호>` (예: `w2-act01-004`).

## 글자 이스케이프 (TSV 안)
`\` → `\\`, 줄바꿈 → `\n`. 되돌릴 때는 왼쪽부터 한 번에 훑는다 (`\\` → `\`, `\n` → 줄바꿈). 두 번에 나눠 치환하면 원문에 글자 그대로 있는 `\`+`n`(1건, `6df03cdc…`)이 깨진다. 원문에 탭은 없다.

## 청크 입력 — `<청크>.src.tsv` (UTF-8, 머리줄 없음)
```
# scene: World/Dialogs/Ch1/RaycadMinoris/RM_Governor
1	FootfallLiege	"You took your time, Lord Captain."
2	PLAYER	[Lie] I was delayed by the warp.
3	-	Bolt Pistol
```
- `#`로 시작하는 줄은 번역가에게 주는 설명이다. 번역하지 않고 출력에도 넣지 않는다. `# scene:`(폴더)는 늘 있고, 업데이트 청크에는 `# order:` · `# dialog:`(대화 이름) · `# 파일:`(화자 없는 외침의 파일 이름) · `# 앞줄:` / `# 뒷줄:`(이미 번역된 이웃 줄, `영어 -> 한국어`)이 더 있다.
- 열: `n`(청크 안 1부터 읽는 순서), `speaker`, `text`(영어, 이스케이프)
- speaker: Strings의 `speaker` 그대로 (예: `AbelardCompanion`). `Answer_*` 줄은 `PLAYER` (단 `SoulMarkShift` 설명은 `-`). 화자 없는 Cue와 따옴표로 시작하는 줄(외침 등)은 `?`, 대사가 아닌 글은 `-`.
- GUID는 넣지 않는다 (토큰 낭비). `<청크>.keys.tsv`: `n<TAB>GUID<TAB>Strings 상대 경로`.

## 청크 나누기
- 묶음은 `groups.group_of(경로)`. `skip`과 빈 줄(`''`, `Placeholder`, `draft`), 글자가 하나도 없는 줄(숫자·태그만)은 넣지 않는다 (만들 때 원문 그대로 복사).
- 장면 = 줄 파일이 들어 있는 가장 깊은 폴더. 장면은 쪼개지 않고, 경로 순서대로 이어 붙여 **청크당 약 6,000단어**(최대 9,000)로 만든다.
- 9,000단어가 넘는 장면만 줄 경계에서 자르고, 뒤 조각 머리줄에 `(2부)`처럼 표시한다.
- 장면 안 순서: 파일 번호 순, 같은 번호면 Cue → Answer.

## 청크 용어 — `<청크>.terms.tsv`
`english<TAB>korean<TAB>메모` — glossary/*.tsv 중 영어 용어가 청크 원문에 나오는 것만 (대소문자 무시, 단어 경계). `*.w1.tsv`(Silence · Echo처럼 흔한 낱말이 게임 용어인 것)는 대화가 없는 청크에만 넣는다. 업데이트에서 새로 정한 용어는 `dlc4.tsv` · `dlc4.w1.tsv`처럼 따로 둔다.

## 청크 목록 — `work/manifest.json`
```json
{"version": 1, "source_build": "1.6.1.514",
 "chunks": [{"id": "w2-act01-004", "group": "w2-act01", "words": 5980, "strings": 210, "scenes": 7,
             "hash": "<src.tsv의 sha1>", "status": "new"}]}
```
- status: `new` → `running` → `done` | `failed` | `limit`(한도 걸림) → `checked`(검사 통과)
- extract.py는 내용(hash)이 같은 청크의 status를 그대로 둔다. status를 바꾸는 것은 run_astra.py와 check.py뿐이다 (한 번에 한 프로세스).

## 사용량 기록 — `work/usage.tsv` (머리줄 없음)
`chunk<TAB>words<TAB>input<TAB>cached<TAB>output<TAB>reasoning<TAB>seconds<TAB>weekly_pct<TAB>finished_at`

## 용어집·말투표 파일 — `glossary/` (UTF-8 TSV, 첫 줄은 머리줄)
- `setting.tsv`, `system.tsv`, `names.tsv`: `english<TAB>korean<TAB>note` — korean에 `/`로 변형을 적을 수 있다 (예: `로드 캡틴/캡틴`). note에 출처·확인 여부.
- `system.w1.tsv`: 흔한 영어 낱말인 게임 용어(`turn`, `speed` 등) — 대사가 아닌 청크(w1)에만 넣는다.
- `voices.tsv`: `speaker<TAB>voice` — speaker는 Strings의 `speaker` 값 그대로, voice는 말투·호칭·성격 한 줄.

## 청크 출력 — `work/out/<묶음>/<청크>.tsv`
`n<TAB>한국어` — 입력의 모든 n이 정확히 한 번, 같은 순서, 같은 이스케이프. 머리줄·설명 금지.

## 아스트라 실행
- 지시서 = 머리말 + STYLE.md + 청크 용어 + "src.tsv를 번역해 out.tsv만 쓴다. 스크립트 작성·자체 검사 금지. 끝나면 `DONE <줄 수>`만 답한다".
- `gpt-6-astra`, `-c model_reasoning_effort="medium"`. 청크당 새 세션 하나.

## 검사 (check.py) — 실패한 줄만 재번역
- 오류: 빠지거나 겹친 n, 빈 번역, `{…}` 표시 불일치(`{g}`·`{d}`·`{n}` 안 글자와 `{mf}`·`{rt_mf}` 두 칸 내용은 제외하고 비교), `\n` 개수 불일치, HTML 태그 불일치
- 경고: 한글 없음, 영어 단어 3개 이상 연속 잔존(태그·용어 제외), 용어집 위반(원문에 용어가 있는데 정한 한국어가 없음), 길이 비율 이상(한글 글자 수 / 영어 글자 수가 0.25~1.6 밖)

- 이름 겹침 (`tools/name_clash.py`): 같은 아키타입·배경·백과사전 장 안에서 영어가 다른 이름이 한국어로 같으면 실패한다 (예: 대전략가 구역 Backline·Rear가 둘 다 "후방"이던 것). 일부러 같게 둔 것은 스크립트의 ALLOW에 이유와 함께 적는다.
- 표기 갈림 (`tools/term_split.py`): 거꾸로 영어 이름 하나가 한국어 여러 표기로 나뉜 곳을 찾는다. 청크를 나눠 옮기면 같은 사람이 "솔로몬"과 "솔로모른"으로 갈리므로 번역을 마친 뒤와 릴리스 전에 돌린다 (1분 안).
  - "소리"(소리가 닮은 다른 표기)와 "이름표"(같은 영어 이름표의 다른 한국어)가 0이면 종료 코드 0. `--out 파일`에는 참고로 볼 "뜻" · "본문" · "빠짐"(거의 늘 한 표기인데 그 표기가 없는 몇 줄)까지 나온다. 이름 하나만 볼 때는 `--show 영어이름`.
  - 까닭이 있어 갈린 것은 `glossary/split_ok.tsv`(영어, 허용하는 표기, 까닭)에 적는다.
- 표기 바꾸기 (`tools/unify.py`): `glossary/unify.tsv`(옛 표기 정규식, 새 표기, 그 줄 영어가 맞아야 하는 조건, 메모)대로 바꾸고 뒤에 붙은 조사도 받침에 맞춘다. 화면에 보이는 글만 바꾸고 태그 안의 이름은 건드리지 않는다.
  - `unify.py --old`(옛 청크) · `--new`(업데이트 청크) · `unify.py 파일 …`("GUID 탭 글"이나 "번호 탭 글" 꼴의 아무 TSV). `--dry`는 바뀔 줄만 보여 주고, `--log 파일`은 바꾼 줄을 적고, `--josa`는 조사가 받침과 어긋난 자리를 찾는다.
  - 표기를 새로 정하면 이 표에 한 줄 더하고 용어집도 함께 고친다. 다른 이름이 같은 한국어가 되지 않았는지 `name_clash.py`로 확인한다 (Heretech 헤레테크 · Heretek 헤레텍).

## 만들기 (build.py)
- 원본 enGB.json에서 시작해 번역된 GUID의 `Text`만 바꾼다. 번역이 없는 줄은 지금 한글패치 문장 → 없으면 영어 순으로 채운다.
- 출력 형식은 원본과 같게 (BOM 없음, CRLF, 들여쓰기 2칸).
- 설치 zip: `enGB.json` + `FontKorean/` + 설치 안내 ("자동 갱신 모드 KoreanPatch_AutoUpdate를 먼저 지울 것"이 첫 줄).
- 같은 GUID가 여러 청크에 있으면 나중 묶음의 번역을 쓴다: 원래 묶음(`w1-…`, `w2-…`) → 업데이트 묶음(`u172-…`). 게임에서 없어진 GUID는 버려진다.

## 게임 업데이트 — `u<버전>-<이름>` 묶음
원래 298청크는 고치지 않는다. 새 줄과 바뀐 줄만 새 묶음으로 만들고, 같은 GUID는 새 묶음이 이긴다.
옛 영어 파일이 없어도 된다 — 옛 영어는 `work/chunks/*/*.src.tsv`에 남아 있다.

1. 새 영어 `enGB.json`과 `Version.info`를 `src/engb/<버전>/`에 보관한다. 모드 템플릿 tar에서 `Strings/`는 `src/template-<버전>/Strings`에, `Blueprints/`는 임시 폴더에 푼다.
2. `tools/dialog_map.py <Blueprints>` → 줄마다 화자 · 대화 · 읽는 순서. 화자가 빈 대화는 `glossary/dialog_speakers.tsv`에 읽고 정한 값을 적는다.
3. `tools/update_diff.py` → `new.keys`, `changed.keys`, `removed.tsv`, `prev.tsv`(옛 영어 · 지금 한국어), `context.tsv`(이미 번역된 대화에 끼어든 줄의 앞뒤). **청크를 만들기 전에 한 번만** 돌린다. 새 청크가 생긴 뒤에는 그 줄도 번역한 줄로 본다.
4. `extract.py --keys … --prefix u172-dlc4 --dialog-map … --context …` → 새 줄 청크. 바뀐 줄은 `--prefix u172-edit --prev prev.tsv`로 따로 만든다.
5. 바뀐 줄 청크의 지시서에는 "지금 한국어를 새 영어와 달라진 만큼만 고친다"가 붙는다 (`<청크>.prev.tsv`가 있으면 run_astra.py가 넣는다).
6. 번역 → check.py → `unify.py --new` → `term_split.py` → `name_clash.py` → `build.py enGB --orig src/engb/<버전>/enGB.json --fallback english`.
   - 번역은 `run_astra.py --jobs 4`로 돌린다. 한 계정에서 한꺼번에 응답을 받는 것은 8개 안팎이고, 더 띄우면 `429 Too Many Requests`로 10분씩 함께 멈춘다(다른 작업의 codex도 같이 멈춘다).
   - 묶음마다 줄거리 · 호칭 · 낱말 메모를 `glossary/<묶음 앞머리>.notes.md`(예: `u172.notes.md`)에 적으면 지시서에 붙는다. 번역하는 동안 고치면 그 뒤에 시작하는 청크부터 반영된다.
   - check.py는 상태를 바꾸므로 run_astra.py가 끝난 뒤에 돌린다.
7. 옵션판을 일반판에 맞춘다. 업데이트가 아니라 검수로 일반판 문장을 고쳤을 때도 같다.
   - `variant_sync.py haebyeong` → 이 판을 쓴 뒤 일반판이 달라진 줄(바뀐 곳 · 영어 · 일반판 · 이 판의 글)과 아직 이 판에 없는 줄 수. 볼 줄이 있으면 종료 코드가 1이라 릴리스 전 확인으로 쓴다.
   - 고칠 줄은 `work/variants/haebyeong/review.tsv`에 적고 `variant_haebyeong.py --collect`. 목록을 다 보았으면 `variant_sync.py haebyeong --accept`로 지금 일반판을 기준(`seen.tsv`)으로 적는다.
   - 새 줄은 `variant_haebyeong.py`(몫 나누기) → `--run` → `--check` → `--collect`. 누구에게 하는 말인지는 장면을 읽고 `stages.tsv`에 적는다. `overlay.tsv`는 `--collect`가 다시 쓰므로 손으로 고치지 않는다.
8. 릴리스. 옵션판까지 맞춘 뒤에 한다.
   - `release.py build <버전> --game <게임 버전>` → 세 판 빌드와 zip. `release.py check …` → zip에서 꺼낸 글을 원본과 대조(차례 · 태그 · 줄바꿈 · 빈 글, 옵션판에 없는데 달라진 줄). `release.py gate --game …` → push할 글에 영어 원문이나 접속 정보가 있는지. 셋 다 10초 안에 끝나고, 걸리면 종료 코드가 1이다.
   - README의 게임 버전 · 줄 수 · 예문을 새 빌드에 맞춘다. 지난 게임 버전을 쓰는 사람은 옛 릴리스로 안내한다.
