# 연도별 교육 실적 대시보드 (자동 갱신)

노션 `연도별 교육 실적` DB(ca543ea7…)를 읽어 `index.html` 을 다시 만든다.
올해 행은 `연간교육현황` DB 합산치로 자동으로 채운다.
매일 07:20 KST에 GitHub Actions가 실행되고, 커밋이 Netlify 배포를 트리거한다.

## 계산 규칙

- 2019~2025: 연도별 교육실적 DB 원본 값
- 올해(2026): 예산 실적 = 과정별 `예산 실적` 합계, 교육시간 = `교육 시간 × 수강 인원` 합계
  (예산 계획·직원 수·매출액은 연도별 DB의 올해 행 값)
- 기준일은 실행일(Asia/Seoul)로 매번 갱신

## 수동 갱신

GitHub → Actions → `연도별 교육실적 대시보드 갱신` → **Run workflow**.

## 처음 설정

1. 저장소 Settings → Secrets and variables → Actions → `NOTION_TOKEN` 추가
2. Netlify에서 이 저장소를 연결 (publish 디렉터리는 `netlify.toml`이 지정)

## 운영 메모

- GitHub은 저장소에 60일간 커밋이 없으면 예약 실행을 자동으로 끈다. Actions에서 Run workflow를 한 번 누르면 다시 켜진다.
