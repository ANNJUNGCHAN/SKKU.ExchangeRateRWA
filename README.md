# 환율 변동이 은행 위험가중자산(RWA)에 미치는 영향

<p>
  <img alt="Python" src="https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white">
  <img alt="pandas" src="https://img.shields.io/badge/pandas-statsmodels-150458?logo=pandas&logoColor=white">
  <img alt="data" src="https://img.shields.io/badge/data-FISIS%20%C2%B7%20ECOS-264130">
  <img alt="panel" src="https://img.shields.io/badge/panel-16%20banks%20%C3%97%2040Q-5a7a63">
</p>

> 환율이 움직일 때 은행의 위험가중자산(RWA)은 따라 움직이는가 — 움직인다면 **무엇이 바뀌어서인가?**
> 국내은행 16곳의 분기 패널(2015–2024)을 따라가며, 환율의 효과를 *재평가에 따른 회계적 전이*와
> *대출 구성의 변화*로 갈라 읽고, 그 신호가 사양을 바꿔도 살아남는지 확인한다.

분석의 결론은 한 장의 발표 덱([`ppt/final.pdf`](ppt/final.pdf))에 모여 있고, 저장소는 그 덱의
**데이터·분석 로직·실험**을 폴더별로 정리해 담았다. 각 실험은 슬라이드 순서대로 번호 매긴
[`note/`](note/)의 노트북에 하나씩 대응한다.

---

## 핵심 결과

세 가지 회귀로 "환율 → RWA"를 단계적으로 분해한다.

| 연구 질문 | 검정 | 환율 계수 | 표본 | 요지 |
|---|---|:--:|:--:|---|
| ① 환율은 RWA를 얼마나 키우는가 | 단독 회귀 | **+0.307** | N=622, R²=0.139 | 환율 1%↑ 분기에 RWA 증가율 +0.31%p (총효과) |
| ② 통제 후에도 남는 순수 효과는 | 통제 회귀 | **+0.183** | N=622, R²=0.351 | 규모·자본·구성과 독립인 환율 고유 효과 |
| ③ 외화비중이 높을수록 더 큰가 | 상호작용 회귀 | **+0.950** | β₃, p<0.001 | 외화비중 10%p↑ → 환율 민감도 +0.095%p |

> 통제 후 +0.183은 외화자산 재평가만으로 가능한 산술적 환산 상한(**β\*≈0.142**)과 통계적으로
> 구분되지 않는다 → *"재평가 채널이 회계가 예측하는 크기로 작동한다"*는 해석. 자세한 분해는
> [`note/10_환율효과_분해.ipynb`](note/10_환율효과_분해.ipynb).

---

## 저장소 구조

```
Macro_Project/
├── data/        원자료 스냅샷(raw/ 9개)과 분석 패널(panel.csv)
├── src/         수집·패널 구성·회귀·분해 로직 (순수 모듈 6개)
├── note/        실험별 노트북 10종 (ppt 슬라이드 순)
├── ppt/         발표 덱 — final.pptx(정본) · final.pdf(배포본)
├── requirements.txt
└── .env.example  FISIS·ECOS API 키 양식
```

설계 원칙: **로직은 `src/`의 모듈에, 실행·표시는 `note/`의 노트북에.** 노트북은 모듈을 호출하고
결과를 그려 보일 뿐이라, 어떤 수치가 어느 코드에서 나오는지 한눈에 추적된다.

---

### 📁 `data/` — 데이터

`raw/`의 원자료 스냅샷 9개를 `src/build_panel.py`가 병합·가공해 분석 패널 `panel.csv`를 만든다.
키는 전부 `bank_short`(은행 영문약칭) × `period`(`YYYYQn`). 표본은 16개 은행(시중 5·외국계 2·정책
3·지방 6) × 40분기. 상세 계정 매핑은 [`data/README.md`](data/README.md).

| 파일 | 내용 | 원천 |
|---|---|---|
| `raw/fisis_core_panel.csv` | RWA·CET1·총자산·외화자산·대출구성·연체·주담대 + 환율 | FISIS SA014/SA003/SA006/SA045/SA040/SA047 · ECOS 731Y004 |
| `raw/fisis_capital.csv` | BIS·기본자본·CET1·자기자본액·총/신용RWA(C2) | FISIS SA014 |
| `raw/fisis_bank.csv` | 외화자산/부채·통화파생 명목 | FISIS SA006/SA003/SA005 |
| `raw/ecos_macro.csv` | 국고3년·회사채 AA−3년·신용스프레드·환율 | ECOS 817Y002·731Y004 |
| `raw/fisis_plus.csv` | 총여신·고정이하여신·유가증권 | FISIS SA015/SA003 |
| `raw/fisis_fx_buckets.csv` | 외화 예치/대출/증권/기타 버킷 | FISIS SA006/SA014 |
| `raw/fisis_rwa_market.csv` | 시장위험 RWA = 총RWA − 신용RWA | FISIS SA014 |
| `raw/fisis_delinq.csv` | 부문별(대기업/중기/개인사업자/가계) 연체율 | FISIS SA040/SA006/SA003 |
| `raw/fisis_extra.csv` | 수익성·유동성·충당금·예금구조 (확장 후보) | FISIS SA017/SA018/SA042/SA028 |
| `panel.csv` | 위를 병합·파생한 회귀 입력 (16은행 × 40분기 + 파생변수) | `build_panel.py` 산출 |

---

### 📁 `src/` — 분석 로직

cwd에 의존하지 않는 순수 파이썬 모듈. 진입점은 `note/` 노트북이다.

| 모듈 | 역할 | 대응 노트북 |
|---|---|---|
| `common.py` | 경로 앵커·패널 로딩·OLS+HC3 적합·진단(VIF/White/DW)·강건성 점검 공통 헬퍼 | (전 노트북 공용) |
| `collect.py` | FISIS·ECOS OpenAPI 원자료 수집기 → `data/raw/` | 01 |
| `build_panel.py` | `raw/` 9개 병합 + 분기 파생변수(증가율·차분·시차·계절더미) → `panel.csv` | 02 |
| `analysis.py` | 채택 사양 본추정·진단·계수 CI·적합 vs 실제 그림 | 07 |
| `spec_search.py` | 후보 54종 부분집합 전수탐색 → adj R² 순위표 (항등식 가드 포함) | 06 |
| `fx_decomp.py` | 환율 계수의 3단 분해(원시 / 기계 환산 / 통제) + 사다리 그림 | 10 |

채택 사양: `g_rwa ~ x1 + g_credit + g_assets + g_capital + d_hh_share` (HC3 강건 표준오차).

---

### 📁 `note/` — 실험별 노트북

발표 덱의 각 실험을 **슬라이드 순서대로** 담은 한국어 주피터 노트북. 분석 하나당 노트북 하나로,
그 슬라이드의 그림·표·수치가 어디서 나오는지 보여준다.

| 노트북 | 내용 | 백엔드 | 슬라이드 |
|---|---|---|:--:|
| `01_데이터_수집.ipynb` | FISIS·ECOS 원자료 수집·스냅샷 점검 | `collect` | 6 |
| `02_패널_구축.ipynb` | 병합·파생변수 생성, 변수 정의 | `build_panel` | 6·10 |
| `03_외화비중_분석.ipynb` | 은행·유형별 외화자산 비중 분포 (EDA) | 패널 | 7 |
| `04_RWA증가율_분석.ipynb` | RWA 분기 증가율 분포·기초통계 (EDA) | 패널 | 8 |
| `05_환율과_RWA_비교.ipynb` | 환율-RWA 동행·3분위 비교 (EDA) | 패널 | 9 |
| `06_사양탐색.ipynb` | 후보 전수탐색으로 통제식 도출 | `spec_search` | 12·13 |
| `07_단독·통제_회귀.ipynb` | 단독·통제 회귀 + 진단 + 그림 | `analysis` | 14·15 |
| `08_강건성_점검.ipynb` | winsorize·은행FE·정책은행 제외·leave-one-out | `common` | 17 |
| `09_상호작용_회귀.ipynb` | 외화비중 조절효과(상호작용 +0.950) | 패널 | 18 |
| `10_환율효과_분해.ipynb` | 원시/기계 환산/통제 3단 분해 | `fx_decomp` | 16 |

---

### 📁 `ppt/` — 발표 덱

연구의 질문·방법·결과를 정리한 최종 산출물.

| 파일 | 설명 |
|---|---|
| `final.pptx` | 정본 (21장) |
| `final.pdf` | 배포본 |

덱의 모든 회귀 수치·그림은 위 `note/` 노트북에 정리돼 있다.

---

## 기술 스택

| 구분 | 사용 기술 |
|---|---|
| 언어·환경 | Python 3.12 (venv) |
| 데이터 분석 | pandas · statsmodels (OLS · HC3 강건 표준오차) |
| 시각화 | matplotlib |
| 데이터 출처 | 금융감독원 FISIS · 한국은행 ECOS OpenAPI |

## 데이터 출처·고지

- **FISIS** (금융감독원 금융통계정보시스템) · **ECOS** (한국은행 경제통계시스템)의 공개 API.
- 수집 시점의 원자료 스냅샷을 함께 담았다.
- API 키(`.env`)는 저장소에 포함되지 않는다.
