"""UDP client for DoHome Wi-Fi bulbs."""
from __future__ import annotations

import json
import logging
import socket
from typing import Any

from .const import DEFAULT_PORT, DEFAULT_TIMEOUT, MAX_COLOR_VAL, PING_TIMEOUT

_LOGGER = logging.getLogger(__name__)

# Commands that do not need the device reply are fire-and-forget: waiting for a
# full DEFAULT_TIMEOUT after every UDP packet made each light service call block
# for ~1 s (2 bulbs + Adaptive Lighting interception = 4-6 s per group toggle).
FIRE_AND_FORGET_TIMEOUT = 0.05


class DoHomeClient:
    """Client to communicate with DoHome smart lights over UDP."""

    def __init__(
        self,
        host: str,
        port: int = DEFAULT_PORT,
        sid: str | None = None,
    ) -> None:
        """Initialize the client."""
        self.host = host
        self.port = port
        self.sid = sid

        self.detected_sid: str | None = None
        self.device_name: str | None = None
        self.device_id: str | None = None
        self.device_type: str | None = None
        self.firmware: str | None = None

    @property
    def model(self) -> str | None:
        """Return the model name reported by the bulb, e.g. DT-WYRGB_W600."""
        if self.device_id and "_" in self.device_id:
            return self.device_id.split("_", 1)[1]
        if self.device_type:
            return self.device_type.strip("_") or None
        return None

    def ping_and_get_sid(self) -> dict[str, str]:
        """Ping the device and parse its details, including the SID."""
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(PING_TIMEOUT)
        try:
            sock.sendto(b"cmd=ping\r\n", (self.host, self.port))
            data, _ = sock.recvfrom(1024)
            text = data.decode("utf-8", errors="replace").strip()
            resp = dict(
                item.split("=", 1) for item in text.split("&") if "=" in item
            )
            self.device_name = resp.get("device_name") or None
            self.device_id = resp.get("device_id") or None
            self.device_type = resp.get("device_type") or None
            self.firmware = resp.get("firmware") or resp.get("fw") or None

            detected: str | None = None
            if self.device_name and len(self.device_name) >= 4:
                detected = self.device_name[-4:]
            elif self.device_id:
                detected = self.device_id.split("_")[0][-4:]
            self.detected_sid = detected
            # An explicitly configured SID is authoritative.
            if detected and not self.sid:
                self.sid = detected
            return resp
        except Exception as err:
            _LOGGER.debug("DoHome ping error (%s): %s", self.host, err)
            raise
        finally:
            sock.close()

    @staticmethod
    def _reply_has_cmd(text: str, cmd: int) -> bool:
        """Return True when a device reply carries the given op cmd id."""
        if "op=" not in text:
            return False
        try:
            data = json.loads(text.split("op=", 1)[1])
        except Exception:
            return False
        return isinstance(data, dict) and data.get("cmd") == cmd

    def send_cmd(
        self,
        op: dict[str, Any],
        timeout: float | None = None,
        stop_on_cmd: int | None = None,
    ) -> list[str]:
        """Send a command to the device and return all received replies.

        timeout: how long replies are collected (defaults to DEFAULT_TIMEOUT).
        stop_on_cmd: stop reading as soon as a reply for this cmd id arrives.
        """
        if not self.sid:
            try:
                self.ping_and_get_sid()
            except Exception as err:
                _LOGGER.warning("Failed to auto-detect SID for %s: %s", self.host, err)
                if not self.sid:
                    return []

        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(DEFAULT_TIMEOUT if timeout is None else timeout)
        try:
            cmd = f"cmd=ctrl&devices={{[{self.sid}]}}&op={json.dumps(op)}\r\n"
            sock.sendto(cmd.encode("utf-8"), (self.host, self.port))
            responses: list[str] = []
            while True:
                try:
                    data, _ = sock.recvfrom(1024)
                except TimeoutError:
                    break
                text = data.decode("utf-8", errors="replace").strip()
                responses.append(text)
                if stop_on_cmd is not None and self._reply_has_cmd(text, stop_on_cmd):
                    break
            return responses
        except Exception as err:
            _LOGGER.debug("DoHome UDP send error (%s): %s", self.host, err)
            return []
        finally:
            sock.close()

    def get_state(self) -> dict[str, Any] | None:
        """Query the current state from the bulb (cmd 25)."""
        responses = self.send_cmd({"cmd": 25}, stop_on_cmd=25)
        for resp_text in responses:
            if "op=" in resp_text:
                op_str = resp_text.split("op=", 1)[1]
                try:
                    data = json.loads(op_str)
                    if data.get("cmd") == 25:
                        return data
                except Exception:
                    pass
        return None

    def set_color(self, r: int, g: int, b: int, w: int, m: int) -> bool:
        """Set the colour and white levels (each 0..5000)."""
        op = {
            "cmd": 6,
            "r": int(max(0, min(MAX_COLOR_VAL, r))),
            "g": int(max(0, min(MAX_COLOR_VAL, g))),
            "b": int(max(0, min(MAX_COLOR_VAL, b))),
            "w": int(max(0, min(MAX_COLOR_VAL, w))),
            "m": int(max(0, min(MAX_COLOR_VAL, m))),
        }
        self.send_cmd(op, timeout=FIRE_AND_FORGET_TIMEOUT)
        return True
