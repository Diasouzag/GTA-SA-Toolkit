import unittest,tempfile
from pathlib import Path
from unittest.mock import patch
from tools.generation import pipeline as p

class GenerationTests(unittest.TestCase):
    def test_formats(self):
        for suffix in (".glb",".obj"):
            path=Path("a"+suffix)
            self.assertEqual(p.control(path),path)
        with self.assertRaises(ValueError): p.control(Path("file.exe"))

    def test_bad_image(self):
        with self.assertRaises(ValueError): p.triposr(Path("a.txt"),None,None,None,None)

    def test_weight_gate(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as tmp:
            root=Path(tmp)
            for f in ("env/Scripts/python.exe","weights/config.yaml","weights/model.ckpt","source/run.py","dino/config.json"):
                (root/f).parent.mkdir(exist_ok=True,parents=True)
                (root/f).touch()
            src=root/"a.png"
            src.write_bytes(bytes.fromhex("89504e470d0a1a0a"))
            with patch.object(p,"HOME",root),patch.object(p,"invoke") as call:
                with self.assertRaisesRegex(ValueError,"SHA-256"): p.triposr(src,None,None,None,None)
                call.assert_not_called()

    def test_offline_cli_output_directory_exists_before_launch(self):
        from types import SimpleNamespace

        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as tmp:
            root = Path(tmp)
            required = ("env/Scripts/python.exe", "source/run.py", "weights/config.yaml",
                        "weights/model.ckpt", "dino/config.json")
            for relative in required:
                path = root / relative
                path.parent.mkdir(exist_ok=True, parents=True)
                path.touch()
            src = root / "reference.png"
            src.write_bytes(b"\x89PNG\r\n\x1a\n")
            run = root / "run"
            run.mkdir()
            args = SimpleNamespace(resolution=96, chunk=1024, format="glb")

            def check_output_folder(*_):
                self.assertTrue((run / "0").is_dir())

            with patch.object(p, "HOME", root), patch.object(p, "sha", return_value=p.CHECKPOINT):
                with patch.object(p, "invoke", side_effect=check_output_folder) as invoke:
                    self.assertEqual(p.triposr(src, run, args, {}, {}), run / "0" / "mesh.glb")
                    invoke.assert_called_once()
