# Device Manager

[![Python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12-blue)](https://www.python.org/)
[![Version](https://img.shields.io/badge/version-2.0.0-informational)](pyproject.toml)
[![License: AGPL v3](https://img.shields.io/badge/license-AGPL--3.0-green)](pyproject.toml)

**Python library for pairing, connecting, inspecting, and automating Android devices over USB and wireless ADB.**

> **Status:** `v2.0.0` — actively maintained. Distributed as wheel releases and source (not yet published on PyPI).

## Table of Contents

- [Why `device_manager`?](#why-device_manager)
- [Requirements](#requirements)
- [Installation](#installation)
- [Quickstart & Examples](#quickstart--examples)
  - [1. Discover & Connect Devices](#1-discover--connect-devices)
  - [2. Inspect Device Info & UI Hierarchy](#2-inspect-device-info--ui-hierarchy)
  - [3. Screen Interaction & App Control](#3-screen-interaction--app-control)
  - [4. Fast Screenshots (JPEG & PNG)](#4-fast-screenshots-jpeg--png)
  - [5. Live ADB Streaming](#5-live-adb-streaming)
  - [6. Background Logcat Monitoring (Threads)](#6-background-logcat-monitoring-threads)
  - [7. Wireless ADB Pairing](#7-wireless-adb-pairing)
- [Core Concepts](#core-concepts)
- [AI Agent Skills](#ai-agent-skills)
- [Development & Testing](#development--testing)
- [Documentation](#documentation)
- [License](#license)

---

## Why `device_manager`?

Most Python ADB scripts shell out to `adb` subprocesses for every action, which makes UI hierarchy dumps take 2–3 seconds and leaves USB/Wi-Fi state management up to the caller. `device_manager` solves this with:

- **Resident on-device UI & screenshot server (`dm_ui_dump.dex`):** Bundled 5.2 KB `.dex` server that keeps a single `UiAutomation` session alive on Android (API 21+), cutting UI XML dumps from ~2.4 s to ~8–12 ms and JPEG screenshots to ~150 ms in real-device benchmarks ([`benchmark_report.md`](benchmark_report.md)).
- **Deterministic device discovery & USB > Wi-Fi priority:** Automatically resolves `ip:port` endpoints to hardware serials (`ro.serialno`), prioritizes USB over active Wi-Fi TCP and mDNS, and upgrades Wi-Fi entries to USB when `connect_devices()` or `load_connected_usb_devices()` is called.
- **Clear device visibility model:** Exposes four nested properties (`connected_devices ⊆ available_devices ⊆ visible_devices`, plus `unauthorized_devices`) so callers never confuse physical visibility with active sessions.
- **Polymorphic ADB streaming:** Non-blocking streaming for `logcat`, `getevent`, `dmesg`, `top`, `screenrecord`, or custom shell commands via `AdbStreamProcess` backed by `adbutils`.
- **Wireless ADB pairing:** Built-in mDNS/Zeroconf discovery and QR-code / pairing-code flows for Android 11+ wireless debugging.

---

## Requirements

- **Python:** `>=3.10, <3.13`
- **Android Platform-Tools (ADB):** `adb` available on `PATH` ([Android Developers Platform-Tools](https://developer.android.com/tools/releases/platform-tools))
  - Verified against **Android Debug Bridge `1.0.41`** and **SDK `35.0.2`**
- **Target Android device:** Android 5.0+ (API 21+) for the bundled resident UI/screenshot server (`dm_ui_dump.dex`)

---

## Installation

### From a GitHub Release wheel (recommended)

Download the `.whl` asset from the [GitHub Releases](../../releases) page and install it with `pip`:

```bash
pip install device_manager-2.0.0-py3-none-any.whl
```

### From source with Poetry

```bash
git clone https://github.com/Curso-de-Robotica-e-IA/device_manager.git
cd device_manager
poetry install
```

To build a wheel locally:

```bash
poetry build -f wheel
pip install dist/device_manager-*.whl
```

---

## Quickstart & Examples

### 1. Discover & Connect Devices

```python
from device_manager import DeviceManager

with DeviceManager() as dm:
    print("Available:", dm.available_devices)
    dm.connect_devices(*dm.available_devices)

    info, actions = dm[dm.connected_devices[0]]
    print("Connected to:", info.get_device_model())
```

### 2. Wireless ADB Pairing

```python
from device_manager import AdbPairing

pairing = AdbPairing()
paired = pairing.pair_device_with_paring_code("192.168.1.42:37123", "482910")
print("Paired:", paired)
```


### 3. Inspect Device Info & UI Hierarchy

```python
with DeviceManager() as dm:
    dm.connect_devices(*dm.available_devices)
    info, _ = dm[dm.connected_devices[0]]

    print(info.get_properties())         # serial_number, brand, model, android_version
    print(info.get_screen_dimensions())  # (width, height)
    print(info.get_screen_state())       # (is_screen_on, is_device_locked)

    # ~8–12 ms UI hierarchy XML via resident dm_ui_dump.dex (Android API 21+)
    xml = info.get_screen_gui_xml()
```

### 4. Screen Interaction & App Control

```python
with DeviceManager() as dm:
    dm.connect_devices(*dm.available_devices)
    _, actions = dm[dm.connected_devices[0]]

    actions.wake_up_screen()
    actions.click_by_coordinates(500, 1000)
    actions.click_by_text("Allow", exact=True)
    actions.swipe(500, 1500, 500, 400, time=300)

    actions.open_app("com.android.settings/.Settings")
    actions.close_app("com.android.settings/.Settings")
```

### 5. Fast Screenshots (JPEG & PNG)

```python
with DeviceManager() as dm:
    dm.connect_devices(*dm.available_devices)
    _, actions = dm[dm.connected_devices[0]]

    # In-memory bytes: JPEG by default (~150 ms), lossless PNG with raw=True
    jpeg_bytes = actions.safe_screencap_bytes()
    png_bytes = actions.safe_screencap_bytes(raw=True)

    # Save directly on device (/sdcard/screen.jpg or .png) or locally
    actions.screen_shot("screen", "/sdcard")
    actions.take_screenshot_to_file("screenshot.jpg")
```

### 6. Live ADB Streaming

```python
from device_manager import DeviceManager
from device_manager.enumerations import AdbStreamCommand, CustomAdbStream

with DeviceManager() as dm:
    dm.connect_devices(*dm.available_devices)
    _, actions = dm[dm.connected_devices[0]]

    with actions.start_stream(AdbStreamCommand.LOGCAT.with_args("-v", "time")) as stream:
        for line in stream.iter_lines():
            print(line)
            break

    with actions.start_stream(CustomAdbStream("dumpsys battery")) as stream:
        for line in stream.iter_lines():
            print(line)
```

### 7. Background Logcat Monitoring (Threads)

Run one thread to read `logcat` into a queue and another to print/process the lines while you interact with the device:

```python
import queue
import threading
import time
from device_manager import DeviceManager
from device_manager.enumerations import AdbStreamCommand

logs: queue.Queue[str | None] = queue.Queue()

def reader(stream) -> None:
    for line in stream.iter_lines():
        logs.put(line)
    logs.put(None)

def printer() -> None:
    while (line := logs.get()) is not None:
        print("[LOGCAT]", line)

with DeviceManager() as dm:
    dm.connect_devices(*dm.available_devices)
    _, actions = dm[dm.connected_devices[0]]

    with actions.start_stream(AdbStreamCommand.LOGCAT.with_args("-v", "time", "*:E")) as stream:
        threading.Thread(target=reader, args=(stream,), daemon=True).start()
        threading.Thread(target=printer, daemon=True).start()

        actions.open_app("com.android.settings/.Settings")
        time.sleep(3)
        stream.terminate()
```
---

## Core Concepts

### Device Visibility in `DeviceManager`

`DeviceManager` separates what ADB can see from what your code is actively managing (`connected_devices ⊆ available_devices ⊆ visible_devices`, with `unauthorized_devices ⊆ visible_devices` and `unauthorized_devices ∩ available_devices = ∅`):

![DeviceManager Device Visibility Model](docs/assets/device-visibility.svg)

| Property | Meaning | Relationship |
| :--- | :--- | :--- |
| `visible_devices` | Every device reported by ADB (`device` + `unauthorized`) and mDNS | Superset |
| `unauthorized_devices` | Devices visible to ADB awaiting USB debugging authorization | `⊆ visible_devices`, disjoint from `available_devices` |
| `available_devices` | Authorized devices ready to connect (USB, active Wi-Fi TCP, mDNS) | `⊆ visible_devices` |
| `connected_devices` | Devices explicitly registered via `connect_devices()` or `load_connected_usb_devices()` | `⊆ available_devices` |

### Architecture & Main Classes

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
        +get_properties(extra_keys, refresh) dict
        +get_device_model(refresh) str
        +get_screen_dimensions(refresh) tuple~int, int~
        +get_display_orientation() str
        +get_screen_state() tuple~bool, bool~
        +get_screen_gui_xml() str | None
        +is_screen_on() bool
        +is_device_locked() bool
        +actual_activity() str | None
        +list_installed_all_apps() list~str~
        +is_app_installed(package) bool
        +is_app_running(package) bool
        +get_touchscreen_info(refresh) TouchscreenInfo
    }

    class DeviceActions {
        +serial_number: str
        +current_comm_uri: str
        +click_by_coordinates(x, y) None
        +click_by_text(text, exact, xml_content) bool
        +swipe(x1, y1, x2, y2, time) None
        +back() None
        +home_button() None
        +safe_screencap_bytes(raw) bytes | None
        +screen_shot(image_name, destination, raw) None
        +take_screenshot_to_file(local_path) Path | None
        +start_stream(stream, timeout) AdbStreamProcess
        +open_app(package, activity) None
        +start_app(package, activity, extras, stop_first) None
        +close_app(package) None
        +install_apk(apk_path, replace) None
        +uninstall_apk(package) None
        +push_file(local_path, remote_path) None
        +pull_file(remote_path, local_path) None
    }

    class DeviceConnection {
        +visible_devices() list~ServiceInfo~
        +list_adb_device_states() dict~str, str~
        +start_connection(selected_devices) list~str~
        +stop_connection(selected_devices) bool
        +is_connected(serial) bool
        +validate_connection(serial) bool
        +close() None
    }

    class NativeResidentUiBackend {
        +dump_ui_xml(uri) str | None
        +screencap_bytes(uri, raw) bytes | None
        +screencap_file(uri, remote_path) bool
        +close() None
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

### Main Components

- **`DeviceManager`** (`device_manager.manager`): Orchestrates discovery, USB/Wi-Fi connection priority, and per-device `DeviceInfo`/`DeviceActions` lifecycle.
- **`DeviceInfo`** (`device_manager.device_info`): Reads device properties, display metrics, installed packages, and fast UI hierarchy XML via `NativeResidentUiBackend`.
- **`DeviceActions`** (`device_manager.device_actions`): Sends input events (`click_by_coordinates`, `click_by_text`, `swipe`, `back`, `home_button`), captures screenshots (`safe_screencap_bytes`, `screen_shot`, `take_screenshot_to_file`), manages apps/files, and opens live streams (`start_stream`).
- **`AdbStreamProcess`** (`device_manager.adb_stream`): Context-managed stream wrapper (`iter_lines()`, `read_chunks()`, `close()`, `terminate()`).

---

## AI Agent Skills

This repository ships installable skills under [`skills/`](skills/) for AI coding agents (`device-manager-usage`, `device-manager-connection`, and `device-manager-streaming`):

```bash
npx skills add Curso-de-Robotica-e-IA/device_manager
```

---

## Development & Testing

Install development dependencies (includes `pytest`, `pytest-cov`, `ruff`, `mutmut`):

```bash
poetry install --with dev
```

Run the unit test suite (no physical Android device required):

```bash
poetry run pytest -m "not device"
```

Run real-device integration & latency benchmarks (requires a connected Android device):

```bash
poetry run pytest -m device --device
```

Lint and format with Ruff:

```bash
poetry run ruff check .
poetry run ruff format --check .
```

---

## Documentation

Full API reference and guides live in [`docs/`](docs/) and are built with MkDocs Material:

```bash
poetry install --with doc
poetry run mkdocs serve
```

Open `http://127.0.0.1:8000` in your browser.

---

## License

Licensed under the **GNU Affero General Public License v3.0 (AGPL-3.0)**. See [`pyproject.toml`](pyproject.toml) for package metadata.
