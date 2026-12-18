import subprocess

from device_manager.adb_gateway import AdbGateway, resolve_gateway
from device_manager.connection.utils.connection_type import ConnectionType
from device_manager.connection.utils.service_info import ServiceInfo
from device_manager.utils.adb_parsers import parse_adb_devices


class UsbDeviceScanner:
    def __init__(
        self,
        subprocess_check_flag: bool,
        gateway: AdbGateway | None = None,
    ) -> None:
        self.__subprocess_check_flag = subprocess_check_flag
        self._gateway = gateway

    def _adb_devices(self) -> str:
        gateway = resolve_gateway(self._gateway, subprocess.run)
        return gateway.run(
            ['adb', 'devices'],
            capture_output=True,
            text=True,
            check=self.__subprocess_check_flag,
        ).stdout

    def list_all_devices(self) -> dict[str, str]:
        return {
            serial: status
            for serial, status in parse_adb_devices(
                self._adb_devices()
            ).items()
            if ':' not in serial
        }

    def validate_connection(
        self,
        serial_number: str,
        devices_connected: str | None = None,
    ) -> bool:
        """Check if the device is connected to the host.

        Args:
            serial_number (str): The serial number of the device to check.

        Returns:
            bool: True if the device is connected, False otherwise.
        """
        if devices_connected is None:
            devices_connected = self._adb_devices()

        substr = f'{serial_number}\tdevice'

        result = False
        if substr in devices_connected:
            result = True
        return result

    def list_connected_devices(self) -> list[ServiceInfo]:
        """
        This method checks for devices connected and authorized via USB and
        returns a list of their serial numbers.

        Returns:
            List[str]: A list of serial numbers of devices connected via USB.
        """
        return [
            ServiceInfo(
                serial_number=serial,
                ip='',
                port=0,
                connection=ConnectionType.USB,
            )
            for serial, status in self.list_all_devices().items()
            if status == 'device'
        ]

    def check_authorization(self, serial_number: str) -> bool:
        """
        This method checks if the device with the given serial number is
        authorized for ADB communication.

        Args:
            serial_number (str): The serial number of the device to check.

        Returns:
            bool: True if the device is authorized, False otherwise.
        """
        return (
            parse_adb_devices(self._adb_devices()).get(serial_number)
            == 'device'
        )
