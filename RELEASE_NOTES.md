# Release Notes

## Version 1.1.0 (2026-08-17)

### Bug Fix

🐛 **Fixed broken config flow on fresh installs**
- Every published release (`1.0.0`, `1.0.1`) shipped a corrupted
  `translations/en.json` (a saved `404: Not Found` response instead of
  valid JSON), which broke the integration's config flow entirely
  (`Invalid handler specified`) for anyone installing via HACS or the
  documented manual method
- The broken file has been removed; the integration's existing
  `strings.json` is sufficient and was already correct

### What's New

✨ **Room-segment cleaning for B01 Q7 devices**
- Q7 devices now support Home Assistant's standard room/area cleaning
  (`vacuum.clean_area`, and the frontend's "Clean areas" room picker) -
  previously only available for Q10 and V1 devices
- Works by fetching and decoding the device's own map data directly
  (implemented locally rather than via a `python-roborock` version bump,
  to avoid destabilizing V1/A01/Q10 support - see CHANGES.md for details)
- Verified against a real Roborock Q7T+: room names decode correctly, and
  triggering a room clean correctly sends the vacuum to clean only that
  room

### Features

All features from the previous release, plus:
- ✅ Room-by-room cleaning for B01 Q7 devices
- ✅ Config flow now loads correctly on first install

### Technical Changes

**q7_room_map.py (new):**
- Map decryption key derivation (device serial + model)
- AES-ECB decrypt / hex decode / zlib inflate pipeline for the raw
  `MAP_RESPONSE` payload
- SCMap protobuf parsing for room id/name pairs
- Raw map fetch over the existing MQTT channel

**vacuum.py:**
- `RoborockQ7Vacuum`: added `CLEAN_AREA` feature, `async_get_segments()`,
  `async_clean_segments()`
- Added a per-entity lock around map fetches (the `MAP_RESPONSE` protocol
  has no request-id correlation, so concurrent fetches could otherwise
  return each other's response)

**manifest.json:**
- Declared `pycryptodome>=3.19.0` explicitly (previously only pulled in
  transitively)

**Packaging:**
- Removed the corrupted `translations/en.json`

### Requirements

- **Home Assistant:** 2026.3.0 or newer
- **Python:** 3.12+
- **Dependencies:**
  - python-roborock 4.17.1
  - vacuum-map-parser-roborock 0.1.4
  - pycryptodome >=3.19.0

### Installation

#### Via HACS (Recommended)
1. Update through HACS (or add the repository if not already installed:
   `https://github.com/JoshuaSeidel/hass-roborock`)
2. Restart Home Assistant
3. If you have a B01 Q7 device, room segments will be available
   automatically - no reconfiguration needed

#### Manual Installation
1. Download `roborock-1.1.0.zip` from releases
2. Extract to `custom_components/roborock` (replacing the existing folder)
3. Restart Home Assistant

### Known Issues

- Multi-map (multi-floor) B01 Q7 setups: room segments are only exposed
  for the currently active map

### Credits

- Based on the official Home Assistant Roborock integration
- Extended B01 Q10 support by Joshua Seidel
- B01 Q7 room-cleaning support and translations fix contributed by
  [your name/handle here]
- Built with assistance from Claude Code / Claude

### Support

- 🐛 Report issues: https://github.com/JoshuaSeidel/hass-roborock/issues
- 💬 Discussions: https://github.com/JoshuaSeidel/hass-roborock/discussions
- 📖 Documentation: https://github.com/JoshuaSeidel/hass-roborock

### License

Apache 2.0 License (same as Home Assistant core)
## Version 1.0.0 (2026-03-04)

### Initial Release

This is the first release of the extended Roborock integration with B01 Q10 protocol support.

### What's New

✨ **B01 Q10 Protocol Support**
- Added support for Roborock vacuum devices using the B01 Q10 protocol
- Devices that previously showed "protocol version B01 or category VACUUM is not supported" will now work

### Features

All features from the official Home Assistant Roborock integration:
- ✅ Full vacuum control (start, stop, pause, dock)
- ✅ Real-time status monitoring
- ✅ Map visualization and room cleaning
- ✅ Consumable tracking (filters, brushes, sensors)
- ✅ Advanced settings (DND mode, child lock, fan speed, water level)
- ✅ Multi-floor map support
- ✅ Scheduling and automation support

### Technical Changes

**coordinator.py:**
- Added `RoborockB01Q10UpdateCoordinator` class
- Implemented subscription-based update model for Q10 devices
- Updated `RoborockCoordinators` dataclass to include Q10 coordinators

**__init__.py:**
- Added device detection for `b01_q10_properties`
- Updated coordinator setup logic
- Enhanced error handling for unsupported devices

### Requirements

- **Home Assistant:** 2026.3.0 or newer
- **Python:** 3.12+
- **Dependencies:**
  - python-roborock 4.17.1
  - vacuum-map-parser-roborock 0.1.4

### Installation

#### Via HACS (Recommended)
1. Add custom repository: `https://github.com/JoshuaSeidel/hass-roborock`
2. Install through HACS
3. Restart Home Assistant
4. Add integration through UI

#### Manual Installation
1. Download `roborock-1.0.0.zip` from releases
2. Extract to `custom_components/roborock`
3. Restart Home Assistant
4. Add integration through UI

### Known Issues

None at this time.

### Credits

- Based on the official Home Assistant Roborock integration
- Extended B01 Q10 support by Joshua Seidel
- Built with assistance from Claude Code

### Support

- 🐛 Report issues: https://github.com/JoshuaSeidel/hass-roborock/issues
- 💬 Discussions: https://github.com/JoshuaSeidel/hass-roborock/discussions
- 📖 Documentation: https://github.com/JoshuaSeidel/hass-roborock

### License

Apache 2.0 License (same as Home Assistant core)
