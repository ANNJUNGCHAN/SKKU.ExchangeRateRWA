# -*- coding: utf-8 -*-
"""common.py — 저장소 공통 헬퍼.

이 저장소는 "RWA 증가율 결정요인" 단일 보고서(report/report.pdf) 프로젝트다.
경로 앵커·패널 로딩·OLS+HC3 적합·진단·강건성 점검처럼 build_panel/analysis/spec_search
세 스크립트가 공유하던 보일러플레이트를 여기로 모았다(과거 eda/spec_search의
일회성 스크립트 10개를 통합 리팩토링한 것; 원본은 git 히스토리 fff9864 참조).

사용:
    import common
    df = common.load_panel()
    m, mh = common.fit_hc3("g_rwa ~ x1 + g_credit", df)
"""
from pathlib import Path

import pandas as pd
from statsmodels.formula.api import ols
from statsmodels.stats.diagnostic import het_breuschpagan, het_white
from statsmodels.stats.outliers_influence import variance_inflation_factor
from statsmodels.stats.stattools import durbin_watson

# ── 경로 (src/ 기준 상대 — cwd 비의존) ────────────────────────────────────────
ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"            # FISIS/ECOS 원자료 (수집 시점 고정 스냅샷)
PANEL = ROOT / "data" / "panel.csv"    # build_panel.py 산출
OUT = ROOT / "outputs"                 # 그림·표·탐색 결과

# 채택 사양 (report.pdf §3 식 (1)) — analysis.py와 보고서가 공유하는 단일 정의
SPEC_Y = "g_rwa"
SPEC_XS = ["x1", "g_credit", "g_assets", "g_capital", "d_hh_share"]
SPEC = f"{SPEC_Y} ~ " + " + ".join(SPEC_XS)

# 정책은행(가계 영업 부재·고밀도) — 강건성 점검에서 제외 표본을 만들 때 사용
POLICY_BANKS = ("KDB", "KEXIM")


def load_panel():
    """data/panel.csv 로드 (은행·기간 정렬 보장)."""
    return pd.read_csv(PANEL).sort_values(["bank_short", "period"]).reset_index(drop=True)


def fit_hc3(formula, d):
    """OLS 적합 — (보통 SE, HC3 강건 SE) 두 결과를 반환.

    계수는 동일하고 표준오차만 다르다. 유의성 판단은 HC3 기준(이분산 대비).
    """
    m = ols(formula, d).fit()
    mh = ols(formula, d).fit(cov_type="HC3")
    return m, mh


def coef_table(mh, xs=None):
    """HC3 결과 → 변수별 (beta, CI 하한/상한, p) DataFrame."""
    ci = mh.conf_int()
    rows = []
    for v in (xs or mh.params.index):
        if v in mh.params.index:
            rows.append({"var": v, "beta": mh.params[v],
                         "ci_lo": ci.loc[v, 0], "ci_hi": ci.loc[v, 1],
                         "p_hc3": mh.pvalues[v]})
    return pd.DataFrame(rows)


def winsor(s, lo=0.01, hi=0.99):
    """양끝 분위수 클립(이상치 완화)."""
    return s.clip(s.quantile(lo), s.quantile(hi))


def diagnostics(m, d, xs):
    """잔차 진단: VIF(설명변수별)·Breusch-Pagan·White·Durbin-Watson."""
    X = d[xs].assign(const=1.0)
    vif = {c: variance_inflation_factor(X.values, i)
           for i, c in enumerate(X.columns) if c != "const"}
    return {"vif": vif,
            "bp_p": het_breuschpagan(m.resid, m.model.exog)[1],
            "white_p": het_white(m.resid, m.model.exog)[1],
            "dw": durbin_watson(m.resid)}


def robustness(formula, d, xs, ycol):
    """강건성 변형 4종을 적합해 {이름: coef_table}로 반환.

    (1) winsor: 종속·설명변수 전부 1%/99% 클립 — 이상치 주도 여부
    (2) bank_fe: 은행 더미 추가 — 은행 간 수준차가 아닌 은행 내 변동인지
    (3) ex_policy: 정책은행(KDB·KEXIM) 제외 — 특수 은행 의존 여부
    (4) leaveout_worst_p: 은행 1개씩 제외 16회 중 변수별 최악 p — 단일 은행 의존 여부
    """
    out = {}
    w = d.copy()
    for c in [ycol] + xs:
        w[c] = winsor(w[c])
    out["winsor"] = coef_table(fit_hc3(formula, w)[1], xs)
    out["bank_fe"] = coef_table(fit_hc3(formula + " + C(bank_short)", d)[1], xs)
    out["ex_policy"] = coef_table(
        fit_hc3(formula, d[~d.bank_short.isin(POLICY_BANKS)])[1], xs)
    worst = {v: 0.0 for v in xs}
    for b in d.bank_short.unique():
        sub = fit_hc3(formula, d[d.bank_short != b])[1]
        for v in xs:
            worst[v] = max(worst[v], sub.pvalues[v])
    out["leaveout_worst_p"] = worst
    return out
