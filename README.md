# Team 2 VPP Digital Twin

VPP(Vat Photopolymerization) 공정 SimPy 시뮬레이션. ㈜링크솔루션 연계 캡스톤디자인.
현재 버전 **v0.6.0** (변경 내역: [CHANGELOG.md](CHANGELOG.md)). 모든 공정 값은 **가정값**(기업 인터뷰 확인 전).

## 실행 (반드시 프로젝트 최상위 폴더에서)

```bash
pip install -r requirements.txt
python main.py                                  # data/sample_orders.csv 10건으로 공정 통과 확인 (추적 출력)
python main.py --mode random                    # Normal 시나리오 1회 (5주 워밍업 + 100주, PC 에 따라 1~2분)
python main.py --mode random --scenario "High Demand"
python main.py --mode random --reps 30          # 30회 독립 반복 + 95% CI (병렬, 대략 단일 실행 × 30 ÷ 코어 수)
python main.py --mode random --weeks 2 --keep-events   # 2주만 실행 + 이벤트 로그 저장
python main.py --preset "Rush Order" --reps 30  # 실험 프리셋: Normal λ + 긴급 비율 30% (가정값)
python main.py --preset "With Limits"           # 실험 프리셋: Normal + 큐·버퍼 상한 추천값 (가정값)
python main.py --preset "Cross Help"            # 실험 프리셋: Normal + 작업배정·검사원이 후공정 지원 (cross, 가정값)
python -m src.experiments.staffing              # 인원 구성 6종 비교 (30회 x 100주, 결과 outputs/staffing.csv)
python main.py --quiet --at "Day 2 10:00"       # 시각 조회: 그 시각의 주문 위치·설비 상태·작업자·대기열 (csv 또는 --keep-events)
python main.py --quiet --trace O001             # 주문 1건 전체 이벤트 추적 (명세서 14절 Level 2)
python -m src.analysis.capacity                 # 프린터 유효 처리용량 재측정 (설비·캘린더·고장 설정 변경 시)
python -m src.experiments.queue_limits          # 큐·버퍼 상한 민감도 분석 -> outputs/queue_limits.csv
python -m streamlit run dashboard/app.py        # 대시보드 (http://localhost:8501)
python -m streamlit run dashboard/mes_app.py --theme.base light  # MES 콘솔 (bat 실행 시 http://localhost:8600)
python -m pytest                                # 로직 테스트 (327개, 1~2분)
python -m pytest -m slow                        # 가정값 회귀 테스트 (약 30초~1분)
```

- 검증 근거: [docs/VPP_검증_문서.md](docs/VPP_검증_문서.md) (손계산 비교 · 설정값↔관측값 교차 검증 · 경계 조건 · 순간이동 검사),
  [docs/verify_claims.md](docs/verify_claims.md) (분석 해석을 원인을 바꾸는 실험 · 시드 5개로 검증, `python -m tools.verify_claims`).
- 변경사항 정리: [docs/변경사항_2026-11-02_03.md](docs/변경사항_2026-11-02_03.md) (3D·큐 상한·영어화),
  [docs/변경사항_2026-11-04.md](docs/변경사항_2026-11-04.md) (작업자 유연화, 원본 대비 [.diff](docs/변경사항_2026-11-04.diff)),
  [docs/변경사항_2026-11-05.md](docs/변경사항_2026-11-05.md) (3D 작업자 사람 모양, 11-04 대비 [.diff](docs/변경사항_2026-11-05.diff)),
  [docs/MES_콘솔_화면_추가_2026-11-20.md](docs/MES_콘솔_화면_추가_2026-11-20.md) (MES 콘솔 화면, 12-14 기능 추가 포함),
  [docs/VPP_가정값_변경_2026-12-14.md](docs/VPP_가정값_변경_2026-12-14.md) (실제 SLA 부품 크기 · λ 기준 변경).

### 주의

- `python src/model/simulation.py` 처럼 파일 경로로 실행하면 `ModuleNotFoundError: config` — `python -m ...` 사용.
- `--reps` 병렬 실행은 스크립트로만 동작 (Jupyter 셀에서는 `run_replications(cfg, jobs=1)` 로 순차 실행).
- 대시보드를 켜 둔 채 코드를 바꾸면 예전 코드가 메모리에 남아 오류가 날 수 있음 -> Ctrl + C 로 끄고 다시 실행.
- 대시보드(1~4주), `--weeks`, `src.experiments.queue_limits`(4주)는 워밍업 없이 빈 공장에서 시작 ->
  끝날 때 공장 안에 남은 주문만큼 처리량이 도착보다 적고 리드타임이 짧게 나옴. 발표용 숫자는 `--reps 30` 결과를 쓸 것.
- 옵션 조합 오류는 실행 전에 멈춤(종료코드 2): `--orders` + random 모드, `--reps` 없는 `--jobs`, csv 모드의 `--weeks`,
  `--preset` + csv 모드 또는 `--scenario`, 이벤트 로그 없는 `--at`·`--trace`(random 모드에 `--keep-events` 없음), `--at`·`--trace` + `--reps`.

### 결과 파일

- `outputs/` 에 `order_summary.csv`, `batch_summary.csv` (+ csv 모드·`--keep-events` 는 `event_log.csv`,
  random 모드는 `daily_summary.csv`, `--reps` 는 `replications_<시나리오>.csv`). `outputs/` 는 git 에 올리지 않음 (실행하면 생성).
- `event_log.csv` 열: `sim_time, order_id, entity_type, entity_id, event, process, location, state, resource, detail`
  (resource = 작업자 개인 ID `JA1`/`PP2`/`QI1` 또는 설비 `P1`/`WASH1`/`UV1`).
  설비 상태 7종 Idle / Setup / Running / Waiting / Blocked / Down / Maintenance.
  작업자 ID 접두어는 주 기술. Cross·Pooled 배치에서는 다른 기술 일도 함 (예: `QI1` 이 `SUPPORT_REMOVAL`).

## 대시보드

`python -m streamlit run dashboard/app.py` -> 사이드바에서 설정 후 [Run]. 화면 글자는 모두 영어.

- **View**: Customer (요약 지표 · 주문 단계별 시간 · 3D Replay) / Developer (설비·작업자 상세, 검증, 그래프 아래 💡 설명)
- **사이드바**: 시나리오(프리셋 포함) · 기간(1~4주) · 시드 · 프린터 순서 규칙 · Queue / buffer limits · Workers (팀 명단 · 배치 방식)
- **Trends > Sudden changes -> check the event log** (개발자용): 근무일 사이에 크게 바뀐 지점(처리량 · WIP · 프린터 가동률 · 대기열)과 그날 로그에서 볼 단서,
  날짜를 고르면 그날 이벤트 로그
- **How is WIP calculated?** 상자 (시간가중 평균 · 최대 · Little 법칙 교차 확인)
- **3D Factory Replay**: 링크솔루션 공장 그림 배치(`dashboard/layout.json`), LINK SL-600 / SL-1600 / SL-2300 (앞면 홈페이지 사진),
  장비 상태 = LED 색, 작업자 사람 모양. 드래그 회전 · 휠 확대 · 시점 버튼(Home / Top / SLA zone / Auto-rotate).
  개발자용 실시간 모드(1초 = 1초)에서 작업자·AMR 이동 확인
  - 시뮬레이션에 연결된 장비만 상태가 바뀜 (`layout.json` `sim_unit`), 나머지는 회색 반투명 'not in model'
  - 화면 배치만 공장 그림을 따름 — 이동 시간은 `config/parameters.py` 의 일자형 복도 배치로 계산
  - SL-1600 · SL-2300 외형 치수는 사진 비율로 추정. 트럭 · 지게차 · 팔레트는 장식 (출하 공정 없음)

### MES 콘솔

`python -m streamlit run dashboard/mes_app.py --theme.base light` (또는 `run_mes_dashboard.bat`, http://localhost:8600).
같은 시뮬레이션 결과를 공장 관제 화면 형태로 보여 줌. 기존 대시보드와 별도 화면이고 화면 글자는 모두 영어. 색은 링크솔루션 홈페이지 색.

- **Status**: 가운데 3D 공장 / 2D 평면도 + 공정 흐름 · KPI · 설비 상태(작업자 필요 표시) · 납기 위험 주문 · 이벤트 피드 (재생 시각과 함께 바뀜)
- **Orders**: 주문 목록 (부품 종류 · 크기 · 상태 필터) · 주문 1건 추적 · 단계별 작업/대기/이동 시간
- **Schedule** / **Equipment** / **KPIs**: 프린터별 플레이트 간트, 설비 카드 · 판 꺼내기 대기, 지표
- **Run**: 공정 단계별 설정을 바꿔 다시 실행 (`parameters.py` 는 그대로) + 실행 기록 (이전 실행 대비 변화)
- **Plates**: 플레이트별 부품 배치 그림 (실제 가로 × 세로) · 출력시간 계산식 · 부품 종류 × 기종별 판 1장 적재 수

## 폴더 구조

```
config/parameters.py          공장·공정 설정 기본값 (주문별 정보는 넣지 않음)
data/sample_orders.csv        공정 통과 확인용 주문 10건 (재료 2종, 수량 2개, 긴급 주문 포함)
main.py                       실행 진입점
run_mes_dashboard.bat         MES 콘솔 실행 (Windows, 포트 8600)
src/entities/order.py         Order(주문), Part(부품)
src/entities/batch.py         Batch(빌드플레이트 1장)
src/resources/resources.py    설비(대기열 + 설비 객체 풀, 대당 고장·PM·상태 추적)·인력 자원(대기열 + 개인 ID,
                              사람별 시작 위치·속도·기술, 배치 방식별 '그 일을 할 수 있는 사람')
src/model/config.py           SimConfig — 값을 바꿔 실험할 때 사용, 설정 검증
src/model/order_source.py     CSV 읽기 / 무작위 주문 생성 (근무일 기준 납기)
src/model/simulation.py       공정 흐름 (VPPSimulation), 큐·버퍼 상한, 작업자 확보·반납 (_acquire / _release)
src/scheduler/dispatch.py     프린터 대기열 규칙 (FCFS / SPT / EDD / URGENT_FIRST)
src/utils/random_utils.py     분포 정의 -> 난수, 용도별 독립 난수 스트림
src/utils/calendar.py         근무 캘린더 (근무시간 소비, 근무시간 더하기)
src/utils/packing.py          판 위 2D 배치 (부품이 실제로 놓이는지 확인)
src/analysis/event_log.py     이벤트 로그 (명세서 10절 형식)
src/analysis/event_schema.py  이벤트 -> 공정명·상태 규칙
src/analysis/kpi.py           KPI (가동률, 부하율 ρ, 리드타임, 납기, 대기, WIP, 장비 상태, 작업자, 레진, 고장, 상한)
src/analysis/capacity.py      프린터 유효 처리용량 측정
src/logger/state.py           시각 조회 state_at(res, t) — OME Time Query
src/experiments/replications.py  30회 독립 반복 · 95% CI · 예측구간
src/experiments/scenarios.py  실험 프리셋 (Rush Order, With Limits, Cross Help — parameters.py 수정 없이 설정 묶음)
src/experiments/staffing.py   인원 구성 비교 실험 (A~F, Normal·Stress)
src/experiments/queue_limits.py  큐·버퍼 상한 민감도 분석 (추천값 근거)
src/validation/invariants.py  불변식 검사 check(res) (용량 초과·재료 혼합·정비 중 작업 등)
src/validation/crosscheck.py  설정값 <-> 관측값 교차 검증 cross_checks(res) (불량률·도착률·작업시간·고장·이동시간·상한 등)
src/validation/locations.py   위치 연속성: 부품·작업자 순간이동 (이동 이벤트 없이 방 변경)
dashboard/app.py              Streamlit 대시보드 (고객용 / 개발자용)
dashboard/data.py             대시보드용 실행·표 가공, Replay 상태 재구성, 급변 지점 (sudden_changes)
dashboard/i18n.py             src 의 한글 출력 -> 화면 영어
dashboard/replay.py           2D Factory Replay
dashboard/replay3d.py         3D Factory Replay (Canvas, 외부 라이브러리 없음)
dashboard/layout.json         3D 공장 배치 · 장비 종류 · 시뮬레이션 설비 연결 (sim_unit) · 사진 영역
dashboard/assets/photos/      LINK SL 장비 홈페이지 사진
dashboard/mes_app.py          MES 콘솔 화면 (메뉴 7개)
dashboard/mes_data.py         MES 화면용 데이터 가공 (공정 흐름 · 주문/플레이트 표 · 판 배치)
dashboard/mes_console.py      MES 화면 HTML 조각 (현황 콘솔 · 상단 바 · 플레이트 그림)
tools/verify_claims.py        분석 해석 검증 실험 (시드 5개)
docs/                         검증 문서 · 변경사항 정리
tests/                        로직 테스트 (고정 설정) + 회귀 테스트 (가정값, -m slow)
```

## 공정 흐름

주문(근무시간에만 도착) -> Job Assignment -> 배치 형성(면적 70% 또는 대기 1근무일, 같은 재료, 도착 순서대로,
   다음 부품이 판 위에 실제로 놓이지 않으면 확정)
-> 프린터 대기열(FCFS) -> 사용 가능한 프린터(고장·PM 점검) -> 출력(무인운전: 밤·주말에도 진행)
-> ① 이동(AMR) + Part Removal -> 세척(로드 10개, 세척액 50로드마다 교체) -> UV(로드 15개)
-> ④ 이동 -> Support Removal -> Surface Treatment -> ⑤ 이동 -> Inspection -> ⑥ 이동(합격품) -> Packaging(검사원 겸직,
   포장 담당이 있거나 Pooled 에서 포장 기술 보유자가 있으면 그 사람)
-> 불량 4% -> 같은 부품 재출력(Job Assignment 부터)

이동: 작업자는 다른 위치의 작업을 하러 갈 때 걸어감(빈손 이동 포함). 운반은 기본 AMR —
사람이 작업 위치 -> 문 앞 선반, AMR 이 복도로 도착 문 앞 선반까지, 받는 사람이 선반 -> 작업 위치.
시간 = 거리 ÷ 속도 (가정 배치도 `ROOM_DOOR_X_M`, ⚠️). 속도 = 기본 속도 × 그 사람의 속도 배율.
`TRANSPORT_MODE="worker"` 면 사람이 직접 운반.

## 부품 크기 (v0.5.0)

주문 부품 = 링크솔루션 SLA 주문 유형 6종 `PART_CATALOG` (램프 렌즈 · 내장 트림 · 외장 트림 · 하우징 시제품 · 디자인 목업 · 소형 지그,
공개 자료 기반 추정). 플레이트 600 × 600 mm (LINK SL-600). 자세한 값 · 근거: [docs/VPP_가정값_변경_2026-12-14.md](docs/VPP_가정값_변경_2026-12-14.md).

| 설정 | 의미 | `None` 이면 |
| --- | --- | --- |
| `PART_CATALOG` | 부품 종류별 비율 · 가로 × 세로 · 높이 분포 | 예전 소형 부품 분포 (`ORDER_AREA_MM2`, `ORDER_HEIGHT_MM`) |
| `PLATE_PART_GAP_MM` | 부품을 더할 때 판 위에 실제로 놓이는지 확인 (간격 5 mm) | 면적 합만 확인 |
| `PART_TIME_SIZE_SCALING` | 부품당 작업시간 × 크기 배율 (서포트 · 표면처리 ∝ 면적, 검사 · 포장 · 탈거 ∝ 길이) | 크기와 무관 |

- 셋 다 `None` 이고 판 크기 · λ · 납기 · 유효 처리용량을 예전 값으로 두면 예전과 결과 · 이벤트 로그 동일
  (예전 가정값 묶음: `tests/conftest.py` `LEGACY_SMALL_PARTS` + `PLATE_PART_GAP_MM=None`).
- 부품이 커지면서 병목이 프린터 -> 후가공 작업자로 바뀜. λ 는 병목(후가공 작업자) 부하율 80 / 92 / 97% 기준
  (Normal / High Demand / Stress = 27.1 / 31.2 / 33.1 건/주).

## 큐·버퍼 상한

기본값은 모두 `None` (제한 없음 = 상한 도입 전과 결과·이벤트 로그 동일). `--preset "With Limits"` 또는 대시보드 Queue / buffer limits 로 켬.

| 설정 | 의미 | 꽉 차면 | 추천값 (가정) |
| --- | --- | --- | --- |
| `SPARE_BUILD_PLATFORMS` | 예비 빌드 플랫폼 수 | 출력 끝난 프린터가 출력물을 단 채 **Blocked** | 1 |
| `WIP_LIMIT` | 공장 투입 주문 수 상한 (CONWIP) | 새 주문은 접수 단계에서 순서대로 대기 (거절 X) | 225 |
| `WASH_BUFFER_PARTS` | 세척기 앞 선반 [부품] | 탈거 시작 안 함 -> 플랫폼 안 비워짐 -> 프린터 Blocked | 40 |
| `UV_BUFFER_PARTS` | UV기 앞 선반 [부품] | 세척 시작 안 함 | 45 |

- 추천값은 `python -m src.experiments.queue_limits` (시드 3개 × 4주, 워밍업 없음) 에서 결과가 나빠지지 않는 가장 빡빡한 값. 인터뷰 후 확정.
  ⚠️ 예전 소형 부품 물량(주 약 630건) 기준이라 v0.5.0 물량(주 약 27건)에서는 거의 작동하지 않음 -> v0.7.0 에서 다시 계산 예정.
- 선반 용량이 배치보다 작으면 그 배치는 용량만큼만 자리를 잡음 (교착 방지) -> 선반 값은 최대 배치(약 34부품) 이상 권장.
- 상한을 걸면 `wip_mean` = 투입 대기(`backlog_mean`) + 공장 안(`wip_floor_mean`).

## 작업자 배치

배치 방식 `WORKFORCE_MODE` (기본 `"dedicated"` = 이전 모델과 결과·이벤트 로그 동일):

- `"dedicated"` : 주 기술 일만 함 (추가 기술 무시).
- `"cross"`     : 주 기술 일 우선. 자기 역할에 기다리는 일이 없어 한가할 때만 다른 기술 일을 도움.
- `"pooled"`    : 역할 소속 없음. 모든 일이 한 줄(먼저 온 순서)로 기다리고, 그 일을 할 줄 아는 사람 중
  비어 있고 가장 가까운 사람이 맡음. 주 기술이 0명인 일도 할 줄 아는 사람만 있으면 됨.

공통: 기술이 없는 일은 하지 않음 · 맡은 일은 끝까지 함(비선점) · 다른 기술로 한 일도 그 사람의 주 역할 가동률로 기록
(역할별 가동률 = 주 기술이 같은 사람들의 가동률). 다른 기술로 한 일은 `SimulationResult.help_log` 에 기록.

대시보드 사이드바 **Workers**: 배치 방식, 기본 걷기·운반 속도, **팀 명단 표**
(한 줄 = 한 사람, 줄 추가·삭제 = 인원 변경 · 주 기술 · 할 수 있는 일 체크 · 속도 배율 · 시작 방).
맡을 사람이 없는 일이 있으면 오류 표시 + Run 비활성. 결과는 Machines & workers 탭 (사람별 · 일별 '주 기술 밖에서 한 일').

- 시작 위치는 시뮬레이션 시작 시점 위치. 이후에는 마지막 작업 장소에 머묾 (한가할 때 자기 자리로 돌아가지 않음).
- 지원 역할은 설정 파일에서 여러 개 가능, 대시보드 표에서는 1개만 고를 수 있음.
- 인원이 빠듯할수록 방식 간 차이가 큼 (v0.5.0 이후 가정값에서는 후가공 작업자가 병목) —
  비교할 때는 4주 · 시드 여러 개로 (1주 · 시드 1개는 우연의 영향이 큼).

## 인원 구성 비교 (v0.6.0)

`python -m src.experiments.staffing` — 인원 구성 6개 × Normal · Stress, 30회 × 100주 (결과 `outputs/staffing.csv`, 빠른 확인 `--reps 5 --weeks 20`).

| 구성 | 인원 (작업배정 · 후공정 · 검사) | 납기 준수 Normal / Stress | 후공정 가동률 Stress |
| --- | --- | --- | --- |
| A 기준 | 3 · 3 · 1 (dedicated) | 87.9% / **46.0%** | 96.9% |
| B | 2 · 4 · 1 | 90.4% / 89.6% | 73.1% |
| C | 1 · 5 · 1 | 90.6% / 90.2% | 58.4% |
| D cross (= 프리셋 **Cross Help**) | 3 · 3 · 1, JA1~3 · QI1 이 한가할 때 후공정 지원 | 90.6% / **90.3%** | 81.1% |
| E pooled | 3 · 3 · 1, 모두 모든 일 가능 | 90.7% / 90.3% | 43.7% |
| F (8명) | 3 · 4 · 1 | 90.5% / 89.6% | 73.1% |

- 같은 7명이라도 재배분(B · C)이나 cross(D)로 Stress 붕괴가 사라지고 8명(F)과 같은 수준.
- 긴급 주문 납기 준수율은 모든 구성에서 21% 이하 -> 인원이 아니라 후공정 대기 순서(FIFO) 문제. 다음 버전(v0.7.0) 과제.
- `parameters.py` 기본값은 dedicated 그대로. Cross Help 는 `--preset "Cross Help"` 또는 대시보드 Scenario 에서 선택.
- ⚠️ 작업배정 · 검사원도 서포트 제거 · 표면처리를 같은 속도로 할 수 있다는 가정 (인터뷰 확인).

## 파라미터 규칙

- 시간은 분포 튜플 + 단위: `("tri", 2, 5, 12, "min")`. 내부 단위는 hour.
- 캘린더 사용 시 시계는 **달력시간**(t=0 = 월 09:00). 사람 작업·세척·UV·정비는 근무시간만 소비.
  λ[건/주]·T·납기는 **근무시간** 기준.
- 가동률: 사람·세척·UV = 근무시간 대비. 프린터 부하율 ρ = 주당 출력시간 ÷ 유효 처리용량(정의 B).
- 실험은 `parameters.py` 를 고치지 말고:

```python
from src.model.config import SimConfig
from src.model.simulation import VPPSimulation
from src.analysis.kpi import kpis

cfg = SimConfig.from_parameters().replace(ORDER_SOURCE="random", SCENARIO="High Demand", POST_PROCESS_WORKER_COUNT=4)
print(kpis(VPPSimulation(cfg, keep_events=False).run()))

# 큐·버퍼 상한
cfg = cfg.replace(SPARE_BUILD_PLATFORMS=1, WIP_LIMIT=225, WASH_BUFFER_PARTS=40, UV_BUFFER_PARTS=45)

# 작업자 배치: 사람별 {"home": 시작 방, "speed": 속도 배율, "skills": [추가 기술(역할)]}
cfg = cfg.replace(WORKFORCE_MODE="pooled",
                  WORKER_OVERRIDES={"PP2": {"speed": 0.8}, "QI1": {"skills": ["post_process_workers"]}})
```

- 작업자 설정 (`parameters.py` Human resources 절): 인원 `*_COUNT`, 역할별 시작 방 `WORKER_HOME`,
  사람별 덮어쓰기 `WORKER_OVERRIDES`, 배치 방식 `WORKFORCE_MODE`. 인원보다 큰 번호(예: 2명인데 `PP3`)의 설정은 무시.
- 가정값을 바꾸면: (1) 프린터·캘린더·고장 관련이면 `python -m src.analysis.capacity` 로 용량 재측정,
  (2) `tests/test_regression.py` 기대 범위 갱신, (3) 가정값 로그 갱신.

## CSV 형식

필수: `order_id, product_id, arrival_time, quantity, material, due_date, priority` / 선택: `area_mm2, height_mm`
(면적 기준 배치·height 출력시간 모드에서는 필수), `required_process` (필요한 후공정 `;` 구분, 비우면 전체). `arrival_time`, `due_date` 는 시뮬레이션 시각 절대값(hour).
`priority` 는 `NORMAL`/`URGENT`. 엑셀 "CSV UTF-8" 저장 파일도 그대로 읽힘.
