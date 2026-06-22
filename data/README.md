# 원자료 스냅샷과 분석 패널

분석에 쓰는 모든 데이터. **`raw/`(git 추적 스냅샷 9개)** 에서 `src/build_panel.py`가
**`panel.csv`(파생물, .gitignore)** 를 만든다.

```
data/
  raw/            FISIS·ECOS 원자료 9개 — 수집 시점 고정 스냅샷 (git 추적)
```

- 키는 전부 `bank_short`(은행 영문약칭) × `period`(`YYYYQn`).
- 표본: 국내은행 16개(시중 5·외국계 2·정책 3·지방 6) × 2015Q1–2024Q4(40분기).
- 재수집은 `src/collect.py`(루트 `.env`에 `FISIS_API_KEY`·`ECOS_API_KEY` 필요). 자세한 절차·주의는
  루트 `README.md`의 「데이터 재수집」 참조.

## raw/ — 원자료 9개

각 파일의 수집 원천(FISIS listNo / ECOS 통계코드)과 주요 열. 상세 계정 매핑은 `src/collect.py`.

| 파일 | 내용 | 원천 |
|---|---|---|
| `fisis_core_panel.csv` | 패널 코어 — RWA·CET1·총자산·외화자산·대출구성(가계/기업/총)·연체·주담대 + 원/달러 환율 | SA014/SA003/SA006/SA045/SA040/SA047 + ECOS 731Y004 |
| `fisis_capital.csv` | 자본 지표 — BIS·기본자본비율·CET1·자기자본액·총RWA·신용RWA(C2) | SA014 |
| `fisis_bank.csv` | 신용RWA·자기자본·외화자산/부채·통화파생 명목 | SA014/SA006/SA003/SA005 |
| `ecos_macro.csv` | 거시(은행 공통) — 국고채 3년·회사채 AA−3년·신용스프레드·환율 (일별→분기평균) | ECOS 817Y002·731Y004 |
| `fisis_plus.csv` | 총여신·고정이하여신(NPL)·유가증권 | SA015/SA003 |
| `fisis_fx_buckets.csv` | 외화 버킷 — 예치금/대출/증권/기타 + 신용RWA | SA006/SA014 |
| `fisis_rwa_market.csv` | 시장위험 RWA = 총RWA(C1) − 신용RWA(C2), 둘 다 있는 분기만 | SA014 |
| `fisis_delinq.csv` | 부문별(대기업/중기/개인사업자/가계) 연체율·잔액·연체액 + 외화부채·총자산 | SA040/SA006/SA003 |
| `fisis_extra.csv` | 확장(비기계 결정요인 후보) — 수익성(ROA·ROE·NIM)·유동성(LCR)·충당금 커버리지·예금구조(원화/요구불) | SA017/SA018/SA042/SA028 |