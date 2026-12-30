import unittest, json, tempfile
from pathlib import Path
from datetime import date
from engine import init, extract_ids, save, six_months_before
from brief import output, handoff
from report import SECTIONS
from check_delivery import verify
from zipfile import ZipFile

URL = "https://detail.tmall.com/item.htm?id="
A = "900000000001"
B = "900000000002"


class Cases(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "new"
        self.d = init(self.root, URL + A, refs=URL + B, day="2026-12-30")

    def write(self, name, s):
        (self.root / name).write_text(s, encoding="utf-8-sig")

    def test_links(self):
        self.assertEqual(
            extract_ids("商家" + URL + A + "&x=1\n" + URL + A + " " + URL + B), [A, B]
        )
        for x in (
            "https://bad.net/item.htm?id=" + A,
            "https://tmall.com.test/?id=" + A,
            URL + "bad",
            URL + A + "&id=" + B,
        ):
            with self.assertRaises(ValueError):
                extract_ids(x)

    def test_empty_private(self):
        self.assertFalse(self.d["own"])
        p = output(self.root)
        v = (p / "Brief.md").read_text(encoding="utf8")
        self.assertTrue(v.startswith("## " + SECTIONS[0]))
        self.assertFalse(self.d["image_search"])
        self.assertIn(A, v)
        self.assertIn(B, v)
        self.assertNotIn("0%", v)
        verify(p)

    def test_id_mismatch(self):
        self.write("attrs-900000000003.csv", "参数,值\n板材,木")
        with self.assertRaises(ValueError):
            output(self.root)

    def test_capture(self):
        save(
            self.root / ("capture-" + A + ".json"),
            {"id": A, "attrs": {"长": "60 cm"}, "title": "测试", "excerpt": "参数"},
        )
        self.assertIn(
            "60 cm", (output(self.root) / "Brief.md").read_text(encoding="utf8")
        )

    def test_mixed(self):
        self.write("reviews-" + B + ".csv", "日期,评价\n2026-11-11,稳定")
        with self.assertRaises(ValueError):
            output(self.root)

    def test_review(self):
        self.write(
            "reviews-" + A + ".csv",
            "日期,评价,追评,评价ID\n2026-06-30,安装安装,组装,x\n2026-06-30,安装安装,安装好看了,x\n2026-06-29,过早,,y\n,无日期,,z\n2027-01-01,未来,,u",
        )
        self.write(
            "questions-" + A + ".tsv", "问题\t回答\n安装难吗\t很稳\n安装难吗\t不难"
        )
        j = json.loads((output(self.root) / "evidence.json").read_text(encoding="utf8"))
        self.assertEqual(j["audit"][0], ["A", "R", 5, 1, 1, 1, 2, 1])
        self.assertEqual(j["audit"][1][3], 1)
        self.assertIn("不难", j["evidence"][1]["extra"])
        self.assertEqual(j["counts"], {"安装": {"R": ["AR01"], "Q": ["AQ01"]}})
        self.assertEqual(six_months_before(date(2024, 8, 31)), date(2024, 2, 29))

    def test_bi(self):
        self.write(
            "terms.csv",
            "关键词,搜索人数,支付转化率,周期\n甲,100,3%,2026-09\n乙,2.1万,1%,2026-09\n甲,100,3%,2026-09",
        )
        self.write("sales-" + A + ".tsv", "月份\t销售额\n2026-10\t9万")
        self.write("profile-" + A + ".csv", "维度,分类,占比,周期\n性别,女,76%,近30天")
        j = json.loads((output(self.root) / "evidence.json").read_text(encoding="utf8"))
        self.assertEqual([t[0] for t in j["terms"]], ["乙", "甲"])
        self.assertEqual(j["items"][0]["sales"][:2], ["2026-10", "9万"])
        self.assertEqual(j["items"][0]["profile"]["性别"]["女"], "76% · 近30天")

    def test_conflict(self):
        self.write("terms.csv", "关键词,搜索人数,支付转化率\n甲,100,3%\n甲,300,1%")
        with self.assertRaises(ValueError):
            output(self.root)

    def test_offline(self):
        self.d["name"] = "</title><script>oops()</script>"
        self.d["items"][0]["reviews"] = [
            dict(text="123@abc.com 13800001111 <img src=x>", date="2026-11-25")
        ]
        save(self.root / "project.json", self.d)
        p = output(self.root)
        html = (p / "Brief.html").read_text(encoding="utf8")
        for bad in ("<img src=x>", "<script>oops()", "123@abc.com", "13800001111"):
            self.assertNotIn(bad, html)

    def test_version(self):
        b = output(self.root)
        self.assertEqual(b, output(self.root))
        self.write("attrs-" + A + ".tsv", "属性\t值\n高\t50")
        c = output(self.root)
        self.assertNotEqual(b, c)
        (c / "Brief.html").write_text("手改", encoding="utf8")
        with self.assertRaises(ValueError):
            output(self.root)
        self.assertTrue((b / "Brief.md").exists())
        with self.assertRaises(FileExistsError):
            init(self.root, URL + A)

    def test_old_report_excluded(self):
        self.d.update(
            mood="../outside.jpg",
            art={"1": "ignored.png"},
            shots=[["old"] * 4],
            titles=["X旧标题"],
            cover="X开头",
            summary="X摘要",
            priority=[["X编号", "X解释", "AR01"]],
            points=[["X主张", "X短文案", "X证明", "AR01"]],
            image_search=True,
        )
        save(self.root / "project.json", self.d)
        p = output(self.root)
        verify(p)
        with ZipFile(handoff(self.root)) as z:
            self.assertFalse(any(n.endswith((".png", ".jpg")) for n in z.namelist()))
            self.assertNotIn("mood", json.loads(z.read("project.json")))
        for name in ("Brief.md", "Brief.html"):
            body = (p / name).read_text(encoding="utf8")
            for bad in (
                "X旧标题",
                "X开头",
                "X摘要",
                "X编号",
                "X主张",
                "AR01",
                "待取数",
                "<img",
                "样本",
                "证据",
                "AI 构图",
            ):
                self.assertNotIn(bad, body)

    def test_real_layout(self):
        self.d.update(priority=["尺寸", "稳定"], points=[["可升降", "坐站切换"]])
        save(self.root / "project.json", self.d)
        self.write(
            "profile-" + A + ".csv",
            "维度,分类,占比,周期\n年龄,35-39岁,23.45%,购买近30天",
        )
        self.write(
            "terms.csv", "关联词根,关键词,搜索人数,支付转化率\n书桌,长书桌,788,3%"
        )
        p = output(self.root)
        verify(p)
        html = (p / "Brief.html").read_text(encoding="utf8")
        for phrase in ("尺寸 &gt; 稳定", "坐站切换", "23.45%", "长书桌", ">书桌<"):
            self.assertIn(phrase, html)
        self.assertNotIn("购买近30天", html)

    def test_choose_profile(self):
        self.d["items"][1]["ref"] = False
        for item, ratio in zip(self.d["items"], ["11%", "61%"]):
            item["profile"] = {"性别": {"女": ratio + " · 购买近30天"}}
        save(self.root / "project.json", self.d)
        with self.assertRaises(ValueError):
            output(self.root)
        self.d["profile_id"] = B
        save(self.root / "project.json", self.d)
        html = (output(self.root) / "Brief.html").read_text(encoding="utf8")
        self.assertNotIn(">11%<", html)
        self.assertIn(">61%<", html)

    def test_profile_chart_labels(self):
        self.write(
            "profile-" + A + ".csv",
            "维度,分类,占比,周期\n性别,女性用户,72%,购买近30天\n"
            "性别,男性用户,28%,购买近30天\n消费能力等级,购买力L3,33%,购买近30天\n"
            "大快消策略人群,GenZ,9.12%,购买近30天",
        )
        html = (output(self.root) / "Brief.html").read_text(encoding="utf8")
        self.assertIn('<td class="highlight">女</td>', html)
        self.assertIn("<td>男</td><td>28%</td>", html)
        self.assertIn('>L3</td><td class="highlight">33%</td>', html)
        self.assertIn('>GenZ世代</td><td class="highlight">9.12%</td>', html)
        self.assertEqual(html.count(">L3</td>"), 1)

    def test_profile_period(self):
        self.d["items"][0]["profile"] = {
            "性别": {"女": "11% · 近7天", "男": "89% · 近30天"}
        }
        save(self.root / "project.json", self.d)
        with self.assertRaises(ValueError):
            output(self.root)

    def test_profile_preflight(self):
        from engine import DIMS
        from report import LABELS

        with self.assertRaisesRegex(ValueError, "未填齐"):
            verify(output(self.root), require_profile=True)
        self.d["items"][0]["profile"] = {
            dim: {name: "10% · 购买近30天" for name in names}
            for dim, names in zip(DIMS, LABELS)
        }
        save(self.root / "project.json", self.d)
        verify(output(self.root), require_profile=True)
        self.d["items"][0]["profile"]["性别"]["男"] = "10% · 浏览近30天"
        with self.assertRaises(ValueError):
            save(self.root / "project.json", self.d)
            output(self.root)

    def test_no_id_confusion(self):
        with self.assertRaises(ValueError):
            init(self.root, URL + A, refs=URL + A)

    def test_headers(self):
        self.write("terms.csv", "词根,搜索人气值,转化率\n甲,2万,2%")
        with self.assertRaises(ValueError):
            output(self.root)

    def test_dates(self):
        self.write("sales-" + A + ".tsv", "月份\t销售额\n2026-13\t0")
        with self.assertRaises(ValueError):
            output(self.root)

    def test_move(self):
        self.write("reviews-" + A + ".csv", "日期,评价\n2026-07-01,质量很好")
        bundle = handoff(self.root)
        new = self.root.parent / "relocated"
        with ZipFile(bundle) as z:
            self.assertNotIn("reviews-" + A + ".csv", z.namelist())
            z.extractall(new)
        self.assertEqual(
            (output(new) / "Brief.md").read_bytes(),
            (new / "readout" / "Brief.md").read_bytes(),
        )
        self.assertEqual(
            (output(new) / "Brief.html").read_bytes(),
            (new / "readout" / "Brief.html").read_bytes(),
        )

    def test_capture_id(self):
        save(self.root / ("capture-" + A + ".json"), {"id": B, "title": "不匹配"})
        with self.assertRaises(ValueError):
            output(self.root)


if __name__ == "__main__":
    unittest.main()
