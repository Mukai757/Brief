"""Read and validate a generated version without opening a browser."""

from __future__ import annotations
import argparse
import json
import re
from html.parser import HTMLParser
from pathlib import Path
from engine import digest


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


def verify(path):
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
    expected.update(row["id"] for row in data["evidence"])
    for field in ("priority", "insights", "findings", "points", "shots", "gaps"):
        expected.update(
            re.findall(
                r"(?<![A-Z0-9])[A-Z][RQ]\d{2,}(?!\d)",
                json.dumps(data.get(field, []), ensure_ascii=False),
            )
        )
    for key in sorted(expected - page.targets):
        errors.append("缺少证据或章节 " + key)
    if sum(line[3] for line in data["audit"]) != len(data["evidence"]):
        errors.append("有效量不一致")
    for _, _, raw, valid, extra, dupes, old, invalid in data["audit"]:
        if raw != valid + dupes + old + invalid or extra > valid:
            errors.append("输入量与分项不一致")
    if errors:
        raise ValueError("\n".join(errors))
    return f"已核对八节、五个文件的校验值、锚点与 {len(data['evidence'])} 条证据。仍需人工核查引用语义。"


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    args.add_argument("version", type=Path)
    print(verify(args.parse_args().version))
