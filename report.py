"""Render the eight sections of the desk Brief. Working notes are private."""

from html import escape
from pathlib import Path
from itertools import groupby
import re

from engine import DIMS, item_link, number


SECTIONS = (
    "一、市场竞品分析【产品力】",
    "二、购买该品的人群画像分析【竞品买评问分析】",
    "三、词根词库制定【双高词】",
    "四、该链接核心营销点分析【FABE法则】",
    "五、主图",
    "六、第一详情页",
    "七、SKU布局及定价",
    "八、推广计划目标",
)
GROUPS = {
    "外观设计": "桌面厚度 桌面颜色 桌面尺寸 桌腿粗细 壁厚 横撑 承重 移动 颜色 配色 桌板配色 桌架配色 底脚 立柱 横梁",
    "材质与工艺": "桌面材质 桌腿材质 桌腿工艺 甲醛含量（质检报告） 桌面 板材 材质",
    "功能": "升降方式 升降范围 高度调节 配件",
    "安装": "安装方式 安装工具 安装教程",
    "快递": "送货方式 运费险 发货地 发货时效 快递",
    "售后": "质保时长 退货时长",
}
LABELS = [
    ["男", "女"],
    ["18-24岁", "25-29岁", "30-34岁", "35-39岁", "40-49岁", "50岁以上"],
    ["L1", "L2", "L3", "L4", "L5"],
    [
        "新锐白领",
        "资深中产",
        "小镇中年",
        "精致妈妈",
        "都市蓝领",
        "小镇青年",
        "小镇老年",
        "都市银发",
        "GenZ世代",
    ],
]
OLD_FIELDS = (
    "mood",
    "art",
    "shots",
    "summary",
    "titles",
    "test",
    "cover",
    "byline",
    "termNote",
    "findings",
    "caveat",
    "insights",
)
PRIVATE = re.compile(
    r"待取数|待核|待问|待补|未确认|未上架|由运营定|(?<![A-Z0-9])[A-Z][RQ]\d{2,}(?!\d)"
)


def clean(value):
    value = str(value or "").strip()
    return "" if PRIVATE.search(value) else value


def md(value):
    return (
        escape(value, quote=False)
        .replace("\\", "\\\\")
        .replace("|", "\\|")
        .replace("\n", "<br>")
        .replace("](", "] (")
    )


def cell(value, style="", rows=1, cols=1, link=""):
    props = (
        (f' class="{style}"' if style else "")
        + (f' rowspan="{rows}"' if rows > 1 else "")
        + (f' colspan="{cols}"' if cols > 1 else "")
    )
    value = clean(value)
    text, plain = escape(value), md(value)
    if link:
        text = f'<a href="{escape(link)}">{text}</a>'
        plain = f"[{plain}]({link})"
    return f"<td{props}>{text}</td>", [plain] + [""] * (cols - 1)


def table(out, lines, headers, rows, widths=(), span=1):
    out.append("<table>")
    if widths:
        out.append(
            "<colgroup>"
            + "".join(f'<col style="width:{w}%">' for w in widths)
            + "</colgroup>"
        )
    attr = f' colspan="{span}"' if span > 1 else ""
    out.append(
        "<thead><tr>"
        + "".join(f"<th{attr}>{escape(h)}</th>" for h in headers)
        + "</tr></thead><tbody>"
    )
    names = [name for h in headers for name in [md(h)] + [""] * (span - 1)]
    lines.extend(
        [
            "| " + " | ".join(names) + " |",
            "| " + " | ".join(["---"] * len(names)) + " |",
        ]
    )
    for row in rows:
        out.append("<tr>" + "".join(c[0] for c in row if c) + "</tr>")
        cells = [v for c in row for v in (c[1] if c else [""])]
        lines.append("| " + " | ".join(cells) + " |")
    out.append("</tbody></table>")
    lines.append("")


def market(d, out, lines):
    items = d["items"]
    head = ["大类", "属性参数", "自家"] + [
        clean(p.get("shop")) or f"竞品{p['code']}" for p in items
    ]
    rows = [
        [cell("ID", "label", cols=2), cell("")]
        + [cell(p["id"], link=item_link(p["id"])) for p in items],
        [cell("体量", "label", cols=2), cell("")]
        + [cell(p["sales"][1] if p.get("sales") else "") for p in items],
    ]
    products = [d["own"]] + [p["attrs"] for p in items]
    keys = dict.fromkeys(k for p in products for k in p)
    for key in ("页面起价", "120 × 50 cm 实选", "配件与交付", "ID", "体量"):
        keys.pop(key, None)
    groups = {g: [k for k in labs.split() if k in keys] for g, labs in GROUPS.items()}
    remaining = [k for k in keys if not any(k in group for group in groups.values())]
    if remaining:
        groups[""] = remaining
    for g, fields in groups.items():
        for i, k in enumerate(fields):
            label = "桌面尺寸" if k == "长 × 深" else k
            rows.append(
                [cell(g, "group", len(fields)) if not i else None, cell(label, "label")]
                + [cell(p.get(k)) for p in products]
            )
    table(out, lines, head, rows, [13, 18] + [69 / (len(items) + 1)] * (len(items) + 1))


def profile_for(d):
    options = {
        p["id"]: p["profile"]
        for p in d["items"]
        if p.get("profile") and not p.get("ref")
    }
    chosen = d.get("profile_id", "")
    if chosen:
        if chosen not in options:
            raise ValueError("所选画像与当前主竞品数据不匹配")
        return options[chosen]
    if len(options) > 1:
        raise ValueError(
            "存在多份画像，请在 profile_id 指定本次使用的主竞品，不自动平均"
        )
    return next(iter(options.values()), {})


def profile_groups(d, require_purchase=False):
    profile = profile_for(d)
    groups, periods = [], set()
    for dim, defaults in zip(DIMS, LABELS):
        values = {}
        entries = list(profile.get(dim, {}).items())
        if dim == DIMS[-1]:
            entries.extend(profile.get("大快消策略人群", {}).items())
        for label, raw in entries:
            v, _, period = str(raw).partition(" · ")
            if require_purchase and (
                "购买" not in period
                or any(k in period for k in ("浏览", "搜索", "收藏", "加购", "未购买"))
            ):
                raise ValueError("请核实达摩盘画像行为，只取购买人群并记录周期")
            if period:
                periods.add(period)
            if (
                not re.fullmatch(r"(?:\d+(?:\.\d+)?|\.\d+)%", v)
                or not 0 <= float(v[:-1]) <= 100
            ):
                raise ValueError("画像占比请使用 0% 至 100% 的百分数")
            if dim == DIMS[2]:
                label = label.removeprefix("购买力")
            label = {
                "男性用户": "男",
                "女性用户": "女",
                "50岁以上": "50岁以上",
                "50岁及以上": "50岁以上",
                "50岁以上用户": "50岁以上",
                "GenZ": "GenZ世代",
            }.get(label, label)
            if label in values and values[label] != v:
                raise ValueError("同一画像分类的占比冲突")
            values[label] = v
        if require_purchase:
            missing = [k for k in defaults if k not in values]
            if missing:
                raise ValueError("达摩盘画像未填齐，缺少" + dim + " " + "、".join(missing))
        labels = list(dict.fromkeys(defaults + list(values)))
        if dim == DIMS[-1]:
            labels.sort(key=lambda k: -float(values.get(k, "-1%")[:-1]))
        groups.append([(k, values.get(k, "")) for k in labels])
    if len(periods) > 1:
        raise ValueError("同一画像的四项必须使用相同周期")
    return groups


def portrait(d, out, lines):
    groups = profile_groups(d)
    # The example shades the leading 1, 3, 3 and 4 entries respectively.
    highlights = []
    for group, count in zip(groups, (1, 3, 3, 4)):
        ranked = sorted(
            ((k, float(v[:-1])) for k, v in group if v and float(v[:-1]) > 0),
            key=lambda pair: -pair[1],
        )
        highlights.append({k for k, _ in ranked[:count]})
    rows = []
    for idx in range(max(map(len, groups))):
        row = []
        for g, highlighted in zip(groups, highlights):
            k, v = g[idx] if idx < len(g) else ("", "")
            style = "highlight" if k in highlighted else ""
            row.extend([cell(k, style), cell(v, style)])
        rows.append(row)
    priority = [
        clean(x) for x in d.get("priority", []) if isinstance(x, str) and clean(x)
    ]
    rows.append(
        [
            cell("决策关注点\n（ai买评问总结分析）", "label", cols=2),
            cell(" > ".join(priority), "left", cols=6),
        ]
    )
    table(out, lines, ["性别", "年龄", "消费能力", "人群"], rows, span=2)


def keywords(d, out, lines):
    terms = sorted(
        d.get("terms", []), key=lambda t: (t[5] if len(t) > 5 else "", -number(t[1]))
    )
    rows = []
    for root, group in groupby(terms, key=lambda t: t[5] if len(t) > 5 else ""):
        group = list(group)
        for i, term in enumerate(group):
            rows.append(
                [cell(root, "group", len(group)) if i == 0 else None]
                + [cell(v) for v in term[:3]]
            )
    table(
        out,
        lines,
        ["关联词根", "关键词", "搜索人数", "支付转化率"],
        rows,
        [20, 40, 20, 20],
    )
    out.append("<h3>关键词需求标题：</h3>")
    lines.extend(["### 关键词需求标题：", ""])


def advantages(d, out, lines):
    rows = [
        [cell(p[0]), cell(p[1], "left")]
        for p in d.get("points", [])
        if isinstance(p, list) and len(p) == 2 and all(map(clean, p))
    ]
    table(out, lines, ["该链接核心优势点", "优势点给客户带来的好处"], rows, [34, 66])


def render(d, root):
    out, lines = [], []
    for n, title in enumerate(SECTIONS, 1):
        out.append(f'<section id="sec{n}"><h2>{title}</h2>')
        lines.extend(["## " + title, ""])
        if n <= 4:
            (market, portrait, keywords, advantages)[n - 1](d, out, lines)
        out.append("</section>")
    page = Path(__file__).with_name("page.html").read_text(encoding="utf8")
    return page.replace("{{body}}", "\n".join(out)), "\n".join(lines)
