# Chip and adapter guide

Desktop capabilities • confirm the pack, board revision, voltage and connector documentation first. Stop on damage, swelling or overheating. This guide sends no commands. A cleared flag cannot establish pack safety.

Open **Reference → Chips → Chip guide** on desktop or **Firmware Studio → Battery BMS → Reference** on the website. Search by part, adapter or protocol. Service entries describe desktop workflows. Web controls have their own limits. Vendor listings establish no driver support.

Use **USB-UART (TTL)** only with a matching UART. For SMBus see **CP2112** or **Uno / ESP32-C3**. Makita LXT and XGT require different interfaces.

Generated with python -I tools/export_web.py --guide from the same data used in the application.

## TI gauges

### BQ40Z50 family (R4 diagnostics)

- **Support** — Desktop service • exact firmware required
- **Adapter** — CP2112 for word reads and experimental SBS identity strings, or Uno / ESP32-C3 with SMBus bridge v4 for words and blocks.
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Confirm revision independently. R4 diagnostics decode safety, permanent failure and operation status. Do not assume R4 bit definitions on other revisions.
- **Reset & recovery** — Desktop cell replacement workflow with authorization and independent post-service verification. Confirm the exact firmware, repair the underlying fault and preserve the original status. No automatic reset from this guide.
- **Where to start** — Controller → TI gauges → BQ40Z50 family (R4 diagnostics) → Reset → Read R4 faults for confirmed R4 only. Use Reset or Cell replacement for supported service.
- **Sources** — [Reference 1](https://www.ti.com/lit/ug/sluubc1/sluubc1.pdf) · [Reference 2](https://www.ti.com/lit/ug/sluuch2/sluuch2.pdf) · [Reference 3](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 4](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 5](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

### BQ40Z80

- **Support** — Desktop service • exact firmware required
- **Adapter** — CP2112 for word reads and experimental SBS identity strings, or Uno / ESP32-C3 with SMBus bridge v4 for words and blocks.
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Read fixed manufacturer status blocks. Compare safety, permanent failure and security state before and after authorized service.
- **Reset & recovery** — Desktop cell replacement workflow with authorization and independent post-service verification. Confirm the exact firmware, repair the underlying fault and preserve the original status. No automatic reset from this guide.
- **Where to start** — Controller → TI gauges → BQ40Z80 → BMS profiles → Read profile. Use Reset or Cell replacement for supported service.
- **Sources** — [Reference 1](https://www.ti.com/lit/ug/sluubt5c/sluubt5c.pdf) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 3](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 4](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

### BQ4050

- **Support** — Desktop service • exact firmware required
- **Adapter** — CP2112 for word reads and experimental SBS identity strings, or Uno / ESP32-C3 with SMBus bridge v4 for words and blocks.
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Read fixed manufacturer status blocks. Compare safety, permanent failure and security state before and after authorized service.
- **Reset & recovery** — Desktop cell replacement workflow with authorization and independent post-service verification. Confirm the exact firmware, repair the underlying fault and preserve the original status. No automatic reset from this guide.
- **Where to start** — Controller → TI gauges → BQ4050 → BMS profiles → Read profile. Use Reset or Cell replacement for supported service.
- **Sources** — [Reference 1](https://www.ti.com/lit/ug/sluuaq3a/sluuaq3a.pdf) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 3](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 4](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

### BQ78350-R1

- **Support** — Desktop service • exact firmware required
- **Adapter** — CP2112 for word reads and experimental SBS identity strings, or Uno / ESP32-C3 with SMBus bridge v4 for words and blocks.
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Read fixed manufacturer status blocks. Compare safety, permanent failure and security state before and after authorized service.
- **Reset & recovery** — Desktop cell replacement workflow with authorization and independent post-service verification. Confirm the exact firmware, repair the underlying fault and preserve the original status. No automatic reset from this guide.
- **Where to start** — Controller → TI gauges → BQ78350-R1 → BMS profiles → Read profile. Use Reset or Cell replacement for supported service.
- **Sources** — [Reference 1](https://www.ti.com/lit/ug/sluubd3e/sluubd3e.pdf) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 3](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 4](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

### BQ20Z45

- **Support** — Legacy diagnostics
- **Adapter** — CP2112 for word reads and experimental SBS identity strings, or Uno / ESP32-C3 with SMBus bridge v4 for words and blocks.
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Read three 16-bit status words. Decode primary PF with the exact profile. Safety status is raw. Verify firmware before interpreting flags. SLUU313A • legacy PFKey documented.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → TI gauges → BQ20Z45 → BMS profiles → Read profile.
- **Sources** — [Reference 1](https://www.ti.com/lit/er/sluu313a/sluu313a.pdf) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 3](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 4](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

### BQ20Z65-R1

- **Support** — Legacy diagnostics
- **Adapter** — CP2112 for word reads and experimental SBS identity strings, or Uno / ESP32-C3 with SMBus bridge v4 for words and blocks.
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Read three 16-bit status words. Decode primary PF with the exact profile. Safety status is raw. Verify firmware before interpreting flags. SLUU386 • legacy PFKey documented.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → TI gauges → BQ20Z65-R1 → BMS profiles → Read profile.
- **Sources** — [Reference 1](https://www.ti.com/lit/ug/sluu386/sluu386.pdf) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 3](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 4](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

### BQ20Z75

- **Support** — Legacy diagnostics
- **Adapter** — CP2112 for word reads and experimental SBS identity strings, or Uno / ESP32-C3 with SMBus bridge v4 for words and blocks.
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Read three 16-bit status words. Decode primary PF with the exact profile. Safety status is raw. Verify firmware before interpreting flags. SLUU265A • legacy PFKey documented.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → TI gauges → BQ20Z75 → BMS profiles → Read profile.
- **Sources** — [Reference 1](https://www.ti.com/lit/ug/sluu310/sluu310.pdf) · [Reference 2](https://www.ti.com/lit/er/sluu265a/sluu265a.pdf) · [Reference 3](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 4](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 5](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

### BQ20Z90-V110

- **Support** — Legacy diagnostics
- **Adapter** — CP2112 for word reads and experimental SBS identity strings, or Uno / ESP32-C3 with SMBus bridge v4 for words and blocks.
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Read three 16-bit status words. Decode primary PF with the exact profile. Safety status is raw. Verify firmware before interpreting flags.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → TI gauges → BQ20Z90-V110 → BMS profiles → Read profile.
- **Sources** — [Reference 1](https://www.ti.com/lit/er/sluu264a/sluu264a.pdf) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 3](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 4](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

### BQ28Z610

- **Support** — I²C service • exact variant only
- **Adapter** — CP2112 or Uno with SMBus bridge v4
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — I²C at 0x55, AltManufacturerAccess. Confirm SDA, SCL, reference and logic levels from the OEM schematic. Separate from SBS at 0x0B.
- **What to check** — Match device and firmware independently. Use the offline hex decoder for BQ28Z610 only. This service requires the pack credentials.
- **Reset & recovery** — Desktop cell replacement workflow with authorization and independent post-service verification. Confirm the exact firmware, repair the underlying fault and preserve the original status. No automatic reset from this guide.
- **Where to start** — Controller → TI gauges → BQ28Z610 → Reset or Cell replacement for service.
- **Sources** — [Reference 1](https://www.ti.com/lit/ug/sluua65e/sluua65e.pdf) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 3](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 4](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

### BQ78Z100

- **Support** — I²C service • exact variant only
- **Adapter** — CP2112 or Uno with SMBus bridge v4
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — I²C at 0x55, AltManufacturerAccess. Confirm SDA, SCL, reference and logic levels from the OEM schematic. Separate from SBS at 0x0B.
- **What to check** — Match device and firmware independently. Use the offline hex decoder for BQ28Z610 only. This service requires the pack credentials.
- **Reset & recovery** — Desktop cell replacement workflow with authorization and independent post-service verification. Confirm the exact firmware, repair the underlying fault and preserve the original status. No automatic reset from this guide.
- **Where to start** — Controller → TI gauges → BQ78Z100 → Reset or Cell replacement for service.
- **Sources** — [Reference 1](https://www.ti.com/lit/ug/sluub63a/sluub63a.pdf) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 3](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 4](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

### BQ30Z554-R1

- **Support** — Desktop service • exact firmware required
- **Adapter** — Uno or ESP32-C3 with SMBus bridge v4. CP2112 does not implement direct variable block reads here.
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Check direct four-byte status blocks if accessible. The service path requires a technician-supplied authentication key.
- **Reset & recovery** — Desktop cell replacement workflow with authorization and independent post-service verification. Confirm the exact firmware, repair the underlying fault and preserve the original status. No automatic reset from this guide.
- **Where to start** — Controller → TI gauges → BQ30Z554-R1 → BMS profiles → Read profile. Use Reset or Cell replacement for supported service.
- **Sources** — [Reference 1](https://www.ti.com/lit/ug/sluua79/sluua79.pdf) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 3](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 4](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

### BQ40Z60

- **Support** — Desktop service • exact firmware required
- **Adapter** — CP2112 for word reads and experimental SBS identity strings, or Uno / ESP32-C3 with SMBus bridge v4 for words and blocks.
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Verify the exact firmware independently. Use the wizard pre-checks and compare the resulting fault and protection states.
- **Reset & recovery** — Desktop cell replacement workflow with authorization and independent post-service verification. Confirm the exact firmware, repair the underlying fault and preserve the original status. No automatic reset from this guide.
- **Where to start** — Controller → TI gauges → BQ40Z60 → BMS profiles → Read profile. Use Reset or Cell replacement for supported service.
- **Sources** — [Reference 1](https://www.ti.com/lit/ug/sluua04d/sluua04d.pdf) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 3](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 4](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

### BQ3060

- **Support** — Basic SBS • only on confirmed compatible packs
- **Adapter** — CP2112 for word reads and experimental SBS identity strings, or Uno / ESP32-C3 with SMBus bridge v4 for words and blocks.
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Read BatteryStatus, voltage, temperature and cycle count where exposed. Use Uno v4 for variable-length DeviceName. SLUU319B §A.1.2.10 documents PFKey, distinct from a restart.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → TI gauges → BQ3060 → BMS profiles → Read profile.
- **Sources** — [Reference 1](https://www.ti.com/lit/ug/sluu319b/sluu319b.pdf) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 3](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 4](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

### BQ20Z70

- **Support** — Basic SBS • only on confirmed compatible packs
- **Adapter** — CP2112 for word reads and experimental SBS identity strings, or Uno / ESP32-C3 with SMBus bridge v4 for words and blocks.
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Read BatteryStatus, voltage, temperature and cycle count where exposed. Use Uno v4 for variable-length DeviceName. SLUU265A • legacy PFKey documented.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → TI gauges → BQ20Z70 → BMS profiles → Read profile.
- **Sources** — [Reference 1](https://www.ti.com/lit/er/sluu265a/sluu265a.pdf) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 3](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 4](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

### BQ20Z80-V110

- **Support** — Basic SBS • only on confirmed compatible packs
- **Adapter** — CP2112 for word reads and experimental SBS identity strings, or Uno / ESP32-C3 with SMBus bridge v4 for words and blocks.
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Read BatteryStatus, voltage, temperature and cycle count where exposed. Use Uno v4 for variable-length DeviceName. SLUU276 • legacy PFKey documented.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → TI gauges → BQ20Z80-V110 → BMS profiles → Read profile.
- **Sources** — [Reference 1](https://www.ti.com/lit/er/sluu276/sluu276.pdf) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 3](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 4](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

### BQ20Z95

- **Support** — Basic SBS • only on confirmed compatible packs
- **Adapter** — CP2112 for word reads and experimental SBS identity strings, or Uno / ESP32-C3 with SMBus bridge v4 for words and blocks.
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Read BatteryStatus, voltage, temperature and cycle count where exposed. Use Uno v4 for variable-length DeviceName. SLUU264A • legacy PFKey documented.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → TI gauges → BQ20Z95 → BMS profiles → Read profile.
- **Sources** — [Reference 1](https://www.ti.com/lit/er/sluu264a/sluu264a.pdf) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 3](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 4](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

### BQ20Z40

- **Support** — Basic SBS • only on confirmed compatible packs
- **Adapter** — CP2112 for word reads and experimental SBS identity strings, or Uno / ESP32-C3 with SMBus bridge v4 for words and blocks.
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Read BatteryStatus, voltage, temperature and cycle count where exposed. Use Uno v4 for variable-length DeviceName. SLUU313A • legacy PFKey documented.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → TI gauges → BQ20Z40 → BMS profiles → Read profile.
- **Sources** — [Reference 1](https://www.ti.com/lit/er/sluu313a/sluu313a.pdf) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 3](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 4](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

### BQ20Z60-R1

- **Support** — Basic SBS • only on confirmed compatible packs
- **Adapter** — CP2112 for word reads and experimental SBS identity strings, or Uno / ESP32-C3 with SMBus bridge v4 for words and blocks.
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Read BatteryStatus, voltage, temperature and cycle count where exposed. Use Uno v4 for variable-length DeviceName. SLUU386 • legacy PFKey documented.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → TI gauges → BQ20Z60-R1 → BMS profiles → Read profile.
- **Sources** — [Reference 1](https://www.ti.com/lit/ug/sluu386/sluu386.pdf) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 3](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 4](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

### BQ41Z50

- **Support** — Basic SBS • only on confirmed compatible packs
- **Adapter** — CP2112 for word reads and experimental SBS identity strings, or Uno / ESP32-C3 with SMBus bridge v4 for words and blocks.
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Read BatteryStatus, voltage, temperature and cycle count where exposed. Use Uno v4 for variable-length DeviceName. SLUUCP8B §17.1.25 • PF data reset documented.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → TI gauges → BQ41Z50 → BMS profiles → Read profile.
- **Sources** — [Reference 1](https://www.ti.com/lit/ug/sluucp8b/sluucp8b.pdf) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 3](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 4](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

### BQ40Z55

- **Support** — Basic SBS • only on confirmed compatible packs
- **Adapter** — CP2112 for word reads and experimental SBS identity strings, or Uno / ESP32-C3 with SMBus bridge v4 for words and blocks.
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Read BatteryStatus, voltage, temperature and cycle count where exposed. Use Uno v4 for variable-length DeviceName. Compatibility unverified.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → TI gauges → BQ40Z55 → BMS profiles → Read profile.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 3](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

### BQ2083

- **Support** — Basic SBS • only on confirmed compatible packs
- **Adapter** — CP2112 for word reads and experimental SBS identity strings, or Uno / ESP32-C3 with SMBus bridge v4 for words and blocks.
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Read BatteryStatus, voltage, temperature and cycle count where exposed. Use Uno v4 for variable-length DeviceName.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → TI gauges → BQ2083 → BMS profiles → Read profile.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 3](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

### BQ2084

- **Support** — Basic SBS • only on confirmed compatible packs
- **Adapter** — CP2112 for word reads and experimental SBS identity strings, or Uno / ESP32-C3 with SMBus bridge v4 for words and blocks.
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Read BatteryStatus, voltage, temperature and cycle count where exposed. Use Uno v4 for variable-length DeviceName.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → TI gauges → BQ2084 → BMS profiles → Read profile.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 3](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

### BQ2085

- **Support** — Basic SBS • only on confirmed compatible packs
- **Adapter** — CP2112 for word reads and experimental SBS identity strings, or Uno / ESP32-C3 with SMBus bridge v4 for words and blocks.
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Read BatteryStatus, voltage, temperature and cycle count where exposed. Use Uno v4 for variable-length DeviceName.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → TI gauges → BQ2085 → BMS profiles → Read profile.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 3](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

### BQ80201

- **Support** — Basic SBS • only on confirmed compatible packs
- **Adapter** — CP2112 for word reads and experimental SBS identity strings, or Uno / ESP32-C3 with SMBus bridge v4 for words and blocks.
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Read BatteryStatus, voltage, temperature and cycle count where exposed. Use Uno v4 for variable-length DeviceName.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → TI gauges → BQ80201 → BMS profiles → Read profile.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 3](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

### BQ208X

- **Support** — Basic SBS • only on confirmed compatible packs
- **Adapter** — CP2112 for word reads and experimental SBS identity strings, or Uno / ESP32-C3 with SMBus bridge v4 for words and blocks.
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Read BatteryStatus, voltage, temperature and cycle count where exposed. Use Uno v4 for variable-length DeviceName.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → TI gauges → BQ208X → BMS profiles → Read profile.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 3](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

### BQ20869

- **Support** — Basic SBS • only on confirmed compatible packs
- **Adapter** — CP2112 for word reads and experimental SBS identity strings, or Uno / ESP32-C3 with SMBus bridge v4 for words and blocks.
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Read BatteryStatus, voltage, temperature and cycle count where exposed. Use Uno v4 for variable-length DeviceName.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → TI gauges → BQ20869 → BMS profiles → Read profile.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 3](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

### BQ30Z55

- **Support** — Basic SBS • only on confirmed compatible packs
- **Adapter** — CP2112 for word reads and experimental SBS identity strings, or Uno / ESP32-C3 with SMBus bridge v4 for words and blocks.
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Read BatteryStatus, voltage, temperature and cycle count where exposed. Use Uno v4 for variable-length DeviceName.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → TI gauges → BQ30Z55 → BMS profiles → Read profile.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 3](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

### BQ78350

- **Support** — Basic SBS • only on confirmed compatible packs
- **Adapter** — CP2112 for word reads and experimental SBS identity strings, or Uno / ESP32-C3 with SMBus bridge v4 for words and blocks.
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Read BatteryStatus, voltage, temperature and cycle count where exposed. Use Uno v4 for variable-length DeviceName.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → TI gauges → BQ78350 → BMS profiles → Read profile.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 3](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

### BQ20Z65

- **Support** — Basic SBS • only on confirmed compatible packs
- **Adapter** — CP2112 for word reads and experimental SBS identity strings, or Uno / ESP32-C3 with SMBus bridge v4 for words and blocks.
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Read BatteryStatus, voltage, temperature and cycle count where exposed. Use Uno v4 for variable-length DeviceName.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → TI gauges → BQ20Z65 → BMS profiles → Read profile.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 3](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

### BQ20Z90

- **Support** — Basic SBS • only on confirmed compatible packs
- **Adapter** — CP2112 for word reads and experimental SBS identity strings, or Uno / ESP32-C3 with SMBus bridge v4 for words and blocks.
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Read BatteryStatus, voltage, temperature and cycle count where exposed. Use Uno v4 for variable-length DeviceName. SLUU264A • legacy PFKey documented.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → TI gauges → BQ20Z90 → BMS profiles → Read profile.
- **Sources** — [Reference 1](https://www.ti.com/lit/er/sluu264a/sluu264a.pdf) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 3](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 4](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

### BQ28Z620-R1

- **Support** — Reference only
- **Adapter** — External TI tools • no direct driver for this revision in this app
- **Firmware & software** — Check the manufacturer tool and device definition for the exact revision.
- **Interface & wiring** — Confirm the configured interface with the board maker. Do not assume an SBS address or reuse another revision.
- **What to check** — Match the controller, firmware, pack ID and OEM permission. Preserve original flags and verify protection independently. SLUUCO9B §14.2.20 documents PF data reset. Conflicting security bit positions
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → TI gauges → BQ28Z620-R1 → Reset → Show evidence.
- **Sources** — [Reference 1](https://www.ti.com/lit/ug/sluuco9b/sluuco9b.pdf) · [Reference 2](https://www.ti.com/tool/BQSTUDIO)

### BQ28Z610-R1

- **Support** — Reference only
- **Adapter** — External TI tools • no direct driver for this revision in this app
- **Firmware & software** — Check the manufacturer tool and device definition for the exact revision.
- **Interface & wiring** — Confirm the configured interface with the board maker. Do not assume an SBS address or reuse another revision.
- **What to check** — Match the controller, firmware, pack ID and OEM permission. Preserve original flags and verify protection independently. SLUUC81 §12.2.20 • PF data reset documented
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → TI gauges → BQ28Z610-R1 → Reset → Show evidence.
- **Sources** — [Reference 1](https://www.ti.com/lit/ug/sluuc81/sluuc81.pdf) · [Reference 2](https://www.ti.com/tool/BQSTUDIO)

### BQ76942

- **Support** — Reference only
- **Adapter** — External TI tools • no direct driver for this revision in this app
- **Firmware & software** — Check the manufacturer tool and device definition for the exact revision.
- **Interface & wiring** — Confirm the configured interface with the board maker. Do not assume an SBS address or reuse another revision.
- **What to check** — Match the controller, firmware, pack ID and OEM permission. Preserve original flags and verify protection independently. SLUUBY1B • monitor/protector
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → TI gauges → BQ76942 → Reset → Show evidence.
- **Sources** — [Reference 1](https://www.ti.com/lit/ug/sluuby1b/sluuby1b.pdf) · [Reference 2](https://www.ti.com/tool/BQSTUDIO)

### BQ76952

- **Support** — Reference only
- **Adapter** — External TI tools • no direct driver for this revision in this app
- **Firmware & software** — Check the manufacturer tool and device definition for the exact revision.
- **Interface & wiring** — Confirm the configured interface with the board maker. Do not assume an SBS address or reuse another revision.
- **What to check** — Match the controller, firmware, pack ID and OEM permission. Preserve original flags and verify protection independently. SLUUBY2B • monitor/protector
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → TI gauges → BQ76952 → Reset → Show evidence.
- **Sources** — [Reference 1](https://www.ti.com/lit/ug/sluuby2b/sluuby2b.pdf) · [Reference 2](https://www.ti.com/tool/BQSTUDIO)

## Laptop / SBS

### Internal laptop battery

- **Support** — Local system telemetry
- **Adapter** — No external hardware
- **Firmware & software** — Windows PowerShell CIM/WMI or Linux power_supply drivers.
- **Interface & wiring** — Leave the battery installed. Availability depends on the operating system and laptop firmware.
- **What to check** — Refresh charge, capacity health, voltage, cycles and the OS interface. Windows shows a device identifier and Linux reports driver information when available. An embedded controller may manage SMBus internally. An OS path alone cannot confirm direct bus access. Save readings as JSON. Firmware check displays external power and model lookup for Lenovo, HP, Dell, ASUS and Acer.
- **Reset & recovery** — No cell-level access, firmware extraction or protection reset via this reader.
- **Where to start** — Laptop battery → Refresh → Firmware check or Save readings.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROTOCOL_STUDIO.md) · [Reference 2](https://learn.microsoft.com/en-us/windows/win32/cimwin32prov/win32-battery) · [Reference 3](https://docs.kernel.org/power/power_supply_class.html) · [Reference 4](https://uefi.org/specs/ACPI/6.6/10_Power_Source_and_Power_Meter_Devices.html)

### M37512

- **Support** — Basic SBS • only on confirmed compatible packs
- **Adapter** — CP2112 for word reads and experimental SBS identity strings, or Uno / ESP32-C3 with SMBus bridge v4 for words and blocks.
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Read BatteryStatus, voltage, temperature and cycle count where exposed. Use Uno v4 for variable-length DeviceName.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → Laptop / SBS → M37512 → BMS profiles → Read profile.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 3](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

### MAX1781

- **Support** — Basic SBS • only on confirmed compatible packs
- **Adapter** — CP2112 for word reads and experimental SBS identity strings, or Uno / ESP32-C3 with SMBus bridge v4 for words and blocks.
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Read BatteryStatus, voltage, temperature and cycle count where exposed. Use Uno v4 for variable-length DeviceName.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → Laptop / SBS → MAX1781 → BMS profiles → Read profile.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 3](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

### R2J240

- **Support** — Basic SBS • only on confirmed compatible packs
- **Adapter** — CP2112 for word reads and experimental SBS identity strings, or Uno / ESP32-C3 with SMBus bridge v4 for words and blocks.
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Read BatteryStatus, voltage, temperature and cycle count where exposed. Use Uno v4 for variable-length DeviceName.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → Laptop / SBS → R2J240 → BMS profiles → Read profile.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 3](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

### SN8030

- **Support** — Basic SBS • only on confirmed compatible packs
- **Adapter** — CP2112 for word reads and experimental SBS identity strings, or Uno / ESP32-C3 with SMBus bridge v4 for words and blocks.
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Read BatteryStatus, voltage, temperature and cycle count where exposed. Use Uno v4 for variable-length DeviceName.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → Laptop / SBS → SN8030 → BMS profiles → Read profile.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 3](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

### BQ8030

- **Support** — Basic SBS • only on confirmed compatible packs
- **Adapter** — CP2112 for word reads and experimental SBS identity strings, or Uno / ESP32-C3 with SMBus bridge v4 for words and blocks.
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Read BatteryStatus, voltage, temperature and cycle count where exposed. Use Uno v4 for variable-length DeviceName.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → Laptop / SBS → BQ8030 → BMS profiles → Read profile.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 3](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

### BQ8055

- **Support** — Basic SBS • only on confirmed compatible packs
- **Adapter** — CP2112 for word reads and experimental SBS identity strings, or Uno / ESP32-C3 with SMBus bridge v4 for words and blocks.
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Read BatteryStatus, voltage, temperature and cycle count where exposed. Use Uno v4 for variable-length DeviceName.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → Laptop / SBS → BQ8055 → BMS profiles → Read profile.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 3](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

### BQ9000

- **Support** — Basic SBS • only on confirmed compatible packs
- **Adapter** — CP2112 for word reads and experimental SBS identity strings, or Uno / ESP32-C3 with SMBus bridge v4 for words and blocks.
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Read BatteryStatus, voltage, temperature and cycle count where exposed. Use Uno v4 for variable-length DeviceName.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → Laptop / SBS → BQ9000 → BMS profiles → Read profile.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 3](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

### RAJ240090

- **Support** — Basic SBS • only on confirmed compatible packs
- **Adapter** — CP2112 for word reads and experimental SBS identity strings, or Uno / ESP32-C3 with SMBus bridge v4 for words and blocks.
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Read BatteryStatus, voltage, temperature and cycle count where exposed. Use Uno v4 for variable-length DeviceName.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → Laptop / SBS → RAJ240090 → BMS profiles → Read profile.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 3](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

### RAJ240100

- **Support** — Basic SBS • only on confirmed compatible packs
- **Adapter** — CP2112 for word reads and experimental SBS identity strings, or Uno / ESP32-C3 with SMBus bridge v4 for words and blocks.
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Read BatteryStatus, voltage, temperature and cycle count where exposed. Use Uno v4 for variable-length DeviceName.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → Laptop / SBS → RAJ240100 → BMS profiles → Read profile.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 3](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

### RAJ240 series

- **Support** — Basic SBS • only on confirmed compatible packs
- **Adapter** — CP2112 for word reads and experimental SBS identity strings, or Uno / ESP32-C3 with SMBus bridge v4 for words and blocks.
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Read BatteryStatus, voltage, temperature and cycle count where exposed. Use Uno v4 for variable-length DeviceName.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → Laptop / SBS → RAJ240 series → BMS profiles → Read profile.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 3](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

### PIC-based BMS

- **Support** — Basic SBS • only on confirmed compatible packs
- **Adapter** — CP2112 for word reads and experimental SBS identity strings, or Uno / ESP32-C3 with SMBus bridge v4 for words and blocks.
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Read BatteryStatus, voltage, temperature and cycle count where exposed. Use Uno v4 for variable-length DeviceName.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → Laptop / SBS → PIC-based BMS → BMS profiles → Read profile.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 3](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

### SANYO pack (SBS)

- **Support** — Basic SBS • only on confirmed compatible packs
- **Adapter** — CP2112 for word reads and experimental SBS identity strings, or Uno / ESP32-C3 with SMBus bridge v4 for words and blocks.
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Read BatteryStatus, voltage, temperature and cycle count where exposed. Use Uno v4 for variable-length DeviceName.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → Laptop / SBS → SANYO pack (SBS) → BMS profiles → Read profile.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 3](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

### Other SBS

- **Support** — Basic SBS • only on confirmed compatible packs
- **Adapter** — CP2112 for word reads and experimental SBS identity strings, or Uno / ESP32-C3 with SMBus bridge v4 for words and blocks.
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Read BatteryStatus, voltage, temperature and cycle count where exposed. Use Uno v4 for variable-length DeviceName.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → Laptop / SBS → Other SBS → BMS profiles → Read profile.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 3](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

## Power tools

### Makita LXT • OBI

- **Support** — OBI reader and conditional service
- **Adapter** — Uno with ArduinoOBI firmware and LXT fixture • use OBI serial port, disconnect top adapter
- **Firmware & software** — Use the bundled Uno ArduinoOBI image. It replaces the SMBus bridge. Select the correct target in Adapter firmware.
- **Interface & wiring** — LXT fixture and OBI single-wire protocol via a 9600 baud serial port. Check fixture revision and electrical levels. Excludes XGT.
- **What to check** — Check model, reported errors, cell readings and estimated charge count. Compare against the physical label.
- **Reset & recovery** — Existing LXT error-clear workflow requires the supported pack and technician confirmation. F0513 remains read-only.
- **Where to start** — Controller → Power tools → Makita LXT • OBI → BMS profiles → Ports → Read LXT. Disconnect the top SBS adapter first.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/mnh-jansson/open-battery-information) · [Reference 3](https://github.com/OpenBatteryInformation/openbatteryinformation.github.io/tree/v1.1.0/firmware)

### Milwaukee M18

- **Support** — Manual checks • external evidence only
- **Adapter** — External m18-protocol • 3.3 V USB-UART and project fixture • diagnostics reference, no native driver
- **Firmware & software** — No pack communication firmware in this release. Confirm the model and PCB revision before using any external tool.
- **Interface & wiring** — Match the M18 slide bay on the 48-59-1812. No verified signal terminal map in the app.
- **What to check** — 48-11-1850 • XC5.0. Record charger model, LED color and cadence. On the cited multi-bay charger, slow red can indicate a queued pack. Fast red indicates temperature delay. Check its exact legend.
- **Reset & recovery** — Community diagnostic protocol and reports of unsuccessful resets. No verified PF clear. No hardware reset in this app.
- **Where to start** — Controller → Power tools → Milwaukee M18 → Reset → Workshop & log → Log test.
- **Sources** — [Reference 1](https://www.milwaukeetool.com/48-11-1850) · [Reference 2](https://www.milwaukeetool.com/products/details/m18-m12-multi-voltage-charger/48-59-1812) · [Reference 3](https://documents.milwaukeetool.com/58-14-0187d2.pdf#page=3) · [Reference 4](https://github.com/mnh-jansson/m18-protocol/issues/28) · [Reference 5](https://github.com/mnh-jansson/m18-protocol)

### Milwaukee M12

- **Support** — Manual checks
- **Adapter** — Manual checks with the matching charger • no supported CP2112 or Uno driver
- **Firmware & software** — No pack communication firmware in this release. Confirm the model and PCB revision before using any external tool.
- **Interface & wiring** — Match the M12 stem bay on the 48-59-1812. No verified signal terminal map in the app.
- **What to check** — 48-11-2420 • CP2.0. Record the M12 bay separately. If a second pack is charging, check the queue before diagnosing a charge failure. Record persistent fault indications for service.
- **Reset & recovery** — Unknown • no pack-specific PF clear established in the reviewed sources. No hardware reset in this app.
- **Where to start** — Controller → Power tools → Milwaukee M12 → Reset → Workshop & log → Log test.
- **Sources** — [Reference 1](https://www.milwaukeetool.com/products/details/m12-redlithium-cp2-0-battery/48-11-2420) · [Reference 2](https://www.milwaukeetool.com/products/details/m18-m12-multi-voltage-charger/48-59-1812) · [Reference 3](https://documents.milwaukeetool.com/58-14-0187d2.pdf#page=3)

### DeWalt 18V XR

- **Support** — Manual checks
- **Adapter** — Manual checks with the matching charger • no supported CP2112 or Uno driver
- **Firmware & software** — No pack communication firmware in this release. Confirm the model and PCB revision before using any external tool.
- **Interface & wiring** — Match the XR slide interface and the regional charger compatibility table. No verified signal terminal map in the app.
- **What to check** — DCB184-XJ • 5 Ah. Check the pack gauge, seat and charger separately. Log any temperature hold and repeat only once the charger permits normal operation.
- **Reset & recovery** — Unknown • no pack-specific PF clear established in the reviewed sources. No hardware reset in this app.
- **Where to start** — Controller → Power tools → DeWalt 18V XR → Reset → Workshop & log → Log test.
- **Sources** — [Reference 1](https://www.dewalt.co.uk/en-gb/product/dcb184-xj/18v-xr-5ah-battery) · [Reference 2](https://assets.dewalt.com/GLOBALBOM/QU/DCS312B/1/Instruction_Manual/EN/N765355_DCS312.pdf#page=9)

### DeWalt 20V MAX

- **Support** — Manual checks
- **Adapter** — Manual checks with the matching charger • no supported CP2112 or Uno driver
- **Firmware & software** — No pack communication firmware in this release. Confirm the model and PCB revision before using any external tool.
- **Interface & wiring** — Confirm DCB205 and charger model against the US instructions. No verified signal terminal map in the app.
- **What to check** — DCB205 • 5 Ah. Distinguish the fuel gauge from the charger status. Record the hot or cold delay separately from a failure to recognize the pack.
- **Reset & recovery** — Unknown • no pack-specific PF clear established in the reviewed sources. No hardware reset in this app.
- **Where to start** — Controller → Power tools → DeWalt 20V MAX → Reset → Workshop & log → Log test.
- **Sources** — [Reference 1](https://www.dewalt.com/en-us/product/dcb205/20v-max-5ah-battery) · [Reference 2](https://assets.dewalt.com/GLOBALBOM/QU/DCS312B/1/Instruction_Manual/EN/N765355_DCS312.pdf#page=9)

### DeWalt FLEXVOLT

- **Support** — Manual checks
- **Adapter** — Manual checks with the matching charger • no supported CP2112 or Uno driver
- **Firmware & software** — No pack communication firmware in this release. Confirm the model and PCB revision before using any external tool.
- **Interface & wiring** — Use the exact FLEXVOLT housing, transport cap instructions and approved charger. Leave switching contacts untouched. No verified signal terminal map in the app.
- **What to check** — DCB606 • 20V/60V MAX. Record the tool voltage platform when comparing runtime. Check whether the symptom follows the pack across approved tools. Stop if contact damage is visible.
- **Reset & recovery** — Unknown • no pack-specific PF clear established in the reviewed sources. No hardware reset in this app.
- **Where to start** — Controller → Power tools → DeWalt FLEXVOLT → Reset → Workshop & log → Log test.
- **Sources** — [Reference 1](https://www.dewalt.com/en-us/product/dcb606/flexvolt-20v60v-max-6ah-battery) · [Reference 2](https://assets.dewalt.com/GLOBALBOM/QU/DCS312B/1/Instruction_Manual/EN/N765355_DCS312.pdf#page=9)

### Bosch Professional

- **Support** — Manual checks
- **Adapter** — Manual checks with the matching charger • no supported CP2112 or Uno driver
- **Firmware & software** — No pack communication firmware in this release. Confirm the model and PCB revision before using any external tool.
- **Interface & wiring** — Match the Professional 18V rails and exact GAL charger label. No verified signal terminal map in the app.
- **What to check** — GBA 18V 4.0Ah • 1600Z00038. Record the red and green indicators and whether they flash or stay lit. Match the charger manual before classifying temperature delay or charge rejection.
- **Reset & recovery** — Unknown • no pack-specific PF clear established in the reviewed sources. No hardware reset in this app.
- **Where to start** — Controller → Power tools → Bosch Professional → Reset → Workshop & log → Log test.
- **Sources** — [Reference 1](https://www.bosch-professional.com/lb/en/products/gba-18v-4-0ah-1600Z00038) · [Reference 2](https://www.bosch-professional.com/binary/manualsmedia/o565949v21_160992AB3C_202503.pdf#page=8)

### Ryobi ONE+

- **Support** — Manual checks • external evidence only
- **Adapter** — Manual checks with the matching charger • no supported CP2112 or Uno driver
- **Firmware & software** — No pack communication firmware in this release. Confirm the model and PCB revision before using any external tool.
- **Interface & wiring** — Check the ONE+ stem and both retaining tabs. Match the charger model. No verified signal terminal map in the app.
- **What to check** — PBP005 • 18V 4 Ah. Inspect the latch and contact area for damage. Compare the onboard indication with the approved charger response. Record whether a second compatible tool has the same symptom.
- **Reset & recovery** — PBP005 lock reports and a community schematic. Recovery remains unconfirmed. No hardware reset in this app.
- **Where to start** — Controller → Power tools → Ryobi ONE+ → Reset → Workshop & log → Log test.
- **Sources** — [Reference 1](https://www.ryobitools.com/products/33287195121) · [Reference 2](https://github.com/mnh-jansson/open-battery-information/discussions/57) · [Reference 3](https://github.com/bjkayani/ryobi-battery-repair/blob/main/pcb/ryobi-pbp005-battery-pcb.kicad_sch)

### Makita XGT

- **Support** — External project • no native XGT driver
- **Adapter** — ESP32-S3 Super Mini with a dedicated XGT interface. CP2112, the Uno LXT fixture and our ESP32-C3 bridge are incompatible with this project.
- **Firmware & software** — Community Arduino framework project built with PlatformIO. Uses its own Wi-Fi dashboard and WebSocket feed. No XGT image is bundled.
- **Interface & wiring** — Single-wire half-duplex TR. Use a protected interface designed for the exact board. Never connect pack terminals directly to GPIO.
- **What to check** — BL4040 • 40V max 4 Ah. Record pack LEDs and charger pattern separately. Check that the housing seats correctly and cooling openings are clear. LXT service commands do not apply. The external project reports pack and cell voltages, cycles, temperatures, charge and capacity.
- **Reset & recovery** — The independent project reports a lockout reset. This app only provides offline rehearsal. Board compatibility and reset behavior remain unverified.
- **Where to start** — Power tools → Makita XGT → Reset → Workshop & log. Check the external hardware documentation before considering a fixture.
- **Sources** — [Reference 1](https://makitatools.com/products/details/BL4040/) · [Reference 2](https://makitatools.com/products/details/DC40RA/) · [Reference 3](https://github.com/Belik1982/esp32-makita-xgt-bms-reader) · [Reference 4](https://github.com/Belik1982/esp32-makita-xgt-bms-reader/blob/HEAD/docs/HARDWARE.md) · [Reference 5](https://github.com/Belik1982/esp32-makita-xgt-bms-reader/blob/HEAD/docs/PROTOCOL.md) · [Reference 6](https://github.com/no-body-in-particular/m5din-makita-xgt)

### Hilti Nuron

- **Support** — Manual checks
- **Adapter** — Manual • built-in health indicator and matching Hilti charger. No CP2112 or Uno connection.
- **Firmware & software** — No pack communication firmware in this release. Confirm the model and PCB revision before using any external tool.
- **Interface & wiring** — Match the Nuron connector, latch and charger generation. No verified signal terminal map in the app.
- **What to check** — B 22-85 • 2251352. Short press for charge and faults. Rapid red flashing means locked. Contact Hilti Service. For the Nuron health check, hold the release button for more than three seconds and wait for the LED sequence to finish. Steady green means continued use is possible. Rapid yellow flashing means incomplete. Retry or contact Hilti. Steady red means below 50% remaining capacity if the tool still works, or end of life if it can no longer run. Consult Hilti for replacement. This check does not clear a lock.
- **Reset & recovery** — Hilti documents a health check and locked state. No field reset established. No hardware reset in this app.
- **Where to start** — Controller → Power tools → Hilti Nuron → Reset → Workshop & log → Log test.
- **Sources** — [Reference 1](https://www.hilti.com/c/CLS_POWER_TOOLS_7125/CLS_BATT_CHARGERS_POWER_STATIONS_7125/r13250303?activeTab=preconfigured-kits-tabs&itemCode=2251352&salespackquantity=1+pc) · [Reference 2](https://www.hilti.com/media-canonical/PUB_5732920_000_APC_RAW#page=10) · [Reference 3](https://help.ontrack3.hilti.com/hc/en-us/articles/34399903098641-How-to-check-the-battery-State-of-Health-SoH-of-a-Nuron-battery) · [Reference 4](https://www.hilti.com/medias/sys_master/documents/h88/hd6/10140728983582/Operating-Instruction-C-4-22-01-01-Operating-Instruction-PUB-5753686-000.pdf#page=20)

### Metabo LiHD

- **Support** — Manual checks
- **Adapter** — Manual checks with the matching charger • no supported CP2112 or Uno driver
- **Firmware & software** — No pack communication firmware in this release. Confirm the model and PCB revision before using any external tool.
- **Interface & wiring** — Identify the LiHD pack and ASC 55 charger separately. No verified signal terminal map in the app.
- **What to check** — 18V 4.0 Ah compact • US625367001 kit. Check the cooling path and contact area. Compare charger response to a compatible pack. Record the kit identifier and individual pack label separately.
- **Reset & recovery** — Unknown • no pack-specific PF clear established in the reviewed sources. No hardware reset in this app.
- **Where to start** — Controller → Power tools → Metabo LiHD → Reset → Workshop & log → Log test.
- **Sources** — [Reference 1](https://www.metabo.com/us/enus/accessories/accessories-cordless-tools/battery-starter-kits/battery-starter-kits/18v-4-0ah-lihd-compact-battery-pack-asc-55-us625367001.html) · [Reference 2](https://www.metabo.com/com/en/accessories/battery-pack-systems/18-volt-class/cordless-lawn-trimmer/charger-asc-55-12-36-v-air-cooled-eu/627044000?source=601720850)

### Einhell Power X-Change

- **Support** — Manual checks
- **Adapter** — Manual checks with the matching charger • no supported CP2112 or Uno driver
- **Firmware & software** — No pack communication firmware in this release. Confirm the model and PCB revision before using any external tool.
- **Interface & wiring** — Confirm PXC slide housing and charger article number. No verified signal terminal map in the app.
- **What to check** — 18V 4.0Ah PXC • 4512042 kit. Distinguish the three-stage pack gauge from the six-stage charger display. Record both indications and check the charger legend before assigning a fault.
- **Reset & recovery** — Unknown • no pack-specific PF clear established in the reviewed sources. No hardware reset in this app.
- **Where to start** — Controller → Power tools → Einhell Power X-Change → Reset → Workshop & log → Log test.
- **Sources** — [Reference 1](https://www.einhell.co.uk/p/4512042-18v-4-0ah-pxc-starter-kit-c1/) · [Reference 2](https://assets.einhell.com/manuals-pdf/900_513851/Manual-3411242-ge-ct-18-28-li-solo.pdf#page=25)

## Dyson

### Dyson V6 / V7 / V8 • PICkit

- **Support** — External read and desktop file service
- **Adapter** — PICkit 3/4 • external EEPROM file workflow only
- **Firmware & software** — Use the programmer software with the stock PIC16LF1847 and ISL94208 board. No Uno SMBus or CP2112 firmware.
- **Interface & wiring** — Board-specific ICSP. Check orientation against the hardware guide. Do not erase program memory.
- **What to check** — Verify exact MCU, board and stock firmware. Preserve independent matching EEPROM reads and check the file signature.
- **Reset & recovery** — Conditional EEPROM file preparation for matching V6/V7/V8 boards. External programmer and read-back required. Never apply to later generations.
- **Where to start** — Controller → Dyson → Dyson V6 / V7 / V8 • PICkit → PICkit file service → Cell replacement.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 2](https://github.com/kumdzio/PIC16LF1847arduino-programmer)

### Dyson V11 / V15 • data line

- **Support** — Live read • listen-only data line
- **Adapter** — 3.3 V USB-serial adapter • RX through 1 kΩ to the pack data pin, GND to pack negative, TX not connected
- **Firmware & software** — No adapter firmware. Any 3.3 V USB-serial adapter at 115200 8N1; the app never transmits.
- **Interface & wiring** — Pack data pin through 1 kΩ to adapter RX, pack negative to GND, adapter TX left unconnected. V11 and V15 only.
- **What to check** — Pack data reply 0xC1 with CRC-32: charge, runtime, charger present and trigger. Pull the trigger or dock the vacuum while reading.
- **Reset & recovery** — No reset over the data line. The read stops at the first valid reply.
- **Where to start** — Controller → Dyson → Dyson V11 / V15 • data line → Device / port → Read Dyson.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/DYSON.md) · [Reference 2](https://github.com/vladislav1983/V11_Dyson_BMS)

### Dyson V10

- **Support** — Manual checks • external evidence only
- **Adapter** — Manual checks with the matching charger • no supported CP2112 or Uno driver
- **Firmware & software** — No pack communication firmware in this release. Confirm the model and PCB revision before using any external tool.
- **Interface & wiring** — Match the machine serial, screw fixing and charge socket to the parts page. No verified signal terminal map in the app.
- **What to check** — Cyclone V10 • 969352-03 example. Record light pattern on charge and trigger. If the motor pulses, check the air path and filter using the manual before attributing it to the battery.
- **Reset & recovery** — Community replacement firmware only. Original firmware PF clear unknown. Confirm exact V10 PCB and processor. No hardware reset in this app.
- **Where to start** — Controller → Dyson → Dyson V10 → Reset → Workshop & log → Log test.
- **Sources** — [Reference 1](https://www.dyson.com/support/journey/replacement-parts/969352-03.282256-01) · [Reference 2](https://www.dyson.com/content/dam/dyson/maintenance/user-guides/en_US/vacuumcleaners/cordlessstickvacuums/sv10/Dyson%20V10%20User%20Manual.pdf#page=10) · [Reference 3](https://github.com/davidmpye/V10_Dyson_BMS/)

### Dyson V11 click-in

- **Support** — Manual checks • external evidence only
- **Adapter** — Manual checks with the matching charger • no supported CP2112 or Uno driver
- **Firmware & software** — No pack communication firmware in this release. Confirm the model and PCB revision before using any external tool.
- **Interface & wiring** — Check for the red battery release button and verify the serial with Dyson. The two mounting types differ. No verified signal terminal map in the app.
- **What to check** — 970938-01 example. Record which attachment is fitted, display alert and charge response. Compare direct charging with the dock using the specified charger. Confirm the variant before ordering.
- **Reset & recovery** — Community replacement firmware only. Original firmware PF clear unknown. Only investigate boards matching ATSAMD20E15, BQ7693003 and 7S. No hardware reset in this app.
- **Where to start** — Controller → Dyson → Dyson V11 click-in → Reset → Workshop & log → Log test.
- **Sources** — [Reference 1](https://www.dyson.com/vacuum-cleaners/replacement-battery/v11) · [Reference 2](https://www.dyson.com/content/dam/dyson/maintenance/user-guides/en_US/vacuumcleaners/cordlessstickvacuums/v11/447921-01.pdf#page=2) · [Reference 3](https://www.dyson.com/support/journey/replacement-parts/970938-01) · [Reference 4](https://github.com/vladislav1983/V11_Dyson_BMS/)

### Dyson V11 screw-in

- **Support** — Manual checks • external evidence only
- **Adapter** — Manual checks with the matching charger • no supported CP2112 or Uno driver
- **Firmware & software** — No pack communication firmware in this release. Confirm the model and PCB revision before using any external tool.
- **Interface & wiring** — Confirm the screw-in mount and machine serial through Dyson parts lookup. Avoid ordering by V11 name alone. No verified signal terminal map in the app.
- **What to check** — 970145-02 example. Record which attachment is fitted, display alert and charge response. Compare direct charging with the dock using the specified charger. Confirm the variant before ordering.
- **Reset & recovery** — Community replacement firmware only. Original firmware PF clear unknown. Only investigate boards matching ATSAMD20E15, BQ7693003 and 7S. No hardware reset in this app.
- **Where to start** — Controller → Dyson → Dyson V11 screw-in → Reset → Workshop & log → Log test.
- **Sources** — [Reference 1](https://www.dyson.com/vacuum-cleaners/replacement-battery/v11) · [Reference 2](https://www.dyson.com/support/journey/replacement-parts/970145-02.320642-01) · [Reference 3](https://github.com/vladislav1983/V11_Dyson_BMS/)

### Dyson V12 Detect Slim

- **Support** — Firmware reference • no native V12 hardware read
- **Adapter** — External SWD probe only; no connection from this profile.
- **Firmware & software** — Separate GPL-3 v1.0.1 toggle-trigger HEX with publisher SHA-256. Not the V11/V15 momentary build.
- **Interface & wiring** — Confirm ATSAMD20E15, BQ7693003 at I²C 0x08 and 7S. The V11 PCB photograph is not a V12 pinout.
- **What to check** — Match exact PCB, MCU, chemistry and configuration. Exclude LPC804, V10 and motor-controller boards. Record LCD warnings and check filter/air path; compare runtime in the same mode and cleaner head.
- **Reset & recovery** — No V12 reset or automatic programming. Experimental replacement, not OEM recovery; hardware validation pending.
- **Where to start** — Controller → Dyson → Dyson V12 Detect Slim → BMS profiles → Firmware → Upstream releases.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/DYSON.md) · [Reference 2](https://github.com/vladislav1983/V11_Dyson_BMS/releases/tag/v1.0.1) · [Reference 3](https://www.dyson.com/support/journey/tools/965470-01) · [Reference 4](https://www.dyson.com/content/dam/dyson/maintenance/user-guides/en_US/vacuumcleaners/cordlessstickvacuums/v12/447625-01.pdf#page=6)

### Dyson V15 Detect

- **Support** — Manual checks • external evidence only
- **Adapter** — Manual checks with the matching charger • no supported CP2112 or Uno driver
- **Firmware & software** — No pack communication firmware in this release. Confirm the model and PCB revision before using any external tool.
- **Interface & wiring** — Match the serial and click-in assembly before selecting a part. No verified signal terminal map in the app.
- **What to check** — 970938-01 click-in example. Record the LCD warning, mode and cleaner head. Check for an obstruction before treating a shutdown as voltage sag. Compare runtime at the same load.
- **Reset & recovery** — Community replacement firmware only. Original firmware PF clear unknown. Only investigate boards matching ATSAMD20E15, BQ7693003 and 7S. No hardware reset in this app.
- **Where to start** — Controller → Dyson → Dyson V15 Detect → Reset → Workshop & log → Log test.
- **Sources** — [Reference 1](https://www.dyson.com/support/journey/replacement-parts/970938-01.298746-01) · [Reference 2](https://www.dyson.com/support/vacuum-cleaners/cordless/v15-detect) · [Reference 3](https://www.dyson.com/content/dam/dyson/maintenance/user-guides/en_anz/vacuums/ANZ_248p_dyson-v15-detect_user-manual.pdf#page=6) · [Reference 4](https://github.com/vladislav1983/V11_Dyson_BMS/)

## Smart BMS

### JBD / Xiaoxiang

- **Support** — Experimental read-only
- **Adapter** — Isolated USB–UART or RS-485 per board • JBD 03/04 • confirm levels and pinout
- **Firmware & software** — Use the OS serial driver or a compatible transparent TCP bridge. No Uno SMBus firmware.
- **Interface & wiring** — Use an isolated transceiver for the documented port. TTL UART, RS-232 and RS-485 are electrically different. Confirm baud and channel count.
- **What to check** — JBD 03 status and 04 cell voltages. Check cycles, temperatures, remaining capacity, MOS and alarm fields.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → Smart BMS → JBD / Xiaoxiang → Smart BMS setup → 01 → confirm interface → 03 Live data.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/EV-Workshop/INTERFACES.md) · [Reference 2](https://wiki.jmehan.com/download/attachments/59114595/JBD%20Protocol%20English%20version.pdf)

### Daly

- **Support** — Experimental read-only
- **Adapter** — Isolated USB–UART or RS-485 per board • Daly A5 host 40 • confirm levels and pinout
- **Firmware & software** — Use the OS serial driver or a compatible transparent TCP bridge. No Uno SMBus firmware.
- **Interface & wiring** — Use an isolated transceiver for the documented port. TTL UART, RS-232 and RS-485 are electrically different. Confirm baud and channel count.
- **What to check** — Daly A5 host 40. Compare group count, SOC, temperature extrema and alarm levels. Other host variants may fail.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → Smart BMS → Daly → Smart BMS setup → 01 → confirm interface → 03 Live data.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/EV-Workshop/INTERFACES.md) · [Reference 2](https://github.com/dreadnought/python-daly-bms)

### JK PB

- **Support** — Experimental read-only
- **Adapter** — Isolated USB–RS-485 • JK PB Modbus RTU • confirm levels and pinout
- **Firmware & software** — Use the OS serial driver or a compatible transparent TCP bridge. No Uno SMBus firmware.
- **Interface & wiring** — Use an isolated transceiver for the documented port. TTL UART, RS-232 and RS-485 are electrically different. Confirm baud and channel count.
- **What to check** — JK PB Modbus. Match unit 1–15 and 2–32 groups. Compare voltages, temperature, balance state and alarms.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → Smart BMS → JK PB → Smart BMS setup → 01 → confirm interface → 03 Live data.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/EV-Workshop/INTERFACES.md) · [Reference 2](https://github.com/syssi/esphome-jk-bms/blob/main/esp32-jk-pb-modbus-example.yaml)

### ANT

- **Support** — Vendor export only
- **Adapter** — CSV import • no native vendor driver
- **Firmware & software** — Convert the vendor export to the Workshop CSV schema first.
- **Interface & wiring** — Offline only. Preserve module and group IDs and the original vendor file.
- **What to check** — Check pack identity, group order, rest and load voltage, temperature, SOC and current step.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → Smart BMS → ANT → Smart BMS setup → 01 → Import CSV.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/EV-Workshop/INTERFACES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/CONTROLLER_EVIDENCE.md)

### Seplos

- **Support** — Vendor export only
- **Adapter** — CSV import • no native vendor driver
- **Firmware & software** — Convert the vendor export to the Workshop CSV schema first.
- **Interface & wiring** — Offline only. Preserve module and group IDs and the original vendor file.
- **What to check** — Check pack identity, group order, rest and load voltage, temperature, SOC and current step.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → Smart BMS → Seplos → Smart BMS setup → 01 → Import CSV.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/EV-Workshop/INTERFACES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/CONTROLLER_EVIDENCE.md)

### PACE

- **Support** — Vendor export only
- **Adapter** — CSV import • no native vendor driver
- **Firmware & software** — Convert the vendor export to the Workshop CSV schema first.
- **Interface & wiring** — Offline only. Preserve module and group IDs and the original vendor file.
- **What to check** — Check pack identity, group order, rest and load voltage, temperature, SOC and current step.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → Smart BMS → PACE → Smart BMS setup → 01 → Import CSV.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/EV-Workshop/INTERFACES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/CONTROLLER_EVIDENCE.md)

### Generic BMS

- **Support** — Snapshot or CSV
- **Adapter** — CSV or isolated RS-485 with a verified Modbus FC04 map
- **Firmware & software** — Use the OS serial driver or a compatible transparent TCP bridge. No Uno SMBus firmware.
- **Interface & wiring** — Use an isolated transceiver for the documented port. TTL UART, RS-232 and RS-485 are electrically different. Confirm baud and channel count.
- **What to check** — Use FC04 only with a verified input register map, unit and zero-based offset. One unsigned mV reading per register. Otherwise import CSV.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → Smart BMS → Generic BMS → Smart BMS setup → 01 → Import CSV or confirmed FC04 snapshot.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/EV-Workshop/INTERFACES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/CONTROLLER_EVIDENCE.md)

### Custom 4S–23S • CSV

- **Support** — Offline analysis
- **Adapter** — No adapter
- **Firmware & software** — UTF-8 CSV export from an external instrument.
- **Interface & wiring** — No connection. Use cell,mV as the header and consecutive group numbers from 1.
- **What to check** — Check group count, millivolts, extremes and spread against a second capture.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Controller → Smart BMS → Custom 4S–23S • CSV → BMS profiles → Import CSV.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md)

## Additional TI service

### Other TI BQ40Z50 family • technician key

- **Support** — Desktop service • exact firmware required
- **Adapter** — CP2112 for word reads and experimental SBS identity strings, or Uno / ESP32-C3 with SMBus bridge v4 for words and blocks.
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Verify the exact firmware independently. Use the wizard pre-checks and compare the resulting fault and protection states.
- **Reset & recovery** — Desktop cell replacement workflow with authorization and independent post-service verification. Confirm the exact firmware, repair the underlying fault and preserve the original status. No automatic reset from this guide.
- **Where to start** — Controller → BQ40Z50 family → Cell replacement → Exact TI gauge → Other TI bq40z50-family gauge (technician key). Confirm chip before service.
- **Sources** — [Reference 1](https://www.ti.com/lit/ug/sluubc1/sluubc1.pdf) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 3](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 4](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112)

## EEPROM

### 24C01

- **Support** — Isolated memory
- **Adapter** — CP2112 with the pack adapter disconnected
- **Firmware & software** — CP2112 factory firmware and USB HID driver.
- **Interface & wiring** — Isolated I²C EEPROM only. Match supply, base address and memory layout to the exact data sheet.
- **What to check** — Expected image size 128 bytes. Compare at least two independent reads, check for uniform data and keep the original hash.
- **Reset & recovery** — Isolated chip programming requires a verified backup and explicit confirmation. No BMS fault clear.
- **Where to start** — Files → EEPROM & recover → EEPROM → 24C01 → Read twice.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/src/eeprom_reader.py)

### 24C02

- **Support** — Isolated memory
- **Adapter** — CP2112 with the pack adapter disconnected
- **Firmware & software** — CP2112 factory firmware and USB HID driver.
- **Interface & wiring** — Isolated I²C EEPROM only. Match supply, base address and memory layout to the exact data sheet.
- **What to check** — Expected image size 256 bytes. Compare at least two independent reads, check for uniform data and keep the original hash.
- **Reset & recovery** — Isolated chip programming requires a verified backup and explicit confirmation. No BMS fault clear.
- **Where to start** — Files → EEPROM & recover → EEPROM → 24C02 → Read twice.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/src/eeprom_reader.py)

### 24C04

- **Support** — Isolated memory
- **Adapter** — CP2112 with the pack adapter disconnected
- **Firmware & software** — CP2112 factory firmware and USB HID driver.
- **Interface & wiring** — Isolated I²C EEPROM only. Match supply, base address and memory layout to the exact data sheet.
- **What to check** — Expected image size 512 bytes. Compare at least two independent reads, check for uniform data and keep the original hash.
- **Reset & recovery** — Isolated chip programming requires a verified backup and explicit confirmation. No BMS fault clear.
- **Where to start** — Files → EEPROM & recover → EEPROM → 24C04 → Read twice.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/src/eeprom_reader.py)

### 24C08

- **Support** — Isolated memory
- **Adapter** — CP2112 with the pack adapter disconnected
- **Firmware & software** — CP2112 factory firmware and USB HID driver.
- **Interface & wiring** — Isolated I²C EEPROM only. Match supply, base address and memory layout to the exact data sheet.
- **What to check** — Expected image size 1024 bytes. Compare at least two independent reads, check for uniform data and keep the original hash.
- **Reset & recovery** — Isolated chip programming requires a verified backup and explicit confirmation. No BMS fault clear.
- **Where to start** — Files → EEPROM & recover → EEPROM → 24C08 → Read twice.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/src/eeprom_reader.py)

### 24C16

- **Support** — Isolated memory
- **Adapter** — CP2112 with the pack adapter disconnected
- **Firmware & software** — CP2112 factory firmware and USB HID driver.
- **Interface & wiring** — Isolated I²C EEPROM only. Match supply, base address and memory layout to the exact data sheet.
- **What to check** — Expected image size 2048 bytes. Compare at least two independent reads, check for uniform data and keep the original hash.
- **Reset & recovery** — Isolated chip programming requires a verified backup and explicit confirmation. No BMS fault clear.
- **Where to start** — Files → EEPROM & recover → EEPROM → 24C16 → Read twice.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/src/eeprom_reader.py)

### 24C32

- **Support** — Isolated memory
- **Adapter** — CP2112 with the pack adapter disconnected
- **Firmware & software** — CP2112 factory firmware and USB HID driver.
- **Interface & wiring** — Isolated I²C EEPROM only. Match supply, base address and memory layout to the exact data sheet.
- **What to check** — Expected image size 4096 bytes. Compare at least two independent reads, check for uniform data and keep the original hash.
- **Reset & recovery** — Isolated chip programming requires a verified backup and explicit confirmation. No BMS fault clear.
- **Where to start** — Files → EEPROM & recover → EEPROM → 24C32 → Read twice.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/src/eeprom_reader.py)

### 24C64

- **Support** — Isolated memory
- **Adapter** — CP2112 with the pack adapter disconnected
- **Firmware & software** — CP2112 factory firmware and USB HID driver.
- **Interface & wiring** — Isolated I²C EEPROM only. Match supply, base address and memory layout to the exact data sheet.
- **What to check** — Expected image size 8192 bytes. Compare at least two independent reads, check for uniform data and keep the original hash.
- **Reset & recovery** — Isolated chip programming requires a verified backup and explicit confirmation. No BMS fault clear.
- **Where to start** — Files → EEPROM & recover → EEPROM → 24C64 → Read twice.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/src/eeprom_reader.py)

### 24C128

- **Support** — Isolated memory
- **Adapter** — CP2112 with the pack adapter disconnected
- **Firmware & software** — CP2112 factory firmware and USB HID driver.
- **Interface & wiring** — Isolated I²C EEPROM only. Match supply, base address and memory layout to the exact data sheet.
- **What to check** — Expected image size 16384 bytes. Compare at least two independent reads, check for uniform data and keep the original hash.
- **Reset & recovery** — Isolated chip programming requires a verified backup and explicit confirmation. No BMS fault clear.
- **Where to start** — Files → EEPROM & recover → EEPROM → 24C128 → Read twice.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/src/eeprom_reader.py)

### 24C256

- **Support** — Isolated memory
- **Adapter** — CP2112 with the pack adapter disconnected
- **Firmware & software** — CP2112 factory firmware and USB HID driver.
- **Interface & wiring** — Isolated I²C EEPROM only. Match supply, base address and memory layout to the exact data sheet.
- **What to check** — Expected image size 32768 bytes. Compare at least two independent reads, check for uniform data and keep the original hash.
- **Reset & recovery** — Isolated chip programming requires a verified backup and explicit confirmation. No BMS fault clear.
- **Where to start** — Files → EEPROM & recover → EEPROM → 24C256 → Read twice.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/src/eeprom_reader.py)

### 24C512

- **Support** — Isolated memory
- **Adapter** — CP2112 with the pack adapter disconnected
- **Firmware & software** — CP2112 factory firmware and USB HID driver.
- **Interface & wiring** — Isolated I²C EEPROM only. Match supply, base address and memory layout to the exact data sheet.
- **What to check** — Expected image size 65536 bytes. Compare at least two independent reads, check for uniform data and keep the original hash.
- **Reset & recovery** — Isolated chip programming requires a verified backup and explicit confirmation. No BMS fault clear.
- **Where to start** — Files → EEPROM & recover → EEPROM → 24C512 → Read twice.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/src/eeprom_reader.py)

### 25LC040

- **Support** — External BIN only
- **Adapter** — External programmer with explicit support for the device and organization
- **Firmware & software** — Use the programmer vendor software. Import the original byte order.
- **Interface & wiring** — Confirm package, voltage and word organization against the part data sheet. No direct wiring through this app.
- **What to check** — Expected image size 512 bytes. Compare at least two independent reads, check for uniform data and keep the original hash.
- **Reset & recovery** — File inspection only. No programming or BMS reset.
- **Where to start** — Files → EEPROM & recover → EEPROM → 25LC040 → Open BIN.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/src/eeprom_reader.py)

### M95640

- **Support** — External BIN only
- **Adapter** — External programmer with explicit support for the device and organization
- **Firmware & software** — Use the programmer vendor software. Import the original byte order.
- **Interface & wiring** — Confirm package, voltage and word organization against the part data sheet. No direct wiring through this app.
- **What to check** — Expected image size 8192 bytes. Compare at least two independent reads, check for uniform data and keep the original hash.
- **Reset & recovery** — File inspection only. No programming or BMS reset.
- **Where to start** — Files → EEPROM & recover → EEPROM → M95640 → Open BIN.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/src/eeprom_reader.py)

### 93C66

- **Support** — External BIN only
- **Adapter** — External programmer with explicit support for the device and organization
- **Firmware & software** — Use the programmer vendor software. Import the original byte order.
- **Interface & wiring** — Confirm package, voltage and word organization against the part data sheet. No direct wiring through this app.
- **What to check** — Expected image size 512 bytes. Compare at least two independent reads, check for uniform data and keep the original hash.
- **Reset & recovery** — File inspection only. No programming or BMS reset.
- **Where to start** — Files → EEPROM & recover → EEPROM → 93C66 → Open BIN.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/src/eeprom_reader.py)

### 93C76

- **Support** — External BIN only
- **Adapter** — External programmer with explicit support for the device and organization
- **Firmware & software** — Use the programmer vendor software. Import the original byte order.
- **Interface & wiring** — Confirm package, voltage and word organization against the part data sheet. No direct wiring through this app.
- **What to check** — Expected image size 1024 bytes. Compare at least two independent reads, check for uniform data and keep the original hash.
- **Reset & recovery** — File inspection only. No programming or BMS reset.
- **Where to start** — Files → EEPROM & recover → EEPROM → 93C76 → Open BIN.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/src/eeprom_reader.py)

### AK6440A

- **Support** — External BIN only
- **Adapter** — External programmer with explicit support for the device and organization
- **Firmware & software** — Use the programmer vendor software. Import the original byte order.
- **Interface & wiring** — Confirm package, voltage and word organization against the part data sheet. No direct wiring through this app.
- **What to check** — Expected image size 512 bytes. Compare at least two independent reads, check for uniform data and keep the original hash.
- **Reset & recovery** — File inspection only. No programming or BMS reset.
- **Where to start** — Files → EEPROM & recover → EEPROM → AK6440A → Open BIN.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/src/eeprom_reader.py)

### AK6480A

- **Support** — External BIN only
- **Adapter** — External programmer with explicit support for the device and organization
- **Firmware & software** — Use the programmer vendor software. Import the original byte order.
- **Interface & wiring** — Confirm package, voltage and word organization against the part data sheet. No direct wiring through this app.
- **What to check** — Expected image size 1024 bytes. Compare at least two independent reads, check for uniform data and keep the original hash.
- **Reset & recovery** — File inspection only. No programming or BMS reset.
- **Where to start** — Files → EEPROM & recover → EEPROM → AK6480A → Open BIN.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/src/eeprom_reader.py)

### AK93C45A

- **Support** — External BIN only
- **Adapter** — External programmer with explicit support for the device and organization
- **Firmware & software** — Use the programmer vendor software. Import the original byte order.
- **Interface & wiring** — Confirm package, voltage and word organization against the part data sheet. No direct wiring through this app.
- **What to check** — Expected image size 128 bytes. Compare at least two independent reads, check for uniform data and keep the original hash.
- **Reset & recovery** — File inspection only. No programming or BMS reset.
- **Where to start** — Files → EEPROM & recover → EEPROM → AK93C45A → Open BIN.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/src/eeprom_reader.py)

### BR9040

- **Support** — External BIN only
- **Adapter** — External programmer with explicit support for the device and organization
- **Firmware & software** — Use the programmer vendor software. Import the original byte order.
- **Interface & wiring** — Confirm package, voltage and word organization against the part data sheet. No direct wiring through this app.
- **What to check** — Expected image size 512 bytes. Compare at least two independent reads, check for uniform data and keep the original hash.
- **Reset & recovery** — File inspection only. No programming or BMS reset.
- **Where to start** — Files → EEPROM & recover → EEPROM → BR9040 → Open BIN.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/src/eeprom_reader.py)

### S29190A

- **Support** — External BIN only
- **Adapter** — External programmer with explicit support for the device and organization
- **Firmware & software** — Use the programmer vendor software. Import the original byte order.
- **Interface & wiring** — Confirm package, voltage and word organization against the part data sheet. No direct wiring through this app.
- **What to check** — Expected image size 128 bytes. Compare at least two independent reads, check for uniform data and keep the original hash.
- **Reset & recovery** — File inspection only. No programming or BMS reset.
- **Where to start** — Files → EEPROM & recover → EEPROM → S29190A → Open BIN.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/src/eeprom_reader.py)

### S29194A

- **Support** — External BIN only
- **Adapter** — External programmer with explicit support for the device and organization
- **Firmware & software** — Use the programmer vendor software. Import the original byte order.
- **Interface & wiring** — Confirm package, voltage and word organization against the part data sheet. No direct wiring through this app.
- **What to check** — Expected image size 128 bytes. Compare at least two independent reads, check for uniform data and keep the original hash.
- **Reset & recovery** — File inspection only. No programming or BMS reset.
- **Where to start** — Files → EEPROM & recover → EEPROM → S29194A → Open BIN.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/src/eeprom_reader.py)

### S29220A

- **Support** — External BIN only
- **Adapter** — External programmer with explicit support for the device and organization
- **Firmware & software** — Use the programmer vendor software. Import the original byte order.
- **Interface & wiring** — Confirm package, voltage and word organization against the part data sheet. No direct wiring through this app.
- **What to check** — Expected image size 256 bytes. Compare at least two independent reads, check for uniform data and keep the original hash.
- **Reset & recovery** — File inspection only. No programming or BMS reset.
- **Where to start** — Files → EEPROM & recover → EEPROM → S29220A → Open BIN.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/src/eeprom_reader.py)

### S29394A

- **Support** — External BIN only
- **Adapter** — External programmer with explicit support for the device and organization
- **Firmware & software** — Use the programmer vendor software. Import the original byte order.
- **Interface & wiring** — Confirm package, voltage and word organization against the part data sheet. No direct wiring through this app.
- **What to check** — Expected image size 512 bytes. Compare at least two independent reads, check for uniform data and keep the original hash.
- **Reset & recovery** — File inspection only. No programming or BMS reset.
- **Where to start** — Files → EEPROM & recover → EEPROM → S29394A → Open BIN.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/PROFILES.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/src/eeprom_reader.py)

## Vendor list • Gauges

### bq34z100G1, bq35100, bq34110, bq34210, bq27220, bq27320, bq27421G1A, bq27421G1B, bq27441G1A, bq27441G1B, bq27411G1A, bq27411G1B, bq27421G1D, bq27425G1, bq27425G2A, bq27425G2B, bq27426G1, bq27510G3, bq27520G4, sn27520L1, bq27530G1, bq27531G1, bq27532G1, bq27541v200, bq27541G1, bq27542G1, bq27545G1, bq27546G1, bq27621G1, bq27741G1, bq27742G1, bq27z561, bq40z370, bq40z50R1, bq40z50R2, bq76920, bq76930, bq76940, bq33100, bq30z554

- **Support** — Unverified adapter listing
- **Adapter** — No verified app adapter. The name appears in an EV2400-style clone vendor list.
- **Firmware & software** — No bundled firmware or driver profile for this exact listing.
- **Interface & wiring** — Confirm the exact manufacturer part and board interface. No connector assignment can be inferred from the vendor list.
- **What to check** — Check the part suffix, package and firmware against manufacturer documentation. No diagnostic coverage is implied.
- **Reset & recovery** — No reset provided by this listing.
- **Where to start** — Reference → Chips. Use only the exact supported profile if separately confirmed.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/src/bms_core.py)

## Vendor list • Chargers

### bq24188, bq24260, bq24296M, bq24298, bq24770, bq24773, bq24780S, bq25120, bq25600/600D/600C, bq25601, bq25601D, bq25700A, bq25703A, bq25713_APL, bq25871, bq25872, bq25882, bq25890/895, bq25892, bq25895M, bq25896, bq25898, bq25898C, bq25898D, bq25910, bq25910_EVM854, bq25970_A1 variants

- **Support** — Unverified adapter listing
- **Adapter** — No verified app adapter. The name appears in an EV2400-style clone vendor list.
- **Firmware & software** — No bundled firmware or driver profile for this exact listing.
- **Interface & wiring** — Confirm the exact manufacturer part and board interface. No connector assignment can be inferred from the vendor list.
- **What to check** — Check the part suffix, package and firmware against manufacturer documentation. No diagnostic coverage is implied.
- **Reset & recovery** — No reset provided by this listing.
- **Where to start** — Reference → Chips. Use only the exact supported profile if separately confirmed.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/src/bms_core.py)

## Vendor list • Wireless charging

### bq50002, bq500212, bq501210

- **Support** — Unverified adapter listing
- **Adapter** — No verified app adapter. The name appears in an EV2400-style clone vendor list.
- **Firmware & software** — No bundled firmware or driver profile for this exact listing.
- **Interface & wiring** — Confirm the exact manufacturer part and board interface. No connector assignment can be inferred from the vendor list.
- **What to check** — Check the part suffix, package and firmware against manufacturer documentation. No diagnostic coverage is implied.
- **Reset & recovery** — No reset provided by this listing.
- **Where to start** — Reference → Chips. Use only the exact supported profile if separately confirmed.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/src/bms_core.py)

## Adapters

### USB-UART • TTL

- **Support** — Serial transport • confirmed UART ports only
- **Adapter** — Use an isolated USB-UART interface with documented logic levels. CP2102N is a USB serial chip. CP2112 is an SMBus bridge.
- **Firmware & software** — Install the vendor virtual COM driver if needed. No Uno firmware. Check Device Manager → Ports on Windows or the serial device and permissions on Linux.
- **Interface & wiring** — Match the board manual and isolation requirements. For confirmed two-line UART, TX goes to RX and RX to TX with the specified signal reference. Leave VCC disconnected. Never substitute RS-232, RS-485, SMBus or the XGT TR line.
- **What to check** — Open the port list before and after plugging in USB. Select the new COM or tty device. Set the documented baud rate and group count. The serial reader uses 8N1. On timeout check port ownership, levels, protocol and wiring.
- **Reset & recovery** — Read only. A COM port does not identify the controller. No generic UART reset.
- **Where to start** — EV BMS Analyzer → 01 → USB-UART (TTL) → Port / host. Choose the confirmed JBD or Daly protocol for live data on page 03. Workshop CSV requires a streaming gateway.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/EV-Workshop/INTERFACES.md) · [Reference 2](https://www.silabs.com/documents/public/data-sheets/cp2102n-datasheet.pdf) · [Reference 3](https://pyserial.readthedocs.io/en/latest/tools.html)

### RS-485

- **Support** — Serial interface
- **Adapter** — Isolated USB–RS-485 with automatic direction control.
- **Firmware & software** — Install the matching USB serial driver. Use the documented baud rate and 8N1-compatible port.
- **Interface & wiring** — Verify A/B polarity, reference and termination. A TTL UART cable cannot drive this bus directly.
- **What to check** — Confirm unit address, register map, group count and protocol revision. Check CRC errors and missing channels.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — EV BMS Analyzer → 01 → RS-485 → select port. JK PB live readings use page 03. Generic FC04 needs a verified map.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/EV-Workshop/INTERFACES.md)

### RS-232

- **Support** — Serial interface
- **Adapter** — Isolated USB–RS-232 adapter with the correct cable.
- **Firmware & software** — Vendor serial driver. No SMBus firmware. Use a matching 8N1 baud rate.
- **Interface & wiring** — Use a true RS-232 transceiver on a documented RS-232 port. Confirm connector orientation and cable type.
- **What to check** — Check port enumeration and serial format. Match the protocol to the external device.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — EV BMS Analyzer → 01 → RS-232. Use Workshop CSV for a compatible streaming gateway.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/EV-Workshop/INTERFACES.md)

### CP2112

- **Support** — USB HID → SMBus
- **Adapter** — Silicon Labs CP2112. No COM port required.
- **Firmware & software** — Factory firmware and HID access. Close other USB tools.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Select a verified profile for word reads and supported fixed blocks. Use the DIY bridge for variable-length identification.
- **Reset & recovery** — Only supported profiles expose service operations. Isolated EEPROM uses a separate session.
- **Where to start** — BMS Analyzer → Adapter → cp2112 → Connect → select controller. Use USB setup for permissions.
- **Sources** — [Reference 1](https://www.silabs.com/interface/usb-bridges/classic/device.cp2112) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md)

### Uno / ESP32-C3 • SMBus

- **Support** — USB serial bridge
- **Adapter** — Uno or supported native-USB ESP32-C3 board.
- **Firmware & software** — CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Verify firmware and port before reading. Compare DeviceName to the label. USB serial communicates with the bridge firmware.
- **Reset & recovery** — Service depends on the gauge, credentials and transport. Never use LXT firmware for SBS.
- **Where to start** — Connect → Adapter firmware, then choose diy in the top adapter list.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md)

### EV2300 / EV2400

- **Support** — Windows vendor adapter
- **Adapter** — TI adapter and matching interface cable.
- **Firmware & software** — Requires the legacy TI BQ80xRW control in this driver. Use the matching TI software for unsupported devices.
- **Interface & wiring** — Verify the header and voltage with TI and the pack maker. Clone header labels are unverified.
- **What to check** — Confirm software recognition and a known SBS read. The profile and driver determine available operations.
- **Reset & recovery** — The vendor list supplies no reset procedure.
- **Where to start** — Adapter → ev2400 on Windows. Close other sessions first.
- **Sources** — [Reference 1](https://www.ti.com/tool/EV2400) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md)

### USB-ISS

- **Support** — Basic SBS words
- **Adapter** — Devantech USB-ISS in supported I²C mode.
- **Firmware & software** — Use vendor firmware and a matching virtual serial driver.
- **Interface & wiring** — Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.
- **What to check** — Basic SBS word reads only. Manufacturer block and DeviceName reads are unavailable with this driver.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Adapter → usbiss → Connect. Confirm the profile before reading.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/HARDWARE.md) · [Reference 2](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/src/hw_adapters.py)

### J2534 • vehicle pass-through

- **Support** — Windows inventory only
- **Adapter** — Registered Tactrix, VXDIAG, Mini VCI or Scanmatik driver where available.
- **Firmware & software** — Install the correct supplier driver. The app lists registered interfaces without opening the DLL.
- **Interface & wiring** — No vehicle connection needed. A USB pass-through device is not a UART cable.
- **What to check** — Check driver name, library path and registry view. This cannot establish vehicle communication.
- **Reset & recovery** — No direct vehicle scan, VIN request, coding, fault clear or battery reset via J2534.
- **Where to start** — EV BMS Analyzer → 01 → J2534 inventory.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/EV-Workshop/INTERFACES.md)

### Bluetooth / TCP

- **Support** — SPP or transparent serial gateway
- **Adapter** — Bluetooth Classic virtual serial port or trusted TCP bridge.
- **Firmware & software** — Pair SPP through the OS or configure the gateway independently. BLE inventory provides no GATT telemetry.
- **Interface & wiring** — Use a documented isolated pack-side interface. TCP transports serial payloads without Modbus TCP headers.
- **What to check** — Confirm paired port or host and TCP port, exact protocol and expected group count.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — EV BMS Analyzer → 01 → Bluetooth Classic SPP or Wi-Fi / Ethernet TCP.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/docs/EV-Workshop/INTERFACES.md)

### SocketCAN

- **Support** — Linux receive only
- **Adapter** — Configured Linux CAN interface with appropriate isolation.
- **Firmware & software** — Install the adapter driver and configure listen-only mode independently.
- **Interface & wiring** — Verify bus type and vehicle manual before connection. The app does not change bus settings.
- **What to check** — Capture up to 200 classic CAN data frames in five seconds. Signal decoding requires a matching vehicle definition.
- **Reset & recovery** — No implemented hardware reset for this profile. Retain the original readings for OEM service.
- **Where to start** — Workshop → Advanced diagnostics → SocketCAN.
- **Sources** — [Reference 1](https://github.com/shubietah/battery-BMS-Analyzer/blob/main/src/adapter_inspect.py)
