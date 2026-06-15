import cv2
import numpy as np

# ==============================================================================
# [파라미터]
# ==============================================================================
GRID_COLS = 12
GRID_ROWS = 8
SPOT_MIN_AREA = 3
SPOT_MAX_AREA = 300
MIN_SPOTS_PER_CELL = 2
HULL_PADDING = 6
ROI_SHRINK = 0.03         # 검출된 ROI 안쪽으로 살짝 줄여 테두리 잡음 제거
DRAW_ROI_BOX = True       # ROI 경계 시각화 여부 (디버깅용)
#추가
INNER_MARGIN_X = 0.03      # 좌우 3% 
INNER_MARGIN_Y = 0.04      # 상하 4%


def detect_inner_roi(gray):
    """
    플레이트의 '내부 밝은 사각형 영역'을 자동 검출.
    Otsu로 밝은 영역을 분리하고 모폴로지로 콜로니 점들을 메워 큰 덩어리화한 후,
    이미지 안쪽에서 가장 큰 사각형을 찾는다.
    """
    h, w = gray.shape
    img_area = h * w

    # 1) 가벼운 블러 후 Otsu 이진화 — 밝은 영역(=플레이트 안쪽) 추출
    blur = cv2.GaussianBlur(gray, (9, 9), 0)
    _, bright = cv2.threshold(blur, 0, 255,
                              cv2.THRESH_BINARY + cv2.THRESH_OTSU)

    # 2) 모폴로지 클로징 → 콜로니 점(어두운 부분)을 메워 큰 덩어리로 만듦
    k_close = cv2.getStructuringElement(cv2.MORPH_RECT, (35, 35))
    bright = cv2.morphologyEx(bright, cv2.MORPH_CLOSE, k_close)

    # 3) 가장자리 노이즈 제거 (작은 침식)
    bright = cv2.erode(bright,
                       cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5)),
                       iterations=2)

    # 4) 가장 큰 사각형(전체 이미지 제외)을 찾음
    contours, _ = cv2.findContours(bright, cv2.RETR_EXTERNAL,
                                   cv2.CHAIN_APPROX_SIMPLE)

    best = None
    best_score = 0
    for c in contours:
        x, y, cw, ch = cv2.boundingRect(c)
        rect_area = cw * ch
        cnt_area = cv2.contourArea(c)

        # 너무 작거나(잡음) 너무 큰(전체 이미지) 영역 제외
        if not (0.25 * img_area < rect_area < 0.92 * img_area):
            continue
        # 사각형성 검사: 영역이 bounding box를 충분히 채워야 함
        if rect_area == 0 or cnt_area / rect_area < 0.6:
            continue
        # 가로/세로 비율이 너무 극단적이면 제외
        ar = cw / ch
        if ar < 1.1 or ar > 2.2:
            continue

        if rect_area > best_score:
            best_score = rect_area
            best = (x, y, cw, ch)

    if best is None:
        # 검출 실패 시 fallback (이미지 안쪽으로 6%)
        m = int(min(h, w) * 0.06)
        return m, m, w - 2 * m, h - 2 * m

    x, y, cw, ch = best
    sx = int(cw * ROI_SHRINK)
    sy = int(ch * ROI_SHRINK)
    return x + sx, y + sy, cw - 2 * sx, ch - 2 * sy


def process_colony_plate(image_path):
    src = cv2.imread(image_path)
    if src is None:
        print("이미지를 불러올 수 없습니다.")
        return None, None

    result = src.copy()
    gray = cv2.cvtColor(src, cv2.COLOR_BGR2GRAY)
    H, W = gray.shape

    # --------------------------------------------------------------------------
    # 1) 플레이트 내부(밝은 사각형) 자동 검출
    # --------------------------------------------------------------------------
    rx, ry, rw, rh = detect_inner_roi(gray)
    mx = int(rw * INNER_MARGIN_X)
    my = int(rh * INNER_MARGIN_Y)

    rx += mx
    ry += my
    rw -= 2 * mx
    rh -= 2 * my

    print(f"■ ROI: x={rx}, y={ry}, w={rw}, h={rh}")

    roi_mask = np.zeros_like(gray)

    cv2.rectangle(
        roi_mask,
        (rx, ry),
        (rx + rw, ry + rh),
        255,
        -1
)

    if DRAW_ROI_BOX:
        cv2.rectangle(result, (rx, ry), (rx + rw, ry + rh), (0, 255, 255), 2)

    # --------------------------------------------------------------------------
    # 2) ROI 내부에서만 스팟 검출
    # --------------------------------------------------------------------------
    roi_gray = gray[ry:ry + rh, rx:rx + rw]
    blurred = cv2.GaussianBlur(roi_gray, (5, 5), 0)

    spot_bin_roi = cv2.adaptiveThreshold(
        blurred, 255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY_INV,
        21, 8
    )
    spot_bin_roi = cv2.morphologyEx(
        spot_bin_roi, cv2.MORPH_OPEN,
        cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    )

    spot_bin = np.zeros((H, W), dtype=np.uint8)
    spot_bin[ry:ry + rh, rx:rx + rw] = spot_bin_roi
    spot_bin = cv2.bitwise_and(spot_bin, roi_mask)

    contours, _ = cv2.findContours(spot_bin, cv2.RETR_EXTERNAL,
                                   cv2.CHAIN_APPROX_SIMPLE)
    spots = []
    for c in contours:
        area = cv2.contourArea(c)
        if SPOT_MIN_AREA < area < SPOT_MAX_AREA:
            M = cv2.moments(c)
            if M["m00"] > 0:
                cx = int(M["m10"] / M["m00"])
                cy = int(M["m01"] / M["m00"])
                # ROI 안쪽에 있는 것만 사용
                if rx < cx < rx + rw and ry < cy < ry + rh:
                    spots.append((cx, cy))

    print(f"■ ROI 내 검출된 스팟: {len(spots)}개")

    # --------------------------------------------------------------------------
    # 3) ROI를 12×8 격자로 분할 → 각 셀이 하나의 콜로니 집단
    # --------------------------------------------------------------------------
    cell_w = rw / GRID_COLS
    cell_h = rh / GRID_ROWS

    cells = {}
    for (sx_, sy_) in spots:
        col = int((sx_ - rx) / cell_w)
        row = int((sy_ - ry) / cell_h)
        if 0 <= col < GRID_COLS and 0 <= row < GRID_ROWS:
            cells.setdefault((row, col), []).append((sx_, sy_))

    # --------------------------------------------------------------------------
    # 4) 각 셀별 → 빨간 점 + 파란 외곽선 + 번호
    # --------------------------------------------------------------------------
    colony_count = 0
    for row in range(GRID_ROWS):
        for col in range(GRID_COLS):
            cell_spots = cells.get((row, col), [])
            if len(cell_spots) < MIN_SPOTS_PER_CELL:
                continue

            colony_count += 1

            # [빨간 점]
            for p in cell_spots:
                cv2.circle(result, p, 4, (0, 0, 255), -1)

            # [파란 외곽선] convex hull + 바깥쪽으로 확장
            pts = np.array(cell_spots, dtype=np.int32).reshape(-1, 1, 2)
            if len(cell_spots) >= 3:
                hull = cv2.convexHull(pts)
                M = cv2.moments(hull)
                if M["m00"] > 0:
                    ccx = M["m10"] / M["m00"]
                    ccy = M["m01"] / M["m00"]
                    expanded = []
                    for p in hull[:, 0, :]:
                        vx, vy = p[0] - ccx, p[1] - ccy
                        norm = np.sqrt(vx * vx + vy * vy) + 1e-6
                        nx = int(p[0] + (vx / norm) * HULL_PADDING)
                        ny = int(p[1] + (vy / norm) * HULL_PADDING)
                        expanded.append([nx, ny])
                    hull = np.array(expanded, dtype=np.int32).reshape(-1, 1, 2)
                cv2.drawContours(result, [hull], -1, (255, 0, 0), 2)
            else:
                cv2.line(result, cell_spots[0], cell_spots[1], (255, 0, 0), 2)
                hull = pts

            # [번호]
            M = cv2.moments(hull)
            if M["m00"] > 0:
                tx = int(M["m10"] / M["m00"]) - 8
                ty = int(M["m01"] / M["m00"]) + 5
                cv2.putText(result, str(colony_count), (tx, ty),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 200, 0), 1)

    print(f"■ 최종 마킹된 콜로니 집단: {colony_count}개")
    return result, spot_bin


# ==============================================================================
# 실행
# ==============================================================================
if __name__ == "__main__":
    image_path = "colonies.jpg"
    result, spot_bin = process_colony_plate(image_path)

    if result is not None:
        cv2.imwrite("final_result.png", result)
        cv2.imshow("1. Spot Binary", spot_bin)
        cv2.imshow("2. Final Result", result)
        cv2.waitKey(0)
        cv2.destroyAllWindows()
