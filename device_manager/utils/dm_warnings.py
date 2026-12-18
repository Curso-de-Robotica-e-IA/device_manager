import logging
import subprocess

from device_manager.exceptions import (
    DependencyNotFoundError,
    DependencyVersionError,
)

logger = logging.getLogger(__name__)

ADB_VERSION = '1.0.41'
SDK_VERSION = '35.0.2'


def _check_version_part(
    component: str,
    level: str,
    curr_part: int,
    req_part: int,
    recommended: str,
) -> None:
    if curr_part < req_part:
        raise DependencyVersionError(
            f'{level} {component} version is not supported.',
        )
    if curr_part > req_part:
        logger.warning(
            'Your current %s %s version might not work as intended. '
            'Recommended: %s',
            level,
            component,
            recommended,
        )


def check_adb_dependencies_version(
    adb_version: str = ADB_VERSION,
    sdk_version: str = SDK_VERSION,
) -> None:
    try:
        output = subprocess.run(
            args=['adb', 'version'],
            capture_output=True,
            check=True,
            text=True,
        ).stdout.splitlines()

        adb_line, sdk_line, *_ = output
        curr_adb = adb_line.lower().split('version', 1)[1].strip().split('.')
        curr_sdk = sdk_line.lower().split('version', 1)[1].strip().split('.')
        req_adb = adb_version.split('.')
        req_sdk = sdk_version.split('.')

        curr_adb_major, curr_adb_minor = int(curr_adb[0]), int(curr_adb[1])
        req_adb_major, req_adb_minor = int(req_adb[0]), int(req_adb[1])
        curr_sdk_major, curr_sdk_minor = int(curr_sdk[0]), int(curr_sdk[1])
        req_sdk_major, req_sdk_minor = int(req_sdk[0]), int(req_sdk[1])

        _check_version_part(
            'adb', 'major', curr_adb_major, req_adb_major, adb_version
        )
        _check_version_part(
            'Android SDK', 'major', curr_sdk_major, req_sdk_major, sdk_version
        )
        if curr_adb_major == req_adb_major or curr_adb_minor > req_adb_minor:
            _check_version_part(
                'adb', 'minor', curr_adb_minor, req_adb_minor, adb_version
            )
        if curr_sdk_major == req_sdk_major or curr_sdk_minor > req_sdk_minor:
            _check_version_part(
                'Android SDK',
                'minor',
                curr_sdk_minor,
                req_sdk_minor,
                sdk_version,
            )
        logger.debug(
            'ADB dependencies verified (adb=%s, sdk=%s)',
            '.'.join(curr_adb),
            '.'.join(curr_sdk),
        )

    except (
        ValueError,
        FileNotFoundError,
        subprocess.CalledProcessError,
    ) as exc:
        raise DependencyNotFoundError(
            'The `android-tools-adb` was not found in your system.',
        ) from exc
