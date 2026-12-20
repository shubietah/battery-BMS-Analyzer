# Controller and adapter selection (v1.5.3)

Select the controller or pack family first. The adapter dropdown lists the driver routes implemented for that profile on the current OS. It changes when the controller changes, including selections made in Workshop. The list does not determine the PCB revision or connector pinout.

1. Select the controller and adapter. The description shows the available operations and adapter firmware requirements. Select a known serial port when applicable. **Refresh** enumerates serial devices or CP2112 HID devices without sending pack commands. It cannot identify a pack from a port name. TI legacy runtime detection happens on Connect.
2. Use **Wiring / guide** to check the matching adapter instructions and exact pack connector documentation. Do not assume UART TTL, RS-232, RS-485, SMBus and CAN are interchangeable.
3. For a native adapter, choose **Connect** to open the adapter and check its identity or driver handshake. DIY bridge firmware must identify as the supported protocol; v3 or later is required for the BQ30Z554-R1 variable block path, and v4 for BQ28Z610 I²C service. The CP2112 option requires one detected adapter. USB-ISS supports SBS word reads and needs its I²C mode configured independently. The shared TI driver requires Windows and the legacy TI control.
4. **Test** repeats the adapter handshake; on a confirmed SBS pack you can explicitly request a single Voltage read. No pack query is sent by inventory or adapter selection. BQ28Z610 I²C pre-checks remain on its existing service page. Connection does not certify the chip, cell condition or hardware compatibility.
5. **Disconnect** closes the shared session and clears authorization. Changing controller while idle also closes that session; an active operation must finish before switching. Reconnect explicitly to the new controller.

## Other workflows

| Selected controller | Route |
|---|---|
| Makita LXT | ArduinoOBI fixture. Choose port once, Connect (firmware query only), then Read LXT. Test repeats firmware query. Serial handles close after each transaction. Disconnect clears verified state and authorization. Cell replacement uses the verified selected port; only the Makita procedure appears. |
| Makita XGT | External ESP32 project reference. |
| Milwaukee M18 | [External M18 protocol project](https://github.com/mnh-jansson/m18-protocol). It describes a 3.3 V USB serial adapter and dedicated circuit for diagnostics. No native M18 communication or reset in this app. |
| Milwaukee M12 and other reference-only packs | Manual checks and Chip guide. Connect disabled. |
| Dyson V6/V7/V8 | External PICkit and existing file workflow. |
| Internal laptop battery | OS telemetry reader and external-power check. |
| JBD, Daly | Confirm the board's UART or RS-485 variant and open EV Workshop. |
| JK PB | RS-485, EV Workshop. |
| Generic BMS | RS-485 with verified FC04 map or CSV import. |
| Other supported offline records | CSV or existing reference screens. |

For all routes, follow the profile's actual supported operations. Manufacturer or community projects remain external unless explicitly implemented. Simulation and offline diagnostic rehearsals remain available. Existing service features, manual keys, scripts, Protocol Studio and firmware library are unchanged. No physical adapters or packs have been validated in this release.

## Individual service controls

Reset and Lock & keys use the existing service table for exact TI profiles. A compatible connected adapter, technician confirmation and the pack’s own keys are required; each action reads back status. PF clear and reset require repaired, isolated pack checks and no active safety flags. For BQ30Z554-R1 individual authentication uses a single key attempt; no retry or reset is automatic. BQ78Z100 uses the documented I²C service transport. Files menu remains unchanged.
