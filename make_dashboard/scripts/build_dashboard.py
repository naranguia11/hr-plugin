#!/usr/bin/env python3
"""make_dashboard: hr-risk 결과 엑셀(+원본 인사데이터) -> dashboard.html, dashboard_share.html

사용: python3 build_dashboard.py --result 퇴직위험_결과_YYYYMM.xlsx [--source 원본.xlsx] [--out 출력폴더]
종료 코드: 0 성공 / 2 기준일 불일치(만들지 않고 중단) / 3 입력 오류
"""
import argparse, json, os, re, secrets, sys, datetime
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
STOP_MISMATCH = 2
STOP_INPUT = 3


def die(code, msg):
    print(msg, file=sys.stderr)
    sys.exit(code)


def find_col(df, prefix):
    for c in df.columns:
        if str(c).startswith(prefix):
            return c
    die(STOP_INPUT, f"결과 엑셀 '직원별' 시트에 '{prefix}'로 시작하는 열이 없습니다. hr-risk 결과 파일이 맞는지 확인하세요.")


def parse_date(text):
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", str(text))
    return m.group(0) if m else None


def load_result(path):
    try:
        x = pd.read_excel(path, sheet_name=None)
    except Exception as e:
        die(STOP_INPUT, f"결과 엑셀을 읽을 수 없습니다: {e}")
    for s in ("직원별", "조직별", "기준"):
        if s not in x:
            die(STOP_INPUT, f"결과 엑셀에 '{s}' 시트가 없습니다. hr-risk 결과 파일이 맞는지 확인하세요.")
    emp = x["직원별"].dropna(subset=[x["직원별"].columns[0]])
    basis = x["기준"].dropna(how="all")
    basis_rows = [[str(a), str(b)] for a, b in basis.iloc[:, :2].itertuples(index=False)]
    base_date = None
    for a, b in basis_rows:
        if a.strip() == "기준일":
            base_date = parse_date(b)
    if not base_date:
        die(STOP_INPUT, "결과 엑셀 '기준' 시트에서 기준일을 찾지 못했습니다.")
    cols = dict(
        id=find_col(emp, "직원"), org=find_col(emp, "조직"), tier=find_col(emp, "위험구간"),
        score=find_col(emp, "점수"), ot=find_col(emp, "야근"), rating=find_col(emp, "최근평가"),
        raise_=find_col(emp, "최근 정기인상률"), band=find_col(emp, "급여밴드"),
        hold=find_col(emp, "승진 보류"),
    )
    e = pd.DataFrame({k: emp[v] for k, v in cols.items()}).dropna(subset=["id"])
    e["id"] = e["id"].astype(str)
    e["tier"] = e["tier"].where(e["tier"].isin(["상", "중", "하"]), "미분류")  # 빈 등급은 지우지 않고 미분류로 둔다
    return e, basis_rows, base_date


def load_source(path, base_date):
    """원본에서 기준일과 조직별 월 평균 연장근로를 읽는다. 기준일이 다르면 중단."""
    x = pd.read_excel(path, sheet_name=None, dtype={"employee_id": str})
    src_date = None
    if "개요" in x:
        ov = x["개요"]
        for a, b in ov.iloc[:, :2].itertuples(index=False):
            if str(a).strip() == "기준일":
                src_date = parse_date(b)
    if src_date is None and "v_employees_current" in x and "as_of" in x["v_employees_current"]:
        src_date = pd.to_datetime(x["v_employees_current"]["as_of"].iloc[0]).strftime("%Y-%m-%d")
    if src_date is None:
        return None, "원본에서 기준일을 찾지 못해 월별 추이를 만들 수 없습니다."
    if src_date != base_date:
        die(STOP_MISMATCH, f"기준일 불일치: 결과 엑셀 {base_date} / 원본 {src_date}. 다른 달 자료는 섞지 않으므로 대시보드를 만들지 않습니다. 같은 달 원본을 넣어 주세요.")
    if "v_employees_current" not in x or "v_attendance_monthly" not in x:
        return None, "원본에 직원 현황 또는 월별 근태 시트가 없어 월별 추이를 만들 수 없습니다."
    emp = x["v_employees_current"][["employee_id", "org_unit_name"]]
    att = x["v_attendance_monthly"]
    last = base_date[:7]
    first = (pd.Period(last) - 11).strftime("%Y-%m")
    att = att[(att["pay_month"] >= first) & (att["pay_month"] <= last)]  # 기준월 이후는 제외
    att = att.merge(emp, on="employee_id", how="inner")
    if att.empty:
        return None, "기준일 이전 월별 근태 값이 없어 월별 추이를 만들 수 없습니다."
    months = sorted(att["pay_month"].unique())
    series = {}
    for org, g in att.groupby("org_unit_name"):
        m = g.groupby("pay_month")["overtime_hours"].mean()
        series[org] = [None if mo not in m.index else round(float(m[mo]), 2) for mo in months]
    allm = att.groupby("pay_month")["overtime_hours"].mean()
    return {"months": months, "orgs": sorted(series), "series": series,
            "all": [round(float(allm[mo]), 2) for mo in months]}, None


def build_payload(e, basis_rows, base_date, trend, trend_reason, mode):
    e = e.copy()
    e["cd"] = e["rating"].isin(["C", "D"])
    RN = {"S": 5, "A": 4, "B": 3, "C": 2, "D": 1}
    avg = dict(
        score=float(e["score"].mean()), ot=float(e["ot"].mean()), raise_=float(e["raise_"].mean()),
        rating=float(e["rating"].map(RN).mean()),
    )
    avg["raise"] = avg.pop("raise_")
    top = e[e["tier"] == "상"]
    pct = lambda s: None if len(s) == 0 else round(float(s.mean() * 100), 1)
    num = lambda s, d: None if len(s) == 0 else round(float(s.mean()), d)  # 상 구간이 없으면 평균 대신 없음 처리
    ev = [
        ["야근 월평균(h)", num(top["ot"], 2), round(float(e["ot"].mean()), 2)],
        ["평가 C·D 비율(%)", pct(top["cd"]), pct(e["cd"])],
        ["정기인상률 평균(%)", num(top["raise_"], 2), round(float(e["raise_"].mean()), 2)],
        ["급여밴드 내 위치 평균", num(top["band"], 2), round(float(e["band"].mean()), 2)],
        ["승진 보류 1회 이상 비율(%)", pct(top["hold"] >= 1), pct(e["hold"] >= 1)],
    ]
    ids = e["id"].tolist()
    if mode == "share":
        basis_rows = [["직원 표기", "공유용 파일의 직원 코드(P-XXXX)는 이 파일을 만들 때 새로 붙인 가명이며 원본 사번·결과 번호와 연결되지 않음"]
                      if "직원 A-" in b else [a, b] for a, b in basis_rows]  # 직원 번호를 새 가명 코드로 교체 (대응표는 저장하지 않음)
        codes, used = {}, set()
        for i in ids:
            while True:
                c = "P-" + secrets.token_hex(2).upper()
                if c not in used:
                    used.add(c)
                    break
            codes[i] = c
        e["id"] = e["id"].map(codes)
    emp = [dict(id=r.id, org=str(r.org), tier=str(r.tier), score=round(float(r.score), 2),
                ot=round(float(r.ot), 2), rating=str(r.rating), raise_=round(float(r.raise_), 2),
                band=round(float(r.band), 3), hold=int(r.hold), cd=bool(r.cd))
           for r in e.itertuples(index=False)]
    for d in emp:
        d["raise"] = d.pop("raise_")
    return dict(mode=mode, baseDate=base_date, month=base_date[:7].replace("-", ""),
                built=datetime.date.today().isoformat(), emp=emp, avg=avg,
                orgs=sorted({d["org"] for d in emp}), trend=trend, trendReason=trend_reason,
                basis=basis_rows, evidence=ev)


def write_html(payload, out_path):
    tpl = open(os.path.join(HERE, "template.html"), encoding="utf-8").read()
    data = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    html = tpl.replace("__DATA_JSON__", data)
    open(out_path, "w", encoding="utf-8").write(html)
    return out_path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", required=True)
    ap.add_argument("--source")
    ap.add_argument("--out", default=os.path.join(HERE, ".."))
    a = ap.parse_args()
    e, basis_rows, base_date = load_result(a.result)
    trend, reason = None, "원본 데이터 없음 — 같은 달 원본 인사데이터를 함께 넣으면 표시됩니다."
    if a.source:
        trend, reason = load_source(a.source, base_date)
    os.makedirs(a.out, exist_ok=True)
    for mode, name in (("internal", "dashboard.html"), ("share", "dashboard_share.html")):
        p = build_payload(e, basis_rows, base_date, trend, reason, mode)
        print("만듦:", write_html(p, os.path.join(a.out, name)))
    print(f"직원 {len(e)}명 · 기준일 {base_date} · 월별 추이 {'있음' if trend else '없음(' + reason + ')'}")


if __name__ == "__main__":
    main()
