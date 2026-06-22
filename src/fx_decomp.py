# -*- coding: utf-8 -*-
"""fx_decomp.py — 환율 효과의 3단 분해 모듈 (진입점: note/05_환율효과_분해.ipynb).

질문: 원시 환율 계수(+0.31)는 무엇으로 이루어져 있나?

  원시 효과 (A)  =  물량 동행분  +  기계적 환산(항등식 성분)  +  잔차
                    └ (C)에서 통제 ┘  └ (B)에서 차감·벤치마크 ┘   └ (D)에 남는 것

  (A) 원시:        g_rwa ~ x1                       → 전부 섞인 총 연관
  (B) 기계 환산:   벤치마크 β*(ρ) = ρ·E[w], w=외화자산_{t-1}/RWA_{t-1}
                   + 차감 회귀  (g_rwa − ρ·w·x1) ~ x1   → 기계분 제거 후 잔존
  (C) 물량 통제:   g_rwa ~ x1 + 물량·자본·구성 통제      → 채택 사양(+0.183)
  (D) 통제+차감:   (g_rwa − ρ·w·x1) ~ x1 + 통제        → 물량·기계 모두 제거 후

기계 환산의 논리: 환율이 x1만큼 변하면 외화자산의 원화 환산액이 정의상 x1만큼 변하고,
위험가중치 ρ를 거쳐 RWA에 들어간다. 은행 i의 기계분 기여 = ρ·(FXA_{t-1}/RWA_{t-1})·x1.
ρ는 미관측이므로 구간 [0.5, 1.0]으로 보고한다(1.0 = 모든 외화자산에 최대 가중치를 주는
보수적 상한 — rebet-bounds 설계의 발상).
"""
import matplotlib.pyplot as plt

import common

CONTROLS = ["g_credit", "g_assets", "g_capital", "d_hh_share"]   # 채택 사양의 통제 4종
RHO_LO, RHO_HI = 0.5, 1.0                                        # 위험가중치 가정 구간


def prepare(df=None, rho=RHO_HI):
    """w(전기 외화자산/RWA)와 기계분 차감 종속변수를 추가한 추정표본을 반환.

    g_rwa_exmech = g_rwa − ρ·w·x1  (기계적 환산분을 '최대로' 빼낸 RWA 증가율)
    """
    df = common.load_panel() if df is None else df.copy()
    g = lambda c: df.groupby("bank_short")[c]
    df["w_fx_lag"] = g("fx_assets").shift(1) / g("rwa").shift(1)
    df["mech"] = rho * df["w_fx_lag"] * df["x1"]
    df["g_rwa_exmech"] = df["g_rwa"] - df["mech"]
    return df.dropna(subset=["g_rwa", "g_rwa_exmech", "x1"] + CONTROLS)


def beta_star(est, rho):
    """기계 환산의 이론 벤치마크 β*(ρ) = ρ × E[w]."""
    return rho * est["w_fx_lag"].mean()


def fit_x1(formula, est):
    """주어진 식을 적합해 x1 계수 행(beta·CI·p)과 (N, R²)를 반환."""
    m, mh = common.fit_hc3(formula, est)
    row = common.coef_table(mh, ["x1"]).iloc[0]
    return row, int(m.nobs), m.rsquared


def run_all(df=None):
    """4개 사양의 x1 계수를 한 표로. (이름, β, CI, p, N, R²)"""
    est = prepare(df)
    specs = [
        ("A 원시",        "g_rwa ~ x1"),
        ("B 기계분 차감",  "g_rwa_exmech ~ x1"),
        ("C 물량 통제",    "g_rwa ~ x1 + " + " + ".join(CONTROLS)),
        ("D 통제+차감",    "g_rwa_exmech ~ x1 + " + " + ".join(CONTROLS)),
    ]
    rows = []
    for name, f in specs:
        r, n, r2 = fit_x1(f, est)
        rows.append({"사양": name, "x1 계수": r["beta"], "CI 하한": r["ci_lo"],
                     "CI 상한": r["ci_hi"], "p(HC3)": r["p_hc3"], "N": n, "R2": r2})
    import pandas as pd
    return est, pd.DataFrame(rows)


def fig_ladder(est, table, save=True):
    """x1 계수 사다리 그림 — 4개 사양의 점추정+CI 위에 기계 환산 띠를 겹쳐 그림."""
    lo, hi = beta_star(est, RHO_LO), beta_star(est, RHO_HI)
    fig, ax = plt.subplots(figsize=(8.5, 5))
    ax.axhspan(lo, hi, color="tab:orange", alpha=0.25,
               label=f"mechanical revaluation band  (rho {RHO_LO}-{RHO_HI})")
    ax.axhline(0, color="gray", lw=0.8)
    for i, r in table.iterrows():
        ax.errorbar(i, r["x1 계수"],
                    yerr=[[r["x1 계수"] - r["CI 하한"]], [r["CI 상한"] - r["x1 계수"]]],
                    fmt="o", capsize=6, ms=7, color="tab:blue")
        ax.annotate(f"{r['x1 계수']:+.3f}", (i, r["x1 계수"]),
                    textcoords="offset points", xytext=(10, 0))
    ax.set_xticks(range(len(table)))
    ax.set_xticklabels(["A raw", "B minus-mech", "C controlled", "D ctrl+minus-mech"])
    ax.set_ylabel("x1 coefficient (HC3 95% CI)")
    ax.set_title("Decomposing the FX coefficient")
    ax.legend(loc="upper right")
    fig.tight_layout()
    if save:
        fig.savefig(common.OUT / "fx_decomp_ladder.png", dpi=150)
    return fig
