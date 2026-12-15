# Device Manager Documentation

**`device_manager`** is a Python 3.10–3.12 library for discovering, pairing, connecting, inspecting, and automating Android devices over Android Debug Bridge (ADB).

## Key Features

- **USB & Wireless (mDNS/Zeroconf) Management:** Discover devices over USB and Android 11+ Wireless Debugging, pair via QR Code or 6-digit pairing code (sync & async), and connect by serial with automatic transport priority (**USB > active Wi-Fi TCP > mDNS Wi-Fi**).
- **4 Nested Device Views:** `connected_devices ⊆ available_devices ⊆ visible_devices`, plus `unauthorized_devices ⊆ visible_devices` (`unauthorized_devices ∩ available_devices = ∅`), with automatic `ip:port → serial` resolution.
- **Persistent `adbutils` Gateway (`AdbutilsAdbGateway`):** Reuses `adbutils` TCP sockets instead of spawning `adb` subprocesses on every call, with a `SubprocessAdbGateway` fallback for host-level commands.
- **Ultra-Fast Resident UI & Screenshot Server (`dm_ui_dump.dex`):** Bundled 5.2 KB Android `.dex` (Android 5.0+ / API 21+) delivers **~12 ms** UI hierarchy XML dumps (`info.screen_gui_xml`) and **~150 ms** JPEG screenshots (`actions.safe_screencap_bytes()` / `actions.screen_shot()`) with **zero `uiautomator2` runtime dependency**.
- **Property-based Device Model:** `DeviceInfo` exposes frequently used state as properties (`screen_state`, `screen_gui_xml`, `screen_dimensions`, `display_orientation`, `installed_apps`, `location_mode`, `actual_activity`, ...) and reserves methods for parameterized queries.
- **Polymorphic ADB Streaming:** Stream `getevent`, `logcat`, `dmesg`, `top`, `screenrecord`, or custom shell commands via `DeviceActions.start_stream(AdbStreamSpec)` over `adbutils` sockets.

## Architecture & Main Classes

```mermaid
classDiagram
    class DeviceManager {
        +DeviceConnection connector
        +AdbPairing | None adb_pair
        +connected_devices: list~str~
        +available_devices: list~str~
        +unauthorized_devices: list~str~
        +visible_devices: list~str~
        +connect_devices(*serial_numbers) list~str~
        +disconnect_devices(*serial_number) bool
        +load_connected_usb_devices() None
        +__getitem__(serial) tuple~DeviceInfo, DeviceActions~
        +get_device_info(serial) DeviceInfo | None
        +get_device_actions(serial) DeviceActions | None
        +execute_adb_command(command, ...) CompletedProcess
        +is_connected(serial) bool
        +clear() None
        +close() None
    }

    class DeviceInfo {
        +serial_number: str
        +current_comm_uri: str
        +actual_activity: str | None
        +is_screen_on: bool
        +is_device_locked: bool
        +screen_state: tuple~bool, bool~
        +screen_gui_xml: str | None
        +screen_dimensions: tuple~int, int~
        +display_orientation: str
        +installed_apps: list~str~
        +location_mode: str | None
        +is_stay_awake_enabled: bool
        +is_airplane_mode_enabled: bool
        +get_properties(extra_keys, refresh) dict
        +get_device_model(refresh) str
        +is_app_installed(package) bool
        +is_app_running(package) bool
        +get_app_path(package) str | None
        +app(package) AppInfo
        +get_all_touchscreens(refresh) dict
        +get_touchscreen_events(refresh) list~str~
        +get_touchscreen_info(refresh) TouchscreenInfo
        +get_touch_axis_ranges(event_node) tuple
    }

    class DeviceActions {
        +serial_number: str
        +current_comm_uri: str
        +CameraActions camera
        +click_by_coordinates(x, y) None
        +click_by_text(text, exact, xml_content) bool
        +swipe(x1, y1, x2, y2, time) None
        +back() None
        +home_button() None
        +recent_apps() None
        +keyevent(key) None
        +wake_up_screen() None
        +unlock_screen(fallback_swipe) None
        +keep_screen_on_and_awake(timeout_ms) None
        +safe_screencap_bytes(raw) bytes | None
        +screen_shot(image_name, destination, raw) None
        +take_screenshot_to_file(local_path) Path | None
        +start_stream(stream, timeout, pty) AdbStreamProcess
        +open_app(package, activity) None
        +start_app(package, activity, extras, stop_first) None
        +close_app(package) None
        +install_apk(apk_path, replace) None
        +uninstall_apk(package) None
        +push_file(local_path, remote_path) None
        +pull_file(remote_path, local_path) None
        +remove_file(remote_path) None
        +set_android_setting(setting_name, value, namespace) None
    }

    class DeviceConnection {
        +visible_devices() list~ServiceInfo~
        +list_adb_device_states() dict~str, str~
        +start_connection(selected_devices) list~str~
        +stop_connection(selected_devices) bool
        +is_connected(serial) bool
        +validate_connection(serial, force_reconnect, raise_on_error) bool
        +close() None
    }

    class NativeResidentUiBackend {
        +dump_xml(comm_uri) str | None
        +take_screenshot(comm_uri, fmt) bytes | None
        +save_screenshot(comm_uri, remote_path) bool
        +close(comm_uri) None
    }

    class AdbStreamProcess {
        +command: str
        +is_open: bool
        +iter_lines() Iterator~str~
        +read_chunks(chunk_size) Iterator~bytes~
        +terminate() None
        +close() None
    }

    DeviceManager "1" *-- "1" DeviceConnection : manages
    DeviceManager "1" *-- "0..*" DeviceInfo : exposes
    DeviceManager "1" *-- "0..*" DeviceActions : exposes
    DeviceInfo --> DeviceConnection : queries
    DeviceActions --> DeviceConnection : commands
    DeviceInfo --> NativeResidentUiBackend : XML dump
    DeviceActions --> NativeResidentUiBackend : JPEG/PNG capture
    DeviceActions ..> AdbStreamProcess : start_stream()
```

## Installation

Install from a GitHub Release wheel (`.whl`) or build locally with [uv](https://docs.astral.sh/uv/):

```bash
uv sync
uv build --wheel
```

Then install the generated wheel from `dist/`:

```bash
pip install dist/device_manager-*.whl
```

## Next Steps

- See [Usage](usage.md) for end-to-end workflows (discovery, inspection, input, screenshots, streaming, pairing).
- See [Base Classes](code/code_index.md) and [Connection Classes](code/connection.md) for the generated API reference.
