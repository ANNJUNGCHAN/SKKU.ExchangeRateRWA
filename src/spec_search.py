# -*- coding: utf-8 -*-
"""spec_search.py — 사양 탐색 절차의 통합 재현 스크립트.

보고서 §1의 탐색(원래 워크플로 에이전트 5종이 분담)을 한 스크립트로 재현 가능하게
통합한 것이다. 절차:

  1. Y 후보별로 X 후보 44종을 단변량 |t| 기준 사전선별(top-K)
  2. 선별된 후보의 크기 1~5 부분집합을 전수 적합
  3. 제약: 전 계수 HC3 p<0.05, N>=450, 사양 내 상관 |r|>0.95 쌍 금지
  4. **항등식 가드**: 종속변수의 분자/분모 증가율을 우변에 두는 조합은 탐색에서 제외
     (보고서 §6에서 기각된 함정 — d_dens↔g_assets, d_bis↔g_capital·g_rwa 계열)
  5. adj R² 내림차순 순위표를 outputs/spec_search_ranked.csv로 저장

주의: 이것은 탐색적 절차다. 여기서 나온 p값은 사전 가설검정이 아니며, 채택 사양은
별도의 강건성 점검(analysis.py)과 표본 외 확증을 거쳐야 한다(보고서 §7).
사용(모듈 — 진입점은 note/04_사양탐색.ipynb):
  import spec_search
  ranked = spec_search.run_all()    # 수 분 소요, outputs/spec_search_ranked.csv 저장
"""
from itertools import combinations

import numpy as np
import pandas as pd
from statsmodels.formula.api import ols

import common

# ── 후보 정의 ─────────────────────────────────────────────────────────────────
Y_CANDS = ["g_rwa", "g_rwa_credit", "g_rwa_market", "d_dens", "d_bis"]
X_POOL = [
    # 잔액 증가율
    "g_assets", "g_loans", "g_loan_hh", "g_loan_corp", "g_loan_sme", "g_loan_large",
    "g_mort", "g_sec", "g_credit", "g_fxa", "g_fxl", "g_capital", "g_npl", "g_deriv",
    "g_fxloan", "g_fxsec", "g_fxdepo",
    # 비율 차분
    "d_hh_share", "d_sme_share", "d_sec_share", "d_fx_share", "d_npl_ratio",
    "d_delinq", "d_delinq_hh", "d_delinq_sme", "d_delinq_large",
    # 시차 수준
    "cet1_lag", "bis_lag", "head_lag", "npl_ratio_lag", "delinq_lag",
    "fx_share_lag", "netfx_share_lag",
    # 거시·동학·계절
    "x1", "x1_lag1", "d_spread", "d_govt3y", "d_corp3y",
    "g_rwa_lag1", "g_rwa_credit_lag1", "g_assets_lag1",
    "dum_q2", "dum_q3", "dum_q4",
]
# 항등식 가드: Y → 우변 투입 금지 변수 (근거는 build_panel.py §2의 항등식 주석)
IDENTITY_GUARD = {
    "d_dens": {"g_assets", "g_rwa_lag1"},                      # 분모 증가율
    "d_bis": {"g_capital", "g_rwa_lag1", "g_rwa_credit_lag1"},  # 분자 증가율·분모 시차
    "g_rwa_credit": {"g_rwa_lag1"},
}
TOP_K = 12          # 사전선별 폭
MAX_SIZE = 5        # 사양 내 최대 설명변수 수
MIN_N = 450
ALPHA = 0.05
CORR_CAP = 0.95


def prescreen(d, y, pool):
    """단변량 |t|로 후보를 사전선별 — 전수조합의 폭발을 막는 1차 필터."""
    ts = []
    for x in pool:
        sub = d.dropna(subset=[y, x])
        if len(sub) < MIN_N:
            continue
        mh = ols(f"{y} ~ {x}", sub).fit(cov_type="HC3")
        ts.append((abs(mh.tvalues[x]), x))
    return [x for _, x in sorted(ts, reverse=True)[:TOP_K]]


def search_y(d, y, pool=None):
    """한 Y에 대한 부분집합 전수 탐색 → 제약 통과 사양 목록.

    pool을 지정하면 그 후보만 탐색(예: advanced.py의 비기계 풀). 기본은 X_POOL 전체.
    """
    pool = [x for x in (pool or X_POOL) if x not in IDENTITY_GUARD.get(y, set())]
    top = prescreen(d, y, pool)
    corr = d[top].corr().abs()
    found = []
    for k in range(1, MAX_SIZE + 1):
        for xs in combinations(top, k):
            if any(corr.loc[a, b] > CORR_CAP for a, b in combinations(xs, 2)):
                continue
            sub = d.dropna(subset=[y, *xs])
            if len(sub) < MIN_N:
                continue
            m, mh = common.fit_hc3(f"{y} ~ " + " + ".join(xs), sub)
            if all(mh.pvalues[x] < ALPHA for x in xs):
                found.append({"y": y, "xs": " + ".join(xs), "k": k,
                              "n": int(m.nobs), "r2": m.rsquared,
                              "adj_r2": m.rsquared_adj})
    return found


def run_all(df=None, save=True):
    """5개 Y 전부 탐색 → adj R² 내림차순 순위표 (save=True면 outputs에 저장)."""
    df = common.load_panel() if df is None else df
    rows = []
    for y in Y_CANDS:
        res = search_y(df, y)
        rows += res
        best = max(res, key=lambda r: r["adj_r2"]) if res else None
        print(f"{y}: {len(res)} specs pass"
              + (f", best adjR2={best['adj_r2']:.3f} [{best['xs']}]" if best else ""))
    ranked = pd.DataFrame(rows).sort_values("adj_r2", ascending=False)
    if save:
        ranked.to_csv(common.OUT / "spec_search_ranked.csv",
                      index=False, encoding="utf-8-sig")
    return ranked
