# -*- coding: utf-8 -*-
"""中文自然语言时间/地点提取器。

从一段安排描述中提取：日期、时间、地点、标题。
不依赖第三方 NLP 库，使用正则覆盖常见中文表达。
"""
import re
from datetime import date, datetime, timedelta

WEEKDAY_MAP = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5,
               "六": 6, "日": 7, "天": 7, "7": 7, "1": 1,
               "2": 2, "3": 3, "4": 4, "5": 5, "6": 6}

PERIOD_AM = ("早上", "早晨", "上午", "凌晨")
PERIOD_PM = ("下午", "晚上", "傍晚", "今晚", "夜里", "夜间", "黄昏")
MIDNIGHT = ("半夜", "午夜", "子夜", "深夜")

CN_NUM = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
          "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}

# 时间数字字符集（含“零”，用于匹配“零点/零几分”）
TIME_DIGITS = r"[\d零一二两三四五六七八九十]"

# 地点中一旦出现这些动词，说明后面是动作而非地点，应截断
ACTION_VERBS = ("讨论", "参加", "准备", "复习", "提交", "打印", "开会",
                "评审", "见面", "跑步", "吃饭", "上课", "讲座", "面试",
                "自习", "集合", "聊天", "培训", "出发", "休息", "加班",
                "团建", "到家", "回家", "出差", "考试", "预习", "练习",
                "聚餐", "约会", "看病", "看电影", "出差", "表演", "比赛",
                "去", "见", "开", "吃", "写", "做", "听", "看", "上",
                "跑", "走", "买", "取", "还", "读", "背", "练", "交",
                "考", "玩", "睡", "搬", "寄", "签")

# “在/于”命中后，若地点是这些连词/虚词，则判定为误判
LOCATION_STOP = ("于是", "然后", "因为", "所以", "如果", "虽然", "但是",
                 "并且", "而且", "不过", "因此", "否则", "由于", "之后",
                 "之前", "时候", "过程", "中")


def _cn_to_int(s):
    s = (s or "").strip()
    if s.isdigit():
        return int(s)
    if s in CN_NUM:
        return CN_NUM[s]
    if s == "十":
        return 10
    if s.startswith("十") and len(s) == 2:
        return 10 + CN_NUM.get(s[1], 0)
    if s.endswith("十"):
        return CN_NUM.get(s[0], 0) * 10
    if "十" in s:
        a, b = s.split("十", 1)
        return CN_NUM.get(a, 0) * 10 + CN_NUM.get(b, 0)
    return -1


def _first(pattern, text, flags=0):
    m = re.search(pattern, text, flags)
    return m


def _parse_date(text, now):
    """返回 (date对象|None, 匹配到的原始子串)。"""
    d = None
    raw = ""

    m = _first(r"(\d{4})\s*[-/.年]\s*(\d{1,2})\s*[-/.月]\s*(\d{1,2})\s*[日号]?", text)
    if m:
        try:
            d = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            raw = m.group(0)
        except ValueError:
            d = None

    if not d:
        m = _first(r"(\d{1,2})\s*[-/.月]\s*(\d{1,2})\s*[日号]", text)
        if m:
            mo, day = int(m.group(1)), int(m.group(2))
            # 从今年起逐年尝试，取第一个“合法且不早于今天”的日期；
            # 这样 2 月 29 日会自动落到下一个闰年，已过的日期自动滚到明年。
            candidate = None
            for yy in range(now.year, now.year + 10):
                try:
                    c = date(yy, mo, day)
                except ValueError:
                    continue
                if c >= now.date():
                    candidate = c
                    break
            d, raw = candidate, m.group(0)

    if not d:
        for word, delta in (("大后天", 3), ("后天", 2), ("明天", 1),
                            ("今日", 0), ("今天", 0)):
            if word in text:
                d = now.date() + timedelta(days=delta)
                raw = word
                break

    if not d:
        m = _first(r"(下下|下|这|本)?(?:周|星期|礼拜)\s*([一二三四五六日天1-7])", text)
        if m:
            prefix = m.group(1)  # None 表示光秃秃的“周三”，按“即将到来”理解
            wd = WEEKDAY_MAP.get(m.group(2))
            if wd:
                today_wd = now.isoweekday()
                delta = (wd - today_wd) % 7      # 默认：本周内即将到来的那天（0=今天）
                if prefix in ("本", "这"):
                    delta = wd - today_wd         # 本周周几：可能是已过去的那天
                elif prefix == "下":
                    delta = delta + 7 if delta != 0 else 7
                elif prefix == "下下":
                    delta = delta + 14 if delta != 0 else 14
                d = now.date() + timedelta(days=delta)
                raw = m.group(0)

    if not d:
        d = now.date()  # 无日期则默认今天
        raw = ""

    return d, raw


def _parse_time(text):
    """返回 (HH:MM|None, 原始子串)。"""
    is_midnight = any(p in text for p in MIDNIGHT)
    period_offset = 0
    if is_midnight or any(p in text for p in PERIOD_PM):
        period_offset = 12
    elif any(p in text for p in PERIOD_AM):
        period_offset = 0

    raw = ""
    hhmm = None

    m = _first(rf"({TIME_DIGITS}{{1,3}})\s*[:：]\s*(\d{{2}})", text)
    if m:
        h, mm = _cn_to_int(m.group(1)), int(m.group(2))
        if period_offset and h < 12:
            h += period_offset
        if is_midnight and h == 12:
            h = 0
        if 0 <= h < 24 and 0 <= mm < 60:
            hhmm = f"{h:02d}:{mm:02d}"
            raw = m.group(0)

    if not hhmm:
        # 关键：把“半/一刻/三刻”放在前面优先匹配，避免被数字分支先吞掉“一/三”
        m = _first(rf"({TIME_DIGITS}{{1,3}})\s*点\s*"
                   rf"(?:(半|一刻|三刻)|({TIME_DIGITS}{{1,3}})\s*分?)?\s*", text)
        if m:
            h = _cn_to_int(m.group(1))
            if m.group(2) == "半":
                mm = 30
            elif m.group(2) == "一刻":
                mm = 15
            elif m.group(2) == "三刻":
                mm = 45
            elif m.group(3):
                mm = _cn_to_int(m.group(3))
            else:
                mm = 0
            if period_offset and h < 12:
                h += period_offset
            if is_midnight and h == 12:
                h = 0
            if h >= 24:
                h -= 12
            if 0 <= h < 24 and 0 <= mm < 60:
                hhmm = f"{h:02d}:{mm:02d}"
                raw = m.group(0)

    if not hhmm:
        if is_midnight:
            hhmm, raw = "00:00", ""
        elif any(p in text for p in ("早上", "早晨", "凌晨")):
            hhmm, raw = "08:00", ""
        elif "上午" in text:
            hhmm, raw = "09:00", ""
        elif "中午" in text or "正午" in text:
            hhmm, raw = "12:00", ""
        elif "下午" in text:
            hhmm, raw = "14:00", ""
        elif "傍晚" in text or "黄昏" in text:
            hhmm, raw = "18:00", ""
        elif any(p in text for p in ("晚上", "今晚", "夜里", "夜间")):
            hhmm, raw = "19:00", ""

    return hhmm, raw


def _truncate_at_action(full):
    """把地点片段截断到第一个动作动词之前，去掉语气助词。

    注意必须找“idx > 0 的首次出现”：像“自习室”本身以“自习”开头，
    若用 find() 取第一次出现（idx=0）会被跳过，导致漏截断。
    """
    cut = len(full)
    for v in ACTION_VERBS:
        start = 0
        while True:
            idx = full.find(v, start)
            if idx == -1:
                break
            if idx > 0:
                if idx < cut:
                    cut = idx
                break
            start = idx + 1
    return full[:cut].strip("的了着")


def _parse_location(text):
    """提取地点，返回 (地点, 用于标题剔除的片段)。"""
    # “地点/位置/地址：xxx” 分支，同样要做动作动词截断
    m = _first(r"(?:地点|位置|地址)\s*[:：]?\s*([^\s,，。；;、@#]{2,24})", text)
    if m:
        full = m.group(1)
        loc = _truncate_at_action(full)
        if len(loc) >= 2 and loc not in LOCATION_STOP:
            prefix = m.group(0)[:len(m.group(0)) - len(full)]
            return loc, prefix + loc

    m = _first(r"(?:在|于|@)\s*([^\s,，。；;、@#]{2,24})", text)
    if m:
        full = m.group(1)
        # 避免把“在明天/在下午”这类误判为地点
        if re.search(r"(今天|明天|后天|大后天|上午|下午|晚上|早上|中午|凌晨|"
                     r"周|星期|月|日|点)", full):
            return "", ""
        loc = _truncate_at_action(full)
        if len(loc) >= 2 and loc not in LOCATION_STOP:
            prefix = m.group(0)[:len(m.group(0)) - len(full)]  # "在"/"于"/"@"
            return loc, prefix + loc
    return "", ""


def _build_title(text, *remove_chunks):
    """从原文中剔除已识别的时间/地点片段，得到标题。"""
    s = text
    for chunk in remove_chunks:
        if chunk:
            s = s.replace(chunk, " ")
    # 清掉残留的其它时间表达（如“10:00到12:00”里没被移除的第二个时间）
    s = re.sub(rf"{TIME_DIGITS}{{1,3}}\s*点\s*(?:{TIME_DIGITS}{{1,3}}\s*分?)?"
               rf"(?:半|一刻|三刻)?", " ", s)
    s = re.sub(r"\d{1,2}\s*[:：]\s*\d{2}", " ", s)
    # 去掉时间区间里被掏空后孤立的“到”（前后都有空格），不误伤“到家/到学校”
    s = re.sub(r"\s+到\s+", " ", s)
    s = re.sub(r"[，,。；;、]+", " ", s)
    s = re.sub(r"\s+", "", s)             # 块替换引入的空格全部去掉（中文标题无需空格）
    s = s.strip("：:的了")
    if len(s) > 40:
        s = s[:40] + "…"
    return s or "未命名日程"


def extract(text):
    """主入口：返回 {'title','date','time','location'}。"""
    text = (text or "").strip()
    now = datetime.now()

    d_obj, date_raw = _parse_date(text, now)
    time_str, time_raw = _parse_time(text)
    location, loc_raw = _parse_location(text)

    title = _build_title(text, date_raw, time_raw, loc_raw,
                         "上午", "下午", "晚上", "早上", "中午", "凌晨",
                         "傍晚", "今晚", "夜里", "大后天", "后天", "明天",
                         "今天", "今日", "半夜", "午夜", "子夜", "深夜",
                         "正午", "黄昏")

    return {
        "title": title,
        "date": d_obj.strftime("%Y-%m-%d") if d_obj else "",
        "time": time_str or "",
        "location": location,
    }


if __name__ == "__main__":
    samples = [
        "明天下午3点在图书馆三楼讨论开题报告",
        "周五晚上七点半去操场跑步",
        "12月25日上午10:00 于会议室A 开项目评审会",
        "下周三 14:30 和导师见面",
        "后天上午提交论文初稿",
    ]
    for s in samples:
        print(s, "->", extract(s))
