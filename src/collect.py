# -*- coding: utf-8 -*-
"""collect.py — data/raw의 원자료 8개를 FISIS/ECOS OpenAPI에서 재수집.

data/raw/*.csv는 수집 시점 스냅샷이다. 이 스크립트는 같은 스키마(파일명·열 이름·열 순서)로
전부 다시 받는다. 과거 실험 트리의 수집기 6종(git b96755b의 experiments/code·_archive)을
하나로 통합한 것 — listNo별 계정을 합집합으로 묶어 은행당 8회 호출로 끝낸다
(예전엔 실험마다 따로 불러 중복 호출이 많았다).

  파일                  내용                                  원천
  fisis_core_panel.csv  RWA·CET1·자산·외화·대출구성·연체·주담대·환율  SA014/SA003/SA006/SA045/SA040/SA047 + ECOS 731Y004
  fisis_capital.csv     BIS·기본자본·자기자본액·총/신용RWA          SA014
  fisis_bank.csv        신용RWA·자기자본·외화자산/부채·파생명목      SA014/SA006/SA003/SA005
  ecos_macro.csv        국고3y·회사채AA-3y·신용스프레드·환율        ECOS 817Y002(일별→분기평균)·731Y004
  fisis_plus.csv        총여신·고정이하여신·유가증권               SA015/SA003
  fisis_fx_buckets.csv  외화 예치/대출/증권/기타 버킷·신용RWA       SA006/SA014
  fisis_rwa_market.csv  시장위험 RWA = C1−C2                    SA014
  fisis_delinq.csv      부문별 연체율·잔액·연체액·외화부채          SA040/SA006/SA003

키: 저장소 루트 .env의 FISIS_API_KEY·ECOS_API_KEY (코드에 하드코딩 금지).
사용(모듈 — 진입점은 note/01_데이터_수집.ipynb):
  import collect
  collect.collect_all()                  # data/raw에 8개 전부 (스냅샷 덮어씀!)
  collect.collect_all(Path("tmp"))       # 다른 폴더에 받아 스냅샷과 비교용
주의: FISIS는 과거치가 정정될 수 있어 재수집 값이 스냅샷과 미세하게 다를 수 있다.
"""
from pathlib import Path

import pandas as pd
import requests

import common

START_MM, END_MM = "201503", "202412"          # 2015Q1~2024Q4 (분기말 월)
# 표본 16개 국내은행 financeCd — 시중 5·외국계 2·정책 3·지방 6
BANKS = [
    ("KB", "0010927"), ("Shinhan", "0011625"), ("Woori", "0010001"), ("Hana", "0013909"),
    ("NH", "0013175"), ("SC", "0010002"), ("Citi", "0010006"),
    ("IBK", "0010026"), ("KDB", "0010030"), ("KEXIM", "0010031"),
    ("Busan", "0010017"), ("Daegu", "0010016"), ("Kyongnam", "0010024"),
    ("Gwangju", "0010019"), ("Jeonbuk", "0010022"), ("Jeju", "0010020"),
]

# 은행당 1회씩 부를 listNo → 필요한 모든 파일의 계정 합집합
SA040_SEG = {"A": "tot", "BA": "large", "BB": "sme", "BBA": "soho", "C": "hh"}
FISIS_ACCOUNTS = {
    "SA014": {"A", "A1", "A2", "B", "B1", "C", "C1", "C2"},
    "SA003": {"A", "A2"},
    "SA006": {"B16", "B17", "B19", "B1A", "A16", "A17", "A18", "A19"},
    "SA005": {"E"},
    "SA015": {"A", "B4"},
    "SA045": {"A", "B", "D"},
    "SA047": {"B1"},
    "SA040": {f"{cd}{i}" for cd in SA040_SEG for i in "123"} | {"B1"},
    # ── 확장 수집(2026-06-10 코드 검증) — 비기계 결정요인 탐색용 보조 지표 ──
    "SA017": {"A6", "A7", "C"},     # 수익성: ROA·ROE(2015~19는 Q4만 보고)·NIM(40분기 완전)
    "SA018": {"C1"},                # 유동성커버리지비율 LCR(%) — 40분기 완전
    "SA042": {"A", "B", "C"},       # 대손충당금: 잔액·총여신대비%·고정이하대비 커버리지%
    "SA028": {"A", "A1", "A2"},     # 형태별 예수금: 원화예수금·요구불(핵심)·저축성
    # 참고: 레버리지비율(기본자본/총익스포저)은 FISIS 국내은행에 미제공(전 카탈로그 확인)
}
FX_A = ["B16", "B17", "B19", "B1A"]            # 외화자산(자금운용 합)
FX_L = ["A16", "A17", "A18", "A19"]            # 외화부채(자금조달 합)


# ── API 헬퍼 (구 shared/quant.py에서 이식) ────────────────────────────────────
def _load_key(name):
    for line in (common.ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if line.startswith(name):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise RuntimeError(f"{name} not in .env")


def _num(x):
    try:
        return float(str(x).replace(",", "").strip())
    except (ValueError, TypeError):
        return None


def basemm_to_period(mm):
    """'YYYYMM'(분기말 월) → 'YYYYQn'."""
    q = {"03": "Q1", "06": "Q2", "09": "Q3", "12": "Q4"}.get(str(mm)[4:6])
    return f"{str(mm)[:4]}{q}" if q else None


def fetch_fisis(key, finance_cd, list_no, accounts):
    """한 은행·한 listNo의 분기 시계열 → {period: {account_cd: 값}}."""
    res = requests.get(
        "http://fisis.fss.or.kr/openapi/statisticsInfoSearch.json",
        params={"lang": "kr", "auth": key, "financeCd": finance_cd, "listNo": list_no,
                "term": "Q", "startBaseMm": START_MM, "endBaseMm": END_MM},
        timeout=30).json().get("result", {})
    assert res.get("err_cd") in (None, "000"), f"{list_no} err: {res.get('err_msg')}"
    by_p = {}
    for row in res.get("list", []) or []:
        p, acc = basemm_to_period(row.get("base_month")), row.get("account_cd")
        if p and acc in accounts:
            by_p.setdefault(p, {})[acc] = _num(row.get("a"))
    return by_p


def fetch_ecos(key, code, cycle, t0, t1, item):
    """ECOS StatisticSearch → [(TIME, 값)]."""
    pay = requests.get(
        f"https://ecos.bok.or.kr/api/StatisticSearch/{key}/json/kr/1/100000/"
        f"{code}/{cycle}/{t0}/{t1}/{item}", timeout=60).json()
    assert "StatisticSearch" in pay, f"ECOS {code}: {str(pay)[:160]}"
    out = []
    for r in pay["StatisticSearch"]["row"]:
        v = _num(r.get("DATA_VALUE"))
        if v is not None:
            out.append((r["TIME"], v))
    return out


# ── 수집 본체 ─────────────────────────────────────────────────────────────────
def fetch_all_fisis(key):
    """은행 16 × listNo 8 = 128회 호출로 전 계정을 메모리에 적재."""
    store = {}                                  # store[bank][listNo][period][acc] = 값
    for short, cd in BANKS:
        store[short] = {ln: fetch_fisis(key, cd, ln, accs)
                        for ln, accs in FISIS_ACCOUNTS.items()}
        print(f"  {short:8} fetched")
    return store


def rows_from(store, list_specs, extra=None):
    """store → long DataFrame. list_specs = [(listNo, {acc: 열이름}), ...].

    extra(bank, period, store[bank]) 콜백으로 합산 열(fx_assets 등)을 추가할 수 있다.
    """
    recs = []
    for short, _ in BANKS:
        periods = set()
        for ln, _accs in list_specs:
            periods |= set(store[short][ln])
        for p in sorted(periods):
            row = {"bank_short": short, "period": p}
            for ln, accs in list_specs:
                for acc, nm in accs.items():
                    row[nm] = store[short][ln].get(p, {}).get(acc)
            if extra:
                row.update(extra(short, p, store[short]))
            recs.append(row)
    return pd.DataFrame(recs)


def _sum_accs(by_p, p, accs):
    vals = [by_p.get(p, {}).get(a) for a in accs]
    vals = [v for v in vals if v is not None]
    return sum(vals) if vals else None


def build_all(store, ekey, out_dir):
    """store + ECOS → 8개 CSV (스냅샷과 동일 스키마·열 순서)."""
    usd = pd.DataFrame(fetch_ecos(ekey, "731Y004", "Q", "2015Q1", "2024Q4",
                                  "0000001/0000200"), columns=["period", "usdkrw"])

    # 1) fisis_core_panel.csv — 구 rwa_density_determinants 병합본
    core = rows_from(store, [
        ("SA014", {"A2": "cet1", "C": "rwa"}),
        ("SA003", {"A": "total_assets"}),
        ("SA006", {"B16": "fx_b16", "B17": "fx_b17", "B19": "fx_b19", "B1A": "fx_b1a"}),
        ("SA045", {"A": "loan_corp", "B": "loan_hh", "D": "loan_total_krw"}),
        ("SA040", {"A1": "loan_total", "B1": "loan_corp40", "BA1": "loan_large",
                   "BB1": "loan_sme", "A3": "delinq"}),
        ("SA047", {"B1": "mort_hh"}),
    ], extra=lambda b, p, s: {"fx_assets": _sum_accs(s["SA006"], p, FX_A)})
    core = core.merge(usd, on="period", how="left")
    core.to_csv(out_dir / "fisis_core_panel.csv", index=False, encoding="utf-8-sig")

    # 2) fisis_capital.csv — 자본 지표 일습 (SA014)
    rows_from(store, [("SA014", {"A": "bis", "A1": "tier1", "A2": "cet1", "B": "capital",
                                 "B1": "tier1_amt", "C": "rwa_total", "C2": "rwa_credit"})]
              ).to_csv(out_dir / "fisis_capital.csv", index=False, encoding="utf-8-sig")

    # 3) fisis_bank.csv — 신용RWA·자기자본·외화자산/부채·파생명목
    rows_from(store, [("SA014", {"C2": "rwa_credit", "B": "equity"})],
              extra=lambda b, p, s: {
                  "fx_assets": _sum_accs(s["SA006"], p, FX_A),
                  "fx_liab": _sum_accs(s["SA006"], p, FX_L),
                  "total_assets": s["SA003"].get(p, {}).get("A"),
                  "deriv": s["SA005"].get(p, {}).get("E")}
              ).to_csv(out_dir / "fisis_bank.csv", index=False, encoding="utf-8-sig")

    # 4) ecos_macro.csv — 일별 시장금리(817Y002)를 분기 평균으로
    def daily_q_mean(item):
        d = pd.DataFrame(fetch_ecos(ekey, "817Y002", "D", "20150101", "20241231", item),
                         columns=["d", "v"])
        d["period"] = d["d"].str[:4] + "Q" + ((d["d"].str[4:6].astype(int) - 1) // 3 + 1).astype(str)
        return d.groupby("period")["v"].mean()

    macro = pd.DataFrame({"govt3y": daily_q_mean("010200000"),      # 국고채 3년
                          "corp_aa3y": daily_q_mean("010300000")})  # 회사채 AA- 3년
    macro["credit_spread"] = macro["corp_aa3y"] - macro["govt3y"]
    macro = macro.reset_index().merge(usd, on="period", how="outer").sort_values("period")
    macro.to_csv(out_dir / "ecos_macro.csv", index=False, encoding="utf-8-sig")

    # 5) fisis_plus.csv — 총여신·고정이하·유가증권
    rows_from(store, [("SA015", {"A": "total_loans", "B4": "npl_amt"}),
                      ("SA003", {"A2": "securities"})]
              ).to_csv(out_dir / "fisis_plus.csv", index=False, encoding="utf-8-sig")

    # 6) fisis_fx_buckets.csv — 외화 버킷 + 신용RWA
    rows_from(store, [("SA014", {"C2": "rwa_credit"}),
                      ("SA006", {"B16": "fx_depo", "B17": "fx_loan",
                                 "B19": "fx_sec", "B1A": "fx_other"})]
              ).to_csv(out_dir / "fisis_fx_buckets.csv", index=False, encoding="utf-8-sig")

    # 7) fisis_rwa_market.csv — 시장위험 RWA = C1 − C2 (둘 다 있는 분기만)
    mkt = rows_from(store, [("SA014", {"C1": "c1", "C2": "c2"})])
    mkt = mkt.dropna(subset=["c1", "c2"]).copy()
    mkt["rwa_market"] = mkt["c1"] - mkt["c2"]
    mkt.to_csv(out_dir / "fisis_rwa_market.csv", index=False, encoding="utf-8-sig")

    # 9) fisis_extra.csv — 수익성·유동성·충당금·예금구조 (비기계 결정요인 탐색용)
    rows_from(store, [
        ("SA017", {"A6": "roa", "A7": "roe", "C": "nim"}),
        ("SA018", {"C1": "lcr"}),
        ("SA042", {"A": "llp_balance", "B": "llp_ratio_total", "C": "llp_cov_npl"}),
        ("SA028", {"A": "krw_deposits", "A1": "demand_dep", "A2": "savings_dep"}),
    ]).to_csv(out_dir / "fisis_extra.csv", index=False, encoding="utf-8-sig")

    # 8) fisis_delinq.csv — 부문별 연체율(*3)·잔액(*1)·연체액(*2) + 외화부채·총자산
    seg_cols = {}
    for pref, label in [("3", "delinq"), ("1", "bal"), ("2", "odue")]:
        for cd, nm in SA040_SEG.items():
            seg_cols[f"{cd}{pref}"] = f"{label}_{nm}"
    rows_from(store, [("SA040", seg_cols)],
              extra=lambda b, p, s: {
                  "fx_liab": _sum_accs(s["SA006"], p, FX_L),
                  "total_assets": s["SA003"].get(p, {}).get("A")}
              ).to_csv(out_dir / "fisis_delinq.csv", index=False, encoding="utf-8-sig")


def collect_all(out_dir=None):
    """전체 재수집 — FISIS 128회 + ECOS 3회 호출, 8개 CSV 저장. (수 분 소요)

    out_dir=None이면 data/raw(스냅샷)를 덮어쓴다. 비교 수집은 다른 경로를 넘길 것.
    """
    out_dir = Path(out_dir) if out_dir else common.RAW
    out_dir.mkdir(parents=True, exist_ok=True)
    fkey, ekey = _load_key("FISIS_API_KEY"), _load_key("ECOS_API_KEY")
    store = fetch_all_fisis(fkey)
    build_all(store, ekey, out_dir)
    summary = []
    for f in sorted(out_dir.glob("*.csv")):
        df = pd.read_csv(f)
        summary.append({"file": f.name, "rows": len(df), "cols": len(df.columns)})
    return pd.DataFrame(summary)


if __name__ == "__main__":
    import sys
    # python collect.py            → data/raw 스냅샷 덮어쓰기 (재수집)
    # python collect.py <out_dir>  → 다른 폴더에 받아 스냅샷과 비교
    out = sys.argv[1] if len(sys.argv) > 1 else None
    print(collect_all(out).to_string(index=False))
    print("OK raw ->", Path(out) if out else common.RAW)
