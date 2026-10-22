import unittest
from tools.oracle_storage_audit.inspect import summarize, REVISION

GIB=1024**3
class Stats:
    f_frsize=1024*1024
    f_blocks=102400
    f_bavail=51200

def fake_stats(path):
    if path in ('/','/mnt/private-owner-data'):
        return Stats()
    raise OSError('PRIVATE_HOST_DEVICE')

class DiskAuditTests(unittest.TestCase):
    def test_root_and_real_second_disk_only(self):
        data={'blockdevices':[
            {'name':'PRIVATE_ROOT_DEVICE','type':'disk','size':str(100*GIB),
             'children':[{'type':'part','mountpoint':'/'}]},
            {'name':'SECRET_SECOND_DEVICE','type':'disk','size':200*GIB,
             'children':[{'type':'part','mountpoint':'/mnt/private-owner-data'}]}
        ]}
        report=summarize(data, fake_stats)
        self.assertEqual(report['revision'],REVISION)
        self.assertTrue(report['verified'])
        self.assertEqual(report['writes'],0)
        self.assertEqual(report['blockDisks'],2)
        self.assertEqual(report['secondaryDiskCount'],1)
        self.assertEqual(report['secondaryMountedCount'],1)
        self.assertEqual(report['secondaryDisks'][0]['sizeGiB'],200)
        self.assertEqual(report['secondaryDisks'][0]['filesystems'][0]['freeGiB'],50)
        self.assertNotIn('SECRET',str(report))
        self.assertNotIn('/mnt/private',str(report))
    def test_unmounted_device_is_not_misreported_as_usable_space(self):
        report=summarize({'blockdevices':[{'type':'disk','size':100*GIB,'mountpoint':'/'},
             {'type':'disk','size':300*GIB,'children':[]}]},fake_stats)
        self.assertFalse(report['secondaryDisks'][0]['mounted'])
        self.assertEqual(report['secondaryDisks'][0]['filesystems'],[])
    def test_malformed_and_untrusted_values_rejected(self):
        for bad in ({}, {'blockdevices':[]}, {'blockdevices':[{'type':'disk','size':-3}]},
                    {'blockdevices':[{'type':'disk','size':4*GIB,'children':'wrong'}]}):
            with self.assertRaises(ValueError): summarize(bad, fake_stats)
    def test_statfs_errors_yield_unknown_not_zero(self):
        value=summarize({'blockdevices':[{'type':'disk','size':90*GIB,'mountpoint':'/'}]},lambda path: (_ for _ in ()).throw(OSError('PRIVATE')))
        self.assertIsNone(value['rootFilesystem']['freeGiB'])
if __name__=='__main__':
    unittest.main()
