import json, tempfile, unittest, subprocess, sys
from pathlib import Path
from PIL import Image
from spritegate import check, parse_contract, ContractError, junit_report
from make_demo import create

HERE=Path(__file__).parent
BASE=json.loads((HERE/"demo_contract.json").read_text())
class Tests(unittest.TestCase):
    def test_pass(self): self.assertEqual(check(create(),BASE)["status"],"pass")
    def test_fail(self):
        codes={f["code"] for f in check(create(True),BASE)["findings"]}
        self.assertTrue({"MARGIN","EMPTY_FRAME","BASELINE_DRIFT","CENTER_DRIFT"}<=codes)
    def test_size(self): self.assertEqual(check(Image.new("RGBA",(1,1)),BASE)["findings"][0]["code"],"SHEET_SIZE")
    def test_duplicate(self):
        im=create(); im.paste(im.crop((0,0,32,32)),(32,0))
        self.assertIn("DUPLICATE_FRAME",[f["code"] for f in check(im,BASE)["findings"]])
        self.assertEqual(check(im,{**BASE,"allow_duplicate_pairs":[[0,1]]})["status"],"pass")
    def test_empty_ignored(self):
        im=create();im.paste((0,0,0,0),(96,0,128,32))
        c={**BASE,"ignore_frames":[3],"clips":[{"name":"walk","frames":[0,1,2]}]}
        self.assertEqual(check(im,c)["status"],"pass")
        self.assertIn("IGNORED_NOT_EMPTY",[f["code"] for f in check(create(),c)["findings"]])
    def test_alpha_hidden_rgb_ignored(self):
        im=create(); im.paste(im.crop((0,0,32,32)),(32,0));im.putpixel((32,0),(255,0,0,0))
        f=check(im,BASE)["frames"]; self.assertEqual(f[0]["pixel_hash"],f[1]["pixel_hash"])
    def test_threshold(self):
        im=create();im.putpixel((0,0),(1,1,1,12))
        self.assertEqual(check(im,BASE)["status"],"pass")
        self.assertIn("MARGIN",[f["code"] for f in check(im,{**BASE,"alpha_threshold":1})["findings"]])
    def test_invalid_contract(self):
        for changes in ({"cell_width":0},{"padding":17},{"max_coverage":-1},{"unexpected":1},
                        {"clips":[{"name":"a","frames":[0,1]}]},{"columns":4096},{"alpha_threshold":True}):
            with self.subTest(changes=changes), self.assertRaises(ContractError):parse_contract({**BASE,**changes})
    def test_separate_clips(self):
        im=create(); im.paste(im.crop((0,0,32,32)),(32,0))
        c={**BASE,"clips":[{"name":"a","frames":[0]},{"name":"b","frames":[1,2,3]}]}
        self.assertEqual(check(im,c)["status"],"pass")
    def test_junit(self):
        text=junit_report(check(create(True),BASE))
        self.assertIn("<failure",text)
        self.assertNotIn("<failure",junit_report(check(create(),BASE)))
    def test_cli(self):
        for filename,rc in (("demo_pass.png",0),("demo_fail.png",1),("missing.png",2)):
            cp=subprocess.run([sys.executable,str(HERE/"spritegate.py"),str(HERE/filename),str(HERE/"demo_contract.json")],capture_output=True,text=True)
            self.assertEqual(cp.returncode,rc,cp.stderr)
            if rc<2: json.loads(cp.stdout)
    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as temp:
            out=Path(temp)/"out.json";out.write_text("keep")
            cp=subprocess.run([sys.executable,str(HERE/"spritegate.py"),str(HERE/"demo_pass.png"),str(HERE/"demo_contract.json"),"--output",str(out)],capture_output=True)
            self.assertEqual(cp.returncode,2);self.assertEqual(out.read_text(),"keep")
    def test_json_duplicate(self):
        with tempfile.TemporaryDirectory() as tmp:
            c=Path(tmp)/"dup.json"; c.write_text('{"cell_width":32,"cell_width":32}')
            cp=subprocess.run([sys.executable,str(HERE/"spritegate.py"),str(HERE/"demo_pass.png"),str(c)],capture_output=True)
            self.assertEqual(cp.returncode,2)

if __name__=="__main__": unittest.main()
