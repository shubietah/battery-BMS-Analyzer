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

    def test_interface_visibility(self):
        row, = lb.windows_rows({'BatteryStatus':[dict(InstanceName=r'ACPI\PNP0C0A\serial_0')]})
        self.assertEqual(row['OS interface'],'Windows CIM • ACPI/PNP0C0A')
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            bat=root/'BAT0'
            bat.mkdir()
            (bat/'type').write_text('Battery')
            (bat/'device'/'i2c-7'/'7-000b').mkdir(parents=True)
            (bat/'device').rename(bat/'path')
            try:
                (bat/'device').symlink_to(bat/'path'/'i2c-7'/'7-000b',target_is_directory=True)
            except OSError:
                self.skipTest('Host cannot create test symlink')
            row,=lb.linux_rows(root)
            self.assertIn('i2c-7',row['OS interface'])

    def test_firmware_precheck(self):
        import laptop_service as service
        for name in service.SUPPORT:
            self.assertEqual(service.brand(name.upper()+' Inc'),name)
        self.assertEqual(service.brand('ASUSTeK COMPUTER INC.'),'ASUS')
        self.assertEqual(service.brand('Hewlett-Packard'),'HP')
        self.assertEqual(service.brand('Other'),'')
        row,=lb.windows_rows({'basic':[{'Name':'Battery'}],'system':{'Manufacturer':'Dell Inc.','Model':'Demo'}})
        self.assertEqual(row['Laptop'],'Dell Inc. Demo')
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            self.assertEqual(service.power(root),'Unknown')
            ac=root/'AC'
            ac.mkdir()
            (ac/'type').write_text('Mains')
            for val,expected in [('0','Offline'),('1','Online'),('9','Unknown')]:
                (ac/'online').write_text(val)
                self.assertEqual(service.power(root),expected)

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
