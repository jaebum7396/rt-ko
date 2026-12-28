# 개발 문서 — 로그 트레이더 한글패치

Warhammer 40,000: Rogue Trader 비공식 한글패치. 저장소는 공개이고 게임 영어 원문은 넣지 않는다 (`tools/release.py gate`가 push 전에 확인한다).

- 번역 원칙·말투표·용어집: [STYLE.md](../STYLE.md)
- 번역: 아스트라(gpt-6-astra, 생각 단계 medium) / 도구·관제·검수: Claude

## 폴더
| 경로 | 내용 |
|---|---|
| `STYLE.md` | 번역 원칙 정본 |
| `samples/` | 예문 시험 (직접 쓴 40K 풍 예문, 게임 텍스트 아님) |
| `docs/` | 원본 형식·파이프라인 규격 (RTKO-8) |
| `tools/` | 추출·검사·묶기·실행기 (RTKO-9~12), 릴리스 (`release.py`) |
| `glossary/` | 용어집·말투표 (RTKO-13~15), 표기 통일표 (`unify.tsv`) |
| `work/out/` | 번역 결과 (일반판) |
| `work/variants/` | 옵션판: 해병문학체판 `haebyeong`, 경상하이고딕판 `gyeongsang` |
| `src/` | 게임 원본·참고 패치 링크 — git 제외 |

## 원본
- 게임 원본: SteamCMD로 받은 Windows판 (`+@sSteamCmdForcePlatformType windows +app_update 2186680`)
- 글꼴: geungogma/RogueTrader-KoreanPatch의 FontKorean 모드 (재배포하지 않음)
