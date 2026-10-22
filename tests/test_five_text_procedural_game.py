import json,os,subprocess,sys,tempfile,unittest
from pathlib import Path
import trimesh

SOURCE=Path('tools/gpu_trials/five_text_procedural_game.py').resolve()
class SceneTest(unittest.TestCase):
 def test_five_real_glbs_have_distinct_objects_and_strict_factual_labels(self):
  with tempfile.TemporaryDirectory() as root:
   env={**os.environ,'WORLDIFACT_PILOT_OUT':root}
   run=subprocess.run([sys.executable,str(SOURCE)],env=env,capture_output=True,text=True,timeout=150)
   self.assertEqual(run.returncode,0,msg=run.stderr[-3000:])
   result=json.loads((Path(root)/'manifest.json').read_text())
   self.assertEqual(len(result['models']),5)
   self.assertIs(result['aiInference'],False)
   self.assertIs(result['hasOriginal8KTextures'],False)
   self.assertIs(result['printReady'],False)
   for m in result['models']:
    raw=(Path(root)/m['filename']).read_bytes()
    self.assertEqual(len(raw),m['bytes'])
    scene=trimesh.load(Path(root)/m['filename'],force='scene')
    self.assertEqual(len(scene.geometry),m['objects'])
    self.assertGreater(m['triangles'],0)
   chess=trimesh.load(Path(root)/'03_led_chess.glb',force='scene')
   keys=list(chess.geometry)
   self.assertEqual(len([x for x in keys if x.startswith('square_')]),64)
   self.assertEqual(len([x for x in keys if x.startswith('piece_')]),32)
if __name__=='__main__':unittest.main()
