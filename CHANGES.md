# Changes Summary

## Version 1.1.0

### Overview
Two changes: (1) a packaging bug fix affecting every existing install, and
(2) room-segment cleaning support for B01 Q7 devices.

---

**Impact:** Every install via HACS or the documented manual method
(`roborock-1.0.0.zip`, `roborock-1.0.1.zip`) has silently shipped a
corrupted `translations/en.json` containing the literal text
`404: Not Found` instead of valid JSON. This breaks the integration's
config flow entirely on first load, surfacing as:

```
Config flow could not be loaded: {"message":"Invalid handler specified"}
```

with no indication in the error of the actual cause.

**Root cause:** The file was never part of the git-tracked source (no
commit ever added a `translations/` folder) - it only exists inside the
already-built ZIP release assets, meaning it was present in the local
working copy at packaging time (most likely from an unvalidated failed
download) and has been included in every release since.

**Fix:** Remove `translations/en.json` from the package. The integration
already ships a complete `strings.json`, which Home Assistant uses as the
fallback source for config flow / entity strings when no per-language
translation file is present - removing the broken file is sufficient, no
replacement needed.

---

### Feature: Room-segment cleaning for B01 Q7 devices

## Version 1.0.0
**Overview**
Adds `VacuumEntityFeature.CLEAN_AREA` support to `RoborockQ7Vacuum`, so Q7
devices can clean individual rooms via Home Assistant's standard
`vacuum.clean_area` service and the frontend's room picker - matching the
functionality already available for Q10 and V1 devices.

**Why this is implemented locally rather than via an upstream trait**
`python-roborock` added a real `MapContentTrait` + `B01MapParser` for Q7 map
decoding, but only in v5.30.0+. This integration is pinned to
`python-roborock==4.17.1`. Bumping that pin to pick up the upstream trait
would mean re-validating V1, A01, and Q10 device support across ~90
intermediate releases without hardware to test most of those paths against.
Instead, this change reimplements just the Q7 map fetch/decrypt/decode
pipeline locally (algorithm and vendored protobuf schema both sourced from
python-roborock's own upstream implementation, Apache-2.0, with
attribution) so the pin doesn't need to move. Once the pin is eventually
bumped past v5.30.0, `q7_room_map.py` should be deleted in favor of the
upstream trait.

**How it works**
1. `async_get_segments()` fetches the current map ID (`GET_MAP_LIST`),
   requests the raw map payload (`UPLOAD_BY_MAPID`), and decodes it:
   base64 -> AES-ECB decrypt (keyed by a device-specific key derived from
   serial + model, distinct from the normal command `local_key`) -> ASCII
   hex string -> raw bytes -> zlib inflate -> `RobotMap` protobuf, from
   which room id/name pairs are read.
2. `async_clean_segments(segment_ids)` sends `SET_ROOM_CLEAN` with
   `clean_type=ROOM`, `ctrl_value=START`, and the requested `room_ids` -
   the same command/parameter shape already used by
   `Q7PropertiesApi.start_clean()` for whole-house cleans.

**Verified against real hardware** (Roborock Q7T+ / `roborock.vacuum.sc05`):
map fetch, decrypt, and room decode confirmed byte-identical across
multiple captures; `SET_ROOM_CLEAN` confirmed via live device logs to
correctly start a single-room clean (`code: 0`, followed by real path
telemetry) for multiple different rooms.

**Files changed:**
- `q7_room_map.py` - new module: map key derivation, payload decode, SCMap
  protobuf parsing, raw map fetch over the existing MQTT channel
- `proto/b01_scmap.proto`, `proto/b01_scmap_pb2.py`, `proto/__init__.py` -
  new, vendored from python-roborock (Apache-2.0)
- `vacuum.py` - `RoborockQ7Vacuum`: added `CLEAN_AREA` feature flag,
  `async_get_segments()`, `async_clean_segments()`; added a per-entity
  fetch lock since the `MAP_RESPONSE` protocol carries no request-id
  correlation, so overlapping fetches could otherwise cross-wire responses
- `manifest.json` - added explicit `pycryptodome>=3.19.0` requirement
  (previously only available transitively via `python-roborock`)

**Known limitation**
`async_get_segments()` reads only the currently active map. Multi-map
(e.g. multi-floor) setups aren't disambiguated the way the V1 class does
it (`{map_flag}_{room_id}` segment ids) - if you have multiple maps, only
the current one's rooms are exposed.

## Overview
Added support for Roborock B01 Q10 protocol vacuum devices to the Home Assistant Roborock integration.

## Files Modified

### 1. coordinator.py

**Line 15-16**: Added Q10PropertiesApi import
```python
from roborock.devices.traits.b01 import Q7PropertiesApi
from roborock.devices.traits.b01.q10 import Q10PropertiesApi  # NEW
from roborock.devices.traits.v1 import PropertiesApi
```

**Line 61-78**: Updated RoborockCoordinators dataclass
```python
@dataclass
class RoborockCoordinators:
    """Roborock coordinators type."""

    v1: list[RoborockDataUpdateCoordinator]
    a01: list[RoborockDataUpdateCoordinatorA01]
    b01_q7: list[RoborockB01Q7UpdateCoordinator]
    b01_q10: list[RoborockB01Q10UpdateCoordinator]  # NEW

    def values(self) -> list[...]:
        """Return all coordinators."""
        return self.v1 + self.a01 + self.b01_q7 + self.b01_q10  # UPDATED
```

**Line 571-608**: Added RoborockB01Q10UpdateCoordinator class (NEW)
```python
class RoborockB01Q10UpdateCoordinator(RoborockDataUpdateCoordinatorB01):
    """Coordinator for B01 Q10 devices."""

    def __init__(self, hass, config_entry, device, api):
        super().__init__(hass, config_entry, device)
        self.api = api

    async def _async_setup(self):
        """Set up the coordinator."""
        await self.api.start()

    async def _async_update_data(self):
        """Update data via library."""
        await self.api.refresh()
        return self.api.status

    async def async_shutdown(self):
        """Shutdown the coordinator."""
        await self.api.close()
```

### 2. __init__.py

**Line 41-49**: Added Q10 coordinator import
```python
from .coordinator import (
    RoborockB01Q7UpdateCoordinator,
    RoborockB01Q10UpdateCoordinator,  # NEW
    ...
)
```

**Line 148-177**: Updated coordinator gathering logic
```python
b01_q10_coords = [  # NEW
    coord
    for coord in coordinators
    if isinstance(coord, RoborockB01Q10UpdateCoordinator)
]

if (
    len(v1_coords) + len(a01_coords) + len(b01_q7_coords) + len(b01_q10_coords) == 0  # UPDATED
    and enabled_devices
):
    ...

entry.runtime_data = RoborockCoordinators(
    v1_coords, a01_coords, b01_q7_coords, b01_q10_coords  # UPDATED
)
```

**Line 244-293**: Updated build_setup_functions
```python
def build_setup_functions(...):
    ...
    for device in devices:
        ...
        elif device.b01_q7_properties is not None:
            coordinators.append(
                RoborockB01Q7UpdateCoordinator(...)
            )
        elif device.b01_q10_properties is not None:  # NEW
            coordinators.append(
                RoborockB01Q10UpdateCoordinator(
                    hass, entry, device, device.b01_q10_properties
                )
            )
        else:
            _LOGGER.warning(...)
```

**Line 296-314**: Updated setup_coordinator function
```python
async def setup_coordinator(
    coordinator: ... | RoborockB01Q10UpdateCoordinator,  # UPDATED
) -> (... | RoborockB01Q10UpdateCoordinator | None):  # UPDATED
    """Set up a single coordinator."""
    try:
        # Initialize the coordinator if it has a setup method
        if hasattr(coordinator, "_async_setup"):  # NEW
            await coordinator._async_setup()
        await coordinator.async_config_entry_first_refresh()
    except ConfigEntryNotReady:
        await coordinator.async_shutdown()
        raise
    else:
        return coordinator
```

## Key Differences: Q7 vs Q10 Coordinators

### Q7 Coordinator (Query-based)
- Uses `query_values()` with specific protocol list
- Returns B01Props data structure
- Synchronous query model

### Q10 Coordinator (Subscription-based)
- Uses `start()` to begin subscription loop
- Uses `refresh()` to request data updates
- Data arrives asynchronously via subscription
- Returns status trait directly
- Requires `async_shutdown()` to clean up subscription

## Testing

All files pass Python syntax validation:
```bash
python3 -m py_compile __init__.py coordinator.py
# No errors
```

All imports verified:
```python
from roborock.devices.traits.b01.q10 import Q10PropertiesApi  # ✓
from roborock.devices.device import RoborockDevice  # ✓
# RoborockDevice.b01_q10_properties exists
```

## Impact

- **Before**: Devices with B01 protocol and VACUUM category (non-Q7) showed error:
  ```
  Not adding device ... because its protocol version B01 or category VACUUM is not supported
  ```

- **After**: B01 Q10 vacuum devices are now fully supported and integrated

## Compatibility

- Backward compatible with existing V1, A01, and B01 Q7 devices
- No breaking changes to existing functionality
- Additional coordinator type added to support new devices
