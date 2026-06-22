# -*- coding: utf-8 -*-
"""build_panel.py — data/raw의 원자료 8개 → 분석 패널(data/panel.csv) 구축 모듈.

16개 한국 은행 × 2015Q1–2024Q4 분기 패널에, 회귀에 쓸 분기 단위 파생변수
(증가율·차분·시차·계절더미)를 전부 붙인다. **모든 파생은 분기(1기) 단위**이며
장기 차분은 만들지 않는다(프로젝트 제약).

사용(모듈 — 진입점은 note/02_패널_구축.ipynb):
  import build_panel
  df = build_panel.build()        # data/panel.csv 저장 후 DataFrame 반환

원자료 출처(수집: src/collect.py, 스냅샷: data/raw):
  fisis_core_panel.csv  SA014(RWA·CET1)+SA003(자산)+SA006(외화)+SA045/SA040(대출·연체)
                        +SA047(주담대)+ECOS 731Y004(환율) 병합본
  fisis_capital.csv     SA014: BIS·기본자본비율·자기자본액·신용운영RWA(C2)
  fisis_bank.csv        외화부채·통화파생 명목
  ecos_macro.csv        국고3y·회사채AA3y·신용스프레드 (은행 공통 거시)
  fisis_plus.csv        총여신·고정이하여신·유가증권
  fisis_fx_buckets.csv  외화 예치금/대출/증권/기타 버킷
  fisis_rwa_market.csv  시장위험 RWA
  fisis_delinq.csv      부문별(대기업/중기/개인사업자/가계) 연체율
"""
import numpy as np
import pandas as pd

import common

# 병합 명세: (파일, 가져올 열) — 키는 전부 bank_short × period
BANK_SOURCES = [
    ("fisis_capital.csv", ["bis", "tier1", "capital", "rwa_credit"]),
    ("fisis_bank.csv", ["fx_liab", "deriv"]),
    ("fisis_plus.csv", ["total_loans", "npl_amt", "securities"]),
    ("fisis_fx_buckets.csv", ["fx_depo", "fx_loan", "fx_sec", "fx_other"]),
    ("fisis_rwa_market.csv", ["rwa_market"]),
    ("fisis_delinq.csv", ["delinq_large", "delinq_sme", "delinq_soho", "delinq_hh"]),
    # 확장(2026-06-10): 수익성·유동성·충당금·예금구조 — 비기계 결정요인 후보
    ("fisis_extra.csv", ["roa", "roe", "nim", "lcr", "llp_cov_npl",
                         "krw_deposits", "demand_dep"]),
]
# 잔액 → 분기 증가율 매핑
GROWTH = {"total_assets": "g_assets", "loan_total": "g_loans", "loan_hh": "g_loan_hh",
          "loan_corp": "g_loan_corp", "loan_sme": "g_loan_sme", "loan_large": "g_loan_large",
          "mort_hh": "g_mort", "securities": "g_sec", "total_loans": "g_credit",
          "fx_assets": "g_fxa", "fx_liab": "g_fxl", "capital": "g_capital",
          "npl_amt": "g_npl", "deriv": "g_deriv",
          "fx_loan": "g_fxloan", "fx_sec": "g_fxsec", "fx_depo": "g_fxdepo"}


def build(save=True):
    """원자료 병합 + 파생변수 생성 → 패널 DataFrame (save=True면 data/panel.csv 저장)."""
    # ── 1) 병합 ──────────────────────────────────────────────────────────────
    df = pd.read_csv(common.RAW / "fisis_core_panel.csv")
    for fname, cols in BANK_SOURCES:
        add = pd.read_csv(common.RAW / fname)[["bank_short", "period"] + cols]
        df = df.merge(add, on=["bank_short", "period"], how="left")
    macro = pd.read_csv(common.RAW / "ecos_macro.csv")[
        ["period", "govt3y", "corp_aa3y", "credit_spread"]]
    df = df.merge(macro, on="period", how="left")
    df = df.sort_values(["bank_short", "period"]).reset_index(drop=True)
    G = lambda c: df.groupby("bank_short")[c]   # 은행 내 시계열 연산용

    # ── 2) Y 후보: RWA 관련값의 분기 증가율/차분 ─────────────────────────────
    df["g_rwa"] = G("rwa").pct_change()                 # 총RWA 증가율 (채택 사양의 Y)
    df["g_rwa_credit"] = G("rwa_credit").pct_change()   # 신용·운영RWA(C2)
    df["g_rwa_market"] = G("rwa_market").pct_change()   # 시장RWA (잡음 큼)
    df["dens"] = df["rwa"] / df["total_assets"] * 100   # RWA 밀도(%)
    df["d_dens"] = G("dens").diff()
    df["d_bis"] = G("bis").diff()
    # ⚠ 항등식 주의(spec_search.IDENTITY_GUARD의 근거):
    #   d_dens ≡ dens_lag·(g_rwa − g_assets)/(1+g_assets) → 우변에 g_assets 투입 금지
    #   d_bis  ≡ bis_lag·(g_capital − g_rwa)/(1+g_rwa)    → 우변에 g_capital 투입 금지

    # ── 3) X 후보 (a): 잔액 증가율 ────────────────────────────────────────────
    for src, nm in GROWTH.items():
        df[nm] = G(src).pct_change()

    # ── 4) X 후보 (b): 비율의 차분·시차 (수준은 지속성이 높아 시차만) ─────────
    df["hh_share"] = df["loan_hh"] / df["loan_total_krw"] * 100   # 가계대출 비중(%)
    df["sme_share"] = df["loan_sme"] / df["loan_total"] * 100
    df["sec_share"] = df["securities"] / df["total_assets"] * 100
    df["fx_share"] = df["fx_assets"] / df["total_assets"] * 100
    df["npl_ratio"] = df["npl_amt"] / df["total_loans"] * 100
    df["netfx_share"] = (df["fx_assets"] - df["fx_liab"]) / df["total_assets"] * 100
    # 확장 비율(비기계 후보): 핵심예금비중 = 요구불/원화예수금, 예대율 = 원화대출/예수금
    df["core_dep_share"] = df["demand_dep"] / df["krw_deposits"] * 100
    df["ldr"] = df["loan_total_krw"] / df["krw_deposits"] * 100
    for c in ["hh_share", "sme_share", "sec_share", "fx_share", "npl_ratio",
              "delinq", "delinq_hh", "delinq_sme", "delinq_large",
              "nim", "lcr", "llp_cov_npl", "core_dep_share", "ldr"]:
        df[f"d_{c}"] = G(c).diff()
    for c in ["cet1", "bis", "npl_ratio", "delinq", "fx_share", "netfx_share",
              "nim", "lcr", "llp_cov_npl", "core_dep_share", "ldr"]:
        df[f"{c}_lag"] = G(c).shift(1)
    df["head_lag"] = df["cet1_lag"] - 7.0   # 자본여유 = CET1(전기) − 최저(4.5+버퍼2.5)

    # ── 5) X 후보 (c): 거시·동학·계절 ────────────────────────────────────────
    df["x1"] = G("usdkrw").pct_change()     # 원/달러 변화율 (은행 공통 — 유효 ~38분기)
    df["d_spread"] = G("credit_spread").diff()
    df["d_govt3y"] = G("govt3y").diff()
    df["d_corp3y"] = G("corp_aa3y").diff()
    for c in ["g_rwa", "g_rwa_credit", "g_assets", "x1"]:
        df[f"{c}_lag1"] = G(c).shift(1)
    df["q"] = df["period"].str[-2:]
    for qq in ["Q2", "Q3", "Q4"]:
        df[f"dum_{qq.lower()}"] = (df["q"] == qq).astype(int)

    # ── 6) 정리·저장 (0 잔액 기저의 증가율이 만드는 inf 제거) ─────────────────
    df = df.replace([np.inf, -np.inf], np.nan)
    if save:
        df.to_csv(common.PANEL, index=False, encoding="utf-8-sig")
    return df


if __name__ == "__main__":
    build()
    print("OK panel ->", common.PANEL)
