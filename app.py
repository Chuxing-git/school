# -*- coding: utf-8 -*-
"""个人日程与资料整理助手 - Flask 后端。

数据以 JSON 持久化到同目录 data.json，包含 events / resources 两类。
提供智能提取、日程增删改查、资料入口增删查接口。
"""
import json
import os
import threading
import uuid
from datetime import datetime, date, timedelta

from flask import Flask, jsonify, request, render_template

from parser import extract
from timetable import recognize_timetable
from rubric import CATEGORIES, GRAND_MAX, compute_scores, all_items

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.path.join(BASE_DIR, "data.json")
LOCK = threading.Lock()

DEFAULT_RESOURCES = [
    {"title": "中国大学MOOC", "url": "https://www.icourse163.org", "category": "课程", "icon": "🎓"},
    {"title": "哔哩哔哩", "url": "https://www.bilibili.com", "category": "视频", "icon": "📺"},
    {"title": "知乎", "url": "https://www.zhihu.com", "category": "问答", "icon": "💡"},
    {"title": "GitHub", "url": "https://github.com", "category": "代码", "icon": "🐙"},
    {"title": "菜鸟教程", "url": "https://www.runoob.com", "category": "教程", "icon": "📘"},
    {"title": "Stack Overflow", "url": "https://stackoverflow.com", "category": "问答", "icon": "📚"},
    {"title": "Coursera", "url": "https://www.coursera.org", "category": "课程", "icon": "🌍"},
    {"title": "知网", "url": "https://www.cnki.net", "category": "文献", "icon": "🔬"},
]


def _new_id():
    return uuid.uuid4().hex[:12]


def build_sample_events():
    """生成一批贴近真实的示例日程（日期相对今天，便于演示月历与提醒）。"""
    today = date.today()

    def ev(offset, time, title, location="", note="", done=False):
        return {
            "title": title,
            "date": (today + timedelta(days=offset)).strftime("%Y-%m-%d"),
            "time": time,
            "location": location,
            "note": note,
            "done": done,
            "reminded": done,
            "seed": True,   # 标记为示例数据，便于“重新载入”时清理
            "created": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }

    return [
        ev(-2, "15:00", "党课学习", "党建活动室301", done=True),
        ev(-1, "23:59", "提交数据结构作业", "线上提交", done=True),
        ev(0, "08:00", "高等数学课", "教学楼A301", "记得带上作业本"),
        ev(0, "14:00", "小组讨论开题报告", "图书馆三楼研讨间"),
        ev(0, "19:00", "健身房锻炼", "学校体育馆"),
        ev(1, "10:00", "大学英语课", "外语楼204"),
        ev(1, "18:30", "社团例会", "学生活动中心202"),
        ev(2, "13:30", "程序设计实验", "实验楼B205"),
        ev(2, "16:00", "和导师见面", "行政楼302", "讨论论文进度"),
        ev(3, "08:00", "大学物理课", "教学楼A102"),
        ev(3, "19:00", "图书馆自习", "图书馆二楼"),
        ev(4, "09:00", "周末兼职", "市中心咖啡店"),
        ev(4, "20:00", "和朋友看电影", "万达影城"),
        ev(5, "10:00", "坐高铁回家", "高铁站"),
        ev(7, "09:00", "高数小测验", "教学楼A201"),
        ev(9, "14:00", "项目中期评审会", "会议室A", "准备10分钟汇报"),
    ]


def _default_sc():
    """第二课堂默认数据：空白个人信息 + 几条示例记录，便于演示进度汇总。"""
    today = date.today()
    sample = [
        ("moral", "m_act", "材料学院本科生党总支参观党史展览馆", (today - timedelta(days=36)).strftime("%Y-%m-%d"), 10, "2024.11.01"),
        ("moral", "m_act", "宏德讲坛第三十九讲刘忠范院士", (today - timedelta(days=21)).strftime("%Y-%m-%d"), 10, "2024.11.16"),
        ("moral", "m_youth", "本学期青年大学习全勤", today.strftime("%Y-%m-%d"), 35, "每期已提交学习证明"),
        ("academic", "a_lecture", "保研经验分享会", (today - timedelta(days=12)).strftime("%Y-%m-%d"), 6, "手写心得已交"),
        ("academic", "a_lecture", "从萌芽杯到大创讲座", (today - timedelta(days=5)).strftime("%Y-%m-%d"), 6, ""),
        ("sports", "s_run", "奔跑在北化完成学期打卡", today.strftime("%Y-%m-%d"), 30, "打卡截图"),
        ("aesthetic", "e_act", "一二·九合唱（演员）", (today - timedelta(days=30)).strftime("%Y-%m-%d"), 10, ""),
        ("labor", "l_volunteer_hours", "志愿服务时长 12 小时", today.strftime("%Y-%m-%d"), 20, "志愿汇证明"),
    ]
    records = []
    for cat_key, item_key, title, d, score, note in sample:
        records.append({
            "id": _new_id(), "category": cat_key, "item_key": item_key,
            "title": title, "date": d, "score": score, "note": note,
            "proof": "", "seed": True,
            "created": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        })
    return {
        "profile": {"term": "2024-2025 学年第 1 学期", "cls": "", "name": "", "student_id": ""},
        "records": records,
    }


def _default_data():
    events = [dict(e, **{"id": _new_id()}) for e in build_sample_events()]
    return {"events": events, "courses": [],
            "resources": [dict(r, **{"id": _new_id()}) for r in DEFAULT_RESOURCES],
            "second_class": _default_sc()}


def load_data():
    with LOCK:
        if not os.path.exists(DATA_FILE):
            data = _default_data()
            save_data_locked(data)
            return data
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        data.setdefault("courses", [])
        data.setdefault("second_class", _default_sc())
        return data


def save_data_locked(data):
    tmp = DATA_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, DATA_FILE)


def save_data(data):
    with LOCK:
        save_data_locked(data)


app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 12 * 1024 * 1024


@app.errorhandler(413)
def file_too_large(_error):
    return jsonify({"ok": False, "error": "图片不能超过 12MB"}), 413


# ---------------- 页面 ----------------
@app.route("/")
def index():
    return render_template("index.html", rubric=CATEGORIES, grand_max=GRAND_MAX)


@app.route("/api/now")
def api_now():
    return jsonify({"now": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "today": date.today().isoformat()})


# ---------------- 智能提取 ----------------
@app.route("/api/extract", methods=["POST"])
def api_extract():
    payload = request.get_json(force=True, silent=True) or {}
    text = (payload.get("text") or "").strip()
    if not text:
        return jsonify({"ok": False, "error": "请输入安排描述"}), 400
    result = extract(text)
    return jsonify({"ok": True, "data": result})


# ---------------- 日程 ----------------
@app.route("/api/events", methods=["GET"])
def api_list_events():
    data = load_data()
    events = sorted(data["events"], key=lambda e: (e.get("date", ""), e.get("time", "")))
    return jsonify({"ok": True, "data": events})


@app.route("/api/events", methods=["POST"])
def api_add_event():
    payload = request.get_json(force=True, silent=True) or {}
    title = (payload.get("title") or "").strip()
    if not title:
        return jsonify({"ok": False, "error": "标题不能为空"}), 400
    event = {
        "id": _new_id(),
        "title": title,
        "date": (payload.get("date") or "").strip(),
        "time": (payload.get("time") or "").strip(),
        "location": (payload.get("location") or "").strip(),
        "note": (payload.get("note") or "").strip(),
        "done": False,
        "reminded": False,
        "created": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    data = load_data()
    data["events"].append(event)
    save_data(data)
    return jsonify({"ok": True, "data": event})


@app.route("/api/seed", methods=["POST"])
def api_seed():
    """重新载入示例日程：先清掉旧的 seed 标记数据，再插入新一批，不影响用户自建日程。"""
    data = load_data()
    data["events"] = [e for e in data["events"] if not e.get("seed")]
    added = []
    for e in build_sample_events():
        item = dict(e, **{"id": _new_id()})
        data["events"].append(item)
        added.append(item)
    save_data(data)
    return jsonify({"ok": True, "count": len(added), "data": added})


@app.route("/api/events/<eid>", methods=["PUT"])
def api_update_event(eid):
    payload = request.get_json(force=True, silent=True) or {}
    data = load_data()
    for e in data["events"]:
        if e["id"] == eid:
            for k in ("title", "date", "time", "location", "note"):
                if k in payload:
                    e[k] = str(payload[k]).strip()
            if "done" in payload:
                e["done"] = bool(payload["done"])
            if "reminded" in payload:
                e["reminded"] = bool(payload["reminded"])
            save_data(data)
            return jsonify({"ok": True, "data": e})
    return jsonify({"ok": False, "error": "日程不存在"}), 404


@app.route("/api/events/<eid>", methods=["DELETE"])
def api_delete_event(eid):
    data = load_data()
    before = len(data["events"])
    data["events"] = [e for e in data["events"] if e["id"] != eid]
    if len(data["events"]) == before:
        return jsonify({"ok": False, "error": "日程不存在"}), 404
    save_data(data)
    return jsonify({"ok": True})


# ---------------- 图片课表 ----------------
@app.route("/api/timetable/recognize", methods=["POST"])
def api_recognize_timetable():
    upload = request.files.get("image")
    if not upload or not upload.filename:
        return jsonify({"ok": False, "error": "请选择课表图片"}), 400
    ext = os.path.splitext(upload.filename)[1].lower()
    if ext not in {".png", ".jpg", ".jpeg", ".webp", ".bmp"}:
        return jsonify({"ok": False, "error": "仅支持 PNG、JPG、WEBP、BMP 图片"}), 400
    content = upload.read()
    if not content:
        return jsonify({"ok": False, "error": "图片内容为空"}), 400
    try:
        courses, raw_text, warning = recognize_timetable(content)
    except ImportError:
        return jsonify({"ok": False, "error": "OCR 组件未安装，请执行 pip install -r requirements.txt"}), 503
    except Exception:
        app.logger.exception("课表图片识别失败")
        return jsonify({"ok": False, "error": "无法识别该图片，请确认图片有效且清晰"}), 400
    return jsonify({"ok": True, "data": {
        "courses": courses, "raw_text": raw_text, "warning": warning,
    }})


@app.route("/api/timetable", methods=["GET"])
def api_get_timetable():
    courses = load_data()["courses"]
    courses.sort(key=lambda c: (c["day"], c["start_period"], c["name"]))
    return jsonify({"ok": True, "data": courses})


@app.route("/api/timetable", methods=["POST"])
def api_save_timetable():
    payload = request.get_json(force=True, silent=True) or {}
    source = payload.get("courses")
    if not isinstance(source, list) or len(source) > 200:
        return jsonify({"ok": False, "error": "课表数据格式不正确"}), 400
    courses = []
    for index, item in enumerate(source, 1):
        try:
            day = int(item.get("day"))
            start = int(item.get("start_period"))
            end = int(item.get("end_period"))
        except (TypeError, ValueError):
            return jsonify({"ok": False, "error": f"第 {index} 行的星期或节次无效"}), 400
        name = str(item.get("name") or "").strip()
        if not name:
            return jsonify({"ok": False, "error": f"第 {index} 行缺少课程名称"}), 400
        if not (1 <= day <= 7 and 1 <= start <= end <= 16):
            return jsonify({"ok": False, "error": f"第 {index} 行的星期或节次超出范围"}), 400
        courses.append({
            "id": _new_id(), "name": name[:60], "day": day,
            "start_period": start, "end_period": end,
            "weeks": str(item.get("weeks") or "").strip()[:30],
            "teacher": str(item.get("teacher") or "").strip()[:30],
            "location": str(item.get("location") or "").strip()[:60],
        })
    data = load_data()
    data["courses"] = courses
    save_data(data)
    return jsonify({"ok": True, "data": courses})


# ---------------- 资料入口 ----------------
@app.route("/api/resources", methods=["GET"])
def api_list_resources():
    data = load_data()
    return jsonify({"ok": True, "data": data["resources"]})


@app.route("/api/resources", methods=["POST"])
def api_add_resource():
    payload = request.get_json(force=True, silent=True) or {}
    title = (payload.get("title") or "").strip()
    url = (payload.get("url") or "").strip()
    if not title or not url:
        return jsonify({"ok": False, "error": "标题和链接不能为空"}), 400
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    res = {
        "id": _new_id(),
        "title": title,
        "url": url,
        "category": (payload.get("category") or "其他").strip() or "其他",
        "icon": (payload.get("icon") or "🔖").strip() or "🔖",
        "created": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    data = load_data()
    data["resources"].append(res)
    save_data(data)
    return jsonify({"ok": True, "data": res})


@app.route("/api/resources/<rid>", methods=["DELETE"])
def api_delete_resource(rid):
    data = load_data()
    before = len(data["resources"])
    data["resources"] = [r for r in data["resources"] if r["id"] != rid]
    if len(data["resources"]) == before:
        return jsonify({"ok": False, "error": "资料不存在"}), 404
    save_data(data)
    return jsonify({"ok": True})


# ---------------- 第二课堂 ----------------
_VALID_ITEM_KEYS = {it["key"] for _, _, it in all_items()}
_VALID_CAT_KEYS = {c["key"] for c in CATEGORIES}


def _sc_payload(data):
    """组装第二课堂完整返回：个人信息、记录、按 rubric 计算的得分。"""
    sc = data["second_class"]
    scores, grand = compute_scores(sc["records"])
    return {"ok": True, "profile": sc["profile"], "records": sc["records"],
            "scores": scores, "grand": grand, "grand_max": GRAND_MAX}


@app.route("/api/sc", methods=["GET"])
def api_sc_get():
    return jsonify(_sc_payload(load_data()))


@app.route("/api/sc/profile", methods=["PUT"])
def api_sc_profile():
    payload = request.get_json(force=True, silent=True) or {}
    data = load_data()
    prof = data["second_class"].setdefault("profile", {})
    for k in ("term", "cls", "name", "student_id"):
        if k in payload:
            prof[k] = str(payload[k]).strip()[:40]
    save_data(data)
    return jsonify({"ok": True, "profile": prof})


@app.route("/api/sc/records", methods=["POST"])
def api_sc_add_record():
    payload = request.get_json(force=True, silent=True) or {}
    cat_key = str(payload.get("category") or "").strip()
    item_key = str(payload.get("item_key") or "").strip()
    title = str(payload.get("title") or "").strip()
    if cat_key not in _VALID_CAT_KEYS:
        return jsonify({"ok": False, "error": "分类无效"}), 400
    if item_key not in _VALID_ITEM_KEYS:
        return jsonify({"ok": False, "error": "评分项无效"}), 400
    if not title:
        return jsonify({"ok": False, "error": "活动名称不能为空"}), 400
    try:
        score = float(payload.get("score") or 0)
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "分值必须是数字"}), 400
    rec = {
        "id": _new_id(),
        "category": cat_key,
        "item_key": item_key,
        "title": title[:60],
        "date": str(payload.get("date") or "").strip()[:10],
        "score": score,
        "note": str(payload.get("note") or "").strip()[:120],
        "proof": str(payload.get("proof") or "").strip()[:120],
        "seed": False,
        "created": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    data = load_data()
    data["second_class"]["records"].append(rec)
    save_data(data)
    return jsonify(_sc_payload(data))


@app.route("/api/sc/records/<rid>", methods=["PUT"])
def api_sc_update_record(rid):
    payload = request.get_json(force=True, silent=True) or {}
    data = load_data()
    for r in data["second_class"]["records"]:
        if r["id"] == rid:
            if "title" in payload:
                r["title"] = str(payload["title"]).strip()[:60]
            if "date" in payload:
                r["date"] = str(payload["date"]).strip()[:10]
            if "note" in payload:
                r["note"] = str(payload["note"]).strip()[:120]
            if "proof" in payload:
                r["proof"] = str(payload["proof"]).strip()[:120]
            if "score" in payload:
                try:
                    r["score"] = float(payload["score"])
                except (TypeError, ValueError):
                    return jsonify({"ok": False, "error": "分值必须是数字"}), 400
            if "item_key" in payload and payload["item_key"] in _VALID_ITEM_KEYS:
                r["item_key"] = payload["item_key"]
            save_data(data)
            return jsonify(_sc_payload(data))
    return jsonify({"ok": False, "error": "记录不存在"}), 404


@app.route("/api/sc/records/<rid>", methods=["DELETE"])
def api_sc_delete_record(rid):
    data = load_data()
    before = len(data["second_class"]["records"])
    data["second_class"]["records"] = [r for r in data["second_class"]["records"] if r["id"] != rid]
    if len(data["second_class"]["records"]) == before:
        return jsonify({"ok": False, "error": "记录不存在"}), 404
    save_data(data)
    return jsonify(_sc_payload(data))


@app.route("/api/sc/seed", methods=["POST"])
def api_sc_seed():
    """重新载入第二课堂示例记录：清除 seed 标记的旧示例，插入新一批，不影响用户自建记录。"""
    data = load_data()
    data["second_class"]["records"] = [r for r in data["second_class"]["records"] if not r.get("seed")]
    fresh = _default_sc()["records"]
    data["second_class"]["records"].extend(fresh)
    save_data(data)
    return jsonify({"ok": True, "count": len(fresh), "data": _sc_payload(data)})


if __name__ == "__main__":
    print("=" * 50)
    print("  个人日程与资料整理助手 已启动")
    print("  打开浏览器访问: http://127.0.0.1:5000")
    print("=" * 50)
    app.run(host="127.0.0.1", port=5000, debug=False)
