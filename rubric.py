# -*- coding: utf-8 -*-
"""第二课堂评分表结构（来源：2024-2025 学年第 1 学期第二课堂记录评分表）。

五类满分合计 600 分。每类分「基础评定」「拓展评定」两个 section，
每个 section 有若干评分项 item，item 含上限 cap 与计分模式 mode。

mode:
  sum  累加计分，不超过 cap（参加活动、听讲座、时长等）
  max  只按最高分计，不超过 cap（各类获奖、荣誉，「同类只按最高」）
扣分项目（纪律处分、缺勤等）也用 sum，score 允许为负值，会拉低该类总分。

得分计算（前端与后端一致）：
  item_score = clamp(sum_or_max(records.score), 0, cap)   # 扣分项允许负
  section_score = min(section.max,  Σ item_score)          # 基础/拓展各自封顶
  category_score = base + expansion                         # 自然不超过 category.max
  grand_total = Σ category_score（满分 600）
"""

# mode 常量
SUM = "sum"
MAX = "max"

CATEGORIES = [
    {
        "key": "moral",
        "name": "道德与思想素质",
        "max": 180,
        "icon": "🎖️",
        "color": "#ef4444",
        "sections": [
            {
                "name": "基础评定",
                "max": 144,
                "items": [
                    {"key": "m_eval", "name": "班级民主评议", "cap": 35, "mode": MAX,
                     "rule": "自觉拥护党的领导、践行核心价值观，由支书班长根据民主评议结果填，分 35 / 25 两档。",
                     "hint": "录入时选 35 或 25"},
                    {"key": "m_act", "name": "德育活动", "cap": 50, "mode": SUM,
                     "rule": "参加学校/院/班级德育活动（宏德讲坛、院周、主题党团日等），一次 10 分，上限 50。",
                     "hint": "每条 10 分，可多次录入"},
                    {"key": "m_youth", "name": "青年大学习", "cap": 35, "mode": SUM,
                     "rule": "参加当学期所有青年大学习计满分 35，缺勤一次扣 3 分，扣完为止。",
                     "hint": "全勤录 35；缺勤用负数扣分"},
                    {"key": "m_behavior", "name": "学生行为准则", "cap": 40, "mode": SUM,
                     "rule": "良好践行准则满分 40；餐饮浪费、违规用电等被通报每次扣 20，扣完为止。",
                     "hint": "无违规录 40；违规用负数扣分"},
                    {"key": "m_discipline", "name": "纪律处分", "cap": 0, "mode": SUM,
                     "rule": "留校察看扣 144、记过扣 120、严重警告扣 100、警告扣 80。无则不录。",
                     "hint": "无处分留空；有则录入负分"},
                ],
            },
            {
                "name": "拓展评定",
                "max": 36,
                "items": [
                    {"key": "m_honor", "name": "德育类荣誉", "cap": 30, "mode": MAX,
                     "rule": "国 30 / 省 24 / 市 20 / 校 16 / 院 5；集体获奖半数，同类只按最高，上限 30。",
                     "hint": "录入每项得分，取最高"},
                    {"key": "m_service", "name": "学生组织 / 社团 / 班级服务", "cap": 20, "mode": MAX,
                     "rule": "优秀 20、称职 10；各项不累加，上限 20。由对应组织评定。",
                     "hint": "录入 20 或 10，取最高"},
                    {"key": "m_good", "name": "好人好事 / 应急突出表现", "cap": 20, "mode": SUM,
                     "rule": "拾金不昧、义务献血、见义勇为等，或抢险救灾、疫情防控中表现突出，计 20。",
                     "hint": "每条 20 分"},
                    {"key": "m_publish", "name": "发表德育类文章 / 作品", "cap": 10, "mode": SUM,
                     "rule": "在公开刊物、校级及以上媒体发表德育类文章或作品，计 10。",
                     "hint": "每条 10 分"},
                ],
            },
        ],
    },
    {
        "key": "academic",
        "name": "学术与科技创新",
        "max": 120,
        "icon": "🔬",
        "color": "#3b82f6",
        "sections": [
            {
                "name": "基础评定",
                "max": 96,
                "items": [
                    {"key": "a_compete", "name": "参与竞赛 / 萌芽杯 / 大创结题 / 创业实训", "cap": 25, "mode": SUM,
                     "rule": "参与校内外学术科技、创新创业类竞赛并提交完赛作品，或萌芽杯、大创完成结题，或创业实训，计 25。",
                     "hint": "完成一项录 25"},
                    {"key": "a_act", "name": "学术科技活动", "cap": 30, "mode": SUM,
                     "rule": "组织或参加学术科技、创新创业类活动，一次 15 分，上限 30。",
                     "hint": "每条 15 分"},
                    {"key": "a_lecture", "name": "专题讲座 / 报告", "cap": 24, "mode": SUM,
                     "rule": "参加学术科技、创新创业类专题讲座或报告，一次 6 分，上限 24。需在实践教学系统报名获学分或手写心得。",
                     "hint": "每条 6 分"},
                    {"key": "a_study", "name": "刻苦学习（出勤）", "cap": 30, "mode": SUM,
                     "rule": "刻苦学习、积极参加学习活动计满分 30；无故不参加教育教学活动每 1 学时扣 5，扣完为止。",
                     "hint": "全勤录 30；缺勤用负数扣分"},
                ],
            },
            {
                "name": "拓展评定",
                "max": 24,
                "items": [
                    {"key": "a_award", "name": "竞赛获奖", "cap": 24, "mode": MAX,
                     "rule": "按学生手册计分：国一 15/二 12/三 9/优 7；省一 12/二 9/三 7/优 5；市一 9/二 7/三 5/优 3；校一 7/二 5/三 3/优 2；院一 5/二 3/三 2/优 1。同一作品按最高，集体半数，上限 20。挑战杯、互联网+ 等重大赛事全国性重大奖项（教务处认定）记满分 24。",
                     "hint": "录入每项得分，取最高"},
                    {"key": "a_paper", "name": "学术论文 / 专利", "cap": 20, "mode": SUM,
                     "rule": "认真参与科研，当学期取得教务处认定的学术论文、专利等成果，计 20。",
                     "hint": "每项 20 分"},
                ],
            },
        ],
    },
    {
        "key": "sports",
        "name": "体育与身心健康",
        "max": 100,
        "icon": "⚽",
        "color": "#10b981",
        "sections": [
            {
                "name": "基础评定",
                "max": 80,
                "items": [
                    {"key": "s_compete", "name": "体育竞赛参加", "cap": 20, "mode": SUM,
                     "rule": "作为组织者或运动员参加体育类竞赛，一次 10 分；作为观众一次 2 分；上限 20。",
                     "hint": "组织者/运动员录 10，观众录 2"},
                    {"key": "s_act", "name": "体育 / 心理健康活动", "cap": 20, "mode": SUM,
                     "rule": "组织或参加体育或心理健康类相关活动，一次 10 分，上限 20。",
                     "hint": "每条 10 分"},
                    {"key": "s_run", "name": "奔跑在北化跑步打卡", "cap": 30, "mode": SUM,
                     "rule": "完成学期打卡计划，计 30。",
                     "hint": "完成录 30"},
                    {"key": "s_test", "name": "国家大学生体育测试", "cap": 20, "mode": MAX,
                     "rule": "成绩合格及免测试者计 20；不合格计 0。",
                     "hint": "合格录 20，不合格录 0"},
                ],
            },
            {
                "name": "拓展评定",
                "max": 20,
                "items": [
                    {"key": "s_award", "name": "体育竞赛获奖", "cap": 20, "mode": MAX,
                     "rule": "国际一 20/二 18/三 16/优 14；国一 16/二 14/三 12/优 10；省一 12/二 10/三 8/优 6；市一 10/二 8/三 6/优 4；校一 8/二 6/三 4/优 2；院一 6/二 4/三 2/优 1。集体半数，上限 20。",
                     "hint": "录入每项得分，取最高"},
                    {"key": "s_fitness", "name": "全民健身民主认定", "cap": 15, "mode": MAX,
                     "rule": "自觉加强体育锻炼，经班级民主认定分 15 / 10 两档。",
                     "hint": "录入 15 或 10，取最高"},
                    {"key": "s_publish", "name": "发表体育 / 心理类文章", "cap": 10, "mode": SUM,
                     "rule": "在公开刊物、校级及以上媒体发表体育、心理类文章或作品，计 10。",
                     "hint": "每条 10 分"},
                ],
            },
        ],
    },
    {
        "key": "aesthetic",
        "name": "美学与人文素养",
        "max": 100,
        "icon": "🎨",
        "color": "#a855f7",
        "sections": [
            {
                "name": "基础评定",
                "max": 80,
                "items": [
                    {"key": "e_act", "name": "美育活动", "cap": 30, "mode": SUM,
                     "rule": "作为演员、展览作者、参赛者参加一次 10 分；作为观众一次 5 分；上限 30。",
                     "hint": "参赛者录 10，观众录 5"},
                    {"key": "e_lecture", "name": "美育讲座 / 报告", "cap": 30, "mode": SUM,
                     "rule": "组织或参加美育类专题讲座或报告（含美育课程理论教学），一次 10 分，上限 30。",
                     "hint": "每条 10 分"},
                    {"key": "e_mooc", "name": "慕课艺术类课程", "cap": 30, "mode": SUM,
                     "rule": "在慕课等网络资源学习音乐、美术、书法、舞蹈、戏剧等艺术类课程，每学时 5 分，上限 30。",
                     "hint": "每学时 5 分"},
                ],
            },
            {
                "name": "拓展评定",
                "max": 20,
                "items": [
                    {"key": "e_award", "name": "美育比赛获奖", "cap": 20, "mode": MAX,
                     "rule": "国一 20/二 18/三 16/优 13；省一 18/二 16/三 13/优 10；市一 16/二 13/三 10/优 8；校一 13/二 10/三 8/优 5；院一 10/二 8/三 5/优 3。集体半数，上限 20。",
                     "hint": "录入每项得分，取最高"},
                    {"key": "e_exhibit", "name": "个人艺术作品展 / 公演", "cap": 20, "mode": SUM,
                     "rule": "在校期间举办面向校内外的个人艺术作品展览、个人公演，经相关部门认定，计 20。",
                     "hint": "每项 20 分"},
                    {"key": "e_visit", "name": "美育展览 / 实践参观", "cap": 20, "mode": SUM,
                     "rule": "到美育类场馆或基地参观或参加各类活动，一次 4 分，上限 20。",
                     "hint": "每条 4 分"},
                    {"key": "e_publish", "name": "发表美育类文章 / 作品", "cap": 10, "mode": SUM,
                     "rule": "在公开刊物、校级及以上媒体发表美育类文章或作品，计 10。",
                     "hint": "每条 10 分"},
                ],
            },
        ],
    },
    {
        "key": "labor",
        "name": "劳动与社会实践",
        "max": 100,
        "icon": "🌱",
        "color": "#f59e0b",
        "sections": [
            {
                "name": "基础评定",
                "max": 80,
                "items": [
                    {"key": "l_labor_hours", "name": "劳动实践时长", "cap": 20, "mode": SUM,
                     "rule": "参加劳动实践活动（含劳育课程实践），每学期劳动时长达到 10 小时计 20，低于 10 小时不计分。",
                     "hint": "达标录 20"},
                    {"key": "l_volunteer_hours", "name": "志愿服务时长", "cap": 20, "mode": SUM,
                     "rule": "每学期志愿服务时长达到 10 小时计 20，低于 10 小时不计分。",
                     "hint": "达标录 20"},
                    {"key": "l_practice", "name": "寒暑假社会实践", "cap": 15, "mode": SUM,
                     "rule": "利用寒暑假在校外开展社会实践、撰写实践报告，完成当学期任务计 15。",
                     "hint": "完成录 15"},
                    {"key": "l_lecture", "name": "劳动实践专题讲座", "cap": 15, "mode": SUM,
                     "rule": "参加劳动实践类专题讲座或报告（含劳育课程理论），一次 5 分，上限 15。",
                     "hint": "每条 5 分"},
                    {"key": "l_dorm", "name": "宿舍卫生", "cap": 20, "mode": MAX,
                     "rule": "宿舍卫生优(90+)20 / 良(80~90)16 / 中(70~80)12 / 合格(60~70)10 / 不合格 0。",
                     "hint": "录入对应档位分数"},
                ],
            },
            {
                "name": "拓展评定",
                "max": 20,
                "items": [
                    {"key": "l_volunteer_honor", "name": "志愿 / 劳动荣誉", "cap": 10, "mode": MAX,
                     "rule": "在志愿服务、劳动实践中获评国 10 / 省 8 / 市 6 / 校 4 / 院 2，只按最高项，上限 10。",
                     "hint": "录入得分，取最高"},
                    {"key": "l_practice_honor", "name": "社会实践荣誉", "cap": 10, "mode": MAX,
                     "rule": "社会实践活动中个人获国 10 / 省 8 / 市 6 / 校 4 / 院 2，集体获奖团队每人计入相应分数，只按最高，上限 10。",
                     "hint": "录入得分，取最高"},
                    {"key": "l_dorm_honor", "name": "宿舍荣誉", "cap": 5, "mode": MAX,
                     "rule": "宿舍获评市及以上 / 校 / 院「十佳宿舍」「温馨之家」等，每人计 5 / 3 / 2，只按最高，上限 5。",
                     "hint": "录入 5 / 3 / 2，取最高"},
                    {"key": "l_volunteer_extra", "name": "志愿时长超出 10h", "cap": 5, "mode": SUM,
                     "rule": "志愿时长超过 10 小时的，每服务 1 小时计 0.5 分，上限 5。",
                     "hint": "超出部分每小时 0.5"},
                    {"key": "l_labor_extra", "name": "劳动时长超出 10h", "cap": 5, "mode": SUM,
                     "rule": "劳动时长超过 10 小时的，每参与 1 小时计 0.5 分，上限 5。",
                     "hint": "超出部分每小时 0.5"},
                    {"key": "l_publish", "name": "发表劳动实践类文章", "cap": 10, "mode": SUM,
                     "rule": "在公开刊物、校级及以上媒体发表劳动实践类文章或作品，计 10。",
                     "hint": "每条 10 分"},
                ],
            },
        ],
    },
]

# 总分满分
GRAND_MAX = sum(c["max"] for c in CATEGORIES)


def all_items():
    """展平所有 item，用于校验 record 的 item_key 是否合法。"""
    out = []
    for cat in CATEGORIES:
        for sec in cat["sections"]:
            for it in sec["items"]:
                out.append((cat["key"], sec["name"], it))
    return out


def compute_scores(records):
    """根据录入记录计算各类得分。返回 {cat_key: {'score','base','expansion', items:{item_key:score}}} 与总分。"""
    scores = {}
    grand = 0
    for cat in CATEGORIES:
        item_scores = {}
        section_score = {"基础评定": 0, "拓展评定": 0}
        for sec in cat["sections"]:
            s_sum = 0
            for it in sec["items"]:
                vals = [float(r.get("score", 0) or 0)
                        for r in records if r.get("item_key") == it["key"]]
                raw = max(vals) if it["mode"] == MAX and vals else (sum(vals) if it["mode"] == SUM else 0)
                # 扣分项允许负分拉低；非扣分项不低于 0，不超过 cap
                if it["cap"] == 0:
                    val = raw  # 纯扣分项，保持负值
                else:
                    val = min(max(raw, 0), it["cap"])
                item_scores[it["key"]] = val
                s_sum += val
            section_score[sec["name"]] = max(0, min(sec["max"], s_sum))
        cat_score = section_score["基础评定"] + section_score["拓展评定"]
        cat_score = max(0, min(cat["max"], cat_score))
        scores[cat["key"]] = {
            "score": cat_score,
            "base": section_score["基础评定"],
            "expansion": section_score["拓展评定"],
            "items": item_scores,
        }
        grand += cat_score
    return scores, grand
