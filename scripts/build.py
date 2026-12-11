#!/usr/bin/env python3
"""연도별 교육실적 대시보드 생성기.

노션 '연도별 교육 실적' DB(ca543ea7…)를 읽어 index.html 을 만든다.
올해(2026) 행은 '연간교육현황' DB 합산치로 채운다.
기준일은 실행일(Asia/Seoul)로 매번 갱신한다.

사용법:
  NOTION_TOKEN=... python3 scripts/build.py
  python3 scripts/build.py --fixture tests/fixture.json
"""
from __future__ import annotations

import argparse
import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

YEAR_DB = "ca543ea7-eace-4de0-be66-95e2365961b7"   # 연도별 교육 실적
COURSE_DB = "3f2df434-7691-4ef7-a608-4392176f06d4"  # 연간교육현황
NOTION_VERSION = "2022-06-28"
KST = timezone(timedelta(hours=9))
CURRENT_YEAR = datetime.now(KST).year

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATE = os.path.join(ROOT, "dashboard.template.html")
OUTPUT = os.path.join(ROOT, "index.html")
DATA_OUT = os.path.join(ROOT, "data", "latest.json")


def notion_query_all(token: str, database_id: str) -> list[dict]:
    url = f"https://api.notion.com/v1/databases/{database_id}/query"
    rows, cursor = [], None
    while True:
        body = {"page_size": 100}
        if cursor:
            body["start_cursor"] = cursor
        req = urllib.request.Request(
            url, data=json.dumps(body).encode(),
            headers={"Authorization": f"Bearer {token}", "Notion-Version": NOTION_VERSION,
                     "Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=45) as resp:
                payload = json.load(resp)
        except urllib.error.HTTPError as e:
            raise SystemExit(f"노션 API 오류 {e.code}: {e.read().decode('utf-8', 'replace')[:400]}")
        rows.extend(payload.get("results", []))
        if not payload.get("has_more"):
            return rows
        cursor = payload.get("next_cursor")


def _plain(rich):
    return "".join(p.get("plain_text", "") for p in rich or []).strip()


def _num(p, n):
    return (p.get(n) or {}).get("number")


def norm_year(page):
    p = page.get("properties", {})
    year_txt = _plain((p.get("연도") or {}).get("title")).strip()
    m = re.search(r"(19|20)\d{2}", year_txt)
    source = (p.get("출처") or {}).get("select")
    return {
        "year": int(m.group(0)) if m else None,
        "headcount": _num(p, "직원 수"),
        "plan": _num(p, "예산 계획(원)"),
        "actual": _num(p, "예산 실적(원)"),
        "hours": _num(p, "총 교육시간"),
        "workHours": _num(p, "총 근무시간"),
        "revenue": _num(p, "매출액(원)"),
        "source": (source or {}).get("name") if source else None,
    }


def norm_course(page):
    p = page.get("properties", {})
    return {
        "plan": _num(p, "예산 계획") or 0,
        "actual": _num(p, "예산 실적") or 0,
        "hours": _num(p, "교육 시간") or 0,
        "people": _num(p, "수강 인원") or 0,
    }


def number(x):
    if x is None:
        return "-"
    return str(int(x)) if float(x).is_integer() else f"{x:g}"


def js(v):
    return json.dumps(v, ensure_ascii=False)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixture")
    ap.add_argument("--out", default=OUTPUT)
    args = ap.parse_args()

    if args.fixture:
        with open(args.fixture, encoding="utf-8") as f:
            rows = json.load(f)["rows"]
    else:
        token = os.environ.get("NOTION_TOKEN", "").strip()
        if not token:
            raise SystemExit("NOTION_TOKEN 환경변수가 없습니다.")
        rows = [r for r in (norm_year(p) for p in notion_query_all(token, YEAR_DB)) if r["year"]]
        courses = [norm_course(p) for p in notion_query_all(token, COURSE_DB)]

        cur = next((r for r in rows if r["year"] == CURRENT_YEAR), None)
        if cur is None:
            cur = {"year": CURRENT_YEAR, "headcount": None, "plan": None, "actual": None,
                   "hours": None, "workHours": None, "revenue": None, "source": "DB 연동"}
            rows.append(cur)
        # 올해 실적은 연간교육현황 합산치로 채운다 (사람이 따로 입력하지 않게)
        if courses:
            cur["actual"] = round(sum(c["actual"] for c in courses), 0) or cur["actual"]
            cur["hours"] = round(sum(c["hours"] * c["people"] for c in courses), 0) or cur["hours"]
            cur["source"] = "DB 연동"

    rows.sort(key=lambda r: r["year"])
    for r in rows:
        r.setdefault("source", None)

    missing_workhours = [str(r["year"]) for r in rows if not r["workHours"] and r["year"] <= CURRENT_YEAR]
    note = (f"🔄 <b>{CURRENT_YEAR}년 행은 연간교육현황 DB에서 자동 합산</b>됩니다 "
            f"(예산 실적 = 과정 예산 실적 합계, 교육시간 = 과정별 교육시간 × 수강 인원 합계). "
            f"2019~{CURRENT_YEAR-1}년 값은 연도별 교육실적 DB 원본입니다.")
    if missing_workhours:
        note += f" {', '.join(missing_workhours)}년은 총 근무시간 미입력으로 교육 인시율이 계산되지 않습니다."

    cur = next((r for r in rows if r["year"] == CURRENT_YEAR), None)

    # 결론 문장 — 데이터에서 계산 (2026 총 교육시간의 작년 대비 비교는 넣지 않는다)
    def rate_of(row):
        if not row or not row.get("plan") or row.get("actual") is None:
            return None
        return round(row["actual"] / row["plan"] * 100, 1)

    prev_rows = {r["year"]: r for r in rows if r["year"] < CURRENT_YEAR}
    y2025 = prev_rows.get(CURRENT_YEAR - 1)
    rate25 = rate_of(y2025)
    per25 = (round(y2025["hours"] / y2025["headcount"], 1)
             if y2025 and y2025.get("hours") and y2025.get("headcount") else None)

    streak = 0
    for y in range(CURRENT_YEAR - 1, 2018, -1):
        cur_rate, prev_rate = rate_of(prev_rows.get(y)), rate_of(prev_rows.get(y - 1))
        if cur_rate is not None and prev_rate is not None and cur_rate > prev_rate:
            streak += 1
        else:
            break

    rate26 = rate_of(cur)
    conclusion = ""
    if rate25 is not None:
        conclusion = f"{CURRENT_YEAR - 1}년 집행률 <b>{rate25}%</b>"
        if per25 is not None:
            conclusion += f", 1인당 <b>{number(per25)}시간</b>"
        conclusion += f"으로 {streak}년째 우상향입니다." if streak >= 2 else "입니다."
    if rate26 is not None:
        month = datetime.now(KST).month
        joiner = " " if conclusion else ""
        conclusion += f"{joiner}{CURRENT_YEAR}년은 {month}월인데 예산을 <b>{rate26}%</b> 집행했습니다."
    if not conclusion:
        conclusion = "실적 데이터가 입력되면 요약 문장이 표시됩니다."

    with open(TEMPLATE, encoding="utf-8") as f:
        html = f.read()
    html = html.replace("{{BASIS_DATE}}", datetime.now(KST).strftime("%Y-%m-%d"))
    html = html.replace("{{CONCLUSION}}", conclusion)
    html = html.replace("{{DATA_JS}}", js(rows))
    html = html.replace("{{DB_NOTE}}", note)

    leftover = sorted(set(re.findall(r"\{\{[A-Z_]+\}\}", html)))
    if leftover:
        raise SystemExit(f"채우지 못한 자리표시자: {leftover}")

    with open(args.out, "w", encoding="utf-8") as f:
        f.write(html)
    os.makedirs(os.path.dirname(DATA_OUT), exist_ok=True)
    with open(DATA_OUT, "w", encoding="utf-8") as f:
        json.dump({"basis_date": datetime.now(KST).strftime("%Y-%m-%d"), "rows": rows},
                  f, ensure_ascii=False, indent=2)
    print(f"index.html 생성 완료 — {len(rows)}개 연도, 기준일 {datetime.now(KST):%Y-%m-%d}")


if __name__ == "__main__":
    main()
