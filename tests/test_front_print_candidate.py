import contextlib
from pathlib import Path
import sys
import unittest
from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools/runpod_worker'))
from front_print_candidate import run_front, STAGES
from multiview_candidate import VIEWS, CandidateError


class Sampler:
    def _inference_model(self, *args, **kwargs):
        return 'sample'


class Pipeline:
    def __init__(self, fail=False):
        self.fail=fail; self.calls=[]
        for stage in STAGES:setattr(self,stage,Sampler())
    def run(self, image, **kwargs):
        self.calls.append((image,kwargs))
        for stage in STAGES:getattr(self,stage)._inference_model()
        if self.fail:raise RuntimeError('model failed')
        return ['mesh']


class Runtime:
    inference_mode=staticmethod(contextlib.nullcontext)


class FrontReconstruction(unittest.TestCase):
    def setUp(self):
        self.images={name:Image.new('RGB',(64,64),(20+i,100,50)) for i,name in enumerate(VIEWS)}
    def test_only_native_front_conditions_inference_other_views_are_explicit_qa(self):
        p=Pipeline(); meshes,receipt=run_front(p,self.images,tensor_runtime=Runtime)
        self.assertEqual(meshes,['mesh'])
        self.assertIs(p.calls[0][0],self.images['front'])
        self.assertEqual(p.calls[0][1]['pipeline_type'],'1536_cascade')
        self.assertEqual(receipt['conditioningViews'],['front'])
        self.assertEqual(set(receipt['comparisonOnlyViews']),set(VIEWS)-{'front'})
        self.assertEqual(receipt['execution'],'CPU_TEST_DOUBLE')
        self.assertFalse(receipt['printReady'])
        self.assertTrue(all(n==1 for n in receipt['completedModelCalls'].values()))
    def test_failure_restores_samplers_and_unlocks_next_invocation(self):
        p=Pipeline(True)
        with self.assertRaises(RuntimeError):run_front(p,self.images,tensor_runtime=Runtime)
        self.assertTrue(all('_inference_model' not in vars(getattr(p,s)) for s in STAGES))
        p.fail=False
        run_front(p,self.images,tensor_runtime=Runtime)
    def test_missing_reference_rejected_before_native_call(self):
        p=Pipeline()
        with self.assertRaises(CandidateError):run_front(p,{'front':self.images['front']},tensor_runtime=Runtime)
        self.assertEqual(p.calls,[])


if __name__=='__main__':unittest.main()
