# -*- coding: utf-8 -*-
"""
빌드 플레이트 2D 배치 (직사각형 부품을 정사각 플레이트에 놓기) [2026-12-14].

부품을 실제 SLA 크기(PART_CATALOG: 바닥 가로 × 세로)로 바꾸면 '면적 합 <= 플레이트 면적'만으로는
실제로 다 올라가는지 보장되지 않는다 (예: 560×380 + 450×300 은 면적 합이 600×600 보다 작지만 같이 못 놓음).
그래서 배치(Batch)에 부품을 더할 때 이 배치로 실제 놓을 수 있는지 확인한다 (PLATE_PART_GAP_MM 설정).

방법: Skyline (아래-왼쪽 우선), 큰 부품부터, 부품마다 90° 회전 허용, 부품 사이·가장자리 간격 gap.
      휴리스틱이라 '놓을 수 있는데 못 찾는' 경우가 드물게 있지만, 찾은 배치는 항상 겹침 없이 판 안에 있다.

  pack(items, side, gap) -> [(x, y, w, d) 또는 None]   items = [(가로, 세로)] (입력 순서대로 결과)
  fits(items, side, gap) -> 모두 놓이면 True
"""


def pack(items, side, gap):
    """items = [(가로, 세로)] -> 입력 순서대로 [(x, y, 놓인 가로, 놓인 세로) 또는 None]. 좌표는 판 왼쪽 아래 기준 [mm]."""
    order = sorted(range(len(items)), key=lambda i: -(items[i][0] * items[i][1]))
    sky = [[0.0, float(side), 0.0]]                 # 구간 [x, 폭, 높이]. 칸 = 앞쪽 간격 + 부품
    out = [None] * len(items)
    for idx in order:
        pw, pd = float(items[idx][0]), float(items[idx][1])
        best = None
        for fw, fd in ((pw, pd), (pd, pw)) if abs(pw - pd) > 1e-9 else ((pw, pd),):
            w, dh = fw + gap, fd + gap
            for i in range(len(sky)):
                x = sky[i][0]
                if x + w + gap > side + 1e-9:          # 오른쪽 가장자리 간격까지
                    break
                y, cover, j = 0.0, 0.0, i
                while cover < w - 1e-9 and j < len(sky):
                    y = max(y, sky[j][2])
                    cover += sky[j][1]
                    j += 1
                if cover < w - 1e-9 or y + dh + gap > side + 1e-9:
                    continue
                if best is None or (y, x) < best[:2]:
                    best = (y, x, fw, fd)
        if best is None:
            continue
        y, x, fw, fd = best
        out[idx] = (x + gap, y + gap, fw, fd)
        w, dh = fw + gap, fd + gap
        new = []
        for sx, sw, sy in sky:
            ex = sx + sw
            if ex <= x + 1e-9 or sx >= x + w - 1e-9:
                new.append([sx, sw, sy])
                continue
            if sx < x:
                new.append([sx, x - sx, sy])
            if ex > x + w:
                new.append([x + w, ex - x - w, sy])
        new.append([x, w, y + dh])
        new.sort()
        sky = []
        for seg in new:
            if sky and abs(sky[-1][2] - seg[2]) < 1e-9:
                sky[-1][1] += seg[1]
            else:
                sky.append(seg)
    return out


def fits(items, side, gap):
    return all(p is not None for p in pack(items, side, gap))
