# Team 2 VPP Digital Twin

㈜링크솔루션 SLA(VPP, Vat Photopolymerization) 출력 공정을 SimPy 로 흉내 낸 디지털 트윈. 주문 접수부터 출력 · 후처리 · 검사 · 포장까지
흐름을 시뮬레이션하고, 결과를 Streamlit 대시보드로 보여 준다. 캡스톤디자인 Team 2.

현재 버전 **v0.7.2** ([CHANGELOG.md](CHANGELOG.md)). 공정 값은 모두 **가정값**(기업 인터뷰 확인 전, `config/parameters.py` 에 ⚠️ 표시).

## 설치 · 실행

프로젝트 최상위 폴더에서 `python -m ...` 형태로 실행 (`python src/...py` 로 실행하면 import 오류).

```bash
pip install -r requirements.txt

python main.py                                   # 샘플 주문 10건으로 공정 통과 확인
python main.py --mode random                     # Normal 시나리오 1회 (5주 워밍업 + 100주)
python main.py --mode random --reps 30           # 30회 독립 반복 + 95% 신뢰구간
python main.py --mode random --scenario Stress   # 시나리오: Normal / High Demand / Stress
python main.py --preset "Rush Order"             # 프리셋: Rush Order / With Limits / Cross Help
python main.py --quiet --trace O001              # 주문 1건 이벤트 추적
python main.py --quiet --at "Day 2 10:00"        # 그 시각의 공장 상태

python -m streamlit run dashboard/app.py                         # 대시보드 (localhost:8501)
python -m streamlit run dashboard/mes_app.py --theme.base light  # MES 콘솔 (run_mes_dashboard.bat, localhost:8600)

python -m pytest                                 # 로직 테스트
python -m pytest -m slow                         # 가정값 회귀 테스트
```

실험 스크립트: `src.experiments.calibrate` (λ · 프린터 용량 재보정), `src.experiments.staffing` (인원 구성 비교),
`src.experiments.urgent` (긴급 주문 규칙 비교), `src.experiments.night` (밤 · 주말 프린터 손실),
`src.experiments.queue_limits` (큐 상한 민감도), `src.analysis.capacity` (프린터 유효 처리용량). 반복 실행이 메모리 부족으로 멈추면 `--jobs 2`.

결과 파일은 `outputs/` (주문 · 배치 · 일별 요약 CSV, `--keep-events` 면 이벤트 로그). `outputs/` 는 git 에 올리지 않는다.

## 모델 요약

```
주문 도착 -> 작업 배정 -> 판(배치) 형성 -> 프린터 대기 -> 출력(밤·주말 무인) -> 탈거 -> 세척 -> UV 경화
-> 서포트 제거 -> 표면처리 -> 검사 -> 포장        (불량은 재출력, 방 사이 이동은 AMR)
```

| 항목 | 값 (가정) |
| --- | --- |
| 프린터 | LINK SL-600 2대, 판 600 × 600 mm, 예비 판 1개 |
| 출력시간 | 셋업 + 층수 × 리코팅 + 스캔 면적 ÷ (해칭 × 스캔 속도) → 판 1장 평균 약 46h |
| 부품 | 링크솔루션 SLA 주문 유형 6종 (`PART_CATALOG`), 레진 4종 — 같은 레진끼리 한 판, 레진이 바뀌면 통 교체 1h |
| 판 확정 | 면적 70% 또는 8 근무h. 8h 가 지나도 빈 프린터가 없으면 계속 채움 |
| 수요 λ | Normal 8.24 / High Demand 9.72 / Stress 10.42 건/주 = 병목(프린터) 부하율 80 / 92 / 97% |
| 납기 여유 | 일반 4–10 영업일, 긴급(10%) 2–5 영업일 (월–금 09–18 기준, 공장 근무시간과 무관) |
| 작업자 | 작업배정 3 · 후공정 3 · 검사 1 (배치 방식 dedicated / cross / pooled) |
| 불량 · 고장 | 출력 실패 3%, 검사 불량 4% → 재출력, 프린터 MTBF 250h · 4주 PM |

Normal 결과 (30회 평균): 프린터 부하율 79%, 후공정 작업자 25%, 리드타임 평균 44 근무h(달력 약 7.8일),
납기 준수 65%, 긴급 27%. 병목은 프린터라 인원 구성을 바꿔도 결과가 거의 같다 (`src.experiments.staffing`).

### 긴급 주문 규칙 비교 (`src.experiments.urgent`, 30회 × 100주)

| 조합 (프린터 규칙 · 긴급 판) | 납기 전체 Normal / Stress | 긴급 Normal / Stress | 일반 Normal / Stress |
| --- | --- | --- | --- |
| FCFS · 섞음 (기본값) | 65.2% / 28.2% | 26.8% / 8.6% | 69.5% / 30.4% |
| URGENT_FIRST · 섞음 | 64.5% / 30.9% | 30.9% / 13.0% | 68.2% / 32.9% |
| FCFS · 긴급끼리 (4 근무h) | 64.2% / 22.2% | 53.8% / 21.8% | 65.3% / 22.2% |
| **URGENT_FIRST · 긴급끼리** | 64.3% / 22.4% | **56.9% / 40.7%** | 65.1% / 20.3% |

- 긴급 주문이 가장 오래 기다리는 곳은 **판이 찰 때까지** (섞을 때 평균 55h, 긴급끼리면 16h). 프린터 순서만 바꾸면 효과가 작음.
- 긴급끼리 모으면 긴급 납기는 2배 이상 좋아지지만, 작은 판이 늘어 일반 주문이 손해 (Normal −4%p, Stress −10%p).
- 출력은 중간에 끊을 수 없어(판 1장 약 28–56h) 긴급도 지금 도는 출력이 끝나기를 기다림 → 긴급 납기 57% 가 상한에 가까움.

### 밤 · 주말 프린터 손실 (`src.experiments.night`, 30회 × 100주)

프린터 1대가 주 24–26h 를 **판은 준비됐는데 올릴 사람이 없어서** 놂 (대부분 주말에 끝난 출력이 월요일 아침까지 대기).
근무시간 중 막힘(Blocked)은 주 0.04h 라 아침에 판을 먼저 꺼내는 정책은 효과가 없음.

| 근무시간 (비교용, 납기는 영업일 그대로) | 밤·주말 대기 h/주 | 납기 Normal / Stress | 긴급 Normal / Stress |
| --- | --- | --- | --- |
| 월–금 09–18 (기본값, 주 40h) | 24.3 | 65.2% / 28.2% | 26.8% / 8.6% |
| 토요일도 근무 (주 48h) | 12.8 | **78.2% / 52.7%** | 40.7% / 21.2% |
| 평일 09–21 (주 55h) | 21.7 | 74.8% / 42.1% | 37.4% / 15.3% |

- 토요일 근무가 사람 시간은 덜 늘리고(+8h) 효과는 더 큼 → 손실의 중심은 주말.
- 평일 연장은 밤 대기는 거의 그대로지만, 퇴근 전 · 출근 후 시간이 늘어 판 교체 · 후공정이 빨라짐.
  (리드타임을 '공장 근무시간'으로 세면 하루가 길수록 숫자가 커지므로 근무시간이 다른 경우끼리는 납기로 비교)

## 대시보드

- `dashboard/app.py`: Customer(요약 · 3D Replay) / Developer(설비 · 작업자 상세, 검증, 급변 지점과 그날 로그) 화면.
  사이드바에서 시나리오 · 기간 · 시드 · 프린터 순서 규칙 · 큐 상한 · 작업자 명단을 바꿔 실행.
- `dashboard/mes_app.py`: 같은 결과를 공장 관제 화면으로 — Status · Orders · Schedule · Equipment · KPIs · Run · Plates.
- 화면 글자는 모두 영어 (src 의 한글은 `dashboard/i18n.py` 에서 번역).

## 폴더 구조

```
config/parameters.py   가정값 (공장 · 공정 설정)
main.py                실행 진입점
src/model/             시뮬레이션 (simulation.py), 설정 검사 (config.py), 주문 생성 (order_source.py)
src/entities/          주문 · 부품 · 배치
src/resources/         설비 · 작업자 자원
src/scheduler/         프린터 대기열 규칙 (FCFS / SPT / EDD / URGENT_FIRST)
src/analysis/          이벤트 로그 · KPI · 프린터 용량
src/experiments/       반복 실행 · 프리셋 · 재보정 · 인원 비교 · 큐 상한 실험
src/validation/        불변식 · 설정값 ↔ 관측값 교차 검증 · 위치 연속성
dashboard/             Streamlit 대시보드 · MES 콘솔 · 3D Replay
tests/                 로직 테스트 (고정 설정) + 회귀 테스트 (-m slow)
docs/                  검증 문서 · 가정값 변경 기록
```

## 값을 바꿔 실험하기

`parameters.py` 를 고치지 말고 `SimConfig.replace` 로 덮어쓴다. 시간 값은 `("tri", 2, 5, 12, "min")` 처럼 분포 + 단위, 내부 단위는 hour.

```python
from src.model.config import SimConfig
from src.model.simulation import VPPSimulation
from src.analysis.kpi import kpis

cfg = SimConfig.from_parameters().replace(ORDER_SOURCE="random", SCENARIO="High Demand", VPP_PRINTER_COUNT=3)
print(kpis(VPPSimulation(cfg, keep_events=False).run()))
```

가정값을 바꾸면 (1) `python -m src.experiments.calibrate` 로 프린터 용량 · λ 재보정, (2) `tests/test_regression.py` 범위 갱신.

## 주문 CSV 형식

필수 `order_id, product_id, arrival_time, quantity, material, due_date, priority`, 선택 `area_mm2, height_mm, required_process`.
`arrival_time` · `due_date` 는 시뮬레이션 시각(hour), `priority` 는 `NORMAL` / `URGENT`.

## 문서

- [docs/VPP_검증_문서.md](docs/VPP_검증_문서.md): 손계산 비교 · 교차 검증 · 경계 조건 · 순간이동 검사
- [docs/verify_claims.md](docs/verify_claims.md): 분석 해석 검증 실험 (`python -m tools.verify_claims`)
- [docs/VPP_가정값_변경_2026-12-14.md](docs/VPP_가정값_변경_2026-12-14.md): 실제 SLA 부품 크기로 바꾼 근거
