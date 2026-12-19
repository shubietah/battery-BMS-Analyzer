import json
from pathlib import Path
import tempfile
import unittest
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
import laptop_battery as lb


class LaptopTests(unittest.TestCase):
    def test_linux(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, attrs in [('BAT0',dict(energy_full_design=60000000,energy_full=48000000,
                    voltage_now=11800000, temp=313, charge_now=1100000)),
                    ('BAT1',dict(charge_full=4000000,charge_now=2000000)),
                    ('mouse',dict(scope='Device')), ('empty',dict(present=0))]:
                p = root/name
                p.mkdir()
                for key,val in dict(type='Battery', **attrs).items():
                    (p/key).write_text(str(val))
            a,b = lb.linux_rows(root)
            self.assertEqual((a['Capacity health'],a['Voltage'],a['Temperature'],a['Remaining']),
                             ('80 %','11.8 V','31.3 °C','—'))
            self.assertEqual((b['Charge'],b['Full charge']),('50 %','4 Ah'))

    def test_windows(self):
        a,b = lb.windows_rows({'BatteryStatus':[dict(InstanceName='A',RemainingCapacity=20000),
                    dict(InstanceName='B',Voltage=4294967295)],'BatteryFullChargedCapacity':[
                    dict(InstanceName='B',FullChargedCapacity=60000),dict(InstanceName='A',FullChargedCapacity=40000)]})
        self.assertEqual((a['Charge'],b['Full charge'],b['Voltage']),('50 %','60 Wh','—'))

    def test_fallback_and_save(self):
        rows = list(lb.windows_rows({'basic':[dict(Name='Laptop',EstimatedChargeRemaining=84)]}))
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/'report.json'
            lb.save_snapshot(p,rows,'test')
            report=json.loads(p.read_text(encoding='utf-8'))
            self.assertFalse(report['firmware_included'])
            self.assertEqual(report['batteries'][0]['Charge'],'84 %')

if __name__ == "__main__":
    unittest.main()
