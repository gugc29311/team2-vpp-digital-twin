# Team 2 VPP Digital Twin

㈜링크솔루션 SLA 출력 공정(VPP)의 SimPy 디지털 트윈. 캡스톤디자인 Team 2.
현재 **v1.0.0** ([CHANGELOG.md](CHANGELOG.md)). 공정 값은 모두 가정값이다 (`config/parameters.py`, 인터뷰 확인 필요는 ⚠️).

## 개요

| 항목 | 내용 |
| --- | --- |
| 대상 | 레진 출력 셀 1개 (LINK SL-600 2대, 세척기 1대, UV 경화기 1대) |
| 범위 | 주문 접수 – 판 형성 – 출력 – 세척 · UV 경화 – 후가공 – 검사 – 포장 |
| 도구 | SimPy 이산사건 시뮬레이션, Streamlit MES 콘솔 (three.js 3D) |
| 주요 결과 | 병목은 프린터 (부하율 80%). 판 확정 대기 없음(T = 0)과 긴급 우선(URGENT_FIRST)이 유효, 후공정 인원 변경은 효과 없음 |

## 실행

프로젝트 최상위 폴더에서 실행한다.

```bash
pip install -r requirements.txt

python -m streamlit run dashboard/mes_app.py     # MES 콘솔 (테마는 .streamlit/config.toml)
python -m streamlit run dashboard/app.py         # 예전 대시보드

python main.py --mode random --reps 30           # Normal 30회 반복 + 95% 신뢰구간
python main.py --mode random --scenario Stress   # 시나리오: Normal / High Demand / Stress
python main.py --preset "Recommended"            # 프리셋: Rush Order / With Limits / Recommended / Cross Help
python main.py --quiet --trace O001              # 주문 1건 추적
python main.py --quiet --at "Day 2 10:00"        # 그 시각의 공장 상태

python -m pytest                                 # 로직 테스트
python -m pytest -m slow                         # 가정값 회귀 테스트
```

### 실험 스크립트

`python -m src.experiments.<이름>`. 결과는 `outputs/` (git 에 올리지 않음). 메모리가 부족하면 `--jobs 2`.

| 이름 | 내용 |
| --- | --- |
| `calibrate` | λ · 용량 재보정 |
| `batch_wait` | 판 확정 대기 시간 T 비교 |
| `staffing` | 인원 구성 비교 |
| `urgent` | 긴급 주문 규칙 비교 |
| `night` | 밤 · 주말 운영 비교 |
| `queue_limits` | 큐 상한 (With Limits) |
| `recommended` | 프리셋 비교 |
| `transport` | AMR · 복도 혼잡 · 주문당 부품 수 |
| `sensitivity` | 추정값 ±30% · 충전률 |
| `stability` | 워밍업 길이 (300주) |
| `validity` | 공개 자료 대조 |
| `report_figures` | MES 콘솔 KPIs 화면의 보고서 숫자 → `dashboard/assets/report_figures.json` (가정값을 바꾸면 다시 실행) |

## 모델

```
주문 -> 작업 배정 -> 판 형성 -> 출력(밤·주말 무인) -> 탈거 -> 세척 -> 건조 30분 -> UV 경화 -> 서포트 제거 -> 표면처리 -> 검사 -> 포장
```

| 항목 | 값 (가정) |
| --- | --- |
| 프린터 | LINK SL-600 2대, 판 600 × 600 mm, 예비 판 1 |
| 출력시간 | 셋업 + 층수 × 리코팅 + 스캔 면적 ÷ 스캔 속도 (판 평균 약 40h). 셋업은 근무 구간 안에 끝날 때만 시작 |
| 부품 · 레진 | SLA 주문 유형 6종, 레진 4종 (같은 레진끼리 한 판, 바뀌면 통 교체 1h) |
| 판 확정 | 면적 70% 가 차거나, 다음 부품이 판에 안 들어가거나(OVERFLOW), 프린터가 비면 바로 |
| 수요 λ | Normal 8.25 / High Demand 9.81 / Stress 10.88 건/주 (프린터 부하율 80 / 92 / 97%) |
| 납기 | 일반 4–10, 긴급(10%) 2–5 영업일 |
| 작업자 | 작업배정 3 · 후공정 3 · 검사 1 · 정비 1, 월–금 09–18 |
| 불량 · 고장 | 출력 실패 3%, 검사 불량 4% (재출력), 프린터 MTBF 250h · 4주 PM (수리 · PM 은 정비 인력) |
| 운반 | AMR 2대 · 1.0 m/s. 배터리 충전 · 복도 혼잡 · 주문당 부품 여러 개는 옵션 (기본 꺼짐) |

## 결과

### 기본 (Normal 30회 × 100주)

| 지표 | 값 |
| --- | --- |
| 납기 준수 | 67% (긴급 36%) |
| 리드타임 평균 | 42 근무h |
| 프린터 부하율 | 80% (병목) |
| 후공정 작업자 가동률 | 25% (인원 변경 시 결과 변화 없음) |

### 운영 방식별

| 주제 | 결과 |
| --- | --- |
| 판 확정 대기 | 8h 대기 시 납기 67 → 60%. 기본값은 대기 없음(T = 0) |
| 밤 · 주말 | 판 교체 인력이 없어 프린터 1대당 주 약 28h 유휴 (주로 주말). 토요일 근무 시 납기 67 → 82% |
| 긴급 먼저 (URGENT_FIRST) | 긴급 36 → 45%, 전체 납기는 그대로 (+0.2%p, 추정값에 따라 −4 ~ +5%p) |
| 운반 · 복도 | AMR 1대 · 저속 · 배터리 충전 · 복도 혼잡(칸당 1명)을 따로 또는 한꺼번에 넣어도 납기 ±1%p 안, AMR 호출 대기 평균 3분 이하 |
| 주문당 부품 1–4개 | 총 부품 수가 같아도 납기 67 → 47%. 주문은 모든 부품이 끝나야 완료되나 납기 여유는 수량과 무관하게 가정함 |

주문당 부품 1–4개일 때 추가 부품 1개당 납기 여유를 늘리면 (`DUE_DATE_SLACK_PER_EXTRA_PART_H`, 30회 × 100주, CI ±3.4–6.8%p):

| 추가 부품당 여유 | Normal | High Demand |
| --- | --- | --- |
| 없음 | 46.7% | 27.1% |
| +8 근무h | 57.1% | 34.0% |
| +16 근무h | 65.2% | 40.6% |
| +32 근무h | 75.7% | 51.1% |

부품 수가 많은 주문의 납기 산정 방식은 인터뷰 확인 항목이다.

### 민감도 · 타당성 검토 (`sensitivity`, `validity`)

- 근거가 약한 값 10개를 하나씩 또는 한꺼번에(30조합) ±30% 바꿔도 병목 · T = 0 · 인원 결론이 유지되고, 긴급 먼저는 긴급을 늘 올린다.
- 후공정 작업시간 2배면 납기 −12%p, 3배면 후공정도 병목.
- 링크 카탈로그 출력 속도면 같은 바쁨에서 주문 2.2배 · 후공정 54%. T = 0 은 그대로 낫지만 긴급 먼저는 전체 납기를 약 4%p 잃는다.
- 건조 시간(0 · 2h), 레진 보충 · 눕혀 출력 추가, 정비 인력 0 · 2명에서도 결론 같음.
- 출력 속도 121 g/h 는 공개 범위(600 mm급 75–180 g/h) 안.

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
| 기본값 | 67.2% / 16.0% | 36.1% / 4.5% | 70.7% / 17.3% |
| With Limits | 66.9% / 10.9% | 35.2% / 3.1% | 70.4% / 11.7% |
| **Recommended** | **67.4% / 16.0%** | **45.3% / 8.4%** | 69.9% / 16.9% |
| + 긴급끼리 판 (바로 확정) | 64.8% / 12.0% | 64.1% / 46.6% | 64.9% / 8.2% |
| + 토요일 근무 | 82.2% / 41.7% | 61.7% / 25.1% | 84.4% / 43.5% |
| + 퇴근 직전 셋업은 잔업 | 71.6% / 21.5% | 50.2% / 11.4% | 74.0% / 22.6% |

- 긴급끼리 판은 일반 주문이 손해라서 Recommended 에 넣지 않았다.
- With Limits 는 Stress 에서 긴급이 접수 줄(도착 순서)에 묶여 Recommended 에 넣지 않았다.
- 토요일 근무 · 잔업은 공장 운영 결정이라 비교용 (기본은 퇴근 직전이면 다음 날 아침에 셋업).

## MES 콘솔

`dashboard/mes_app.py`. 맨 위에 실행 조건 · 종료 시각, 오른쪽에 `Presentation`(발표 모드: 숫자 크게, 도움말 · 옵션 숨김).

| 메뉴 | 내용 |
| --- | --- |
| Status | 위 큰 타일 4개(실행 전체), 가운데 3D 공장 / 2D 평면도, 왼쪽 성과(재생 시각까지) · 공정 흐름, 오른쪽 조치 필요 알람 · 납기 임박 · 이벤트, 아래 설비 상태 줄 · 재생 · 타임라인 |
| Orders · Schedule · Equipment · Plates | 3D 위 창으로도 열린다. 주문 장부 + 공정 진행 · 부품 3D / 설비 · 사람 간트 / 설비 · 작업자 카드 / 판 목록 + 판 3D · 층 단면 |
| KPIs | KPI 전체, 이 실행 vs 보고서 숫자(30회 × 100주 평균 ± 95% CI), 단계별 시간 · 자원 부하율 · 납기 그래프, 결과 내보내기 |
| Compare | What-if(같은 기간 · 시드로 다른 시나리오 실행), 두 실행 비교(KPI 차이 · 좋아짐 / 나빠짐), 같은 시드 5–30회 반복(95% CI 로 'clear' / 'within noise'), 보고서 숫자 비교 |
| Run | 시나리오 · 프리셋 · 기간 · 시드 · 규칙과 모든 설정값. `⚡ Charging demo` = AMR 충전이 보이는 실행 |

- 화면 = 모델: 보고서와 같은 워밍업 5주 뒤 1–4주를 보여 준다 (날짜는 처음부터 세어 Day 36 부터).
  모든 화면의 납기 · 리드타임(근무시간) · 부하율은 `src/analysis/kpi.py` 와 같은 정의. 몇 주짜리 1회 실행은 표본 하나라 결론은 보고서 숫자로.
- 내보내기: KPIs 화면 아래 Excel(.xlsx) · CSV(.zip) 11시트 (실행 조건 · 설정값, KPI, 보고서 비교, 주문 · 판 · 자원 · 단계 · 일별 ·
  설비 상태 · 이벤트 로그 · 실행 기록). Compare 비교 표도 같은 방식. Excel 은 `openpyxl` 필요.
- 색: 정상은 회색, 이상만 색 (고장 빨강 · 작업자 필요 주황 · 점검 파랑 · AMR 충전 파랑 깜빡임). 청록은 선택 · 버튼만.

### 3D

| 조작 | 공장 3D | 판 · 부품 3D |
| --- | --- | --- |
| 드래그 | 이동 | 회전 |
| 오른쪽 드래그 | 회전 · 기울기 | 이동 |
| 휠 | 커서 쪽 확대 | 확대 |
| 두 번 클릭 | 설비 앞으로 | 전체 보기 |
| 버튼 | 방 이동 · Tour · Labels / Walls / Flow | – |

- 시뮬레이션 범위: 지붕 이름판이 있는 P1 · P2 · WASH1 · UV1 과 작업자 · AMR 만 모델 값으로 움직인다.
  나머지 장비는 실물 모형에 표시등을 끈 상태 (툴팁 'Not in model').
- 모형 근거: SL-600 = 공식 외형 치수 + 공개 사진 비율 (`dashboard/assets/photos`). SL-1600 · 2300 = 사진 비율 + 추정 치수.
  세척기 · UV · 그 밖의 장비 = 종류별 일반 형태 + `layout.json` 크기.
- 부품 모양: 부품 종류 6종을 주문 크기에 맞춘 설명용 근사 (CAD 파일 없음). 크기 · 판 위 배치 · 층 수는 모델 값.
  프린터 창 안에서 판이 레진 속으로 쌓이고, 세척기 · UV 창 안에 처리 중인 부품이 보인다.
- 글꼴 Inter(OFL)와 three.js(MIT)는 `dashboard/assets` 에 넣어 인터넷 없이 동작.

## 한계

- 모든 공정 값은 인터뷰 전 가정값이다 (⚠️ 표시).
- 시뮬레이션은 레진 출력 셀 1개만. 공장의 다른 장비는 배치 표시용이다.
- Stress 는 정상상태까지 약 160주가 걸려 100주 결과가 실제보다 덜 붐빈다. 비교용으로만 쓴다 (`stability`, 300주).
- 충전률(층마다 굳히는 비율) 0.32 는 공개 g/h 에 맞춘 값이다. 0.2 까지는 결론이 같고, 약 0.1 아래면 후공정이 프린터만큼 바빠져
  인원 결론이 바뀐다 (`sensitivity --factors fill`).
- AMR 은 복도를 1차원으로만 움직인다 (복도 안 경로 · 회피 없음, 3D 는 문 사이 직선).
- 실제 설비 · MES 데이터와 연동하지 않는 오프라인 시뮬레이션이다.

## 값 바꾸기

`parameters.py` 대신 `SimConfig.replace` 로 덮어쓴다. 시간 값은 `("tri", 2, 5, 12, "min")` 처럼 분포 + 단위.

```python
from src.model.config import SimConfig
from src.model.simulation import VPPSimulation
from src.analysis.kpi import kpis

cfg = SimConfig.from_parameters().replace(ORDER_SOURCE="random", SCENARIO="High Demand", VPP_PRINTER_COUNT=3)
print(kpis(VPPSimulation(cfg, keep_events=False).run()))
```

- 프린터 대수만 바꾸면 부하율 ρ 의 분모는 대수에 비례해 자동으로 맞춘다.
- 그 밖의 가정값을 바꾸면 `calibrate` 로 λ · 용량을 다시 맞추고, `tests/test_regression.py` 범위와 `report_figures` 를 갱신한다.

## 폴더

```
config/             가정값
src/model/          시뮬레이션 · 설정 · 주문 생성
src/entities/       주문 · 부품 · 판
src/resources/      설비 · 작업자
src/scheduler/      프린터 순서 규칙
src/analysis/       KPI · 용량
src/experiments/    실험 · 프리셋
src/validation/     교차 검증
dashboard/          MES 콘솔 · 예전 대시보드 (3D: replay3d_gl.py = three.js, replay3d.py = Classic)
tests/ · docs/      테스트 · 검증과 가정값 문서
```

주문 CSV: `order_id, product_id, arrival_time, quantity, material, due_date, priority` (선택 `area_mm2, height_mm, required_process`).
