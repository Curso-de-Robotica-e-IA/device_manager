# Usage

The library is centered around `DeviceManager`, which manages per-device `DeviceInfo` and `DeviceActions` instances, backed by `DeviceConnection`, `AdbPairing`, `AdbConnectionDiscovery`, and `NativeResidentUiBackend`.

## Using `DeviceManager`

`DeviceManager` starts with `connected_devices == []` and exposes 4 nested device properties:

- **`connected_devices`**: devices registered and ready to use via `dm[serial]`.
- **`available_devices`**: `connected_devices` union all authorized (`device`) USB and Wi-Fi devices in `adb devices`, automatically resolved to serial numbers.
- **`unauthorized_devices`**: devices reported as `unauthorized` in `adb devices` (never included in `connected_devices` or `available_devices`).
- **`visible_devices`**: `available_devices` union `unauthorized_devices` union Wi-Fi devices discovered via mDNS.

![DeviceManager Device Visibility Model](assets/device-visibility.svg)

```python title='Basic Usage' linenums='1'
from device_manager import DeviceManager
from device_manager.adb_gateway import AdbutilsAdbGateway
from device_manager.connection.device_connection import DeviceConnection

# Reuse persistent adbutils TCP sockets instead of spawning adb subprocesses
connector = DeviceConnection(gateway=AdbutilsAdbGateway())

with DeviceManager(connector=connector) as manager:
    print('Available:', manager.available_devices)
    print('Unauthorized:', manager.unauthorized_devices)
    print('Visible:', manager.visible_devices)

    # Connect by serial — prioritizes USB > active Wi-Fi (ip:5555) > mDNS Wi-Fi
    manager.connect_devices(*manager.available_devices)

    # Iterate over connected devices (yields DeviceObjects NamedTuple)
    for device in manager:
        serial = device.serial_number
        info = device.device_info
        actions = device.device_actions
        print(serial, info.get_device_model())

    # Direct lookup by serial returns (DeviceInfo, DeviceActions)
    info, actions = manager[manager.connected_devices[0]]
```

For a shared singleton instance across modules, use `get_device_manager()` and `reset_device_manager()`:

```python
from device_manager import get_device_manager, reset_device_manager

dm = get_device_manager()
```

## Inspecting Device State (`DeviceInfo`)

`DeviceInfo` exposes frequently used state as **properties**. Methods are reserved for queries that accept parameters (extra keys, `refresh`, event nodes).

```python title='Device Info & Properties' linenums='1'
info, _ = manager[manager.connected_devices[0]]

print(info.get_properties())         # serial_number, brand, model, android_version
print(info.screen_dimensions)        # (width, height), cached after first read
print(info.display_orientation)      # 'Portrait' | 'Landscape' | ...
print(info.screen_state)             # (is_screen_on, is_device_locked)
print(info.actual_activity)          # top resumed activity or None
print(info.installed_apps)           # installed package names
print(info.location_mode)            # 'Off' | 'Sensors Only' | 'Battery Saving' | 'High Accuracy'
```

| Property | Returns |
| :--- | :--- |
| `serial_number` | Device serial number |
| `current_comm_uri` | Resolved ADB endpoint (serial or `ip:port`) |
| `actual_activity` | Top resumed activity (`str \| None`) |
| `is_screen_on` | `bool` |
| `is_device_locked` | `bool` |
| `screen_state` | `(is_screen_on, is_device_locked)` from one `dumpsys deviceidle` call |
| `screen_gui_xml` | UI hierarchy XML via `dm_ui_dump.dex` (`str \| None`) |
| `screen_dimensions` | `(width, height)` |
| `display_orientation` | `'Portrait'`, `'Landscape'`, `'Reverse Portrait'`, `'Reverse Landscape'` |
| `installed_apps` | `list[str]` of package names |
| `location_mode` | `'Off'`, `'Sensors Only'`, `'Battery Saving'`, `'High Accuracy'` or `None` |
| `is_stay_awake_enabled` | `bool` |
| `is_airplane_mode_enabled` | `bool` |

Parameterized queries remain methods:

```python title='Device Info Methods' linenums='1'
# Static metadata (cached on the instance; pass refresh=True to bypass cache)
props = info.get_properties(extra_keys=['ro.custom.key'], refresh=True)
model = info.get_device_model(refresh=False)

# App checks
if info.is_app_installed('com.example.app') and not info.is_app_running('com.example.app'):
    apk_path = info.get_app_path('com.example.app')

# Touchscreen hardware discovery (for raw input / robotic touch calibration)
touchscreens = info.get_all_touchscreens()       # dict[node_name, TouchscreenInfo]
primary_ts = info.get_touchscreen_info()         # TouchscreenInfo(node, name, x_range, y_range)
x_range, y_range = info.get_touch_axis_ranges()  # or pass event_node='/dev/input/event2'
```

## Fast UI XML & Screenshots (`dm_ui_dump.dex`)

`DeviceInfo.screen_gui_xml`, `DeviceActions.safe_screencap_bytes()`, and `DeviceActions.screen_shot()` use the bundled resident `dm_ui_dump.dex` server (Android 5.0+ / API 21+) by default:

```python title='UI Hierarchy XML' linenums='1'
# ~8–12 ms UI hierarchy XML dump (raises UnsupportedAndroidVersionError on API < 21)
xml = info.screen_gui_xml
```

```python title='Screenshots (In-Memory & File)' linenums='1'
# In-memory screenshots: fast JPEG (~150 ms) by default, lossless PNG with raw=True
jpeg_bytes = actions.safe_screencap_bytes()
png_bytes = actions.safe_screencap_bytes(raw=True)

# On-device screenshots: /sdcard/screen.jpg (~150 ms) or /sdcard/screen.png (raw=True)
actions.screen_shot('screen', '/sdcard')
actions.screen_shot('screen', '/sdcard', raw=True)

# Save directly to a local file
actions.take_screenshot_to_file('screenshot.jpg')
```

## Screen Interaction & App Lifecycle (`DeviceActions`)

```python title='Touch & Navigation' linenums='1'
_, actions = manager[manager.connected_devices[0]]

# Wake and unlock reliably (KEYCODE_WAKEUP + dismiss-keyguard, swipe fallback)
actions.wake_up_screen()
actions.unlock_screen(fallback_swipe=True)

actions.click_by_coordinates(500, 1000)
actions.click_by_text('Allow', exact=True)
actions.swipe(500, 1500, 500, 400, time=300)
actions.back()
actions.home_button()
actions.recent_apps()
actions.keyevent('KEYCODE_POWER')
```

```python title='App Management' linenums='1'
actions.open_app('com.android.settings/.Settings')
actions.start_app(
    'com.example.app',
    '.MainActivity',
    extras={'debug': True, 'retries': 3, 'threshold': 0.5, 'user': 'qa'},
    stop_first=True,
)
actions.close_app('com.example.app')
```

## Settings, Camera & Files (`DeviceActions`)

```python title='Device Settings' linenums='1'
actions.set_android_setting('screen_brightness', '128', namespace='system')
actions.set_accelerometer_rotation(False)
actions.set_location_mode('3')
actions.set_stay_awake(True)
actions.set_air_plane_mode(False)
```

```python title='Camera' linenums='1'
cam = actions.camera
cam.open()                        # STILL_IMAGE_CAMERA intent
cam.take_picture()                # KEYCODE_ENTER
cam.pull_pictures('./shots', amount=1)
cam.pull_picture_by_name('IMG_001.jpg', './shots')  # remote path is normalized to POSIX
cam.clear_pictures()              # default: '/sdcard/DCIM/Camera/*'
cam.close()
```

> `pull_picture_by_name()` accepts `source` as `str` or `Path` and always builds the on-device path as POSIX, so it works correctly when the host runs Windows.

```python title='Files' linenums='1'
actions.push_file('local.apk', '/sdcard/Download/local.apk')
actions.pull_file('/sdcard/Download/report.txt', 'report.txt')
actions.remove_file('/sdcard/Download/report.txt')
```

## Polymorphic ADB Streaming (`adbutils`)

Use `DeviceActions.start_stream()` to stream live output without spawning `subprocess.Popen`:

```python
from device_manager.enumerations.adb_stream import (
    AdbStreamCommand,
    CustomAdbStream,
)

# Preset with extra CLI arguments
with actions.start_stream(AdbStreamCommand.LOGCAT.with_args('*:E', '-v', 'time')) as stream:
    for line in stream.iter_lines():
        print(line)
        if 'FATAL' in line:
            stream.terminate()

# Custom shell command
with actions.start_stream(CustomAdbStream('dumpsys battery')) as stream:
    for line in stream.iter_lines():
        print(line)
```

## Pairing a Device (Wireless Debugging)

=== "AdbPairing Context Manager (Sync)"

    ```python title='QR Code Pairing' linenums='1'
    from device_manager import AdbPairing
    from device_manager.cli.qrcode_viewer import show_qr_window

    pair_server = AdbPairing()
    with pair_server.pair() as qrcode_string:
        show_qr_window(pair_server.qrcode_image)
    ```

=== "Manual 6-Digit Pairing Code"

    ```python title='Pairing Code' linenums='1'
    from device_manager import AdbPairing

    pair_server = AdbPairing()
    success = pair_server.pair_device_with_paring_code('192.168.1.42:37123', '482910')
    ```

=== "AsyncAdbPairing (Asyncio)"

    ```python title='Async Pairing' linenums='1'
    from device_manager.asyncio_dm.async_adb_pairing import AsyncAdbPairing

    pair_server = AsyncAdbPairing()
    async with pair_server.pair() as qrcode_string:
        print(qrcode_string)
    ```

## Sending Raw ADB Commands

```python title='execute_adb_command' linenums='1'
# Runs on all connected_devices (shell=True by default)
manager.execute_adb_command('input keyevent 3')

# Runs on specific serials (pass shell=False for host-level commands like pull/push/install)
manager.execute_adb_command(
    'pm list packages',
    comm_uris=['serial_number_1'],
    shell=True,
    capture_output=True,
)
```

> **Warning — `shell` defaults differ:** `DeviceManager.execute_adb_command()` defaults to `shell=True`, while `device_manager.adb_executor.execute_adb_command()` defaults to `shell=False`. Extra `**kwargs` are appended as CLI tokens, not `subprocess.run` options.
