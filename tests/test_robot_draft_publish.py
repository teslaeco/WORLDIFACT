"""Publication must identify the new failed draft and never expose source/MAKE files."""
import json
from pathlib import Path
import tempfile
import unittest
from tools.runpod_h100_print import publish_robot_draft as draft


class DraftPublication(unittest.TestCase):
    def test_real_marker_selects_exact_new_game_and_no_private_source(self):
        marker=json.loads(draft.MARKER.read_text())
        assets={a['name']:a for a in marker['assets']}
        self.assertEqual(set(assets), draft.prior.PUBLIC_BASE)
        self.assertEqual(assets['outputs/game.glb']['sha256'],
            '91a15769f192ba3b16e58355b4c542a07fa3eeead06ac0a0f00cd3a4157b2a06')
        self.assertEqual(marker['jobId'],'44de88be-b2a4-4ff7-8d59-4eb0af9496da')

    def test_failed_result_cannot_enable_print_downloads_or_acceptance(self):
        marker=json.loads(draft.MARKER.read_text())
        m=draft.manifest(marker,{a['name']:{} for a in marker['assets']})
        self.assertTrue(all(v is False for v in m['approvals'].values()))
        self.assertEqual(m['models']['make']['status'],'REFUSED')
        self.assertIsNone(m['models']['make']['asset'])
        self.assertIsNone(m['models']['make']['downloads'])
        self.assertEqual(m['models']['game']['topology']['status'],'FAIL')
        self.assertEqual(m['models']['game']['triangles'],963222)

    def test_corrupt_public_asset_aborts_live_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'manifest.json';path.write_text('{}')
            with self.assertRaises(ValueError):
                draft.live(tmp,{'files':[{'path':'manifest.json','bytes':2,'sha256':'0'*64}]})


if __name__ == '__main__':
    unittest.main()
