# 해몽 전수 익명 수집 설계 (v2: 나이트루틴 연결 및 상태 코드 테이블)

## 목적
기존 태그(dream_tags.json)와 노드(dream_nodes.json)로 설명이 어려운 장면을 모아 태그·노드를 보완하는 데 더해, 정상 매칭(`ok`)된 꿈을 포함한 **모든 해몽 요청의 익명 데이터**를 축적해 향후 **나이트루틴(하루 일기)과 모닝루틴(꿈) 연결 분석 및 결합 해석**에 활용한다. 원문은 저장하지 않으므로 저장값만으로 분석할 수 있어야 한다.

## 약속
- 꿈 원문, `scene` 문장, 고유명사(이름, 별명, 상호, 학교/회사명 등), 임베딩, 식별키(anon_key, miniapp_user_id, 방문자 ID), 요청 시각은 저장하지 않는다. 로그에도 남기지 않는다.
- 수집 스위치 `DREAM_FEATURES_ENABLED`의 기본값은 꺼짐이다.

## 파이프라인
- `/demo/tarot`(웹, 미니앱 공통) 응답 후 BackgroundTasks로 **별도 Gemini 호출**(온도 0, 구조화 출력)을 한다. 해몽 응답의 내용, 지연, 성공 여부에 영향이 없어야 한다. 실패하면 그 건만 버린다.
- 입력: 꿈 문장, 첫 추출의 장면과 매칭 노드(노드의 의미 포함), 대표 태그.
- 모델은 `ok`를 포함한 모든 장면을 판정하고 익명 단어·나이트루틴 연결 분류를 추출한다.
  - 상태 코드: `ok` / `no_match` / `context_mismatch` / `underexplained` / `new_word`

## 저장 구조

### 1. `dream_gap_reasons` (상태 코드 마스터 테이블)
| 필드 | 내용 |
|---|---|
| code (PK) | `ok`, `no_match`, `context_mismatch`, `underexplained`, `new_word` |
| label | 한국어 요약명 |
| description | 코드 설명 |
| needs_node_update | 노드 보완 대상 여부(`ok`=false, 나머지 4종=true) |
| sort_order | 보고서 출력 순서 |

- 마이그레이션 SQL에 `INSERT ... ON CONFLICT ("code") DO NOTHING` 시드를 포함해 기존 운영 `demo_dream_gaps` 행이 있어도 FK 추가 시 깨지지 않는다.

### 2. `demo_dream_gaps` (장면 1개당 1행, `ok` 포함 전수 저장)
| 필드 | 내용 |
|---|---|
| id | 무작위 UUID |
| dream_id | 같은 꿈의 장면을 묶는 무작위 UUID |
| week_start | KST 주 시작일(날짜, 시각은 저장하지 않음) |
| source | web / miniapp |
| reason | `dream_gap_reasons.code` FK (`ok` 포함 5종) |
| object_words | 중심 대상 일반 명사 배열 (최대 3개, 각 공백 없는 한글 1~8자) |
| action_words | 일어난 일 일반 동사 기본형 배열 (최대 3개, 각 공백 없는 한글 1~8자) |
| context_words | 상황 일반 단어 배열 (최대 5개, 각 공백 없는 한글 1~8자) |
| unknown_words | 사전 외 신조어, 일반 줄임말, 영문 약어 배열 (예: `학정`, `엠지`, `MZ`, 최대 5개, 공백 없는 한글 1~12자 또는 영문 포함 2~12자) |
| place_word | 일반 명사 또는 null |
| person_types | 인물 유형 배열 (최대 3개: 본인, 가족, 연인, 친구, 직장 사람, 학교 사람, 아는 사람, 낯선 사람, 유명인, 사람이 아닌 존재) |
| emotions | 감정 배열 (최대 3개: 행복, 기대, 설렘, 편안, 불안, 분노, 슬픔, 피로, 놀람) |
| life_domain | 나이트루틴 연결 일상 영역 (`업무`, `학업`, `인간관계`, `연애`, `가족`, `금전`, `건강`, `진로`, `일상` 또는 null) |
| mind_state | 나이트루틴 연결 마음 상태 (`압박감`, `통제상실`, `갈등`, `상실감`, `회피`, `고립감`, `죄책감`, `기대감`, `해방감`, `무기력` 또는 null) |
| object_node, action_node, tag, match_path | 실제 매칭 결과. match_path는 combo, action, object, tag_fallback |

- 서버 필터:
  - 일반 단어(`object_words`, `action_words`, `context_words`, `place_word`)는 공백 없는 한글 1~8자만 통과한다.
  - `unknown_words`는 공백 없는 한글 1~12자 또는 영문 2~12자(한글/영문 조합 포함, 순수 영문은 대문자 정규화)만 통과해 1글자 이니셜과 숫자를 차단한다.
  - 단어 칸과 매칭 노드가 모두 비면 행을 저장하지 않는다.
  - 고정 목록(`person_types`, `emotions`, `life_domain`, `mind_state`, `reason`) 밖의 값은 버리거나 null로 처리한다.
  - 프롬프트에 사람 이름, 별명, 이니셜, 상호, 학교/회사명 등 고유명사를 넣지 말라고 지시한다. 필터가 한글 이름을 완전히 막지는 못한다(알려진 한계).

## 보고와 삭제
- 집계 스크립트(BE/scripts/): reason별 건수(`노드 보완` vs `일반 분석` 구분), 목록에 없는 단어 빈도, 신조어/사전 외 단어(`unknown_words`) 빈도, 나이트루틴 연결 분포(`emotions`, `life_domain`, `mind_state`, `person_types`), 노드 보완 대상 장면 묶음을 출력한다. 3회 미만 단어는 보고서에서 뺀다.
- 보관 1년. 보고서는 만료 30일 전부터 "삭제 대기 N건"을 알린다. 삭제는 별도 명령에 명시적 승인 플래그가 있을 때만 실행한다. 자동 삭제는 없다.

## 현행 고지 문구 (반영 완료)
- 홈 화면 하단(`WEB/index.html`): "생성형 AI가 해몽 자료를 바탕으로 꿈을 풀이해요. 꿈 원문은 저장하지 않고, 서비스 개선을 위해 일부 단어만 익명으로 저장해요."
- 처리방침 안내: "해몽 개선을 위해 꿈에서 추출한 단어와 분류 정보를 이용자 식별 정보 없이 저장하며, 수집 후 1년이 지나면 삭제합니다."
