"""Local, reference-based sketch comparison using OpenCV.

This produces a *similarity score*, not a judgement of artistic ability. Small
freehand wobble and stroke-width differences are tolerated; repeated, visible
shape and placement differences still affect the score. No paid API is called.
"""
import math
import uuid
from pathlib import Path

import cv2
import numpy as np
from django.conf import settings

CANVAS = 512
DEFAULT_LEVEL = 'intermediate'
# These tolerances are fixed across learner levels: every sketch is hand-drawn.
HUMAN_TOLERANCE_PX = 10
STROKE_BAND_RADIUS = 2
LINEWORK_TOLERANCE_PX = 5
REFERENCE_WEIGHTS = {
    'form': 0.38, 'linework': 0.19, 'internal_detail': 0.15,
    'proportion': 0.08, 'page_scale': 0.06, 'page_placement': 0.05,
    'tone': 0.06, 'stroke_density': 0.03,
}
LEVEL_CONFIGS = {
    'beginner': {
        'weights': {
            'form': 0.43, 'linework': 0.18, 'internal_detail': 0.10,
            'proportion': 0.12, 'page_scale': 0.07, 'page_placement': 0.06,
            'tone': 0.02, 'stroke_density': 0.02,
        },
        'targets': {
            'form': 65, 'linework': 55, 'internal_detail': 35,
            'proportion': 55, 'page_scale': 55, 'page_placement': 55,
            'tone': 35, 'stroke_density': 40,
        },
    },
    'intermediate': {
        'weights': {
            'form': 0.38, 'linework': 0.19, 'internal_detail': 0.15,
            'proportion': 0.08, 'page_scale': 0.06, 'page_placement': 0.05,
            'tone': 0.06, 'stroke_density': 0.03,
        },
        'targets': {
            'form': 78, 'linework': 72, 'internal_detail': 58,
            'proportion': 72, 'page_scale': 68, 'page_placement': 68,
            'tone': 60, 'stroke_density': 55,
        },
    },
    'advanced': {
        'weights': {
            'form': 0.30, 'linework': 0.19, 'internal_detail': 0.19,
            'proportion': 0.10, 'page_scale': 0.06, 'page_placement': 0.05,
            'tone': 0.08, 'stroke_density': 0.03,
        },
        'targets': {
            'form': 90, 'linework': 85, 'internal_detail': 82,
            'proportion': 86, 'page_scale': 80, 'page_placement': 80,
            'tone': 78, 'stroke_density': 70,
        },
    },
}
METRIC_LABELS = {
    'form': 'Overall shape',
    'linework': 'Contour match',
    'internal_detail': 'Interior details',
    'proportion': 'Proportions',
    'page_scale': 'Scale on page',
    'page_placement': 'Placement on page',
    'tone': 'Shading & tone',
    'stroke_density': 'Stroke density',
}
def normalize_skill_level(skill_level):
    value = str(skill_level or DEFAULT_LEVEL).strip().lower()
    return value if value in LEVEL_CONFIGS else DEFAULT_LEVEL


def _clamp(value, low=0.0, high=1.0):
    if value is None or not math.isfinite(value):
        return low
    return max(low, min(high, float(value)))


def _band(error, full, half, zero):
    """Piecewise score with a full-credit tolerance for small human variation."""
    if error <= full:
        return 1.0
    if error <= half:
        return 1.0 - 0.5 * (error - full) / max(half - full, 1e-9)
    if error <= zero:
        return 0.5 * (1.0 - (error - half) / max(zero - half, 1e-9))
    return 0.0


def _read_image(path):
    """Decode safely, including Windows paths containing non-ASCII characters."""
    encoded = np.fromfile(str(path), dtype=np.uint8)
    if not encoded.size:
        raise ValueError('The image file is empty.')
    image = cv2.imdecode(encoded, cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError('Unsupported or corrupt image file.')
    return image


def _order_quad(points):
    points = np.asarray(points, dtype=np.float32).reshape(4, 2)
    sums = points.sum(axis=1)
    differences = np.diff(points, axis=1).reshape(-1)
    return np.array([
        points[np.argmin(sums)],       # top-left
        points[np.argmin(differences)],# top-right
        points[np.argmax(sums)],       # bottom-right
        points[np.argmax(differences)],# bottom-left
    ], dtype=np.float32)


def _rectify_page(image):
    """Perspective-correct a clearly visible sheet; leave ambiguous images alone."""
    height, width = image.shape[:2]
    scale = min(1.0, 1200.0 / max(height, width))
    sample = cv2.resize(image, None, fx=scale, fy=scale,
                        interpolation=cv2.INTER_AREA) if scale < 1 else image
    sample_h, sample_w = sample.shape[:2]
    gray = cv2.cvtColor(sample, cv2.COLOR_BGR2GRAY)
    gray = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(gray, 25, 85)
    edges = cv2.dilate(edges, np.ones((3, 3), np.uint8), iterations=1)
    contours, _ = cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)

    candidate = None
    for contour in sorted(contours, key=cv2.contourArea, reverse=True)[:20]:
        area = cv2.contourArea(contour)
        fraction = area / float(sample_w * sample_h)
        if fraction < 0.22 or fraction > 0.97:
            continue
        perimeter = cv2.arcLength(contour, True)
        polygon = cv2.approxPolyDP(contour, 0.018 * perimeter, True)
        if len(polygon) != 4 or not cv2.isContourConvex(polygon):
            continue
        quad = _order_quad(polygon)
        margin_x, margin_y = sample_w * 0.012, sample_h * 0.012
        if (np.any(quad[:, 0] < margin_x) or np.any(quad[:, 0] > sample_w - margin_x)
                or np.any(quad[:, 1] < margin_y) or np.any(quad[:, 1] > sample_h - margin_y)):
            continue
        tl, tr, br, bl = quad
        page_w = max(np.linalg.norm(br - bl), np.linalg.norm(tr - tl))
        page_h = max(np.linalg.norm(tr - br), np.linalg.norm(tl - bl))
        aspect = page_w / max(page_h, 1.0)
        if not 0.38 <= aspect <= 2.6:
            continue
        # A large rectangle inside a clean drawing can also form a quadrilateral.
        # Accept it as paper only when the enclosed surface differs from its
        # surrounding photo background (brightness or color saturation).
        polygon_mask = np.zeros((sample_h, sample_w), np.uint8)
        cv2.fillConvexPoly(polygon_mask, np.round(quad).astype(np.int32), 1)
        radius = max(3, int(min(sample_h, sample_w) * 0.015))
        interior = cv2.erode(
            polygon_mask,
            cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (radius * 2 + 1, radius * 2 + 1)),
        ) > 0
        expanded = cv2.dilate(polygon_mask, np.ones((7, 7), np.uint8)) > 0
        exterior_ring = expanded & (polygon_mask == 0)
        if interior.sum() < 1000 or exterior_ring.sum() < 100:
            continue
        original_gray = cv2.cvtColor(sample, cv2.COLOR_BGR2GRAY)
        hsv = cv2.cvtColor(sample, cv2.COLOR_BGR2HSV)
        light_delta = abs(float(np.median(original_gray[interior])) -
                          float(np.median(original_gray[exterior_ring])))
        saturation_delta = abs(float(np.median(hsv[:, :, 1][interior])) -
                               float(np.median(hsv[:, :, 1][exterior_ring])))
        if light_delta < 18 and saturation_delta < 14:
            continue
        # A tiny inward margin keeps a pencil/object touching the paper edge
        # from leaking into the rectified drawing.
        center = quad.mean(axis=0)
        quad = center + (quad - center) * 0.988
        candidate = (quad, page_w, page_h)
        break

    if candidate is None:
        return image, {'detected': False, 'confidence': 0.0}

    quad, page_w, page_h = candidate
    out_w = int(np.clip(page_w, 600, 1400))
    out_h = int(np.clip(page_h * out_w / max(page_w, 1.0), 600, 1800))
    destination = np.array([
        [0, 0], [out_w - 1, 0],
        [out_w - 1, out_h - 1], [0, out_h - 1],
    ], dtype=np.float32)
    transform = cv2.getPerspectiveTransform(quad, destination)
    rectified = cv2.warpPerspective(
        sample, transform, (out_w, out_h),
        flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE,
    )
    return rectified, {'detected': True, 'confidence': 0.85}


def _remove_repeated_rules(ink, gray):
    """Suppress long, regularly-spaced notebook lines without deleting sketches."""
    height, width = ink.shape
    output = ink.copy()
    gray_output = gray.copy()
    removed = {'horizontal': 0, 'vertical': 0}

    def find_repeated_lines(horizontal):
        length = width if horizontal else height
        thickness = height if horizontal else width
        kernel_length = max(40, int(length * 0.48))
        kernel = (np.ones((1, kernel_length), np.uint8) if horizontal
                  else np.ones((kernel_length, 1), np.uint8))
        # Notebook rules are often too pale for Otsu's foreground mask, so find
        # long regular lines from the normalized luminance image independently.
        pale_line_source = (gray < 248).astype(np.uint8)
        detected = cv2.morphologyEx(pale_line_source, cv2.MORPH_OPEN, kernel)
        projection = detected.sum(axis=1 if horizontal else 0)
        active = np.where(projection >= length * 0.45)[0]
        if len(active) < 4:
            return None, 0
        groups = []
        start = previous = int(active[0])
        for value in active[1:]:
            value = int(value)
            if value > previous + 2:
                groups.append((start, previous))
                start = value
            previous = value
        groups.append((start, previous))
        centers = np.array([(a + b) / 2 for a, b in groups], dtype=np.float32)
        if len(centers) < 4:
            return None, 0
        spacing = np.diff(centers)
        if len(spacing) < 3:
            return None, 0
        base_spacing = float(np.median(spacing))
        if base_spacing < max(7, thickness * 0.008):
            return None, 0
        # Sketch strokes can cover a ruled line, creating gaps of 2x/3x the
        # notebook spacing. Treat those as missing repeats, not irregular paper.
        multiples = np.maximum(1, np.rint(spacing / base_spacing))
        residuals = np.abs(spacing - multiples * base_spacing) / base_spacing
        regularity = float(np.median(residuals))
        ordinary_gaps = np.count_nonzero(multiples == 1)
        if regularity > 0.22 or ordinary_gaps < 3:
            return None, 0
        return detected, len(groups)

    horizontal, h_count = find_repeated_lines(True)
    vertical, v_count = find_repeated_lines(False)
    for detected, horizontal_flag, number in ((horizontal, True, h_count), (vertical, False, v_count)):
        if detected is None:
            continue
        line_mask = cv2.dilate(detected, np.ones((3, 3), np.uint8)) > 0
        output[line_mask] = 0
        gray_output[line_mask] = 255
        removed['horizontal' if horizontal_flag else 'vertical'] = number
    return output, gray_output, removed


def _remove_margin_distractions(ink, gray, image):
    """Remove only isolated, thick, elongated objects touching the photo edge."""
    height, width = ink.shape
    count, labels, stats, centroids = cv2.connectedComponentsWithStats(ink, 8)
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    saturation = hsv[:, :, 1]
    pixel_counts = np.bincount(labels.ravel(), minlength=count)
    saturation_sums = np.bincount(labels.ravel(), weights=saturation.ravel(), minlength=count)
    cleaned = ink.copy()
    clean_gray = gray.copy()
    removed = 0
    for component in range(1, count):
        x, y, box_w, box_h, area = stats[component]
        long_side, short_side = max(box_w, box_h), max(1, min(box_w, box_h))
        touches_margin = (x <= width * 0.025 or y <= height * 0.025
                          or x + box_w >= width * 0.975
                          or y + box_h >= height * 0.975)
        mean_saturation = saturation_sums[component] / max(1, pixel_counts[component])
        if (touches_margin and long_side >= min(height, width) * 0.30
                and long_side / short_side >= 9 and area >= 350
                and (short_side >= 5 or mean_saturation >= 24)):
            region = labels == component
            cleaned[region] = 0
            clean_gray[region] = 255
            removed += 1
    return cleaned, clean_gray, removed


def _preprocess(image):
    """Flatten illumination and extract drawing marks while filtering paper/photo artifacts."""
    image, page_info = _rectify_page(image)
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    height, width = gray.shape
    if max(height, width) > 1400:
        scale = 1400.0 / max(height, width)
        image = cv2.resize(image, None, fx=scale, fy=scale,
                           interpolation=cv2.INTER_AREA)
        gray = cv2.resize(gray, None, fx=scale, fy=scale,
                          interpolation=cv2.INTER_AREA)
        height, width = gray.shape

    # Estimate paper polarity from a border band. Division by a smoothed
    # background compensates for shadows and uneven phone-camera lighting.
    border = np.concatenate((gray[0, :], gray[-1, :], gray[:, 0], gray[:, -1]))
    signal = gray if float(np.median(border)) >= 127 else 255 - gray
    sigma = max(15, min(height, width) // 20)
    background = cv2.GaussianBlur(signal, (0, 0), sigma)
    normalized = cv2.divide(signal, background, scale=255)
    normalized = cv2.GaussianBlur(normalized, (3, 3), 0)
    _, threshold = cv2.threshold(
        normalized, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU
    )
    ink = (threshold == 0).astype(np.uint8)
    # Grayscale Otsu can miss bright colored pencils. Saturated marks are
    # included as foreground even when their luminance is close to the paper.
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    border_saturation = np.median(np.concatenate((hsv[0, :, 1], hsv[-1, :, 1],
                                                  hsv[:, 0, 1], hsv[:, -1, 1])))
    color_threshold = max(42, float(border_saturation) + 22)
    colored_marks = ((hsv[:, :, 1] >= color_threshold) &
                     (hsv[:, :, 2] >= 40)).astype(np.uint8)
    ink = np.maximum(ink, colored_marks)
    ink, normalized, rules_removed = _remove_repeated_rules(ink, normalized)
    ink, normalized, margin_objects_removed = _remove_margin_distractions(
        ink, normalized, image
    )

    # Preserve short graphite and colored-pencil marks; discard isolated sensor specks.
    count, labels, stats, _ = cv2.connectedComponentsWithStats(ink, 8)
    cleaned = np.zeros_like(ink)
    minimum_area = max(4, int(0.000008 * height * width))
    for component in range(1, count):
        if stats[component, cv2.CC_STAT_AREA] >= minimum_area:
            cleaned[labels == component] = 1
    info = {
        'page_detected': page_info['detected'],
        'page_detection_confidence': page_info['confidence'],
        'ruled_lines_removed': rules_removed,
        'margin_objects_removed': margin_objects_removed,
    }
    return cleaned, normalized, info


def _largest_contour(mask, epsilon=0.0):
    contours, _ = cv2.findContours(
        (mask > 0).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE
    )
    if not contours:
        return None
    contour = max(contours, key=cv2.contourArea)
    if epsilon:
        perimeter = cv2.arcLength(contour, True)
        if perimeter:
            contour = cv2.approxPolyDP(contour, epsilon * perimeter, True)
    return contour


def _waviness(mask):
    """Outline roughness for transparency only; it is not a score deduction."""
    contour = _largest_contour(mask)
    if contour is None or len(contour) < 8:
        return 1.0
    smooth = _largest_contour(mask, epsilon=0.02)
    if smooth is None:
        return 1.0
    return float(cv2.arcLength(contour, True) /
                 max(cv2.arcLength(smooth, True), 1.0))


def _normalize(image):
    """Rectify paper, suppress capture artifacts, and fit art into a common frame."""
    source_height, source_width = image.shape[:2]
    source_aspect = source_width / max(1, source_height)
    sample_scale = min(1.0, 1000.0 / max(source_height, source_width))
    sample = cv2.resize(image, None, fx=sample_scale, fy=sample_scale,
                        interpolation=cv2.INTER_AREA) if sample_scale < 1 else image
    source_gray = cv2.cvtColor(sample, cv2.COLOR_BGR2GRAY)
    band = max(2, int(min(source_gray.shape) * 0.03))
    source_border = np.concatenate((source_gray[:band, :].ravel(),
                                    source_gray[-band:, :].ravel(),
                                    source_gray[:, :band].ravel(),
                                    source_gray[:, -band:].ravel()))
    ink, gray, capture = _preprocess(image)
    height, width = ink.shape
    ys, xs = np.where(ink > 0)
    blank_mask = np.zeros((CANVAS, CANVAS), np.uint8)
    blank_gray = np.full((CANVAS, CANVAS), 255, np.uint8)
    blank_meta = {
        'blank': True, 'aspect': 1.0, 'size_ratio': 0.0,
        'cx': 0.5, 'cy': 0.5, 'ink_ratio': 0.0, 'waviness': 1.0,
        'source_aspect': float(source_aspect),
        'source_width': int(source_width), 'source_height': int(source_height),
        'source_border_median': float(np.median(source_border)),
        'source_border_std': float(np.std(source_border)),
        **capture,
    }
    if len(xs) < 30:
        return blank_mask, blank_gray, blank_meta

    x0, x1 = int(xs.min()), int(xs.max()) + 1
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    bbox_w, bbox_h = x1 - x0, y1 - y0
    subject_cx = (x0 + x1) / (2 * width)
    subject_cy = (y0 + y1) / (2 * height)
    raw_size_ratio = (bbox_w * bbox_h) / max(1, width * height)
    margin = int(max(bbox_w, bbox_h) * 0.06) + 2
    x0, y0 = max(0, x0 - margin), max(0, y0 - margin)
    x1, y1 = min(width, x1 + margin), min(height, y1 + margin)

    crop_mask = ink[y0:y1, x0:x1]
    crop_gray = gray[y0:y1, x0:x1]
    crop_h, crop_w = crop_mask.shape
    scale = min((CANVAS - 40) / crop_w, (CANVAS - 40) / crop_h)
    new_w = max(1, int(round(crop_w * scale)))
    new_h = max(1, int(round(crop_h * scale)))
    resized_mask = cv2.resize(crop_mask, (new_w, new_h),
                              interpolation=cv2.INTER_NEAREST)
    resized_gray = cv2.resize(crop_gray, (new_w, new_h),
                              interpolation=cv2.INTER_AREA)
    ox, oy = (CANVAS - new_w) // 2, (CANVAS - new_h) // 2
    mask = np.zeros((CANVAS, CANVAS), np.uint8)
    gray_canvas = np.full((CANVAS, CANVAS), 255, np.uint8)
    mask[oy:oy + new_h, ox:ox + new_w] = resized_mask
    gray_canvas[oy:oy + new_h, ox:ox + new_w] = resized_gray

    # Use the ink bounding-box centre rather than the ink centroid: shading or
    # darker strokes on one side must not shift the measured subject position.
    return mask, gray_canvas, {
        'blank': False,
        'aspect': float(bbox_w / max(1, bbox_h)),
        'size_ratio': float(raw_size_ratio),
        'cx': float(subject_cx),
        'cy': float(subject_cy),
        'ink_ratio': float(ink.mean()),
        'waviness': _waviness(mask),
        'source_aspect': float(source_aspect),
        'source_width': int(source_width),
        'source_height': int(source_height),
        'source_border_median': float(np.median(source_border)),
        'source_border_std': float(np.std(source_border)),
        **capture,
    }


def _stroke_band(mask, radius=2):
    """Allow a few pixels for line thickness and ordinary hand wobble."""
    binary = (mask > 0).astype(np.uint8)
    binary = cv2.morphologyEx(binary, cv2.MORPH_CLOSE,
                              np.ones((3, 3), np.uint8))
    return cv2.dilate(binary, np.ones((radius * 2 + 1, radius * 2 + 1), np.uint8))


def _coverage_f1(a, b, tolerance=5):
    """Symmetric fraction of each contour near the other, with pixel tolerance."""
    if not a.any() or not b.any():
        return 0.0
    kernel = np.ones((tolerance * 2 + 1, tolerance * 2 + 1), np.uint8)
    near_a = cv2.dilate(a.astype(np.uint8), kernel) > 0
    near_b = cv2.dilate(b.astype(np.uint8), kernel) > 0
    precision = ((a > 0) & near_b).sum() / float((a > 0).sum())
    recall = ((b > 0) & near_a).sum() / float((b > 0).sum())
    return float(2 * precision * recall / (precision + recall)) if precision + recall else 0.0


def _trimmed_mean(values, keep=0.9):
    if len(values) == 0:
        return 0.0
    count = max(1, int(len(values) * keep))
    # Sort and drop the largest outliers (isolated sketch marks / threshold noise).
    return float(np.sort(values)[:count].mean())


def _chamfer(a, b):
    """Symmetric nearest-ink error; robust to a few extra construction strokes."""
    distance_to_a = cv2.distanceTransform((1 - a).astype(np.uint8), cv2.DIST_L2, 3)
    distance_to_b = cv2.distanceTransform((1 - b).astype(np.uint8), cv2.DIST_L2, 3)
    a_to_b = _trimmed_mean(distance_to_b[a > 0])
    b_to_a = _trimmed_mean(distance_to_a[b > 0])
    mean_distance = (a_to_b + b_to_a) / 2
    return math.exp(-mean_distance / 14.0), mean_distance, a_to_b, b_to_a


def _shape_similarity(a, b):
    contour_a = _largest_contour(a, epsilon=0.015)
    contour_b = _largest_contour(b, epsilon=0.015)
    if contour_a is None or contour_b is None or min(len(contour_a), len(contour_b)) < 3:
        return 0.0
    try:
        difference = cv2.matchShapes(contour_a, contour_b,
                                     cv2.CONTOURS_MATCH_I1, 0)
    except cv2.error:
        return 0.0
    return _clamp(1.0 / (1.0 + 2.0 * float(difference)))


def _filled_silhouette(mask):
    """Fill visible outer components to isolate details inside the subject."""
    binary = (mask > 0).astype(np.uint8)
    contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    filled = np.zeros_like(binary)
    for contour in contours:
        if cv2.contourArea(contour) >= 20:
            cv2.drawContours(filled, [contour], -1, 1, thickness=cv2.FILLED)
    return filled


def _interior_ink(mask):
    """Return strokes safely inside the subject, excluding its outer contour."""
    silhouette = _filled_silhouette(mask)
    # Keep a generous border away from the outer contour so a wobbly silhouette
    # is not misclassified as an interior feature.
    inner = cv2.erode(silhouette, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15)))
    return ((mask > 0) & (inner > 0)).astype(np.uint8), inner


def _grid_distribution(mask, grid_size=8):
    small = cv2.resize(mask.astype(np.float32), (grid_size, grid_size),
                       interpolation=cv2.INTER_AREA).reshape(-1)
    total = float(small.sum())
    return small / total if total else small, total


def _detail_similarity(submission, reference):
    """Compare interior mark placement and amount, independent of outer edges."""
    sub_details, _ = _interior_ink(submission)
    ref_details, _ = _interior_ink(reference)
    sub_distribution, sub_total = _grid_distribution(sub_details)
    ref_distribution, ref_total = _grid_distribution(ref_details)
    if sub_total < 1 and ref_total < 1:
        return 1.0, sub_details, ref_details
    if sub_total < 1 or ref_total < 1:
        return 0.0, sub_details, ref_details

    spatial = float(np.minimum(sub_distribution, ref_distribution).sum())
    density_error = abs(math.log((sub_total + 1e-6) / (ref_total + 1e-6)))
    density = math.exp(-density_error / 0.65)
    return _clamp(0.65 * spatial + 0.35 * density), sub_details, ref_details


def _tone_similarity(submission_gray, reference_gray, submission_mask, reference_mask):
    """Compare local value/shading distributions, tolerant of page brightness."""
    sub_silhouette = _filled_silhouette(submission_mask)
    ref_silhouette = _filled_silhouette(reference_mask)
    roi = cv2.dilate(np.maximum(sub_silhouette, ref_silhouette),
                     np.ones((9, 9), np.uint8)) > 0
    if int(roi.sum()) < 50:
        return 0.0

    histograms = []
    for gray in (submission_gray, reference_gray):
        hist = cv2.calcHist([gray], [0], roi.astype(np.uint8), [24], [0, 256])
        cv2.normalize(hist, hist, alpha=1.0, norm_type=cv2.NORM_L1)
        histograms.append(hist)
    distance = cv2.compareHist(histograms[0], histograms[1], cv2.HISTCMP_BHATTACHARYYA)
    return _clamp(1.0 - float(distance))


def _band_iou(a, b, tolerance=3):
    kernel = np.ones((tolerance * 2 + 1, tolerance * 2 + 1), np.uint8)
    a = cv2.dilate(a.astype(np.uint8), kernel) > 0
    b = cv2.dilate(b.astype(np.uint8), kernel) > 0
    union = np.logical_or(a, b).sum()
    return float(np.logical_and(a, b).sum() / union) if union else 0.0


def _align(submission, reference):
    """Apply only a small, bounded rotation/translation correction.

    OpenCV's ECC matrix is an inverse map for warpAffine; using the inverse-map
    flag here is important. Alignment is kept only if it improves tolerant
    contour overlap and stays within modest limits, avoiding a warp that hides
    a real drawing error.
    """
    template = cv2.GaussianBlur(reference.astype(np.float32), (0, 0), 3)
    source = cv2.GaussianBlur(submission.astype(np.float32), (0, 0), 3)
    criteria = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 100, 1e-6)
    try:
        correlation, warp = cv2.findTransformECC(
            template, source, np.eye(2, 3, dtype=np.float32),
            cv2.MOTION_EUCLIDEAN, criteria, None, 5,
        )
    except cv2.error:
        return submission, {'applied': False, 'method': 'none', 'correlation': 0.0}

    angle = math.degrees(math.atan2(float(warp[1, 0]), float(warp[0, 0])))
    center = CANVAS / 2.0
    mapped_center_x = warp[0, 0] * center + warp[0, 1] * center + warp[0, 2]
    mapped_center_y = warp[1, 0] * center + warp[1, 1] * center + warp[1, 2]
    # Rotation matrices include large raw translation terms when expressed
    # around the image origin; constrain the actual centre displacement instead.
    translation = math.hypot(mapped_center_x - center, mapped_center_y - center)
    if correlation < 0.50 or abs(angle) > 12 or translation > CANVAS * 0.07:
        return submission, {'applied': False, 'method': 'none', 'correlation': float(correlation)}

    candidate = cv2.warpAffine(
        submission, warp, (CANVAS, CANVAS),
        flags=cv2.INTER_NEAREST | cv2.WARP_INVERSE_MAP,
        borderMode=cv2.BORDER_CONSTANT, borderValue=0,
    )
    original_overlap = _coverage_f1(_stroke_band(submission), _stroke_band(reference), 5)
    candidate_overlap = _coverage_f1(_stroke_band(candidate), _stroke_band(reference), 5)
    if candidate.sum() < 0.60 * submission.sum() or candidate_overlap < original_overlap + 0.015:
        return submission, {'applied': False, 'method': 'none', 'correlation': float(correlation)}
    return candidate, {
        'applied': True,
        'method': 'small rotation/translation',
        'correlation': round(float(correlation), 4),
        'angle_degrees': round(angle, 2),
        'translation_pixels': round(translation, 2),
    }


def _position_label(cx, cy):
    vertical = 'upper' if cy < 0.46 else 'lower' if cy > 0.54 else 'middle'
    horizontal = 'left' if cx < 0.46 else 'right' if cx > 0.54 else 'centre'
    return f'{vertical}-{horizontal}' if horizontal != 'centre' else vertical


def _mark_regions(reference, submission, freehand_tolerance=10):
    """Return up to four persistent mismatch regions, ignoring small wobble."""
    distance_to_submission = cv2.distanceTransform(
        (1 - (submission > 0).astype(np.uint8)), cv2.DIST_L2, 3
    )
    distance_to_reference = cv2.distanceTransform(
        (1 - (reference > 0).astype(np.uint8)), cv2.DIST_L2, 3
    )
    missing = (reference > 0) & (distance_to_submission > freehand_tolerance)
    extra = (submission > 0) & (distance_to_reference > freehand_tolerance)
    # Only mark residuals that survive a second, wider human-drawing tolerance.
    # This avoids boxes for threshold noise, paper texture, and minor camera drift.
    stable_missing = (reference > 0) & (distance_to_submission > freehand_tolerance + 4)
    stable_extra = (submission > 0) & (distance_to_reference > freehand_tolerance + 4)
    _, reference_inner = _interior_ink(reference)
    _, submission_inner = _interior_ink(submission)
    interior_zone = (reference_inner > 0) & (submission_inner > 0)
    difference = (stable_missing | stable_extra).astype(np.uint8)
    difference = cv2.morphologyEx(
        difference, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8)
    )
    count, labels, stats, centroids = cv2.connectedComponentsWithStats(difference, 8)
    regions = []
    for component in range(1, count):
        x, y, width, height, area = stats[component]
        if area < 180:
            continue
        region = labels == component
        missing_count = int((missing & region).sum())
        extra_count = int((extra & region).sum())
        interior_share = float((interior_zone & region).sum()) / max(1, area)
        cx, cy = centroids[component]
        regions.append({
            'bbox': [int(x), int(y), int(width), int(height)],
            'area': int(area),
            'kind': 'missing' if missing_count > extra_count else 'extra',
            'category': 'interior detail' if interior_share >= 0.45 else 'outer contour',
            'position': _position_label(cx / CANVAS, cy / CANVAS),
        })
    regions.sort(key=lambda item: -item['area'])
    for number, region in enumerate(regions[:4], 1):
        region['number'] = number
    return regions[:4]


def _capture_diagnostics(submission, reference):
    sub_page = bool(submission.get('page_detected'))
    ref_page = bool(reference.get('page_detected'))
    warnings = []
    notes = []

    if sub_page != ref_page:
        page_comparable = False
        detected_name = 'submission' if sub_page else 'reference'
        notes.append(f'{detected_name.title()} page perspective-corrected')
        warnings.append(
            'A paper boundary was detected in only one photo. Scale and page-placement scoring were excluded because the photo frames are not comparable.'
        )
    elif sub_page and ref_page:
        page_comparable = True
        notes.append('Both sheets were perspective-rectified before comparison.')
    else:
        aspect_delta = abs(math.log(
            max(submission.get('source_aspect', 1.0), 1e-6)
            / max(reference.get('source_aspect', 1.0), 1e-6)
        ))
        border_delta = abs(
            submission.get('source_border_median', 255.0)
            - reference.get('source_border_median', 255.0)
        )
        border_texture = max(
            submission.get('source_border_std', 0.0),
            reference.get('source_border_std', 0.0),
        )
        page_comparable = aspect_delta <= 0.08 and border_delta <= 18 and border_texture <= 24
        warnings.append(
            'No clear sheet edge was found. Perspective correction was unavailable; '
            'page scale/placement are approximate.'
        )
        if not page_comparable:
            warnings.append(
                'The photo backgrounds or frames differ, so scale and page-placement scoring were excluded.'
            )

    removed_rules = []
    removed_objects = 0
    for label, meta in (('submission', submission), ('reference', reference)):
        rules = meta.get('ruled_lines_removed', {})
        count = int(rules.get('horizontal', 0)) + int(rules.get('vertical', 0))
        if count:
            removed_rules.append(f'{label}: {count} repeated paper rules suppressed')
        removed_objects += int(meta.get('margin_objects_removed', 0))
    notes.extend(removed_rules)
    if removed_objects:
        notes.append(f'{removed_objects} isolated object(s) touching the photo margin were filtered')

    return {
        'page_metrics_comparable': page_comparable,
        'warnings': warnings,
        'notes': notes,
    }


def _normalize_weights(weights, keys):
    selected = {key: weights[key] for key in keys if key in weights}
    total = sum(selected.values())
    return {key: value / total for key, value in selected.items()} if total else {}


def _mastery_component(metric_score, target):
    """Convert visual evidence into progress toward a level-specific standard."""
    ratio = _clamp(metric_score / max(float(target), 1.0))
    return 100.0 if ratio >= 1.0 else 100.0 * (ratio ** 1.15)


def measure(submission_path, reference_path, skill_level=DEFAULT_LEVEL):
    """Return a fixed visual-match score and a separate level-mastery score."""
    skill_level = normalize_skill_level(skill_level)
    level_config = LEVEL_CONFIGS[skill_level]
    submission, sub_gray, sub_meta = _normalize(_read_image(submission_path))
    reference, ref_gray, ref_meta = _normalize(_read_image(reference_path))
    if ref_meta['blank']:
        raise ValueError('The reference image appears blank or too faint to compare.')

    capture = _capture_diagnostics(sub_meta, ref_meta)
    alignment_info = {'applied': False, 'method': 'none', 'correlation': 0.0}
    if sub_meta['blank']:
        scores = {key: 0.0 for key in REFERENCE_WEIGHTS}
        scored_keys = list(scores)
        if not capture['page_metrics_comparable']:
            scored_keys = [key for key in scored_keys if key not in ('page_scale', 'page_placement')]
        reference_weights = _normalize_weights(REFERENCE_WEIGHTS, scored_keys)
        mastery_weights = _normalize_weights(level_config['weights'], scored_keys)
        details = {
            'skill_level': skill_level,
            'freehand_tolerance_pixels': HUMAN_TOLERANCE_PX,
            'outline_waviness': 1.0,
            'waviness_penalized': False,
        }
        return {
            'scores': scores, 'scored_keys': scored_keys,
            'reference_match_score': 0, 'mastery_score': 0, 'overall': 0,
            'skill_level': skill_level, 'weights': mastery_weights,
            'reference_weights': reference_weights,
            'targets': level_config['targets'], 'capture': capture,
            'submission': sub_meta, 'reference': ref_meta,
            'masks': (submission, reference), 'gray': (sub_gray, ref_gray),
            'alignment': alignment_info, 'marks': [], 'human_variation': details,
        }

    aligned, alignment_info = _align(submission, reference)
    sub_band = _stroke_band(aligned, STROKE_BAND_RADIUS)
    ref_band = _stroke_band(reference, STROKE_BAND_RADIUS)
    chamfer, mean_distance, sub_to_ref, ref_to_sub = _chamfer(sub_band, ref_band)
    hu = _shape_similarity(aligned, reference)
    form = (0.65 * chamfer + 0.35 * hu) ** 1.25
    linework = _coverage_f1(sub_band, ref_band, LINEWORK_TOLERANCE_PX) ** 1.10
    internal_detail, _, _ = _detail_similarity(aligned, reference)
    tone = _tone_similarity(sub_gray, ref_gray, aligned, reference)

    aspect_error = abs(math.log(max(sub_meta['aspect'], 1e-6) /
                                max(ref_meta['aspect'], 1e-6)))
    proportion = _band(aspect_error, 0.08, 0.25, 0.50)
    size_error = abs(math.log(math.sqrt(
        max(sub_meta['size_ratio'], 1e-6) / max(ref_meta['size_ratio'], 1e-6)
    )))
    position_error = math.hypot(sub_meta['cx'] - ref_meta['cx'],
                                sub_meta['cy'] - ref_meta['cy'])
    page_scale = _band(size_error, 0.10, 0.28, 0.55)
    page_placement = _band(position_error, 0.035, 0.10, 0.24)
    density_error = abs(math.log(max(sub_meta['ink_ratio'], 1e-6) /
                                 max(ref_meta['ink_ratio'], 1e-6)))
    stroke_density = _band(density_error, 0.25, 0.70, 1.40)

    scores = {
        'form': _clamp(form),
        'linework': _clamp(linework),
        'internal_detail': _clamp(internal_detail),
        'proportion': _clamp(proportion),
        'page_scale': _clamp(page_scale),
        'page_placement': _clamp(page_placement),
        'tone': _clamp(tone),
        'stroke_density': _clamp(stroke_density),
    }
    scored_keys = list(scores)
    if not capture['page_metrics_comparable']:
        scored_keys = [key for key in scored_keys if key not in ('page_scale', 'page_placement')]
    reference_weights = _normalize_weights(REFERENCE_WEIGHTS, scored_keys)
    mastery_weights = _normalize_weights(level_config['weights'], scored_keys)
    reference_match = sum(scores[key] * reference_weights[key] for key in reference_weights)
    mastery_components = {
        key: _mastery_component(scores[key] * 100, level_config['targets'][key])
        for key in mastery_weights
    }
    mastery_score = sum(
        mastery_components[key] * mastery_weights[key] for key in mastery_weights
    )
    reference_match = int(round(reference_match * 100))
    mastery_score = int(round(mastery_score))
    marks = _mark_regions(reference, aligned, freehand_tolerance=HUMAN_TOLERANCE_PX)
    details = {
        'skill_level': skill_level,
        'freehand_tolerance_pixels': HUMAN_TOLERANCE_PX,
        'outline_waviness': round(sub_meta['waviness'], 3),
        'waviness_penalized': False,
        'mean_contour_deviation_pixels': round(mean_distance, 2),
        'submission_to_reference_deviation_pixels': round(sub_to_ref, 2),
        'reference_to_submission_deviation_pixels': round(ref_to_sub, 2),
        'mastery_components': {key: round(value) for key, value in mastery_components.items()},
    }
    return {
        'scores': scores, 'scored_keys': scored_keys,
        'reference_match_score': reference_match,
        'mastery_score': mastery_score, 'overall': mastery_score,
        'skill_level': skill_level, 'weights': mastery_weights,
        'reference_weights': reference_weights,
        'targets': level_config['targets'], 'capture': capture,
        'submission': sub_meta, 'reference': ref_meta,
        'masks': (aligned, reference), 'gray': (sub_gray, ref_gray),
        'alignment': alignment_info, 'marks': marks, 'human_variation': details,
    }


def _pct(value):
    return f'{int(round(value * 100))}%'


def build_feedback(result, exercise_title='', skill_level=None):
    """Create concrete feedback calibrated to the learner's selected level."""
    skill_level = normalize_skill_level(skill_level or result.get('skill_level'))
    sub, ref = result['submission'], result['reference']
    if sub['blank']:
        return {
            'strengths': ['The upload was received.'],
            'improvements': ['No visible drawing marks were detected.'],
            'feedback': (
                '### No drawing detected\n\n'
                'The image looks blank or too faint for a reliable comparison. '
                'Use darker lines, even lighting, and include the whole drawing.\n\n'
                '**Try this:** Take another photo with the paper filling most of the frame.'
            ),
        }

    scores = result['scores']
    ordered = sorted(
        ((key, scores[key]) for key in result['scored_keys']),
        key=lambda item: -item[1],
    )
    strengths = [
        f'**{METRIC_LABELS[key]}** is a strong match ({round(value * 100)}/100).'
        for key, value in ordered[:3] if value >= 0.72
    ] or ['You completed the drawing; use the comparison overlay to guide the next pass.']

    improvements = []
    for mark in result['marks'][:2]:
        if mark['category'] == 'interior detail':
            advice = (
                'a reference interior mark is missing here; add the small feature or construction line '
                'in this relative position.'
                if mark['kind'] == 'missing'
                else 'your interior mark is extra or displaced here; compare its size and position with the reference.'
            )
        elif mark['kind'] == 'missing':
            advice = 'part of the outer reference contour is absent here; extend the line toward the reference.'
        else:
            advice = 'your outer contour extends beyond the reference here; shorten or lighten it.'
        improvements.append(f'**Area {mark["number"]} ({mark["position"]}):** {advice}')

    aspect_ratio = sub['aspect'] / max(ref['aspect'], 1e-6)
    scale_ratio = math.sqrt(sub['size_ratio'] / max(ref['size_ratio'], 1e-6))
    dx, dy = sub['cx'] - ref['cx'], sub['cy'] - ref['cy']
    if scores['proportion'] < 0.82:
        direction = 'wider' if aspect_ratio > 1 else 'taller/narrower'
        improvements.append(
            f'The main silhouette is about {abs(round((aspect_ratio - 1) * 100))}% {direction}; '
            'check the height-to-width relationship before detailing.'
        )
    if 'page_scale' in result['scored_keys'] and scores['page_scale'] < 0.82:
        if scale_ratio < 0.90:
            improvements.append(
                f'The subject is smaller on the page (about {_pct(scale_ratio)} of the reference scale); '
                'enlarge the initial bounding box.'
            )
        elif scale_ratio > 1.10:
            improvements.append(
                f'The subject is larger on the page (about {_pct(scale_ratio)} of the reference scale); '
                'leave a little more margin.'
            )
    if 'page_placement' in result['scored_keys'] and scores['page_placement'] < 0.82:
        if abs(dx) > 0.045:
            improvements.append(
                f'The subject centre is shifted {_pct(abs(dx))} '
                f'{"right" if dx > 0 else "left"}; mark the vertical centre line.'
            )
        if abs(dy) > 0.045:
            improvements.append(
                f'The subject centre is shifted {_pct(abs(dy))} '
                f'{"down" if dy > 0 else "up"}; compare the top and bottom margins.'
            )
    if scores['form'] < 0.74 and not any('silhouette' in item for item in improvements):
        improvements.append('The overall silhouette differs; block in the large forms before adding details.')
    if scores['linework'] < 0.72 and not result['marks']:
        improvements.append('Several contour sections do not align; compare the overlay and correct the longest curves first.')
    if scores['internal_detail'] < 0.72:
        detail_advice = {
            'beginner': 'Add the largest inside shapes first; keep them light and simple, and leave shading until the shapes sit correctly.',
            'intermediate': 'Map the missing interior construction lines/features in the correct relative positions before refining edges.',
            'advanced': 'Correct the interior landmarks, overlaps, and spacing; compare their proportions to the main silhouette.',
        }
        improvements.append('Interior marks/features are missing or shifted. ' + detail_advice[skill_level])
    if scores['tone'] < 0.82:
        tone_advice = {
            'beginner': 'Use three values—light, middle, dark—and keep the brightest area as paper.',
            'intermediate': 'Match the lightest area, middle values, and darkest shadow in that order; keep the light source consistent.',
            'advanced': 'Refine the value grouping, core/cast shadows, and edge transitions while keeping the light direction consistent.',
        }
        improvements.append('The value pattern differs. ' + tone_advice[skill_level])
    if scores['stroke_density'] < 0.70:
        improvements.append('Stroke density differs; simplify repeated construction lines or strengthen the key contour.')
    improvements = improvements[:5] or ['Only small refinements remain; compare the overlay before adding final details.']

    subject = exercise_title if exercise_title and exercise_title != 'General Sketch' else 'this exercise'
    score = result['mastery_score']
    reference_score = result['reference_match_score']
    verdict = (
        'You are meeting the selected level’s core criteria; focus on the marked refinements.' if score >= 85
        else 'You are developing toward this level; work on the lowest-scoring criteria before adding more detail.' if score >= 65
        else 'Build the foundation for this level first, beginning with the largest shape and proportion differences.'
    )
    parts = [
        f'### {skill_level.title()} mastery check', '',
        f'**Level mastery: {score}/100 · Reference match: {reference_score}/100** for **{subject}**. '
        'The reference-match score measures the same visual evidence at every level; the mastery score '
        'compares those results with the selected level’s published criteria. ' + verdict,
        '',
        f'> Small hand-drawn wobble and pencil-width variation are tolerated at every level '
        f'(about {result["human_variation"]["freehand_tolerance_pixels"]} px on the normalized drawing). '
        'Level changes expectations, not the human-drawing tolerance.',
    ]
    if result['capture']['warnings']:
        parts += ['', '**Photo reliability:** ' + ' '.join(result['capture']['warnings'])]
    if result['capture']['notes']:
        parts += ['', '**Photo cleanup:** ' + ' · '.join(result['capture']['notes'])]
    parts += ['', '### What is working', '']
    parts += ['- ' + item for item in strengths]
    parts += ['', '### What to correct', '']
    parts += [f'{index}. {item}' for index, item in enumerate(improvements, 1)]
    if result['marks']:
        parts += ['', '### Numbered marks', '']
        parts += [
            f'- **{mark["number"]} · {mark["position"]}:** '
            f'{"missing reference " if mark["kind"] == "missing" else "extra student "}'
            f'{mark["category"]}.'
            for mark in result['marks']
        ]
    weakest = min(result['scored_keys'], key=lambda key: scores[key])
    practice_by_level = {
        'beginner': {
            'form': 'Lightly block the subject with circles, boxes, or ovals; adjust the largest shape before adding detail.',
            'linework': 'Ghost the main outline with your pencil, then draw it in one relaxed pass.',
            'internal_detail': 'Place the largest inner shapes with light guide marks; add one feature at a time.',
            'proportion': 'Compare the subject’s height and width using a simple bounding box.',
            'page_scale': 'Lightly draw a box for the subject first, leaving similar margins to the reference.',
            'page_placement': 'Mark the page centre and place the subject around that guide.',
            'tone': 'Make a three-value strip (light, middle, dark), then shade one simple form.',
            'stroke_density': 'Use fewer, lighter searching strokes and keep the clearest line.',
        },
        'intermediate': {
            'form': 'Redraw the silhouette from large forms, then compare the contour before detailing.',
            'linework': 'Correct the numbered contour regions, then refine the longest curves.',
            'internal_detail': 'Map interior landmarks and construction lines in the reference’s relative positions.',
            'proportion': 'Measure the main height-to-width ratio and correct the bounding box.',
            'page_scale': 'Match the reference-sized bounding box before refining the subject.',
            'page_placement': 'Align the subject centre and top/bottom margins with the reference.',
            'tone': 'Build a five-step value scale and match the reference’s light and shadow groups.',
            'stroke_density': 'Remove redundant construction strokes and clarify the contour hierarchy.',
        },
        'advanced': {
            'form': 'Refine the silhouette transitions and check each major angle against the reference.',
            'linework': 'Correct the marked contour deviations, then refine line weight and edge hierarchy.',
            'internal_detail': 'Recheck landmark spacing, overlap, and feature proportions against the main form.',
            'proportion': 'Re-measure the primary axes and compare key landmarks before polishing.',
            'page_scale': 'Rebalance the subject scale against the reference’s full-page margins.',
            'page_placement': 'Fine-tune the subject’s centre of mass and spacing within the page.',
            'tone': 'Refine value grouping, shadow edges, and transitions while preserving the light direction.',
            'stroke_density': 'Vary line weight intentionally and remove marks that do not support form.',
        },
    }
    parts += ['', f'**Next practice ({skill_level}):** {practice_by_level[skill_level][weakest]}']
    return {'strengths': strengths, 'improvements': improvements, 'feedback': '\n'.join(parts)}


def _draw_mark(image, mark):
    x, y, width, height = mark['bbox']
    cv2.rectangle(image, (x, y), (x + width, y + height), (255, 255, 255), 2)
    center = (x + 12, y + 14)
    cv2.circle(image, center, 11, (255, 255, 255), -1)
    cv2.circle(image, center, 11, (20, 20, 20), 1)
    cv2.putText(image, str(mark['number']), (center[0] - 4, center[1] + 4),
                cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 0), 1, cv2.LINE_AA)


def save_overlay(submission_mask, reference_mask, marks=None):
    """Create a 2x2 comparison board: reference, sketch, overlay, difference."""
    marks = marks or []
    ref_edges = cv2.Canny(reference_mask * 255, 50, 150) > 0
    sub_edges = cv2.Canny(submission_mask * 255, 50, 150) > 0
    overlay = np.full((CANVAS, CANVAS, 3), 255, np.uint8)
    overlay[ref_edges] = (30, 50, 220)   # red = reference
    overlay[sub_edges] = (20, 165, 35)   # green = student
    overlay[ref_edges & sub_edges] = (0, 190, 220)  # yellow = overlap

    difference = cv2.absdiff(submission_mask * 255, reference_mask * 255)
    heatmap = cv2.applyColorMap(difference, cv2.COLORMAP_JET)
    heatmap[difference == 0] = (255, 255, 255)
    reference_view = np.where(reference_mask[..., None] > 0, 25, 255).astype(np.uint8)
    submission_view = np.where(submission_mask[..., None] > 0, 25, 255).astype(np.uint8)
    for mark in marks:
        _draw_mark(overlay, mark)
        _draw_mark(heatmap, mark)
        _draw_mark(submission_view, mark)

    def panel(title, image):
        result = np.full((CANVAS + 34, CANVAS, 3), 255, np.uint8)
        cv2.putText(result, title, (10, 23), cv2.FONT_HERSHEY_SIMPLEX,
                    0.58, (30, 30, 30), 1, cv2.LINE_AA)
        result[34:] = image
        return result

    top = np.hstack((panel('Reference', reference_view), panel('Your sketch', submission_view)))
    bottom = np.hstack((panel('Contour match', overlay),
                        panel('Difference + marked areas', heatmap)))
    board = np.vstack((top, bottom))
    directory = Path(settings.MEDIA_ROOT) / 'comparisons'
    directory.mkdir(parents=True, exist_ok=True)
    filename = f'compare_{uuid.uuid4().hex}.png'
    success, encoded = cv2.imencode('.png', board)
    if not success:
        return None
    (directory / filename).write_bytes(encoded.tobytes())
    return f'comparisons/{filename}'


def _weights_as_percent(weights):
    percentages = {key: int(round(value * 100)) for key, value in weights.items()}
    if percentages:
        largest = max(percentages, key=percentages.get)
        percentages[largest] += 100 - sum(percentages.values())
    return percentages


def compare_drawings(submission_path, reference_path, exercise_title='', skill_level=DEFAULT_LEVEL):
    """Run the free, level-adjusted local comparison for the API."""
    skill_level = normalize_skill_level(skill_level)
    result = measure(submission_path, reference_path, skill_level)
    feedback = build_feedback(result, exercise_title, skill_level)
    comparison_image = save_overlay(*result['masks'], marks=result['marks'])
    return {
        'score': result['mastery_score'],
        'mastery_score': result['mastery_score'],
        'reference_match_score': result['reference_match_score'],
        'strengths': feedback['strengths'],
        'improvements': feedback['improvements'],
        'feedback': feedback['feedback'],
        'metrics': {
            METRIC_LABELS[key]: round(result['scores'][key] * 100)
            for key in result['scored_keys']
        },
        'scoring_weights': {
            METRIC_LABELS[key]: value
            for key, value in _weights_as_percent(result['weights']).items()
        },
        'reference_weights': {
            METRIC_LABELS[key]: value
            for key, value in _weights_as_percent(result['reference_weights']).items()
        },
        'mastery_targets': {
            METRIC_LABELS[key]: value
            for key, value in result['targets'].items()
            if key in result['scored_keys']
        },
        'skill_level': skill_level,
        'comparison_image': comparison_image,
        'marks': result['marks'],
        'human_variation': result['human_variation'],
        'capture_diagnostics': result['capture'],
        'alignment': result['alignment'],
        'engine': 'OpenCV (local)',
    }
