"""Static, self-contained review report and Yuque-ready Markdown."""

import base64, html, re
from pathlib import Path
from engine import DIMS, item_link

H = lambda x: html.escape(str(x), quote=True)
M = lambda x: (
    str(x)
    .replace("\\", "\\\\")
    .replace("|", "\\|")
    .replace("\n", " ")
    .replace("<", "&lt;")
    .replace(">", "&gt;")
    .replace("](", "] (")
)


def asset(root, name):
    if not re.fullmatch(r"[\w.-]+\.(?:jpe?g|png|webp)", name, re.I):
        raise ValueError("图片只支持任务目录内的 JPG、PNG、WEBP")
    p = root / name
    if (
        p.is_symlink()
        or p.resolve().parent != root.resolve()
        or p.stat().st_size > 10_000_000
    ):
        raise ValueError("图片路径或大小无效")
    mime = p.suffix[1:].lower().replace("jpg", "jpeg")
    return (
        "data:image/"
        + mime
        + ";base64,"
        + base64.b64encode(p.read_bytes()).decode("ascii")
    )


def render(d, root):
    sections = []
    md = [
        "# " + M(d["name"]) + " · 新品立项 Brief",
        "",
        M(d["day"]) + "  " + M(d.get("byline", "")),
        "",
    ]
    nav = []
    out = sections.append

    def section(idx, name):
        if nav:
            out("</section>")
        key = "sec" + str(idx)
        nav.append(f'<a href="#{key}"><i>{idx:02}</i>{H(name)}</a>')
        out(f'<section id="{key}"><h2><em>{idx:02}</em>{H(name)}</h2>')
        md.extend(["", "## " + str(idx) + "　" + name, ""])

    def para(v, style=""):
        if v:
            out(f'<p class="{style}">{H(v)}</p>')
            md.extend([M(v), ""])

    def sub(v):
        out("<h3>" + H(v) + "</h3>")
        md.extend(["", "### " + M(v), ""])

    def table(head, rows):
        rows = list(rows)
        if not rows:
            return
        out(
            '<div class="scroll"><table><thead><tr>'
            + "".join("<th>" + H(c) + "</th>" for c in head)
            + "</tr></thead><tbody>"
        )
        md.extend(["| " + " | ".join(map(M, head)) + " |", "|" + "---|" * len(head)])
        for row in rows:
            out("<tr>" + "".join("<td>" + H(x) + "</td>" for x in row) + "</tr>")
            md.append("| " + " | ".join(map(M, row)) + " |")
        md.append("")
        out("</tbody></table></div>")

    def bullets(vs):
        if not vs:
            return
        out("<ul>" + "".join("<li>" + H(v) + "</li>" for v in vs) + "</ul>")
        md.extend(["- " + M(v) for v in vs] + [""])

    main = [p for p in d["items"] if not p["ref"]]

    def label(p):
        return p["code"] + " · " + (p["shop"] or p["id"])

    nr = sum(r["kind"] == "R" for r in d["evidence"])
    nq = len(d["evidence"]) - nr
    total = sum(x[4] for x in d["audit"] if x[1] == "R")
    head = d.get("cover") or "新品立项 · 竞品与营销方向"
    mood = d.get("mood")
    if mood:
        out(
            "<style>.mood{background-image:url("
            + asset(root, mood)
            + ");background-repeat:no-repeat;background-position:center;background-size:cover;print-color-adjust:exact;-webkit-print-color-adjust:exact}</style>"
        )
    out(
        '<header><div class="over">新品立项　 /　 '
        + H(d["day"])
        + "　 /　 内部评审</div><h1>"
        + H(d["name"])
        + '</h1><div class="by">'
        + H(d.get("byline", ""))
        + "</div><h3>"
        + H(head)
        + "</h3>"
    )
    para(
        d["summary"]
        or "链接已登记。请在下方核实商品信息与缺项，补齐本品资料后再确认营销承诺。"
    )
    out(
        '<div class="stats">'
        + "".join(
            f"<div><strong>{n}</strong>{k}</div>"
            for k, n in [
                ("主竞品", len(main)),
                ("首评", nr),
                ("提问", nq),
                ("关键词", len(d["terms"])),
            ]
        )
        + "</div></header>"
    )
    if mood:
        out(
            '<figure class="tool" style="margin:-4px 0 20px;background:white;padding:9px"><div class="mood" style="aspect-ratio:3/1;border-radius:7px"></div><figcaption>AI 构图参考 · 非实拍　 /　 桌架结构、摇杆位置与相对比例均须用样品复核</figcaption></figure>'
        )
    section(1, "市场竞品分析")
    for p in d["items"]:
        url = item_link(p["id"])
        title = p["title"] or "打开商品页核对"
        mark = "仅参数" if p["ref"] else "主竞品"
        out(
            f'<a class="product" rel="noreferrer" href="{url}" target="_blank"><b>{H(label(p))} ↗</b><span>{H(title)}</span><small>{mark} · {p["id"]}</small></a>'
        )
        md.extend([f"[{M(label(p))}]({url}) · {mark}　" + M(title), ""])
    bullets(d.get("insights", []))
    keys = list(
        dict.fromkeys(
            [
                "长 × 深",
                "桌面",
                "升降方式",
                "升降范围",
                "立柱",
                "横梁",
                "配色",
                "底脚",
                "配件与交付",
                "页面起价",
            ]
            + list(d["own"])
            + [k for p in d["items"] for k in p["attrs"]]
        )
    )
    keys = [
        k for k in keys if k in d["own"] or any(k in p["attrs"] for p in d["items"])
    ]
    rows = [
        [k, d["own"].get(k, "待核")] + [p["attrs"].get(k, "未取得") for p in d["items"]]
        for k in keys
    ]
    rows.append(
        ["月销售额", "立项中"]
        + [
            "仅查参数" if p["ref"] else " · ".join(p["sales"]) or "未取得"
            for p in d["items"]
        ]
    )
    table(["参数", "本品"] + [label(p) for p in d["items"]], rows)
    if not d["own"]:
        para("尚未提供自家确认表。本品信息待确认，不从竞品推定。", "note")
    if d["sources"]:
        sub("本品确认资料")
        out('<div class="parts">')
        for a in d["sources"]:
            if a.get("file"):
                out(
                    '<figure><img alt="'
                    + H(a["part"])
                    + '" src="'
                    + asset(root, a["file"])
                    + '"><figcaption>'
                    + H(a["part"] + " · " + a["sheet"] + " / " + a["imageCell"])
                    + "</figcaption></figure>"
                )
        out("</div>")
        for a in d["sources"]:
            para(
                a["part"]
                + " · "
                + a["sheet"]
                + "　"
                + ("、".join(a["cells"]) or "请复核模板")
                + "　/　"
                + a["hash"][:10],
                "meta",
            )
    sub("待核实清单")
    missing = (
        d["warnings"]
        + d["gaps"]
        + [
            label(p) + " · 尚无参数，请读取页面或补充参数表。"
            for p in d["items"]
            if not p["attrs"]
        ]
    )
    bullets(missing or ["逐项核对未取得的参数，确认页面、客服与确认表的口径。"])
    section(2, "购买人群画像")
    para("达摩盘 · 竞品购买人群。各项独立分布，按商品分别保留。", "meta")
    for p in main:

        def profile(k):
            dist = p["profile"].get(k, {})
            return "　".join(f"{a} {v}" for a, v in dist.items()) or "待取数"

        table(["对象"] + DIMS, [[label(p)] + [profile(k) for k in DIMS]])
    if any(not p["profile"] for p in main):
        para(
            "画像缺项未估算。仅从已关注的竞品进入客群分析，核对商品 ID、购买行为和画像周期，读取对比人群占比。",
            "note",
        )
    sub("决策关注点 · 建议顺序")
    if d["priority"]:
        table(["优先级", "买家关注什么", "依据"], d["priority"])
    else:
        para("尚未确认决策顺序。先在下表查看主题及其原话，再结合商品实际能力排序。")
    if d["counts"]:
        sub("主题提及次数")
        data = sorted(
            d["counts"].items(), key=lambda v: -len(v[1]["Q"]) - len(v[1]["R"])
        )
        table(
            ["主题", "首评与追评合计", "买前提问", "证据示例"],
            [
                [k, len(v["R"]), len(v["Q"]), " · ".join(v["R"][:2] + v["Q"][:2])]
                for k, v in data
            ],
        )
        para(
            f"评价窗口 {d['start']} 至 {d['day']}。{nr} 条有效首评，{total} 条带追评。{nq} 个问题。每条每主题计一次，跨主题可重复。回答仅作佐证。关键词匹配统计不等同于情绪或购买人群占比。",
            "meta",
        )
    bullets([label(p) + "　" + p["note"] for p in main if p.get("note")])
    para(d.get("caveat", ""), "note")
    section(3, "词根词库与标题")
    para(d.get("termNote", ""))
    if d["terms"]:
        table(["关键词", "搜索人数", "支付转化率"], [v[:3] for v in d["terms"]])
        bullets([v[0] + " · " + v[3] for v in d["terms"] if v[3]])
    else:
        para(
            "词库待取数。按类目和词根点选后读取下表的搜索人数及支付转化率。不要用词根卡片人气代替。"
        )
    sub("候选标题")
    for title in d["titles"]:
        para(title, "title")
    if not d["titles"]:
        para("依据本品确认参数和相关词生成，待负责人审核。")
    section(4, "核心营销点")
    if d.get("findings"):
        sub("买前顾虑与用后体验")
        table(["主题", "证据摘录", "判断与边界"], d["findings"])
    if d["points"]:
        sub("建议展示顺序")
        table(["主张", "画面文字", "如何证明", "依据"], d["points"])
    else:
        para("待根据评价和问答排序，每个主张须回查本品资料。")
    section(5, "主图方向")
    for p in main:
        if p.get("visual"):
            para(label(p) + "　" + p["visual"])
    if d["shots"]:
        if mood:
            para("AI 构图参考，仅用于讨论拍摄角度。正式画面需换成样品实拍。", "meta")
        para(
            "勾选需要保留的方案，再保存副本或复制到语雀。示意图用于讨论构图，产品细节以实拍为准。",
            "meta tool",
        )
        out('<div class="shots">')
        for i, (title, copy, scene, goal) in enumerate(d["shots"]):
            image = d.get("art", {}).get(str(i), "")
            img = (
                '<img alt="构图示意" src="' + asset(root, image) + '">' if image else ""
            )
            if not image and mood and i < 3:
                img = f'<div class="mood tool" style="aspect-ratio:1;background-position:{i * 50}% center;border-radius:8px;margin-top:8px"></div>'
            out(
                f'<article><label class="tool"><input type="checkbox" checked> 保留方案 {i + 1}</label>{img}<h3>{H(title)}</h3><b>{H(copy)}</b><p>{H(scene)}</p><small>{H(goal)}</small></article>'
            )
            md.extend(
                [
                    "### " + str(i + 1) + "　" + M(title),
                    "",
                    M(copy) + "　" + M(scene) + "　" + M(goal),
                    "",
                ]
            )
        out("</div>")
    else:
        para("待添加有权使用的实拍图与场景方向。")
    para(d.get("test", ""), "note")
    for j, (name, hint) in enumerate(
        [
            ("详情页", "美工出图后，由运营粘贴。"),
            ("SKU 布局及定价", "运营填写款式、组合与价格。"),
            ("推广计划目标", "运营填写，推广模型不在本任务内。"),
        ],
        6,
    ):
        section(j, name)
        para(hint, "manual")
    out("</section>")
    out('<section id="proof"><h2><em>附</em>样本与证据</h2>')
    md.extend(["", "## 附录　样本与证据", ""])
    para(
        "R 表示首评及其追评，Q 表示提问及其回答。A、B 等字母对应第一节中的商品。",
        "meta",
    )
    table(
        ["商品", "类型", "输入", "有效", "含追评 / 回答", "重复", "窗外", "无效"],
        d["audit"],
    )
    out(
        '<input class="tool search" id="filter" placeholder="搜索编号、原话、主题…" aria-label="搜索证据"><div id="proofs">'
    )
    for row in d["evidence"]:
        note = "　".join([row["date"], " / ".join(row["tags"]), row["source"]])
        ex = (
            ("追评" if row["kind"] == "R" else "答") + " · " + row["extra"]
            if row["extra"]
            else ""
        )
        out(
            '<div class="proof" id="'
            + row["id"]
            + '"><b>'
            + row["id"]
            + "</b><div><small>"
            + H(note)
            + "</small><p>"
            + H(row["text"])
            + "</p><span>"
            + H(ex)
            + "</span></div></div>"
        )
        md.append(
            "- "
            + row["id"]
            + "　"
            + M(row["date"])
            + "　"
            + M(row["text"])
            + "　"
            + M(ex)
        )
    out("</div></section>")
    doc = (Path(__file__).parent / "page.html").read_text(encoding="utf8")
    return doc.replace("@@TITLE@@", H(d["name"])).replace(
        "@@NAV@@", "".join(nav)
    ).replace("@@BODY@@", "".join(sections)), "\n".join(md) + "\n"
