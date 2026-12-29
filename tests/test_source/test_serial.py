from asyncio import sleep
from unittest.mock import Mock, call

import pytest
from serial import SerialException
from tests.helper import wait_for_call

from sml2mqtt.sml_source.serial import SerialSource


@pytest.fixture
def source(device_mock):
    obj = SerialSource(device_mock, '/dev/ttyTest', timeout=0.5)
    obj.connection_made(Mock())
    return obj


async def test_reopen_port(device_mock, source) -> None:
    transport = source.transport

    source.start()
    try:
        await wait_for_call(transport.serial.open, 2)
        assert transport.mock_calls[-4:] == [
            call.pause_reading(), call.serial.close(), call.serial.open(), call.resume_reading()
        ]

        # Port is opened again if there is still no data
        transport.serial.open.reset_mock()
        await wait_for_call(transport.serial.open, 2)
    finally:
        await source.cancel_and_wait()

    device_mock.on_source_failed.assert_not_called()
    device_mock.on_error.assert_not_called()


async def test_no_reopen_with_data(device_mock, source) -> None:
    source.start()
    try:
        for _ in range(10):
            source.data_received(b'data')
            await sleep(0.1)
    finally:
        await source.cancel_and_wait()

    source.transport.serial.close.assert_not_called()
    source.transport.serial.open.assert_not_called()
    device_mock.on_source_failed.assert_not_called()


async def test_no_reopen_after_connection_lost(device_mock, source) -> None:
    source.start()
    source.connection_lost(None)
    await sleep(1)

    source.transport.serial.open.assert_not_called()
    device_mock.on_source_failed.assert_called_once_with('Connection to port /dev/ttyTest lost')


@pytest.mark.ignore_log_errors
async def test_reopen_port_fails(device_mock, source) -> None:
    source.transport.serial.open.side_effect = SerialException('could not open port')

    source.start()
    try:
        await wait_for_call(device_mock.on_source_failed, 2)
    finally:
        await source.cancel_and_wait()

    device_mock.on_source_failed.assert_called_once_with('Task crashed: SerialException')
