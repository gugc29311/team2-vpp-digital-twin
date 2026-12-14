# -*- coding: utf-8 -*-
"""
주문 입력.

  load_orders(path)   : CSV -> Order 리스트 (검증 모드). 엑셀 저장 CSV(BOM) 도 읽도록 utf-8-sig 사용.
  random_order(...)   : 확률적 주문 1건 생성 (random 모드). 부품 크기는 PART_CATALOG (부품 종류별 크기) 에서,
                        PART_CATALOG 가 None 이면 예전처럼 ORDER_AREA_MM2 · ORDER_HEIGHT_MM 에서 뽑음.
  sample_part_geometry(...) : 카탈로그 부품 종류 1개의 (가로, 세로, 높이) 추출 [2026-12-14]

CSV 필수 열: order_id, product_id, arrival_time, quantity, material, due_date, priority
CSV 선택 열: area_mm2, height_mm  (면적 기준 배치 / height 출력시간 모드에서는 필수)
             required_process   (필요한 후공정, ';' 로 구분. 비우거나 ALL = 전체 후공정) [명세서 4절]
  estimate_build_time(height_mm, cfg) : 주문 부품 1개의 예상 출력시간 [h] (Estimated Build Time, 명세서 4절)
"""
import csv
import math

from src.entities.order import Order
from src.utils.random_utils import mean, sample

REQUIRED = ("order_id", "product_id", "arrival_time", "quantity", "material", "due_date", "priority")


def _opt_float(row, key):
    v = (row.get(key) or "").strip()
    return float(v) if v else None


def load_orders(file_path):
    orders, seen = [], set()
    with open(file_path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        header = [h.strip() for h in (reader.fieldnames or [])]
        missing = [c for c in REQUIRED if c not in header]
        if missing:
            raise ValueError(f"{file_path}: 필수 열 누락 {missing} (현재 열 {header})")
        for line_no, raw in enumerate(reader, start=2):
            row = {k.strip(): (v.strip() if isinstance(v, str) else v) for k, v in raw.items()}
            try:
                order = Order(
                    order_id=row["order_id"],
                    product_id=row["product_id"],
                    arrival_time=float(row["arrival_time"]),
                    quantity=int(row["quantity"]),
                    material=row["material"],
                    due_date=float(row["due_date"]),
                    priority=row["priority"] or "NORMAL",
                    area_mm2=_opt_float(row, "area_mm2"),
                    height_mm=_opt_float(row, "height_mm"),
                    required_process=(row.get("required_process") or "").strip() or None,
                )
            except (ValueError, TypeError) as e:
                raise ValueError(f"{file_path} {line_no}행: {e}") from None
            if order.order_id in seen:
                raise ValueError(f"{file_path} {line_no}행: order_id 중복 {order.order_id}")
            seen.add(order.order_id)
            orders.append(order)
    return sorted(orders, key=lambda o: o.arrival_time)


def estimate_build_time(height_mm, cfg):
    """
    예상 출력시간 [h] = 부품 1개를 단독 출력한다고 볼 때 (명세서 4절 Estimated Build Time).
      height 모드: 셋업 평균 + ceil(높이 / 층 두께) x 층당 시간 평균  (simulation._build_time 과 같은 식, 난수 없음)
      fixed 모드 : VPP_BUILD_TIME 평균
    실제 출력시간은 같은 배치의 최대 높이로 정해지므로 이 값 이상이 된다.
    """
    if cfg.VPP_BUILD_TIME_MODE == "fixed":
        return mean(cfg.VPP_BUILD_TIME)
    if height_mm is None:
        return None
    layers = math.ceil(round(height_mm / cfg.LAYER_THICKNESS_MM, 9))
    return mean(cfg.BUILD_SETUP_TIME) + layers * mean(cfg.TIME_PER_LAYER)


def check_orders_for_config(orders, cfg):
    """설정이 요구하는 주문 속성이 CSV 에 있는지 확인 (실행 도중이 아니라 시작 전에 실패하도록)."""
    need_area = cfg.BUILD_PLATE_AREA_MM2 is not None
    need_height = cfg.VPP_BUILD_TIME_MODE == "height"
    for o in orders:
        if need_area and o.area_mm2 is None:
            raise ValueError(f"{o.order_id}: 면적 기준 배치를 쓰려면 area_mm2 필요")
        if need_height and o.height_mm is None:
            raise ValueError(f"{o.order_id}: height 출력시간 모드에는 height_mm 필요")
        if need_area and o.area_mm2 > cfg.BUILD_PLATE_AREA_MM2:
            raise ValueError(f"{o.order_id}: 부품 면적 {o.area_mm2} > 플레이트 면적 {cfg.BUILD_PLATE_AREA_MM2}")


def size_factor(cfg, key, area_mm2):
    """
    부품당 작업시간 배율 [2026-12-14] = (부품 바닥 면적 / 기준 면적) ^ 지수.
      PART_TIME_SIZE_SCALING = {"ref_area_mm2": 기준 면적, "exponent": {설정 키: 지수}}
      지수 1   = 시간이 면적에 비례 (서포트 제거·표면처리: 손으로 다듬는 표면이 넓어짐)
      지수 0.5 = 시간이 길이에 비례 (검사·포장·탈거: 재는 곳·포장 둘레·떼어 내는 길이)
    설정이 None 이거나 키가 없거나 면적을 모르면 1 (예전과 같음).
    """
    sc = cfg.PART_TIME_SIZE_SCALING
    if not sc or area_mm2 is None:
        return 1.0
    k = sc.get("exponent", {}).get(key)
    if k is None:
        return 1.0
    return (float(area_mm2) / float(sc["ref_area_mm2"])) ** float(k)


def pick_part_type(cfg, rng):
    """PART_CATALOG 에서 부품 종류 1개 (share 비율대로). 난수 1개 사용."""
    keys = list(cfg.PART_CATALOG)
    shares = [float(cfg.PART_CATALOG[k]["share"]) for k in keys]
    total = sum(shares)
    return keys[int(rng.choice(len(keys), p=[s / total for s in shares]))]


def sample_part_geometry(cfg, ptype, rng):
    """카탈로그 부품 종류 ptype 의 (가로, 세로, 높이) [mm]. 난수 순서: 가로 -> 세로 -> 높이."""
    spec = cfg.PART_CATALOG[ptype]
    return sample(spec["width_mm"], rng), sample(spec["depth_mm"], rng), sample(spec["height_mm"], rng)


def random_order(idx, now, cfg, rng, cal):
    """
    random 모드 주문 1건.
    난수 소비 순서 (순서를 바꾸면 결과 재현이 깨짐):
      PART_CATALOG 있음 : 부품 종류 -> 가로 -> 세로 -> 높이 -> 재료 -> 긴급 여부 -> 납기 여유 -> 수량  [2026-12-14]
      PART_CATALOG None : 면적 -> 높이 -> 재료 -> 긴급 여부 -> 납기 여유 -> 수량 (예전 방식)
    납기 = 도착 후 '근무시간' slack 이 지난 시각 [공통7: 근무일 기준]
    """
    width = depth = None
    product = "RANDOM"
    if cfg.PART_CATALOG:
        product = pick_part_type(cfg, rng)
        width, depth, height = sample_part_geometry(cfg, product, rng)
        area = width * depth
    else:
        area = sample(cfg.ORDER_AREA_MM2, rng)
        height = sample(cfg.ORDER_HEIGHT_MM, rng)
    mats = list(cfg.ORDER_MATERIALS)
    if len(mats) == 1:
        material = mats[0]
    else:
        probs = [cfg.ORDER_MATERIALS[m] for m in mats]
        material = mats[int(rng.choice(len(mats), p=[p / sum(probs) for p in probs]))]
    urgent = cfg.URGENT_PROBABILITY > 0 and rng.random() < cfg.URGENT_PROBABILITY
    slack = sample(cfg.DUE_DATE_SLACK_URGENT if urgent else cfg.DUE_DATE_SLACK_NORMAL, rng)
    qty = max(1, int(round(sample(cfg.ORDER_QUANTITY, rng))))
    return Order(
        order_id=f"R{idx:06d}", product_id=product, arrival_time=now, quantity=qty, material=material,
        due_date=cal.add_work_hours(now, slack), priority="URGENT" if urgent else "NORMAL",
        area_mm2=area, height_mm=height, width_mm=width, depth_mm=depth,
    )
