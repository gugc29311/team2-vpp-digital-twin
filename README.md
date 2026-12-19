# Team 2 VPP Digital Twin

㈜링크솔루션 SLA 출력 공정(VPP)의 SimPy 디지털 트윈. 캡스톤디자인 Team 2.
현재 **v0.9.1** ([CHANGELOG.md](CHANGELOG.md)). 공정 값은 모두 가정값이다 (`config/parameters.py`, 인터뷰 확인 필요는 ⚠️).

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
python -m streamlit run dashboard/mes_app.py --theme.base light --theme.primaryColor "#137A79"  # MES 콘솔

python -m pytest                                 # 로직 테스트
python -m pytest -m slow                         # 가정값 회귀 테스트
```

실험은 `python -m src.experiments.<이름>`: `calibrate` (λ · 용량 재보정), `batch_wait` (판 확정 대기), `staffing` (인원),
`urgent` (긴급 규칙), `night` (밤 · 주말), `queue_limits` (큐 상한), `recommended` (프리셋 비교),
`sensitivity` (추정값 ±30% · 충전률), `stability` (워밍업), `validity` (공개 자료 대조),
`report_figures` (MES 콘솔 KPIs 화면의 보고서 숫자: 시나리오 · 프리셋별 30회 평균 ± 95% CI → `dashboard/assets/report_figures.json`, 가정값을 바꾸면 다시 실행).
메모리가 부족하면 `--jobs 2`. 결과는 `outputs/` (git 에 올리지 않음).

## MES 콘솔

`dashboard/mes_app.py`. 맨 위에 실행 조건 · 종료 시각, 메뉴 Status · Orders · Schedule · Equipment · KPIs · Compare · Run · Plates.

- **화면 = 모델**: 실행은 보고서와 같은 워밍업 5주 뒤 1–4주를 보여 준다(빈 공장에서 시작하지 않음, 날짜는 처음부터 세서 Day 36 부터).
  모든 화면의 납기 준수율 · 리드타임(근무시간) · 부하율 · 바쁨 % 는 `src/analysis/kpi.py` 와 같은 정의이고, KPIs 화면에 이 실행과
  보고서 숫자(30회 × 100주 평균 ± 95% CI, Stress 는 300주)를 나란히 보여 준다. 몇 주짜리 1회 실행은 표본 하나라 결론은 보고서 숫자로.
- **Compare**: 조건을 바꿔 바로 비교. What-if(시나리오 · 프리셋을 지금 실행과 같은 기간 · 시드로 실행), 실행 기록의 두 실행을
  나란히(설정 차이, KPI 차이 B − A 와 좋아짐 / 나빠짐, 단계별 시간 · 자원 그래프), 같은 시드로 5–30회 반복해 차이의 95% 신뢰구간
  (0 을 포함하지 않으면 'clear' = 설정 때문인 차이), 보고서 숫자(30회 × 100주)의 두 시나리오 비교(CI 가 겹치는지).
- **내보내기**: KPIs 화면 아래 'Export results' 에서 Excel(.xlsx) · CSV(.zip). 시트 = 실행 조건과 쓴 설정값 전부, KPI 전체,
  보고서 숫자 비교, 주문 · 판 · 자원 · 주문 단계 · 일별 · 설비 상태 구간 · 이벤트 로그 전체 · 실행 기록 (워밍업 전 행은 표시).
  Compare 화면의 비교 표도 같은 방식으로. Excel 은 `openpyxl` 필요 (`requirements.txt`).
- **Status**: 가운데 3D 공장(three.js) / 2D 평면도, 왼쪽 성과 · 공정 흐름, 오른쪽 조치 필요 알람 · 납기 임박 · 이벤트,
  아래 설비 상태 줄 · 재생 · 타임라인. 모든 패널이 같은 재생 시각을 따른다.
- **3D 위 창**: Orders(주문 장부 + 주문별 공정 진행 · 부품 3D), Schedule(설비 · 사람 간트), Equipment(설비 · 작업자 카드),
  Plates(판 목록 + 판 3D · 층 슬라이더 · 층 단면). 재생 중에도 열 수 있다.
- **부품 모양**: 부품 종류 6종을 주문 크기에 맞춘 간단한 모양으로 그린다(CAD 파일 없음). 판 위 배치는 모델의 배치 계산과 같고,
  3D 공장 프린터 창 안에서는 출력 중인 판이 레진 속에서 쌓이고, 세척기 · UV 경화기 창 안에는 처리 중인 판의 부품이 보인다.
  모양은 설명용 근사이고 크기 · 배치 · 층 수만 모델 값이다 (화면에도 표시).
- **설비 모형**: SL-600 은 공식 외형 치수와 `dashboard/assets/photos` 공개 사진 비율로 만들었다(윗면 둥근 띠, 검은 앞판과 출력실 창,
  조작 버튼 · 비상정지, 세로 표시등 = 상태, 옆 점검문, 모니터 · 키보드 받침). SL-1600 · 2300 은 사진 비율 + 추정 치수.
  세척기 · UV 경화기는 공개 자료가 없어 기본 모형이다. 시뮬레이션은 레진 출력 셀 1개(지붕 이름판이 있는 P1 · P2 · WASH1 · UV1)만 하고,
  나머지 장비는 모두 실물 모형에 표시등을 끈 상태로 보여 준다(FDM · MBJ · CNC · 로봇 셀 · 측정기 · 부스 · 서버 랙 · 책상 등, 모양은
  장비 종류의 일반적인 형태, 크기는 `layout.json`). 3D 디자인실 큰 화면에는 재생 시각의 셀 현황이 나온다.
- **3D 조작**: 드래그 = 이동, 오른쪽 드래그 = 회전, 휠 = 커서 쪽 확대, 두 번 클릭 = 설비 앞으로, 방 버튼 · Tour · Labels / Walls / Flow.
  판 · 부품 3D(Plates 창 · 주문 상세)는 물체를 돌려 보는 화면이라 드래그 = 회전, 오른쪽 드래그 = 이동.
- 색: 정상은 회색, 이상만 색(고장 빨강 · 작업자 필요 주황 · 점검 파랑). 글꼴 Inter(OFL)와 three.js(MIT)는 `dashboard/assets` 에 넣어 인터넷 없이 동작.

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
| 불량 · 고장 | 출력 실패 3%, 검사 불량 4% (재출력), 프린터 MTBF 250h · 4주 PM (수리 · PM은 정비 인력) |

## 결과 (Normal 30회 × 100주)

납기 준수 67%, 긴급 36%, 리드타임 평균 42 근무h. 병목은 프린터(부하율 80%)이고 후공정 작업자는 25% 라 인원을 바꿔도 결과가 같다.

- **판 확정 대기**: 판을 더 채우려고 기다리면 손해. 8h 기다리면 납기 67 → 60% → 기다리지 않음.
- **밤 · 주말**: 프린터 1대가 주 약 28h 를 판을 올릴 사람이 없어 논다 (대부분 주말). 토요일 근무 시 납기 67 → 82%.
- **긴급**: 판이 확정될 때까지 가장 오래 기다린다. 긴급 판을 먼저 출력(URGENT_FIRST)하면 전체 납기는 평균적으로 그대로(기본 +0.2%p, 추정값에 따라 −4%p–+5%p)이고 긴급 36 → 45%.
- **검토**: 근거가 약한 값 10개를 하나씩, 또는 한꺼번에(30조합) ±30% 바꿔도 병목 · T = 0 · 인원 결론이 유지되고 긴급 먼저는 긴급을 늘 올린다.
  후공정 작업시간이 2배면 납기 −12%p, 3배면 후공정도 병목. 링크 카탈로그 출력 속도면 같은 바쁨에서 주문 2.2배, 후공정 54%이고
  T = 0 은 그대로 낫지만 긴급 먼저는 전체 납기를 약 4%p 잃는다. 건조(기본 30분)를 빼거나 2시간으로, 모델에 없는 레진 보충 · 눕혀 출력을
  넣거나 정비 인력을 0 · 2명으로 해도 결론은 같다 (`sensitivity`). 출력 속도 121 g/h 는 공개 범위 안 (`validity`).
- **운반 · 복도 · 주문 수량** (v0.9.0, `python -m src.experiments.transport`, 30회 x 100주): AMR 1대 · 속도 0.3 m/s · 배터리 충전(AMR 1대, 배터리 2h, 완충 6h까지) ·
  복도 혼잡(칸당 1명)을 따로 또는 한꺼번에 넣어도 납기는 기본과 ±1%p 안(CI ±3%p)이고 AMR 호출 대기는 평균 3분 이하라 결론이 같다.
  주문 1건에 부품 1~4개(같은 부품 수)면 납기 67 → 47%: 주문은 모든 부품이 끝나야 끝나는데 납기 여유는 수량과 상관없이 같다고 가정했기 때문이다.
  추가 부품 1개당 납기 여유를 근무시간 8 · 16 · 32 h 늘리면(v0.9.1, `DUE_DATE_SLACK_PER_EXTRA_PART_H`) Normal 은 57 · 65 · 76%, High Demand 는 34 · 41 · 51% 로 올라간다 (CI ±3.4~6.8%p).
  부품 수가 많은 주문의 납기를 어떻게 정하는지가 인터뷰 핵심 질문이다.
- **한계**: Stress 는 정상상태까지 약 160주가 걸려 100주 결과가 실제보다 덜 붐빈다. 비교용으로만 쓴다 (`stability`, 300주).
- **한계**: 충전률(층마다 굳히는 비율) 0.32 는 유효 스캔 속도와 함께 공개 g/h 에 맞춘 값이다. 대형 껍데기 부품은 더 낮을 수 있는데,
  0.2 까지는 결론이 같고 약 0.1 아래면 후공정이 프린터만큼 바빠져 인원 결론이 바뀐다 (`sensitivity --factors fill`).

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

긴급끼리 판은 일반 주문이 손해, With Limits 는 Stress 에서 긴급이 접수 줄(도착 순서)에 묶여 Recommended 에 넣지 않았다.
토요일 근무 · 잔업은 공장 운영 결정이라 비교용 (기본은 퇴근 직전이면 다음 날 아침에 셋업).

## 값 바꾸기

`parameters.py` 대신 `SimConfig.replace` 로 덮어쓴다. 시간 값은 `("tri", 2, 5, 12, "min")` 처럼 분포 + 단위.

```python
from src.model.config import SimConfig
from src.model.simulation import VPPSimulation
from src.analysis.kpi import kpis

cfg = SimConfig.from_parameters().replace(ORDER_SOURCE="random", SCENARIO="High Demand", VPP_PRINTER_COUNT=3)
print(kpis(VPPSimulation(cfg, keep_events=False).run()))
```

프린터 대수만 바꾸면 부하율 ρ 의 분모는 대수에 비례해 자동으로 맞춘다. 그 밖의 가정값을 바꾸면 `calibrate` 로 λ · 용량을 다시 맞추고 `tests/test_regression.py` 범위를 갱신한다.

## 폴더

```
config/             가정값
src/model/          시뮬레이션 · 설정 · 주문 생성
src/entities/       주문 · 부품 · 판      src/resources/  설비 · 작업자
src/scheduler/      프린터 순서 규칙      src/analysis/   KPI · 용량
src/experiments/    실험 · 프리셋 (transport = 운반 · 복도 · 수량)         src/validation/ 교차 검증
dashboard/          대시보드 · MES 콘솔 (3D: replay3d_gl.py = three.js, replay3d.py = Classic)
tests/ · docs/      테스트 · 검증과 가정값 문서
```

주문 CSV: `order_id, product_id, arrival_time, quantity, material, due_date, priority` (선택 `area_mm2, height_mm, required_process`).
