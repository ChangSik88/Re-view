# 해몽 설명 부족 장면 보고와 삭제

설계: [2026-12-03-dream-gap-collection-design.md](../50-specs/2026-12-03-dream-gap-collection-design.md)

## 스위치
- `DREAM_FEATURES_ENABLED=true`일 때만 수집한다. 기본값은 꺼짐이다.
- 수집 고지가 웹 배포와 미니앱 검수에 반영된 뒤 Render 대시보드에서 켠다.

## 수동 실행 (저장소 루트, venv 활성화)
```powershell
$env:DREAM_GAP_DATABASE_URL = "<DB URL>"   # 운영 URL은 커밋하지 않는다
python BE/scripts/dream_gap_report.py --out "$env:USERPROFILE\dream-gap-reports\report.md"
python BE/scripts/dream_gap_delete.py             # 만료 건수만 확인
python BE/scripts/dream_gap_delete.py --approve   # 사용자 승인 후에만. 되돌릴 수 없다
```
`--out`의 폴더는 미리 만들고, 저장소 밖에 둔다(저장소가 PUBLIC이다).

## 주 1회 예약 작업 (등록은 사용자 승인 후)
URL은 사용자 환경변수 `DREAM_GAP_DATABASE_URL`에 둔다. `<repo>`는 이 저장소 경로다.

```powershell
New-Item -ItemType Directory -Force "$env:USERPROFILE\dream-gap-reports"
schtasks /Create /TN "dream-gap-report" /SC WEEKLY /D MON /ST 10:00 /TR "<repo>\venv\Scripts\python.exe <repo>\BE\scripts\dream_gap_report.py --out %USERPROFILE%\dream-gap-reports\latest.md"
```
- 예약 작업은 보고만 한다. 삭제는 예약하지 않는다.
- `latest.md`는 매주 덮어쓴다.

## 검토와 반영
- 사람이 보고서를 검토하고 `dream_tags.json`, `dream_nodes.json`을 PR로 고친다.
- 태그 문구는 Gemini 생성 문구를 그대로 넣지 않는다.

## 알려진 한계
- 서버 필터(공백 없는 한글 1~8자)는 한글 이름을 완전히 막지 못한다.
