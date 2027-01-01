from pathlib import Path
import sys
import unittest
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import os as _os
_os.environ.setdefault("FWSTUDIO_BMS_FAKE", "1")  # tests use the internal simulated pack; the UI never offers it
import workshop14 as w
from pack_status import *
import threading, io
def run(name, data, fail=False):
 s = io.BytesIO(data)
 out=[]
 try:
  result=acquire(name,4,1,out.append,lambda size:s.read(min(3,size)),threading.Event())
 except ValueError:
  if fail: return
  raise
 assert not fail
 assert result.cells==(3700,3698,3691,3702) and result.mask==1 and result.amps==2.5 and result.soc==62
def jbd(cmd,body):
 d=bytes([0,len(body)])+body
 return bytes([221,cmd])+d+struct.pack('>HB',-sum(d)&65535,119)
def daly(cmd,body):
 d=bytes([165,1,cmd,8])+body
 assert len(d)==12
 return d+bytes([sum(d)%256])
def jk(body):
 d=bytes([1,3,len(body)])+body
 return d+link.crc(d)
v=struct.pack('>4H',3700,3698,3691,3702)
j=jbd(3,struct.pack('>HhHHH',1479,-250,310,500,15)+bytes(6)+bytes([0,1,16,62,3,4,1])+struct.pack('>H',2981))+jbd(4,v)
d=daly(148,bytes([4,2])+bytes(6))+daly(144,struct.pack('>4H',148,0,30025,620))+daly(146,bytes([65,1,64,2])+bytes(4))+daly(152,bytes([1])+bytes(7))+daly(149,b'\x01'+v[:6]+bytes(1))+daly(149,b'\x02'+v[6:]+bytes(5))
k=jk(v+bytes(56))+jk(struct.pack('>IIihhIhBB',14791,0,-2500,250,240,1,0,0,62))

class WorkshopTests(unittest.TestCase):
    def test_studio_decode(self):
        import protocol_studio as ps
        for bus,options in ps.INTERFACES.items():
            p=dict(ps.EXAMPLE,adapter=options[0],interface=bus,address='B' if bus in (*ps.IMPORT_ONLY,'CAN') else '')
            self.assertEqual(ps.decode(p,'40 1F 9C FF')[0],{'Voltage':8,'Current':-1})
        self.assertEqual(ps.decode(dict(ps.EXAMPLE,rules='X 0 i32be 1 A'),'FF FF FF FE')[0]['X'],-2)

    def test_studio_rejects_invalid_input(self):
        import protocol_studio as ps
        for delta in [dict(command='reset'),dict(rules='import serial'),dict(size='2'),dict(address='FF'),
                      dict(rules='X 0 u8 1 V\nX 1 u8 1 V'),dict(rate='-1'),dict(adapter='Unknown')]:
            with self.assertRaises(ValueError):
                ps.validate(dict(ps.EXAMPLE,**delta))
        for data in ['','xx','10 12','00 00 00 00\n'*513]:
            with self.assertRaises(ValueError):
                ps.decode(ps.EXAMPLE,data)

    def test_serial_receive_only(self):
        import protocol_studio as ps
        from unittest.mock import patch
        import types
        stop=threading.Event()
        class Fake:
            def __init__(self,*a,**kw): pass
            def __enter__(self):return self
            def __exit__(self,*a):pass
            def read(self,n):
                stop.set()
                return bytes(4)
        with patch.dict(sys.modules,serial=types.SimpleNamespace(Serial=Fake)):
            self.assertEqual(ps.listen(ps.EXAMPLE,'COM4',stop),[bytes(4)])

    def test_protocols(self):
        for name,data in [(link.JBD,j),(link.DALY,d),(JK,k)]:
            with self.subTest(protocol=name):
                run(name,data)
                run(name,data[:-1],True)
                run(name,data[:6]+bytes([data[6]^1])+data[7:],True)

    def test_references(self):
        packs=w.catalog()
        self.assertEqual(len(set(x['family'] for x in packs)),16)
        for x in packs:
            self.assertTrue(x['sources'] and x['reset'] and x['diagnosis'])
            self.assertTrue(all(u.startswith('https://') for u in x['sources']+x['research']))
        self.assertGreaterEqual(len(w.records()),23)

    def test_trend(self):
        a,b=w.ev_data.parse(w.ev_data.demo()),w.ev_data.parse(w.ev_data.demo(True))
        self.assertIn('G042',w.trend(a,b,24))
        with self.assertRaises(ValueError):
            w.trend(a,b,0)

    def test_can(self):
        import adapter_inspect as ai
        self.assertEqual(ai.can_row(struct.pack("=IB3x8s",0x80000123,2,b"AB")), "EXT  123   41 42")
        self.assertIsNone(ai.can_row(struct.pack("=IB3x8s",0x40000123,0,b"")))

    def test_all_controllers_have_a_route(self):
        import controller_catalog as cat
        import bms_profiles as p
        self.assertEqual(len(p.CHOICES),len(set(p.CHOICES)))
        self.assertTrue(set(cat.INDEX) <= set(p.CHOICES))
        for name in p.CHOICES:
            self.assertNotEqual(cat.adapter(name),'No supported adapter for this profile',name)
        self.assertIn('Uno',cat.adapter('BQ3060'))
        self.assertIn('ArduinoOBI',cat.adapter(p.MAKITA))
        self.assertIn('PICkit',cat.adapter(cat.DYSON))
        self.assertIn('no supported',cat.adapter('Dyson V11 screw-in'))

    def test_guide_coverage(self):
        import chip_guide as g
        import bms_profiles as p
        import eeprom_reader as ee
        import bms_core
        import re
        records=g.guide()
        names={r['name'] for r in records}
        self.assertEqual(len(records),len(names))
        self.assertTrue(set(p.CHOICES)|set(ee.ALL) <= names)
        self.assertEqual(set(g.SERVICE_IDS.values()),set(bms_core.SVC))
        def norm(name):
            return re.sub('[^A-Z0-9]','',name.upper())
        for parts in bms_core.CLONE_COMPAT.values():
            for name in parts:
                self.assertTrue(any(norm(r)==norm(name) or (name=='bq40z50' and r==p.DEFAULT) for r in names),name)
        data=g.web_data()
        self.assertEqual(len(records), len(data['entries']))
        for record,(name,group,values,links) in zip(records,data['entries']):
            self.assertEqual(record['name'],name)
            self.assertEqual(record['group'],data['text'][group])
            self.assertEqual([record[k] for k in g.FIELDS],[data['text'][i] for i in values])
            self.assertTrue(all(record[k] for k in g.FIELDS))
            self.assertTrue(links and all(data['text'][i].startswith('https://') for i in links))
        for name in ('USB-UART • TTL','CP2112','Makita XGT','J2534 • vehicle pass-through'):
            self.assertIn(name,names)
        self.assertEqual((Path(__file__).resolve().parents[1]/'docs/CHIP_GUIDE.md').read_text(encoding='utf-8'),g.markdown())

    def test_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            a,b=Path(tmp)/'a',Path(tmp)/'b'
            a.write_bytes(b'ABCD')
            b.write_bytes(b'ACCD')
            self.assertIn('000001  42 → 43',w.compare_bins([a,b]))
            self.assertIn('Identical',w.compare_bins([a,a]))
            b.write_bytes(b'')
            with self.assertRaises(ValueError):
                w.compare_bins([a,b])

class FirmwareTests(unittest.TestCase):
    def setUp(self):
        import firmware_library as fw
        self.fw=fw
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.lib=fw.Library(self.root/'library.db')
        self.addCleanup(self.lib.db.close)
        self.file=self.root/'read.bin'
        self.file.write_bytes(bytes(range(16)))
        self.meta=dict(kind='Original backup',model='Demo',chip='DemoChip',series='4',board='A',chemistry='LFP',version='1',source='Job')

    def test_single_file_data_path(self):
        from unittest.mock import patch
        import runpy
        (self.root/'data').mkdir()
        (self.root/'data'/'firmware_sources.json').write_text('[{"model":"frozen fixture"}]')
        with patch.object(sys,'frozen',True,create=True),patch.object(sys,'_MEIPASS',str(self.root),create=True):
            frozen=runpy.run_path(self.fw.__file__)
        self.assertEqual(frozen['CATALOG'],[{'model':'frozen fixture'}])

    def test_identity_history_and_private_backup(self):
        file2=self.root/'second.bin'
        file2.write_bytes(self.file.read_bytes())
        i=self.lib.add(self.file,self.meta,file2)
        self.lib.add(self.file,dict(self.meta,kind='Donor'))
        self.assertEqual(self.lib.db.execute('SELECT count(*) FROM images').fetchone()[0],1)
        self.lib.log(i,'Stopped','check revision')
        backup=self.root/'copy.db'
        self.lib.backup(backup)
        other=self.fw.Library(backup)
        self.addCleanup(other.db.close)
        self.assertEqual(len(other.rows()),2)
        self.assertTrue(other.rows()[1]['paired'])
        self.assertEqual(other.history(i)[0][2],'check revision')
        with self.assertRaises(FileExistsError):
            self.lib.export(other.rows()[0]['sha256'],self.file)

    def test_reject_changed_reads(self):
        with self.assertRaises(ValueError): self.lib.add(self.file,self.meta,self.file)
        wrong=self.root/'wrong.bin'
        wrong.write_bytes(b'bad')
        with self.assertRaises(ValueError): self.lib.add(self.file,self.meta,wrong)
        with self.assertRaises(ValueError): self.lib.add(self.file,self.meta,expected='bad')
        self.assertFalse(self.lib.rows())
        self.lib.add(self.file,self.meta)
        self.lib.db.execute('UPDATE images SET data=?',(b'changed',))
        with self.assertRaises(ValueError): self.lib.fetch(self.lib.rows()[0]['sha256'])

    def test_records(self):
        for name,data in [('x.hex',b':020000000102FB\n:00000001FF'),('x.srec',b'S10500000102F7\nS9030000FC')]:
            self.assertIn('checksums OK',self.fw.inspect(name,data))
            with self.assertRaises(ValueError): self.fw.inspect(name,data[:-1]+b'0')
            with self.assertRaises(ValueError): self.fw.inspect(name,data.splitlines()[0])
        self.assertIn('uniform',self.fw.inspect('test.bin',bytes(128)))

    def test_match_and_diff(self):
        self.assertIn('Incomplete',self.fw.assess(self.meta,{'chip':'DemoChip'}))
        self.assertIn('Conflict',self.fw.assess(self.meta,dict(self.meta,board='B')))
        self.assertIn('agrees',self.fw.assess(self.meta,self.meta))
        self.assertIn('2 differing',self.fw.compare(b'1234',b'153'))
        self.assertIn('0x3',self.fw.compare(b'1234',b'123'))

    def test_fetch_verifies_all_inputs(self):
        from unittest.mock import patch
        fw=self.fw
        images=[dict(x,size=3,sha256=fw.digest(bytes([n,1,2]))) for n,x in enumerate(fw.CATALOG[:4])]
        with patch.object(fw,'CATALOG',images),patch.object(fw.urllib.request,'urlopen') as download:
            download.return_value=io.BytesIO(b'bad')
            with self.assertRaises(ValueError):
                fw.download_starter()
            self.assertFalse(self.lib.rows())
            download.side_effect=[io.BytesIO(bytes([n,1,2])) for n in range(4)]
            self.assertEqual(self.lib.starter(fw.download_starter()),4)
            self.assertTrue(all(x.args[0].startswith('https://raw.githubusercontent.com/vedderb/vesc_bms_fw/') for x in download.call_args_list))

    def test_catalog_and_zip(self):
        from unittest.mock import patch
        import zipfile
        fw=self.fw
        self.assertTrue(all(x['url'].startswith('https://') for x in fw.CATALOG))
        images=[dict(x,size=3,sha256=fw.digest(bytes([n,1,2]))) for n,x in enumerate(fw.CATALOG[:4])]
        with patch.object(fw,'CATALOG',images):
            for bad in (True,False):
                with zipfile.ZipFile(self.root/'test.zip','w') as z:
                    for n,x in enumerate(images):
                        z.writestr(x['file'],bytes([9 if n==3 and bad else n,1,2]))
                if bad:
                    with self.assertRaises(ValueError): self.lib.starter(self.root/'test.zip')
                    self.assertFalse(self.lib.rows())
                else:
                    self.assertEqual(self.lib.starter(self.root/'test.zip'),4)
                    self.assertEqual(self.lib.starter(self.root/'test.zip'),0)


class ConnectionCatalogTests(unittest.TestCase):
    def test_all_profiles_platform_routes(self):
        import connection_catalog as cc
        import bms_profiles as p
        for model in p.CHOICES:
            for platform in ('linux','win32'):
                rows=cc.options(model,platform)
                ids=[r[0] for r in rows]
                self.assertTrue(rows)
                self.assertEqual(len(ids),len(set(ids)))
                self.assertTrue(all(k in cc.NATIVE for k,_,mode in rows if mode in ('native','simulation')))
                if platform=='linux':
                    self.assertNotIn('ev2400',ids)
                if model in p.SPECIAL or model in (p.MAKITA,p.CUSTOM):
                    self.assertFalse(any(r[2]=='native' for r in rows))
        self.assertEqual(cc.options('unknown'),[])
        self.assertEqual(cc.options('Milwaukee M12')[0][2],'reference')
        self.assertEqual({r[0] for r in cc.options('BQ28Z610','win32')},{'sim','cp2112','diy'})
        self.assertEqual({r[0] for r in cc.options('JK PB')},{'rs485','csv'})

if __name__ == '__main__':
    unittest.main()
