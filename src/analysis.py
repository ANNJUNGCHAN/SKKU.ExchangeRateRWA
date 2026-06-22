# -*- coding: utf-8 -*-
"""analysis.py — 채택 사양(보고서 식 (1))의 본추정·진단·강건성·그림 모듈.

사양: g_rwa ~ x1 + g_credit + g_assets + g_capital + d_hh_share  (common.SPEC)
  - 신호(해석 대상): x1(환율 재평가 전이), d_hh_share(가계비중 구성효과)
  - 통제(준기계적): g_credit·g_assets(익스포저 물량), g_capital(자본 동시성)

사용(모듈 — 진입점은 note/03_본분석.ipynb):
  import analysis
  est, m, mh, tab = analysis.fit_main()        # 본추정
  analysis.fig_coef_ci(tab)                    # 그림 1 (outputs/coef_ci.png 저장)
  analysis.fig_fitted_actual(m, est)           # 그림 2 (outputs/fitted_actual.png)
진단·강건성은 common.diagnostics / common.robustness를 그대로 쓴다.
보고서(report/report.tex)의 모든 수치가 이 모듈 출력과 일치해야 한다.
"""
import matplotlib.pyplot as plt

import common

# 그림 라벨(영문 — 콘솔/폰트 인코딩 이슈 회피)
NAME = {"x1": "FX change (x1)", "g_credit": "Total credit growth",
        "g_assets": "Asset growth", "g_capital": "Capital growth",
        "d_hh_share": "d(HH loan share) x100"}


def fit_main(df=None):
    """채택 사양 본추정 → (추정표본, OLS 결과, HC3 결과, 계수표)."""
    df = common.load_panel() if df is None else df
    est = df.dropna(subset=[common.SPEC_Y] + common.SPEC_XS).copy()
    m, mh = common.fit_hc3(common.SPEC, est)
    return est, m, mh, common.coef_table(mh)


def fit_credit(df=None):
    """종속변수를 신용·운영RWA(C2)로 바꾼 동일 사양 → (N, R², 계수표)."""
    df = common.load_panel() if df is None else df
    crd = df.dropna(subset=["g_rwa_credit"] + common.SPEC_XS)
    mc, mch = common.fit_hc3("g_rwa_credit ~ " + " + ".join(common.SPEC_XS), crd)
    return int(mc.nobs), mc.rsquared, common.coef_table(mch, common.SPEC_XS)


def fig_coef_ci(tab, save=True):
    """그림 1 — 계수 + HC3 95% CI 포레스트. d_hh_share는 ×100(%p당 %p)으로 표시."""
    fig, ax = plt.subplots(figsize=(8, 4.5))
    for i, v in enumerate(common.SPEC_XS):
        r = tab[tab["var"] == v].iloc[0]
        scale = 100 if v == "d_hh_share" else 1
        ax.errorbar(r["beta"] * scale, i,
                    xerr=[[(r["beta"] - r["ci_lo"]) * scale],
                          [(r["ci_hi"] - r["beta"]) * scale]],
                    fmt="o", capsize=5, color="tab:blue", ms=7)
    ax.axvline(0, color="gray", lw=0.8)
    ax.set_yticks(range(len(common.SPEC_XS)))
    ax.set_yticklabels([NAME[v] for v in common.SPEC_XS])
    ax.invert_yaxis()
    ax.set_xlabel("coefficient (HC3 95% CI)")
    ax.set_title("RWA growth determinants: coefficients")
    fig.tight_layout()
    if save:
        fig.savefig(common.OUT / "coef_ci.png", dpi=150)
    return fig


def fig_fitted_actual(m, est, save=True):
    """그림 2 — 적합값 vs 실제값 산점도 (R² 시각화)."""
    fig, ax = plt.subplots(figsize=(6.5, 6))
    ax.scatter(m.fittedvalues * 100, est[common.SPEC_Y] * 100, s=14, alpha=0.45)
    lim = [-12, 15]
    ax.plot(lim, lim, color="red", lw=1, label="45-degree line")
    ax.set_xlim(lim); ax.set_ylim(lim)
    ax.set_xlabel("fitted RWA growth (%)")
    ax.set_ylabel("actual RWA growth (%)")
    ax.set_title(f"Fitted vs actual (R$^2$={m.rsquared:.2f}, N={int(m.nobs)})")
    ax.legend()
    fig.tight_layout()
    if save:
        fig.savefig(common.OUT / "fitted_actual.png", dpi=150)
    return fig
