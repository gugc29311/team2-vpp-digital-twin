# -*- coding: utf-8 -*-
"""
대시보드 화면용 영어 번역.

src/ 는 수정하지 않으므로, src 가 만들어 주는 한글(요일, 주문 단계 이름, 교차 검증 표, 병목 판정, 설비 종류)을
대시보드에서 화면에 내보내기 직전에 영어로 바꾼다. 코드 주석은 한글 그대로.
"""
import re

from src.logger.state import format_time

DAY_EN = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_DAY_KO = ("월", "화", "수", "목", "금", "토", "일")
_DAY_RE = re.compile(r"\((" + "|".join(_DAY_KO) + r")\)")
HANGUL = re.compile(r"[가-힣]")


def en_time(label):
    """'Day 1 09:00 (월)' -> 'Day 1 09:00 (Mon)'."""
    return _DAY_RE.sub(lambda m: f"({DAY_EN[_DAY_KO.index(m.group(1))]})", label)


def fmt_time(t):
    """format_time (src) 의 영어판."""
    return en_time(format_time(t))


# 주문 단계 (src.analysis.kpi.ORDER_STAGES 키 -> 영어)
STAGE_EN = {"ja": "Received → job assigned", "batch": "Waiting for batch", "queue": "Waiting for printer",
            "print": "Printing", "post": "Post-processing → packed"}
# 병목 판정 (Hopp & Spearman)
ZONE_EN = {"여유": "Safe", "주의": "Caution", "위험": "Critical"}
# 설비 종류
KIND_EN = {"프린터": "Printer", "세척기": "Washer", "UV기": "UV curer"}
# 교차 검증 판정
VERDICT_EN = {"OK": "OK", "참고": "Info", "확인 필요": "Check"}

# 교차 검증 항목 이름 (src.validation.crosscheck)
_CHECK_ITEMS = {
    "주문 도착 수 (λ x 기간)": "Order arrivals (λ × period)",
    "긴급 주문 비율": "Urgent order share",
    "납기 여유 평균 (일반, 영업시간)": "Mean due-date slack (normal, business h)",
    "납기 여유 평균 (긴급, 영업시간)": "Mean due-date slack (urgent, business h)",
    "검사 불량률": "Inspection failure rate",
    "출력 실패율": "Print failure rate",
    "불량마다 재출력": "Reprint for every defect",
    "재출력 OFF -> 재출력 0": "Rework OFF → no reprints",
    "고장 OFF -> 고장·PM 0": "Failures OFF → no breakdowns / PM",
    "프린터 고장 횟수 (가동시간/MTBF)": "Printer failures (run time / MTBF)",
    "세척기 고장 횟수 (가동시간/MTBF)": "Washer failures (run time / MTBF)",
    "UV기 고장 횟수 (가동시간/MTBF)": "UV curer failures (run time / MTBF)",
    "작업 배정 시간 (주문당)": "Job assignment time (per order)",
    "서포트 제거 시간 (부품당)": "Support removal time (per part)",
    "표면처리 시간 (부품당)": "Surface treatment time (per part)",
    "검사 시간 (부품당)": "Inspection time (per part)",
    "포장 시간 (부품당)": "Packaging time (per part)",
    "이동 시간 (①~⑥ 전체)": "Transport time (all moves ①–⑥)",
    "이동 OFF -> 이동 0": "Transport OFF → no moves",
    "작업자 이동시간 = 거리 ÷ 속도": "Worker walk time = distance ÷ speed",
    "AMR 이동시간 = 거리 ÷ 속도 + 적재·하역": "AMR travel time = distance ÷ speed + loading/unloading",
    "선반 놓기 -> AMR 운반 -> 선반 꺼내기 (짝)": "Shelf drop → AMR trip → shelf pick-up (pairs)",
    "면적 조건 확정 배치 >= 채움률": "Area-triggered batches ≥ fill target",
    "시간 조건: 대기 <= T": "Time trigger: wait ≤ T",
    "시간 조건: TIME 확정은 T 이후 (빈 프린터가 생길 때)": "Time trigger: closed after T (once a printer is free)",
    "부품 순간이동 (이동 없이 위치 변경)": "Part teleports (location change without a move)",
    "부품 순간이동 (이동 OFF)": "Part teleports (transport OFF)",
    "작업자 순간이동 (걷지 않고 위치 변경)": "Worker teleports (location change without walking)",
    "불변식 위반 (용량·순서·근무시간 등)": "Invariant violations (capacity, order, working hours …)",
    "Little 법칙 (WIP = λ·W)": "Little's law (WIP = λ·W)",
    "사용 중 빌드 플랫폼 <= 프린터 + 예비": "Build platforms in use ≤ printers + spares",
    "프린터 Blocked (빈 플랫폼 대기)": "Printer Blocked (waiting for an empty platform)",
    "공장 투입 주문 <= WIP 상한": "Orders on the floor ≤ WIP limit",
    "세척기 앞 선반 부품 <= 용량": "Parts on the washer shelf ≤ capacity",
    "UV기 앞 선반 부품 <= 용량": "Parts on the UV shelf ≤ capacity",
}
# 설정·관측·기준 칸의 한글 구절 (긴 것부터 바꿈)
_PHRASES = [
    ("T 전에 시간 조건으로 닫힌 배치 없음", "no batch closed by the time rule before T"),   # [v0.7.0]
    ("(근무) 이상", "(working) or more"), ("T 전 확정", "closed before T"), ("평균", "mean"),
    ("출력이 끝났지만 빈 플랫폼이 없어 멈춘 시간 (프린터 합)", "time printers sat finished without an empty platform (all printers)"),
    ("선반 위 동시 부품 수 (용량보다 큰 배치는 그 크기까지 허용)", "parts on the shelf at once (a batch larger than the shelf may use its own size)"),
    ("출력 시작 ~ 탈거 끝 동시 개수", "concurrent count, print start → part removal end"),
    ("투입 ~ 완료 동시 주문 수 (CONWIP)", "concurrent orders, release → completion (CONWIP)"),
    ("h/주", " h/wk"), ("예비", "spares"),
    ("이동마다 (방 깊이 + 문 사이 거리) ÷ 속도, 0.01초 이내", "each move: (room depth + door-to-door distance) ÷ speed, within 0.01 s"),
    ("불량 부품 -> 재출력 작업 배정 (종료 시 대기 중 몇 건 허용)", "defective part → reprint job (a few may still be waiting at the end)"),
    ("운반마다 3단계 (종료 시 진행 중인 몇 건 허용)", "3 legs per trip (a few may be in progress at the end)"),
    ("어떤 배치도 T 보다 오래 기다리지 않음", "no batch waits longer than T"),
    ("locations.worker_jumps (빈손 이동 포함 모든 이동이 모델에 있음)", "locations.worker_jumps (every move, incl. empty-handed walks, is modelled)"),
    ("TRANSPORT_ENABLED=False 면 방 사이 이동 시간이 0 이라 순간이동이 정상", "with TRANSPORT_ENABLED=False moves take 0 s, so teleports are expected"),
    ("DOWN·MAINTENANCE 이벤트 0 (세척액 교체는 별도)", "no DOWN/MAINTENANCE events (wash-liquid change is separate)"),
    ("4주 미만 실행은 시작(빈 공장)·끝(미완료) 영향이 커서 참고",
     "runs under 4 weeks are dominated by the empty start and unfinished end, so info only"),
    ("0.01초 이내 (달력시간)", "within 0.01 s (calendar time)"),
    ("모든 AREA 배치", "all AREA batches"), ("재출력 0, 폐기 = 불량", "no reprints, scrapped = defects"),
    ("TRANSPORT 이벤트 0", "no TRANSPORT events"), ("설정 0 -> 발생 0", "set 0 → observed 0"),
    ("표본 없음", "no sample"), ("모두 이어짐", "all linked"), ("이동 없음", "no transport"),
    ("사람별 배율", "per-worker factor"),
    ("10% 이내 OK", "OK within 10%"), ("차이", "diff"), ("걷기", "walk"), ("짐", "carrying"),
    ("불일치", "mismatch"), ("재출력", "reprints"), ("대기", "waiting"), ("불량", "defects"), ("폐기", "scrapped"),
    ("미완", "unfinished"), ("짝 없음", "unpaired"), ("최소", "min"), ("최대", "max"), ("확정", "triggered"), ("초과", "over"),
    ("(근무)", "(working)"),
]
_UNITS = [(re.compile(r"(\d)\s*건"), r"\1"), (re.compile(r"(\d)\s*회"), r"\1"), (re.compile(r"(\d)\s*분"), r"\1 min"),
          (re.compile(r"(\d)\s*대"), r"\1 units"), (re.compile(r"(\d)\s*개"), r"\1")]


def en_text(s):
    """교차 검증 표 칸 같은 짧은 문장의 한글 구절·단위를 영어로."""
    if not isinstance(s, str):
        return s
    s = _CHECK_ITEMS.get(s, s)
    for ko, en in _PHRASES:
        s = s.replace(ko, en)
    for pat, rep in _UNITS:
        s = pat.sub(rep, s)
    return s


def en_checks(df):
    """cross_checks 표 -> 영어 (열 이름 · 항목 · 판정 · 설정/관측/기준 문구)."""
    df = df.rename(columns={"항목": "Check", "설정": "Setting", "관측": "Observed", "판정": "Verdict", "기준": "Rule"})
    for c in ("Check", "Setting", "Observed", "Rule"):
        if c in df:
            df[c] = df[c].map(en_text)
    if "Verdict" in df:
        df["Verdict"] = df["Verdict"].map(lambda v: VERDICT_EN.get(v, v))
    return df
