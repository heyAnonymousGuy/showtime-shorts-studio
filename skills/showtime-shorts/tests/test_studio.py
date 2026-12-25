import sys, unittest, tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import tools_extra as x
import reference
from core import save, load

class StudioTests(unittest.TestCase):
    def test_reference_transfer(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"ref.json"
            save(p,dict(moves=["push","whip"],cuts=[0,2],duration=4,saturation=110,brightness=120,caption_y=.4,zoom=1.01))
            plan={"beats":[{"say":"One"},{"say":"Two"},{"say":"Game","card":True}]}
            reference.apply(p,plan)
            self.assertEqual(plan["reference_cuts"],[.5])
            self.assertEqual(plan["beats"][1]["move"],"whip")
            self.assertEqual(plan["caption_y"],.4)
    def test_variations(self):
        with tempfile.TemporaryDirectory() as d:
            x.variations({"id":"test","title":"Title","beats":[{"say":"A door"}]},3,d)
            self.assertEqual(len(list(Path(d).glob("*.json"))),3)
            self.assertEqual(load(Path(d)/"test-v2.json")["beats"][0]["move"],"whip")
    def test_presets(self):
        self.assertEqual(x.PRESETS["reels"][:3],(1080,1920,30))

if __name__=="__main__": unittest.main()
