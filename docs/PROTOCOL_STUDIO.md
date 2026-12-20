# Custom Controller & Protocol Studio

Open **BMS Analyzer → Files → Protocol Studio**. It has its own editor and cannot change the selected pack, stored keys or Python script. Existing manual key inputs, guarded Python actions and service workflows stay on their original pages. An unsupported pack remains unsupported for live writes.

## Test without hardware

Select **Load demo**. The two simulated payloads decode to 8.000 V and −1.00 A before, 8.200 V and +0.50 A after. The comparison uses the last frame on each side. The report includes every decoded frame, its hex bytes, the source label and the profile. These synthetic readings describe no real pack.

## Create a reusable profile

1. Enter the exact controller, board revision, adapter, bus rate and fixed frame length. Put the manufacturer procedure and revision in the source field. Keep passwords and keys out of this plain-text file.
2. For SMBus and I2C use a 7-bit address in hex. For classic CAN enter an 11-bit hexadecimal ID. Omit the 0x prefix. Leave this field blank for serial.
3. Enter one decoder rule per line. The five columns give a unique name, zero-based byte offset, integer type, decimal multiplier and unit. Types u8 and i8 take a byte. Use u16, i16, u32 or i32 with le or be for byte order. A hash starts a comment. This language reads data only.
4. Select **Check rules**, then **Save profile**. Open the JSON later with **Open profile**. Saving the profile excludes captures. Save a report to retain them.

```text
Voltage 0 u16le 0.001 V
Current 2 i16le 0.01 A
```

## Capture or import

| Interface | Input |
|---|---|
| USB-UART, RS-485, RS-232 | Select a matching isolated receive-only monitor. Confirm logic levels and 8N1 baud from the exact product documentation. Do not substitute one electrical interface for another. Drivers can toggle control lines. |
| Linux SocketCAN | Configure isolation, listen-only mode and bus rate independently. Select the interface such as can0. Only classic standard frames with the specified ID and length are decoded. |
| SMBus, I2C, other CAN loggers | Import hexadecimal text exported by an external analyzer. The address and rate document the capture. Filter to one device, direction and message layout before exporting. |

Choose **Capture & replay**. Paste or import one complete hex payload per line. Example frames are `40 1F 9C FF` and `08 20 32 00`. For live RX disconnect the main adapter session first, then choose **Receive before** or **Receive after**. Reception stops after five seconds, 512 frames or **Finish**. Silent devices may require an external authorized request source. Studio sends no polling requests. Serial framing begins at the first received byte. Confirm synchronization and check integrity externally. The decoder cannot validate a custom checksum.

Use **Replay & compare** and **Save current report**. Check the source and any profile-change notices. Comparing readings cannot establish repair success or safe operation. For an existing procedure select the exact entry under **Existing procedure → View steps & sources**. This opens documentation only.

## Internal laptop battery

Open **Laptop battery → Refresh** to collect a single snapshot. The reader then becomes idle. Save readings includes system model, battery information, serial if exposed and the OS path. Review JSON before sharing.

**Firmware check** shows the reported external power state. Connect the specified charger and recheck if needed. Unknown means the app could not verify power. Linux checks Mains supplies and may miss a USB-C charger. Windows uses the system power state. A positive indication cannot establish adequate wattage or grant programming access. Match the laptop product code, battery part and revision, OS and vendor instructions before selecting any OEM package.

| Brand | Official references |
|---|---|
| Lenovo | [Model lookup](https://pcsupport.lenovo.com/us/en/) and [DS550872 for selected ThinkPads](https://support.lenovo.com/us/en/downloads/ds550872-lenovo-battery-firmware-update-utility-for-windows-10-32-bit-64-bit-thinkpad). Check the applicability list. |
| HP | [Notebook downloads](https://support.hp.com/us-en/drivers/laptops) and [battery testing](https://support.hp.com/gb-en/document/ish_2268927-1713329-16) |
| Dell | [Model downloads](https://www.dell.com/support/home/en-us?app=drivers) |
| ASUS | [Download Center](https://www.asus.com/support/download-center/) and [battery diagnosis](https://www.asus.com/support/faq/1012793/) |
| Acer | [Drivers and manuals](https://www.acer.com/us-en/support/drivers-and-manuals) |

**Close battery reader** closes that window. It leaves OS and embedded-controller management active. The internal SMBus can be managed by the laptop. A driver path or charger connection cannot establish exclusive access. This app does not stop system drivers, probe internal bus addresses, download firmware, read out a firmware image or flash the installed battery. A BIOS update, calibration, battery diagnostic and battery firmware update are distinct operations.

[ACPI power sources](https://uefi.org/specs/ACPI/6.6/10_Power_Source_and_Power_Meter_Devices.html) · [Windows power status](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-getsystempowerstatus) · [Linux power supply](https://docs.kernel.org/power/power_supply_class.html)
