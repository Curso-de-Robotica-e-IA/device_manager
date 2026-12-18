import subprocess
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from pytest_mock import MockerFixture

from device_manager.actions.camera_actions import CameraActions


@pytest.fixture
def camera_actions() -> CameraActions:
    conn = MagicMock()
    conn.build_comm_uri.return_value = '192.168.1.10:5555'
    return CameraActions(
        device_connection=conn,
        serial_number='SER123',
        subprocess_check_flag=False,
        comm_uri='192.168.1.10:5555',
        validate_connection_callback=lambda: True,
    )


def test_camera_actions_basic_commands(
    camera_actions: CameraActions,
    mocker: MockerFixture,
    tmp_path: Path,
) -> None:
    mock_exec = mocker.patch(
        'device_manager.base_device_component.execute_adb_command',
        return_value=subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout='com.android.camera/com.android.camera.Camera\n',
        ),
    )

    camera_actions.open()
    camera_actions.open_video()
    camera_actions.close()
    assert camera_actions.package() == 'com.android.camera'
    camera_actions.take_picture()
    camera_actions.clear_pictures()

    with pytest.raises(ValueError, match='Source path invalid'):
        camera_actions.clear_pictures(None)

    mock_exec.return_value = subprocess.CompletedProcess(
        args=[],
        returncode=0,
        stdout='1 file pulled, 0 skipped.\n',
    )
    camera_actions.pull_picture_by_name('img.jpg', tmp_path)


def test_camera_actions_raises_when_disconnected() -> None:
    conn = MagicMock()
    conn.build_comm_uri.side_effect = ValueError('not found')
    cam = CameraActions(
        device_connection=conn,
        serial_number='SER123',
        subprocess_check_flag=False,
        comm_uri='fallback:5555',
        validate_connection_callback=lambda: False,
    )
    assert cam.current_comm_uri == 'fallback:5555'
    with pytest.raises(RuntimeError):
        cam.open()
    with pytest.raises(RuntimeError):
        cam.open_video()
    with pytest.raises(RuntimeError):
        cam.close()
    with pytest.raises(RuntimeError):
        cam.package()
    with pytest.raises(RuntimeError):
        cam.take_picture()
    with pytest.raises(RuntimeError):
        cam.clear_pictures()


def test_camera_actions_exact_adb_commands(
    mocker,
    tmp_path,
) -> None:
    import subprocess
    from unittest.mock import MagicMock

    from device_manager.actions.camera_actions import CameraActions

    conn = MagicMock()
    conn.build_comm_uri.return_value = 'SER1'
    conn.validate_connection.return_value = True
    cam = CameraActions(conn, 'SER1', True, 'SER1')

    mock_exec = mocker.patch(
        'device_manager.base_device_component.execute_adb_command',
        side_effect=[
            subprocess.CompletedProcess(
                args=[], returncode=0, stdout='img1.jpg\n'
            ),
            subprocess.CompletedProcess(args=[], returncode=0, stdout=''),
            subprocess.CompletedProcess(
                args=[], returncode=0, stdout='1 file pulled, 0 skipped.\n'
            ),
            subprocess.CompletedProcess(args=[], returncode=0, stdout=''),
        ],
    )

    dest = tmp_path / 'pics'
    cam.pull_pictures(str(dest))
    mock_exec.assert_called_with(
        command=f'pull /sdcard/DCIM/Camera/img1.jpg {dest.resolve().as_posix()}',
        comm_uris=['SER1'],
        shell=False,
        subprocess_check_flag=True,
        capture_output=False,
        gateway=None,
    )

    cam.pull_picture_by_name('photo.jpg', str(dest))
    mock_exec.assert_called_with(
        command=f'pull /sdcard/DCIM/Camera/photo.jpg {(dest.resolve() / "photo.jpg").as_posix()}',
        comm_uris=['SER1'],
        shell=False,
        subprocess_check_flag=True,
        capture_output=True,
        gateway=None,
    )

    cam.clear_pictures()
    mock_exec.assert_called_with(
        command='rm -rf /sdcard/DCIM/Camera/*',
        comm_uris=['SER1'],
        shell=True,
        subprocess_check_flag=True,
        capture_output=False,
        gateway=None,
    )


def test_camera_actions_close_falls_back_when_package_fails(
    camera_actions: CameraActions,
    mocker: MockerFixture,
) -> None:
    mock_exec = mocker.patch(
        'device_manager.base_device_component.execute_adb_command',
        return_value=[
            subprocess.CompletedProcess(args=[], returncode=0, stdout='')
        ],
    )
    camera_actions.close()
    assert (
        mock_exec.call_args.kwargs['command']
        == 'am force-stop com.android.camera'
    )


def test_pull_picture_by_name_raises_on_nonzero_returncode_with_empty_stdout(
    camera_actions: CameraActions,
    mocker: MockerFixture,
    tmp_path: Path,
) -> None:
    mocker.patch(
        'device_manager.base_device_component.execute_adb_command',
        return_value=[
            subprocess.CompletedProcess(
                args=[],
                returncode=1,
                stdout='',
                stderr='remote object does not exist',
            )
        ],
    )
    with pytest.raises(RuntimeError, match='remote object does not exist'):
        camera_actions.pull_picture_by_name('missing.jpg', tmp_path)


def test_pull_pictures_preserves_value_error_and_disconnected_error(
    camera_actions: CameraActions,
    tmp_path: Path,
) -> None:
    from device_manager.exceptions.errors import DeviceDisconnectedError

    file_dest = tmp_path / 'not_a_dir.txt'
    file_dest.write_text('x', encoding='utf-8')
    with pytest.raises(ValueError, match='Destination must be a directory'):
        camera_actions.pull_pictures(file_dest)

    camera_actions.validate_connection_callback = lambda: False
    with pytest.raises(
        DeviceDisconnectedError, match='Cannot pull pictures'
    ):
        camera_actions.pull_pictures(tmp_path)
