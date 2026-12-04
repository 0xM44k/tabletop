import copy, json, os, re, subprocess, sys, tempfile, unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(ROOT, "src"))
from tabletop.generate import applicable, applicable_list, build, load_attack, load_catalog
from tabletop.model import ModelError, load_model, validate
from tabletop.output import to_html, to_markdown

EX = os.path.join(ROOT, "examples", "acme.json")
CAT = {s["id"]: s for s in load_catalog()}


def model():
    return load_model(EX)


class Model(unittest.TestCase):
    def raw(self):
        with open(EX, encoding="utf-8") as fh:
            return json.load(fh)

    def test_valid(self):
        self.assertEqual(model()["name"], "Fictional SaaS company (example)")

    def test_validation_errors(self):
        cases = []
        r = self.raw(); r["assets"][0]["depends_on"] = ["ghost"]; cases.append(r)
        r = self.raw(); r["assets"][1]["data"] = ["nope"]; cases.append(r)
        r = self.raw(); r["assets"][1]["id"] = "web"; cases.append(r)
        r = self.raw(); r["assets"][0]["id"] = "bad id!"; cases.append(r)
        r = self.raw(); del r["name"]; cases.append(r)
        r = self.raw(); r["assets"] = []; cases.append(r)
        r = self.raw(); r["controls"] = "mfa"; cases.append(r)
        for c in cases:
            with self.assertRaises(ModelError):
                validate(c)

    def test_bad_file(self):
        with self.assertRaises(ModelError):
            load_model("/nonexistent.json")
        p = os.path.join(tempfile.mkdtemp(), "m.json"); open(p, "w").write("{")
        with self.assertRaises(ModelError):
            load_model(p)


class BorrowedData(unittest.TestCase):
    def test_a_data_class_is_not_repeated(self):
        m = validate({"name": "M", "data_classes": [{"id": "p", "name": "personal data"}], "assets": [
            {"id": "v", "name": "Vendor", "kind": "vendor"},
            {"id": "a", "name": "A", "kind": "service", "data": ["p"]},
            {"id": "b", "name": "B", "kind": "service", "data": ["p"]}]})
        text = json.dumps(build(m, CAT["vendor"], 1))
        self.assertIn("personal data", text)
        self.assertNotIn("personal data and personal data", text)


class BadInput(unittest.TestCase):
    def raw(self):
        with open(EX, encoding="utf-8") as fh:
            return json.load(fh)

    def cli(self, content, *args, env=None):
        p = os.path.join(tempfile.mkdtemp(), "m.json")
        with open(p, "wb") as fh:
            fh.write(content if isinstance(content, bytes) else json.dumps(content).encode())
        return subprocess.run([sys.executable, "-m", "tabletop", args[0], p, *args[1:]], capture_output=True,
                              env=dict(os.environ, PYTHONPATH=os.path.join(ROOT, "src"), **(env or {})))

    def test_wrong_types_are_reported_not_guessed(self):
        for key, value in (("data_classes", 5), ("data_classes", None)):
            with self.assertRaises(ModelError):
                validate(dict(self.raw(), **{key: value}))
        for field, value in (("internet_facing", "false"), ("internet_facing", 1), ("kind", 3)):
            r = self.raw(); r["assets"][0][field] = value
            with self.assertRaises(ModelError):
                validate(r)
        r = self.raw(); r["data_classes"].append(dict(r["data_classes"][0]))
        with self.assertRaises(ModelError):
            validate(r)

    def test_unreadable_files_give_one_line_errors(self):
        for content in (b"\xff\xfe", b"[" * 200000, b"{"):
            r = self.cli(content, "list")
            self.assertEqual((r.returncode, len(r.stderr.strip().splitlines())), (2, 1), r.stderr[-300:])

    def test_unwritable_output_gives_one_line_error(self):
        r = self.cli(self.raw(), "generate", "--scenario", "ransomware", "-o", os.path.join(tempfile.mkdtemp(), "no", "x.html"))
        self.assertEqual(r.returncode, 2)
        self.assertIn(b"cannot write", r.stderr)
        self.assertNotIn(b"Traceback", r.stderr)

    def test_output_is_utf8_even_when_the_console_is_not(self):
        r = self.raw(); r["name"] = "Z\u00fcrich \u2192 \u6771\u4eac"
        for fmt in ("md", "html"):
            out = self.cli(r, "generate", "--scenario", "ransomware", "--format", fmt, env={"PYTHONIOENCODING": "cp1252"})
            self.assertEqual(out.returncode, 0, out.stderr[-300:])
            out.stdout.decode("utf-8")

    def test_braces_in_your_names_are_left_alone(self):
        r = self.raw()
        for a in r["assets"]:
            a["name"] = a["name"] + " {data} {x}"
        m = validate(r)
        for sid, s in CAT.items():
            if applicable(m, s)[0]:
                ex = build(m, s, 1)
                self.assertIn("{data} {x}", json.dumps(ex), sid)

    def test_catalog_typo_is_still_caught(self):
        s = copy.deepcopy(CAT["ransomware"]); s["injects"][0]["text"] = "{primry} is down"
        with self.assertRaises(ValueError):
            build(model(), s, 1)


class Generate(unittest.TestCase):
    def test_every_scenario_builds_with_no_placeholders_for_full_model(self):
        for sid, s in CAT.items():
            ex = build(model(), s, 1)
            blob = json.dumps(ex)
            self.assertNotIn("{", blob.replace('{"', "").replace("{\\", ""), sid)   # no leftover {placeholder}
            self.assertGreaterEqual(len(ex["injects"]), 4)

    def test_every_scenario_builds_for_minimal_models_where_applicable(self):
        mini = validate({"name": "m", "assets": [{"id": "a" + k, "name": "Thing " + k, "kind": k} for k in ("server", "idp", "repo", "vendor", "storage")] + [{"id": "p", "name": "Public", "kind": "application", "internet_facing": True}]})
        for sid, s in CAT.items():
            ok, _ = applicable(mini, s)
            if ok:
                build(mini, s, 3)                      # must not raise (e.g. empty data classes)

    def test_applicability_follows_model(self):
        bare = validate({"name": "m", "assets": [{"id": "a", "name": "Laptop", "kind": "endpoint"}]})
        ap = {x["id"]: x["applies"] for x in applicable_list(bare)}
        self.assertTrue(ap["ransomware"])
        self.assertFalse(ap["identity"] or ap["web-exfil"] or ap["vendor"] or ap["storage-exposure"])

    def test_primary_is_data_heavy_asset_and_deterministic(self):
        a, b = build(model(), CAT["ransomware"], 1), build(model(), CAT["ransomware"], 1)
        self.assertEqual(a, b)
        self.assertEqual(a["primary_asset"], "db")
        self.assertIn("Customer web app", a["injects"][1]["text"])          # dependants named

    def test_control_probes_use_the_model(self):
        ex = build(model(), CAT["ransomware"], 1)                           # has edr and backups, lacks immutable backups
        qs = " ".join(ex["control_questions"])
        self.assertIn("EDR", qs)
        self.assertNotIn("immutable backups. When did", qs)
        m = model(); m["controls"] = ["immutable-backups"]
        self.assertIn("When did anyone last restore", " ".join(build(m, CAT["ransomware"], 1)["control_questions"]))
        m["controls"] = []
        self.assertIn("no backups at all", " ".join(build(m, CAT["ransomware"], 1)["control_questions"]))

    def test_missing_roles_flagged_and_defaulted(self):
        m = model(); m["roles"] = []
        ex = build(m, CAT["ddos"], 1)
        self.assertTrue(ex["roles_defaulted"])
        self.assertTrue(ex["roles"])


class Output(unittest.TestCase):
    def test_markdown_has_all_sections(self):
        md = to_markdown(build(model(), CAT["identity"], 1))
        for s in ("## Objectives", "## Roles in the room", "## Inject 1", "## Inject 5", "## After-action review"):
            self.assertIn(s, md)

    def test_html_is_inert_and_self_contained(self):
        m = model(); m["assets"][0]["name"] = "</script><img src=x onerror=alert(1)>"
        h = to_html(build(m, CAT["web-exfil"], 1))
        data = h.split('id="data">')[1].split("</script>")[0]
        self.assertNotIn("<", data)
        self.assertNotRegex(h, r'(src|href)="https?://')
        self.assertNotIn("innerHTML", h)


class Attack(unittest.TestCase):
    def mapped(self):
        return [t for s in CAT.values() for i in s["injects"] for t in i.get("attack", [])]

    def test_every_reference_has_a_name_and_no_name_is_unused(self):
        table = load_attack()
        self.assertEqual(set(self.mapped()), set(table["techniques"]))
        for tid in table["techniques"]:
            self.assertRegex(tid, r"^T\d{4}(\.\d{3})?$")
        self.assertIn("MITRE ATT&CK Enterprise v", table["source"])
        self.assertIn("The MITRE Corporation", table["notice"])

    def test_every_scenario_maps_at_least_one_inject(self):
        for s in CAT.values():
            self.assertTrue(any(i.get("attack") for i in s["injects"]), s["id"])

    def test_off_unless_asked_for(self):
        for s in CAT.values():
            ex = build(model(), s, 1) if applicable(model(), s)[0] else None
            if ex is None:
                continue
            self.assertNotIn("attack", ex)
            self.assertFalse(any("attack" in i for i in ex["injects"]))
            self.assertNotIn("MITRE", to_markdown(ex))

    def test_references_in_data_and_markdown(self):
        ex = build(model(), CAT["identity"], 1, attack=True)
        self.assertEqual([t["id"] for t in ex["injects"][1]["attack"]], ["T1114.003"])
        self.assertEqual(ex["injects"][1]["attack"][0]["url"], "https://attack.mitre.org/techniques/T1114/003/")
        md = to_markdown(ex)
        self.assertIn("ATT&CK: [T1114.003](https://attack.mitre.org/techniques/T1114/003/) Email Forwarding Rule", md)
        self.assertIn(ex["attack"]["notice"], md)

    def test_unmapped_injects_stay_unmarked(self):
        ex = build(model(), CAT["ransomware"], 1, attack=True)
        self.assertNotIn("attack", [i for i in ex["injects"] if i["title"] == "Press"][0])


class Cli(unittest.TestCase):
    def run_cli(self, *a):
        env = dict(os.environ, PYTHONPATH=os.path.join(ROOT, "src"))
        return subprocess.run([sys.executable, "-m", "tabletop", *a], capture_output=True, text=True, env=env)

    def test_cli(self):
        self.assertEqual(self.run_cli("list", EX).returncode, 0)
        self.assertEqual(self.run_cli("generate", EX, "--scenario", "ddos", "--format", "md").returncode, 0)
        self.assertEqual(self.run_cli("generate", EX, "--scenario", "nope").returncode, 2)
        bare = os.path.join(tempfile.mkdtemp(), "m.json")
        json.dump({"name": "m", "assets": [{"id": "a", "name": "Laptop", "kind": "endpoint"}]}, open(bare, "w"))
        with_refs = self.run_cli("generate", EX, "--scenario", "ransomware", "--format", "json", "--attack")
        self.assertEqual(json.loads(with_refs.stdout)["injects"][3]["attack"][0]["id"], "T1490")
        p = self.run_cli("generate", bare, "--scenario", "identity")
        self.assertEqual(p.returncode, 2)
        self.assertIn("does not fit", p.stderr)


if __name__ == "__main__":
    unittest.main()
