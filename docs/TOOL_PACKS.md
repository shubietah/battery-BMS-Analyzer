# Power tools and vacuums • identification and triage

Open **BMS Analyzer → Workshop → Tool batteries**. Search the family, pack or charger number. Examples identify variants. Confirm regional part number, interface, serial and charger manual. Record the original pattern and the device displaying it. Stop using damaged, swollen, wet or overheating packs and consult the manufacturer. No signal pin assignments or reset procedures are inferred from housing or voltage. Never bridge contacts or use a different family's service adapter.

All reset research below is unverified on hardware and available as reference only. Community projects are independent sources. No code or firmware is imported from them.

## Milwaukee M18

48-11-1850 • XC5.0

Match the M18 slide bay on the 48-59-1812. Record charger model, LED color and cadence. On the cited multi-bay charger, slow red can indicate a queued pack. Fast red indicates temperature delay. Check its exact legend.

[Manufacturer reference 1](https://www.milwaukeetool.com/48-11-1850) · [Manufacturer reference 2](https://www.milwaukeetool.com/products/details/m18-m12-multi-voltage-charger/48-59-1812) · [Manufacturer reference 3](https://documents.milwaukeetool.com/58-14-0187d2.pdf#page=3)

**Reset evidence** — Community diagnostic protocol and reports of unsuccessful resets. No verified PF clear. [Community reference 1](https://github.com/mnh-jansson/m18-protocol/issues/28) · [Community reference 2](https://github.com/mnh-jansson/m18-protocol)

## Milwaukee M12

48-11-2420 • CP2.0

Match the M12 stem bay on the 48-59-1812. Record the M12 bay separately. If a second pack is charging, check the queue before diagnosing a charge failure. Record persistent fault indications for service.

[Manufacturer reference 1](https://www.milwaukeetool.com/products/details/m12-redlithium-cp2-0-battery/48-11-2420) · [Manufacturer reference 2](https://www.milwaukeetool.com/products/details/m18-m12-multi-voltage-charger/48-59-1812) · [Manufacturer reference 3](https://documents.milwaukeetool.com/58-14-0187d2.pdf#page=3)

**Reset evidence** — Unknown • no pack-specific PF clear established in the reviewed sources. 

## DeWalt 18V XR

DCB184-XJ • 5 Ah

Match the XR slide interface and the regional charger compatibility table. Check the pack gauge, seat and charger separately. Log any temperature hold and repeat only once the charger permits normal operation.

[Manufacturer reference 1](https://www.dewalt.co.uk/en-gb/product/dcb184-xj/18v-xr-5ah-battery) · [Manufacturer reference 2](https://assets.dewalt.com/GLOBALBOM/QU/DCS312B/1/Instruction_Manual/EN/N765355_DCS312.pdf#page=9)

**Reset evidence** — Unknown • no pack-specific PF clear established in the reviewed sources. 

## DeWalt 20V MAX

DCB205 • 5 Ah

Confirm DCB205 and charger model against the US instructions. Distinguish the fuel gauge from the charger status. Record the hot or cold delay separately from a failure to recognize the pack.

[Manufacturer reference 1](https://www.dewalt.com/en-us/product/dcb205/20v-max-5ah-battery) · [Manufacturer reference 2](https://assets.dewalt.com/GLOBALBOM/QU/DCS312B/1/Instruction_Manual/EN/N765355_DCS312.pdf#page=9)

**Reset evidence** — Unknown • no pack-specific PF clear established in the reviewed sources. 

## DeWalt FLEXVOLT

DCB606 • 20V/60V MAX

Use the exact FLEXVOLT housing, transport cap instructions and approved charger. Leave switching contacts untouched. Record the tool voltage platform when comparing runtime. Check whether the symptom follows the pack across approved tools. Stop if contact damage is visible.

[Manufacturer reference 1](https://www.dewalt.com/en-us/product/dcb606/flexvolt-20v60v-max-6ah-battery) · [Manufacturer reference 2](https://assets.dewalt.com/GLOBALBOM/QU/DCS312B/1/Instruction_Manual/EN/N765355_DCS312.pdf#page=9)

**Reset evidence** — Unknown • no pack-specific PF clear established in the reviewed sources. 

## Bosch Professional

GBA 18V 4.0Ah • 1600Z00038

Match the Professional 18V rails and exact GAL charger label. Record the red and green indicators and whether they flash or stay lit. Match the charger manual before classifying temperature delay or charge rejection.

[Manufacturer reference 1](https://www.bosch-professional.com/lb/en/products/gba-18v-4-0ah-1600Z00038) · [Manufacturer reference 2](https://www.bosch-professional.com/binary/manualsmedia/o565949v21_160992AB3C_202503.pdf#page=8)

**Reset evidence** — Unknown • no pack-specific PF clear established in the reviewed sources. 

## Ryobi ONE+

PBP005 • 18V 4 Ah

Check the ONE+ stem and both retaining tabs. Match the charger model. Inspect the latch and contact area for damage. Compare the onboard indication with the approved charger response. Record whether a second compatible tool has the same symptom.

[Manufacturer reference 1](https://www.ryobitools.com/products/33287195121)

**Reset evidence** — PBP005 lock reports and a community schematic. Recovery remains unconfirmed. [Community reference 1](https://github.com/mnh-jansson/open-battery-information/discussions/57) · [Community reference 2](https://github.com/bjkayani/ryobi-battery-repair/blob/main/pcb/ryobi-pbp005-battery-pcb.kicad_sch)

## Makita XGT

BL4040 • 40V max 4 Ah

Match the XGT interface and DC40RA charger. Keep LXT and OBI service equipment separate. Record pack LEDs and charger pattern separately. Check that the housing seats correctly and cooling openings are clear. LXT service commands do not apply.

[Manufacturer reference 1](https://makitatools.com/products/details/BL4040/) · [Manufacturer reference 2](https://makitatools.com/products/details/DC40RA/)

**Reset evidence** — Community XGT lockout reset claim • M5DIN and ESP32 projects. Exact pack revision and post-repair protection behavior unverified. Separate from the LXT workflow. [Community reference 1](https://github.com/no-body-in-particular/m5din-makita-xgt) · [Community reference 2](https://github.com/Belik1982/esp32-makita-xgt-bms-reader)

## Dyson V10

Cyclone V10 • 969352-03 example

Match the machine serial, screw fixing and charge socket to the parts page. Record light pattern on charge and trigger. If the motor pulses, check the air path and filter using the manual before attributing it to the battery.

[Manufacturer reference 1](https://www.dyson.com/support/journey/replacement-parts/969352-03.282256-01) · [Manufacturer reference 2](https://www.dyson.com/content/dam/dyson/maintenance/user-guides/en_US/vacuumcleaners/cordlessstickvacuums/sv10/Dyson%20V10%20User%20Manual.pdf#page=10)

**Reset evidence** — Community replacement firmware only. Original firmware PF clear unknown. Confirm exact V10 PCB and processor. [Community reference 1](https://github.com/davidmpye/V10_Dyson_BMS/)

## Dyson V11 click-in

970938-01 example

Check for the red battery release button and verify the serial with Dyson. The two mounting types differ. Record which attachment is fitted, display alert and charge response. Compare direct charging with the dock using the specified charger. Confirm the variant before ordering.

[Manufacturer reference 1](https://www.dyson.com/vacuum-cleaners/replacement-battery/v11) · [Manufacturer reference 2](https://www.dyson.com/content/dam/dyson/maintenance/user-guides/en_US/vacuumcleaners/cordlessstickvacuums/v11/447921-01.pdf#page=2) · [Manufacturer reference 3](https://www.dyson.com/support/journey/replacement-parts/970938-01)

**Reset evidence** — Community replacement firmware only. Original firmware PF clear unknown. Only investigate boards matching ATSAMD20E15, BQ7693003 and 7S. [Community reference 1](https://github.com/vladislav1983/V11_Dyson_BMS/)

## Dyson V11 screw-in

970145-02 example

Confirm the screw-in mount and machine serial through Dyson parts lookup. Avoid ordering by V11 name alone. Record which attachment is fitted, display alert and charge response. Compare direct charging with the dock using the specified charger. Confirm the variant before ordering.

[Manufacturer reference 1](https://www.dyson.com/vacuum-cleaners/replacement-battery/v11) · [Manufacturer reference 2](https://www.dyson.com/support/journey/replacement-parts/970145-02.320642-01)

**Reset evidence** — Community replacement firmware only. Original firmware PF clear unknown. Only investigate boards matching ATSAMD20E15, BQ7693003 and 7S. [Community reference 1](https://github.com/vladislav1983/V11_Dyson_BMS/)

## Dyson V12 Detect Slim

965470-01 example

Confirm the Slim battery assembly, latch and serial number. Record LCD warnings. Check the filter and air path if indicated. Compare run time in the same power mode with the same cleaner head.

[Manufacturer reference 1](https://www.dyson.com/support/journey/tools/965470-01) · [Manufacturer reference 2](https://www.dyson.com/content/dam/dyson/maintenance/user-guides/en_US/vacuumcleaners/cordlessstickvacuums/v12/447625-01.pdf#page=6)

**Reset evidence** — Community replacement firmware only. Original firmware PF clear unknown. Only investigate boards matching ATSAMD20E15, BQ7693003 and 7S. [Community reference 1](https://github.com/vladislav1983/V11_Dyson_BMS/)

## Dyson V15 Detect

970938-01 click-in example

Match the serial and click-in assembly before selecting a part. Record the LCD warning, mode and cleaner head. Check for an obstruction before treating a shutdown as voltage sag. Compare runtime at the same load.

[Manufacturer reference 1](https://www.dyson.com/support/journey/replacement-parts/970938-01.298746-01) · [Manufacturer reference 2](https://www.dyson.com/support/vacuum-cleaners/cordless/v15-detect) · [Manufacturer reference 3](https://www.dyson.com/content/dam/dyson/maintenance/user-guides/en_anz/vacuums/ANZ_248p_dyson-v15-detect_user-manual.pdf#page=6)

**Reset evidence** — Community replacement firmware only. Original firmware PF clear unknown. Only investigate boards matching ATSAMD20E15, BQ7693003 and 7S. [Community reference 1](https://github.com/vladislav1983/V11_Dyson_BMS/)

## Hilti Nuron

B 22-85 • 2251352

Match the Nuron connector, latch and charger generation. Short press for charge and faults. Rapid red flashing means locked. Contact Hilti Service. For the Nuron health check, hold the release button for more than three seconds and wait for the LED sequence to finish. Steady green means continued use is possible. Rapid yellow flashing means incomplete. Retry or contact Hilti. Steady red means below 50% remaining capacity if the tool still works, or end of life if it can no longer run. Consult Hilti for replacement. This check does not clear a lock.

[Manufacturer reference 1](https://www.hilti.com/c/CLS_POWER_TOOLS_7125/CLS_BATT_CHARGERS_POWER_STATIONS_7125/r13250303?activeTab=preconfigured-kits-tabs&itemCode=2251352&salespackquantity=1+pc) · [Manufacturer reference 2](https://www.hilti.com/media-canonical/PUB_5732920_000_APC_RAW#page=10) · [Manufacturer reference 3](https://help.ontrack3.hilti.com/hc/en-us/articles/34399903098641-How-to-check-the-battery-State-of-Health-SoH-of-a-Nuron-battery) · [Manufacturer reference 4](https://www.hilti.com/medias/sys_master/documents/h88/hd6/10140728983582/Operating-Instruction-C-4-22-01-01-Operating-Instruction-PUB-5753686-000.pdf#page=20)

**Reset evidence** — Hilti documents a health check and locked state. No field reset established. 

## Metabo LiHD

18V 4.0 Ah compact • US625367001 kit

Identify the LiHD pack and ASC 55 charger separately. Check the cooling path and contact area. Compare charger response to a compatible pack. Record the kit identifier and individual pack label separately.

[Manufacturer reference 1](https://www.metabo.com/us/enus/accessories/accessories-cordless-tools/battery-starter-kits/battery-starter-kits/18v-4-0ah-lihd-compact-battery-pack-asc-55-us625367001.html) · [Manufacturer reference 2](https://www.metabo.com/com/en/accessories/battery-pack-systems/18-volt-class/cordless-lawn-trimmer/charger-asc-55-12-36-v-air-cooled-eu/627044000?source=601720850)

**Reset evidence** — Unknown • no pack-specific PF clear established in the reviewed sources. 

## Einhell Power X-Change

18V 4.0Ah PXC • 4512042 kit

Confirm PXC slide housing and charger article number. Distinguish the three-stage pack gauge from the six-stage charger display. Record both indications and check the charger legend before assigning a fault.

[Manufacturer reference 1](https://www.einhell.co.uk/p/4512042-18v-4-0ah-pxc-starter-kit-c1/) · [Manufacturer reference 2](https://assets.einhell.com/manuals-pdf/900_513851/Manual-3411242-ge-ct-18-28-li-solo.pdf#page=25)

**Reset evidence** — Unknown • no pack-specific PF clear established in the reviewed sources. 
