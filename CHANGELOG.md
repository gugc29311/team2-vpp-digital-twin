# Changelog

## Unreleased - 2026.12.14 (실제 SLA 주문 크기 + MES 화면 기능 4개)

자세한 내용: `docs/VPP_가정값_변경_2026-12-14.md`, `docs/MES_콘솔_화면_추가_2026-11-20.md`

### Changed (가정값)
- 부품 크기: 소형 부품 U(400,1600) mm² → 링크솔루션 SLA 주문 유형 카탈로그 6종 (`PART_CATALOG`)
- 플레이트: 200×200 → 600×600 mm (시뮬레이션 프린터 = LINK SL-600)
- 납기 여유 ×2: 일반 Tri(4,6,10) · 긴급 Tri(1,2,4) 근무일 (링크솔루션 SLA 제작기간 4~10일)
- λ: Normal/High/Stress = 27.1/31.2/33.1 건/주 — 기준을 프린터 부하율 → bottleneck(후가공 작업자) 부하율 80/92/97% 로
- 프린터 유효용량 106.4 → 128.6 h/주 (재측정)

### Added
- `PART_TIME_SIZE_SCALING`: 부품당 작업시간 크기 배율 (서포트·표면처리 ∝ 면적, 검사·포장·탈거 ∝ 길이)
- `PLATE_PART_GAP_MM`: 배치에 부품을 더할 때 판 위에 실제로 놓이는지 2D 확인 (`src/utils/packing.py`)
- 새 설정 3개는 None 이면 예전과 결과가 똑같음 (CSV 실행 이벤트 로그 동일 확인)
- `tests/test_part_catalog.py`, MES 화면 실행 기록 · 작업자 필요 · 단계별 대기 · 2D 평면도

### Tests
- 로직 테스트(`LOGIC_OVERRIDES`)에 새 설정 끔, 바쁜 공장 기준 테스트는 `LEGACY_SMALL_PARTS` 로 고정, 회귀 범위 갱신

## Unreleased - 2026.11.18 (교수님 피드백 8: 그래프 급변 -> 로그 확인)

### Added
- 대시보드 개발자 화면 Time trend 탭 **Sudden changes -> check the event log**: 근무일 사이에 크게 바뀐 지점(처리량·WIP·프린터 가동률·프린터/세척/UV 대기열)을
  자동으로 표시하고, 그날 로그에서 볼 단서(근무시간 · 고장/정비/Blocked 시간 · 도착 주문 수 · 시작한 배치 수)를 한 줄로 보여줌.
  날짜를 고르면 그날 이벤트 로그(설비·배치·주문 등 종류별)를 바로 열 수 있음 (`dashboard/data.py` `sudden_changes`, `log_window`)
- 기준: 변화량과 변화율이 둘 다 기준(처리량 20건 & 30%, WIP 15 & 25% …)을 넘을 때. Day 1 -> 2(빈 공장 시작)와 주말은 제외(월요일은 금요일과 비교).
  원인을 단정하지 않고 '먼저 확인할 곳'만 알려줌
- 테스트 `tests/test_sudden_changes.py` (근무일만·실제 급변만·고장 단서·영어 표기·로그 구간)

## Unreleased - 2026.11.18 (교수님 피드백 1: 큐 상한 프리셋)

### Added
- 프리셋 **With Limits** (`src/experiments/scenarios.py`): Normal + 추천 상한 (예비 플랫폼 1 · WIP 225 · 세척기 선반 40 · UV기 선반 45, 모두 가정값).
  `python main.py --preset "With Limits"`, 대시보드 Scenario 에서 선택하면 Queue / buffer limits 가 처음부터 켜짐 (`data.scenario_limits`)
- `parameters.py` 기본값은 그대로 **제한 없음(None)** -> 검증된 기준 결과·회귀 테스트·문서 숫자 변경 없음. 인터뷰로 값이 확정되면 기본값으로 올릴 예정
- 테스트 `test_with_limits_preset_*` (추천값 연결, 기준 기본값 유지, 불변식 통과)

## Unreleased - 2026.11.18 (교수님 피드백 2: 3D 프린터에 회사 홈페이지 사진 입히기)

### Changed
- 3D Factory Replay: LINK SL-600 / SL-1600 / SL-2300 앞면에 **홈페이지 사진**(`dashboard/assets/photos/*_front.webp`)을 입힘.
  `layout.json` 장비 종류의 `"texture": {"file", "crop": [x0, y0, x1, y1]}` (사진 안 장비 영역, px) -> 잘라 줄인 JPEG 로 화면에 포함.
  사진·Pillow 가 없거나 `texture` 가 없으면 예전처럼 도형만 (`dashboard/replay3d.py` `_texture_uri`, `Model.photo`, `drawTex`)
- 사진 위에도 상태 표시는 유지: LED 띠 색(상태), Running 이면 창에 주황빛. 모델 미포함(반투명) 장비도 사진이 반투명으로 보임
- 화면만 바뀜 — 시뮬레이션 결과는 같음. 테스트 289개 통과 (`test_sla_models_carry_site_photo_textures` 추가)

## Unreleased - 2026.11.05 (3D 작업자 모양)

### Changed
- 3D Factory Replay: 작업자를 사람 모양으로 (다리·몸통·팔·머리, 키 약 1.7 m). 작업 중 = 청록 상의, 대기 = 회색 상의.
  실시간 모드에서 걷는 중이면 다리·팔을 흔들고, 운반 중이면 두 팔을 앞으로 뻗어 상자를 듦 (`dashboard/replay3d.py` `drawPerson`)
- 화면만 바뀜 — 시뮬레이션 결과는 11.04 버전과 같음

## Unreleased - 2026.11.04 (교수님 피드백 7: 작업자 유연화 · 다기능 작업자 · Pooled 배치)

### Added
- 작업자 수·속도·위치를 고정하지 않음 (`config/parameters.py`, 기본값 = 기존 모델과 이벤트 로그까지 동일)
  - `WORKER_HOME`: 역할 -> 시작 위치(방). 기존에 `simulation.py` 안에 박혀 있던 `_ROLE_HOME` 을 설정으로 옮김
  - `WORKER_OVERRIDES`: 사람별 `{"home": 방, "speed": 속도 배율}`. 배율은 걷기(WALK)·운반(HANDOFF·RECEIVE·사람 운반) 모두에 곱함
    (운반 시간은 누가 맡을지 정해진 뒤 그 사람 속도로 계산). 인원수보다 큰 번호(예: 2명인데 PP3)는 무시
  - 설정 검사: 없는 방·0 이하 속도·잘못된 ID·모르는 키는 실행 전 오류
- 대시보드 사이드바 **Workers**: 역할별 인원수, 기본 걷기·운반 속도, 사람별 표(시작 방·속도 배율) -> [Run]
  - 상단 설정 줄에 작업자 설정 요약, Machines & workers 탭 작업자 표에 시작 방·걷기 속도 열
- 교차 검증 '작업자 이동시간 = 거리 ÷ 속도' 가 사람별 배율을 반영
- 테스트 `tests/test_worker_flex.py` (기본값 = 기존 결과, 시작 위치·속도 반영, 순간이동 0건, 잘못된 설정 오류,
  지원은 자기 대기열이 빌 때만, 지원 중에도 불변식·교차 검증 통과, 인력 부족 시 리드타임 감소)

- **다기능 작업자 (역할 간 지원)**: `WORKER_OVERRIDES[ID]["skills"] = [역할]`
  - 어떤 역할에 자리가 없어 일이 기다려야 할 때, 그 역할을 지원할 수 있는 다른 역할 사람이 한가하면 대신 맡음
    (한가함 = 그 사람이 비어 있고 자기 역할 대기열이 비어 있음 -> 자기 일 우선). 비선점: 맡은 일은 끝까지 함
  - 지원하는 동안 지원자는 자기 역할 자리 1개를 차지 -> 점유(busy)·개인 구간은 자기 역할로 기록
    (역할 가동률 = 그 역할 사람들의 가동률, '동시 점유 ≤ 용량' 불변식 유지)
  - 지원 기록 `SimulationResult.help_log` (지원자, 지원한 역할, 시작, 끝)
  - `simulation.py`: 작업자 확보·반납을 `_acquire` / `_release` 로 묶음 (`_work`, `_inspect` 공통). 지원자가 없으면 기존과 완전히 같음
  - 대시보드: 사람별 표 **Also helps** 열, Machines & workers 탭에 사람별 지원 횟수·시간, 역할별 'Help between roles' 표
  - 예) 후공정 2명 + QI1·JA1 이 후공정 지원 (시드 42, 4주): 평균 리드타임 35.5h -> 33.5h, 지원 863건

- **배치 방식 `WORKFORCE_MODE`** (기본 `"dedicated"` = 기존 모델)
  - `"dedicated"`: 주 역할만 (skills 무시) · `"cross"`: 주 역할 우선 + 한가할 때 지원 (위 다기능 작업자)
  - `"pooled"`: **역할 소속 없음**. 모든 일이 한 줄(먼저 온 순서)로 기다리고, 그 일을 할 줄 아는 사람(주 기술 + skills) 중
    비어 있고 가장 가까운 사람이 맡음. 기술 제한은 유지 (검사 기술이 없는 사람은 검사 안 함).
    주 기술이 0명인 일도 할 줄 아는 사람만 있으면 됨 (설정 검사), 포장 기술 보유자가 있으면 포장 담당으로 처리
  - 대시보드 사이드바 Workers: 역할별 인원 입력 -> **사람 명단 표** (한 줄 = 한 사람, 줄 추가·삭제 = 인원 변경,
    주 기술 · 할 수 있는 일 체크 · 속도 배율 · 시작 방) + 배치 방식 선택. 맡을 사람이 없는 일이 있으면 오류 표시·Run 비활성
  - 결과 표: 사람별 'Other skills' · 'Jobs/Hours outside main skill', 일별 'Tasks done by workers from another main skill'
  - 비교 (시드 42·7·123 평균, 4주, 모두 전 기술 보유): 7명 Dedicated 33.3h / Cross 32.8h / Pooled 33.1h,
    5명 34.7h / 34.3h / 34.4h — 현재 가정값에서는 작업자가 병목이 아니라 차이가 작음

### Note
- 시작 위치는 시뮬레이션 시작 시점 위치. 이후에는 마지막 작업 장소에 머묾 (한가할 때 자기 자리로 돌아가는 동작은 없음)
- 지원은 한 사람당 여러 역할 가능 (설정 파일). 대시보드 표에서는 1개 역할만 고를 수 있음

## Unreleased - 2026.11.03 (교수님 피드백 반영)

### Added
- 큐·버퍼 상한 (`config/parameters.py`, 기본값 `None` = 제한 없음 -> 기존 결과·이벤트 로그와 완전히 같음)
  - `SPARE_BUILD_PLATFORMS`: 출력이 끝난 플랫폼은 탈거가 끝나야 빈 플랫폼. 빈 플랫폼이 없으면 프린터 **Blocked**
    (장비 상태 7종: Idle / Setup / Running / Waiting / **Blocked** / Down / Maintenance, 이벤트 `BLOCKED_START`)
  - `WIP_LIMIT` (CONWIP): 투입 자리를 받아야 작업 배정 시작, 완료 시 반납. 대기 주문은 접수 단계(전산)에서 FIFO 대기
    (`ORDER_RELEASE_QUEUE_ENTER` / `ORDER_RELEASED`, `Order.released_time`)
  - `WASH_BUFFER_PARTS` / `UV_BUFFER_PARTS`: 세척기·UV기 앞 선반 [부품]. 자리를 먼저 확보해야 탈거·세척 시작
    (`WASH_BUFFER_FULL` / `UV_BUFFER_FULL`). 선반 꽉 참 -> 탈거 못 함 -> 플랫폼 안 비워짐 -> 프린터 Blocked 로 이어짐
- KPI: `backlog_mean/max` (투입 대기), `wip_floor_mean/max` (투입~완료), `release_wait_h_mean`,
  `printer_blocked_h_per_week`, `wash/uv_buffer_full_per_week`, `wash/uv_buffer_wait_h_mean`. `wip_mean` = backlog + floor
- 교차 검증: 상한을 걸면 '사용 중 플랫폼 ≤ 프린터+예비', '투입 주문 ≤ WIP 상한', '선반 위 부품 ≤ 용량' 행 추가
- 민감도 분석 `python -m src.experiments.queue_limits` -> `outputs/queue_limits.csv` (상한 값 선택 근거)
- 대시보드: 화면 글자 전부 영어 (`dashboard/i18n.py` 가 src 의 한글 출력을 번역), WIP 계산 설명,
  개발자 모드 그래프·표 아래 설명(💡), 사이드바 큐·버퍼 상한 입력, KPI 탭 상한 지표·민감도 표, Blocked 색 (간트·3D LED)
- 테스트: `tests/test_queue_limits.py` (상한을 넘지 않음 + 상한이 없으면 넘음 + 교착 없음), `tests/test_dashboard_english.py`

## Unreleased - 2026.10.07

### Added
- AMR 운반 (`TRANSPORT_MODE = "amr"`, 기본): 보내는 사람이 작업 위치 -> 문 앞 선반 (`HANDOFF_*`), AMR 이 복도만 주행해
  도착 문 앞 선반에 자동 하역 (`TRANSPORT_*`, resource = AMR1/AMR2, 빈 차 이동 `AMR_MOVE`), 받는 사람이 선반 -> 작업 위치
  (`RECEIVE_*`). 가장 가까운 빈 AMR 출동. `AMR_COUNT=2`, `AMR_SPEED_M_S`, `AMR_TRANSFER_TIME`, `AMR_HOME` ⚠️ 가정값.
  `"worker"` = 사람이 직접 운반 (비교 시나리오)
- 이동시간 = 거리 ÷ 속도 (`MOVE_TIME_MODE = "distance"`, 가정 배치도 `ROOM_DOOR_X_M`·`ROOM_DEPTH_M`, 걷기·짐·AMR 속도,
  선반 놓기/꺼내기 시간). 작업자 **빈손 이동(`WALK`)까지 모두 모델링** -> 작업자 순간이동 0건.
  작업은 그 장소에서 가장 가까운 빈 작업자에게 배정. `"fixed"` = 기존 방식 (로직 테스트용)
- KPI `util_amrs`, `amr_wait_h_mean`, `amr_trips_per_week`, 대시보드 AMR 표, 3D 실시간 Replay 에 AMR·문 앞 선반 표시
- 교차 검증: 이동 1건마다 시간 = 거리 ÷ 속도 (작업자·AMR), 선반 놓기 = AMR 운반 = 선반 꺼내기, 작업자 순간이동 0
- 이동 ⑥ 검사실 → 포장실 (`TRANSPORT_6_TO_PACKING`): 배치의 합격품을 포장 담당(없으면 검사원)이 옮긴 뒤 포장.
  단일 주문 손계산 46.5h → 47h, 이벤트 39개 → 41개
- `LOCATIONS`: 주문 접수·배치 구성 = `Virtual` (실물 없음). Replay 에서 방이 아니라 '실물 없음(전산)' 으로 따로 셈
- 3D Replay 실시간 모드 (1초 = 1초, 개발자용): 작업자·설비 상태를 이벤트 시각 그대로 그림. 이동 ①~⑥ 동안만 복도를 걷고
  운반물·남은 시간 표시, 이동 이벤트 없이 방이 바뀌면 ⚡ 순간이동 표시 (`data.replay_tracks`)
- 대시보드 화면 2종: 고객용 (요약 지표 · 주문 단계별 시간 · 3D Replay) / 개발자용 (설비·작업자 상세, 주문 대기시간 분해, 검증 탭)
- KPI: `unit_table` (설비 대별 가동률·처리 건수·부품·고장·상태 시간), `order_stage_table` + `stage_*_h_mean`
  (접수 → 작업 배정 → 배치 형성 → 프린터 대기 → 출력 → 후공정~포장, 생산 시작 전 대기 vs 시작 후 납품)
- 검증: `src/validation/crosscheck.py` (설정값 ↔ 관측값 교차 검증), `src/validation/locations.py` (부품·작업자 순간이동)
- 기록: `Part.batch`, `Part.batched_time`, `Batch.printer`, `SimulationResult.unit_jobs` (동작·난수 영향 없음)
- `tests/test_boundary.py`: 불량 0, 고장 OFF/잦음, 인력 최소/넉넉, 처리시간 극단, 이동 OFF/1h 손계산, 순간이동 검출, 교차 검증
- `docs/VPP_검증_문서.md`: 손계산 비교 · 교차 검증 · 경계 조건 · 위치 연속성 (AI 작성 부분 표시)

### Changed
- 회귀 기대 범위 `util_post_process_workers` 0.48~0.53 -> 0.44~0.49 (운반 1회 평균 2.3분 -> 수십 초)
- 로직 테스트 설정(LOGIC_CFG)은 `TRANSPORT_MODE="worker"`, `MOVE_TIME_MODE="fixed"` 로 기존 손계산 유지

### Fixed
- 세척기·UV기에 적재가 끝난 부품(`LOADING_END` ~ 인출 전)이 '대기(Waiting)'로 분류되던 버그 -> 'Processing'.
  Replay 방별 작업/대기 수, `state_at`(--at), 이벤트 로그 state 열에 반영 (KPI 영향 없음)
- 3D 실시간 Replay: 설비 상태 번호표가 두 개(MACHINE_STATES / STATE_COLORS 순서)라 Running <-> Idle 이 뒤바뀌어 보이던 버그.
  번호표를 MACHINE_STATES 하나로 통일, `tests/test_replay.py` 로 화면 데이터 = `state_at`(--at) 확인
- Replay: 이동이 끝난 주문(예: ④ 도착 후 서포트 제거 대기)을 복도가 아니라 도착 방에 표시
- 대시보드 `3D 공장 Replay` 탭 (`dashboard/replay3d.py`) [명세서 13절]: 2D Replay 와 같은 시각별 상태를 3D 로 재생.
  설비 상자(상태 6종 색) · 작업자(방 이동은 복도 경유) · 주문 상자(작업 중/대기) · 방별 주문 수와 대기열.
  Play / Pause / ×1 ×2 ×5 ×10 / 타임라인 슬라이더, 드래그 회전 · 휠 확대 · 시점 버튼, 마우스 올리면 상태 표시.
  외부 3D 라이브러리 없이 Canvas 로 그림 (오프라인 동작)

### Changed
- 2D·3D Replay: 날짜 선택 없이 시뮬레이션 전체 기간을 연속 재생 (슬라이더에 날짜 눈금 `D1(월)` …)
- 주문은 온라인 접수 -> `Order Desk` 방 제거. `LOCATIONS` 의 Order Reception · Job Assignment · Batch Formation 을
  `Print Room` 으로 변경 (KPI 영향 없음, 이벤트 로그 location 열만 변경)

## v0.1.0 - 2026.10.01

### Added
- 주문 속성 [명세서 4절]
  - `Order.required_process`: 필요한 후공정. 기본 = 전체, 서포트 제거·표면처리만 생략 가능. CSV 선택 열 `required_process`
  - `Order.estimated_build_time`: 부품 높이로 계산한 단독 출력 예상시간
  - `Order.current_process`, `Order.current_state`: 현재 공정·상태
  - `order_summary.csv`에 위 항목과 `product_id` 열 추가
- KPI [명세서 12절]: 처리량, Tardiness, WIP(Little 법칙 포함), 프린터·세척·UV·인력별 대기시간·대기열 길이
- 작업자 개인 ID (`JA1..`, `PP1..`, `QI1..`, `PK1..`): 이벤트에 누가 했는지 기록, 개인별 가동률 [명세서 1·10절]
- 장비 상태 6종 (Idle / Setup / Running / Waiting / Down / Maintenance): 상태 전환 이벤트, 상태별 시간 KPI.
  프린터 출력 = 셋업 + 층 출력 분리, 고장(`DOWN`)과 PM(`MAINTENANCE`) 구분 [명세서 11절]
- 이벤트 로그 권장 형식: `sim_time, order_id, entity_type, entity_id, event, process, location, state`
  (+ `resource, detail`). `parameters.LOCATIONS`는 가정 방 이름 [명세서 8.1·10절]
- OME 시각 조회: `state_at(res, t)`, `main.py --at "Day 3 14:25"` (주문 위치·WIP·설비 상태·작업자·대기 수·레진) [명세서 1·15·18절]
- 주문 추적: `main.py --trace O001` [명세서 14절 Level 2]
- 불변식 검사 `check(res)`: 용량·근무시간·주문 보존·작업자 작업 겹침·공정 순서·이동 순서 [명세서 14절 Level 3]
- 프린터 0대 허용 (생산량 0, 오류 없음) [명세서 14절 Level 5]
- 프린터 대기열 규칙 `URGENT_FIRST` 추가, 규칙은 `src/scheduler/dispatch.py`로 분리 [명세서 6절]
- 긴급 전용 배치 설정 `URGENT_BATCH_MAX_WAIT_TIME` (기본값 `None` = 혼합 배치). 실험 결과 기본값 유지 권장 (GUIDE §6)
- 실험 프리셋 `main.py --preset` (`Rush Order` = Normal + 긴급 30%)
- `bottleneck(res)`, 일별 표 `daily_summary.csv`, 반복별 결과 `replications_<시나리오>.csv`
- `main.py` 옵션: `--keep-events`, `--weeks`, `--reps`

### Changed
- 인력 자원: 역할 단위 대기열 + 개인 ID. 빈 사람 중 번호가 가장 작은 사람에게 배정 (KPI 불변) [명세서 1·10절]
- 이벤트 로그 열 순서·이름을 권장 형식으로 변경 [명세서 10절]
- `on_time_*`: 종료 시 미완료인데 납기가 지난 주문을 지연으로 셈
- 장비 상태: 세척·UV 적재·인출이 점심·퇴근에 걸려 멈춘 시간을 Setup이 아니라 Waiting으로 집계 [명세서 11절]

### Fixed
- `kpis()`에서 빠졌던 리드타임 KPI(`lead_work_h_*`, `lead_calendar_h_*` 등) 복원
- 처리량·일별 표에서 종료 시각에 완료된 마지막 주문이 빠지던 문제
- 주문 0건일 때 `kpis()`의 `ZeroDivisionError`

### Tests
- `test_order_model.py`: 주문 속성 [명세서 4절]
- `test_simple_case.py`: 명세서 예시 손계산(프린터 1대·주문 2개), 주문 1건 이벤트 39개 = 손계산 [명세서 14절 Level 2·4]
- `test_invariants.py`: 설정 12종에서 위반 0건, 조작한 결과 검출 [Level 3]
- `test_kpi_events.py`: KPI 손계산, Little 법칙, 이벤트 형식 [명세서 10·12절]
- `test_workers.py`: 작업자 ID·배정·작업 겹침 검출 [Level 3]
- `test_machine_states.py`: 장비 상태 구간·고장·PM [명세서 11절]
- `test_state_query.py`: 시각 조회 결과를 시뮬레이션 기록과 대조 [Level 2, 18절]
- `test_scheduling.py`: FCFS/SPT/EDD/URGENT_FIRST 출력 순서 = 손계산
- `test_urgent_batch.py`, `test_scenarios.py`: 긴급 배치·프리셋
- `test_extreme.py`: 수요 0, 자원 무한 → 대기 0, 과부하 → WIP 누적, 프린터 0대 → 완료 0 [명세서 14절 Level 5]

## v0.0.3 — 2026.09.30
### Added
- KPI: `throughput_per_week`, `tardiness_work_h_mean/total`, `wip_mean/max/little`,
  `printer_queue_mean/max`, `printer_wait_h_mean/p95`
- 프린터 대기열 규칙 `URGENT_FIRST` (긴급 부품이 든 배치 먼저, 같은 등급은 FCFS), `Batch.has_urgent`.
  현재 가정값에서는 배치 대부분에 긴급 부품이 섞여 FCFS와 결과 동일 (Rush Order seed 42 확인)
- 설정 `URGENT_BATCH_MAX_WAIT_TIME` (기본값 `None` = 기존 혼합 배치, `config.py` `DEFAULTS`): 분포를 주면 긴급 부품을
  긴급 전용 배치로 모으고 이 대기 한도를 적용. `Batch.urgent`. **실험 결과 기본값 `None` 유지 권장** (GUIDE §6 참고)
- `src/experiments/scenarios.py` + `main.py --preset`: 실험 프리셋. `Rush Order` = Normal λ + 긴급 비율 30% (가정값)
- `src/validation/invariants.py`: `check(res)` 불변식 검사 (용량·근무시간·배치·주문 보존·정비 중 작업·이벤트 순서)
- `bottleneck(res)`, `daily_table(res)` + `daily_summary.csv` (random 모드)
- `main.py`: `--keep-events`, `--weeks`, `--reps` 반복별 결과 CSV(`replications_<시나리오>.csv`),
  옵션 조합 검사(종료코드 2)
- 이벤트: `PRINTER_QUEUE_ENTER`, `WASHING_QUEUE_ENTER`, `UV_CURING_QUEUE_ENTER`,
  `MAINTENANCE_START/END`, `CLEANING_START/END`
- `src/__init__.py`: `__version__ = "0.1.0"` (버전 표기)
- `--reps` 요약표(`main.py` `KEY_KPIS`)에 `throughput_per_week`, `wip_mean`, `printer_queue_mean`,
  `printer_wait_h_mean`, `tardiness_work_h_mean` 추가

### Changed
- 프린터 대기열 규칙을 `src/scheduler/dispatch.py`(`RULES`)로 분리 — `SimConfig`의 허용 규칙도 여기서 읽음
- `on_time_*`: 종료 시 미완료인데 납기가 지난 주문을 지연으로 셈
- 사람 작업 `*_START`(검사·포장 포함)를 근무시간 시작 시각에 기록 — KPI 수치는 변화 없음
  (csv 샘플 결과 이전과 동일 확인)
- 사람 작업 `*_START`의 `detail` `wait=`에 근무시간 대기까지 포함 (이전: 자원 대기만)
- `--weeks N` 지정 시 `WARMUP_TIME = 0`, `SIMULATION_TIME = N×168` — KPI에 초기 빈 공장 상태가 섞임 (조회·Replay용)
- `--preset` 사용 시 반복 결과 파일명·요약표 제목을 프리셋 이름으로 표기 (`replications_Rush_Order.csv`)
- `BATCH_OPENED` 이벤트 `detail`에 긴급 전용 배치면 `urgent` 표시
- `.gitignore`에 `data/private/` 추가

### Fixed
- `kpis()`에서 빠졌던 `lead_work_h_*`, `lead_work_rework_h_*`, `lead_calendar_h_*` 복원
- `kpi.py` 들여쓰기 오류, `simulation.py` 클래스 본문의 잘못된 코드 제거
- `throughput_per_week`, `daily_table`: 종료 시각에 완료된 주문 포함 (csv 모드에서 마지막 주문 1건이 빠지던 문제)
- 주문 0건(측정 구간 길이 0)일 때 `kpis()`의 `ZeroDivisionError` -> `wip_*`, `printer_queue_*` 는 NaN

### Documentation
- README: 현재 버전·CHANGELOG 링크 추가, 파라미터 표기를 "최종 확정값" -> **"가정값(인터뷰 확인 전)"**으로 정정,
  새 옵션(`--weeks`, `--keep-events`, `--preset`) 예시·결과 파일·옵션 조합 오류 안내, `--reps` 소요시간(8코어 약 1분 · 4코어 약 8분)
- GUIDE: `scheduler/dispatch.py`, `experiments/scenarios.py`, `validation/invariants.py` 설명, 새 KPI 표·출력 파일 표,
  이벤트 로그 규칙, 새 테스트 파일 표 추가
- GUIDE §6: 긴급 전용 배치 실험 결과표 (2026-09-28, Rush Order 긴급 30%, 워밍업 5주 + 측정 20주, 시드 3개 평균)
  — 혼합 배치(기본값 `None`)가 납기 준수율 86.6%로 가장 좋음. 긴급 준수율 한계(약 57%)는 긴급 납기 여유 < 평균 리드타임에서 옴
- GUIDE: `printer_rho` 79.9%를 캘리브레이션 확인값으로 표기

### Tests
- `tests/test_kpi_events.py`: 계단함수 손계산, KPI 숫자 형식, Little 법칙, 미완료 지연 판정, Tardiness,
  병목, 일별 표 합계, QUEUE_ENTER→START 순서, 정비·세척 START/END 짝, 사람 작업 START 근무시간, 옵션 조합 종료코드 2
- `tests/test_scheduling.py`: 프린터 1대에 배치 3개가 대기할 때 FCFS/SPT/EDD/URGENT_FIRST 출력 순서 = 손계산 정답
- `tests/test_invariants.py`: 설정 11종 + 가정값(csv·random 2주)에서 불변식 위반 0건, 조작한 결과 5종 검출
- `tests/test_urgent_batch.py`: 기본값 혼합 유지, 긴급·일반 분리, 긴급 대기 한도, 긴급 리드타임 단축(고정 설정), 재출력 부품도 긴급 배치
- `tests/test_scenarios.py`: 프리셋 설정 유효성, 긴급 비율만 바꾸면 도착 패턴 동일, `--preset` 옵션 오류 종료코드 2
- `tests/test_extreme.py` (Level 5 극한 조건): 수요 0, 주문 1건 리드타임 = 처리시간 합(46.5h), 자원 무한 -> 대기 0,
  과부하 150% -> WIP 누적, 불량 99% -> SHORT, 불량 50% + 재출력 -> 전부 완료, 용량 0·불량률 1 설정 거부

## v0.0.2 — 2026.09.28
### Added
- 가정값 로그 기반 VPP 공정 시뮬레이션 모델 (`src/model/simulation.py`)
  - Order Reception → Job Assignment → 배치 형성 → VPP Build → Part Removal → Washing → UV Curing → Support Removal → Surface Treatment → Inspection → Packaging
  - 배치 형성: 빌드플레이트 면적 70% 도달 또는 1근무일 대기 시 확정, 출력시간은 배치 내 최대 높이로 계산
  - 불량 4% 재출력, 설비 고장·계획예방정비(PM), 공정 간 이동시간, 근무 캘린더(주 40h) + 프린터 무인운전
- 주문·부품·배치 엔티티 (`src/entities/`), 설비·인력 자원 (`src/resources/`)
- 가정값 파라미터 (`config/parameters.py`) — 시나리오 Normal / High Demand / Stress
- KPI 계산(가동률, 프린터 부하율, 리드타임, 납기 준수, 레진 소모) 및 결과 CSV 저장
- 30회 독립 반복 실행(95% 신뢰구간), 프린터 유효 처리용량 측정
- 실행 진입점 `main.py`, 샘플 주문 `data/sample_orders.csv` (10건)
- 테스트 50개 (`tests/`)

### Changed
- README: 실행 방법 작성
- requirements: numpy, pytest 추가

### Notes
- 가정값 로그 대비 조정: 배치 최장 대기 1근무일(8h), 불량 재출력은 같은 형상, Build Preparation 시간 0, Stress = 프린터 부하율 97% (λ 764.5건/주)
- 검증: 30회 반복 결과가 가정값 로그 최종값과 일치 (Normal 기준 프린터 부하율 79.9%, 인력 가동률 JA 57.7% · 후공정 50.4% · 검사 55.6%)
- 모든 값은 가정값 — 기업 인터뷰 후 갱신 예정

## v0.0.1 — 2026.09.17
### Added
- Repository 초기 구조 생성 (src, dashboard, replay, tests, docs 등)
- README 작성
