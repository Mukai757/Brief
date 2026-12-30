"""Local evidence intake. No browser session or external service is needed here."""

from __future__ import annotations
import calendar, csv, hashlib, io, json, posixpath, re
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
from zipfile import ZipFile

VERSION = "1.0"
DAY = date.today


def digest(data):
    return hashlib.sha256(data).hexdigest()


def extract_ids(text):
    found = []
    for link in re.findall(r'https?://[^\s，；、<>"]+', text.replace("\\", "")):
        u = urlsplit(link)
        if u.hostname not in (
            "detail.tmall.com",
            "item.taobao.com",
            "detail.tmall.hk",
            "detail.m.tmall.com",
            "item.m.taobao.com",
        ):
            continue
        nums = parse_qs(u.query).get("id", [])
        if len(nums) != 1 or not re.fullmatch(r"\d{6,20}", nums[0]):
            continue
        if nums[0] not in found:
            found.append(nums[0])
    if not found:
        raise ValueError("未找到带 id 的天猫或淘宝商品长链接。短链请打开后复制地址栏。")
    return found


def item_link(i):
    if not re.fullmatch(r"\d{6,20}", str(i)):
        raise ValueError("商品编号应为数字")
    return "https://detail.tmall.com/item.htm?id=" + str(i)


def six_months_before(d):
    year, month = divmod(d.year * 12 + d.month - 7, 12)
    return date(year, month + 1, min(d.day, calendar.monthrange(year, month + 1)[1]))


def xlsx(source, images=False):
    """OOXML shared/rich text, cached results and WPS DISPIMG references. Never evaluate macros or links."""
    with ZipFile(source) as z:
        if (
            len(z.infolist()) > 12000
            or sum(m.file_size for m in z.infolist()) > 350_000_000
        ):
            raise ValueError("工作簿过大，请分表导入")

        def xml(f):
            if z.getinfo(f).file_size > 45_000_000:
                raise ValueError("单张表过大")
            raw = z.read(f)
            if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:
                raise ValueError("不支持外部实体")
            return ET.fromstring(raw)

        def rel(f):
            folder, base = posixpath.split(f)
            rf = posixpath.join(folder, "_rels", base + ".rels")
            return (
                {
                    n.get("Id"): posixpath.normpath(
                        posixpath.join(folder, n.get("Target"))
                    ).lstrip("/")
                    for n in xml(rf)
                    if n.get("TargetMode") != "External"
                }
                if rf in z.namelist()
                else {}
            )

        def rich(o):
            return "".join(t.text or "" for t in o.findall(".//{*}t"))

        strings = (
            [rich(s) for s in xml("xl/sharedStrings.xml")]
            if "xl/sharedStrings.xml" in z.namelist()
            else []
        )
        media = {}
        if images and "xl/cellimages.xml" in z.namelist():
            refs = rel("xl/cellimages.xml")
            for image in xml("xl/cellimages.xml").findall(".//{*}pic"):
                a, b = image.find(".//{*}cNvPr"), image.find(".//{*}blip")
                if a is None or b is None:
                    continue
                r = b.get(
                    "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed"
                )
                if r in refs:
                    media[a.get("name")] = refs[r]
        sheets = rel("xl/workbook.xml")
        for tab in xml("xl/workbook.xml").find("{*}sheets"):
            k = tab.get(
                "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
            )
            if k not in sheets or "worksheets/" not in sheets[k]:
                continue
            root = xml(sheets[k])
            rows, pics = {}, {}
            for j, row in enumerate(root.findall("{*}sheetData/{*}row"), 1):
                num = int(row.get("r", j))
                line = {}
                for cell in row.findall("{*}c"):
                    ref = cell.get("r", "")
                    col = re.sub("[0-9]", "", ref)
                    typ = cell.get("t")
                    val = cell.findtext("{*}v") or ""
                    if typ == "s" and val:
                        val = strings[int(val)]
                    if typ == "inlineStr":
                        val = rich(cell)
                    match = re.search(
                        r'DISPIMG\("([^"]+)"', cell.findtext("{*}f") or val
                    )
                    if match:
                        if match[1] in media:
                            pics[ref] = media[match[1]]
                        continue
                    val = " ".join(val.split())
                    if val and typ != "e":
                        line[col] = val
                if line:
                    rows[num] = line
            yield (
                tab.get("name", ""),
                rows,
                pics,
                [m.get("ref") for m in root.findall("{*}mergeCells/{*}mergeCell")],
            )


def confirm(paths, root):
    own, notes, assets = {}, [], []

    def add(key, val):
        if key in own and own[key] != val:
            notes.append("多份资料的“" + key + "”不同，请核对原表。")
            own[key] = "待核对 · " + own[key] + " / " + val
        else:
            own[key] = val

    for n, f in enumerate(paths, 1):
        p = Path(f)
        for sheet, rows, pics, merged in xlsx(p, True):
            cells = {c + str(i): v for i, line in rows.items() for c, v in line.items()}
            board = any("板材钢架" in v for v in cells.values()) and any(
                "台面" in v for v in cells.values()
            )
            frame = any("产品标准" in v for v in cells.values()) and any(
                "横梁" in v for v in cells.values()
            )
            kind = "桌板" if board else "桌架" if frame else "待认领"
            keep = {}
            if board:
                dims = [
                    (c, v)
                    for c, v in cells.items()
                    if re.fullmatch(r"\d+\s*[*×xX]\s*\d+\s*cm", v, re.I)
                ]
                if dims:
                    add(
                        "长 × 深",
                        " / ".join(
                            re.sub(r"[*xX]", "×", v.lower().replace("cm", ""))
                            for _, v in dims
                        )
                        + " cm",
                    )
                keep.update(dims)
                for c, v in cells.items():
                    if "台面" in v and "刨花板" in v:
                        add("桌面", re.split("三封边|2[.、]", v)[0].strip("1. "))
                        keep[c] = v
                    if "预埋件" in v:
                        keep[c] = v
                first = dims[0][0][1:] if dims else ""
                if first and "C" + first in cells:
                    add("桌板配色", cells["C" + first])
                    keep["C" + first] = cells["C" + first]
                pic = "A" + first
            elif frame:
                pic = ""
                for c, v in cells.items():
                    if "腿升降" in v:
                        keep[c] = v
                        m = re.search(r"升降高度范围\s*(\d+)\s*[-~至–]\s*(\d+)", v)
                        if m:
                            add(
                                "升降范围",
                                m[1] + "–" + m[2] + "（桌腿）",
                            )
                        m = re.search(
                            r"立柱内外管\s*为?\s*(\d+\s*[*x×]\s*\d+).*?壁厚\s*([\d.]+)",
                            v,
                        )
                        if m:
                            add(
                                "立柱",
                                m[1].replace("*", " × ")
                                + " 方管，壁厚 "
                                + m[2]
                                + "（原标）",
                            )
                        if "手摇棘轮" in v:
                            add(
                                "升降方式",
                                "手摇棘轮"
                                + ("，左右均可插入摇杆" if "左右" in v else ""),
                            )
                        if "可调节底脚" in v:
                            add("底脚", "可调节底脚")
                        pic = "B" + c[1:]
                        if "D" + c[1:] in cells:
                            add("桌架配色", cells["D" + c[1:]])
                            keep["D" + c[1:]] = cells["D" + c[1:]]
                        if "M" + c[1:] in cells:
                            keep["M" + c[1:]] = cells["M" + c[1:]]
                    if ("单横梁" in v or "双横梁" in v) and c.startswith("C"):
                        keep[c] = v
            else:
                notes.append("未匹配已知模板，检查本地参数摘录并将核实值填入本品栏。")
                for c, v in cells.items():
                    if re.search(
                        "尺寸|规格|材质|用料|厚度|升降|高度|宽度|颜色|板材|横梁", v
                    ) and not re.search("报价|价格|电话|成本|联系人", v):
                        keep[c] = v[:200]
                pic = ""
            meta = {
                "part": kind,
                "hash": digest(p.read_bytes()),
                "sheet": sheet,
                "cells": keep,
                "merges": merged,
                "cellImages": len(pics),
                "imageCell": pic if pic in pics else "",
            }
            if pic in pics:
                with ZipFile(p) as z:
                    raw = z.read(pics[pic])
                    if (
                        raw.startswith((b"\x89PNG", b"\xff\xd8"))
                        and len(raw) < 7_000_000
                    ):
                        name = (
                            "part-"
                            + digest(raw)[:12]
                            + (".png" if raw.startswith(b"\x89") else ".jpg")
                        )
                        (root / name).write_bytes(raw)
                        meta["file"] = name
            assets.append(meta)
    return own, notes, assets


def init(folder, links, files=(), refs="", name="新品立项", day=None):
    main = extract_ids(links)
    ref = extract_ids(refs) if refs.strip() else []
    if set(main) & set(ref):
        raise ValueError("同一商品同时作为主竞品和仅查参数款，请明确用途")
    folder = Path(folder)
    if folder.exists() and any(folder.iterdir()):
        raise FileExistsError("目录非空，请更换新任务目录。旧版本未更改。")
    folder.mkdir(parents=True, exist_ok=True)
    own, warn, assets = confirm(files, folder)
    d = {
        "version": VERSION,
        "name": name,
        "day": day or DAY().isoformat(),
        "own": own,
        "sources": assets,
        "warnings": warn,
        "items": [
            dict(
                id=i,
                shop="",
                title="",
                attrs={},
                ref=i in ref,
                note="",
                reviews=[],
                questions=[],
                profile={},
                sales=[],
            )
            for i in main + ref
        ],
        "terms": [],
        "profile_id": "",
        "points": [],
        "image_search": False,
        "priority": [],
        "gaps": [],
    }
    save(folder / "project.json", d)
    return d


def save(path, obj):
    path.write_text(
        json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
    )


def redact(s):
    t = re.sub(
        r"(?<!\d)1[3-9]\d{9}(?!\d)|[\w.+-]+@[\w.-]+|https?://\S+", "[已隐藏]", str(s)
    )
    return re.sub(r"[\x00-\x08\x0b-\x1f]", "", t).strip()


def readtab(f):
    if f.suffix.lower() == ".xlsx":
        for sh, rows, _, _ in xlsx(f):
            yield sh, rows
    else:
        b = f.read_bytes()
        try:
            txt = b.decode("utf-8-sig")
        except UnicodeDecodeError:
            txt = b.decode("gb18030")
        reader = csv.reader(
            io.StringIO(txt), delimiter="\t" if "\t" in txt.split("\n")[0] else ","
        )
        yield "CSV", {j: dict(enumerate(line)) for j, line in enumerate(reader, 1)}


def records(f, kind):
    required = {
        "reviews": [
            "评价内容",
            "评价",
            "评论内容",
            "初评内容",
            "首评",
            "评价正文",
            "买家评价",
            "评论",
            "内容",
        ],
        "questions": ["问题", "提问内容", "问题内容", "提问"],
        "terms": ["关键词", "搜索词"],
        "profile": ["维度"],
        "attrs": ["参数", "属性"],
        "sales": ["销售额"],
    }[kind]
    hit = False
    for sh, rows in readtab(f):
        headers = None
        for rn, row in rows.items():
            if not headers:
                if any(v.strip() in required for v in row.values()):
                    headers = {c: v.strip() for c, v in row.items()}
                    hit = True
                continue
            vals = {headers[c]: str(v).strip() for c, v in row.items() if c in headers}

            def pick(*labels):
                return next((vals[label] for label in labels if vals.get(label)), "")

            text = pick(*required)
            if not text:
                continue
            src = f"{sh}!{rn}"
            if kind == "terms":
                yield [
                    text,
                    pick("搜索人数"),
                    pick("支付转化率"),
                    pick("用途", "备注"),
                    pick("周期", "月份"),
                    pick("关联词根", "词根"),
                ]
            elif kind == "profile":
                yield [
                    text,
                    pick("分类", "标签"),
                    pick("占比", "对比人群占比"),
                    pick("周期", "月份"),
                ]
            elif kind == "attrs":
                yield [text, pick("值", "参数值", "内容")]
            elif kind == "sales":
                yield [pick("月份"), text, pick("说明", "备注")]
            else:
                ds = pick(
                    "日期",
                    "评价时间",
                    "初评时间",
                    "评论时间",
                    "时间",
                    "提问时间",
                    "评价日期",
                )
                if re.fullmatch(r"\d{5}(\.\d+)?", ds):
                    ds = date.fromordinal(
                        date(1899, 12, 30).toordinal() + int(float(ds))
                    ).isoformat()
                match = re.match(r"(\d{4})[-/.年](\d{1,2})[-/.月](\d{1,2})", ds)
                if match:
                    ds = "-".join(x.zfill(2) for x in match.groups())
                yield dict(
                    text=redact(text),
                    date=ds,
                    extra=redact(
                        pick("追评内容", "追加评价", "追评")
                        if kind == "reviews"
                        else pick("回答", "回答内容", "答案")
                    ),
                    key=pick("评价ID", "问题ID", "评论ID"),
                    source=src,
                )
    if not hit:
        raise ValueError(f"{f.name} 表头未识别，需要 " + required[0])


def number(v):
    s = str(v).replace(",", "").strip()
    try:
        return float(s.rstrip("万亿")) * (
            1e8 if s.endswith("亿") else 1e4 if s.endswith("万") else 1
        )
    except ValueError:
        return -1


def take(d, root):
    log = []
    products = {p["id"]: p for p in d["items"]}
    for f in sorted(root.iterdir()):
        if (
            not f.is_file()
            or f.suffix.lower() not in (".csv", ".tsv", ".xlsx", ".json")
            or f.name == "project.json"
            or f.name.startswith("~")
        ):
            continue
        k, _, pid = f.stem.partition("-")
        if k == "capture" and f.suffix == ".json":
            data = json.loads(f.read_text(encoding="utf-8-sig"))
            if pid != str(data.get("id", "")):
                raise ValueError("采集文件名和内容的商品编号不一致")
            if pid not in products:
                raise ValueError("采集文件与本任务商品不符")
            it = products[pid]
            for field in ("title", "shop"):
                if not it.get(field):
                    it[field] = str(data.get(field, ""))
            for a, b in data.get("attrs", {}).items():
                it["attrs"].setdefault(a, str(b))
            it.setdefault("clips", []).append(redact(data.get("excerpt", ""))[:3000])
            log.append([f.name, digest(f.read_bytes()), 1])
            continue
        if k not in ["terms", "profile", "reviews", "questions", "sales", "attrs"]:
            continue
        if f.suffix == ".json":
            raise ValueError("补充表请使用 TSV、CSV 或 XLSX")
        if k != "terms" and pid not in products:
            raise ValueError(f"{f.name} 未匹配本次商品，暂不混入")
        p = products.get(pid, {})
        if p.get("ref") and k != "attrs":
            raise ValueError("升级款仅允许导入参数")
        rows = list(records(f, k))
        for v in rows:
            if k == "terms":
                d[k].append(v)
            elif k == "profile":
                if v[0] == "大快消策略人群":
                    v[0] = DIMS[-1]
                if v[0] not in DIMS or not v[1] or not v[2] or not v[3]:
                    raise ValueError("画像需要维度、分类、占比、周期")
                dest = p[k].setdefault(v[0], {})
                newval = v[2] + " · " + v[3]
                if dest.get(v[1], newval) != newval:
                    raise ValueError("同一画像分类存在多个占比或周期")
                dest[v[1]] = newval
            elif k == "sales":
                if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", v[0]):
                    raise ValueError("销售额须带实际 YYYY-MM 月份")
                if not p[k] or p[k][0] < v[0]:
                    p[k] = v
            elif k == "attrs":
                if v[0] in p[k] and p[k][v[0]] != v[1]:
                    d["warnings"].append(pid + " " + v[0] + " 两份来源不同，请核实")
                else:
                    p[k][v[0]] = v[1]
            else:
                p[k].append(v)
        log.append([f.name, digest(f.read_bytes()), len(rows)])
    return log


DIMS = ["性别", "年龄", "消费能力等级", "大快销策略人群"]
TOPICS = {
    "尺寸与空间": "尺寸|宽度|宽窄|长宽|缝|齐平|小户型|放不下|公分|定制|沙发|床旁|空间|占地|窄桌|窗台|靠墙",
    "升降与高度": "升降|高度|调节|高低|升高|齐平|手摇|摇杆|摇把|调高|调低",
    "稳定与承重": "稳|晃|承重|牢固|结实|摇摆|扎实|抖动",
    "板材与做工": "桌板|桌面|板材|材质|厚实|厚重|做工|细腻|毛刺|瑕疵|平整",
    "安装": "安装|组装|自己装|装桌|装起来|螺丝|搭把手|说明书",
    "气味": "异味|味道|气味|刺鼻|有味|没味",
    "移动与配件": "移动|轮子|滚轮|脚轮|插排|推拉|万向轮|刹车",
}


def prepare(d):
    asof = date.fromisoformat(d["day"])
    lo = six_months_before(asof)
    counts = {}
    evidence = []
    audit = []
    seen_ids = set()
    for j, p in enumerate(d["items"]):
        pid = p["id"]
        item_link(pid)
        if not isinstance(pid, str):
            raise ValueError("商品编号必须保留为字符串")
        if pid in seen_ids:
            raise ValueError("重复商品编号")
        seen_ids.add(pid)
        p["code"] = chr(65 + j) if j < 26 else str(j + 1)
        if p.get("ref"):
            if any(p.get(f) for f in ["reviews", "questions", "sales", "profile"]):
                raise ValueError("升级款有非参数输入，已中止合并")
            continue
        for kind, code in [("reviews", "R"), ("questions", "Q")]:
            seen = {}
            invalid = old = dups = extra = 0
            for row in p.get(kind, []):
                text = redact(row.get("text", ""))
                ds = row.get("date", "")
                ex = redact(row.get("extra", ""))
                if not text:
                    invalid += 1
                    continue
                if code == "R":
                    try:
                        dt = date.fromisoformat(ds)
                    except (ValueError, TypeError):
                        invalid += 1
                        continue
                    if not lo <= dt <= asof:
                        old += 1
                        continue
                key = row.get("key") or (
                    (ds if code == "R" else "") + re.sub(r"\s", "", text)
                )
                if key in seen:
                    dups += 1
                    r = seen[key]
                    if ex and ex not in r["extra"].split(" / "):
                        r["extra"] = " / ".join(filter(None, [r["extra"], ex]))
                    continue
                seen[key] = dict(
                    id=p["code"] + code + str(len(seen) + 1).zfill(2),
                    kind=code,
                    text=text,
                    date=ds,
                    extra=ex,
                    source=row.get("source", "页面可见"),
                )
            for r in seen.values():
                extra += bool(r["extra"])
                body = r["text"] + (" " + r["extra"] if code == "R" else "")
                r["tags"] = [
                    t
                    for t, pat in d.get("topics", TOPICS).items()
                    if re.search(pat, body)
                ]
                for t in r["tags"]:
                    counts.setdefault(t, {"R": [], "Q": []})[code].append(r["id"])
                evidence.append(r)
            audit.append(
                [
                    p["code"],
                    code,
                    len(p.get(kind, [])),
                    len(seen),
                    extra,
                    dups,
                    old,
                    invalid,
                ]
            )
    terms = {}
    for v in d["terms"]:
        if len(v) < 3 or number(v[1]) < 0 or not v[2]:
            raise ValueError("关键词需同时给出搜索人数与支付转化率")
        x = list(v) + [""] * (5 - len(v))
        key = (x[0], x[4], x[5] if len(x) > 5 else "")
        if key in terms and terms[key][1:3] != x[1:3]:
            raise ValueError("同周期关键词指标冲突 " + x[0])
        terms[key] = x
    d["terms"] = sorted(terms.values(), key=lambda v: -number(v[1]))
    d.update(audit=audit, counts=counts, evidence=evidence, start=lo.isoformat())
    return d
