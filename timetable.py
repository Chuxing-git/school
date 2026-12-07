# -*- coding: utf-8 -*-
"""课表图片 OCR 与表格结构解析。"""
import io
import re
import statistics
import threading

import cv2
import numpy as np
from PIL import Image, ImageOps

DAY_MAP = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "日": 7, "天": 7}
PERIOD_RE = re.compile(r"^第?\s*(\d{1,2})\s*(?:[-–—~至]\s*(\d{1,2}))?\s*节?$")
WEEKS_RE = re.compile(r"(?:第)?(\d{1,2}\s*[-–—~至]\s*\d{1,2}|\d{1,2})\s*周")
TEACHER_RE = re.compile(r"([\u4e00-\u9fa5]{1,3}(?:老师|教师))")
LOCATION_RE = re.compile(r"楼|教室|实验室|机房|图书|体育|操场|馆|中心|校区")

_ocr = None
_ocr_lock = threading.Lock()


def _get_ocr():
    global _ocr
    if _ocr is None:
        with _ocr_lock:
            if _ocr is None:
                from rapidocr_onnxruntime import RapidOCR
                _ocr = RapidOCR()
    return _ocr


def _prepare_image(content):
    image = Image.open(io.BytesIO(content))
    image = ImageOps.exif_transpose(image).convert("RGB")
    image.thumbnail((2600, 2600))
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue(), np.array(image)


def _cluster_positions(mask, axis, threshold):
    projection = mask.sum(axis=axis) // 255
    indexes = np.where(projection > threshold)[0]
    if not len(indexes):
        return []
    groups = np.split(indexes, np.where(np.diff(indexes) > 2)[0] + 1)
    return [int(round(float(g.mean()))) for g in groups if len(g)]


def _detect_grid(image):
    """提取表格横纵线，用于把 OCR 文本准确归入单元格。"""
    gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
    binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]
    h, w = gray.shape
    horizontal = cv2.morphologyEx(
        binary, cv2.MORPH_OPEN,
        cv2.getStructuringElement(cv2.MORPH_RECT, (max(25, w // 35), 1)))
    vertical = cv2.morphologyEx(
        binary, cv2.MORPH_OPEN,
        cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(25, h // 35))))
    xs = _cluster_positions(vertical, 0, h * 0.22)
    ys = _cluster_positions(horizontal, 1, w * 0.22)
    # 图片边缘的表格线常被形态学操作裁掉，按原图边缘补回。
    if xs and binary[:, max(0, w - 4):].sum() / 255 > h * 0.15:
        xs.append(w - 1)
    if ys and binary[max(0, h - 4):, :].sum() / 255 > w * 0.15:
        ys.append(h - 1)
    return sorted(set(xs)), sorted(set(ys))


def _ocr_items(result):
    items = []
    for box, text, score in result or []:
        text = re.sub(r"\s+", " ", str(text)).strip()
        try:
            score = float(score)
        except (TypeError, ValueError):
            score = 0.0
        if not text or score < 0.3:
            continue
        xs = [float(p[0]) for p in box]
        ys = [float(p[1]) for p in box]
        items.append({
            "text": text, "score": score,
            "x0": min(xs), "x1": max(xs), "y0": min(ys), "y1": max(ys),
            "x": (min(xs) + max(xs)) / 2, "y": (min(ys) + max(ys)) / 2,
        })
    return items


def _weekday(item):
    compact = item["text"].replace(" ", "")
    match = re.search(r"(?:星期|周|礼拜)([一二三四五六日天])", compact)
    return DAY_MAP.get(match.group(1)) if match else None


def _find_headers(items):
    candidates = [dict(item, day=_weekday(item)) for item in items if _weekday(item)]
    if not candidates:
        return []
    tolerance = max(24, statistics.median(i["y1"] - i["y0"] for i in candidates) * 1.4)
    rows = []
    for item in sorted(candidates, key=lambda i: i["y"]):
        if not rows or item["y"] - rows[-1][-1]["y"] > tolerance:
            rows.append([item])
        else:
            rows[-1].append(item)
    rows.sort(key=lambda row: (-len({i["day"] for i in row}), row[0]["y"]))
    best = rows[0]
    if len({i["day"] for i in best}) < 2:
        return []
    headers = {}
    for item in sorted(best, key=lambda i: i["x"]):
        headers.setdefault(item["day"], item)
    return [headers[d] for d in sorted(headers)]


def _period(item):
    compact = item["text"].replace(" ", "")
    match = PERIOD_RE.fullmatch(compact)
    if not match:
        return None
    start = int(match.group(1))
    end = int(match.group(2) or start)
    if 1 <= start <= end <= 16:
        return start, end
    return None


def _interval_for(value, intervals):
    for index, (low, high) in enumerate(intervals):
        if low <= value <= high:
            return index
    return min(range(len(intervals)), key=lambda i: abs(value - (intervals[i][0] + intervals[i][1]) / 2))


def _layout(headers, slots, xs, ys):
    """返回每天的 x 范围、每个节次的 y 范围；无网格时按 OCR 中心估算。"""
    day_ranges = {}
    if len(xs) >= 2:
        intervals = list(zip(xs[:-1], xs[1:]))
        widths = [high - low for low, high in intervals if high > low]
        default_width = statistics.median(widths) if widths else 150
        # 截图边缘缺线时，按平均列宽向右补齐，避免最后一天落入前一列。
        while max(h["x"] for h in headers) > intervals[-1][1] and len(intervals) < 10:
            low = intervals[-1][1]
            intervals.append((low, low + default_width))
        for header in headers:
            index = _interval_for(header["x"], intervals)
            day_ranges[header["day"]] = intervals[index]
    else:
        ordered = sorted(headers, key=lambda h: h["x"])
        steps = [b["x"] - a["x"] for a, b in zip(ordered[:-1], ordered[1:]) if b["x"] > a["x"]]
        step = statistics.median(steps) if steps else 150
        for header in headers:
            day_ranges[header["day"]] = (header["x"] - step / 2, header["x"] + step / 2)

    if len(ys) >= 2:
        intervals = list(zip(ys[:-1], ys[1:]))
        heights = [high - low for low, high in intervals if high > low]
        default_height = statistics.median(heights) if heights else 90
        while slots and max(s["y"] for s in slots) > intervals[-1][1] and len(intervals) < 18:
            low = intervals[-1][1]
            intervals.append((low, low + default_height))
        for slot in slots:
            index = _interval_for(slot["y"], intervals)
            slot["range"] = intervals[index]
    else:
        for slot in slots:
            slot["range"] = (slot["y"] - 45, slot["y"] + 45)
    return day_ranges


def _slot_at(y, slots):
    if not slots:
        return None
    for slot in slots:
        low, high = slot["range"]
        if low <= y <= high:
            return slot
    return min(slots, key=lambda slot: abs(y - slot["y"]))


def _parse_course(lines, day, slots):
    text = "\n".join(line["text"] for line in lines)
    weeks_match = WEEKS_RE.search(text)
    weeks = ""
    if weeks_match:
        value = re.sub(r"\s+", "", weeks_match.group(1))
        value = re.sub(r"[-–—~至]", "-", value)
        weeks = value + "周"
    teacher_match = TEACHER_RE.search(WEEKS_RE.sub("", text))
    teacher = teacher_match.group(1) if teacher_match else ""

    location = ""
    for line in lines:
        candidate = line["text"].strip("@ ")
        if LOCATION_RE.search(candidate) and len(candidate) <= 30:
            location = candidate

    name_parts = []
    for line in lines:
        value = line["text"]
        if location and value.strip("@ ") == location:
            continue
        value = WEEKS_RE.sub("", value)
        value = TEACHER_RE.sub("", value)
        value = re.sub(r"第?\s*\d{1,2}\s*[-–—~至]\s*\d{1,2}\s*节", "", value)
        value = re.sub(r"\d{1,2}[:：]\d{2}\s*[-–—~至]?\s*\d{0,2}:?\d{0,2}", "", value)
        value = value.strip(" ：:，,;；|")
        if value and not PERIOD_RE.fullmatch(value.replace(" ", "")):
            name_parts.append(value)
    name = "".join(name_parts[:2]).strip()
    if not name:
        return None

    start_slot = _slot_at(lines[0]["y"], slots)
    end_slot = _slot_at(lines[-1]["y"], slots)
    start = start_slot["start"] if start_slot else 1
    end = end_slot["end"] if end_slot else start
    return {
        "name": name[:40], "day": day, "start_period": start,
        "end_period": max(start, end), "weeks": weeks,
        "teacher": teacher, "location": location[:40],
    }


def parse_ocr_result(result, xs=None, ys=None):
    items = _ocr_items(result)
    headers = _find_headers(items)
    if not headers:
        return [], "未识别到“周一、周二……”表头，请上传包含完整表头的课表截图。"
    header_ids = {id(h) for h in headers}
    header_bottom = max(h["y1"] for h in headers)

    slots = []
    for item in items:
        period = _period(item)
        if period and item["y"] > header_bottom:
            slots.append(dict(item, start=period[0], end=period[1]))
    # 同一个标签可能被重复识别，按坐标去重。
    unique_slots = []
    for slot in sorted(slots, key=lambda s: s["y"]):
        if not any(abs(slot["y"] - s["y"]) < 15 and slot["start"] == s["start"] for s in unique_slots):
            unique_slots.append(slot)
    slots = unique_slots
    if not slots:
        return [], "未识别到左侧节次（如“1-2节”），请上传包含节次列的完整课表。"

    day_ranges = _layout(headers, slots, xs or [], ys or [])
    left_edge = min(r[0] for r in day_ranges.values())
    content = []
    for item in items:
        if id(item) in header_ids or item["y"] <= header_bottom:
            continue
        if _period(item) and item["x"] < left_edge:
            continue
        if item["x"] < left_edge and re.match(r"^\d{1,2}[:：]\d{2}", item["text"]):
            continue
        for day, (low, high) in day_ranges.items():
            if low <= item["x"] <= high:
                content.append(dict(item, day=day))
                break

    heights = [i["y1"] - i["y0"] for i in content]
    gap_limit = max(20, statistics.median(heights) * 0.9) if heights else 24
    courses = []
    for day in sorted(day_ranges):
        day_items = sorted((i for i in content if i["day"] == day), key=lambda i: i["y0"])
        blocks = []
        for item in day_items:
            if not blocks:
                blocks.append([item])
                continue
            previous_bottom = max(i["y1"] for i in blocks[-1])
            crossed_line = any(previous_bottom - 2 < y < item["y0"] + 2 for y in (ys or []))
            if crossed_line or item["y0"] - previous_bottom > gap_limit:
                blocks.append([item])
            else:
                blocks[-1].append(item)
        for block in blocks:
            course = _parse_course(block, day, slots)
            if course:
                courses.append(course)
    courses.sort(key=lambda c: (c["day"], c["start_period"], c["name"]))
    return courses, ""


def recognize_timetable(content):
    prepared, image = _prepare_image(content)
    xs, ys = _detect_grid(image)
    result, _ = _get_ocr()(prepared)
    courses, warning = parse_ocr_result(result, xs, ys)
    raw_text = "\n".join(str(item[1]) for item in (result or []))
    return courses, raw_text, warning
