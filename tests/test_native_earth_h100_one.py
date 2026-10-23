"""Non-paid contract tests: one Earth subject, not a retroactive Dragon retry."""
import unittest
from tools.general3d import native_earth_h100_one as earth
from tools.general3d import native_text_h100_once as core
from native_text_shap_e import fingerprint

class EarthPaidSafety(unittest.TestCase):
    def test_earth_has_exact_one_subject_and_text_only(self):
        x={'job':'7b599ecd-eebd-46b0-a0c7-e9c6bd8490e9',
           'scope':'55055d5f79ce5573d5fb08fb0b0ca7295fe32385ba172872dc2843b51d5d7249'}
        j=earth.native_earth_job(x,1792750000000)
        self.assertEqual(j['subject'],'earth')
        self.assertEqual(j['revision'],'worldifact-native-text-shap-e-pilot-v1')
        self.assertIn('Earth',j['prompt'])
        self.assertEqual(j['expiresAt'],1792750000000+3600000)
        self.assertEqual(len(fingerprint(j)),64)
        self.assertEqual(earth.CONFIRM,'ONE-NATIVE-EARTH-H100-MAX-6USD')
    def test_binds_existing_gpu_operator_not_new_backend(self):
        earth.configure_one_earth()
        self.assertIs(core.native_job,earth.native_earth_job)
        self.assertEqual(core.PROMPT,earth.EARTH_PROMPT)
        self.assertEqual(core.MAX_MODELED_MICRO_USD,6000000)
        self.assertEqual(core.MAX_EXECUTION_SECONDS,1000)
        self.assertEqual(core.MAX_COLD_SECONDS,500)
        self.assertEqual(core.IDLE_SECONDS,5)
        self.assertEqual(core.POOL,'ADA_80_PRO')
        self.assertIn('1',str(core.endpoint_plan({
          'run':'4000000000','job':'7b599ecd-eebd-46b0-a0c7-e9c6bd8490e9',
          'scope':'55055d5f79ce5573d5fb08fb0b0ca7295fe32385ba172872dc2843b51d5d7249',
          'image':'ghcr.io/teslaeco/worldifact-runpod3d@sha256:61be07903ed292daf8154b92346cdaae419211e5200c3e3fa4e732043cfcc624'},{}).get('workers')))
    def test_no_attempt_on_invalid_owner_identity(self):
        earth.configure_one_earth()
        with self.assertRaises(Exception):
            core.identity({'GITHUB_REPOSITORY':'unauthorized/anything'})
if __name__=='__main__':
 unittest.main()
