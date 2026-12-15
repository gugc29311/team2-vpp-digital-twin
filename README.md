# Team 2 VPP Digital Twin

㈜링크솔루션 SLA 출력 공정(VPP)의 SimPy 디지털 트윈. 캡스톤디자인 Team 2.
현재 **v0.7.3** ([CHANGELOG.md](CHANGELOG.md)). 공정 값은 모두 가정값이다 (`config/parameters.py`, 인터뷰 확인 필요는 ⚠️).

## 실행

프로젝트 최상위 폴더에서 실행한다.

```bash
pip install -r requirements.txt

python main.py --mode random --reps 30           # Normal 30회 반복 + 95% 신뢰구간
python main.py --mode random --scenario Stress   # 시나리오: Normal / High Demand / Stress
python main.py --preset "Recommended"            # 프리셋: Rush Order / With Limits / Recommended / Cross Help
python main.py --quiet --trace O001              # 주문 1건 추적
python main.py --quiet --at "Day 2 10:00"        # 그 시각의 공장 상태

python -m streamlit run dashboard/app.py                         # 대시보드
python -m streamlit run dashboard/mes_app.py --theme.base light  # MES 콘솔

python -m pytest                                 # 로직 테스트
python -m pytest -m slow                         # 가정값 회귀 테스트
```

실험은 `python -m src.experiments.<이름>`: `calibrate` (λ · 용량 재보정), `batch_wait` (판 확정 대기), `staffing` (인원),
`urgent` (긴급 규칙), `night` (밤 · 주말), `queue_limits` (큐 상한), `recommended` (프리셋 비교).
메모리가 부족하면 `--jobs 2`. 결과는 `outputs/` (git 에 올리지 않음).

## 모델

```
주문 -> 작업 배정 -> 판 형성 -> 출력(밤·주말 무인) -> 탈거 -> 세척 -> UV 경화 -> 서포트 제거 -> 표면처리 -> 검사 -> 포장
```

| 항목 | 값 (가정) |
| --- | --- |
| 프린터 | LINK SL-600 2대, 판 600 × 600 mm, 예비 판 1 |
| 출력시간 | 셋업 + 층수 × 리코팅 + 스캔 면적 ÷ 스캔 속도 (판 평균 약 38h) |
| 부품 · 레진 | SLA 주문 유형 6종, 레진 4종 (같은 레진끼리 한 판, 바뀌면 통 교체 1h) |
| 판 확정 | 면적 70% 가 차거나 프린터가 비면 바로 |
| 수요 λ | Normal 8.12 / High Demand 9.63 / Stress 10.48 건/주 (프린터 부하율 80 / 92 / 97%) |
| 납기 | 일반 4–10, 긴급(10%) 2–5 영업일 |
| 작업자 | 작업배정 3 · 후공정 3 · 검사 1, 월–금 09–18 |
| 불량 · 고장 | 출력 실패 3%, 검사 불량 4% (재출력), 프린터 MTBF 250h · 4주 PM |

## 결과 (Normal 30회 × 100주)

납기 준수 75%, 긴급 43%, 리드타임 평균 36 근무h. 병목은 프린터(부하율 80%)이고 후공정 작업자는 24% 라 인원을 바꿔도 결과가 같다.

- **판 확정 대기**: 판을 더 채우려고 기다리면 손해. 8h 기다리면 납기 75 → 66% → 기다리지 않음.
- **밤 · 주말**: 프린터 1대가 주 약 23h 를 판을 올릴 사람이 없어 논다 (대부분 주말). 토요일 근무 시 납기 75 → 87%.
- **긴급**: 판이 확정될 때까지 가장 오래 기다린다. 긴급 판을 먼저 출력(URGENT_FIRST)하면 일반 손해 없이 긴급 43 → 52%.
- **한계**: 퇴근 직전에 시작한 셋업이 사람 없이 끝난다 (판의 약 14%).

## 프리셋

Normal 위에 얹는 설정 묶음 (`src/experiments/scenarios.py`). 기본값은 바꾸지 않는다.

| 프리셋 | 내용 |
| --- | --- |
| Rush Order | 긴급 비율 10% → 30% |
| With Limits | 예비 판 1 · WIP 20건 · 세척기 · UV기 선반 각 8부품 (비교용) |
| **Recommended** | URGENT_FIRST (운영 추천안) |
| Cross Help | 작업배정 · 검사원이 후공정 지원 (비교용) |

| 설정 (`recommended`) | 납기 전체 Normal / Stress | 긴급 Normal / Stress | 일반 Normal / Stress |
| --- | --- | --- | --- |
| 기본값 | 74.5% / 29.8% | 43.5% / 10.8% | 77.9% / 31.9% |
| With Limits | 74.5% / 26.5% | 43.3% / 10.0% | 78.0% / 28.3% |
| **Recommended** | **75.0% / 29.8%** | **52.4% / 17.8%** | 77.6% / 31.2% |
| + 긴급끼리 판 (바로 확정) | 71.6% / 23.3% | 70.3% / 51.3% | 71.8% / 20.1% |
| + 토요일 근무 | 86.4% / 56.2% | 67.3% / 37.8% | 88.5% / 58.2% |

긴급끼리 판은 일반 주문이 손해, With Limits 는 Stress 에서 긴급이 접수 줄(도착 순서)에 묶여 Recommended 에 넣지 않았다.
토요일 근무는 공장 운영 결정이라 비교용.

## 값 바꾸기

`parameters.py` 대신 `SimConfig.replace` 로 덮어쓴다. 시간 값은 `("tri", 2, 5, 12, "min")` 처럼 분포 + 단위.

```python
from src.model.config import SimConfig
from src.model.simulation import VPPSimulation
from src.analysis.kpi import kpis

cfg = SimConfig.from_parameters().replace(ORDER_SOURCE="random", SCENARIO="High Demand", VPP_PRINTER_COUNT=3)
print(kpis(VPPSimulation(cfg, keep_events=False).run()))
```

가정값을 바꾸면 `calibrate` 로 λ · 용량을 다시 맞추고 `tests/test_regression.py` 범위를 갱신한다.

## 폴더

```
config/             가정값
src/model/          시뮬레이션 · 설정 · 주문 생성
src/entities/       주문 · 부품 · 판      src/resources/  설비 · 작업자
src/scheduler/      프린터 순서 규칙      src/analysis/   KPI · 용량
src/experiments/    실험 · 프리셋         src/validation/ 교차 검증
dashboard/          대시보드 · MES 콘솔
tests/ · docs/      테스트 · 검증과 가정값 문서
```

주문 CSV: `order_id, product_id, arrival_time, quantity, material, due_date, priority` (선택 `area_mm2, height_mm, required_process`).
