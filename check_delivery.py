"""Read and validate a generated version without opening a browser."""

from __future__ import annotations
import argparse
import json
import re
from html.parser import HTMLParser
from pathlib import Path
from engine import digest
from report import SECTIONS, render, profile_groups


class Index(HTMLParser):
    def __init__(self):
        super().__init__()
        self.targets = set()
        self.hrefs = []
        self.errors = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "id" in a:
            if a["id"] in self.targets:
                self.errors.append("重复锚点 " + a["id"])
            self.targets.add(a["id"])
        if a.get("href", "").startswith("#"):
            self.hrefs.append(a["href"][1:])
        if tag == "img" and not a.get("src", "").startswith("data:image/"):
            self.errors.append("图片未内嵌")


def verify(path, require_profile=False):
    path = Path(path)
    data = json.loads((path / "evidence.json").read_text(encoding="utf8"))
    checks = json.loads((path / "checksums.json").read_text(encoding="utf8"))
    page = Index()
    page.feed((path / "Brief.html").read_text(encoding="utf8"))
    errors = page.errors
    for name in (
        "Brief.html",
        "Brief.md",
        "HANDOFF.md",
        "inputs.json",
        "evidence.json",
    ):
        if checks.get(name) != digest((path / name).read_bytes()):
            errors.append("校验值变化 " + name)
    expected = set(page.hrefs) | {"sec" + str(n) for n in range(1, 9)}
    raw = (path / "Brief.html").read_text(encoding="utf8")
    md = (path / "Brief.md").read_text(encoding="utf8")
    if (
        tuple(re.findall(r"<h2>(.*?)</h2>", raw)) != SECTIONS
        or tuple(re.findall(r"^## (.+)$", md, re.M)) != SECTIONS
    ):
        errors.append("八个栏目名称或顺序与模板不符")
    if not md.startswith("## " + SECTIONS[0]) or not re.search(
        r'<main[^>]*>\s*<section id="sec1"><h2>', raw
    ):
        errors.append("正文前出现额外内容")
    if (raw, md) != render(data, path):
        errors.append("成品与模板复算结果不一致")
    if require_profile:
        profile_groups(data, require_purchase=True)
    if re.search(r"<(?:img|script|nav|figure|button|header|aside)\b", raw, re.I) or any(
        s in raw or s in md
        for s in ("待取数", "样板", "证据", "AI 构图", "拍摄方案", "样本", "主图文案")
    ):
        errors.append("成品含模板外内容")
    if raw.count("<table>") != 4 or not all(
        f'<section id="sec{n}"><h2>{SECTIONS[n - 1]}</h2>\n</section>' in raw
        for n in range(5, 9)
    ):
        errors.append("表格或人工栏目发生变化")
    for key in sorted(expected - page.targets):
        errors.append("缺少章节 " + key)
    if sum(line[3] for line in data["audit"]) != len(data["evidence"]):
        errors.append("有效量不一致")
    for _, _, raw, valid, extra, dupes, old, invalid in data["audit"]:
        if raw != valid + dupes + old + invalid or extra > valid:
            errors.append("输入量与分项不一致")
    if errors:
        raise ValueError("\n".join(errors))
    return "已核对八栏顺序、四张表、人工留空项、文件校验值和复算结果。"


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    args.add_argument("version", type=Path)
    args.add_argument("--require-profile", action="store_true", help="检查购买人群的四项分布")
    options = args.parse_args()
    print(verify(options.version, options.require_profile))
