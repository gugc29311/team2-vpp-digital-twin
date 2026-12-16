# Changelog

## v0.8.2 - 2026.12.17

3D 공장 설비를 모두 실물 모형으로 (SL 프린터는 공개 사진 비율), 3D 디자인실 큰 화면에 셀 현황. 모델 · 설정 · 결과 숫자는 그대로.

### Changed
- LINK SL-600 모형을 공식 외형 치수(1,250 × 1,335 × 2,000 mm)와 저장소의 공개 제품 사진(`dashboard/assets/photos/sl600_*`)
  비율로 다시 만듦: 앞뒤가 둥근 흰 윗띠, 검은 앞판과 어두운 출력실 창(안의 판 · 레진 통은 v0.8.1 그대로 보임),
  왼쪽 조작 칸(버튼 2개 · 비상정지), 세로 표시등, 흰 아래판, 검은 받침 · 바퀴 · 수평 발, 오른쪽 점검문(경첩 · 손잡이),
  윗면 손잡이 4개, 왼쪽 회전 팔의 모니터 · 키보드 받침. 위 신호등은 실제 장비에 없어 뺌
- 세로 표시등(실제 장비의 청록 막대 자리)이 설비 상태를 보여 줌: 정상은 회색 농도, 고장 빨강 · Blocked 주황 · 점검 파랑 깜빡임
- SL-1600 (긴 몸체, 앞 4칸, 어두운 창 띠 + 아래 가로 표시등, 조작 화면, 회색 옆 모듈 문 4개) · SL-2300 (가운데 출력 모듈 + 2단 덮개,
  양옆 점검 탑 손잡이 홈, 검은 받침) 도 사진 비율로. 두 기종은 공식 외형 치수가 없어 `layout.json` 추정 치수 그대로
- 모델에 없는 VPP 장비(나머지 SL-600 · 1600 · 2300, 세척기 · UV 경화기)도 반투명 대신 같은 모형으로 그리고 꺼진 상태로 표시
  (표시등 꺼짐 · 지붕 이름판 없음 · 툴팁 'Not in model'). 시뮬레이션 범위(레진 출력 셀 1개 = 프린터 2대 · 세척기 · UV 각 1대)와
  결과 숫자는 그대로
- 나머지 공장 장비도 반투명 상자 대신 실물 모형으로 (크기는 `layout.json`, 모양은 각 장비 종류의 일반적인 형태):
  FDM 프린터(재료 캐비닛 위 유리문 출력실 · 베드 · 헤드), MBJ · PBF 프린터(글러브 포트 문 · 조작 기둥 · 필터 유닛),
  CNC(미닫이 문 · 조작반 · 칩 통), 로봇 후가공 셀(투명 안전 펜스 · 6축 로봇 팔 · 지그 테이블), 3차원 측정기(화강암 정반 · 브리지 · 프로브),
  서포트 제거 부스(타공 작업대 · 후드 조명 · 배기 덕트, 열린 쪽이 작업자 쪽), 검사대(확대경 팔 · 모니터), 작업대 · 포장대,
  팔레트(나무 팔레트 · 상자 · 랩), 지게차, 배송 트럭, 서버 랙(서버 · 표시등), 책상(모니터 2대 · 키보드 · 의자 · PC), 회의 테이블 의자.
  모델 밖 장비는 모두 꺼진 상태(표시등 꺼짐 · 툴팁 'Not in model')
- 화면이 있는 장비: 3D 디자인실 큰 화면 = 재생 시각을 따라가는 셀 현황(WIP · 완료 · 지연, 설비 상태, 방별 대기열),
  3D 디자인실 모니터 = CAD 화면, MES 실 모니터 = MES 화면
- layout.json 에 없는 시뮬레이션 프린터의 기본 크기를 SL-600 치수로 (예전 1,900 × 1,750 × 2,600)

### Docs
- README: 버전 v0.8.2, 'MES 콘솔' 절 제목에서 버전 표기를 빼고(버전은 맨 위 한 곳), 설비 모형 근거(SL-600 공식 치수 · 공개 사진,
  SL-1600 · 2300 추정 치수, 그 밖의 장비는 종류별 일반 형태 + `layout.json` 크기), 모델 범위(이름판 있는 4대만 시뮬레이션), 큰 화면 설명
- `replay3d_gl.py` 맨 위 설명(② 설비 · 화면 텍스처), `mes_app.py` 화면 설명(이름판 있는 설비만 시뮬레이션, 나머지는 꺼진 상태, 큰 화면)
- `docs/VPP_검증_문서.md`: 본문의 버전 표기를 빼고, 3D 에서 모델 설비(이름판 4대)와 배치 표시용 모형 구분 한 줄
- `outputs` 근거표 정리본 13절(git 밖)

### Tests
- `test_sla_models_follow_photos`, `test_factory_equipment_models_solid` (layout.json 장비 종류마다 모형, 반투명 없음, 화면 텍스처)

## v0.8.1 - 2026.12.17

부품 모양 · 빌드 플레이트 · 층 단면 미리보기. 모델 · 설정 · 결과 숫자는 그대로.

### Added
- 현황 화면 4번째 창 `Plates` (3D 위 버튼, 재생 시각을 따라감): 확정된 판 목록(레진 · 프린터 · 부품 수 · 채움률 · 높이 · 층 수 ·
  시작 · 끝 · 상태, 검색 · 전체 / 출력 중 / 대기 / 완료 탭). 판을 누르면 오른쪽에
  판 3D(부품이 모델과 같은 배치로 놓이고, 지금 층까지만 쌓인 모습 + 지금 층 테두리, 아직 안 쌓인 부분은 옅게),
  층 슬라이더(`follow replay` = 재생 시각을 따라감, 끄면 손으로 층 이동), 층 단면(레이저가 그 층에서 그리는 부품 테두리를
  판 위에서 본 그림), 판 위 부품 목록(누르면 강조, `Order ›` = 그 주문). 판 3D: 드래그 = 회전, 오른쪽 드래그 = 이동,
  휠 = 확대, 두 번 클릭 = 전체, 부품 클릭 = 강조
- 부품 모양 6종 (부품 종류 · 주문 크기로 그림, CAD 파일 없음): 램프 렌즈 = 테두리 있는 돔, 내장 트림 = 휘어진 패널,
  외장 트림 = 미러 캡(1/4 타원 껍데기), 하우징 시제품 = 속이 빈 상자 + 나사 기둥, 디자인 목업 = 둥근 몸체 + 버튼,
  소형 부품 = 구멍 있는 L 브래킷. 판 위 서포트 6 mm (화면용, 출력시간 계산에는 안 씀). 레진마다 색(Clear 는 반투명)
- 주문 상세(Orders 창)에 그 주문 부품 3D (크기 · 층 수 · 출력 중이면 지금 층) 와 `Plate ›` 버튼 (Plates 창에서 그 판 · 부품 강조)
- 3D 공장: 프린터 앞 창 안에 출력실(레진 통 · 플랫폼). 출력 중에는 플랫폼이 레진 속으로 내려가며 부품이 쌓이고
  (위에서 레이저로 굳히는 SLA 방식: 새 층은 늘 레진 표면), 레이저 점이 움직임. 출력이 끝나 꺼내기를 기다리는 판은 레진 위로 올라옴.
  세척기 · UV 경화기도 둥근 문 창 안이 비어 있는 모형으로 바꿔, 지금 세척 · 경화 중인 판의 부품이 받침대 위에 보임(UV 받침대는 회전)
- 부품 미리보기 아래 근거 표시: 모양은 부품 종류로 그린 설명용 근사, 크기 · 판 위 배치 · 층 수는 모델 값
- Equipment 창 프린터 카드에 지금 층 / 전체 층
- `mes_data.plates_payload` (`views_payload` 에 포함): 판별 부품 배치(모델과 같은 `plate_layout` 계산) · 층 수 ·
  출력 시작 · 끝, 주문별 부품 종류 · 가로 · 세로 · 높이

### Changed
- 3D 오른쪽 위 버튼 이름을 짧게 (`Home` · `Top` · `Rotate` · `Tour`): 창 버튼 4개와 겹치지 않게
- 3D 세척기 · UV 경화기 모형: 둥근 문 창 뒤가 비어 있는 모양(창 테두리는 고리), 작동 중에는 안쪽 벽이 켜짐

### Docs
- README: 버전 v0.8.1, 'MES 콘솔' 절에 Plates 창 · 부품 모양(설명용 근사, 크기 · 배치 · 층 수는 모델 값) · 판 3D 조작
- 검증 문서: Plates 창 판 배치 · 층 수가 모델 계산과 같다는 확인 방법
- `mes_app.py` 화면 설명(Display options) · 맨 위 설명, `mes_console.py` · `mes_data.py` · `replay3d_gl.py` 맨 위 설명에 v0.8.1 기능

### Tests
- `test_mes_dashboard`: 판 데이터가 실행 결과와 맞음(확정된 판마다 1개, 레진 · 프린터 · 부품 수, 층 수 식,
  부품이 판 안에 겹침 없이, 가로 × 세로 = 부품 면적), Plates 창 · 부품 미리보기 · 근거 표시 · 프린터 출력실 · 세척 · UV 안 판 코드와 부품 모양 6종 포함

## v0.8.0 - 2026.12.16

MES 콘솔 디자인 개편. 모델 · 설정 · 결과 숫자는 그대로.

### Changed
- 색 규칙 (Going Gray): 정상 상태는 회색 농도로만 (가동 진회색 · 셋업 회색 · 근무시간 밖 정지 연회색 · 대기 밝은 회색),
  색은 조치가 필요한 이상에만 (고장 빨강 `#C62828`, Blocked · 작업자 필요 · 대기 많음 주황 `#F2A900`, 점검 파랑 `#3B6FD8`).
  청록 `#137A79` 는 선택된 메뉴 · 버튼에만. 색 정의는 `dashboard/mes_console.py` 맨 위 (`MES_STATE_COLORS`, `CHART`, `PALETTE_3D`)
- 현황(Status) 화면을 직접 만든 HTML 한 장으로: 왼쪽 Performance(납기 · 긴급 납기 · 진행 중 · 평균 리드타임) + Process flow,
  가운데 3D / Plan 전환, 오른쪽 Needs attention(알람) · Due soon | Events 탭, 아래 설비 상태 줄 + 하루 이동 · 재생 · 속도(누를 때마다 바뀜) ·
  시계 · 타임라인. 테두리 없는 흰 카드 · 옅은 그림자, 버튼은 아이콘으로. 3D engine · 프레임 간격 · 화면 설명은
  아래 `Display options` 칸으로 옮김
- 맨 위 줄: 브랜드 · 실행 조건(시나리오 · 기간 · seed · 규칙 · λ · 주문 · 판 · 병목을 칸마다 이름 위 · 값 아래로) ·
  가정값 표시 · 종료 시각. 메뉴는 아이콘 없는 밑줄 탭
- 글자 크기: 현황 화면 · 창 약 17%, 3D 이름표 15%, 다른 화면 12% 키움, 그래프 글씨 14 px.
  입력칸 이름 줄 간격 · 여백을 넓히고, 최소 · 최빈 · 최대 입력은 단위를 칸 이름 옆에 (`min (h)`)
- 글꼴: Inter(가변, 라틴 글자만, `dashboard/assets/fonts/Inter-latin-wght.woff2`, SIL OFL `Inter-OFL.txt`)를 페이지에 넣어
  어느 컴퓨터에서나 같은 글꼴. 그래프 · 표 · 입력칸도 흰 카드 모양으로 맞춤
- 다른 메뉴(Orders · Schedule · Equipment · KPIs · Plates) 그래프 · 카드 · 플레이트 그림을 같은 색 규칙으로.
  Equipment 카드는 작업자 필요 시 주황 테두리, 일정 간트는 일반 판 회색 · 긴급 판 진회색
- 이벤트 피드 분류: 고장 `down`, 점검 · 세척액 교체 `pm`, 검사 불합격 `fail` (예전 `alarm` · `late`)
- 실행 명령의 `--theme.primaryColor` 를 `#137A79` 로

### Added
- 알람 패널 (조치 필요): 설비 고장, 점검, 프린터 작업자 필요 · Blocked, 긴급 주문 납기 지남, 일반 주문 납기 지남,
  단계 대기 `QUEUE_ALERT` (10건) 이상. 시작 시각과 지속 시간을 보여 주고, 누르면 시작 시각으로 이동.
  타임라인에 고장 · 긴급 지연 · 대기 많음 · 점검 시작 시각 표시
- `console_frames` kpi 에 긴급 납기 준수율(완료분) · 지연 중 긴급 수 (kpi[6], kpi[7])
- Three.js(WebGL) 3D `dashboard/replay3d_gl.py`: 바닥 · 구역 판 · 조명(그림자), layout.json 장비 종류별 모형,
  시뮬레이션 설비는 앞면 LED 띠와 위 신호등으로 상태 표시(이상만 색 · 깜빡임), 모델 미포함 장비 반투명,
  작업자 · 주문 상자, 카메라(회전 · 확대 · 이동 · Home / Top / SLA zone / Auto-rotate) · 마우스 툴팁.
  `dashboard/assets/three.module.min.js` (three.js r170, MIT, `three.LICENSE.txt`) 를 HTML 에 넣어 인터넷 없이 동작.
  현황 화면에서 3D engine `WebGL` / `Classic` 선택 (Classic = 기존 `replay3d.py`)
- 현황 화면 창 3개 (3D 위 `Orders` · `Schedule` · `Equipment` 버튼, 재생 시각을 따라감, Esc 로 닫힘):
  주문 장부(받은 주문 · 상태 · 지금 단계, 검색 · 진행 중 / 지연 / 출하 탭, 행을 누르면 공정 진행 타임라인:
  단계마다 처리 시간 · 대기 시간, 판 채움 대기와 프린터 대기를 나눠 표시), 일정 간트(설비 상태 색 + 작업자 · AMR 작업,
  전체 / 프린터 / 세척·UV / 사람 필터, 지금 앞뒤 4일 보기, 이후 일정 포함 여부, 막대를 누르면 상세와 다음 작업),
  장비 월(설비 · 작업자 · AMR 카드: 상태, 지금 작업, 진행률, 끝나는 시각, 다음 예정, 지금까지 가동률. 누르면 그 행의 간트)
- `mes_data.views_payload`: 창 3개가 쓰는 데이터 (설비 상태 구간, 설비 · 사람 작업 구간, 주문별 단계 시작 · 끝 · 자원, 판 확정 시각)
- 3D: 아래 구역 버튼(누르면 그 방으로 카메라 이동), `Tour`(공정 순서대로 방 둘러보기), `Labels` · `Walls`(방 벽 1 m, 반투명) ·
  `Flow`(주문이 지나는 방 순서를 바닥에 점선 · 번호로) 켜기 / 끄기
- 2D 평면도: 휠 = 확대, 드래그 = 이동, 두 번 클릭 = 전체
- 3D 조작: 드래그 = 화면 이동(바닥을 잡고 끄는 느낌), 오른쪽 드래그 · Shift + 드래그 = 회전 · 기울기,
  휠 = 마우스가 가리키는 곳으로 부드럽게 확대(약 1 m 까지), 설비 · 작업자를 두 번 클릭하면 가까이 이동.
  시뮬레이션 설비 지붕에 이름판(이름 · 기종), 설비 앞면 세부(문 이음새 · 손잡이 · 통풍구 · 화면 · 위 점검 덮개)
- `replay3d.build_payload` / `replay3d_html` 의 `palette` 인자: MES 콘솔은 Going Gray 색, 기존 대시보드(`app.py`)는 기존 색 그대로

### Docs
- README: 버전 v0.8.0, 'MES 콘솔' 절(화면 구성 · 창 3개 · 3D 조작 · 색 · 내장 글꼴과 three.js)
- 검증 문서: 주문 1건 추적을 MES 콘솔 Orders 창에서 확인하는 방법
- `mes_app.py` · `mes_console.py` · `replay3d_gl.py` 맨 위 설명을 지금 화면에 맞춤

### Tests
- `test_mes_dashboard`: 긴급 kpi 두 값을 주문 목록에서 직접 센 값과 비교, 피드 분류마다 색, palette 없으면 기존 색
- `test_replay3d_gl`: three.js 파일 포함, 콘솔이 쓰는 재생 변수, WebGL / Classic 전환, 화면 글자 영어
- `test_mes_dashboard`: 글꼴 파일 · 라이선스 포함, 콘솔 · 화면 CSS 에 글꼴이 들어감
- `test_mes_dashboard`: 창 데이터가 실행 결과와 맞음(주문 순서 · 상태 구간 수 · 단계 순서 · 출하 주문은 포장까지), 창 · 3D 버튼 포함

## v0.7.5 - 2026.12.16

충전률(층마다 레이저로 굳히는 비율) 민감도 추가. 기본값 · λ · 결과 숫자는 그대로.

### Added
- `sensitivity` CHECKS `fill`: `SCAN_FILL_RATIO` 0.05 / 0.1 / 0.2 (기본 0.32 = `RESIN_FILL_RATIO` 평균).
  대형 부품은 두께 몇 mm 의 껍데기라 실제 비율이 기본값보다 낮을 수 있음 (범퍼 사례 역산 약 2%).
  다른 경우와 같이 값마다 λ 를 병목 부하율 80% 로 다시 맞춰 결론 4개를 확인

### Changed
- `parameters.py` 주석: 출력시간에는 `SCAN_FILL_RATIO ÷ SCAN_SPEED_MM_S` 만 쓰여서 0.32 는 유효 스캔 속도 3 m/s 와
  한 묶음으로 g/h 에 맞춘 값임을 적음. 비율을 낮추는 것은 유효 스캔 속도를 올리는 것과 출력시간이 같음

### Results (`python -m src.experiments.sensitivity --factors fill`, 10회 × 40주, 값마다 λ 재보정)
- 0.2: λ 12.3건/주(기준 8.6의 1.4배), 후공정 가동률 37%, 결론 4개 모두 유지
- 0.1: λ 25.1건/주, 프린터 79% · 후공정 72% 로 둘 다 바빠짐 → 납기 24%, 긴급 3%. 병목은 겨우 프린터, 인원 결론(C4) 깨짐
- 0.05: 병목이 후공정(79%)으로 바뀜, 프린터 59% → C1 · C4 깨짐
- 판 확정 대기 T = 0 최선(C2)과 Recommended 긴급 개선(C3)은 4경우 모두 유지 (긴급 +7–12%p)
- 정리: 충전률이 약 0.1 아래(유효 스캔 속도로는 약 10 m/s 위)면 후공정이 프린터만큼 바빠져 '인원은 병목 아님'이 성립하지 않음.
  0.2 까지는 결론이 그대로. 실제 부품의 벽 두께 · 속 채움 방식은 인터뷰 Q4

### Docs
- README 한계, `docs/VPP_검증_문서.md` 재확인 표에 충전률 줄.
  `outputs/` 근거표 · 정리본: 6절 충전률 결과, Printing time · 레진 소모 행, 3절 공개 자료 차이(범퍼 역산 약 2%), 인터뷰 Q4(벽 두께 · 속 채움 방식) (git 밖)

### Tests
- `test_v074_checks`: `fill` 경우 3개 확인

## v0.7.4 - 2026.12.16

모델 설정 최종 검토. 검토에서 찾은 한계(퇴근 직전 셋업, 프린터 대수에 따른 ρ 분모)를 고치고, 명세서에 있는 세척 후 건조 · 정비 인력 ·
세척액 사용량을 넣은 뒤 λ · 용량을 재보정하고 실험 결과 · 문서 숫자를 모두 다시 냄.

### Changed
- 출력 셋업 `SETUP_WITHIN_SHIFT = True`: 셋업은 지금 근무 구간(점심 전 · 퇴근 전) 안에 끝날 때만 시작하고,
  아니면 다음 구간 시작에 함. 예전에는 퇴근 직전에 시작한 셋업이 사람 없이 밤에 끝났음 (판의 약 14%).
  구간보다 긴 셋업은 그냥 시작. 고정 설정 테스트(`LOGIC` · `LEGACY_SMALL_PARTS`)는 셋업 담당자가 없어 영향 없음
- 재보정 (`python -m src.experiments.calibrate`, 프린터 ρ 80 / 92 / 97% 기준, 셋업 규칙 + 건조 30분 반영):
  λ 8.12 / 9.63 / 10.48 → **8.25 / 9.81 / 10.88** 건/주, 프린터 유효 처리용량 271.8 → **274.7** h/주.
  빈 공장 리드타임 근무 12.4h(중앙) · 29.1h(90%) → 납기 여유는 그대로.
  정비 인력을 넣은 뒤 다시 재도 λ 8.32 / 9.90 / 10.95 · 용량 274.7 로 차이가 0.1건/주 미만이라 값 유지
- `parameters.py`: 출처 번호 표기([n번] · [공통n] · [권장안])를 지움. 번호가 가리키던 가정값 로그 파일이 저장소에 없어서
  값마다의 출처 종류는 `outputs/` 근거표에 정리. 프린터 2대 = 회사 SLA 장비 44대 중 셀 1개로 줄인 가정임을,
  스캔 속도 3 m/s = g/h 에 맞춘 유효 속도(카탈로그 실사용 8 m/s)임을 주석에 적음
- 세척 후 건조 `DRYING_TIME` 추가, 기본 **30분** (Formlabs 후처리 안내: IPA 세척 뒤 최소 30분 건조 → 공개 최소값).
  세척이 끝나면 사람 · 설비 없이 그 시간만큼(밤에도) 기다렸다가 UV. 실제 건조 방식은 인터뷰 Q12.
  이벤트 로그에 `DRYING_START` / `DRYING_END` (공정 Washing)로 남고, 불변식 검사에 세척 → 건조 → UV 순서를 추가
  고정 설정 테스트(`LOGIC` · `LEGACY_SMALL_PARTS`)는 None(바로 UV)으로 고정
- 부하율 ρ 의 분모(유효용량)가 프린터 대수와 상관없이 2대 값으로 고정돼 있던 문제를 고침: `PRINTER_CAPACITY_MEASURED_PRINTERS = 2`
  (용량을 잰 대수)를 두고 `SimConfig.printer_capacity_h_per_week` 가 대수에 비례해 맞춤 (KPI · 대시보드 · `validity`).
  예전에는 대시보드에서 프린터를 늘려도 ρ 가 그대로라 계속 병목으로 보였음. 2대 기본 결과는 같음.
  `calibrate --printers N` 은 N대로 잰 용량과 대수를 함께 씀. 근무 달력(토요일 근무 등)은 맞추지 않으므로 그때 ρ 는 평일 기준
- 정비 인력 `MAINTENANCE_WORKER_COUNT = 1` (명세서 8절 Maintenance Personnel, ID `MT1`, 시작 위치 프린터실):
  고장 수리 · PM 을 이 사람이 설비로 걸어와서 함 (근무시간에만). 사람을 기다리는 동안에도 설비는 Down / Maintenance.
  이벤트 `EQUIPMENT_REPAIR_*` · `EQUIPMENT_PM_*` (대상 = 설비, 자원 = MT1), KPI `util_maintenance_workers`.
  수리 · PM 시간 표본은 예전과 같은 순서로 뽑음 (`EquipmentUnit.service` 의 `do`). 0 = 예전처럼 사람 없이 시간만.
  대시보드 작업자 설정 · MES Run(C Failures)에서 인원을 바꿀 수 있음. 고정 설정 테스트(`LOGIC` · `LEGACY_SMALL_PARTS`)는 0.
  안전관리자(Safety Manager)는 공정 작업이 없어 넣지 않음. 후처리 · 검사 장비는 작업자 수 이상 있다고 가정(작업자 시간 = 장비 점유)
- 세척액 1회 교체량 `CLEANING_LIQUID_VOLUME_L = 42` (Formlabs Form Wash L 탱크 42 L) → KPI `washing_liquid_L_per_week`
  (교체 횟수/주 × 교체량, 명세서 12절 Cleaning consumption). 동작은 그대로
- MES Run 프린터 대수 도움말을 ρ 가 대수에 맞춰진다는 설명으로 고침
- `recommended.run` 에 `extra_keys` (평균을 낼 KPI 추가), 비교 줄 `Rec+overtime_setup` (퇴근 직전 셋업은 잔업으로 마침 = 예전 규칙)
- "긴급 먼저(Recommended)는 전체 납기 손해 없음" 문구를 "평균적으로 그대로(기본 +0.2%p, 추정값에 따라 −4%p–+5%p)"로 바꿈
  (민감도에서 −3.7%p–+4.8%p가 나옴). README · `scenarios.py` 설명 · 근거표
- `tests/test_regression.py` 범위를 새 기본값에 맞춤 (판당 부품 1.4–1.9 · 출력시간 35–47h · 리드타임 32–56 근무h)

### Added
- `src/experiments/sensitivity.py`: 근거가 약한 값 10개(스캔 속도 · 리코팅 · 통 교체 · 셋업 · 출력 실패 · UV 시간 · 프린터 MTBF · 긴급 비율 ·
  후공정 작업시간(탈거 · 서포트 · 표면 · 검사 · 포장 한꺼번에) · 검사 불량률)를 하나씩 ±30%, 리코팅은 링크솔루션 공개 값 16.5 s,
  후공정 작업시간은 ×2 · ×3, 검사 불량률은 ×2 도 넣어, 프린터 부하율 80% 로 λ 를 다시 맞춘 뒤 결론 4개
  (병목 = 프린터 · T = 0 최선 · Recommended 가 나음 · 인원은 병목 아님)가 유지되는지 확인 → `outputs/sensitivity.csv`.
  기본 실행은 31경우 전부, `--factors` 는 일부만(`sensitivity_part.csv`). 링크 카탈로그 속도(스캔 8 m/s + 리코팅 16.5 s) 경우 포함.
  값 · 빠진 동작 확인(CHECKS): 건조 없음 · 2시간, 정비 인력 0명 · 2명, 레진 보충(판마다 15분 = 셋업 ×1.5), 부품을 눕혀 출력(높이 ×0.7 · 세로 ×1.3).
  `--combo N` 은 10개 값을 ±30% 안 무작위 배율로 한꺼번에 바꾼 조합 N개(시드 고정) → `sensitivity_combo.csv`
- `src/experiments/stability.py`: 워밍업 길이(빈 공장에서 5주 이동평균이 뒤쪽 평균의 95% 에 처음 닿는 주)와 그 차이가 측정 평균을
  바꾸는 정도(bias), 측정 구간 앞 · 뒤 절반 WIP 비교 → `outputs/stability.csv`. `--weeks 300` 으로 길게 확인
- `src/experiments/validity.py`: 출력 속도 g/h · 층당 시간(범퍼 사례 51 h / 4,701층) · 부하율 계산 검산 · 리틀의 법칙

### Results (30회 × 100주, 검토 실험은 각 줄에 적음)
- 새 기본값 Normal: 프린터 ρ 80%, 후공정 작업자 25%, 정비 인력 12%, 판당 1.6개 · 판 평균 출력 40h, 리드타임 42 근무h (달력 7.4일),
  납기 67.2%, 긴급 36.1% (v0.7.3: 74.5% · 43.5% — 퇴근 직전 셋업을 다음 날로 미루고, 건조 30분과 정비 인력을 기다리는 시간을 넣은 만큼 내려감).
  프린터 고장 정지 대당 주 4.3h · PM 1.6h, 세척액 주 0.11회 × 42 L = 4.6 L/주
- Recommended (`recommended`): 납기 전체 Normal 67.2 → 67.4%, Stress 16.0 → 16.0% / 긴급 36.1 → 45.3%, 4.5 → 8.4% /
  일반 70.7 → 69.9%, 17.3 → 16.9%. 전체 납기는 평균적으로 그대로(기본 +0.2%p, 추정값에 따라 −4%p–+5%p)이고 긴급이 좋아짐
- 긴급끼리 판 (비교용): 4h 긴급 50.6% · 34.1%, 바로 64.1% · 46.6%, 대신 일반 주문 Normal 약 5%p · Stress 약 9%p 손해.
  With Limits 상한: Normal 66.9% 로 거의 같고 Stress 10.9% (−5.1%p). 토요일 근무 + Recommended: 82.2% · 41.7%, 긴급 61.7% · 25.1%.
  퇴근 직전 셋업은 잔업 + Recommended: 71.6% · 21.5%, 긴급 50.2% · 11.4% (전체 납기가 Recommended 보다 Normal +4.2%p · Stress +5.5%p)
- 판 확정 대기 T (`batch_wait`): 납기 Normal 67.2 / 65.7 / 63.7 / 59.6 / 50.0% (T = 0 / 2 / 4 / 8 / 16h),
  Stress 16.0 / 15.7 / 15.0 / 13.1 / 12.4% (0–4h 는 오차 안에서 같음) → T = 0 유지
- 인원 비교 (`staffing`): 6개 구성 모두 Normal 67%, Stress 14–16% → 병목은 프린터.
  밤 · 주말 (`night`): 사람이 없어 판을 못 올리는 시간 프린터당 주 28h, 토요일 근무 시 납기 67 → 82%.
  큐 상한 (`queue_limits`, 10회 × 40주): With Limits 값(예비 판 1 · WIP 20 · 선반 8 · 8) 유지
- 타당성 (`validity`, 시드 3개 × 40주): 출력 속도 121 g/h (공개 75–220 g/h 안), 부하율 검산 계산 73.9% vs 관측 73.4%,
  리틀의 법칙 WIP 6.43 vs 6.40. 판 층당 77초로 링크 범퍼 사례(39초)와 같은 규모, 층당은 약 2배 느림
  (유효 스캔 속도를 공개 g/h 에 맞췄기 때문 — 링크 실제 속도를 쓰면 약 220 g/h 로 공개 범위 상한)
- 워밍업 · 정상상태 (`stability`, 30회): Normal WIP 는 105주 실행에서 측정 구간 앞 · 뒤 절반 8.8 · 8.7건(−2%) → 정상상태.
  필요한 워밍업은 10–11주지만 5주로 잰 평균과의 차이(bias)가 −0.4% 라 5주 유지.
  300주로 길게 돌리면 High Demand 는 약 20–30주 뒤 WIP 약 20–25건 안팎에서 더 늘지 않음 → 정상상태 (100주 결과 21.3건 ≈ 장기 22.4건).
  Stress 는 약 160주가 걸려 WIP 약 80–85건에서 멈춤 → 100주 결과(WIP 약 48건)는 실제보다 덜 붐빔, 비교용으로만 씀
- 민감도 (`sensitivity`, 하나씩 31경우 × 10회 × 40주 → `sensitivity.csv`): ±30% 안에서는 병목 = 프린터 · T = 0 최선 · 인원은 병목 아님이 모두 유지.
  Recommended 는 긴급이 모든 경우에 오르고(+6–16%p) 전체 납기는 −3.7%p에서 +4.8%p 사이
  (−1%p 밖 4경우: 스캔 −30% −2.2%p, 링크 카탈로그 −3.7%p, UV +30% −1.3%p, 후공정 +30% −1.5%p).
  후공정 작업시간 ×2 면 후공정 가동률 52% · 납기 63 → 51%(결론 유지), ×3 이면 76% 로 프린터(82%)와 함께 병목 · 납기 63 → 39%.
  검사 불량률 ×2(8%)는 병목 · T = 0 · 인원 결론 유지.
  건조를 빼거나 2시간으로, 레진 보충 판마다 15분, 정비 인력 0명 · 2명으로 해도 납기 60.4 · 62.4 · 61.3 · 65.7 · 65.2%
  (기준 63.2%, λ 재보정 흔들림 ±3%p 안) → 결론 유지.
  부품을 눕혀 출력하면 같은 바쁨에서 λ +10% · 후공정 37%, 병목 · T = 0 · 인원 결론 유지, Recommended 전체 +0.8%p.
  λ 를 가장 크게 바꾸는 값은 스캔 속도(±30%에 λ 6.1–10.4건/주).
  링크 카탈로그 속도(8 m/s · 리코팅 16.5 s): 같은 프린터 부하 80% 에서 λ 18.6건/주(2.2배), 후공정 가동률 54% → 병목 = 프린터 · T = 0
  (57.7 vs T 8h 53.2%) · 인원 결론 유지. Recommended 는 긴급 +8%p 지만 전체 −3.7%p 로 손해가 가장 큼.
  동시 변화 (`--combo 30`, 10개 값을 한꺼번에 ±30%): 병목 = 프린터 · T = 0 최선(T 8h 보다 +5–10%p) · 인원은 병목 아님 30 / 30.
  Recommended 는 긴급이 30 / 30 오르고(+5–14%p) 전체 납기는 −3.3%p–+4.2%p(평균 +0.5%p), 손해 1%p 안은 27 / 30

### Docs
- `outputs/` 근거표 · 정리본: 명세서 대비 점검(정리본 5절)에 Process Route 행 추가 · Job = 부품 정의 · 10절 Environment 재구성 정정, 공개 자료 대조 행(스캔 속도 · 리코팅 · 범퍼 사례), 6절 v0.7.4 최종 검토 결과,
  8절 가정 추적표(11/20 값 → 지금 값 · 출처 종류 · 확인 방법), 인터뷰 질문 1 · 4 · 12(건조) 보강, 셋업 잔업 질문 추가,
  건조 · 정비 인력 · 세척액 교체량 행 추가, 명세서 대비 점검의 8절 인력 · 설비, 12절 세척액 사용량을 ○ 로 (git 밖)
- `docs/VPP_검증_문서.md`: 맨 앞에 v0.7.4 재확인 결과

### Tests
- 새 테스트 `tests/test_v074_checks.py` (민감도 변형 · 판정 · 워밍업 판정 · 타당성 점검 실행 ·
  셋업이 점심 · 퇴근을 넘지 않음 · 예전 규칙이면 넘는 셋업이 있음 · 근무 시작 직전 경계에서 대기가 멈추지 않음 ·
  동시 변화 조합 재현 · 워밍업 bias · 건조가 길면 리드타임이 늘어남 · ρ 분모가 프린터 대수에 비례 · 4대면 ρ 가 약 절반 ·
  건조 이벤트가 세척과 UV 사이에 30분으로 기록됨 · 정비 인력이 수리 · PM 을 근무시간에 함 · 0명이면 예전처럼 사람 없음 ·
  정비 인원 음수 거부 · 세척액 L/주 = 교체 횟수 × 42 L)

## v0.7.3 - 2026.12.16

v0.7 마무리: 판 확정 대기 T 를 8h 에서 0h 로 바꾸고 λ · 용량 재보정, With Limits 상한을 지금 물량으로 다시 정하고,
운영 추천안 프리셋 **Recommended** 추가. 실험 결과 · 문서 숫자를 모두 새 기본값으로 다시 냄.

### Changed
- 판 확정 대기 `BATCH_MAX_WAIT_TIME` 8h → **0h**: 프린터가 비면 그때까지 모인 판을 바로 올림 (채움률 70% 에 닿으면 바로 확정은 그대로).
  8h 는 출력이 4–9h 이던 때 정한 값. 출력이 수십 시간인 지금은 기다리는 동안 프린터만 놀고 얻는 것이 없음 (아래 Results).
  고정 설정 테스트(`LEGACY_SMALL_PARTS`)는 8h 그대로
- 재보정 (`python -m src.experiments.calibrate`, 프린터 ρ 80 / 92 / 97% 기준):
  λ 8.24 / 9.72 / 10.42 → **8.12 / 9.63 / 10.48** 건/주, 프린터 유효 처리용량 271.1 → **271.8** h/주.
  빈 공장 리드타임 근무 10.7h(중앙) · 28.1h(90%) → 긴급 납기 여유 Tri(2,3,5) 근무일은 그대로
- With Limits 상한: 예비 판 1 · WIP 225 · 선반 40 / 45 → **예비 판 1 · WIP 20 · 세척기 선반 8 · UV기 선반 8부품**
  (예전 값은 주 630건 소형 부품 물량 기준이라 지금 물량에서는 한 번도 걸리지 않았음)
- `src/experiments/queue_limits.py`: 조사 범위를 지금 물량에 맞춤(WIP 10–40, 선반 2–12), 시드 3개 × 4주 → 같은 시드 10회 × 40주,
  `--jobs 2` 기본, 추천 규칙 `suggest` 출력 (느슨한 값부터 조여 가며 Normal · Stress 모두 리드타임 +2% · 납기 −1%p 안을 지키는 마지막 값)
- 대시보드 · MES 콘솔: 시나리오를 바꾸면 프린터 규칙 선택의 처음 값이 그 프리셋의 규칙(Recommended = URGENT_FIRST)이 됨.
  예전에는 화면의 규칙 선택이 프리셋 값을 덮어씀. 상한 입력의 처음 값은 `scenarios.LIMITS` 를 따름
- MES 콘솔 Run 화면 03 Printing: 출력시간 계산에 쓰이지 않는 "Time per layer"(v0.7.0 부터 height 모드 전용) 대신
  "Recoat time per layer" · "Laser scan speed" 입력
- MES 콘솔 Plates 화면 확정 규칙 문구: T = 0 이면 "or wait ≥ 0 h" 대신 "or as soon as a printer is free"
- Cross Help 프리셋 설명: 지금 병목은 프린터라 결과가 기본과 거의 같은 비교용 프리셋임을 적음
- `parameters.py` 주석: 카탈로그 resin 설명 · 판 평균 출력시간(약 38h) · 밤 · 주말 대기 숫자를 지금 동작에 맞게 고침
- `tests/test_regression.py` 범위를 새 기본값에 맞춤 (작업배정 가동률 · 판당 부품 · 출력시간 · 리드타임)

### Added
- 프리셋 **Recommended** = Normal + 프린터 순서 규칙 URGENT_FIRST.
  `python main.py --preset "Recommended"`, 대시보드 · MES 콘솔 Scenario 에서 선택
- `src/experiments/recommended.py`: 기본값 · With Limits 상한 · Recommended · Recommended + 긴급끼리 판(4h / 바로) ·
  Recommended + 토요일 근무를 같은 시드로 비교 → `outputs/recommended.csv`. `--configs` 로 일부만 실행
- `src/experiments/batch_wait.py`: 판 확정 대기 T = 0 / 2 / 4 / 8 / 16h 비교 → `outputs/batch_wait.csv`

### Results (30회 × 100주)
- 판 확정 대기 T (`batch_wait`): 납기 Normal 74.5 / 73.1 / 71.4 / 66.2 / 56.9% (T = 0 / 2 / 4 / 8 / 16h),
  Stress 29.8 / 29.0 / 29.6 / 27.4 / 24.3%, 판당 부품 Normal 1.5 → 2.2개. T = 0 이 가장 좋음
- 새 기본값 Normal: 프린터 ρ 80%, 후공정 작업자 24%, 리드타임 36 근무h (달력 6.4일), 납기 74.5%, 긴급 43.5%
- Recommended (`recommended`): 납기 전체 Normal 74.5 → 75.0%, Stress 29.8 → 29.8% / 긴급 43.5 → 52.4%, 10.8 → 17.8% /
  일반 77.9 → 77.6%, 31.9 → 31.2%. 일반 주문 손해 없이 긴급만 좋아짐
- 긴급끼리 판은 Recommended 에 넣지 않음 (비교용): 긴급은 더 오르지만(4h: 58.3% · 40.1%, 바로: 70.3% · 51.3%)
  일반 주문 납기가 Normal 약 6%p, Stress 약 11%p 떨어짐
- With Limits 상한은 Recommended 에 넣지 않음: WIP 상한의 접수 대기 줄이 도착 순서(FIFO)라 Stress 에서 긴급 주문이 일반 주문 뒤에 묶임.
  상한만 켜면 Normal 은 같고(74.5%) Stress 는 26.5% (−3.3%p)
- With Limits 선반: 규칙상 2부품까지 통과하지만 2부품은 판 1장 정도라 8부품으로 둠 (선반이 차는 일 Normal 주 0.003회, Stress 0.05회)
- Recommended + 토요일 근무 (비교용): 납기 Normal 86.4% · Stress 56.2%, 긴급 67.3% · 37.8%
  (토요일 근무만 켜면 86.5% · 55.9%, 긴급 61.4% · 28.7% → 함께 쓰면 전체는 같고 긴급이 더 좋아짐)
- 다시 낸 실험: 인원 비교 (6개 구성 모두 Normal 약 74%, Stress 약 30% — 병목은 프린터),
  긴급 규칙 (URGENT_FIRST · 섞음이 일반 손해 없이 긴급 43.5 → 52.4%), 밤 · 주말 (대기 주 22.6h, 토요일 근무 시 납기 86.5% · 55.9%)

### Removed
- `results/regression_30reps.json` (v0.0.2 결과, 어디에서도 쓰지 않음)

### Docs
- README: 모델 요약 · 결과 숫자를 새 기본값으로, 판 확정 대기 비교 · 프리셋 · Recommended 비교표 추가.
  `outputs/` 근거표 · 정리본을 v0.7.3 값으로 다시 씀 (git 밖)
- 한계 기록: 셋업(판 올리기)을 퇴근 직전에 시작하면 사람 없이 셋업이 끝남 (판의 약 14%)

### Tests
- 새 테스트 `tests/test_recommended.py` (Recommended 구성 · 기본값 유지 · 화면 규칙 · 실험 스크립트 · 기본 T = 0 · 추천 규칙)
- `test_scenarios`: With Limits 상한 (1, 20, 8, 8)
- `test_sudden_changes`: 고장 단서 테스트가 고장 난 날이 있는 시드를 찾아 씀 (T 를 바꾸면 시드 42 에 고장 날이 없어짐)

## v0.7.2 - 2026.12.16

밤 · 주말에 프린터가 판을 못 올려 노는 시간을 재는 실험 추가. 모델 동작 · 기본값은 그대로.

### Changed
- 납기 달력 `DUE_DATE_CALENDAR` (새로 추가, 기본 월–금 09–18): 납기 여유를 공장 근무시간이 아니라 **고객 영업일**로 셈.
  기본 근무시간에서는 납기가 예전과 똑같고, 토요일 근무 · 근무 연장처럼 공장 근무시간을 바꿔도 고객 납기 날짜는 그대로.
  None = 예전(공장 근무 달력). 교차 검사 · MES Run 화면 문구도 '영업시간'으로
  - 이유: 첫 실행에서 평일 09–21 이 납기가 더 나빠 보였는데, 하루가 길면 같은 4–10 '근무일' 이 달력으로 짧아졌기 때문

### Added
- `src/experiments/night.py`: 프린터 1대의 일주일(168h)을 상태별(Running · Setup · Idle · Waiting · Blocked · Down · Maintenance)로,
  다시 근무시간 / 근무시간 밖으로 나눔 + 근무시간 비교(base 월–금 09–18 · saturday 토요일 근무 · long_day 09–21) → `outputs/night.csv`
  - 원래 계획한 야간 정책 (a) 아침 탈거 우선 · (b) 저녁 긴 출력 · (c) 조기 교대는 출력이 약 9h 이던 때 세운 것.
    출력이 평균 약 46h 가 되어 손실 크기를 먼저 재고, 손실이 큰 정책만 넣기로 함
  - 조기 교대(모든 사람이 07–16)는 모델 시계 전체가 2h 밀릴 뿐이라 결과가 같음 → 근무시간이 늘어나는 두 경우로 비교

### Results (`python -m src.experiments.night`, 30회 × 100주)
- 프린터 1대 주당 (Normal / Stress): 출력 104 / 128h, 할 판 없음 30 / 6h, **밤·주말에 사람 대기(Waiting + Blocked) 24 / 26h**,
  근무시간 중 막힘 0.04h → (a) 아침 탈거 우선은 넣지 않음. (b) 판 골라 올리기도 주말 공백(금 저녁–월 아침 63h)을 못 메워 넣지 않음
- 토요일 근무 (사람 주 +8h): 밤·주말 대기 24 → 13h, 납기 Normal 65.2 → 78.2%, Stress 28.2 → 52.7%, 긴급 26.8 → 40.7% / 8.6 → 21.2%
- 평일 09–21 (사람 주 +15h): 대기 24 → 22h, 납기 Normal 74.8%, Stress 42.1% (납기는 영업일 달력으로 셈)
- 리드타임 KPI(`lead_work_h_mean`)는 공장 근무시간 단위라 근무시간이 다른 경우끼리는 비교하지 않음
- `parameters.py` 근무 캘린더에 결과와 인터뷰 질문(주말 근무 · 주말 판 교체 여부) 주석. README 에 결과표

### Tests
- 새 테스트 `tests/test_night.py` (상태별 시간 합 168h · 근무시간 몫 40h · 설정 검사),
  `tests/test_due_calendar.py` (기본 근무시간이면 납기 예전과 같음 · 근무 연장해도 영업일 기준 유지 · 설정 검사)

## v0.7.1 - 2026.12.16

긴급 주문 우선순위를 프린터 쪽에 적용하고 규칙 조합을 비교하는 실험 추가. **기본값(FCFS, 긴급 섞음)은 그대로** → 기본 결과 변화 없음.

### Changed
- 판 확정 순서 (`simulation._release_expired`): 빈 프린터가 생겼을 때 T 가 지나 기다리던 판이 여러 장이면
  프린터 순서 규칙(`DEFAULT_SCHEDULING_RULE`)을 따름 — URGENT_FIRST 는 긴급이 든 판, EDD 는 납기가 이른 판 먼저.
  FCFS · SPT 는 예전처럼 T 가 먼저 지난 판 먼저
- `dispatch.py` 설명: URGENT_FIRST 가 FCFS 와 같다는 경고는 예전(판당 약 28부품) 이야기 → 지금(판당 약 2부품)은 실제로 순서가 바뀜

### Added
- `src/experiments/urgent.py`: 프린터 규칙 FCFS / URGENT_FIRST / EDD × 긴급 판 mixed / separate(긴급끼리 4 근무h)
  6개 조합, Normal · Stress, 30회 × 100주 → `outputs/urgent.csv`. 납기(전체 · 긴급 · 일반) · 리드타임 · ρ · 판당 부품 수 +
  긴급 주문이 단계별(작업 배정 · 판 대기 · 프린터 대기 · 출력 · 후공정)로 보낸 시간
- 작업자 대기열 긴급 우선은 넣지 않음: 후공정 가동률 25–31% 라 대기열이 거의 없음 (실험의 `urg post h` 로 확인)

### Results (`python -m src.experiments.urgent`, 30회 × 100주)
- Normal 긴급 납기: FCFS · 섞음 26.8% → URGENT_FIRST · 섞음 30.9% → URGENT_FIRST · 긴급끼리 **56.9%** (전체 65.2% → 64.3%, 일반 69.5% → 65.1%)
- Stress 긴급 납기: 8.6% → 13.0% → **40.7%** (전체 28.2% → 22.4%, 일반 30.4% → 20.3%)
- 긴급 주문의 판 대기(투입 → 확정)가 섞을 때 평균 55h → 긴급끼리 16h. 프린터 순서만 바꾸는 효과는 작음
- README 에 비교표 추가. 기본값은 그대로 (FCFS · 섞음)

### Tests
- 새 테스트 `tests/test_urgent_priority.py` (기다리던 판 확정 순서 손계산 FCFS / URGENT_FIRST / EDD · 실험 스크립트 실행)

### Docs
- v0.7.0 Docs 항목 한 줄 정리

## v0.7.0 - 2026.12.16

명세서(기업연계 캡스톤디자인 요구 명세서) 8절 Team 2 대조 검토에서 찾은 모델 값·설정 오류 수정.
**기본 결과(λ 기준 · 병목 · 회귀 범위)가 바뀜** → 같은 버전 안에서 재보정 (`src/experiments/calibrate.py`).

### Changed
- 출력시간 방식 `VPP_BUILD_TIME_MODE = "scan"` (새로 추가, 기본값): 셋업 + 층수 × 리코팅 + 레이저 스캔
  (Σ 부품 바닥 면적 × 충전률 × 그 부품 층수 ÷ (해칭 간격 × 스캔 속도)). SL-600 은 레이저 SLA 라 판에 부품이 많을수록 층당 시간이 늘어남
  - 이유: 예전 `height` 방식(층당 8초 고정)은 판 1장을 약 1,460 g/h 로 출력 → 공개 600 mm급 SLA 75–180 g/h 보다 8–20배 빨랐음
    (2026-12-16 `check_build_rate.py` 로 확인: 판당 13.0 kg · 8.9 h)
  - 새 가정값 ⚠️: 층 0.05 → 0.1 mm, `RECOAT_TIME_PER_LAYER` 10 s, `SCAN_SPEED_MM_S` 3000, `HATCH_SPACING_MM` 0.1,
    `SCAN_FILL_RATIO` None(= 레진 충전률 평균) → 약 130 g/h, 판 1장 평균 약 46h (재보정 후 Normal, 판당 약 1.9개)
  - 같은 식을 쓰는 곳: `simulation._build_time`, `order_source.estimate_build_time`(주문 예상 출력시간), `mes_data.build_time_estimate`(화면)
- 레진 4종 [명세서 8절 Resin compatibility]: `MATERIAL_FROM_CATALOG = True` → 주문 레진 = 부품 종류의 resin
  (Clear · ABS-like · White · Tough). 같은 레진끼리만 한 판. 레진 추출에 난수를 쓰지 않아 주문 난수 순서는 그대로
- 레진 통 교체 `VAT_CHANGE_TIME = 1 h` ⚠️: 프린터에 걸린 레진과 다른 배치를 출력할 때 셋업에 더해짐.
  통 교체 시간이 있으면 빈 프린터 중 같은 레진 프린터를 먼저 씀 (`_get_unit(prefer=...)`, 명세서 6절 Machine Assignment). KPI `vat_changes_per_week`
- 빌드 플랫폼 유한 `SPARE_BUILD_PLATFORMS` None → 1 ⚠️ [명세서 8절 Build Plate]
- 출력 셋업 담당 `BUILD_SETUP_WORKER = "job_assignment_workers"` ⚠️ [명세서 8절 작업자 필요 여부]:
  그 사람이 와서 셋업(`BUILD_SETUP_START/END`)을 시작해야 출력 시작. 셋업 시간 동안 사람 점유. 이벤트는 주문 상태를 바꾸지 않음
- 출력 실패율 `PRINT_FAILURE_RATE` 0 → 3% ⚠️ (Formlabs 의뢰 시험 1.3% – 비교 프린터 25.3%)
- UV 경화 시간 10–25분 → Tri(15, 45, 120)분 ⚠️ (산업용 SLA 후경화 15–120분, 재료에 따라 다름)
- 판 확정 규칙 `BATCH_CLOSE_WHEN_PRINTER_FREE = True` (새로 추가, 기본값): T(8h)가 지나도 빈 프린터가 없으면 판을 열어 두고
  같은 레진 부품을 계속 받다가 프린터가 비는 순간 확정. 채움률 S 에 닿으면 예전처럼 바로 확정. 긴급 전용 배치는 T 그대로
  - 이유: 첫 재보정 실행에서 판당 1.5–2개만 실림 (출력 38–54h 인데 8h 만에 닫음 + 레진 4종으로 나뉨)
  - 교차 검사(`crosscheck`)도 이 규칙일 때는 'TIME 확정은 T 이후' 로 검사. MES 콘솔 Close rule 문구에 'and a printer is free'
- 프린터 유효 처리용량 측정 `measure_printer_capacity(full_flow=True)`: 전체 공정을 작업자 20배로 돌려서 잼
  (예전 '프린터만' 측정은 통 교체 · 예비 판 부족으로 막히는 시간이 빠져 ρ 가 약 93% 에서 더 못 올라감)
- 재보정 [v0.7.0]: λ (Normal / High Demand / Stress) 27.1 / 31.2 / 33.1 → **8.24 / 9.72 / 10.42** 건/주
  (병목 = 프린터 ρ 80 / 92 / 97% 기준, 10회 반복), `PRINTER_EFFECTIVE_CAPACITY_H_PER_WEEK` 128.6 → **271.1**.
  병목이 후가공 작업자 → 프린터로 돌아감 (후가공 25–31%). 프린터 2대 유지 ⚠️ (3대·4대도 병목은 프린터)
- 긴급 납기 여유 Tri(1,2,4) → **Tri(2,3,5) 근무일** ⚠️: 빈 공장 리드타임 근무 19h(중앙)·38h(90%)보다 예전 여유가 짧았음.
  일반 Tri(4,6,10) 근무일은 유지 (링크솔루션 제작기간 4–10일, 빈 공장 90% 값보다 큼)
- 인원 구성 비교 재실행 (`python -m src.experiments.staffing --reps 30 --jobs 2`): 6개 구성 모두 신뢰구간 안에서 같음
  (납기 Normal 약 65% · Stress 약 29%, 긴급 27% / 9%). 병목이 프린터라 인원 영향 없음 → README 인원 구성 비교 절 v0.7.0 으로 교체
### Added (재보정)
- `src/experiments/calibrate.py`: 무부하 리드타임(납기 여유 기준) · 전체 공정 용량 · 병목 가동률 80/92/97% 가 되는 λ
  (`--printers 2 3 4` 로 프린터 대수별 비교)

### Docs
- `README.md` 를 핵심만 남겨 다시 씀 (설치 · 실행, 모델 요약표, 대시보드, 폴더 구조, 실험 방법, CSV 형식)
- 옛 변경사항 메모 삭제: `docs/변경사항_2026-11-02_03.md` · `_11-04.md/.diff` · `_11-05.md/.diff` · `docs/MES_콘솔_화면_추가_2026-11-20.md`
  (내용은 CHANGELOG 에 있음)

### Tests
- 새 테스트 `tests/test_scan_build_time.py` (손계산 · 면적 비례 · 실행 결과 = 식 · 설정 검사 · slow: 기본값 75–180 g/h),
  `tests/test_v070_resin_setup.py` (카탈로그 레진 · 난수 순서 · 통 교체 손계산 · 같은 레진 프린터 우선 · 셋업 담당 JA/PO · 기본값)
- `tests/conftest.py`: 로직 테스트(`LOGIC_OVERRIDES`)와 예전 물량 테스트(`LEGACY_SMALL_PARTS`)는 예전 조건으로 고정
  (판 무한 · 셋업에 사람 없음 · 통 교체 없음, LEGACY 는 height 방식 · 층 0.05 · 출력 실패 0 · UV 10–25분)
- `test_mes_dashboard`, `test_order_model`: scan 방식에서는 실제 출력시간 ≥ 부품 단독 예상
- 새 테스트 `tests/test_batch_close_printer_free.py` (프린터가 빌 때 확정 손계산 · 규칙 OFF · 빈 프린터 있으면 T · 기본값)
- `conftest`: LOGIC · LEGACY 는 `BATCH_CLOSE_WHEN_PRINTER_FREE=False` (예전 규칙)
- `test_regression` 범위를 재보정 값으로 (seed 42: ρ 0.797 · 후가공 0.247 · 판당 1.87 · 출력 45.9h · 리드타임 44.3 근무h)
- `test_sudden_changes`: 로그 창 검사는 설비 이벤트가 있는 첫 날로 (출력이 길어 설비 상태가 안 바뀌는 날이 생김). `dashboard/i18n.py` 새 교차 검사 문구 영어
- `test_queue_limits`: 실행 설정을 `{**BASE, **kw}` 로 합쳐 LEGACY 값과 같은 키도 덮어쓸 수 있게 함
- `test_scenarios`: 기본 상한 = 예비 판 1개 · 나머지 없음. Cross Help 지원 발생 검사는 후가공 1명으로 붐비게 해서 확인 (병목이 프린터로 옮겨 기본 인원으로는 후가공이 한가함)

### Notes
- 확인만 함: 세척·UV 로드 용량 10 · 15 부품은 판 1장(평균 약 4부품)보다 커서 지금도 사실상 '판 1장 = 로드 1개' → 값 유지

## v0.6.0 - 2026.12.15

### Added
- 인원 구성 비교 실험 `src/experiments/staffing.py`: 6개 구성 × Normal · Stress, 30회 × 100주, 평균 + 95% CI, 결과 `outputs/staffing.csv`
  - A 기준 3 · 3 · 1 / B 2 · 4 · 1 / C 1 · 5 · 1 / D cross 3 · 3 · 1 / E pooled 3 · 3 · 1 / F 3 · 4 · 1 (8명)
  - `python -m src.experiments.staffing` (빠른 확인: `--reps 5 --weeks 20`), `parameters.py` 는 고치지 않고 설정 덮어쓰기만 사용
- 프리셋 **Cross Help** (`src/experiments/scenarios.py`): Normal + 배치 방식 cross. 작업배정 3명(JA1–3) · 검사원(QI1)이
  자기 일이 없을 때 후공정을 도움. 역할별 인원 3 · 3 · 1 그대로
  - `python main.py --preset "Cross Help"`, 대시보드 · MES 콘솔 Scenario 에서 선택 (help 문구에 Cross Help 추가)
- 테스트 `tests/test_staffing.py` (6개 구성 불변식 · 기준 구성 = parameters.py), `test_cross_help_preset_*` 2개

### Changed (문서)
- `outputs/VPP_가정값_근거표.md` 를 v0.6.0 기준으로 다시 씀: 2026-12-14 가정값(부품 카탈로그 · 600×600 판 · 판 위 배치 확인 · 크기 배율 ·
  납기 ×2 · λ 27.1 / 31.2 / 33.1 · 유효용량 128.6 h/주), bottleneck = 후공정 작업자, 작업자 배치 방식(Cross Help) 행, 코드 줄 번호 갱신.
  예전 값은 행마다 "(예전 …)" 으로 남김. ⚠️ `outputs/` 는 `.gitignore` 대상이라 git 에는 포함되지 않음
- `outputs/VPP_가정값_근거표_정리.md`: v0.6.0 기준으로 다시 씀 (요약본과 같은 값 + 장비 상태 · 작업자 배정 · 방 이름 등 구현 세부,
  명세서 요구 대비 점검을 v0.6.0 상태로 갱신, 새 가정값으로 아직 다시 재지 않은 측정값과 재는 명령을 6절에 정리)
- `README.md`: 인원 구성 비교 절 추가, 실행 예시(`--preset "Cross Help"`, `python -m src.experiments.staffing`), 버전 표기 v0.6.0
- With Limits 추천값이 예전 소형 부품 물량(주 630건) 기준임을 표시: `src/experiments/scenarios.py` docstring,
  `dashboard/app.py` Scenario help · 민감도 분석 설명, `docs/VPP_가정값_변경_2026-12-14.md` 9절 (값은 그대로)
- `docs/VPP_검증_문서.md`: 수치가 2026-12-14 변경 이전 기준이라는 안내 추가
- `config/parameters.py` `VPP_BUILD_TIME` 주석: 평균 출력시간 3.70h -> 예전 값으로 표시, 지금 판 평균 약 8.8h

### 결과 (30회 평균, `outputs/staffing.csv`)
- 기준 A: 납기 준수 Normal 87.9% → Stress **46.0%** (후공정 가동률 96.9%, 대기열 붕괴)
- D cross: 7명 그대로 Normal 90.6% · Stress **90.3%** (후공정 가동률 81.1%), 8명 F(Stress 89.6%)와 같은 수준
- 긴급 주문 납기 준수율은 모든 구성에서 21% 이하 → 인원이 아니라 후공정 대기 순서 문제

### Notes
- `parameters.py` 기본값은 dedicated 그대로 → λ 기준(후공정 부하율 80 / 92 / 97%) · 회귀 테스트 숫자 변경 없음
- ⚠️ '작업배정 · 검사원도 서포트 제거 · 표면처리를 같은 속도로 할 수 있다'는 가정값 (인터뷰 확인 필요)

## v0.5.1 - 2026.12.15

### Fixed
- v0.5.0 커밋에서 예전 작업본으로 덮어써진 파일 복구
  - `CHANGELOG.md`: Unreleased 항목을 버전별 항목으로 정리, v0.1.1 · v0.1.2 · v0.2.0 · v0.3.0 복구, 전체 형식 통일
  - `README.md`: v0.2.0 · v0.3.0 내용(큐 · 버퍼 상한, 대시보드, MES 콘솔) 복구 + v0.5.0 내용(부품 크기, MES 기능 4개) 추가
  - `.gitignore`, `requirements.txt`: v0.3.0 버전으로 복구 (`pandas` · `pillow`, ASCII 주석)
- `src/__init__.py` `__version__` 0.1.0 → 0.5.1

### Notes
- 코드 · 테스트 변경 없음 (v0.5.0과 결과 동일)

## v0.5.0 - 2026.12.15

### Added
- 부품 카탈로그 `PART_CATALOG` (`config/parameters.py`): 링크솔루션 SLA 주문 유형 6종
  (램프 렌즈 · 내장 트림 · 외장 트림 · 하우징 시제품 · 디자인 목업 · 소형 지그), 종류별 비율 · 바닥 가로 × 세로 · 높이 분포
  - random 주문의 `product_id` = 부품 종류, `Order.width_mm` · `Order.depth_mm` (면적 = 가로 × 세로)
- 판 위 실제 배치 확인 `PLATE_PART_GAP_MM` (5 mm): 배치에 부품을 더할 때 판 위에 실제로 놓이는지 2D로 확인, 못 놓으면 배치 확정
  (`src/utils/packing.py`, 큰 것부터 · 90° 회전)
- 부품 크기별 작업시간 `PART_TIME_SIZE_SCALING`: 부품당 시간 × (면적 / 1,000 mm²)^지수
  (서포트 제거 · 표면처리 지수 1, 검사 · 포장 · 탈거 지수 0.5)
- MES 콘솔 기능 4개
  - `Run` 실행 기록 (Run log): 실행마다 이전 실행 대비 바뀐 설정과 납기 준수율 · 리드타임 · 처리량 · bottleneck 변화
  - 작업자 필요 표시: 출력 끝난 판 꺼내기 대기 · 근무시간 밖이라 못 올림 · Blocked (`Status` · `Equipment` · 2D 평면도)
  - 단계별 대기: 주문 1건의 01–06 단계별 작업 · 대기 · 이동 시간 막대 (`Orders`)
  - 2D 평면도: `Status` 에서 3D / 2D plan 전환, 같은 시계로 재생
- MES 콘솔 부품 표시: `Orders` 부품 종류 · 크기 열, `Schedule` 판별 부품 종류 수, `Plates` 실제 가로 × 세로 배치 ·
  부품 종류 × 기종(SL-600 / SL-1600 / SL-2300) 판 1장 적재 수, `Run` 부품 비율 · 배치 확인 설정, 상단 바 bottleneck
- `docs/VPP_가정값_변경_2026-12-14.md`: 바뀐 값 · 근거 · 결과 비교 · 인터뷰 확인 항목

### Changed
- 가정값 (공개 자료 기반 추정, 인터뷰 확인 전)
  - 플레이트 `BUILD_PLATE_AREA_MM2`: 40,000 (200 × 200) → 360,000 mm² (600 × 600, LINK SL-600)
  - 납기 여유 2배: 일반 Tri(2,3,5) → Tri(4,6,10), 긴급 Tri(0.5,1,2) → Tri(1,2,4) 근무일 (링크솔루션 SLA 제작기간 4–10일)
  - λ 기준: 프린터 부하율 → bottleneck(후가공 작업자) 부하율 80 / 92 / 97%.
    Normal / High / Stress = 629.7 / 723.4 / 764.5 → 27.1 / 31.2 / 33.1 건/주
  - 프린터 유효 처리용량 `PRINTER_EFFECTIVE_CAPACITY_H_PER_WEEK`: 106.4 → 128.6 h/주 (재측정)
- 교차 검증: 작업시간을 부품 크기 배율로 나눠 설정 평균과 비교 (`src/validation/crosscheck.py`)
- MES 콘솔 색을 링크솔루션 홈페이지 색으로 (밝은 바탕 · 청록 `#3AACAC` · 보라 `#7161AC`), 실행 명령 `--theme.base light`

### Tests
- `test_part_catalog.py`: 카탈로그가 SL-600 안에 들어감, 비율 · 크기 범위, 크기 배율, 교차 검증 · 불변식 통과,
  큰 부품일수록 서포트 제거가 오래 걸림, 판 배치 겹침 없음, 잘못된 설정 거부
- `test_mes_dashboard.py`: 작업자 필요 표시 · 판 꺼내기 대기, 단계별 대기 합 = 리드타임, 기종별 적재 수 "too big" 표시
- 로직 테스트(`LOGIC_OVERRIDES`)는 새 설정을 꺼서 손계산 유지, 바쁜 공장 기준 테스트(큐 상한 · 작업자 유연화 · 경계 조건 · Replay)는
  예전 가정값 `LEGACY_SMALL_PARTS` 로 고정
- `test_regression.py` (slow): 기대 범위를 새 가정값으로 갱신
- 전체 327개 통과

### Notes
- 새 설정 3개를 `None` 으로 두면 예전과 결과가 같음 (CSV 실행 이벤트 로그 동일)
- bottleneck 이 프린터 → 후가공 작업자로 이동 (Normal: 작업자 80.1%, 프린터 ρ 46.2%), 긴급 주문 납기 준수율 14.2%
- `With Limits` 프리셋 추천값과 `outputs/` 결과 파일은 예전 물량(주 630건) 기준 → 다시 계산 필요

## v0.3.0 - 2026.11.20

### Added
- MES 콘솔 대시보드 `dashboard/mes_app.py`: 기존 대시보드(`dashboard/app.py`)와 별도로 실행하는 공장 관제 화면 (어두운 테마)
  - 실행: `python -m streamlit run dashboard/mes_app.py --theme.base dark` 또는 `run_mes_dashboard.bat` (http://localhost:8600)
  - 처음 열면 Normal · 1주 · seed 42 로 바로 실행
- MES 콘솔 메뉴 7개
  - `Status`: 가운데 3D 공장 + 왼쪽 공정 흐름(단계별 처리 · 대기 · 이동 주문 수) · KPI · 설비 상태, 오른쪽 납기 위험 주문 · 이벤트 피드. 3D 재생 시각에 맞춰 양옆 패널이 같이 바뀜
  - `Orders`: 주문 목록 (상태 · 우선순위 · 검색 필터, 납기순), 주문 1건의 공정 진행 단계 · 이벤트 추적
  - `Schedule`: 프린터별 플레이트(배치) 간트 차트 + 고장 · PM · Blocked 구간, 플레이트 표 (채움률 · 높이 · 출력시간)
  - `Equipment`: 설비 카드 (선택 시각의 상태 · 지금 작업 · 가동률 · 고장), 상태별 시간, 작업자 · AMR 표
  - `KPIs`: 처리량 · 납기 준수율 · 리드타임 · WIP · ρ · 재출력, 단계별 시간, 일별 출하 · WIP, 자원 가동률 · 병목
  - `Run`: 공정 단계별 설정 (01 주문 – 06 포장·출하, 인력·운반, 고장). 기본값과 다른 값만 덮어써서 실행 (`parameters.py` 변경 없음)
  - `Plates`: 플레이트별 부품 배치 그림, 출력시간 계산식 (셋업 + 층수 × 층당 시간), 같은 부품이 판 1장에 몇 개 들어가는지 계산기
- `dashboard/mes_data.py`: MES 화면용 데이터 가공 (공정 흐름 · 주문/플레이트 표 · 판 배치 · Run 설정 항목)
- `dashboard/mes_console.py`: MES 화면 HTML 조각 (현황 콘솔 · 상단 바 · 플레이트 그림 · 어두운 스타일)
- MES 콘솔 메뉴 설명 문서 추가

### Changed
- `src/__init__.py` `__version__` 0.1.0 → 0.3.0 (v0.2.0 에서 갱신 누락)
- README: 버전, MES 콘솔 실행 명령 · 설명 · 폴더 구조, 테스트 수 309개

### Tests
- `test_mes_dashboard.py`: 덮어쓰기 없으면 기존 대시보드 결과와 같음, 공정 흐름 합계 = 시각 조회(`state_at`) WIP, 이벤트 피드 시간순,
  판 배치 그림 겹침 없음, 출력시간 계산 = 모델 값, 주문 · 플레이트 표, Run 덮어쓰기, 화면 글자 영어
- 전체 309개 통과

### Notes
- 기존 화면 · 모델 코드(`dashboard/app.py` · `data.py` · `replay3d.py`, `src/model/` 등, `config/`)는 수정 없음 → 시뮬레이션 결과는 v0.2.0과 같음
- 판 배치 그림은 설명용 근사: 모델은 부품을 바닥 면적으로만 묶으므로, 같은 면적의 정사각형으로 배치해 표시
- 플레이트는 모델 설정(`BUILD_PLATE_AREA_MM2` = 40,000)대로 200 × 200 mm로 표시

## v0.2.0 - 2026.11.19

### Added
- 큐 · 버퍼 상한 4종 (`config/parameters.py`, 기본값 `None` = 제한 없음): 예비 빌드 플랫폼 `SPARE_BUILD_PLATFORMS`,
  공장 투입 주문 수 `WIP_LIMIT` (CONWIP), 세척기 · UV기 앞 선반 `WASH_BUFFER_PARTS` · `UV_BUFFER_PARTS`.
  빈 플랫폼이 없으면 프린터 **Blocked** (새 장비 상태). 관련 KPI · 교차 검증 추가
- 프리셋 **With Limits**: Normal + 추천 상한 (예비 플랫폼 1 · WIP 225 · 선반 40 · 45부품, 가정값).
  추천값 근거는 민감도 분석 `python -m src.experiments.queue_limits`
- 작업자 설정 (`WORKER_HOME`, `WORKER_OVERRIDES`): 사람별 시작 위치 · 속도 배율 · 할 수 있는 일
- 배치 방식 `WORKFORCE_MODE`: `dedicated` (기본, 주 역할만) / `cross` (한가하면 다른 역할 지원) / `pooled` (역할 없이 가장 가까운 사람)
- 대시보드
  - 사이드바 Workers 명단 표 · Queue / buffer limits 입력
  - 화면 글자 전부 영어 (`dashboard/i18n.py`)
  - WIP 계산 설명 상자, 개발자 모드 그래프 아래 설명
  - Trends 탭 Sudden changes: 근무일 사이 급변 지점 표시 + 그날 이벤트 로그 바로 보기
- 3D Factory Replay
  - LINK SL-600 / SL-1600 / SL-2300 모형, 앞면에 홈페이지 사진 (`dashboard/assets/photos/`), 상태는 LED 색으로 표시
  - 링크솔루션 공장 그림 배치 (`dashboard/layout.json`), 작업자를 사람 모양으로

### Changed
- `simulation.py`: 작업자 확보 · 반납을 `_acquire` / `_release` 로 정리
- 기본값으로 실행하면 결과는 v0.1.2 와 같음 (이벤트 로그까지 동일)
- `requirements.txt`: `pillow` 추가 (3D 사진 입히기에 사용, 원래 streamlit 과 함께 설치됨)

### Removed
- v0.1.2 이전 작업본을 기준으로 해서 v0.1.2 의 일부 변경이 빠짐 (결과 영향 없음):
  `main.py` `--out` 경로 처리, 3D Replay `st.iframe`, `test_replay.py` 테스트 2개, `__version__` 0.1.2

### Tests
- `test_queue_limits.py`: 상한을 넘지 않음, 상한이 없으면 넘음, 교착 없음, With Limits 프리셋
- `test_worker_flex.py`: 기본값 = 기존 결과, 시작 위치 · 속도 반영, 순간이동 0건, 잘못된 설정 오류, 지원은 자기 대기열이 빌 때만
- `test_dashboard_english.py`: 대시보드 화면 글자 영어
- `test_layout3d.py`: 장비 종류 · 시뮬레이션 설비 연결 · 공장 그림 배치 · 홈페이지 사진
- `test_sudden_changes.py`: 근무일만 비교, 실제 급변만 표시, 고장 단서, 로그 구간
- 전체 298개 통과

### Notes
- 3D 공장 배치는 화면만 바뀜. 이동 시간은 기존 일자형 복도 배치로 계산
- SL-1600 · SL-2300 외형 치수는 사진 비율로 추정
- 대시보드 · 큐 상한 실험은 워밍업 없이 실행 -> 발표용 숫자는 `python main.py --mode random --reps 30` 결과를 쓸 것

## v0.1.2 - 2026.10.08

### Added
- AMR 운반 (`TRANSPORT_MODE = "amr"`, 기본): 보내는 사람이 작업 위치 -> 문 앞 선반 (`HANDOFF_*`), AMR 이 복도만 주행해
  도착 문 앞 선반에 자동 하역 (`TRANSPORT_*`, resource = AMR1/AMR2, 빈 차 이동 `AMR_MOVE`), 받는 사람이 선반 -> 작업 위치
  (`RECEIVE_*`). 가장 가까운 빈 AMR 출동. `AMR_COUNT=2`, `AMR_SPEED_M_S`, `AMR_TRANSFER_TIME`, `AMR_HOME` (가정값).
  `"worker"` = 사람이 직접 운반 (비교 시나리오)
- 이동시간 = 거리 ÷ 속도 (`MOVE_TIME_MODE = "distance"`, 가정 배치도 `ROOM_DOOR_X_M`·`ROOM_DEPTH_M`, 걷기·짐·AMR 속도,
  선반 놓기/꺼내기 시간). 작업자 **빈손 이동(`WALK`)까지 모두 모델링** -> 작업자 순간이동 0건.
  작업은 그 장소에서 가장 가까운 빈 작업자에게 배정. `"fixed"` = 기존 방식 (로직 테스트용)
- 이동 ⑥ 검사실 -> 포장실 (`TRANSPORT_6_TO_PACKING`): 배치의 합격품을 포장 담당(없으면 검사원)이 옮긴 뒤 포장.
  단일 주문 손계산 46.5h -> 47h, 이벤트 39개 -> 41개
- KPI `util_amrs`, `amr_wait_h_mean`, `amr_trips_per_week`, `unit_table` (설비 대별 가동률·처리 건수·부품·고장·상태 시간),
  `order_stage_table` + `stage_*_h_mean` (접수 -> 작업 배정 -> 배치 형성 -> 프린터 대기 -> 출력 -> 후공정–포장)
- 대시보드 화면 2종: 고객용 (요약 지표 · 주문 단계별 시간 · 3D Replay) / 개발자용 (설비·작업자 상세, AMR 표,
  주문 대기시간 분해, 검증 탭)
- 3D Replay 실시간 모드 (1초 = 1초, 개발자용): 작업자·AMR·설비 상태를 이벤트 시각 그대로 그림. 문 앞 선반, 운반물·남은 시간 표시,
  이동 이벤트 없이 방이 바뀌면 순간이동 표시 (`data.replay_tracks`)
- 검증: `src/validation/crosscheck.py` (설정값 <-> 관측값 교차 검증, 이동 1건마다 시간 = 거리 ÷ 속도),
  `src/validation/locations.py` (부품·작업자 순간이동)
- `tools/verify_claims.py` + `docs/verify_claims.md`: 분석 해석 5개를 원인을 바꾸는 실험 · 시드 5개로 검증
- `docs/VPP_검증_문서.md`: 손계산 비교 · 교차 검증 · 경계 조건 · 위치 연속성 · 해석 검증
- 기록: `Part.batch`, `Part.batched_time`, `Batch.printer`, `SimulationResult.unit_jobs` (동작·난수 영향 없음)

### Changed
- `LOCATIONS`: 주문 접수·배치 구성 = `Virtual` (실물 없음, v0.1.1 의 `Print Room` 에서 변경). 작업 배정은 `Print Room` 유지.
  Replay 에서 방이 아니라 '실물 없음(전산)' 으로 따로 셈
- 회귀 기대 범위 `util_post_process_workers` 0.48–0.53 -> 0.44–0.49 (운반 1회 평균 2.3분 -> 수십 초)
- 로직 테스트 설정(LOGIC_CFG)은 `TRANSPORT_MODE="worker"`, `MOVE_TIME_MODE="fixed"` 로 기존 손계산 유지
- `main.py`: 어느 폴더에서 실행해도 프로젝트 최상위 폴더 기준으로 동작 (VS Code ▶ 실행 가능).
  `--orders`·`--out` 에 준 상대경로는 실행한 위치 기준 (기본 `outputs/` 는 프로젝트 폴더)
- 교차 검증: 재출력·AMR 운반 3단계를 개수 비교 대신 같은 부품·물건끼리 짝지어 확인, 이동 OFF 면 순간이동은 '참고'
- 대시보드 3D Replay: 삭제 예고된 `st.components.v1.html` 대신 `st.iframe` (없는 이전 streamlit 에서는 기존 방식)
- `src/__init__.py` `__version__` 0.1.0 -> 0.1.2 (v0.1.1 에서 갱신 누락)

### Fixed
- 세척기·UV기에 적재가 끝난 부품(`LOADING_END` – 인출 전)이 '대기(Waiting)'로 분류되던 버그 -> 'Processing'.
  Replay 방별 작업/대기 수, `state_at`(--at), 이벤트 로그 state 열, `order_summary.csv` current_state 에 반영 (KPI 영향 없음)
- 3D 실시간 Replay: 설비 상태 번호표가 두 개(MACHINE_STATES / STATE_COLORS 순서)라 Running <-> Idle 이 뒤바뀌어 보이던 버그.
  번호표를 MACHINE_STATES 하나로 통일
- Replay: 이동이 끝난 주문(예: ④ 도착 후 서포트 제거 대기)을 복도가 아니라 도착 방에 표시
- `requirements.txt`: 한글 주석 때문에 한국어 Windows 의 pip 이 `UnicodeDecodeError` 로 설치 실패 -> 주석 영어로,
  `dashboard/data.py` 가 쓰는 `pandas` 추가

### Tests
- `test_boundary.py`: 불량 0, 고장 OFF/잦음, 인력 최소/넉넉, 처리시간 극단, 이동 OFF/1h 손계산, 순간이동 검출, 교차 검증
- `test_replay.py`: Replay 화면 데이터 = `state_at`, 설비 안 부품 = 작업 중, requirements 인코딩

### Notes
- 같은 시드에서 프린터 부하율 ρ 등 주요 KPI 는 v0.1.1 과 거의 같음. 이동 방식 변경으로 후공정 작업자 가동률이 낮아지고
  (50.8% -> 46.3%, Normal seed 42) 단일 실행 시간은 약 1.8배 (약 23초 -> 41초)
- 대시보드 1주 실행 결과는 빈 공장에서 시작하므로 발표용 숫자는 `--reps 30` 결과를 쓸 것

## v0.1.1 - 2026.10.07

### Added
- Streamlit 대시보드 `dashboard/app.py` [명세서 11절 Dashboard]: `python -m streamlit run dashboard/app.py`
  - 사이드바: 시나리오(프리셋 포함) · 기간(1–4주, 워밍업 0) · 시드 · 프린터 순서 규칙 -> [실행]. 같은 설정은 캐시 재사용
  - 탭 5개: KPI 요약 / 시간 추이 / 장비 상태 타임라인 / 2D 공장 Replay / 3D 공장 Replay
  - 주문 추적: 주문 ID 입력 -> 전체 이벤트 표 [명세서 14절 Level 2]
- `dashboard/data.py`: 대시보드용 실행 · 표 가공, Replay 시각별 상태 재구성 `replay_states` (`state_at` 을 방 단위로 묶음),
  화면용 방 배치 `ROOM_LAYOUT` # 임의 배치
- 2D 공장 Replay `dashboard/replay.py` [명세서 13절]: Event Log -> State Reconstruction -> plotly 애니메이션.
  설비(상태 6종 색) · 작업자(작업 중/대기) · 방별 주문 수(작업 · 대기) · 설비 대기열, 마우스 올리면 공정별 주문 수 · 주문 ID
- 3D 공장 Replay `dashboard/replay3d.py` [명세서 13절]: 2D Replay 와 같은 시각별 상태를 3D 로 재생.
  설비 상자(상태 6종 색, 가동 중 초록 불 · 고장 빨간 불) · 작업자(방 이동은 복도 경유) · 주문 상자(작업 중/대기) · 방별 주문 수와 대기열.
  Play / Pause / ×1 ×2 ×5 ×10 / 타임라인 슬라이더, 드래그 회전 · 휠 확대 · 오른쪽 드래그 이동 · 시점 버튼(기본 / 위에서 / 자동 회전),
  마우스 올리면 상태 표시. 외부 3D 라이브러리 없이 Canvas 로 그림 (오프라인 동작, 추가 패키지 없음)
- requirements: `streamlit>=1.50`, `plotly>=5.18`

### Changed
- 2D · 3D Replay: 날짜 선택 없이 시뮬레이션 전체 기간(Day 1 09:00 – 종료)을 연속 재생.
  슬라이더에 날짜 눈금 `D1(월)`, `D2(화)` …, 시간 간격 15/30/60/120분(기본 1주 = 30분, 2주 이상 = 60분),
  프레임 1000개 초과 시 경고, 2D 재생 속도에 "매우 빠르게" 추가
- 주문은 온라인 접수 -> `Order Desk` 방 제거. `LOCATIONS` 의 Order Reception · Job Assignment · Batch Formation 을
  `Print Room` 으로 변경 (KPI 영향 없음, 이벤트 로그 location 열만 변경)
- Replay 방 배치: 윗줄을 "프린터실 (작업 배정·출력)" · 후공정실 2개로 재배치, 작업 배정 작업자(JA)는 프린터실에 표시
- README: 대시보드 실행 명령, `## 대시보드` 섹션(탭 구성 · Replay 사용법 · 3D 조작법), `dashboard/` 폴더 구조,
  이벤트 로그 location 설명(주문 데스크 없음), 공정 흐름에 온라인 접수 표기

### Notes
- 대시보드 · Replay 는 화면 코드만 추가 · 변경. 시뮬레이션 로직 · 가정값 · KPI 계산은 변경 없음
- 3D Replay 는 테스트용 상태 데이터로 브라우저 동작(재생 · 회전 · 시점 전환 · 툴팁) 확인. 실제 시뮬레이션 결과로 화면 확인 필요
- `outputs/event_log.csv` 는 이전 실행 결과라 location 열에 `Order Desk` 가 남아 있음 -> 다시 실행하면 갱신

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

## v0.0.3 - 2026.09.30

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
- README: 현재 버전·CHANGELOG 링크 추가, 파라미터 표기를 "최종 확정값" -> **"가정값(인터뷰 확인 전)"**으로 정정,
  새 옵션(`--weeks`, `--keep-events`, `--preset`) 예시·결과 파일·옵션 조합 오류 안내, `--reps` 소요시간(8코어 약 1분 · 4코어 약 8분)
- GUIDE: `scheduler/dispatch.py`, `experiments/scenarios.py`, `validation/invariants.py` 설명, 새 KPI 표·출력 파일 표,
  이벤트 로그 규칙, 새 테스트 파일 표 추가
- GUIDE §6: 긴급 전용 배치 실험 결과표 (2026-09-28, Rush Order 긴급 30%, 워밍업 5주 + 측정 20주, 시드 3개 평균)
  — 혼합 배치(기본값 `None`)가 납기 준수율 86.6%로 가장 좋음. 긴급 준수율 한계(약 57%)는 긴급 납기 여유 < 평균 리드타임에서 옴
- GUIDE: `printer_rho` 79.9%를 캘리브레이션 확인값으로 표기

### Fixed
- `kpis()`에서 빠졌던 `lead_work_h_*`, `lead_work_rework_h_*`, `lead_calendar_h_*` 복원
- `kpi.py` 들여쓰기 오류, `simulation.py` 클래스 본문의 잘못된 코드 제거
- `throughput_per_week`, `daily_table`: 종료 시각에 완료된 주문 포함 (csv 모드에서 마지막 주문 1건이 빠지던 문제)
- 주문 0건(측정 구간 길이 0)일 때 `kpis()`의 `ZeroDivisionError` -> `wip_*`, `printer_queue_*` 는 NaN

### Tests
- `tests/test_kpi_events.py`: 계단함수 손계산, KPI 숫자 형식, Little 법칙, 미완료 지연 판정, Tardiness,
  병목, 일별 표 합계, QUEUE_ENTER→START 순서, 정비·세척 START/END 짝, 사람 작업 START 근무시간, 옵션 조합 종료코드 2
- `tests/test_scheduling.py`: 프린터 1대에 배치 3개가 대기할 때 FCFS/SPT/EDD/URGENT_FIRST 출력 순서 = 손계산 정답
- `tests/test_invariants.py`: 설정 11종 + 가정값(csv·random 2주)에서 불변식 위반 0건, 조작한 결과 5종 검출
- `tests/test_urgent_batch.py`: 기본값 혼합 유지, 긴급·일반 분리, 긴급 대기 한도, 긴급 리드타임 단축(고정 설정), 재출력 부품도 긴급 배치
- `tests/test_scenarios.py`: 프리셋 설정 유효성, 긴급 비율만 바꾸면 도착 패턴 동일, `--preset` 옵션 오류 종료코드 2
- `tests/test_extreme.py` (Level 5 극한 조건): 수요 0, 주문 1건 리드타임 = 처리시간 합(46.5h), 자원 무한 -> 대기 0,
  과부하 150% -> WIP 누적, 불량 99% -> SHORT, 불량 50% + 재출력 -> 전부 완료, 용량 0·불량률 1 설정 거부

## v0.0.2 - 2026.09.28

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
- 모든 값은 가정값 (기업 인터뷰 전)

## v0.0.1 - 2026.09.17

### Added
- Repository 초기 구조 생성 (src, dashboard, replay, tests, docs 등)
- README 작성
