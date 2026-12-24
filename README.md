# Re-view

창업캡스톤디자인2 — 꿈 일기 풀스택 프로젝트

- **BE**: FastAPI + Prisma (PostgreSQL) — `BE/`
- **FE**: Flutter — `FE/`

> 처음 합류했다면 [팀 온보딩 가이드](docs/20-engineering/01-onboarding.md)부터 읽어보세요.

## 프로젝트 구조

```
dream_diary/
├── README.md           # 이 파일
├── requirements.txt    # BE 파이썬 의존성
├── .env                # 환경 변수 (git 미추적)
├── venv/               # 파이썬 가상환경 (git 미추적)
├── BE/                 # FastAPI 백엔드
│   ├── app/
│   └── prisma/
└── FE/                 # Flutter 프론트엔드
```

설정·패키지·가상환경은 루트에서 일원화해 관리한다. `.env`는 python-dotenv가 실행 위치 상위 폴더에서 자동 탐색하므로 루트에 두어도 BE에서 인식된다.

단 **Prisma CLI는 상위 폴더를 탐색하지 않는다.** `./.env`와 `./prisma/.env`만 보므로 `prisma migrate` 계열은 루트에서 실행해야 한다 (아래 [배포](#배포-supabase--render) 참고).

## 최초 설치

### BE
```bash
# 루트에서 가상환경 생성
python -m venv venv

# 가상환경 활성화
venv\Scripts\activate        # Windows
source venv/bin/activate     # macOS / Linux

# 의존성 설치
pip install -r requirements.txt

# Prisma 클라이언트 생성 (venv를 새로 만들 때마다 필요)
cd BE
PYTHONUTF8=1 prisma generate
```

Windows PowerShell에서는 마지막 줄을 이렇게 쓴다:
```powershell
$env:PYTHONUTF8 = "1"; prisma generate
```
`PYTHONUTF8` 없이 실행하면 `schema.prisma`의 한글 주석을 cp949로 쓰려다 `UnicodeEncodeError`가 나면서 클라이언트 생성이 중간에 깨진다.

라이브러리 인식이 안 될 때 (VS Code):
1. `Ctrl + Shift + P`
2. `Python: Select Interpreter` 검색
3. `.\venv\Scripts\python.exe` 선택

### FE
```bash
cd FE
flutter pub get
```

## 환경 변수 (`.env`)

루트의 `.env` 한 곳에서 관리한다. git 미추적이라 새로 클론했다면 직접 만들어야 한다.

| 키 | 용도 | 바꿔야 할 값 |
|---|---|---|
| `DATABASE_URL` | PostgreSQL 접속 문자열 | 로컬 개발과 배포에서 값이 다르다 (아래 참고) |
| `GEMINI_API_KEY` | 채팅 해몽·일기 생성·임베딩 (langchain이 자동 인식) | Google AI Studio 발급 키 |
| `GEMINI_TEXT_API_KEY` | 웹 타로 해몽 `/demo/tarot` 전용 (선택, 비우면 `GEMINI_API_KEY` 사용) | 별도 Google 프로젝트의 AI Studio 발급 키 |
| `DREAM_FEATURES_ENABLED` | 해몽 설명 부족 장면 수집 (선택, `true`일 때만 켜짐, [안내](docs/20-engineering/04-dream-gap-report.md)) | `false` |
| `FLUX_API_KEY` | 꿈 이미지 생성 | FLUX 발급 키 |
| `JWT_SECRET_KEY` | 액세스/리프레시 토큰 서명 | 임의의 긴 난수 문자열 |
| `S3_ENDPOINT` | 스토리지 S3 엔드포인트 | `https://<project_ref>.storage.supabase.co/storage/v1/s3` |
| `S3_ACCESS_KEY_ID` | S3 액세스 키 | Supabase → Project Settings → Storage → S3 access keys |
| `S3_SECRET_ACCESS_KEY` | S3 시크릿 키 | 위와 동일 |
| `S3_BUCKET` | 버킷 이름 | 예: `dream-images` |
| `S3_REGION` | 버킷 리전 | 예: `ap-southeast-1` |
| `S3_PUBLIC_BASE_URL` | 이미지 공개 URL 앞부분 (**버킷명까지 포함**) | `https://<project_ref>.supabase.co/storage/v1/object/public/dream-images` |

생성 이미지는 Supabase Storage에 올린다. `S3_*`는 S3 호환 규격이라 엔드포인트·리전만 바꾸면 Cloudflare R2나 AWS S3에서도 코드 수정 없이 동작한다.

`SERVER_BASE_URL`은 이 이관 이후 코드에서 읽지 않는다. 남겨두어도 무해하다.

`DATABASE_URL`은 개발 위치에 따라 갈아끼운다:

```bash
# 로컬 PostgreSQL
DATABASE_URL="postgresql://dreamdiary:비밀번호@localhost:5432/dream_diary?schema=public"

# 배포 (Supabase)
DATABASE_URL="postgresql://postgres.프로젝트ref:비밀번호@aws-0-ap-northeast-1.pooler.supabase.com:5432/postgres"
```

Supabase 연결 문자열 주의사항. 대시보드 **Settings → Database → Connection string**이 세 종류를 주는데, **Session pooler(포트 5432)만 쓸 수 있다**:

| 종류 | 호스트·포트 | 가부 |
|---|---|---|
| Direct connection | `db.<ref>.supabase.co:5432` | ✗ IPv6 전용이라 Render 아웃바운드(IPv4)에서 연결 불가 |
| **Session pooler** | `aws-0-<리전>.pooler.supabase.com:**5432**` | ✓ 커넥션을 세션 단위로 독점해 일반 Postgres처럼 동작 |
| Transaction pooler | `aws-0-<리전>.pooler.supabase.com:**6543**` | ✗ 쿼리 단위로 커넥션을 돌려써서 Prisma의 prepared statement가 깨짐 |

- 사용자명이 `postgres`가 아니라 **`postgres.<프로젝트ref>`** 형태다.
- 비밀번호에 `@ : / ? # & %`가 들어가면 URL 인코딩해야 한다(`@` → `%40`). 영문+숫자로 발급하는 편이 낫다.

## 실행

### BE 로컬 서버
```bash
venv\Scripts\activate   # (또는 source venv/bin/activate)
cd BE
uvicorn app.main:app --reload
```

### BE 외부 접속 (안드로이드 연동)
```bash
cd BE
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

### FE
```bash
cd FE
flutter run
```

## 배포 (Supabase + Render)

**AWS EC2는 종료됐다.** 기존의 EC2 직접 운용(`nohup uvicorn ... &` + `lsof`/`kill`로 프로세스 관리, nginx 리버스 프록시) 방식은 더 이상 쓰지 않는다. 현재 구성은 다음과 같다.

| 계층 | 서비스 | 비고 |
|---|---|---|
| DB | Supabase (무료) | PostgreSQL + pgvector. Storage와 같은 프로젝트를 쓴다 |
| 앱 | Render 무료 웹 서비스 | 루트의 `render.yaml` Blueprint |
| TLS·프록시 | Render 기본 제공 | **nginx 불필요** |

### 1. DB (Supabase)

**AWS EC2 종료 직후에는 Neon을 썼으나 무료 compute 쿼터가 터져 Supabase로 옮겼다** (아래 [무료 티어 제약](#무료-티어-제약) 참고). 이미지 저장에 Supabase Storage를 쓰고 있으므로 DB도 같은 프로젝트를 쓴다 — 새 프로젝트를 만들 필요가 없다.

1. Supabase 대시보드 → **Database → Extensions**에서 `vector`를 켠다. 스키마는 `public`을 고른다. 마이그레이션이 `vector(3072)`를 스키마 수식 없이 참조하므로, `extensions` 스키마에 깔면 `search_path`에 따라 `type "vector" does not exist`가 날 수 있다.
2. **Settings → Database**에서 Session pooler 문자열을 복사해 `.env`의 `DATABASE_URL`에 넣는다 (위 [환경 변수](#환경-변수-env) 참고).
3. **루트에서** 마이그레이션을 적용한다. `BE/`에서 실행하면 Prisma CLI가 `.env`를 못 찾아 `P1012 Environment variable not found: DATABASE_URL`이 난다.

```bash
cd C:\dev\dream_diary
venv\Scripts\activate
prisma migrate deploy --schema=BE/prisma/schema.prisma
```

마이그레이션 첫 줄이 `CREATE EXTENSION IF NOT EXISTS vector;`라서 pgvector 확장도 함께 설치된다. 별도로 SQL을 실행할 필요는 없다.

4. 상점 초기 데이터를 넣는다. 마이그레이션에 `INSERT`가 없어 새 DB에서는 상점 화면이 빈 목록으로 뜬다.

```bash
cd BE
python seed_store.py    # 이미 있는 행은 건너뛰므로 여러 번 실행해도 안전하다
```

### 2. 앱 (Render)

Render 대시보드 → **New → Blueprint** → 이 레포 선택. 루트의 `render.yaml`을 읽어 아래 설정이 자동 적용된다.

- 빌드: `pip install -r requirements.txt && prisma migrate deploy --schema=BE/prisma/schema.prisma && cd BE && prisma generate && prisma py fetch`
- 시작: `cd BE && uvicorn app.main:app --host 0.0.0.0 --port $PORT`

빌드 단계의 `prisma migrate deploy`가 커밋된 마이그레이션 파일을 운영 DB에 적용한다. 즉 **스키마 변경은 배포로 반영되며, 사람이 운영 DB에 직접 명령을 날릴 일이 없다.** 마이그레이션 파일을 만드는 쪽은 로컬이다 — 아래 "DB 마이그레이션 파이프라인" 참고.

환경 변수 7개(`DATABASE_URL`, `GEMINI_API_KEY`, `GEMINI_TEXT_API_KEY`, `FLUX_API_KEY`, `JWT_SECRET_KEY`, `SERVER_BASE_URL`, `WEB_ORIGIN`)는 `sync: false`라 대시보드에서 직접 입력해야 한다. 첫 배포 후 실제 서비스 URL을 확인해 `SERVER_BASE_URL`을 갱신하고 재배포한다.

`WEB_ORIGIN`은 홍보 웹페이지(`WEB/`)의 배포 출처다(쉼표로 여러 개 가능). **비워두면 `allow_origins=[]`가 되어 브라우저에서 오는 데모 API 호출이 전부 차단된다.** 정적 호스팅 업체가 확정되면 그 URL을 넣어야 데모가 동작한다. `*`는 쓰지 않는다 — 아무 사이트나 데모를 임베드해 Gemini 쿼터를 태울 수 있다.

### 3. 프론트엔드 연동

배포 주소가 바뀌면 FE의 하드코딩된 옛 EC2 IP(`13.209.97.107`)도 함께 정리해야 한다.

- `FE/lib/config/api.dart` — `baseUrl` 기본값
- `FE/lib/screens/` 아래 이미지 URL 보정 코드 (`dream_list_screen.dart`, `home_screen.dart`, `store_detail_screen.dart`, `store_screen.dart`)
- HTTPS로 전환되므로 `FE/android/app/src/main/AndroidManifest.xml`의 `usesCleartextTraffic="true"`는 제거해도 된다.

### 무료 티어 제약

- **Render**: 15분 무활동 시 슬립(콜드 스타트 수십 초), 영구 디스크 없음. 생성 이미지는 Supabase Storage에 올리므로 재배포와 무관하게 유지된다. 로컬 디스크에 남는 건 git 추적 파일인 상점 이미지뿐이다.
- **Supabase**: DB 0.5GB, Storage 1GB(이미지 1장 약 1.2MB 기준 800장 남짓). compute 시간은 따로 재지 않지만, 프로젝트가 1주일 무활동 시 일시정지되므로 장기 방치에 주의.
- **슬립 방지 cron은 `/`가 아니라 `/item/list`를 호출한다.** cron-job.org에서 10분 간격(Render 슬립 기준 15분에 여유를 둔 값), 하루 종일. Render 무료 인스턴스 시간(월 750h, 계정 합산) 중 31일인 달에 744h를 쓴다. **여유가 6h뿐이라 무료 웹 서비스를 하나 더 켜면 초과한다.**
  - 실패와 끊긴 시간은 운영 관리 페이지(`/ops`)에서 본다. 서버가 1시간마다 cron-job.org 이력을 `cron_runs`에 옮긴다. `OPS_PASSWORD`와 `CRONJOB_API_KEY`가 필요하고, 로그인 창의 사용자 이름은 아무 값이나 넣는다.
  - `/`를 쓰지 않는 이유: DB를 건드리지 않아 Supabase의 무활동 타이머를 리셋한다는 보장이 없다. `/item/list`는 인증이 없으면서 실제로 DB를 조회하므로 활동 기록이 확실히 남는다.
  - Neon을 쓰던 시절에는 이 cron이 사고 원인이었다. "Neon이 5분 유휴 시 정지하니 `/`를 4분 간격으로 호출한다"는 규칙을 뒀다가 무료 compute 쿼터(월 약 192h)를 8일 만에 태우고 DB가 정지했다. 인과가 틀린 규칙이었다 — 핑이 DB를 깨운 게 아니라, **앱이 살아 있는 동안 Prisma 엔진이 커넥션 풀을 계속 열어두는 것**이 자동 정지(활성 커넥션 0개 조건)를 막고 있었다. Supabase는 compute 시간을 재지 않으므로 같은 사고는 재현되지 않는다.


## JSON 기반 꿈 키워드 해몽

웹 타로 해몽 API(`/demo/tarot`)에 해몽 노드 548개(대상, 행동), 조합표, 해몽 태그 31개를 연결했습니다. AI는 꿈의 장면마다 대상과 행동을 목록에서 고르기만 하고, 태그와 대표 카드는 백엔드가 `card_rule`대로 정합니다.

### 처리 흐름

1. Gemini(온도 0)가 꿈을 장면 1~5개로 나누고, 장면마다 대상 목록과 행동 목록에서 하나씩 고릅니다. 대체 태그도 1개 고릅니다.
2. 백엔드가 장면마다 노드를 찾습니다. 조합표, 행동, 대상 순으로 보고, 범용 동사(`generic`)는 대상이 있으면 대상에 양보합니다.
3. 백엔드가 `dream_tags.json`의 `card_rule`(tier, 빈도, 동률 규칙)로 대표 케이스를 고르고, 그 노드의 태그와 카드 제목을 씁니다. 장면이 하나도 안 맞으면 대체 태그를 쓰고, 그것도 목록 밖이면 실패(503) 처리합니다.
4. Gemini가 노드의 현대 해석과 조언을 근거로 요소별 설명을 씁니다(최대 3개, 대표 장면이 먼저). 한 줄 설명은 태그 정의를 그대로 씁니다.
5. 고른 태그를 그날 웹 랭킹에 1건 집계합니다.

### 구성 파일

| 파일 | 역할 |
|---|---|
| `BE/app/data/dream_nodes.json` | 해몽 노드 548개(대상 368, 행동 180). 별칭, 태그, 카드 제목, 현대 해석, 조언, 범용 동사 표시 |
| `BE/app/data/dream_combos.json` | 대상 + 행동 조합 18개. 같은 행동이 대상에 따라 뜻이 바뀌는 경우(예: 이빨 + 빠지다) |
| `BE/app/data/dream_tags.json` | 해몽 태그 31개의 이름, 정의, 풀이, tier, 대표 카드 규칙(`card_rule`). 카드 태그와 웹 랭킹 집계 단위 |
| `BE/app/static/tagImages/normal/` | 태그별 카드 사진(`<image_key>.webp`, 1024x1536). `/demo/tarot`의 `card.image_url`이 가리킨다 |
| `BE/scripts/build_tag_images.py` | 카드 사진 원본 폴더를 위 WebP로 변환. 태그와 파일이 어긋나면 실패 |
| `BE/app/core/ai/dreamKeywordHarness.py` | 장면 추출, 노드와 조합표 로딩과 검증, 대표 카드 선택(`resolve_case`, `pick_main_case`), 설명 생성 |
| `BE/app/services/tarotService.py` | 꿈 문장으로 타로 카드 결과(카드, 태그, 한 줄 설명, 요소별 설명) 생성. 저장하지 않음 |
| `BE/app/services/demoService.py` | `/demo/tarot`의 횟수 제한과 태그 랭킹 집계 |

태그, 노드, 조합표는 최초 사용 시 읽어 메모리에 캐시합니다. 로딩 과정에서 노드의 type(대상, 행동), 태그가 31개 안에 있는지, 카드 제목 유무, 키워드와 별칭 중복, 조합표의 대상, 행동, 결과 노드가 실제 노드와 맞는지 검증합니다

### 태그 카드 사진 갱신

사진은 git으로 추적하고 기존 `/static` 마운트로 서빙합니다. 원본(1024x1536 PNG, 장당 약 3MB)은 저장소에 넣지 않습니다.

1. 원본 폴더에서 사진을 바꿉니다. 파일명은 `번호.태그id.png`(예: `7.갑작스러운 타격.png`)입니다.
2. 저장소 루트에서 `python BE/scripts/build_tag_images.py "<원본 폴더>"`를 실행합니다. 누락, 여분, 중복, 2:3이 아닌 사진이 있으면 아무것도 쓰지 않고 실패합니다.
3. 바뀐 `BE/app/static/tagImages/normal/`을 PR로 올립니다.
