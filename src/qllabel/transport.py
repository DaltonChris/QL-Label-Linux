"""Byte transports to the printer: libusb (pyusb) or the kernel usblp device file."""
from __future__ import annotations

import os
import select
import time
from abc import ABC, abstractmethod
from typing import List

BROTHER_VID = 0x04F9


class TransportError(Exception):
    pass


class Transport(ABC):
    @abstractmethod
    def write(self, data: bytes) -> None: ...

    @abstractmethod
    def read(self, size: int, timeout_ms: int) -> bytes:
        """Return available bytes (possibly b'' on timeout)."""

    @abstractmethod
    def close(self) -> None: ...

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


_DIR_MASK, _DIR_IN, _XFER_MASK, _XFER_BULK = 0x80, 0x80, 0x03, 0x02


def is_bulk_in(ep) -> bool:
    """pyusb endpoint descriptors expose bEndpointAddress / bmAttributes."""
    return bool(ep.bEndpointAddress & _DIR_MASK == _DIR_IN and ep.bmAttributes & _XFER_MASK == _XFER_BULK)


def is_bulk_out(ep) -> bool:
    return bool(ep.bEndpointAddress & _DIR_MASK == 0 and ep.bmAttributes & _XFER_MASK == _XFER_BULK)


class UsbTransport(Transport):
    CHUNK = 16384

    def __init__(self, vendor_id: int, product_id: int):
        try:
            import usb.core
            import usb.util
        except ImportError as e:
            raise TransportError("pyusb is not installed (pip install pyusb)") from e
        self._usb, self._util = usb.core, usb.util
        try:
            dev = usb.core.find(idVendor=vendor_id, idProduct=product_id)
        except usb.core.NoBackendError as e:
            raise TransportError("libusb-1.0 not found. Install it (e.g. 'sudo apt install libusb-1.0-0').") from e
        if dev is None:
            raise TransportError(
                f"Printer {vendor_id:04x}:{product_id:04x} not found. Check the cable and power, and make sure "
                "the 'Editor Lite' LED is OFF (hold the Editor Lite button until it goes out).")
        self.dev = dev
        try:
            if dev.is_kernel_driver_active(0):
                dev.detach_kernel_driver(0)
        except (NotImplementedError, usb.core.USBError):
            pass
        try:
            dev.set_configuration()
        except usb.core.USBError as e:
            if getattr(e, "errno", None) == 13:
                raise self._denied() from e
        try:
            intf = dev.get_active_configuration()[(0, 0)]
            self.ep_out = usb.util.find_descriptor(intf, custom_match=is_bulk_out)
            self.ep_in = usb.util.find_descriptor(intf, custom_match=is_bulk_in)
            usb.util.claim_interface(dev, intf.bInterfaceNumber)
        except usb.core.USBError as e:
            if getattr(e, "errno", None) == 13:
                raise self._denied() from e
            raise TransportError(f"Cannot open USB interface: {e}") from e
        if self.ep_out is None or self.ep_in is None:
            raise TransportError("USB bulk endpoints not found on the printer interface")

    @staticmethod
    def _denied() -> TransportError:
        return TransportError(
            "Permission denied opening the USB device. Install the udev rule "
            "(re-run install.sh, or copy packaging/70-brother-ql.rules to /etc/udev/rules.d/ and replug the printer).")

    def write(self, data: bytes) -> None:
        for i in range(0, len(data), self.CHUNK):
            try:
                self.ep_out.write(data[i:i + self.CHUNK], timeout=15000)
            except self._usb.USBError as e:
                raise TransportError(f"USB write failed: {e}") from e

    def read(self, size: int, timeout_ms: int) -> bytes:
        try:
            return bytes(self.ep_in.read(max(size, self.ep_in.wMaxPacketSize), timeout=timeout_ms))
        except self._usb.USBTimeoutError:
            return b""
        except self._usb.USBError as e:
            raise TransportError(f"USB read failed: {e}") from e

    def close(self) -> None:
        try:
            self._util.dispose_resources(self.dev)
        except Exception:
            pass


class FileTransport(Transport):
    """Talk through /dev/usb/lpN (kernel usblp driver)."""

    CHUNK = 8192

    def __init__(self, path: str):
        try:
            self.fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)
        except OSError as e:
            raise TransportError(
                f"Cannot open {path}: {e.strerror}. Is the printer on, and are you in the 'lp' group?") from e

    def write(self, data: bytes) -> None:
        view = memoryview(data)
        deadline = time.monotonic() + 60
        while view:
            _, w, _ = select.select([], [self.fd], [], 1.0)
            if not w:
                if time.monotonic() > deadline:
                    raise TransportError("Timed out writing to the printer")
                continue
            try:
                n = os.write(self.fd, view[:self.CHUNK])
            except BlockingIOError:
                continue
            view = view[n:]

    def read(self, size: int, timeout_ms: int) -> bytes:
        r, _, _ = select.select([self.fd], [], [], timeout_ms / 1000)
        if not r:
            return b""
        try:
            return os.read(self.fd, size)
        except BlockingIOError:
            return b""

    def close(self) -> None:
        try:
            os.close(self.fd)
        except OSError:
            pass


def list_usb_devices() -> List[str]:
    try:
        import usb.core
        return [f"{d.idVendor:04x}:{d.idProduct:04x}  bus {d.bus} addr {d.address}"
                for d in usb.core.find(find_all=True, idVendor=BROTHER_VID)]
    except Exception:
        return []
