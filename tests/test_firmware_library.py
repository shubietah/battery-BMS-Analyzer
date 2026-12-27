"""Firmware library additions: catalog rows, known files, Lenovo pack matching, captured saves, folder import."""
from pathlib import Path
import json
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import firmware_library as fw

ROOT = Path(__file__).resolve().parents[1]


def srec(payload=b'\x01\x02\x03\x04'):
    def line(kind, body):
        data = bytes([len(body) + 1]) + body
        return 'S' + kind + (data + bytes([255 - sum(data) % 256])).hex().upper()
    return '\n'.join([line('0', b'\x00\x00HDR'), line('1', b'\x00\x10' + payload), line('9', b'\x00\x00')]) + '\n'


class Catalog(unittest.TestCase):
    def test_rows_are_links_or_pinned_community_builds(self):
        for row in fw.CATALOG:
            self.assertTrue(row['url'].startswith('https://'), row['model'])
            self.assertIn(row['kind'], ('Community image', 'TI firmware', 'OEM utility'))
        # Only open community builds carry a file name; vendor rows are links only.
        self.assertTrue(all(r['kind'] == 'Community image' for r in fw.CATALOG if r.get('file')))
        r1, = [r for r in fw.CATALOG if r['chip'] == 'BQ28Z610-R1']
        self.assertIn('not compatible', r1['note'])
        tin, = [r for r in fw.CATALOG if r['chip'] == 'PIC16LF1847']
        self.assertEqual(len(tin['sha256']), 64)

    def test_known_files_are_hash_only(self):
        self.assertTrue(fw.KNOWN)
        for row in fw.KNOWN:
            self.assertEqual(len(row['sha256']), 64)
            self.assertIn(row['kind'], fw.KINDS)
            self.assertNotIn('url', row)
            self.assertNotIn(row['sha256'], {r.get('sha256') for r in fw.CATALOG})
        # The repository never contains the recognised vendor files themselves.
        names = {row['name'] for row in fw.KNOWN}
        shipped = {p.name for p in ROOT.rglob('*') if p.is_file() and '.git' not in p.parts}
        self.assertFalse(names & shipped)

    def test_lenovo_pack_matching(self):
        hit, = fw.oem_matches('5B10W13961')
        self.assertEqual((hit[0]['model'], hit[1]), ('Lenovo ThinkPad DS550872', '5B10W13961'))
        self.assertEqual(fw.oem_matches('LNV-sb10t83204 ')[0][1], 'SB10T83204')
        self.assertEqual(fw.oem_matches('01AV431', '', None), [])

    def test_laptop_check_lines(self):
        import laptop_service as service
        (text, url), = service.pack_updaters([{'Model': '5B10W51829', 'Laptop': 'LENOVO 20XW'}])
        self.assertIn('DS550872', text)
        self.assertTrue(url.startswith('https://support.lenovo.com/'))
        (text, url), = service.pack_updaters([{'Model': '01AV431', 'Laptop': 'LENOVO 20XW'}])
        self.assertEqual(url, '')
        self.assertIn('not on the DS550872', text)
        self.assertEqual(service.pack_updaters([{'Model': 'X', 'Laptop': 'Dell Inc. Demo'}]), [])



    def test_direct_download_catalog_is_pinned_and_vendor_pages_stay_manual(self):
        direct=[r for r in fw.CATALOG if r.get('download_url')]
        self.assertEqual(len(direct),9)
        for row in direct:
            self.assertTrue(row['download_url'].startswith('https://'))
            self.assertGreater(row['size'],0)
        self.assertTrue(all(not r.get('download_url') for r in fw.CATALOG if r['kind'] in ('TI firmware','OEM utility')))

class Store(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.lib = fw.Library(self.root / 'library.db')
        self.addCleanup(self.lib.db.close)

    def test_mot_is_an_s_record(self):
        self.assertIn('S-record', fw.inspect('v10.mot', srec().encode()))
        with self.assertRaises(ValueError):
            fw.inspect('v10.mot', srec().replace('S9', 'S1').encode())

    def test_arm_elf_import_header(self):
        data = bytearray(52)
        data[:7] = b"\x7fELF\x01\x01\x01"
        data[18:20] = (40).to_bytes(2,"little")
        self.assertIn("ARM ELF", fw.inspect("firmware.elf", bytes(data)))
        with self.assertRaises(ValueError):
            fw.inspect("firmware.elf", b"not an elf")

    def test_suggest_known_file(self):
        data = b'stock image'
        known = dict(kind='Controller image', model='Demo V10', chip='ATSAMD20', version='stock',
                     name='v10.mot', sha256=fw.digest(data), note='never bundled')
        old = fw.KNOWN
        fw.KNOWN = [known]
        try:
            meta = fw.suggest('copy.mot', data)
        finally:
            fw.KNOWN = old
        self.assertEqual((meta['kind'], meta['model'], meta['source']), ('Controller image', 'Demo V10', 'Known file • v10.mot'))
        self.assertEqual(fw.suggest('pack.exe', b'MZ'), {'kind': 'OEM package'})
        self.assertEqual(fw.suggest('a.bin', b'\x01\x02'), {})

    def test_add_data_keeps_checks_and_pairing(self):
        meta = dict(kind='Data flash / EEPROM', model='Pack 1', chip='24C02', source='Own read')
        i = self.lib.add_data('24C02-read.bin', bytes(range(256)), meta, twice=True)
        row, = self.lib.rows()
        self.assertEqual((row['id'], row['paired'], row['chip']), (i, True, '24C02'))
        self.assertEqual(self.lib.fetch(row['sha256']), bytes(range(256)))
        with self.assertRaises(ValueError):
            self.lib.add_data('x.bin', b'', meta)
        with self.assertRaises(ValueError):
            self.lib.add_data('x.bin', b'\x01\x02', dict(meta, model=''))
        self.assertEqual(len(self.lib.rows()), 1)

    def test_import_folder_adds_only_recognised_files(self):
        folder = self.root / 'Dyson'
        folder.mkdir()
        (folder / 'stock.mot').write_text(srec())
        (folder / 'mystery.bin').write_bytes(b'\x01\x02\x03')
        (folder / 'broken.hex').write_text(':00000001FE\n:bad\n')
        (folder / 'notes.txt').write_text('skip')
        (folder / 'sub').mkdir()
        old = fw.KNOWN
        fw.KNOWN = [dict(kind='Controller image', model='Demo V10', chip='ATSAMD20', version='stock', name='stock.mot',
                         sha256=fw.digest((folder / 'stock.mot').read_bytes()), note='n'),
                    dict(kind='Donor', model='Demo V6', chip='PIC', version='1', name='broken.hex',
                         sha256=fw.digest((folder / 'broken.hex').read_bytes()), note='n')]
        try:
            added, known, unknown = self.lib.import_folder(folder)
            again = self.lib.import_folder(folder)
        finally:
            fw.KNOWN = old
        self.assertEqual((added, known), (1, 0))
        self.assertTrue(unknown[0].startswith('broken.hex (Invalid record or checksum'))
        self.assertEqual(unknown[1], 'mystery.bin')
        self.assertEqual(again[:2], (0, 1))
        row, = self.lib.rows()
        self.assertEqual((row['model'], row['kind'], row['source']), ('Demo V10', 'Controller image', 'Known file • stock.mot'))
        with self.assertRaises(ValueError):
            self.lib.import_folder(folder / 'stock.mot')


if __name__ == '__main__':
    unittest.main()
