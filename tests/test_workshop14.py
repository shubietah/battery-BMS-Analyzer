from pathlib import Path
import sys
import unittest
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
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
        for record,(name,group,values,links) in zip(records,data['entries'],strict=True):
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

if __name__ == '__main__':
    unittest.main()
