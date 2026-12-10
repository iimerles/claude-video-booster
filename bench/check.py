"""Offline acceptance checks. Run python bench/check.py from the project."""
import concurrent.futures
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import av
from PIL import Image

from bench import CLI, prepare
from fixture import make


def run(*args):
    return subprocess.run([sys.executable,"-B",str(CLI),*map(str,args)],
                          capture_output=True,text=True,encoding="utf-8")


class Acceptance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        cls.src,cls.events = make(root/"input")
        cls.out = root/"packs"

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def pack(self,*args):
        path,_ = prepare(self.src,self.out,*args)
        return path,json.loads((path/"MANIFEST.json").read_text(encoding="utf-8"))

    def test_events_and_board_bounds(self):
        path,m = self.pack()
        self.assertTrue(all(any(a<=e["time"]<b for e in m["frames"]) for a,b,*_ in self.events))
        for entry in m["frames"]:
            with Image.open(path/entry["board"]) as im:
                x,y,w,h = entry["box"]
                self.assertTrue(0<=x<x+w<=im.width<=1120)
                self.assertTrue(0<=y<y+h+22<=im.height<=980)

    def test_partial_subtitles_speech_only(self):
        path,m = self.pack("--start","3","--end","4","--mode","speech")
        self.assertEqual(m["boards"],[])
        self.assertEqual(m["cost"]["visual_tokens_est"],0)
        self.assertEqual(json.loads((path/"transcript.json").read_text())[0],
                         {"start":3.,"end":4.,"text":"Build the sample report."})

    def test_zoom_original_pixels_and_clock(self):
        path,m = self.pack("--start","4.9","--end","8","--mode","verify")
        cell = next(e for e in m["frames"] if 5<=e["time"]<5.75)
        self.assertEqual(run("zoom",path,"--id",cell["id"]).returncode,0)
        with av.open(str(self.src)) as c:
            f = next(f for f in c.decode(video=0) if f.pts==cell["pts"])
            self.assertAlmostEqual(float(f.pts*f.time_base),cell["time"])
            with Image.open(path/"zoom"/f'cell_{cell["id"]:03}.png') as im:
                self.assertEqual(im.tobytes(),f.to_image().convert("RGB").tobytes())

    def test_budget_and_failure(self):
        path,m = self.pack("--max-boards","1","--vision-budget","450")
        self.assertLessEqual(m["cost"]["visual_tokens_est"],450)
        self.assertGreater(m["kept"],0)
        self.assertNotEqual(run("prepare",self.src,"--out",self.out,"--vision-budget",1).returncode,0)
        self.assertNotEqual(run("prepare",self.src,"--out",self.out,"--start",90).returncode,0)

    def test_concurrent_cache_and_subtitle_invalidation(self):
        args = ("--subs",str(self.src.with_suffix(".srt")),"--end","4.125")
        with concurrent.futures.ThreadPoolExecutor(2) as e:
            one,two = list(e.map(lambda _:self.pack(*args)[0],range(2)))
        self.assertEqual(one,two)
        marker = one/"MANIFEST.json"
        modified = marker.stat().st_mtime_ns
        self.assertEqual(one,self.pack(*args)[0])
        self.assertEqual(modified,marker.stat().st_mtime_ns)
        srt = self.src.with_suffix(".srt")
        text = srt.read_bytes()
        try:
            srt.write_bytes(text.replace(b"sample",b"revised"))
            self.assertNotEqual(one,self.pack(*args)[0])
        finally:
            srt.write_bytes(text)

    def test_meter_count_and_usage(self):
        from argparse import Namespace
        sys.path.insert(0,str(CLI.parent))
        from vision import ask
        path,m = self.pack()
        args = Namespace(pack=str(path),model="test",question="Evidence?",view="boards",
                         count=False,send=False,max_input_tokens=300,max_output_tokens=100)
        calls = []
        def fake(endpoint,body):
            calls.append(endpoint)
            self.assertEqual(body["messages"][0]["content"][0]["type"],"image")
            if endpoint:
                return {"input_tokens":222}
            return {"content":[{"type":"text","text":"Example"}],"usage":{"input_tokens":223,"output_tokens":1}}
        self.assertIsNone(ask(args,fake)["usage"])
        self.assertEqual(calls,[])
        args.send = True
        args.max_input_tokens = 100
        with self.assertRaises(ValueError):
            ask(args,fake)
        self.assertEqual(calls,["/count_tokens"])
        args.max_input_tokens = 300
        result = ask(args,fake)
        self.assertEqual(result["usage"]["input_tokens"],223)
        self.assertTrue(Path(result["record"]).exists())

    def test_cloud_preview_without_credentials(self):
        p = run("cloud",self.src,"--model","example","--question","What happened?")
        self.assertEqual(p.returncode,0,p.stderr)
        self.assertIs(json.loads(p.stdout)["sent"],False)


if __name__=="__main__":
    unittest.main(verbosity=2)

