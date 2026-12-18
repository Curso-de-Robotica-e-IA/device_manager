import shlex
import subprocess
from pathlib import Path
from typing import Optional

from device_manager.actions.camera_actions import CameraActions
from device_manager.adb_gateway import (
    AdbGateway,
    AdbutilsAdbGateway,
    resolve_gateway,
)
from device_manager.adb_stream import AdbStreamProcess
from device_manager.base_device_component import (
    BaseDeviceComponent,
    require_connection,
)
from device_manager.connection.device_connection import DeviceConnection
from device_manager.enumerations.adb_keyevents import ADBKeyEvent
from device_manager.enumerations.adb_stream import AdbStreamSpec
from device_manager.exceptions.errors import DeviceDisconnectedError
from device_manager.ui_hierarchy import UiHierarchyBackend
from device_manager.utils.adb_parsers import (
    extract_ui_hierarchy_xml,
    find_text_bounds_center,
    parse_bool_flag,
)


class DeviceActions(BaseDeviceComponent):
    """Executes predefined ADB interaction commands on a single device."""

    def __init__(
        self,
        device_connection: DeviceConnection,
        serial_number: str,
        subprocess_check_flag: bool = False,
        gateway: AdbGateway | None = None,
        ui_backend: UiHierarchyBackend | None = None,
    ):
        super().__init__(
            device_connection=device_connection,
            serial_number=serial_number,
            subprocess_check_flag=subprocess_check_flag,
            gateway=gateway,
        )
        self._ui_backend = ui_backend
        self.camera = CameraActions(
            device_connection=self.device_connection,
            serial_number=self._serial_number,
            subprocess_check_flag=self.subprocess_check_flag,
            comm_uri=self.current_comm_uri,
            validate_connection_callback=self.validate_connection,
            gateway=self._gateway,
        )

    def validate_connection(self) -> bool:
        """Validates the connection to the device.

        Returns:
            bool: True if the connection is valid, False otherwise.
        """
        return self.device_connection.validate_connection(
            self._serial_number,
            force_reconnect=False,
        )

    @require_connection(raise_on_disconnect=True)
    def click_by_coordinates(self, x: int, y: int) -> None:
        """Simulates a tap at the provided (x, y) coordinates."""
        self._run_adb(f'input tap {x} {y}')

    @require_connection(raise_on_disconnect=True)
    def click_by_text(
        self,
        text: str,
        *,
        exact: bool = False,
        xml_content: str | None = None,
    ) -> bool:
        """Finds a UI element by text/content-desc in the screen XML and taps its center."""
        if xml_content is None:
            if self._ui_backend is not None:
                xml_content = self._ui_backend.dump_xml(self.current_comm_uri)
            if xml_content is None:
                res = self._run_adb(
                    'uiautomator dump /dev/tty', capture_output=True
                )
                xml_content = extract_ui_hierarchy_xml(res.stdout or '') or ''

        center = find_text_bounds_center(xml_content, text, exact=exact)
        if center is None:
            return False
        self._run_adb(f'input tap {center[0]} {center[1]}')
        return True

    @require_connection(raise_on_disconnect=True)
    def swipe(self, x1: int, y1: int, x2: int, y2: int, time: int) -> None:
        """Inputs a swipe gesture on the device screen."""
        self._run_adb(f'input swipe {x1} {y1} {x2} {y2} {time}')

    def _open_app_one_arg(self, package_activity: str) -> None:
        self._run_adb(f'am start -n {shlex.quote(package_activity)}')

    def _open_app_two_args(
        self,
        package_name: str,
        activity_name: str,
    ) -> None:
        self._run_adb(
            f'am start -n {shlex.quote(f"{package_name}/{activity_name}")}'
        )

    @require_connection(raise_on_disconnect=True)
    def open_app(
        self,
        package_name: str,
        activity_name: Optional[str] = None,
    ) -> None:
        """Opens an application on the device."""
        if activity_name is None:
            self._open_app_one_arg(package_name)
        else:
            self._open_app_two_args(package_name, activity_name)

    @require_connection(raise_on_disconnect=True)
    def close_app(self, package_name: str) -> None:
        """Closes an application on the device using the provided package name."""
        self._run_adb(f'am force-stop {shlex.quote(package_name)}')

    @require_connection(raise_on_disconnect=True)
    def install_apk(
        self,
        apk_path: str,
        replace: bool = False,
    ) -> None:
        """Installs an APK file on the device."""
        path = Path(apk_path)
        if not path.exists():
            raise FileNotFoundError(f'File not found: {apk_path}')

        apk_file_path = shlex.quote(path.resolve().as_posix())
        command = (
            f'install -r -g {apk_file_path}'
            if replace
            else f'install {apk_file_path}'
        )
        self._run_adb(command, shell=False)

    @require_connection(raise_on_disconnect=True)
    def uninstall_apk(self, package_name: str) -> None:
        """Uninstalls an APK from the device."""
        self._run_adb(f'pm uninstall --user 0 {shlex.quote(package_name)}')

    @require_connection(raise_on_disconnect=True)
    def turn_on_screen(self) -> None:
        """Executes `keyevent KEYCODE_POWER`."""
        self._run_adb(f'input keyevent {ADBKeyEvent.KEYCODE_POWER.value}')

    @require_connection(raise_on_disconnect=True)
    def unlock_screen(self, fallback_swipe: bool = True) -> None:
        """Unlocks the screen using `KEYCODE_MENU`, with swipe fallback if still locked."""
        self._run_adb(f'input keyevent {ADBKeyEvent.KEYCODE_MENU.value}')
        if not fallback_swipe:
            return
        res = self._run_adb('dumpsys deviceidle', capture_output=True)
        try:
            still_locked = parse_bool_flag(res.stdout or '', 'mScreenLocked')
        except ValueError:
            still_locked = False
        if still_locked:
            self._run_adb('wm dismiss-keyguard')
            self._run_adb('input swipe 500 1800 500 400 300')

    def turn_on_and_unlock_screen(self) -> None:
        """Turns on and unlocks the device screen."""
        self.turn_on_screen()
        self.unlock_screen()

    @require_connection(raise_on_disconnect=True)
    def home_button(self) -> None:
        """Executes `keyevent KEYCODE_HOME`."""
        self._run_adb(f'input keyevent {ADBKeyEvent.KEYCODE_HOME.value}')

    @require_connection(raise_on_disconnect=True)
    def screen_shot(
        self,
        image_name: str = 'screen',
        destination: str = '/sdcard',
        *,
        raw: bool = False,
    ) -> None:
        """Takes a screenshot of the device screen and saves it on the device.

        When ``raw=False`` (default), saves a fast JPEG via the resident
        backend (~150 ms) when available, falling back to ``screencap -p``.
        When ``raw=True``, saves a lossless PNG via ``screencap -p``.
        """
        if (
            not raw
            and self._ui_backend is not None
            and hasattr(self._ui_backend, 'save_screenshot')
        ):
            if self._ui_backend.save_screenshot(
                self.current_comm_uri,
                f'{destination}/{image_name}.jpg',
            ):
                return
        self._run_adb(
            f'screencap -p {shlex.quote(f"{destination}/{image_name}.png")}'
        )

    @require_connection(raise_on_disconnect=True)
    def remove_file(self, remote_path: Path) -> None:
        """Removes a file from the device."""
        self._run_adb(f'rm {shlex.quote(str(remote_path))}')

    def safe_screencap_bytes(self, *, raw: bool = False) -> bytes | None:
        """Takes a screenshot and returns image bytes in memory.

        Args:
            raw: When ``False`` (default), returns fast JPEG bytes via the
                resident backend (~150 ms). When ``True``, returns lossless PNG
                bytes.
        """
        if self._ui_backend is not None and hasattr(
            self._ui_backend, 'take_screenshot'
        ):
            fmt = 'png' if raw else 'jpeg'
            img_bytes: bytes | None = self._ui_backend.take_screenshot(
                self.current_comm_uri, fmt=fmt
            )
            if img_bytes:
                return img_bytes

        gateway = resolve_gateway(self._gateway, subprocess.run)
        cmd = [
            'adb',
            '-s',
            self.current_comm_uri,
            'exec-out',
            'screencap',
            '-p',
        ]
        result = gateway.run(
            cmd,
            capture_output=True,
            check=self.subprocess_check_flag,
        )
        if result.returncode != 0 or not result.stdout:
            if not self.validate_connection():
                raise DeviceDisconnectedError('Device not connected')
            result = gateway.run(
                cmd,
                capture_output=True,
                check=self.subprocess_check_flag,
            )
            if result.returncode != 0 or not result.stdout:
                return None

        return result.stdout

    @require_connection(raise_on_disconnect=True)
    def push_file(
        self,
        local_path: str,
        remote_path: str,
    ) -> None:
        """Pushes a file from the local machine to the device."""
        self._run_adb(
            f'push {shlex.quote(str(local_path))} {shlex.quote(str(remote_path))}',
            shell=False,
        )

    @require_connection(raise_on_disconnect=True)
    def pull_file(
        self,
        remote_path: Path,
        local_path: Path,
    ) -> None:
        """Pulls a file from the device to the local machine."""
        self._run_adb(
            f'pull {shlex.quote(str(remote_path))} {shlex.quote(str(local_path))}',
            shell=False,
        )

    @require_connection(raise_on_disconnect=True)
    def back(self) -> None:
        """Executes `keyevent KEYCODE_BACK`."""
        self._run_adb(f'input keyevent {ADBKeyEvent.KEYCODE_BACK.value}')

    @require_connection(raise_on_disconnect=True)
    def recent_apps(self) -> None:
        """Executes `keyevent KEYCODE_APP_SWITCH` (Recents button)."""
        self._run_adb(
            f'input keyevent {ADBKeyEvent.KEYCODE_APP_SWITCH.value}',
        )

    @require_connection(raise_on_disconnect=True)
    def keyevent(self, key: ADBKeyEvent | str | int) -> None:
        """Sends an Android keyevent to the device.

        Args:
            key: An `ADBKeyEvent` enum member, a keycode name (e.g.
                `'KEYCODE_POWER'`), or a numeric keycode (e.g. `26`).
        """
        if isinstance(key, ADBKeyEvent):
            keycode = key.value
        elif isinstance(key, bool) or not isinstance(key, (str, int)):
            raise TypeError(
                'key must be an ADBKeyEvent, str, or int.',
            )
        else:
            keycode = str(key).strip()
            if not keycode:
                raise ValueError('key must not be empty.')
        self._run_adb(f'input keyevent {shlex.quote(keycode)}')

    @require_connection(raise_on_disconnect=True)
    def set_location_mode(self, mode: str) -> None:
        """Sets the location mode on the device."""
        if mode not in {'0', '1', '2', '3'}:
            raise ValueError(
                "Invalid mode. Valid values are '0', '1', '2', '3'."
            )
        self._run_adb(f'settings put secure location_mode {mode}')

    @require_connection(raise_on_disconnect=True)
    def set_stay_awake(self, enabled: bool) -> None:
        """Sets the Stay Awake developer option on the device."""
        value = '3' if enabled else '0'
        self._run_adb(f'settings put global stay_on_while_plugged_in {value}')

    @require_connection(raise_on_disconnect=True)
    def set_air_plane_mode(self, enabled: bool) -> None:
        """Enables or disables airplane mode on the device."""
        action = 'enable' if enabled else 'disable'
        self._run_adb(f'cmd connectivity airplane-mode {action}')

    @require_connection(raise_on_disconnect=True)
    def set_accelerometer_rotation(self, enable: bool) -> None:
        """Enables or disables accelerometer-based screen rotation."""
        rotation_value = 1 if enable else 0
        self._run_adb(
            f'settings put system accelerometer_rotation {rotation_value}'
        )

    @require_connection(raise_on_disconnect=True)
    def set_android_setting(
        self,
        setting_name: str,
        value: str,
        namespace: str = 'system',
    ) -> None:
        """Sets an arbitrary Android setting via `settings put <namespace> <name> <value>`."""
        self._run_adb(
            f'settings put {shlex.quote(namespace)} '
            f'{shlex.quote(setting_name)} {shlex.quote(value)}'
        )

    @require_connection(raise_on_disconnect=True)
    def start_app(
        self,
        package_name: str,
        activity: str,
        *,
        extras: dict[str, object] | None = None,
        stop_first: bool = False,
    ) -> None:
        """Starts an Android activity with optional `-S` flag and typed Intent extras."""
        parts = ['am', 'start']
        if stop_first:
            parts.append('-S')
        parts.extend(['-n', f'{package_name}/{activity}'])
        if extras:
            for key, val in extras.items():
                if isinstance(val, bool):
                    parts.extend(['--ez', key, str(val).lower()])
                elif isinstance(val, int):
                    parts.extend(['--ei', key, str(val)])
                elif isinstance(val, float):
                    parts.extend(['--ef', key, str(val)])
                else:
                    parts.extend(['--es', key, str(val)])
        self._run_adb(shlex.join(parts))

    @require_connection(raise_on_disconnect=True)
    def wake_up_screen(self) -> None:
        """Idempotently wakes up the screen using KEYCODE_WAKEUP (224) + dismiss-keyguard."""
        self._run_adb('input keyevent 224')
        self._run_adb('wm dismiss-keyguard')

    @require_connection(raise_on_disconnect=True)
    def keep_screen_on_and_awake(self, timeout_ms: int = 1800000) -> None:
        """Configures stay-on, screen timeout, and wakes the display."""
        self._run_adb('svc power stayon true')
        self._run_adb('settings put global stay_on_while_plugged_in 7')
        self._run_adb(f'settings put system screen_off_timeout {timeout_ms}')
        self._run_adb('input keyevent 224')
        self._run_adb('wm dismiss-keyguard')

    def take_screenshot_to_file(
        self,
        local_path: str | Path,
        *,
        raw: bool = False,
    ) -> Path | None:
        """Captures screenshot bytes in memory and writes them to `local_path`.

        When ``raw=False`` (default), writes fast JPEG bytes. When ``raw=True``,
        writes lossless PNG bytes.
        """
        img_bytes = self.safe_screencap_bytes(raw=raw)
        if not img_bytes:
            return None
        dest = Path(local_path).resolve()
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(img_bytes)
        return dest

    def start_getevent_process(self) -> subprocess.Popen[str]:
        """Starts a streaming `adb -s <uri> shell -tt getevent` subprocess."""
        return subprocess.Popen(
            ['adb', '-s', self.current_comm_uri, 'shell', '-tt', 'getevent'],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            bufsize=1,
        )

    @require_connection(
        raise_on_disconnect=True,
        error_message='Device connection is not valid. Cannot start ADB stream.',
    )
    def start_stream(
        self,
        stream: AdbStreamSpec,
        *,
        timeout: float | None = None,
        pty: bool | None = None,
    ) -> AdbStreamProcess:
        """Start a generic ADB shell streaming session via `adbutils`.

        Accepts any object implementing `AdbStreamSpec` (e.g., an
        `AdbStreamCommand` preset, `AdbStreamCommand.LOGCAT.with_args(...)`,
        `CustomAdbStream(...)`, or a user-defined spec).
        """
        if not isinstance(stream, AdbStreamSpec):
            raise TypeError('stream must implement AdbStreamSpec.')

        use_pty = pty if pty is not None else getattr(stream, 'use_pty', False)
        gateway = (
            self._gateway
            if isinstance(self._gateway, AdbutilsAdbGateway)
            else AdbutilsAdbGateway()
        )
        return gateway.open_stream(
            serial=self.current_comm_uri,
            command=stream.build_command(),
            timeout=timeout,
            encoding=stream.default_encoding,
            pty=use_pty,
        )
