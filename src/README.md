# 분석 로직

데이터 수집·패널 구축·회귀 추정을 담은 파이썬 모듈 4개. `common`은 공유 유틸,
`collect`/`build_panel`은 직접 실행하는 스크립트, `analysis`는 import 해서 쓰는 함수 모음이다.
경로는 전부 `common.ROOT` 기준 상대라 cwd에 비의존이다.

```
collect.py  ──→  data/raw/*.csv  ──→  build_panel.py  ──→  data/panel.csv  ──→  analysis.py
 (재수집)         (스냅샷, 추적)        (병합·파생)          (파생물)            (추정·그림)
                                          └────────── common.py (경로·OLS+HC3·진단·강건성) ──────────┘
```

실행 진입점은 루트에서 `env/Scripts/python.exe`. `cp949` 콘솔이면 `PYTHONIOENCODING=utf-8` 권장.

## 파일

### `common.py` — 공통 헬퍼 (다른 셋이 import)
- **경로 앵커**: `ROOT`·`RAW`·`PANEL`·`OUT`.
- **채택 사양 상수**: `SPEC_Y="g_rwa"`, `SPEC_XS=[x1, g_credit, g_assets, g_capital, d_hh_share]`, `SPEC`.
- **추정**: `fit_hc3(formula, d)` → (보통 SE, HC3 강건 SE) 두 결과. 유의성은 HC3 기준.
- **표화**: `coef_table(mh)` → 변수별 (beta·CI·p) DataFrame. `winsor()` 양끝 분위수 클립.
- **진단**: `diagnostics()` → VIF·Breusch-Pagan·White·Durbin-Watson.
- **강건성**: `robustness()` → winsor · 은행 고정효과 · 정책은행(KDB·KEXIM) 제외 · leave-one-out 4종.

### `collect.py` — FISIS·ECOS 재수집 (스크립트)
- `data/raw/`의 9개 CSV를 같은 스키마로 다시 받는다(은행 16 × listNo 8 = 128회 + ECOS 3회).
- 키는 루트 `.env`(하드코딩 금지). `python collect.py`는 스냅샷 덮어쓰기, `python collect.py <dir>`는 비교 수집.
- 표본 은행 financeCd, FISIS 계정 합집합, 외화자산/부채 버킷 정의가 여기에 고정돼 있다.

### `build_panel.py` — 패널 구축 (스크립트)
- `raw/` 9개를 `bank_short × period`로 병합 + 분기 파생변수(증가율·비율 차분·시차·계절더미) 생성 → `data/panel.csv`.
- **모든 파생은 분기(1기) 단위**(장기 차분 없음). 0 잔액 기저의 inf는 NaN 처리.
- ⚠ 항등식 주의: `d_dens`에 `g_assets`, `d_bis`에 `g_capital` 동시 투입 금지(주석의 IDENTITY_GUARD 근거).
- `python build_panel.py` 또는 `import build_panel; build_panel.build()`.

### `analysis.py` — 채택 사양 추정·검증·그림 (함수 모듈)
- `fit_main()` → 통제 회귀 본추정 (추정표본·OLS·HC3·계수표). 덱 S15·S16.
- `fit_credit()` → 종속변수를 신용·운영 RWA(C2)로 교체한 검증. 덱 S13.
- `fig_coef_ci()` · `fig_fitted_actual()` → 그림(`outputs/`에 저장). 덱용 산점도는 `ppt/assets/_fitted_deck.py`.
- 진단·강건성은 `common.diagnostics` / `common.robustness`를 그대로 쓴다.

## 덱 수치와의 대응

`final.pdf`의 회귀 수치를 이 모듈로 재현하는 슬라이드별 절차·검증값은 루트 `README.md`의
「final.pdf의 실험을 그대로 복원하기」에 있다. 단독(S14)·상호작용(S18) 회귀는 전용 함수 대신
`common.fit_hc3`에 식을 넘겨 재현한다(루트 README의 스니펫 참조).
