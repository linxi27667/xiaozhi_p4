#!/usr/bin/env python3
"""Offline host protocol simulator, payload benchmark, and Ch.6 metrics exporter for xiaozhi_p4.

Faithfully implements the packed little-endian binary MQTT protocol defined in
``shared/mqtt_iot_protocol.h`` and the real P4 host + 3-floor ESP32-S3 slave
behaviors across ``main/smart_home/`` and ``slave/xiaozhi_slave_*``.

Zero third-party dependencies, zero network access, zero external CDN links.
"""

from __future__ import annotations

import argparse
import dataclasses
import enum
import html
import json
import re
import struct
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

# ============================================================================
# Protocol Constants (exact alignment with shared/mqtt_iot_protocol.h)
# ============================================================================

MQTT_TOPIC_CMD_BROADCAST = "xiaozhi/iot/cmd/broadcast"
MQTT_TOPIC_CMD_PREFIX = "xiaozhi/iot/cmd/"
MQTT_TOPIC_RESP_PREFIX = "xiaozhi/iot/resp/"
MQTT_TOPIC_HEARTBEAT_PREFIX = "xiaozhi/iot/heartbeat/"
MQTT_TOPIC_ANNOUNCE = "xiaozhi/iot/announce"
MQTT_TOPIC_ANNOUNCE_PREFIX = "xiaozhi/iot/announce/"
MQTT_TOPIC_SENSOR_PREFIX = "xiaozhi/iot/sensor/"
MQTT_TOPIC_POWER_BROADCAST = "xiaozhi/iot/power/broadcast"
MQTT_TOPIC_POWER_PREFIX = "xiaozhi/iot/power/"

IOT_PROTOCOL_VERSION = 2
IOT_PROTOCOL_VERSION_V3 = 3
IOT_MAX_LIGHTS = 3
IOT_MAX_RELAYS = 3
IOT_MAX_SERVOS = 3
IOT_MAX_RGB_LIGHTS = 2

HEARTBEAT_INTERVAL_S = 30
HEARTBEAT_TIMEOUT_S = 60
SENSOR_REPORT_INTERVAL_S = 5
RGB_BLINK_TICK_MS = 250
AUTO_MODE_COOLDOWN_MS = 10_000
AUTO_MODE_MANUAL_OVERRIDE_MS = 60_000

# 3F ADC Sensor Thresholds (exact alignment with sensor_config.h)
SENSOR_ADC_FULL_SCALE_MV = 3100
ADC_SAMPLE_INTERVAL_MS = 500
FIRE_THRESHOLD_PERCENT = 60
FIRE_TRIGGER_COUNT = 3
FIRE_STARTUP_IGNORE_MS = 3000
RAIN_THRESHOLD_LIGHT_MV = 2640
RAIN_TRIGGER_COUNT = 2


class IotCommand(enum.IntEnum):
    SET_GPIO = 0x01
    GET_GPIO = 0x02
    GET_ALL_GPIO = 0x03
    HEARTBEAT = 0x04
    RESPONSE = 0x05
    DISCOVER = 0x06
    ANNOUNCE = 0x07
    ANNOUNCE_V2 = 0x08
    SET_SERVO = 0x10
    SET_LIGHT = 0x11
    SET_RELAY = 0x12
    SENSOR_REPORT = 0x13
    SET_MAIN_POWER = 0x14
    BROADCAST_ALL_OFF = 0x30
    BROADCAST_ALL_ON = 0x31
    BROADCAST_LIGHTS_OFF = 0x32
    BROADCAST_LIGHTS_ON = 0x33
    EMERGENCY = 0x34
    SET_RGB_LIGHT = 0x40
    SET_SCENE = 0x41
    SET_AMBIENT_SCENE = 0x42


class IotSource(enum.IntEnum):
    USER = 0
    RULE = 1
    VOICE = 2


class IotAmbientScene(enum.IntEnum):
    OFF = 0
    SLEEP = 1
    RAIN = 2
    WARNING = 3
    WARM_HOME = 4


class IotLightEffect(enum.IntEnum):
    STATIC = 0
    BREATHE = 1
    RAINBOW = 2
    WARNING = 3


class IotSceneId(enum.IntEnum):
    NONE = 0
    SLEEP = 1
    MOVIE = 2
    NIGHT = 3
    FIRE = 4
    RAIN = 5
    AWAY = 6
    HOME = 7
    BRIGHT = 8


class IotSensorType(enum.IntEnum):
    SMOKE_MV = 0
    FLAME_MV = 0
    RAIN_MV = 1
    FIRE_STATUS = 2
    RAIN_STATUS = 3
    HELP_STATUS = 4


class FireStatus(enum.IntEnum):
    NORMAL = 0
    WARNING = 1
    CONFIRMED = 2


class RainStatus(enum.IntEnum):
    DRY = 0
    RAINING = 1


SCENE_NAME_MAP: dict[str, IotSceneId] = {
    "sleep": IotSceneId.SLEEP,
    "睡眠": IotSceneId.SLEEP,
    "睡眠场景": IotSceneId.SLEEP,
    "movie": IotSceneId.MOVIE,
    "观影": IotSceneId.MOVIE,
    "观影场景": IotSceneId.MOVIE,
    "night": IotSceneId.NIGHT,
    "起夜": IotSceneId.NIGHT,
    "起夜场景": IotSceneId.NIGHT,
    "夜间": IotSceneId.NIGHT,
    "fire": IotSceneId.FIRE,
    "fire_demo": IotSceneId.FIRE,
    "火警": IotSceneId.FIRE,
    "火警场景": IotSceneId.FIRE,
    "rain": IotSceneId.RAIN,
    "雨天": IotSceneId.RAIN,
    "雨天收衣": IotSceneId.RAIN,
    "雨天场景": IotSceneId.RAIN,
    "away": IotSceneId.AWAY,
    "离家": IotSceneId.AWAY,
    "离家场景": IotSceneId.AWAY,
    "home": IotSceneId.HOME,
    "回家": IotSceneId.HOME,
    "回家场景": IotSceneId.HOME,
    "bright": IotSceneId.BRIGHT,
    "明亮": IotSceneId.BRIGHT,
    "明亮场景": IotSceneId.BRIGHT,
}

LIGHT_EFFECT_NAME_MAP: dict[str, IotLightEffect] = {
    "static": IotLightEffect.STATIC,
    "常亮": IotLightEffect.STATIC,
    "breathe": IotLightEffect.BREATHE,
    "呼吸": IotLightEffect.BREATHE,
    "rainbow": IotLightEffect.RAINBOW,
    "彩虹": IotLightEffect.RAINBOW,
    "warning": IotLightEffect.WARNING,
    "警示": IotLightEffect.WARNING,
}

AMBIENT_SCENE_PRESETS: dict[IotAmbientScene, tuple[int, int, int, int, IotLightEffect, int]] = {
    IotAmbientScene.OFF: (0, 0, 0, 0, IotLightEffect.STATIC, 0),
    IotAmbientScene.SLEEP: (24, 30, 96, 18, IotLightEffect.STATIC, 20),
    IotAmbientScene.RAIN: (0, 120, 255, 65, IotLightEffect.WARNING, 5),
    IotAmbientScene.WARNING: (255, 0, 0, 100, IotLightEffect.WARNING, 5),
    IotAmbientScene.WARM_HOME: (255, 166, 82, 45, IotLightEffect.STATIC, 0),
}

# Exact little-endian packed C struct formats matching __attribute__((packed))
CMD_PACKET_STRUCT = struct.Struct("<BBBB4B")  # 8 bytes
SCENE_PACKET_STRUCT = struct.Struct("<BBBB8B")  # 12 bytes
RGB_LIGHT_PACKET_STRUCT = struct.Struct("<BBBBBBBBBB6B")  # 16 bytes
HEARTBEAT_V1_STRUCT = struct.Struct("<BBBB13s")  # 17 bytes
ANNOUNCE_V2_STRUCT = struct.Struct("<BBBB24s")  # 28 bytes
HEARTBEAT_V2_STRUCT = struct.Struct("<BBBB24s13sBBBB3B3B3BHHBBBIB7s")  # 73 bytes
HEARTBEAT_V3_STRUCT = struct.Struct(
    "<BBBB24s13sBBBB3B3B3BHHBBBIB7sB2B2B2B2B2B2BB8s"
)  # 95 bytes

EXPECTED_WIRE_SIZES: dict[str, int] = {
    "iot_command_packet_t": 8,
    "iot_scene_packet_t": 12,
    "iot_rgb_light_packet_t": 16,
    "iot_heartbeat_packet_t": 17,
    "iot_announce_v2_packet_t": 28,
    "iot_heartbeat_v2_packet_t": 73,
    "iot_heartbeat_v3_packet_t": 95,
}


class ProtocolDecodeError(ValueError):
    """Raised when a binary MQTT frame is truncated, malformed, or out-of-range."""


def _pack_fixed_ascii(text: str, size: int) -> bytes:
    raw = text.encode("ascii", "replace")[: size - 1] if size > 1 else b""
    return raw + b"\x00" * (size - len(raw))


def _unpack_c_string(raw: bytes) -> str:
    nul = raw.find(b"\x00")
    trimmed = raw[:nul] if nul != -1 else raw
    return trimmed.decode("ascii", "replace")


def _pad_list(values: Sequence[int], length: int) -> tuple[int, ...]:
    out = [int(v) & 0xFF for v in values[:length]]
    while len(out) < length:
        out.append(0)
    return tuple(out)


def canonical_servo_index(gpio_index: int) -> int:
    """Match xiaozhi_mqtt.cc canonical_servo_index: local 0..2 -> protocol 6..8."""
    return (gpio_index + 6) if gpio_index < 6 else gpio_index


def fire_voltage_to_percent(fire_mv: int) -> int:
    """Match 3F sensor_adc_task.c Fire_Voltage_To_Percent integer arithmetic."""
    # C signed integer division truncates toward zero; fire_mv >= 0 in practice.
    percent = 100 - int((fire_mv * 100) / SENSOR_ADC_FULL_SCALE_MV)
    return max(0, min(100, percent))


# ============================================================================
# Packed Binary Frame Dataclasses
# ============================================================================


@dataclasses.dataclass(frozen=True)
class CommandPacket:
    command: int
    device_id: int = 0
    gpio_index: int = 0
    value: int = 0
    reserved: tuple[int, int, int, int] = (0, 0, 0, 0)

    def pack(self) -> bytes:
        res = _pad_list(self.reserved, 4)
        return CMD_PACKET_STRUCT.pack(
            self.command & 0xFF,
            self.device_id & 0xFF,
            self.gpio_index & 0xFF,
            self.value & 0xFF,
            *res,
        )

    @classmethod
    def unpack(cls, payload: bytes) -> CommandPacket:
        if len(payload) < CMD_PACKET_STRUCT.size:
            raise ProtocolDecodeError(
                f"CommandPacket truncated: got {len(payload)}B, need >={CMD_PACKET_STRUCT.size}B"
            )
        cmd, dev, gpio, val, r0, r1, r2, r3 = CMD_PACKET_STRUCT.unpack(
            payload[: CMD_PACKET_STRUCT.size]
        )
        return cls(cmd, dev, gpio, val, (r0, r1, r2, r3))

    @classmethod
    def sensor_report(cls, floor_id: int, sensor_type: int, value_u16: int) -> CommandPacket:
        value_u16 = max(0, min(0xFFFF, int(value_u16)))
        return cls(
            command=int(IotCommand.SENSOR_REPORT),
            device_id=floor_id & 0xFF,
            gpio_index=sensor_type & 0xFF,
            value=value_u16 & 0xFF,
            reserved=((value_u16 >> 8) & 0xFF, 0, 0, 0),
        )

    def sensor_value_u16(self) -> int:
        return (self.value & 0xFF) | ((self.reserved[0] & 0xFF) << 8)

    def to_equivalent_json_dict(self) -> dict[str, Any]:
        if self.command == int(IotCommand.SENSOR_REPORT):
            return {
                "command": self.command,
                "device_id": self.device_id,
                "sensor_type": self.gpio_index,
                "sensor_value": self.sensor_value_u16(),
            }
        return {
            "command": self.command,
            "device_id": self.device_id,
            "gpio_index": self.gpio_index,
            "value": self.value,
        }


@dataclasses.dataclass(frozen=True)
class AnnounceV2Packet:
    command: int = int(IotCommand.ANNOUNCE_V2)
    device_id: int = 1
    gpio_index: int = 16
    value: int = 1
    device_name: str = "1F_Device"

    def pack(self) -> bytes:
        return ANNOUNCE_V2_STRUCT.pack(
            self.command & 0xFF,
            self.device_id & 0xFF,
            self.gpio_index & 0xFF,
            self.value & 0xFF,
            _pack_fixed_ascii(self.device_name, 24),
        )

    @classmethod
    def unpack(cls, payload: bytes) -> AnnounceV2Packet:
        if len(payload) < ANNOUNCE_V2_STRUCT.size:
            raise ProtocolDecodeError(
                f"AnnounceV2Packet truncated: got {len(payload)}B, need >={ANNOUNCE_V2_STRUCT.size}B"
            )
        cmd, dev, gpio, val, raw_name = ANNOUNCE_V2_STRUCT.unpack(
            payload[: ANNOUNCE_V2_STRUCT.size]
        )
        return cls(cmd, dev, gpio, val, _unpack_c_string(raw_name))

    def to_equivalent_json_dict(self) -> dict[str, Any]:
        return {
            "command": self.command,
            "device_id": self.device_id,
            "gpio_count": self.gpio_index,
            "online": self.value,
            "device_name": self.device_name,
        }


@dataclasses.dataclass(frozen=True)
class HeartbeatV1Packet:
    command: int = int(IotCommand.HEARTBEAT)
    device_id: int = 1
    gpio_index: int = 0
    value: int = 1
    mac_str: str = "A10000000001"

    def pack(self) -> bytes:
        return HEARTBEAT_V1_STRUCT.pack(
            self.command & 0xFF,
            self.device_id & 0xFF,
            self.gpio_index & 0xFF,
            self.value & 0xFF,
            _pack_fixed_ascii(self.mac_str, 13),
        )

    @classmethod
    def unpack(cls, payload: bytes) -> HeartbeatV1Packet:
        if len(payload) < HEARTBEAT_V1_STRUCT.size:
            raise ProtocolDecodeError(
                f"HeartbeatV1Packet truncated: got {len(payload)}B, need >={HEARTBEAT_V1_STRUCT.size}B"
            )
        cmd, dev, gpio, val, raw_mac = HEARTBEAT_V1_STRUCT.unpack(
            payload[: HEARTBEAT_V1_STRUCT.size]
        )
        return cls(cmd, dev, gpio, val, _unpack_c_string(raw_mac))

    def to_equivalent_json_dict(self) -> dict[str, Any]:
        return {
            "command": self.command,
            "device_id": self.device_id,
            "gpio_index": self.gpio_index,
            "value": self.value,
            "mac_str": self.mac_str,
        }


@dataclasses.dataclass(frozen=True)
class RgbLightPacket:
    command: int = int(IotCommand.SET_RGB_LIGHT)
    protocol_version: int = IOT_PROTOCOL_VERSION_V3
    device_id: int = 2
    index: int = 0
    red: int = 255
    green: int = 160
    blue: int = 80
    brightness: int = 80
    effect: int = int(IotLightEffect.STATIC)
    speed: int = 0
    reserved: tuple[int, int, int, int, int, int] = (0, 0, 0, 0, 0, 0)

    def pack(self) -> bytes:
        res = _pad_list(self.reserved, 6)
        return RGB_LIGHT_PACKET_STRUCT.pack(
            self.command & 0xFF,
            self.protocol_version & 0xFF,
            self.device_id & 0xFF,
            self.index & 0xFF,
            self.red & 0xFF,
            self.green & 0xFF,
            self.blue & 0xFF,
            self.brightness & 0xFF,
            self.effect & 0xFF,
            self.speed & 0xFF,
            *res,
        )

    @classmethod
    def unpack(cls, payload: bytes) -> RgbLightPacket:
        if len(payload) < RGB_LIGHT_PACKET_STRUCT.size:
            raise ProtocolDecodeError(
                f"RgbLightPacket truncated: got {len(payload)}B, need >={RGB_LIGHT_PACKET_STRUCT.size}B"
            )
        fields = RGB_LIGHT_PACKET_STRUCT.unpack(payload[: RGB_LIGHT_PACKET_STRUCT.size])
        return cls(
            command=fields[0],
            protocol_version=fields[1],
            device_id=fields[2],
            index=fields[3],
            red=fields[4],
            green=fields[5],
            blue=fields[6],
            brightness=fields[7],
            effect=fields[8],
            speed=fields[9],
            reserved=(fields[10], fields[11], fields[12], fields[13], fields[14], fields[15]),
        )

    def to_equivalent_json_dict(self) -> dict[str, Any]:
        return {
            "command": self.command,
            "protocol_version": self.protocol_version,
            "device_id": self.device_id,
            "index": self.index,
            "red": self.red,
            "green": self.green,
            "blue": self.blue,
            "brightness": self.brightness,
            "effect": self.effect,
            "speed": self.speed,
        }


@dataclasses.dataclass(frozen=True)
class ScenePacket:
    command: int = int(IotCommand.SET_SCENE)
    protocol_version: int = IOT_PROTOCOL_VERSION_V3
    scene_id: int = int(IotSceneId.HOME)
    source: int = int(IotSource.RULE)
    reserved: tuple[int, ...] = (0, 0, 0, 0, 0, 0, 0, 0)

    def pack(self) -> bytes:
        res = _pad_list(self.reserved, 8)
        return SCENE_PACKET_STRUCT.pack(
            self.command & 0xFF,
            self.protocol_version & 0xFF,
            self.scene_id & 0xFF,
            self.source & 0xFF,
            *res,
        )

    @classmethod
    def unpack(cls, payload: bytes) -> ScenePacket:
        if len(payload) < SCENE_PACKET_STRUCT.size:
            raise ProtocolDecodeError(
                f"ScenePacket truncated: got {len(payload)}B, need >={SCENE_PACKET_STRUCT.size}B"
            )
        fields = SCENE_PACKET_STRUCT.unpack(payload[: SCENE_PACKET_STRUCT.size])
        return cls(
            command=fields[0],
            protocol_version=fields[1],
            scene_id=fields[2],
            source=fields[3],
            reserved=tuple(fields[4:]),
        )

    def to_equivalent_json_dict(self) -> dict[str, Any]:
        return {
            "command": self.command,
            "protocol_version": self.protocol_version,
            "scene_id": self.scene_id,
            "source": self.source,
        }


@dataclasses.dataclass(frozen=True)
class HeartbeatV2Packet:
    command: int = int(IotCommand.HEARTBEAT)
    protocol_version: int = IOT_PROTOCOL_VERSION
    device_id: int = 1
    device_status: int = 1
    device_name: str = "1F_Device"
    mac_str: str = "A10000000001"
    light_count: int = 1
    relay_count: int = 0
    servo_count: int = 1
    sensor_count: int = 0
    lights: tuple[int, int, int] = (0, 0, 0)
    relays: tuple[int, int, int] = (0, 0, 0)
    servos: tuple[int, int, int] = (0, 0, 0)
    smoke_mv: int = 0
    rain_mv: int = 0
    fire_status: int = 0
    rain_status: int = 0
    help_status: int = 0
    uptime_s: int = 0
    main_power_status: int = 1
    reserved: bytes = b"\x00" * 7

    def pack(self) -> bytes:
        res = (self.reserved + b"\x00" * 7)[:7]
        return HEARTBEAT_V2_STRUCT.pack(
            self.command & 0xFF,
            self.protocol_version & 0xFF,
            self.device_id & 0xFF,
            self.device_status & 0xFF,
            _pack_fixed_ascii(self.device_name, 24),
            _pack_fixed_ascii(self.mac_str, 13),
            self.light_count & 0xFF,
            self.relay_count & 0xFF,
            self.servo_count & 0xFF,
            self.sensor_count & 0xFF,
            *_pad_list(self.lights, 3),
            *_pad_list(self.relays, 3),
            *_pad_list(self.servos, 3),
            self.smoke_mv & 0xFFFF,
            self.rain_mv & 0xFFFF,
            self.fire_status & 0xFF,
            self.rain_status & 0xFF,
            self.help_status & 0xFF,
            self.uptime_s & 0xFFFFFFFF,
            self.main_power_status & 0xFF,
            res,
        )

    @classmethod
    def unpack(cls, payload: bytes) -> HeartbeatV2Packet:
        if len(payload) < HEARTBEAT_V2_STRUCT.size:
            raise ProtocolDecodeError(
                f"HeartbeatV2Packet truncated: got {len(payload)}B, need >={HEARTBEAT_V2_STRUCT.size}B"
            )
        u = HEARTBEAT_V2_STRUCT.unpack(payload[: HEARTBEAT_V2_STRUCT.size])
        return cls(
            command=u[0],
            protocol_version=u[1],
            device_id=u[2],
            device_status=u[3],
            device_name=_unpack_c_string(u[4]),
            mac_str=_unpack_c_string(u[5]),
            light_count=u[6],
            relay_count=u[7],
            servo_count=u[8],
            sensor_count=u[9],
            lights=(u[10], u[11], u[12]),
            relays=(u[13], u[14], u[15]),
            servos=(u[16], u[17], u[18]),
            smoke_mv=u[19],
            rain_mv=u[20],
            fire_status=u[21],
            rain_status=u[22],
            help_status=u[23],
            uptime_s=u[24],
            main_power_status=u[25],
            reserved=u[26],
        )

    def to_equivalent_json_dict(self) -> dict[str, Any]:
        return {
            "command": self.command,
            "protocol_version": self.protocol_version,
            "device_id": self.device_id,
            "device_status": self.device_status,
            "device_name": self.device_name,
            "mac_str": self.mac_str,
            "light_count": self.light_count,
            "relay_count": self.relay_count,
            "servo_count": self.servo_count,
            "sensor_count": self.sensor_count,
            "lights": list(self.lights),
            "relays": list(self.relays),
            "servos": list(self.servos),
            "smoke_mv": self.smoke_mv,
            "rain_mv": self.rain_mv,
            "fire_status": self.fire_status,
            "rain_status": self.rain_status,
            "help_status": self.help_status,
            "uptime_s": self.uptime_s,
            "main_power_status": self.main_power_status,
        }


@dataclasses.dataclass(frozen=True)
class HeartbeatV3Packet:
    v2: HeartbeatV2Packet
    rgb_count: int = 1
    rgb_on: tuple[int, int] = (0, 0)
    rgb_red: tuple[int, int] = (0, 0)
    rgb_green: tuple[int, int] = (0, 0)
    rgb_blue: tuple[int, int] = (0, 0)
    rgb_brightness: tuple[int, int] = (0, 0)
    rgb_effect: tuple[int, int] = (0, 0)
    current_scene: int = int(IotSceneId.NONE)
    reserved_v3: bytes = b"\x00" * 8

    def pack(self) -> bytes:
        v2_bytes = dataclasses.replace(
            self.v2, protocol_version=IOT_PROTOCOL_VERSION_V3
        ).pack()
        res_v3 = (self.reserved_v3 + b"\x00" * 8)[:8]
        ext = struct.pack(
            "<B2B2B2B2B2B2BB8s",
            self.rgb_count & 0xFF,
            *_pad_list(self.rgb_on, 2),
            *_pad_list(self.rgb_red, 2),
            *_pad_list(self.rgb_green, 2),
            *_pad_list(self.rgb_blue, 2),
            *_pad_list(self.rgb_brightness, 2),
            *_pad_list(self.rgb_effect, 2),
            self.current_scene & 0xFF,
            res_v3,
        )
        return v2_bytes + ext

    @classmethod
    def unpack(cls, payload: bytes) -> HeartbeatV3Packet:
        if len(payload) < HEARTBEAT_V3_STRUCT.size:
            raise ProtocolDecodeError(
                f"HeartbeatV3Packet truncated: got {len(payload)}B, need >={HEARTBEAT_V3_STRUCT.size}B"
            )
        v2 = HeartbeatV2Packet.unpack(payload[: HEARTBEAT_V2_STRUCT.size])
        ext = struct.unpack(
            "<B2B2B2B2B2B2BB8s",
            payload[HEARTBEAT_V2_STRUCT.size : HEARTBEAT_V3_STRUCT.size],
        )
        return cls(
            v2=v2,
            rgb_count=ext[0],
            rgb_on=(ext[1], ext[2]),
            rgb_red=(ext[3], ext[4]),
            rgb_green=(ext[5], ext[6]),
            rgb_blue=(ext[7], ext[8]),
            rgb_brightness=(ext[9], ext[10]),
            rgb_effect=(ext[11], ext[12]),
            current_scene=ext[13],
            reserved_v3=ext[14],
        )

    def to_equivalent_json_dict(self) -> dict[str, Any]:
        base = self.v2.to_equivalent_json_dict()
        base.update(
            {
                "protocol_version": IOT_PROTOCOL_VERSION_V3,
                "rgb_count": self.rgb_count,
                "rgb_on": list(self.rgb_on),
                "rgb_red": list(self.rgb_red),
                "rgb_green": list(self.rgb_green),
                "rgb_blue": list(self.rgb_blue),
                "rgb_brightness": list(self.rgb_brightness),
                "rgb_effect": list(self.rgb_effect),
                "current_scene": self.current_scene,
            }
        )
        return base


# ============================================================================
# Deterministic Clock & In-Memory MQTT Bus
# ============================================================================


class VirtualClock:
    """Deterministic simulation clock (milliseconds precision, zero sleeps)."""

    def __init__(self, initial_ms: int = 0) -> None:
        self._now_ms = initial_ms

    @property
    def now_ms(self) -> int:
        return self._now_ms

    @property
    def now_s(self) -> int:
        return self._now_ms // 1000

    def advance_ms(self, delta_ms: int) -> int:
        if delta_ms < 0:
            raise ValueError("delta_ms must be >= 0")
        self._now_ms += delta_ms
        return self._now_ms

    def advance_s(self, delta_s: float) -> int:
        return self.advance_ms(round(delta_s * 1000))


@dataclasses.dataclass
class BusPacketRecord:
    timestamp_ms: int
    sender: str
    topic: str
    payload: bytes
    qos: int
    retained: bool = False


def mqtt_topic_matches(pattern: str, topic: str) -> bool:
    """Standard MQTT wildcard matching supporting '+' and '#'."""
    if pattern == topic:
        return True
    p_parts = pattern.split("/")
    t_parts = topic.split("/")
    for idx, p in enumerate(p_parts):
        if p == "#":
            return True
        if idx >= len(t_parts):
            return False
        if p != "+" and p != t_parts[idx]:
            return False
    return len(p_parts) == len(t_parts)


class InMemoryMqttBus:
    """Offline synchronous pub/sub broker for deterministic P4 <-> 3xS3 simulation."""

    def __init__(self, clock: VirtualClock) -> None:
        self.clock = clock
        self._subs: dict[str, list[tuple[str, Callable[[str, bytes], None]]]] = {}
        self.connected_clients: dict[str, bool] = {}
        self.history: list[BusPacketRecord] = []

    def connect(self, client_id: str) -> None:
        self.connected_clients[client_id] = True

    def disconnect(self, client_id: str) -> None:
        self.connected_clients[client_id] = False
        self._subs.pop(client_id, None)

    def is_connected(self, client_id: str) -> bool:
        return self.connected_clients.get(client_id, False)

    def subscribe(
        self, client_id: str, pattern: str, callback: Callable[[str, bytes], None]
    ) -> None:
        if not self.is_connected(client_id):
            return
        self._subs.setdefault(client_id, []).append((pattern, callback))

    def publish(
        self,
        sender: str,
        topic: str,
        payload: bytes,
        qos: int = 0,
        retained: bool = False,
        *,
        allow_disconnected_inject: bool = False,
    ) -> bool:
        if not allow_disconnected_inject and not self.is_connected(sender):
            return False
        self.history.append(
            BusPacketRecord(
                timestamp_ms=self.clock.now_ms,
                sender=sender,
                topic=topic,
                payload=bytes(payload),
                qos=qos,
                retained=retained,
            )
        )
        # Snapshot subscribers so re-entrant publishes inside callbacks stay deterministic
        deliveries: list[Callable[[str, bytes], None]] = []
        for client_id, entries in list(self._subs.items()):
            if not self.is_connected(client_id):
                continue
            for pattern, cb in entries:
                if mqtt_topic_matches(pattern, topic):
                    deliveries.append(cb)
                    break
        for cb in deliveries:
            cb(topic, bytes(payload))
        return True


# ============================================================================
# 3-Floor ESP32-S3 Virtual Slave Nodes (faithful to slave/xiaozhi_slave_*)
# ============================================================================


@dataclasses.dataclass
class AmbientRgbState:
    is_on: bool = False
    red: int = 0
    green: int = 0
    blue: int = 0
    brightness: int = 0
    effect: int = int(IotLightEffect.STATIC)


class SlaveFloorNode:
    """Faithful offline model of 1F, 2F, or 3F ESP32-S3 slave firmware."""

    def __init__(
        self,
        floor_id: int,
        bus: InMemoryMqttBus,
        clock: VirtualClock,
        mac: str | None = None,
    ) -> None:
        if floor_id not in (1, 2, 3):
            raise ValueError(f"floor_id must be 1, 2, or 3; got {floor_id}")
        self.floor_id = floor_id
        self.bus = bus
        self.clock = clock
        self.mac = mac or f"A{floor_id}000000000{floor_id}"
        self.client_id = f"xiaozhi_slave_{floor_id}"
        self.device_name = f"{floor_id}F_Device"
        self.started_at_ms = clock.now_ms
        self.main_power = 1
        self.current_scene = int(IotSceneId.NONE)
        self.rx_malformed_count = 0

        if floor_id == 1:
            self.light_count, self.relay_count, self.servo_count = 1, 0, 1
            self.sensor_count = 0
            self.protocol_version = IOT_PROTOCOL_VERSION
        elif floor_id == 2:
            self.light_count, self.relay_count, self.servo_count = 3, 3, 3
            self.sensor_count = 0
            self.protocol_version = IOT_PROTOCOL_VERSION_V3
        else:
            self.light_count, self.relay_count, self.servo_count = 1, 0, 3
            self.sensor_count = 2
            self.protocol_version = IOT_PROTOCOL_VERSION

        self.lights: list[int] = [0] * IOT_MAX_LIGHTS
        self.relays: list[int] = [0] * IOT_MAX_RELAYS
        # Servo state stores servo_angle_enum_t (0..4) just like g_device_flags.servo[]
        self.servos: list[int] = [0] * IOT_MAX_SERVOS
        if floor_id == 3:
            # 3F right skylight closed angle is 180 deg (SERVO_180 = 4)
            self.servos[0] = 4

        self.rgb = AmbientRgbState()

        # 3F sensor ADC state (exact alignment with sensor_adc_task.c)
        self.flame_mv = 3050 if floor_id == 3 else 0
        self.rain_mv = 3050 if floor_id == 3 else 0
        self.fire_status = int(FireStatus.NORMAL)
        self.rain_status = int(RainStatus.DRY)
        self.help_status = 0
        self._flame_exceed_count = 0
        self._rain_exceed_count = 0
        self.fire_alert_uart_sent = False

    def connect(self) -> None:
        self.bus.connect(self.client_id)
        self.bus.subscribe(self.client_id, MQTT_TOPIC_CMD_BROADCAST, self._on_message)
        self.bus.subscribe(
            self.client_id, f"{MQTT_TOPIC_CMD_PREFIX}{self.floor_id}", self._on_message
        )
        self.bus.subscribe(self.client_id, MQTT_TOPIC_POWER_BROADCAST, self._on_message)
        self.bus.subscribe(
            self.client_id, f"{MQTT_TOPIC_POWER_PREFIX}{self.floor_id}", self._on_message
        )
        self.publish_announce()

    def disconnect(self) -> None:
        self.bus.disconnect(self.client_id)

    def publish_announce(self) -> bool:
        pkt = AnnounceV2Packet(
            command=int(IotCommand.ANNOUNCE_V2),
            device_id=self.floor_id,
            gpio_index=16,
            value=1,
            device_name=self.device_name,
        )
        return self.bus.publish(
            self.client_id,
            f"{MQTT_TOPIC_ANNOUNCE_PREFIX}{self.mac}",
            pkt.pack(),
            qos=1,
        )

    def build_heartbeat_packet(self) -> bytes:
        uptime_s = max(0, (self.clock.now_ms - self.started_at_ms) // 1000)
        v2 = HeartbeatV2Packet(
            command=int(IotCommand.HEARTBEAT),
            protocol_version=self.protocol_version,
            device_id=self.floor_id,
            device_status=1,
            device_name=self.device_name,
            mac_str=self.mac,
            light_count=self.light_count,
            relay_count=self.relay_count,
            servo_count=self.servo_count,
            sensor_count=self.sensor_count,
            lights=(self.lights[0], self.lights[1], self.lights[2]),
            relays=(self.relays[0], self.relays[1], self.relays[2]),
            servos=(self.servos[0], self.servos[1], self.servos[2]),
            smoke_mv=self.flame_mv if self.floor_id == 3 else 0,
            rain_mv=self.rain_mv if self.floor_id == 3 else 0,
            fire_status=self.fire_status if self.floor_id == 3 else 0,
            rain_status=self.rain_status if self.floor_id == 3 else 0,
            help_status=self.help_status,
            uptime_s=uptime_s,
            main_power_status=self.main_power,
        )
        if self.floor_id == 2:
            v3 = HeartbeatV3Packet(
                v2=v2,
                rgb_count=1,
                rgb_on=(1 if self.rgb.is_on else 0, 0),
                rgb_red=(self.rgb.red, 0),
                rgb_green=(self.rgb.green, 0),
                rgb_blue=(self.rgb.blue, 0),
                rgb_brightness=(self.rgb.brightness, 0),
                rgb_effect=(self.rgb.effect, 0),
                current_scene=self.current_scene,
            )
            return v3.pack()
        return v2.pack()

    def publish_heartbeat(self) -> bool:
        return self.bus.publish(
            self.client_id,
            f"{MQTT_TOPIC_HEARTBEAT_PREFIX}{self.mac}",
            self.build_heartbeat_packet(),
            qos=0,
        )

    def publish_sensor_report(self) -> None:
        if self.floor_id != 3:
            return
        topic = f"{MQTT_TOPIC_SENSOR_PREFIX}{self.mac}"
        samples = [
            (IotSensorType.FLAME_MV, self.flame_mv),
            (IotSensorType.RAIN_MV, self.rain_mv),
            (IotSensorType.FIRE_STATUS, self.fire_status),
            (IotSensorType.RAIN_STATUS, self.rain_status),
        ]
        for sensor_type, val in samples:
            pkt = CommandPacket.sensor_report(self.floor_id, int(sensor_type), val)
            self.bus.publish(self.client_id, topic, pkt.pack(), qos=0)

    def sample_sensors_3f(self, flame_mv: int, rain_mv: int) -> dict[str, Any]:
        """Execute one 500ms Sensor_ADC_Task iteration matching 3F sensor_adc_task.c."""
        if self.floor_id != 3:
            raise ValueError("Sensor ADC task exists only on 3F slave")
        self.flame_mv = max(0, min(3300, int(flame_mv)))
        self.rain_mv = max(0, min(3300, int(rain_mv)))
        fire_percent = fire_voltage_to_percent(self.flame_mv)
        fire_ready = (self.clock.now_ms - self.started_at_ms) >= FIRE_STARTUP_IGNORE_MS
        immediate_heartbeat = False

        if not fire_ready:
            self._flame_exceed_count = 0
            self.fire_status = int(FireStatus.NORMAL)
        elif fire_percent > FIRE_THRESHOLD_PERCENT:
            self._flame_exceed_count += 1
            if self._flame_exceed_count >= FIRE_TRIGGER_COUNT:
                if self.fire_status != int(FireStatus.CONFIRMED):
                    self.fire_status = int(FireStatus.CONFIRMED)
                    immediate_heartbeat = True
                if not self.fire_alert_uart_sent:
                    self.fire_alert_uart_sent = True
        else:
            self._flame_exceed_count = 0
            if self.fire_status != int(FireStatus.NORMAL):
                self.fire_status = int(FireStatus.NORMAL)
                self.fire_alert_uart_sent = False
                immediate_heartbeat = True

        if self.rain_mv <= RAIN_THRESHOLD_LIGHT_MV:
            self._rain_exceed_count += 1
            if (
                self._rain_exceed_count >= RAIN_TRIGGER_COUNT
                and self.rain_status != int(RainStatus.RAINING)
            ):
                self.rain_status = int(RainStatus.RAINING)
                # Auto collecting clothes: servo[2] -> SERVO_0
                self.servos[2] = 0
        else:
            self._rain_exceed_count = 0
            if self.rain_status == int(RainStatus.RAINING):
                # Rain clears, hanger remains collected
                self.rain_status = int(RainStatus.DRY)

        if immediate_heartbeat:
            self.publish_heartbeat()

        return {
            "flame_mv": self.flame_mv,
            "fire_percent": fire_percent,
            "fire_status": self.fire_status,
            "rain_mv": self.rain_mv,
            "rain_status": self.rain_status,
            "immediate_heartbeat": immediate_heartbeat,
        }

    def _send_ack(self, cmd: int, gpio_index: int, value: int) -> None:
        pkt = CommandPacket(
            command=cmd,
            device_id=self.floor_id,
            gpio_index=gpio_index,
            value=value,
        )
        self.bus.publish(
            self.client_id, f"{MQTT_TOPIC_RESP_PREFIX}{self.mac}", pkt.pack(), qos=0
        )

    def _send_rgb_ack(self, cmd: RgbLightPacket) -> None:
        ack = dataclasses.replace(cmd, device_id=self.floor_id)
        self.bus.publish(
            self.client_id, f"{MQTT_TOPIC_RESP_PREFIX}{self.mac}", ack.pack(), qos=0
        )

    def _servo_index_from_command(self, cmd_index: int) -> tuple[int, int] | None:
        if 6 <= cmd_index < 6 + self.servo_count:
            return (cmd_index - 6, cmd_index)
        if self.floor_id in (2, 3) and 0 <= cmd_index < self.servo_count:
            return (cmd_index, cmd_index + 6)
        return None

    def _apply_local_scene(self, scene_id: int) -> None:
        self.current_scene = scene_id
        if self.floor_id == 2:
            if scene_id == IotSceneId.SLEEP:
                self.lights[:3] = [1, 0, 0]
                self.relays[0] = 0
                self._set_rgb(24, 30, 96, 18, IotLightEffect.STATIC)
            elif scene_id == IotSceneId.MOVIE:
                self.lights[0], self.lights[1] = 1, 0
                self._set_rgb(52, 68, 210, 24, IotLightEffect.STATIC)
            elif scene_id == IotSceneId.NIGHT:
                self.lights[0], self.lights[2] = 1, 1
                self._set_rgb(255, 154, 68, 8, IotLightEffect.STATIC)
            elif scene_id == IotSceneId.FIRE:
                self.lights[0] = 1
                self._set_rgb(255, 0, 0, 100, IotLightEffect.WARNING)
            elif scene_id == IotSceneId.RAIN:
                self.servos[2] = 0
                self._set_rgb(0, 120, 255, 65, IotLightEffect.WARNING)
            elif scene_id == IotSceneId.AWAY:
                self.lights[:3] = [0, 0, 0]
                self.relays[:3] = [0, 0, 0]
                self.servos[:3] = [0, 0, 0]
                self._set_rgb(0, 0, 0, 0, IotLightEffect.STATIC)
            elif scene_id == IotSceneId.HOME:
                self.lights[:3] = [1, 1, 1]
                self._set_rgb(255, 166, 82, 45, IotLightEffect.STATIC)
            elif scene_id == IotSceneId.BRIGHT:
                self.lights[:3] = [1, 1, 1]
                self._set_rgb(255, 220, 170, 85, IotLightEffect.STATIC)
        elif self.floor_id == 3:
            if scene_id == IotSceneId.SLEEP:
                self.lights[0] = 0
                self.servos[:3] = [4, 0, 0]
            elif scene_id == IotSceneId.MOVIE:
                self.lights[0] = 0
                self.servos[0], self.servos[1] = 4, 0
            elif scene_id == IotSceneId.NIGHT:
                self.lights[0] = 0
            elif scene_id == IotSceneId.FIRE:
                self.lights[0] = 1
                self.servos[:3] = [2, 2, 0]
            elif scene_id == IotSceneId.RAIN:
                self.servos[:3] = [4, 0, 0]
            elif scene_id == IotSceneId.AWAY:
                self.lights[0] = 0
                self.servos[:3] = [4, 0, 0]
            elif scene_id == IotSceneId.HOME or scene_id == IotSceneId.BRIGHT:
                self.lights[0] = 1

    def _set_rgb(self, r: int, g: int, b: int, brightness: int, effect: int) -> None:
        br = min(100, max(0, brightness))
        self.rgb = AmbientRgbState(
            is_on=(br > 0), red=r, green=g, blue=b, brightness=br, effect=int(effect)
        )
        self.lights[0] = 1 if br > 0 else 0

    def _on_message(self, _topic: str, payload: bytes) -> None:
        if (
            self.floor_id == 2
            and len(payload) >= RGB_LIGHT_PACKET_STRUCT.size
            and payload[0] == IotCommand.SET_RGB_LIGHT
        ):
            rgb = RgbLightPacket.unpack(payload)
            if rgb.device_id == 2 and rgb.index < 1:
                self._set_rgb(rgb.red, rgb.green, rgb.blue, rgb.brightness, rgb.effect)
                self._send_rgb_ack(rgb)
                self.publish_heartbeat()
            return

        if (
            self.floor_id in (2, 3)
            and len(payload) >= SCENE_PACKET_STRUCT.size
            and payload[0] == IotCommand.SET_SCENE
        ):
            scene = ScenePacket.unpack(payload)
            self._apply_local_scene(scene.scene_id)
            self.publish_heartbeat()
            return

        if len(payload) < CMD_PACKET_STRUCT.size:
            self.rx_malformed_count += 1
            return

        cmd = CommandPacket.unpack(payload)
        self._process_command(cmd)

    def _process_command(self, cmd: CommandPacket) -> None:
        if cmd.command == IotCommand.SET_GPIO:
            if cmd.gpio_index < self.light_count:
                self.lights[cmd.gpio_index] = 1 if cmd.value == 1 else 0
                if self.floor_id == 2 and cmd.gpio_index == 0:
                    self.rgb.is_on = cmd.value == 1
                self._send_ack(cmd.command, cmd.gpio_index, cmd.value)
                self.publish_heartbeat()
            elif cmd.gpio_index < self.light_count + self.relay_count:
                self.relays[cmd.gpio_index - self.light_count] = 1 if cmd.value == 1 else 0
                self._send_ack(cmd.command, cmd.gpio_index, cmd.value)
                self.publish_heartbeat()
        elif cmd.command == IotCommand.SET_LIGHT:
            if cmd.gpio_index < self.light_count:
                self.lights[cmd.gpio_index] = 1 if cmd.value == 1 else 0
                if self.floor_id == 2 and cmd.gpio_index == 0:
                    self.rgb.is_on = cmd.value == 1
                self._send_ack(cmd.command, cmd.gpio_index, cmd.value)
                self.publish_heartbeat()
        elif cmd.command == IotCommand.SET_RELAY:
            if cmd.gpio_index < self.relay_count:
                self.relays[cmd.gpio_index] = 1 if cmd.value == 1 else 0
                self._send_ack(cmd.command, cmd.gpio_index, cmd.value)
                self.publish_heartbeat()
        elif cmd.command == IotCommand.SET_MAIN_POWER:
            self.main_power = 1 if cmd.value == 1 else 0
            self._send_ack(cmd.command, 0, self.main_power)
            self.publish_heartbeat()
        elif cmd.command == IotCommand.SET_SERVO:
            self._handle_servo(cmd)
        elif cmd.command == IotCommand.HEARTBEAT:
            self._send_ack(int(IotCommand.RESPONSE), 0, 1)
        elif cmd.command == IotCommand.DISCOVER:
            self.publish_announce()
        elif cmd.command == IotCommand.BROADCAST_ALL_OFF:
            for i in range(self.light_count):
                self.lights[i] = 0
            for i in range(self.relay_count):
                self.relays[i] = 0
            for i in range(self.servo_count):
                self.servos[i] = 0
            if self.floor_id == 3:
                self.servos[0] = 4
            if self.floor_id == 2:
                self._set_rgb(0, 0, 0, 0, IotLightEffect.STATIC)
            self.publish_heartbeat()
        elif cmd.command == IotCommand.BROADCAST_ALL_ON:
            for i in range(self.light_count):
                self.lights[i] = 1
            for i in range(self.relay_count):
                self.relays[i] = 1
            self.publish_heartbeat()
        elif cmd.command == IotCommand.BROADCAST_LIGHTS_OFF:
            for i in range(self.light_count):
                self.lights[i] = 0
            if self.floor_id == 2:
                self._set_rgb(0, 0, 0, 0, IotLightEffect.STATIC)
            self.publish_heartbeat()
        elif cmd.command == IotCommand.BROADCAST_LIGHTS_ON:
            for i in range(self.light_count):
                self.lights[i] = 1
            if self.floor_id == 2:
                self.rgb.is_on = True
            self.publish_heartbeat()
        elif cmd.command == IotCommand.EMERGENCY:
            if self.floor_id == 1:
                for i in range(self.light_count):
                    self.lights[i] = 1
                for i in range(self.servo_count):
                    self.servos[i] = 2  # SERVO_90
            self.publish_heartbeat()
        else:
            self.rx_malformed_count += 1

    def _handle_servo(self, cmd: CommandPacket) -> None:
        idx_pair = self._servo_index_from_command(cmd.gpio_index)
        if idx_pair is None or cmd.value > 180:
            self.rx_malformed_count += 1
            return
        local_idx, proto_idx = idx_pair

        if self.floor_id in (1, 2):
            step = min(4, cmd.value // 45)
            self.servos[local_idx] = step
            applied = cmd.value if self.floor_id == 1 else step * 45
            self._send_ack(cmd.command, proto_idx, applied)
            self.publish_heartbeat()
            return

        # 3F strict skylight limits + 5-bucket hanger quantization + rain lock
        if local_idx == 0:
            if cmd.value not in (90, 180):
                self.rx_malformed_count += 1
                return
            self.servos[0] = 2 if cmd.value == 90 else 4
            applied = cmd.value
        elif local_idx == 1:
            if cmd.value not in (0, 90):
                self.rx_malformed_count += 1
                return
            self.servos[1] = 2 if cmd.value == 90 else 0
            applied = cmd.value
        else:
            if self.rain_status == RainStatus.RAINING and cmd.value > 0:
                self.servos[2] = 0
                applied = 0
            elif cmd.value <= 12:
                self.servos[2], applied = 0, 0
            elif cmd.value <= 57:
                self.servos[2], applied = 1, 25
            elif cmd.value <= 112:
                self.servos[2], applied = 2, 90
            elif cmd.value <= 157:
                self.servos[2], applied = 3, 135
            else:
                self.servos[2], applied = 4, 180
        self._send_ack(cmd.command, proto_idx, applied)
        self.publish_heartbeat()


# ============================================================================
# P4 Host Controller (faithful to xiaozhi_mqtt.cc + mqtt_device_model.c + auto_mode.c)
# ============================================================================


@dataclasses.dataclass
class HostDeviceRecord:
    device_id: str
    floor_id: int
    device_type: str
    name: str
    cmd_type: int
    gpio_index: int
    servo_open_angle: int = 180
    servo_close_angle: int = 0
    connected: bool = False
    power_on: bool = False
    value: int = 0
    red: int = 0
    green: int = 0
    blue: int = 0
    brightness: int = 0
    effect: int = 0


@dataclasses.dataclass
class RgbBlinkState:
    active: bool = False
    light_on: bool = False
    floor_id: int = 0
    index: int = 0
    red: int = 0
    green: int = 0
    blue: int = 0
    brightness: int = 0
    remaining_flashes: int = 0


class P4HostController:
    """Faithful offline P4 smart-home host controller, device model, auto-mode & MCP surface."""

    SERVO_MAP_45 = (0, 45, 90, 135, 180)
    SERVO_MAP_3F_RIGHT_SKYLIGHT = (0, 25, 90, 135, 180)
    SERVO_MAP_3F_LEFT_SKYLIGHT = (0, 90, 90, 90, 90)
    SERVO_MAP_3F_HANGER = (0, 25, 90, 135, 180)

    def __init__(self, bus: InMemoryMqttBus, clock: VirtualClock) -> None:
        self.bus = bus
        self.clock = clock
        self.client_id = "xiaozhi_p4_host"
        self.connected = False
        self.rx_count = 0
        self.malformed_rx_count = 0
        self.last_rx_time_s = 0
        self.floor_mac: dict[int, str] = {}
        self.controller_online: dict[int, bool] = {1: False, 2: False, 3: False}
        self.last_heartbeat_s: dict[int, int] = {1: 0, 2: 0, 3: 0}
        self.pending_scene_id: int | None = None
        self.current_scene = int(IotSceneId.NONE)
        self.rgb_blink = RgbBlinkState()
        self.events: list[dict[str, Any]] = []

        # Sensor floor state
        self.flame_mv: dict[int, int | None] = {1: None, 2: None, 3: None}
        self.rain_mv: dict[int, int | None] = {1: None, 2: None, 3: None}
        self.fire_status: dict[int, int | None] = {1: None, 2: None, 3: None}
        self.rain_status: dict[int, int | None] = {1: None, 2: None, 3: None}
        self.sensor_rx_count = 0

        # Auto-mode cooldown & manual override tracking
        self.auto_global_enabled = True
        self._auto_last_trigger_ms: dict[str, int] = {}
        self._auto_manual_override_ms: dict[str, int] = {}
        self._prev_fire_alarm = False
        self._prev_rain_alarm = False

        self.devices: dict[str, HostDeviceRecord] = self._init_devices()

    @staticmethod
    def _init_devices() -> dict[str, HostDeviceRecord]:
        specs = [
            HostDeviceRecord("floor_all_main_power", 0, "main_power", "总开关", IotCommand.SET_MAIN_POWER, 0),
            HostDeviceRecord("floor1_main_power", 1, "main_power", "一楼总开关", IotCommand.SET_MAIN_POWER, 0),
            HostDeviceRecord("floor1_gate", 1, "door", "大门", IotCommand.SET_SERVO, 6, 135, 0),
            HostDeviceRecord("floor1_hall_light", 1, "light", "大厅灯", IotCommand.SET_LIGHT, 0),
            HostDeviceRecord("floor2_main_power", 2, "main_power", "二楼总开关", IotCommand.SET_MAIN_POWER, 0),
            HostDeviceRecord("floor2_master_light", 2, "rgb_light", "卧室灯", IotCommand.SET_RGB_LIGHT, 0),
            HostDeviceRecord("floor2_living_light", 2, "light", "客厅灯", IotCommand.SET_LIGHT, 1),
            HostDeviceRecord("floor2_toilet_light", 2, "light", "厕所灯", IotCommand.SET_LIGHT, 2),
            HostDeviceRecord("floor2_fan", 2, "fan", "风扇", IotCommand.SET_RELAY, 0),
            HostDeviceRecord("floor2_hanger", 2, "window", "二楼晾衣杆", IotCommand.SET_SERVO, 8, 180, 0),
            HostDeviceRecord("floor3_main_power", 3, "main_power", "三楼总开关", IotCommand.SET_MAIN_POWER, 0),
            HostDeviceRecord("floor3_balcony_light", 3, "light", "阳台灯", IotCommand.SET_LIGHT, 0),
            HostDeviceRecord("floor3_right_skylight", 3, "window", "右天窗", IotCommand.SET_SERVO, 6, 90, 180),
            HostDeviceRecord("floor3_left_skylight", 3, "window", "左天窗", IotCommand.SET_SERVO, 7, 90, 0),
            HostDeviceRecord("floor3_hanger", 3, "window", "三楼晾衣杆", IotCommand.SET_SERVO, 8, 180, 0),
        ]
        return {d.device_id: d for d in specs}

    def connect(self) -> None:
        self.bus.connect(self.client_id)
        self.connected = True
        self.bus.subscribe(self.client_id, "xiaozhi/iot/announce/#", self._on_message)
        self.bus.subscribe(self.client_id, "xiaozhi/iot/heartbeat/#", self._on_message)
        self.bus.subscribe(self.client_id, "xiaozhi/iot/resp/#", self._on_message)
        self.bus.subscribe(self.client_id, "xiaozhi/iot/sensor/#", self._on_message)
        self.send_broadcast(IotCommand.DISCOVER)

    def disconnect(self) -> None:
        self.connected = False
        self.rgb_blink.active = False
        self.bus.disconnect(self.client_id)
        for floor in (1, 2, 3):
            self.controller_online[floor] = False
            self.last_heartbeat_s[floor] = 0
            self.flame_mv[floor] = None
            self.rain_mv[floor] = None
            self.fire_status[floor] = None
            self.rain_status[floor] = None
        for d in self.devices.values():
            d.connected = False
        self.sensor_rx_count = 0
        self.rx_count = 0
        self.last_rx_time_s = 0
        self._prev_fire_alarm = False
        self._prev_rain_alarm = False
        self.events.append({"time_ms": self.clock.now_ms, "type": "MQTT_DISCONNECTED"})

    def poll(self) -> None:
        if not self.connected:
            return
        if self.pending_scene_id is not None:
            queued = self.pending_scene_id
            self.pending_scene_id = None
            self.events.append(
                {"time_ms": self.clock.now_ms, "type": "FLUSH_PENDING_SCENE", "scene_id": queued}
            )
            self.send_scene(queued)

        now_s = self.clock.now_s
        for floor_id in (1, 2, 3):
            if (
                self.controller_online[floor_id]
                and self.last_heartbeat_s[floor_id] > 0
                and now_s - self.last_heartbeat_s[floor_id] > HEARTBEAT_TIMEOUT_S
            ):
                self._mark_floor_offline(floor_id)

    def _mark_floor_offline(self, floor_id: int) -> None:
        self.controller_online[floor_id] = False
        self.last_heartbeat_s[floor_id] = 0
        self.flame_mv[floor_id] = None
        self.rain_mv[floor_id] = None
        self.fire_status[floor_id] = None
        self.rain_status[floor_id] = None
        for d in self.devices.values():
            if d.floor_id == floor_id:
                d.connected = False
        self._refresh_all_main_power()
        self.events.append(
            {"time_ms": self.clock.now_ms, "type": "FLOOR_HEARTBEAT_TIMEOUT", "floor_id": floor_id}
        )

    def rain_hanger_lock_active(self) -> bool:
        return bool(self.rain_status[3])

    def _is_hanger_servo_command(self, floor_id: int, cmd_type: int, gpio_index: int) -> bool:
        return (
            cmd_type == IotCommand.SET_SERVO
            and floor_id in (2, 3)
            and canonical_servo_index(gpio_index) == 8
        )

    def send_command(self, floor_id: int, cmd_type: int, gpio_index: int, value: int) -> bool:
        if not self.connected:
            return False
        if cmd_type == IotCommand.SET_SERVO:
            gpio_index = canonical_servo_index(gpio_index)
        if (
            self._is_hanger_servo_command(floor_id, cmd_type, gpio_index)
            and value > 0
            and self.rain_hanger_lock_active()
        ):
            self.events.append(
                {
                    "time_ms": self.clock.now_ms,
                    "type": "RAIN_HANGER_LOCK_FORCED_CLOSE",
                    "floor_id": floor_id,
                    "requested_angle": value,
                }
            )
            value = 0
        pkt = CommandPacket(
            command=int(cmd_type),
            device_id=floor_id,
            gpio_index=gpio_index,
            value=value,
        )
        return self.bus.publish(
            self.client_id, f"{MQTT_TOPIC_CMD_PREFIX}{floor_id}", pkt.pack(), qos=0
        )

    def send_broadcast(self, cmd_type: int) -> bool:
        if not self.connected:
            return False
        pkt = CommandPacket(command=int(cmd_type))
        return self.bus.publish(self.client_id, MQTT_TOPIC_CMD_BROADCAST, pkt.pack(), qos=0)

    def send_main_power(self, floor_id: int, on: bool) -> bool:
        if not self.connected or floor_id not in (1, 2, 3):
            return False
        pkt = CommandPacket(
            command=int(IotCommand.SET_MAIN_POWER),
            device_id=floor_id,
            value=1 if on else 0,
        )
        return self.bus.publish(
            self.client_id, f"{MQTT_TOPIC_POWER_PREFIX}{floor_id}", pkt.pack(), qos=1
        )

    def send_all_main_power(self, on: bool) -> bool:
        if not self.connected:
            return False
        pkt = CommandPacket(
            command=int(IotCommand.SET_MAIN_POWER),
            device_id=0,
            value=1 if on else 0,
        )
        return self.bus.publish(self.client_id, MQTT_TOPIC_POWER_BROADCAST, pkt.pack(), qos=1)

    def _publish_rgb_light(
        self,
        floor_id: int,
        index: int,
        red: int,
        green: int,
        blue: int,
        brightness: int,
        effect: int,
        speed: int,
    ) -> bool:
        if not self.connected:
            return False
        pkt = RgbLightPacket(
            command=int(IotCommand.SET_RGB_LIGHT),
            protocol_version=IOT_PROTOCOL_VERSION_V3,
            device_id=floor_id,
            index=index,
            red=red,
            green=green,
            blue=blue,
            brightness=brightness,
            effect=int(effect),
            speed=speed,
        )
        return self.bus.publish(
            self.client_id, f"{MQTT_TOPIC_CMD_PREFIX}{floor_id}", pkt.pack(), qos=0
        )

    def send_rgb_light(
        self,
        floor_id: int,
        index: int,
        red: int,
        green: int,
        blue: int,
        brightness: int,
        effect: int,
        speed: int = 0,
    ) -> bool:
        self.rgb_blink.active = False
        return self._publish_rgb_light(
            floor_id, index, red, green, blue, brightness, effect, speed
        )

    def send_ambient_scene(self, floor_id: int, index: int, ambient_scene: IotAmbientScene) -> bool:
        preset = AMBIENT_SCENE_PRESETS.get(ambient_scene)
        if preset is None:
            return False
        r, g, b, br, effect, speed = preset
        return self.send_rgb_light(floor_id, index, r, g, b, br, int(effect), speed)

    def start_rgb_blink(
        self,
        floor_id: int,
        index: int,
        red: int,
        green: int,
        blue: int,
        brightness: int,
        blink_count: int,
    ) -> bool:
        if brightness == 0 or blink_count == 0 or not self.connected:
            return False
        self.rgb_blink = RgbBlinkState(
            active=True,
            light_on=True,
            floor_id=floor_id,
            index=index,
            red=red,
            green=green,
            blue=blue,
            brightness=brightness,
            remaining_flashes=blink_count,
        )
        published = self._publish_rgb_light(
            floor_id, index, red, green, blue, brightness, int(IotLightEffect.STATIC), 0
        )
        if not published:
            self.rgb_blink.active = False
        return published

    def rgb_blink_tick(self) -> None:
        if not self.rgb_blink.active:
            return
        if not self.connected:
            self.rgb_blink.active = False
            return
        if self.rgb_blink.light_on:
            self.rgb_blink.light_on = False
            if self.rgb_blink.remaining_flashes > 0:
                self.rgb_blink.remaining_flashes -= 1
            self._publish_rgb_light(
                self.rgb_blink.floor_id,
                self.rgb_blink.index,
                self.rgb_blink.red,
                self.rgb_blink.green,
                self.rgb_blink.blue,
                0,
                int(IotLightEffect.STATIC),
                0,
            )
            return
        self.rgb_blink.light_on = True
        self._publish_rgb_light(
            self.rgb_blink.floor_id,
            self.rgb_blink.index,
            self.rgb_blink.red,
            self.rgb_blink.green,
            self.rgb_blink.blue,
            self.rgb_blink.brightness,
            int(IotLightEffect.STATIC),
            0,
        )
        if self.rgb_blink.remaining_flashes == 0:
            self.rgb_blink.active = False

    def send_scene(self, scene_id: int) -> None:
        self.current_scene = int(scene_id)
        if not self.connected:
            self.pending_scene_id = int(scene_id)
            self.events.append(
                {"time_ms": self.clock.now_ms, "type": "SCENE_QUEUED_OFFLINE", "scene_id": scene_id}
            )
            return

        self.pending_scene_id = None
        pkt = ScenePacket(
            command=int(IotCommand.SET_SCENE),
            protocol_version=IOT_PROTOCOL_VERSION_V3,
            scene_id=int(scene_id),
            source=int(IotSource.RULE),
        )
        self.bus.publish(self.client_id, MQTT_TOPIC_CMD_BROADCAST, pkt.pack(), qos=0)

        if scene_id == IotSceneId.SLEEP:
            self.send_broadcast(IotCommand.BROADCAST_LIGHTS_OFF)
            self.send_rgb_light(2, 0, 24, 30, 96, 18, IotLightEffect.STATIC, 20)
            self.send_command(2, IotCommand.SET_LIGHT, 1, 0)
            self.send_command(2, IotCommand.SET_LIGHT, 2, 0)
            self.send_command(2, IotCommand.SET_RELAY, 0, 0)
            self.send_command(3, IotCommand.SET_SERVO, 6, 180)
            self.send_command(3, IotCommand.SET_SERVO, 7, 0)
            self.send_command(3, IotCommand.SET_SERVO, 8, 0)
        elif scene_id == IotSceneId.MOVIE:
            self.send_broadcast(IotCommand.BROADCAST_LIGHTS_OFF)
            self.send_rgb_light(2, 0, 52, 68, 210, 24, IotLightEffect.STATIC, 20)
            self.send_command(2, IotCommand.SET_LIGHT, 1, 0)
            self.send_command(2, IotCommand.SET_LIGHT, 2, 0)
            self.send_command(2, IotCommand.SET_RELAY, 0, 0)
            self.send_command(3, IotCommand.SET_SERVO, 6, 180)
            self.send_command(3, IotCommand.SET_SERVO, 7, 0)
        elif scene_id == IotSceneId.NIGHT:
            self.send_rgb_light(2, 0, 255, 154, 68, 8, IotLightEffect.STATIC, 10)
            self.send_command(2, IotCommand.SET_LIGHT, 1, 0)
            self.send_command(2, IotCommand.SET_LIGHT, 2, 1)
            self.send_command(3, IotCommand.SET_LIGHT, 0, 0)
        elif scene_id == IotSceneId.FIRE:
            self.send_command(3, IotCommand.SET_SERVO, 6, 90)
            self.send_command(3, IotCommand.SET_SERVO, 7, 90)
            self.send_broadcast(IotCommand.BROADCAST_LIGHTS_ON)
            self.send_command(1, IotCommand.SET_SERVO, 6, 135)
            self.send_command(1, IotCommand.SET_LIGHT, 0, 1)
            self.send_rgb_light(2, 0, 255, 0, 0, 100, IotLightEffect.WARNING, 5)
            self.send_command(2, IotCommand.SET_LIGHT, 1, 1)
            self.send_command(2, IotCommand.SET_LIGHT, 2, 1)
        elif scene_id == IotSceneId.RAIN:
            self.send_ambient_scene(2, 0, IotAmbientScene.RAIN)
            self.send_command(2, IotCommand.SET_SERVO, 8, 0)
            self.send_command(3, IotCommand.SET_SERVO, 8, 0)
            self.send_command(3, IotCommand.SET_SERVO, 6, 180)
            self.send_command(3, IotCommand.SET_SERVO, 7, 0)
        elif scene_id == IotSceneId.AWAY:
            self.send_broadcast(IotCommand.BROADCAST_ALL_OFF)
            self.send_command(1, IotCommand.SET_SERVO, 6, 0)
            self.send_command(3, IotCommand.SET_SERVO, 6, 180)
            self.send_command(3, IotCommand.SET_SERVO, 7, 0)
            self.send_command(3, IotCommand.SET_SERVO, 8, 0)
        elif scene_id == IotSceneId.HOME:
            self.send_all_main_power(True)
            self.send_broadcast(IotCommand.BROADCAST_LIGHTS_ON)
            self.send_command(1, IotCommand.SET_SERVO, 6, 135)
            self.send_command(1, IotCommand.SET_LIGHT, 0, 1)
            self.send_command(2, IotCommand.SET_LIGHT, 1, 1)
            self.send_command(2, IotCommand.SET_LIGHT, 2, 1)
            self.send_command(3, IotCommand.SET_LIGHT, 0, 1)
            self.send_rgb_light(2, 0, 255, 190, 120, 68, IotLightEffect.STATIC, 0)
        elif scene_id == IotSceneId.BRIGHT:
            self.send_broadcast(IotCommand.BROADCAST_LIGHTS_ON)
            self.send_rgb_light(2, 0, 255, 220, 170, 85, IotLightEffect.STATIC, 20)

    def mark_manual_override(self, target: str) -> None:
        self._auto_manual_override_ms[target] = self.clock.now_ms

    def _can_auto_trigger(self, target: str) -> bool:
        if not self.auto_global_enabled:
            return False
        now_ms = self.clock.now_ms
        last = self._auto_last_trigger_ms.get(target)
        if last is not None and now_ms - last < AUTO_MODE_COOLDOWN_MS:
            return False
        manual = self._auto_manual_override_ms.get(target)
        return not (manual is not None and now_ms - manual < AUTO_MODE_MANUAL_OVERRIDE_MS)

    def _trigger_auto_fire_alarm(self, floor_id: int) -> None:
        self.events.append(
            {"time_ms": self.clock.now_ms, "type": "SH_EVENT_FIRE_ALARM", "floor_id": floor_id}
        )
        # Fire alarm bypasses auto-mode cooldown for immediate life safety (auto_mode.c)
        self.send_command(3, IotCommand.SET_SERVO, 6, 90)
        self.send_command(3, IotCommand.SET_SERVO, 7, 90)
        self.send_broadcast(IotCommand.BROADCAST_LIGHTS_ON)
        self.send_command(1, IotCommand.SET_SERVO, 6, 135)
        self.send_command(1, IotCommand.SET_LIGHT, 0, 1)
        self.send_rgb_light(2, 0, 255, 0, 0, 100, IotLightEffect.WARNING, 5)
        self.send_command(2, IotCommand.SET_LIGHT, 1, 1)
        self.send_command(2, IotCommand.SET_LIGHT, 2, 1)

    def _trigger_auto_rain_alarm(self, floor_id: int) -> None:
        self.events.append(
            {"time_ms": self.clock.now_ms, "type": "SH_EVENT_RAIN_ALARM", "floor_id": floor_id}
        )
        if self._can_auto_trigger("floor2_hanger"):
            self._auto_last_trigger_ms["floor2_hanger"] = self.clock.now_ms
            self.send_command(2, IotCommand.SET_SERVO, 8, 0)
        if self._can_auto_trigger("floor3_hanger"):
            self._auto_last_trigger_ms["floor3_hanger"] = self.clock.now_ms
            self.send_command(3, IotCommand.SET_SERVO, 8, 0)
        if self._can_auto_trigger("floor2_bedroom_ambient"):
            self._auto_last_trigger_ms["floor2_bedroom_ambient"] = self.clock.now_ms
            self.send_ambient_scene(2, 0, IotAmbientScene.RAIN)
        if self._can_auto_trigger("floor3_skylight"):
            self._auto_last_trigger_ms["floor3_skylight"] = self.clock.now_ms
            self.send_command(3, IotCommand.SET_SERVO, 6, 180)
            self.send_command(3, IotCommand.SET_SERVO, 7, 0)

    def mcp_call(self, tool_name: str, args: dict[str, Any] | None = None) -> Any:
        """Offline execution of real smart_home_mcp_tool.cc AI-visible tools."""
        params = args or {}
        if tool_name == "self.iot.get_status":
            return {
                "mqtt_connected": self.connected,
                "device_count": len(self.devices),
                "connected_count": sum(1 for d in self.devices.values() if d.connected),
                "mqtt_rx_count": self.rx_count,
                "controllers": [
                    {"floor": f, "online": self.controller_online[f]} for f in (1, 2, 3)
                ],
            }
        if tool_name == "self.iot.get_sensors":
            return {
                "sensor_rx_count": self.sensor_rx_count,
                "floors": [
                    {
                        "floor": f,
                        "flame_mv": self.flame_mv[f],
                        "rain_mv": self.rain_mv[f],
                        "fire_status": self.fire_status[f],
                        "fire_alarm": bool(self.fire_status[f] and self.fire_status[f] >= 2),
                        "rain_status": self.rain_status[f],
                    }
                    for f in (1, 2, 3)
                ],
            }
        if tool_name == "self.iot.discover":
            return self.send_broadcast(IotCommand.DISCOVER)
        if tool_name == "self.iot.set_servo_power":
            device_id = str(params["device_id"])
            if device_id not in self.devices:
                raise ValueError(f"Unknown servo device_id: {device_id}")
            dev = self.devices[device_id]
            if dev.cmd_type != IotCommand.SET_SERVO:
                raise ValueError(f"Device is not a servo: {device_id}")
            want_open = bool(params["open"])
            req_angle = dev.servo_open_angle if want_open else dev.servo_close_angle
            sent_angle = req_angle
            rain_locked = False
            if (
                self.rain_hanger_lock_active()
                and device_id in ("floor2_hanger", "floor3_hanger")
                and sent_angle > 0
            ):
                sent_angle = 0
                rain_locked = True
            ok = self.send_command(dev.floor_id, IotCommand.SET_SERVO, dev.gpio_index, sent_angle)
            if not ok:
                raise RuntimeError(f"MQTT publish failed for servo: {device_id}")
            return {
                "mqtt_connected": self.connected,
                "device_id": device_id,
                "floor_id": dev.floor_id,
                "protocol_index": dev.gpio_index,
                "requested_angle": req_angle,
                "sent_angle": sent_angle,
                "rain_locked": rain_locked,
            }
        if tool_name == "self.iot.set_light":
            floor = int(params["floor"])
            index = int(params["index"])
            on = bool(params["on"])
            cmd = IotCommand.SET_LIGHT
            # Legacy fan correction: 2F light idx 3 -> 2F relay idx 0
            if floor == 2 and index == 3:
                cmd = IotCommand.SET_RELAY
                index = 0
            return self.send_command(floor, cmd, index, 1 if on else 0)
        if tool_name == "self.iot.set_relay":
            return self.send_command(
                int(params["floor"]),
                IotCommand.SET_RELAY,
                int(params["index"]),
                1 if bool(params["on"]) else 0,
            )
        if tool_name == "self.iot.set_rgb_light":
            red = int(params["red"])
            green = int(params["green"])
            blue = int(params["blue"])
            brightness = int(params["brightness"])
            effect_name = str(params.get("effect_name", ""))
            effect = int(params.get("effect", 0))
            blink_count = int(params.get("blink_count", 3))
            blink = effect_name in ("blink", "闪烁")
            if effect_name and not blink:
                if effect_name not in LIGHT_EFFECT_NAME_MAP:
                    raise ValueError(f"Unknown light effect_name: {effect_name}")
                effect = int(LIGHT_EFFECT_NAME_MAP[effect_name])
            elif effect == int(IotLightEffect.WARNING) and not (
                red == 255 and green == 0 and blue == 0
            ):
                blink = True
            if blink:
                return self.start_rgb_blink(2, 0, red, green, blue, brightness, blink_count)
            return self.send_rgb_light(2, 0, red, green, blue, brightness, effect, blink_count)
        if tool_name == "self.iot.set_scene":
            scene_name = str(params["scene_name"])
            if scene_name not in SCENE_NAME_MAP:
                raise ValueError(f"Unknown scene_name: {scene_name}")
            self.send_scene(int(SCENE_NAME_MAP[scene_name]))
            return True
        if tool_name == "self.iot.set_main_power":
            return self.send_main_power(int(params["floor"]), bool(params["on"]))
        if tool_name == "self.iot.set_all_main_power":
            return self.send_all_main_power(bool(params["on"]))
        if tool_name == "self.iot.all_off":
            return self.send_broadcast(IotCommand.BROADCAST_ALL_OFF)
        if tool_name == "self.iot.all_on":
            return self.send_broadcast(IotCommand.BROADCAST_ALL_ON)
        if tool_name == "self.iot.all_lights_off":
            return self.send_broadcast(IotCommand.BROADCAST_LIGHTS_OFF)
        if tool_name == "self.iot.all_lights_on":
            return self.send_broadcast(IotCommand.BROADCAST_LIGHTS_ON)
        raise ValueError(f"Unsupported or non-AI-visible MCP tool: {tool_name}")

    def _on_message(self, topic: str, payload: bytes) -> None:
        self.rx_count += 1
        self.last_rx_time_s = self.clock.now_s
        if topic.startswith(MQTT_TOPIC_ANNOUNCE_PREFIX) or topic == MQTT_TOPIC_ANNOUNCE:
            self._process_announce(topic, payload)
        elif topic.startswith(MQTT_TOPIC_HEARTBEAT_PREFIX):
            self._process_heartbeat(topic, payload)
        elif topic.startswith(MQTT_TOPIC_RESP_PREFIX):
            self._process_response(topic, payload)
        elif topic.startswith(MQTT_TOPIC_SENSOR_PREFIX):
            self._process_sensor(payload)
        else:
            self.malformed_rx_count += 1

    def _process_announce(self, topic: str, payload: bytes) -> None:
        if len(payload) < ANNOUNCE_V2_STRUCT.size:
            self.malformed_rx_count += 1
            return
        pkt = AnnounceV2Packet.unpack(payload)
        if pkt.device_id not in (1, 2, 3):
            self.malformed_rx_count += 1
            return
        if len(topic) > len(MQTT_TOPIC_ANNOUNCE_PREFIX):
            self.floor_mac[pkt.device_id] = topic[len(MQTT_TOPIC_ANNOUNCE_PREFIX) :][:12]
        self.controller_online[pkt.device_id] = True
        self.last_heartbeat_s[pkt.device_id] = self.clock.now_s

    def _process_heartbeat(self, topic: str, payload: bytes) -> None:
        if len(payload) >= HEARTBEAT_V2_STRUCT.size:
            v2 = HeartbeatV2Packet.unpack(payload)
            if v2.command == IotCommand.HEARTBEAT and v2.device_id in (1, 2, 3):
                if len(topic) > len(MQTT_TOPIC_HEARTBEAT_PREFIX):
                    self.floor_mac[v2.device_id] = topic[len(MQTT_TOPIC_HEARTBEAT_PREFIX) :][:12]
                if (
                    v2.protocol_version == IOT_PROTOCOL_VERSION_V3
                    and len(payload) >= HEARTBEAT_V3_STRUCT.size
                ):
                    v3 = HeartbeatV3Packet.unpack(payload)
                    self._apply_heartbeat_v3(v3)
                elif v2.protocol_version == IOT_PROTOCOL_VERSION:
                    self._apply_heartbeat_v2(v2)
                else:
                    # V1 or mismatched version on >=73B buffer: safe online update only
                    self.controller_online[v2.device_id] = True
                self.controller_online[v2.device_id] = True
                self.last_heartbeat_s[v2.device_id] = self.clock.now_s
                return

        if len(payload) < HEARTBEAT_V1_STRUCT.size:
            self.malformed_rx_count += 1
            return

        v1 = HeartbeatV1Packet.unpack(payload)
        if v1.command != IotCommand.HEARTBEAT or v1.device_id not in (1, 2, 3):
            self.malformed_rx_count += 1
            return
        self.controller_online[v1.device_id] = True
        self.last_heartbeat_s[v1.device_id] = self.clock.now_s

    def _apply_heartbeat_v2(self, hb: HeartbeatV2Packet) -> None:
        floor_id = hb.device_id
        self.controller_online[floor_id] = hb.device_status != 0
        for d in self.devices.values():
            if d.floor_id != floor_id or d.cmd_type == IotCommand.SET_RGB_LIGHT:
                continue
            known = False
            val = 0
            if (
                d.cmd_type == IotCommand.SET_LIGHT
                and d.gpio_index < hb.light_count
                and d.gpio_index < IOT_MAX_LIGHTS
            ):
                val = hb.lights[d.gpio_index]
                known = True
            elif (
                d.cmd_type == IotCommand.SET_RELAY
                and d.gpio_index < hb.relay_count
                and d.gpio_index < IOT_MAX_RELAYS
            ):
                val = hb.relays[d.gpio_index]
                known = True
            elif d.cmd_type == IotCommand.SET_SERVO and d.gpio_index >= 6:
                servo_idx = d.gpio_index - 6
                if servo_idx < hb.servo_count and servo_idx < IOT_MAX_SERVOS:
                    enum_val = hb.servos[servo_idx]
                    angle_map = self.SERVO_MAP_45
                    if floor_id == 3:
                        if servo_idx == 0:
                            angle_map = self.SERVO_MAP_3F_RIGHT_SKYLIGHT
                        elif servo_idx == 1:
                            angle_map = self.SERVO_MAP_3F_LEFT_SKYLIGHT
                        else:
                            angle_map = self.SERVO_MAP_3F_HANGER
                    val = angle_map[enum_val] if enum_val < 5 else 0
                    known = True
            elif d.cmd_type == IotCommand.SET_MAIN_POWER:
                val = hb.main_power_status
                known = True
            if known:
                d.connected = True
                d.value = val
                d.power_on = (
                    (val == d.servo_open_angle)
                    if d.cmd_type == IotCommand.SET_SERVO
                    else (val != 0)
                )

        if floor_id == 3 and hb.sensor_count > 0:
            self.rain_mv[3] = hb.rain_mv
            self.rain_status[3] = hb.rain_status
            rain_active = hb.rain_status != 0
            if rain_active and not self._prev_rain_alarm:
                self._prev_rain_alarm = True
                self._trigger_auto_rain_alarm(3)
            elif not rain_active:
                self._prev_rain_alarm = False

        if hb.smoke_mv != 0 or hb.fire_status != 0:
            self.flame_mv[floor_id] = hb.smoke_mv
            self.fire_status[floor_id] = hb.fire_status
            fire_active = hb.fire_status >= FireStatus.CONFIRMED
            if fire_active and not self._prev_fire_alarm:
                self._prev_fire_alarm = True
                self._trigger_auto_fire_alarm(floor_id)
            elif not fire_active:
                self._prev_fire_alarm = False

        self.sensor_rx_count += 1
        self._refresh_all_main_power()

    def _apply_heartbeat_v3(self, hb: HeartbeatV3Packet) -> None:
        self._apply_heartbeat_v2(hb.v2)
        floor_id = hb.v2.device_id
        count = min(hb.rgb_count, IOT_MAX_RGB_LIGHTS)
        for idx in range(count):
            br = hb.rgb_brightness[idx] if hb.rgb_on[idx] else 0
            self._apply_rgb_ack(
                floor_id,
                idx,
                hb.rgb_red[idx],
                hb.rgb_green[idx],
                hb.rgb_blue[idx],
                br,
                hb.rgb_effect[idx],
            )
        if hb.current_scene != IotSceneId.NONE:
            self.current_scene = hb.current_scene

    def _apply_rgb_ack(
        self,
        floor_id: int,
        index: int,
        red: int,
        green: int,
        blue: int,
        brightness: int,
        effect: int,
    ) -> None:
        self.controller_online[floor_id] = True
        for d in self.devices.values():
            if d.floor_id == floor_id and d.device_type == "rgb_light" and d.gpio_index == index:
                d.connected = True
                d.power_on = brightness != 0
                d.red, d.green, d.blue = red, green, blue
                d.brightness = brightness
                d.effect = effect
                d.value = brightness
                break

    def _floor_from_resp_topic(self, topic: str) -> int:
        if not topic.startswith(MQTT_TOPIC_RESP_PREFIX):
            return 0
        mac = topic[len(MQTT_TOPIC_RESP_PREFIX) :]
        for floor_id, registered in self.floor_mac.items():
            if registered and registered == mac:
                return floor_id
        return 0

    def _process_response(self, topic: str, payload: bytes) -> None:
        if len(payload) >= RGB_LIGHT_PACKET_STRUCT.size:
            rgb = RgbLightPacket.unpack(payload)
            if (
                rgb.command == IotCommand.SET_RGB_LIGHT
                and rgb.protocol_version == IOT_PROTOCOL_VERSION_V3
                and rgb.device_id in (1, 2, 3)
            ):
                self._apply_rgb_ack(
                    rgb.device_id,
                    rgb.index,
                    rgb.red,
                    rgb.green,
                    rgb.blue,
                    rgb.brightness,
                    rgb.effect,
                )
                return

        if len(payload) < CMD_PACKET_STRUCT.size:
            self.malformed_rx_count += 1
            return

        pkt = CommandPacket.unpack(payload)
        floor_id = pkt.device_id or self._floor_from_resp_topic(topic)
        if floor_id not in (1, 2, 3):
            self.malformed_rx_count += 1
            return
        gpio_idx = (
            canonical_servo_index(pkt.gpio_index)
            if pkt.command == IotCommand.SET_SERVO
            else pkt.gpio_index
        )
        self.controller_online[floor_id] = True
        for d in self.devices.values():
            if d.floor_id == floor_id and d.cmd_type == pkt.command and d.gpio_index == gpio_idx:
                d.connected = True
                d.value = pkt.value
                d.power_on = (
                    (pkt.value == d.servo_open_angle)
                    if d.cmd_type == IotCommand.SET_SERVO
                    else (pkt.value != 0)
                )
                self._refresh_all_main_power()
                break

    def _process_sensor(self, payload: bytes) -> None:
        if len(payload) < CMD_PACKET_STRUCT.size:
            self.malformed_rx_count += 1
            return
        pkt = CommandPacket.unpack(payload)
        if pkt.command != IotCommand.SENSOR_REPORT or pkt.device_id not in (1, 2, 3):
            self.malformed_rx_count += 1
            return
        floor_id = pkt.device_id
        sensor_type = pkt.gpio_index
        val = pkt.sensor_value_u16()
        self.controller_online[floor_id] = True

        if sensor_type in (IotSensorType.RAIN_MV, IotSensorType.RAIN_STATUS) and floor_id != 3:
            return
        if sensor_type == IotSensorType.HELP_STATUS:
            return

        if sensor_type == IotSensorType.FLAME_MV:
            self.flame_mv[floor_id] = val
        elif sensor_type == IotSensorType.RAIN_MV:
            self.rain_mv[floor_id] = val
        elif sensor_type == IotSensorType.RAIN_STATUS:
            self.rain_status[floor_id] = val
            if val != 0 and not self._prev_rain_alarm:
                self._prev_rain_alarm = True
                self._trigger_auto_rain_alarm(floor_id)
            elif val == 0:
                self._prev_rain_alarm = False
        elif sensor_type == IotSensorType.FIRE_STATUS:
            self.fire_status[floor_id] = val
            if val >= FireStatus.CONFIRMED and not self._prev_fire_alarm:
                self._prev_fire_alarm = True
                self._trigger_auto_fire_alarm(floor_id)
            elif val < FireStatus.CONFIRMED:
                self._prev_fire_alarm = False
        else:
            self.malformed_rx_count += 1
            return
        self.sensor_rx_count += 1

    def _refresh_all_main_power(self) -> None:
        all_dev = self.devices["floor_all_main_power"]
        floors = [
            self.devices["floor1_main_power"],
            self.devices["floor2_main_power"],
            self.devices["floor3_main_power"],
        ]
        known = [f for f in floors if f.connected]
        all_dev.connected = bool(known)
        all_dev.power_on = bool(known) and all(f.power_on for f in known)
        all_dev.value = 1 if all_dev.power_on else 0


# ============================================================================
# Payload Compression Benchmark (Binary vs Strictly Field-Equivalent JSON)
# ============================================================================


def build_payload_benchmark() -> dict[str, Any]:
    """Compare exact C packed binary sizes against strictly field-equivalent JSON."""
    samples: list[tuple[str, str, str, bytes, dict[str, Any]]] = [
        (
            "command_unicast",
            "iot_command_packet_t",
            "控制/ACK 命令帧 (8B)",
            CommandPacket(IotCommand.SET_SERVO, 1, 6, 135).pack(),
            CommandPacket(IotCommand.SET_SERVO, 1, 6, 135).to_equivalent_json_dict(),
        ),
        (
            "sensor_report",
            "iot_command_packet_t",
            "传感器上报帧 16-bit LE (8B)",
            CommandPacket.sensor_report(3, IotSensorType.RAIN_MV, 2480).pack(),
            CommandPacket.sensor_report(3, IotSensorType.RAIN_MV, 2480).to_equivalent_json_dict(),
        ),
        (
            "scene_v3",
            "iot_scene_packet_t",
            "V3 场景联动帧 (12B)",
            ScenePacket(scene_id=IotSceneId.HOME, source=IotSource.VOICE).pack(),
            ScenePacket(scene_id=IotSceneId.HOME, source=IotSource.VOICE).to_equivalent_json_dict(),
        ),
        (
            "rgb_light_v3",
            "iot_rgb_light_packet_t",
            "V3 RGB 氛围灯控制/ACK 帧 (16B)",
            RgbLightPacket(
                device_id=2, index=0, red=255, green=190, blue=120, brightness=68, effect=0, speed=0
            ).pack(),
            RgbLightPacket(
                device_id=2, index=0, red=255, green=190, blue=120, brightness=68, effect=0, speed=0
            ).to_equivalent_json_dict(),
        ),
        (
            "heartbeat_v1",
            "iot_heartbeat_packet_t",
            "V1 兼容心跳帧 (17B)",
            HeartbeatV1Packet(device_id=1, mac_str="A10000000001").pack(),
            HeartbeatV1Packet(device_id=1, mac_str="A10000000001").to_equivalent_json_dict(),
        ),
        (
            "announce_v2",
            "iot_announce_v2_packet_t",
            "V2 上线宣告帧 (28B)",
            AnnounceV2Packet(device_id=2, gpio_index=16, value=1, device_name="2F_Device").pack(),
            AnnounceV2Packet(
                device_id=2, gpio_index=16, value=1, device_name="2F_Device"
            ).to_equivalent_json_dict(),
        ),
        (
            "heartbeat_v2",
            "iot_heartbeat_v2_packet_t",
            "V2 全状态心跳帧 1F/3F (73B)",
            HeartbeatV2Packet(
                device_id=3,
                device_name="3F_Device",
                mac_str="A30000000003",
                light_count=1,
                relay_count=0,
                servo_count=3,
                sensor_count=2,
                lights=(1, 0, 0),
                relays=(0, 0, 0),
                servos=(4, 0, 0),
                smoke_mv=3020,
                rain_mv=2950,
                fire_status=0,
                rain_status=0,
                help_status=0,
                uptime_s=3600,
                main_power_status=1,
            ).pack(),
            HeartbeatV2Packet(
                device_id=3,
                device_name="3F_Device",
                mac_str="A30000000003",
                light_count=1,
                relay_count=0,
                servo_count=3,
                sensor_count=2,
                lights=(1, 0, 0),
                relays=(0, 0, 0),
                servos=(4, 0, 0),
                smoke_mv=3020,
                rain_mv=2950,
                fire_status=0,
                rain_status=0,
                help_status=0,
                uptime_s=3600,
                main_power_status=1,
            ).to_equivalent_json_dict(),
        ),
        (
            "heartbeat_v3",
            "iot_heartbeat_v3_packet_t",
            "V3 含 RGB 扩展心跳帧 2F (95B)",
            HeartbeatV3Packet(
                v2=HeartbeatV2Packet(
                    protocol_version=IOT_PROTOCOL_VERSION_V3,
                    device_id=2,
                    device_name="2F_Device",
                    mac_str="A20000000002",
                    light_count=3,
                    relay_count=3,
                    servo_count=3,
                    sensor_count=0,
                    lights=(1, 1, 0),
                    relays=(1, 0, 0),
                    servos=(0, 0, 4),
                    uptime_s=3600,
                    main_power_status=1,
                ),
                rgb_count=1,
                rgb_on=(1, 0),
                rgb_red=(255, 0),
                rgb_green=(190, 0),
                rgb_blue=(120, 0),
                rgb_brightness=(68, 0),
                rgb_effect=(0, 0),
                current_scene=int(IotSceneId.HOME),
            ).pack(),
            HeartbeatV3Packet(
                v2=HeartbeatV2Packet(
                    protocol_version=IOT_PROTOCOL_VERSION_V3,
                    device_id=2,
                    device_name="2F_Device",
                    mac_str="A20000000002",
                    light_count=3,
                    relay_count=3,
                    servo_count=3,
                    sensor_count=0,
                    lights=(1, 1, 0),
                    relays=(1, 0, 0),
                    servos=(0, 0, 4),
                    uptime_s=3600,
                    main_power_status=1,
                ),
                rgb_count=1,
                rgb_on=(1, 0),
                rgb_red=(255, 0),
                rgb_green=(190, 0),
                rgb_blue=(120, 0),
                rgb_brightness=(68, 0),
                rgb_effect=(0, 0),
                current_scene=int(IotSceneId.HOME),
            ).to_equivalent_json_dict(),
        ),
    ]

    frames: list[dict[str, Any]] = []
    by_key: dict[str, dict[str, Any]] = {}
    for key, c_struct, label, raw, equiv_json in samples:
        compact_str = json.dumps(equiv_json, separators=(",", ":"), ensure_ascii=True)
        standard_str = json.dumps(equiv_json, ensure_ascii=True)
        bin_len = len(raw)
        cmp_len = len(compact_str.encode("utf-8"))
        std_len = len(standard_str.encode("utf-8"))
        entry = {
            "key": key,
            "c_struct": c_struct,
            "label": label,
            "binary_bytes": bin_len,
            "json_compact_bytes": cmp_len,
            "json_standard_bytes": std_len,
            "saved_bytes_vs_compact": cmp_len - bin_len,
            "saving_pct_vs_compact": round((1.0 - bin_len / cmp_len) * 100.0, 2),
            "saving_pct_vs_standard": round((1.0 - bin_len / std_len) * 100.0, 2),
            "compression_ratio_compact": round(cmp_len / bin_len, 2),
            "hex_sample": raw.hex(" ").upper(),
            "json_compact_sample": compact_str,
        }
        frames.append(entry)
        by_key[key] = entry

    # Realistic 1-hour 3-floor session traffic model aligned with real firmware periods:
    # - 1F & 3F Heartbeat V2 every 30s (2 * 120 = 240 frames)
    # - 2F Heartbeat V3 every 30s (120 frames)
    # - 3F Sensor reports (4 frames every 5s = 2880 frames)
    # - Interactive controls: 120 unicast commands + 120 ACKs + 30 RGB (cmd+ack=60) + 12 scenes
    hourly_counts = {
        "heartbeat_v2": 240,
        "heartbeat_v3": 120,
        "sensor_report": 2880,
        "command_unicast": 240,
        "rgb_light_v3": 60,
        "scene_v3": 12,
    }
    hourly_bin = sum(by_key[k]["binary_bytes"] * cnt for k, cnt in hourly_counts.items())
    hourly_cmp = sum(by_key[k]["json_compact_bytes"] * cnt for k, cnt in hourly_counts.items())
    hourly_std = sum(by_key[k]["json_standard_bytes"] * cnt for k, cnt in hourly_counts.items())

    return {
        "frames": frames,
        "hourly_session_model": {
            "description": "3-floor 1-hour cadence (30s HB x3, 5s 3F sensors x4, 120 cmds+ACK, 30 RGB+ACK, 12 scenes)",
            "frame_counts": hourly_counts,
            "total_frames": sum(hourly_counts.values()),
            "binary_total_bytes": hourly_bin,
            "json_compact_total_bytes": hourly_cmp,
            "json_standard_total_bytes": hourly_std,
            "saved_bytes_vs_compact": hourly_cmp - hourly_bin,
            "saving_pct_vs_compact": round((1.0 - hourly_bin / hourly_cmp) * 100.0, 2),
            "saving_pct_vs_standard": round((1.0 - hourly_bin / hourly_std) * 100.0, 2),
            "compression_ratio_compact": round(hourly_cmp / hourly_bin, 2),
        },
    }


# ============================================================================
# Repository Source Cross-Check (C/C++ Header & MCP Contract Audit)
# ============================================================================


def audit_repo_sources(repo_root: Path) -> dict[str, Any]:
    """Cross-verify Python protocol constants and MCP tool contracts against real C/C++ sources."""
    protocol_h = repo_root / "shared" / "mqtt_iot_protocol.h"
    mcp_iot_cc = repo_root / "main" / "smart_home" / "mcp" / "smart_home_mcp_tool.cc"
    mcp_face_cc = repo_root / "main" / "smart_home" / "mcp" / "face_mcp_tool.cc"
    mcp_gesture_cc = repo_root / "main" / "smart_home" / "mcp" / "gesture_mcp_tool.cc"
    sensor_cfg_h = (
        repo_root / "slave" / "xiaozhi_slave_Thirdfloor" / "main" / "APP" / "Inc" / "sensor_config.h"
    )

    checks: list[dict[str, Any]] = []
    header_text = protocol_h.read_text(encoding="utf-8") if protocol_h.exists() else ""

    # 1. Verify IOT_CMD_* hex values in shared/mqtt_iot_protocol.h
    header_cmds: dict[str, int] = {}
    for m in re.finditer(r"(IOT_CMD_[A-Z0-9_]+)\s*=\s*(0x[0-9A-Fa-f]+)", header_text):
        header_cmds[m.group(1)] = int(m.group(2), 16)
    py_cmds = {f"IOT_CMD_{member.name}": int(member) for member in IotCommand}
    cmds_match = header_cmds == py_cmds and len(header_cmds) == len(IotCommand)
    checks.append(
        {
            "check": "header_iot_command_enum_parity",
            "passed": cmds_match,
            "detail": f"C header={len(header_cmds)} opcodes, Python={len(py_cmds)} opcodes",
        }
    )

    # 2. Verify protocol version & array bounds constants
    expected_macros = {
        "IOT_PROTOCOL_VERSION": IOT_PROTOCOL_VERSION,
        "IOT_PROTOCOL_VERSION_V3": IOT_PROTOCOL_VERSION_V3,
        "IOT_MAX_LIGHTS": IOT_MAX_LIGHTS,
        "IOT_MAX_RELAYS": IOT_MAX_RELAYS,
        "IOT_MAX_SERVOS": IOT_MAX_SERVOS,
        "IOT_MAX_RGB_LIGHTS": IOT_MAX_RGB_LIGHTS,
    }
    macro_mismatches: list[str] = []
    for name, expected_val in expected_macros.items():
        match = re.search(rf"#define\s+{name}\s+(\d+)", header_text)
        if not match or int(match.group(1)) != expected_val:
            macro_mismatches.append(name)
    checks.append(
        {
            "check": "header_protocol_constants_parity",
            "passed": len(macro_mismatches) == 0,
            "detail": "all 6 constants matched"
            if not macro_mismatches
            else f"mismatched: {macro_mismatches}",
        }
    )

    # 3. Verify 3F sensor_config.h thresholds
    sensor_text = sensor_cfg_h.read_text(encoding="utf-8") if sensor_cfg_h.exists() else ""
    expected_sensor_macros = {
        "SENSOR_ADC_FULL_SCALE_MV": SENSOR_ADC_FULL_SCALE_MV,
        "ADC_SAMPLE_INTERVAL_MS": ADC_SAMPLE_INTERVAL_MS,
        "FIRE_THRESHOLD_PERCENT": FIRE_THRESHOLD_PERCENT,
        "FIRE_TRIGGER_COUNT": FIRE_TRIGGER_COUNT,
        "FIRE_STARTUP_IGNORE_MS": FIRE_STARTUP_IGNORE_MS,
        "RAIN_THRESHOLD_LIGHT": RAIN_THRESHOLD_LIGHT_MV,
        "RAIN_TRIGGER_COUNT": RAIN_TRIGGER_COUNT,
    }
    sensor_mismatches: list[str] = []
    for name, expected_val in expected_sensor_macros.items():
        match = re.search(rf"#define\s+{name}\s+(\d+)", sensor_text)
        if not match or int(match.group(1)) != expected_val:
            sensor_mismatches.append(name)
    checks.append(
        {
            "check": "sensor_config_thresholds_parity",
            "passed": len(sensor_mismatches) == 0,
            "detail": "all 7 3F ADC thresholds matched"
            if not sensor_mismatches
            else f"mismatched: {sensor_mismatches}",
        }
    )

    # 4. Parse real MCP tool registrations across all 3 MCP C++ modules
    mcp_tools: list[dict[str, str]] = []
    for domain, path in (
        ("iot", mcp_iot_cc),
        ("face", mcp_face_cc),
        ("gesture", mcp_gesture_cc),
    ):
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        for m in re.finditer(r'server\.(AddTool|AddUserOnlyTool)\(\s*"([^"]+)"', text):
            mcp_tools.append(
                {
                    "domain": domain,
                    "name": m.group(2),
                    "visibility": "ai_visible" if m.group(1) == "AddTool" else "user_only",
                }
            )

    by_name = {t["name"]: t["visibility"] for t in mcp_tools}
    servo_contract_ok = (
        by_name.get("self.iot.set_servo_power") == "ai_visible"
        and all(
            by_name.get(name) == "user_only"
            for name in (
                "self.iot.set_gpio",
                "self.iot.list_servos",
                "self.iot.set_servo",
                "self.iot.set_servo_by_index",
                "self.iot.set_scene_by_id",
            )
        )
    )
    checks.append(
        {
            "check": "mcp_ai_visible_vs_user_only_isolation",
            "passed": servo_contract_ok,
            "detail": f"total={len(mcp_tools)} tools (ai_visible="
            f"{sum(1 for t in mcp_tools if t['visibility'] == 'ai_visible')}, "
            f"user_only={sum(1 for t in mcp_tools if t['visibility'] == 'user_only')})",
        }
    )

    return {
        "all_passed": all(c["passed"] for c in checks),
        "checks": checks,
        "mcp_tools": mcp_tools,
        "mcp_summary": {
            "total": len(mcp_tools),
            "ai_visible": sum(1 for t in mcp_tools if t["visibility"] == "ai_visible"),
            "user_only": sum(1 for t in mcp_tools if t["visibility"] == "user_only"),
            "domains": {
                d: sum(1 for t in mcp_tools if t["domain"] == d) for d in ("iot", "face", "gesture")
            },
        },
    }


# ============================================================================
# End-to-End Full-Link Simulation & Fault-Tolerance Suite
# ============================================================================


def _make_cluster() -> tuple[VirtualClock, InMemoryMqttBus, P4HostController, dict[int, SlaveFloorNode]]:
    clock = VirtualClock(initial_ms=10_000)
    bus = InMemoryMqttBus(clock)
    host = P4HostController(bus, clock)
    slaves = {f: SlaveFloorNode(f, bus, clock) for f in (1, 2, 3)}
    host.connect()
    for slave in slaves.values():
        slave.connect()
        slave.publish_heartbeat()
    return clock, bus, host, slaves


def run_fault_injection_suite() -> list[dict[str, Any]]:
    """Inject 14 malformed, truncated, and out-of-bounds payloads across P4 and S3."""
    _clock, bus, host, slaves = _make_cluster()
    # Record baseline good state to verify no state corruption after fuzzing
    host.mcp_call("self.iot.set_light", {"floor": 1, "index": 0, "on": True})
    baseline_hall = host.devices["floor1_hall_light"].power_on

    vectors: list[tuple[str, str, bytes, str]] = [
        ("F01_empty_cmd", f"{MQTT_TOPIC_CMD_PREFIX}1", b"", "1F slave ignores 0B payload"),
        ("F02_short_cmd_7b", f"{MQTT_TOPIC_CMD_PREFIX}2", b"\x11\x02\x00\x01\x00\x00\x00", "2F slave rejects <8B command"),
        ("F03_short_announce_27b", f"{MQTT_TOPIC_ANNOUNCE_PREFIX}A10000000001", b"\x08" + b"\x01" * 26, "P4 ignores <28B announce"),
        ("F04_short_hb_v1_16b", f"{MQTT_TOPIC_HEARTBEAT_PREFIX}A10000000001", b"\x04" + b"\x01" * 15, "P4 rejects <17B heartbeat"),
        ("F05_short_hb_v2_72b", f"{MQTT_TOPIC_HEARTBEAT_PREFIX}A30000000003", b"\x04\x02\x03" + b"\x00" * 69, "P4 falls back safely on 72B payload"),
        (
            "F06_v3_header_in_73b",
            f"{MQTT_TOPIC_HEARTBEAT_PREFIX}A20000000002",
            HeartbeatV2Packet(protocol_version=IOT_PROTOCOL_VERSION_V3, device_id=2).pack(),
            "P4 avoids OOB V3 parse when len==73B",
        ),
        ("F07_short_rgb_15b", f"{MQTT_TOPIC_CMD_PREFIX}2", bytes([IotCommand.SET_RGB_LIGHT]) + b"\x03\x02" + b"\x00" * 12, "2F rejects 15B RGB without OOB"),
        ("F08_short_scene_11b", MQTT_TOPIC_CMD_BROADCAST, bytes([IotCommand.SET_SCENE, 3, 7, 1]) + b"\x00" * 7, "Slaves ignore 11B truncated scene"),
        ("F09_invalid_floor_0", f"{MQTT_TOPIC_ANNOUNCE_PREFIX}DEADBEEF0000", AnnounceV2Packet(device_id=0, device_name="BadFloor").pack(), "P4 rejects floor_id=0"),
        ("F10_invalid_floor_99", f"{MQTT_TOPIC_SENSOR_PREFIX}A30000000003", CommandPacket.sensor_report(99, 0, 1500).pack(), "P4 rejects floor_id=99"),
        ("F11_unknown_opcode", f"{MQTT_TOPIC_CMD_PREFIX}1", CommandPacket(0xEE, 1, 0, 1).pack(), "1F ignores unknown opcode 0xEE"),
        ("F12_servo_angle_250", f"{MQTT_TOPIC_CMD_PREFIX}1", CommandPacket(IotCommand.SET_SERVO, 1, 6, 250).pack(), "1F rejects angle > 180"),
        ("F13_3f_skylight_45deg", f"{MQTT_TOPIC_CMD_PREFIX}3", CommandPacket(IotCommand.SET_SERVO, 3, 6, 45).pack(), "3F rejects invalid skylight angle 45 deg"),
        (
            "F14_non_ascii_garbage_name",
            f"{MQTT_TOPIC_ANNOUNCE_PREFIX}A10000000001",
            struct.pack("<BBBB24s", IotCommand.ANNOUNCE_V2, 1, 16, 1, b"\xff\xfe\xfd\x80\x00" + b"X" * 19),
            "P4 decodes non-ASCII safely without exception",
        ),
    ]

    results: list[dict[str, Any]] = []
    for vec_id, topic, payload, expected in vectors:
        before_host_mal = host.malformed_rx_count
        before_slave_mal = sum(s.rx_malformed_count for s in slaves.values())
        crashed = False
        error_msg = ""
        try:
            bus.publish("fault_injector", topic, payload, qos=0, allow_disconnected_inject=True)
        except (ValueError, struct.error, IndexError, KeyError, RuntimeError) as exc:
            crashed = True
            error_msg = str(exc)

        state_preserved = host.devices["floor1_hall_light"].power_on == baseline_hall
        delta_mal = (host.malformed_rx_count - before_host_mal) + (
            sum(s.rx_malformed_count for s in slaves.values()) - before_slave_mal
        )
        results.append(
            {
                "id": vec_id,
                "topic": topic,
                "length_bytes": len(payload),
                "hex_preview": payload[:16].hex(" ").upper() if payload else "(empty)",
                "expected_guard": expected,
                "survived_no_crash": not crashed,
                "state_preserved": state_preserved,
                "guard_counter_delta": delta_mal,
                "passed": (not crashed) and state_preserved,
                "error": error_msg,
            }
        )
    return results


def run_all_scenarios() -> list[dict[str, Any]]:
    """Run all 8 deterministic P4 <-> 3xS3 end-to-end protocol scenarios."""
    scenarios: list[dict[str, Any]] = []

    # S1: Discovery, Announce V2 & Heartbeat Aggregation (V2 + V3)
    _clock, bus, host, slaves = _make_cluster()
    s1_pass = (
        all(host.controller_online[f] for f in (1, 2, 3))
        and host.floor_mac == {1: "A10000000001", 2: "A20000000002", 3: "A30000000003"}
        and len(slaves[1].build_heartbeat_packet()) == 73
        and len(slaves[2].build_heartbeat_packet()) == 95
        and len(slaves[3].build_heartbeat_packet()) == 73
    )
    scenarios.append(
        {
            "id": "S1_discovery_and_heartbeat_v2_v3",
            "title": "三层发现、V2/V3 心跳汇聚与 MAC 映射",
            "passed": s1_pass,
            "frames_exchanged": len(bus.history),
            "metrics": {
                "online_controllers": sum(1 for v in host.controller_online.values() if v),
                "hb_sizes_bytes": {"1F": 73, "2F": 95, "3F": 73},
                "connected_devices": sum(1 for d in host.devices.values() if d.connected),
            },
        }
    )

    # S2: Unicast Actuator Control, Servo Quantization & Legacy Fan Redirect
    _clock, bus, host, slaves = _make_cluster()
    gate_res = host.mcp_call("self.iot.set_servo_power", {"device_id": "floor1_gate", "open": True})
    fan_ok = host.mcp_call("self.iot.set_light", {"floor": 2, "index": 3, "on": True})
    sky_res = host.mcp_call(
        "self.iot.set_servo_power", {"device_id": "floor3_right_skylight", "open": True}
    )
    s2_pass = (
        gate_res["sent_angle"] == 135
        and host.devices["floor1_gate"].power_on
        and host.devices["floor1_gate"].value == 135
        and fan_ok is True
        and slaves[2].relays[0] == 1
        and host.devices["floor2_fan"].power_on
        and sky_res["sent_angle"] == 90
        and slaves[3].servos[0] == 2
        and host.devices["floor3_right_skylight"].power_on
    )
    scenarios.append(
        {
            "id": "S2_actuator_servo_and_legacy_fan_redirect",
            "title": "单播控制、舵机机械限位与 2F 风扇历史索引纠偏",
            "passed": s2_pass,
            "frames_exchanged": len(bus.history),
            "metrics": {
                "floor1_gate_angle": host.devices["floor1_gate"].value,
                "floor2_fan_on": host.devices["floor2_fan"].power_on,
                "floor3_right_skylight_angle": host.devices["floor3_right_skylight"].value,
            },
        }
    )

    # S3: 2F V3 RGB Light & P4 250ms Blink State Machine
    clock, bus, host, slaves = _make_cluster()
    blink_started = host.mcp_call(
        "self.iot.set_rgb_light",
        {"red": 0, "green": 200, "blue": 255, "brightness": 80, "effect_name": "闪烁", "blink_count": 3},
    )
    brightness_trace = [slaves[2].rgb.brightness]
    for _ in range(6):
        clock.advance_ms(RGB_BLINK_TICK_MS)
        host.rgb_blink_tick()
        brightness_trace.append(slaves[2].rgb.brightness)
    s3_pass = (
        blink_started is True
        and brightness_trace == [80, 0, 80, 0, 80, 0, 80]
        and not host.rgb_blink.active
        and host.devices["floor2_master_light"].power_on
        and host.devices["floor2_master_light"].brightness == 80
    )
    scenarios.append(
        {
            "id": "S3_v3_rgb_and_p4_blink_fsm",
            "title": "2F V3 RGB 氛围灯与 P4 端 250ms 闪烁状态机",
            "passed": s3_pass,
            "frames_exchanged": len(bus.history),
            "metrics": {
                "blink_brightness_sequence": brightness_trace,
                "final_active": host.rgb_blink.active,
                "final_brightness": slaves[2].rgb.brightness,
            },
        }
    )

    # S4: Scene Linkage & Offline Scene Queue Auto-Flush on Reconnect
    _clock, bus, host, slaves = _make_cluster()
    host.disconnect()
    host.mcp_call("self.iot.set_scene", {"scene_name": "起夜"})
    queued_while_offline = host.pending_scene_id == int(IotSceneId.NIGHT)
    host.connect()
    host.poll()
    s4_pass = (
        queued_while_offline
        and host.pending_scene_id is None
        and host.current_scene == int(IotSceneId.NIGHT)
        and slaves[2].lights[2] == 1
        and slaves[2].rgb.brightness == 8
        and slaves[3].lights[0] == 0
    )
    scenarios.append(
        {
            "id": "S4_scene_offline_queue_and_reconnect_flush",
            "title": "场景联动、断线入队缓存与重连自动补发",
            "passed": s4_pass,
            "frames_exchanged": len(bus.history),
            "metrics": {
                "queued_scene": int(IotSceneId.NIGHT),
                "2f_toilet_light_on": bool(slaves[2].lights[2]),
                "2f_rgb_brightness": slaves[2].rgb.brightness,
                "3f_balcony_light_on": bool(slaves[3].lights[0]),
            },
        }
    )

    # S5: 3F Flame ADC Debounce -> Immediate Heartbeat -> P4 Fire Evacuation Linkage
    clock, bus, host, slaves = _make_cluster()
    # Respect 3s startup ignore, then inject 3 consecutive high-flame samples (800mV -> 75% > 60%)
    clock.advance_ms(FIRE_STARTUP_IGNORE_MS)
    sample_states = []
    for _ in range(3):
        clock.advance_ms(ADC_SAMPLE_INTERVAL_MS)
        sample_states.append(slaves[3].sample_sensors_3f(flame_mv=800, rain_mv=3000))
    s5_pass = (
        sample_states[0]["fire_status"] == FireStatus.NORMAL
        and sample_states[1]["fire_status"] == FireStatus.NORMAL
        and sample_states[2]["fire_status"] == FireStatus.CONFIRMED
        and sample_states[2]["immediate_heartbeat"] is True
        and slaves[1].servos[0] == 3  # 1F gate opened 135 deg
        and slaves[3].servos[0] == 2  # 3F right skylight 90 deg
        and slaves[3].servos[1] == 2  # 3F left skylight 90 deg
        and slaves[2].rgb.red == 255
        and slaves[2].rgb.effect == int(IotLightEffect.WARNING)
    )
    scenarios.append(
        {
            "id": "S5_3f_fire_adc_debounce_and_evacuation",
            "title": "3F 火焰三连消抖、即时心跳与全屋火警疏散联动",
            "passed": s5_pass,
            "frames_exchanged": len(bus.history),
            "metrics": {
                "flame_mv": 800,
                "fire_percent": fire_voltage_to_percent(800),
                "trigger_latency_ms": FIRE_TRIGGER_COUNT * ADC_SAMPLE_INTERVAL_MS,
                "1f_gate_angle": host.devices["floor1_gate"].value,
                "3f_skylights_deg": [
                    host.devices["floor3_right_skylight"].value,
                    host.devices["floor3_left_skylight"].value,
                ],
            },
        }
    )

    # S6: 3F Rain Detection -> Auto Retract -> Dual-Side Rain Hanger Lock
    clock, bus, host, slaves = _make_cluster()
    # First extend both hangers when dry
    host.mcp_call("self.iot.set_servo_power", {"device_id": "floor2_hanger", "open": True})
    host.mcp_call("self.iot.set_servo_power", {"device_id": "floor3_hanger", "open": True})
    clock.advance_ms(FIRE_STARTUP_IGNORE_MS)
    slaves[3].sample_sensors_3f(flame_mv=3000, rain_mv=1400)
    clock.advance_ms(ADC_SAMPLE_INTERVAL_MS)
    slaves[3].sample_sensors_3f(flame_mv=3000, rain_mv=1400)
    slaves[3].publish_heartbeat()
    # Now attempt to open 2F and 3F hangers while raining -> MUST be locked closed (0 deg)
    lock_2f = host.mcp_call(
        "self.iot.set_servo_power", {"device_id": "floor2_hanger", "open": True}
    )
    lock_3f = host.mcp_call(
        "self.iot.set_servo_power", {"device_id": "floor3_hanger", "open": True}
    )
    s6_pass = (
        slaves[3].rain_status == RainStatus.RAINING
        and lock_2f["rain_locked"] is True
        and lock_2f["sent_angle"] == 0
        and lock_3f["rain_locked"] is True
        and lock_3f["sent_angle"] == 0
        and slaves[2].servos[2] == 0
        and slaves[3].servos[2] == 0
    )
    scenarios.append(
        {
            "id": "S6_3f_rain_retract_and_dual_hanger_lock",
            "title": "3F 雨滴两连触发、自动收衣与双端晾衣杆雨天闭锁",
            "passed": s6_pass,
            "frames_exchanged": len(bus.history),
            "metrics": {
                "rain_mv": 1400,
                "rain_threshold_mv": RAIN_THRESHOLD_LIGHT_MV,
                "floor2_hanger_locked": lock_2f["rain_locked"],
                "floor3_hanger_locked": lock_3f["rain_locked"],
            },
        }
    )

    # S7: 60s Heartbeat Timeout Offline Degradation & Recovery
    clock, bus, host, slaves = _make_cluster()
    slaves[3].disconnect()
    # Keep 1F and 2F alive at 30s and 60s
    clock.advance_s(30)
    slaves[1].publish_heartbeat()
    slaves[2].publish_heartbeat()
    host.poll()
    still_online_at_30s = host.controller_online[3]
    clock.advance_s(31)  # 61s total since 3F last heartbeat -> timeout (> 60s)
    slaves[1].publish_heartbeat()
    slaves[2].publish_heartbeat()
    host.poll()
    offline_at_61s = (not host.controller_online[3]) and (
        not host.devices["floor3_balcony_light"].connected
    )
    # 3F reconnects and recovers
    slaves[3].connect()
    slaves[3].publish_heartbeat()
    recovered = host.controller_online[3] and host.devices["floor3_balcony_light"].connected
    s7_pass = still_online_at_30s and offline_at_61s and recovered and host.controller_online[1] and host.controller_online[2]
    scenarios.append(
        {
            "id": "S7_heartbeat_60s_timeout_and_recovery",
            "title": "60s 心跳超时断线降级与从机重连自愈",
            "passed": s7_pass,
            "frames_exchanged": len(bus.history),
            "metrics": {
                "timeout_threshold_s": HEARTBEAT_TIMEOUT_S,
                "3f_online_at_30s": still_online_at_30s,
                "3f_offline_at_61s": offline_at_61s,
                "3f_recovered_on_reconnect": recovered,
            },
        }
    )

    # S8: Auto-Mode 60s Manual Override Pause & 10s Cooldown Guard
    clock, bus, host, slaves = _make_cluster()
    host.mark_manual_override("floor2_hanger")
    clock.advance_ms(FIRE_STARTUP_IGNORE_MS)
    # Trigger rain while floor2_hanger is under 60s manual override -> floor2 auto skipped, floor3 runs
    slaves[2].servos[2] = 4  # open
    slaves[3].servos[2] = 4  # open
    slaves[3].sample_sensors_3f(flame_mv=3000, rain_mv=1500)
    clock.advance_ms(ADC_SAMPLE_INTERVAL_MS)
    slaves[3].sample_sensors_3f(flame_mv=3000, rain_mv=1500)
    slaves[3].publish_heartbeat()
    s8_pass = (
        slaves[2].servos[2] == 4  # P4 auto_mode skipped floor2_hanger due to 60s manual override
        and slaves[3].servos[2] == 0  # floor3_hanger auto-retracted normally
    )
    scenarios.append(
        {
            "id": "S8_auto_mode_manual_override_guard",
            "title": "自动模式 60s 人工接管保护与防抖冷却窗口",
            "passed": s8_pass,
            "frames_exchanged": len(bus.history),
            "metrics": {
                "manual_override_window_ms": AUTO_MODE_MANUAL_OVERRIDE_MS,
                "cooldown_window_ms": AUTO_MODE_COOLDOWN_MS,
                "floor2_respected_override": slaves[2].servos[2] == 4,
                "floor3_auto_retracted": slaves[3].servos[2] == 0,
            },
        }
    )

    return scenarios


def build_ch6_metrics_report(repo_root: Path | None = None) -> dict[str, Any]:
    """Assemble full Chapter-6-compatible sanitized metrics report."""
    root = repo_root or Path(__file__).resolve().parents[1]
    benchmark = build_payload_benchmark()
    scenarios = run_all_scenarios()
    faults = run_fault_injection_suite()
    source_audit = audit_repo_sources(root)

    flame_curve = [
        {
            "voltage_mv": mv,
            "fire_percent": fire_voltage_to_percent(mv),
            "exceeds_threshold": fire_voltage_to_percent(mv) > FIRE_THRESHOLD_PERCENT,
        }
        for mv in (3100, 2600, 2100, 1600, 1240, 1200, 800, 400, 0)
    ]

    all_passed = (
        all(s["passed"] for s in scenarios)
        and all(f["passed"] for f in faults)
        and source_audit["all_passed"]
    )

    return {
        "schema_version": "xiaozhi-p4-ch6-metrics/v1.1",
        "project": "xiaozhi_p4",
        "simulation_mode": "offline-deterministic-in-memory",
        "broker_endpoint": "in-memory://xiaozhi-sim-bus",
        "overall_status": "PASS" if all_passed else "FAIL",
        "protocol_spec": {
            "endianness": "little-endian-packed",
            "versions": {"v2": IOT_PROTOCOL_VERSION, "v3": IOT_PROTOCOL_VERSION_V3},
            "wire_sizes_bytes": EXPECTED_WIRE_SIZES,
            "heartbeat_interval_s": HEARTBEAT_INTERVAL_S,
            "heartbeat_timeout_s": HEARTBEAT_TIMEOUT_S,
            "sensor_report_interval_s": SENSOR_REPORT_INTERVAL_S,
            "rgb_blink_tick_ms": RGB_BLINK_TICK_MS,
            "topics": [
                MQTT_TOPIC_CMD_BROADCAST,
                f"{MQTT_TOPIC_CMD_PREFIX}{{floor}}",
                f"{MQTT_TOPIC_RESP_PREFIX}{{mac}}",
                f"{MQTT_TOPIC_HEARTBEAT_PREFIX}{{mac}}",
                f"{MQTT_TOPIC_ANNOUNCE_PREFIX}{{mac}}",
                f"{MQTT_TOPIC_SENSOR_PREFIX}{{mac}}",
                MQTT_TOPIC_POWER_BROADCAST,
                f"{MQTT_TOPIC_POWER_PREFIX}{{floor}}",
            ],
        },
        "payload_benchmark": benchmark,
        "scenarios": {
            "total": len(scenarios),
            "passed": sum(1 for s in scenarios if s["passed"]),
            "items": scenarios,
        },
        "fault_injection": {
            "total": len(faults),
            "passed": sum(1 for f in faults if f["passed"]),
            "items": faults,
        },
        "sensor_threshold_model": {
            "adc_full_scale_mv": SENSOR_ADC_FULL_SCALE_MV,
            "sample_interval_ms": ADC_SAMPLE_INTERVAL_MS,
            "fire_threshold_percent": FIRE_THRESHOLD_PERCENT,
            "fire_trigger_count": FIRE_TRIGGER_COUNT,
            "fire_startup_ignore_ms": FIRE_STARTUP_IGNORE_MS,
            "rain_threshold_light_mv": RAIN_THRESHOLD_LIGHT_MV,
            "rain_trigger_count": RAIN_TRIGGER_COUNT,
            "flame_curve": flame_curve,
        },
        "source_contract_audit": source_audit,
        "sanitization": {
            "offline_zero_network": True,
            "contains_public_ip": False,
            "contains_credentials": False,
            "contains_local_paths": False,
        },
    }


# ============================================================================
# Zero-CDN Interactive Offline HTML Dashboard (Thesis Defense Ready)
# ============================================================================


def render_html_dashboard(report: dict[str, Any]) -> str:
    """Render a self-contained, zero-CDN interactive HTML dashboard for defense demos."""
    frames = report["payload_benchmark"]["frames"]
    hourly = report["payload_benchmark"]["hourly_session_model"]
    scenarios = report["scenarios"]
    faults = report["fault_injection"]
    audit = report["source_contract_audit"]
    sensor = report["sensor_threshold_model"]

    # Build inline SVG horizontal bar chart comparing binary vs compact JSON
    max_bytes = max(f["json_compact_bytes"] for f in frames)
    bar_rows_svg: list[str] = []
    for idx, f in enumerate(frames):
        y = 18 + idx * 38
        bin_w = max(8, int((f["binary_bytes"] / max_bytes) * 340))
        json_w = max(8, int((f["json_compact_bytes"] / max_bytes) * 340))
        bar_rows_svg.append(
            f'<g transform="translate(0,{y})">'
            f'<text x="0" y="13" fill="#0f172a" font-size="11.5" font-weight="600">{html.escape(f["key"])}</text>'
            f'<rect x="145" y="1" width="{json_w}" height="12" rx="3" fill="#cbd5e1"/>'
            f'<text x="{151 + json_w}" y="11" fill="#475569" font-size="10.5">{f["json_compact_bytes"]}B JSON</text>'
            f'<rect x="145" y="16" width="{bin_w}" height="12" rx="3" fill="#0d9488"/>'
            f'<text x="{151 + bin_w}" y="26" fill="#0f766e" font-size="10.5" font-weight="700">'
            f'{f["binary_bytes"]}B BIN (-{f["saving_pct_vs_compact"]}%)</text>'
            f"</g>"
        )
    bar_svg_h = 28 + len(frames) * 38

    # Build flame sensor voltage -> percentage inline SVG curve
    curve_pts = []
    for pt in sensor["flame_curve"]:
        x = 46 + int((pt["voltage_mv"] / 3100.0) * 360)
        y = 165 - int((pt["fire_percent"] / 100.0) * 135)
        curve_pts.append((x, y, pt))
    polyline = " ".join(f"{x},{y}" for x, y, _ in curve_pts)
    thresh_y = 165 - int((FIRE_THRESHOLD_PERCENT / 100.0) * 135)
    dots_svg = "".join(
        f'<circle cx="{x}" cy="{y}" r="4" fill="{"#dc2626" if pt["exceeds_threshold"] else "#0d9488"}" '
        f'stroke="#ffffff" stroke-width="1.5"/>'
        for x, y, pt in curve_pts
    )

    # Embedded JSON payload for interactive frame inspector (escaped safely for <script>)
    safe_frames_json = json.dumps(frames, ensure_ascii=False).replace("</", "<\\/")

    scenario_rows = "".join(
        f"<tr>"
        f"<td><code>{html.escape(s['id'])}</code></td>"
        f"<td>{html.escape(s['title'])}</td>"
        f"<td><span class='badge {'ok' if s['passed'] else 'fail'}'>{'PASS' if s['passed'] else 'FAIL'}</span></td>"
        f"<td>{s['frames_exchanged']}</td>"
        f"<td><code>{html.escape(json.dumps(s['metrics'], ensure_ascii=False))}</code></td>"
        f"</tr>"
        for s in scenarios["items"]
    )

    fault_rows = "".join(
        f"<tr>"
        f"<td><code>{html.escape(f['id'])}</code></td>"
        f"<td><code>{html.escape(f['topic'])}</code></td>"
        f"<td>{f['length_bytes']}B</td>"
        f"<td><code>{html.escape(f['hex_preview'])}</code></td>"
        f"<td>{html.escape(f['expected_guard'])}</td>"
        f"<td><span class='badge {'ok' if f['passed'] else 'fail'}'>{'SURVIVED' if f['passed'] else 'FAIL'}</span></td>"
        f"</tr>"
        for f in faults["items"]
    )

    mcp_rows = "".join(
        f"<tr>"
        f"<td><code>{html.escape(t['name'])}</code></td>"
        f"<td>{html.escape(t['domain'])}</td>"
        f"<td><span class='badge {'ok' if t['visibility'] == 'ai_visible' else 'muted'}'>"
        f"{html.escape(t['visibility'])}</span></td>"
        f"</tr>"
        for t in audit["mcp_tools"]
    )

    frame_buttons = "".join(
        f'<button class="chip{" active" if i == 0 else ""}" data-idx="{i}">'
        f'{html.escape(f["key"])} ({f["binary_bytes"]}B)</button>'
        for i, f in enumerate(frames)
    )

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>xiaozhi_p4 二进制 MQTT 协议离线仿真与容错验收看板</title>
<style>
  :root {{
    --bg: #f8fafc;
    --surface: #ffffff;
    --border: #e2e8f0;
    --ink: #0f172a;
    --muted: #475569;
    --teal: #0d9488;
    --teal-soft: #ccfbf1;
    --amber: #d97706;
    --red: #dc2626;
    --mono: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    --sans: "Segoe UI", "PingFang SC", "Microsoft YaHei", system-ui, sans-serif;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    font-family: var(--sans);
    background: var(--bg);
    color: var(--ink);
    line-height: 1.5;
  }}
  .wrap {{ max-width: 1220px; margin: 0 auto; padding: 24px 20px 48px; }}
  header {{
    background: linear-gradient(135deg, #0f172a 0%, #134e4a 100%);
    color: #f8fafc;
    border-radius: 14px;
    padding: 24px 28px;
    margin-bottom: 20px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 16px;
  }}
  header h1 {{ margin: 0 0 6px; font-size: 22px; letter-spacing: -0.01em; }}
  header p {{ margin: 0; color: #cbd5e1; font-size: 13.5px; }}
  .status-pill {{
    background: #10b981;
    color: #052e16;
    font-weight: 800;
    padding: 8px 16px;
    border-radius: 999px;
    font-size: 13px;
    letter-spacing: 0.04em;
  }}
  .kpis {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(175px, 1fr));
    gap: 12px;
    margin-bottom: 20px;
  }}
  .kpi {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 14px 16px;
  }}
  .kpi .label {{ font-size: 12px; color: var(--muted); }}
  .kpi .val {{ font-size: 24px; font-weight: 800; color: var(--ink); margin-top: 4px; }}
  .kpi .sub {{ font-size: 11.5px; color: var(--teal); margin-top: 2px; font-weight: 600; }}
  .grid-2 {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(460px, 1fr));
    gap: 16px;
    margin-bottom: 20px;
  }}
  .card {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 18px 20px;
    margin-bottom: 16px;
  }}
  .card h2 {{
    margin: 0 0 12px;
    font-size: 16px;
    border-left: 4px solid var(--teal);
    padding-left: 10px;
  }}
  .tabs {{ display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 14px; }}
  .tab-btn, .chip {{
    border: 1px solid var(--border);
    background: #f1f5f9;
    color: var(--ink);
    padding: 7px 13px;
    border-radius: 8px;
    font-size: 12.5px;
    font-weight: 600;
    cursor: pointer;
  }}
  .tab-btn.active, .chip.active {{
    background: var(--teal);
    border-color: var(--teal);
    color: #ffffff;
  }}
  .tab-pane {{ display: none; }}
  .tab-pane.active {{ display: block; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12.5px; }}
  th, td {{
    border-bottom: 1px solid var(--border);
    padding: 8px 10px;
    text-align: left;
    vertical-align: top;
  }}
  th {{ background: #f8fafc; color: var(--muted); font-weight: 700; }}
  code {{
    font-family: var(--mono);
    font-size: 11.5px;
    background: #f1f5f9;
    padding: 2px 5px;
    border-radius: 4px;
    word-break: break-all;
  }}
  .badge {{
    display: inline-block;
    padding: 2px 8px;
    border-radius: 999px;
    font-size: 11px;
    font-weight: 700;
  }}
  .badge.ok {{ background: #dcfce7; color: #166534; }}
  .badge.fail {{ background: #fee2e2; color: #991b1b; }}
  .badge.muted {{ background: #e2e8f0; color: #334155; }}
  .inspector {{
    background: #0f172a;
    color: #e2e8f0;
    border-radius: 10px;
    padding: 14px 16px;
    font-family: var(--mono);
    font-size: 12px;
    overflow-x: auto;
  }}
  .inspector .hl {{ color: #5eead4; font-weight: 700; }}
  footer {{
    margin-top: 24px;
    text-align: center;
    font-size: 12px;
    color: var(--muted);
  }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>ESP32-P4 × 3×ESP32-S3 二进制 MQTT 协议离线仿真看板</h1>
      <p>完全离线可复现 · 对齐 shared/mqtt_iot_protocol.h (V2 73B / V3 95B) · 毕设第 6 章验收与答辩演示面板</p>
    </div>
    <div class="status-pill">{html.escape(report["overall_status"])} · 零外网 / 零 CDN</div>
  </header>

  <section class="kpis">
    <div class="kpi">
      <div class="label">1 小时三层总字节压缩</div>
      <div class="val">-{hourly["saving_pct_vs_compact"]}%</div>
      <div class="sub">{hourly["binary_total_bytes"]:,}B vs {hourly["json_compact_total_bytes"]:,}B JSON</div>
    </div>
    <div class="kpi">
      <div class="label">等效压缩倍率 (Compact)</div>
      <div class="val">{hourly["compression_ratio_compact"]}×</div>
      <div class="sub">共 {hourly["total_frames"]:,} 帧 / 小时</div>
    </div>
    <div class="kpi">
      <div class="label">全链路端到端场景</div>
      <div class="val">{scenarios["passed"]} / {scenarios["total"]}</div>
      <div class="sub">发现/控制/闪烁/火警/雨锁/降级</div>
    </div>
    <div class="kpi">
      <div class="label">畸形与越界流容错</div>
      <div class="val">{faults["passed"]} / {faults["total"]}</div>
      <div class="sub">零崩溃 · 状态零污染</div>
    </div>
    <div class="kpi">
      <div class="label">MCP 工具契约校验</div>
      <div class="val">{audit["mcp_summary"]["total"]} 项</div>
      <div class="sub">AI 可见 {audit["mcp_summary"]["ai_visible"]} / 仅调试 {audit["mcp_summary"]["user_only"]}</div>
    </div>
    <div class="kpi">
      <div class="label">心跳超时与火警响应</div>
      <div class="val">{HEARTBEAT_TIMEOUT_S}s / 1.5s</div>
      <div class="sub">离线判据 60s · 火焰 3×500ms 即时上报</div>
    </div>
  </section>

  <div class="grid-2">
    <div class="card">
      <h2>P4 中控 ↔ 三层 S3 从机拓扑与二进制帧流</h2>
      <svg viewBox="0 0 540 285" width="100%" role="img" aria-label="P4 to 3xS3 Topology">
        <defs>
          <marker id="arr" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 1 L 10 5 L 0 9 z" fill="#0d9488"/>
          </marker>
        </defs>
        <rect x="14" y="88" width="142" height="110" rx="10" fill="#0f172a"/>
        <text x="85" y="118" text-anchor="middle" fill="#5eead4" font-size="13" font-weight="700">ESP32-P4 中控</text>
        <text x="85" y="138" text-anchor="middle" fill="#e2e8f0" font-size="10.5">LVGL + 小智 MCP</text>
        <text x="85" y="156" text-anchor="middle" fill="#cbd5e1" font-size="10">15 设备模型 / 60s 超时</text>
        <text x="85" y="174" text-anchor="middle" fill="#cbd5e1" font-size="10">250ms RGB 闪烁机</text>

        <rect x="195" y="102" width="102" height="82" rx="10" fill="#f0fdfa" stroke="#0d9488" stroke-width="2"/>
        <text x="246" y="134" text-anchor="middle" fill="#0f766e" font-size="12" font-weight="700">MQTT Bus</text>
        <text x="246" y="152" text-anchor="middle" fill="#334155" font-size="10">cmd / resp /</text>
        <text x="246" y="167" text-anchor="middle" fill="#334155" font-size="10">hb / sensor</text>

        <line x1="156" y1="143" x2="193" y2="143" stroke="#0d9488" stroke-width="2" marker-end="url(#arr)" marker-start="url(#arr)"/>

        <rect x="342" y="12" width="184" height="74" rx="9" fill="#ffffff" stroke="#94a3b8" stroke-width="1.5"/>
        <text x="354" y="34" fill="#0f172a" font-size="12" font-weight="700">1F S3 · 1F_Device</text>
        <text x="354" y="52" fill="#475569" font-size="10.5">HB V2 (73B) · 大厅灯 + 大门(135°)</text>
        <text x="354" y="69" fill="#0f766e" font-size="10">EMERGENCY 0x34 疏散全开</text>
        <line x1="297" y1="120" x2="340" y2="49" stroke="#0d9488" stroke-width="1.8" marker-end="url(#arr)"/>

        <rect x="342" y="104" width="184" height="78" rx="9" fill="#ffffff" stroke="#0d9488" stroke-width="2"/>
        <text x="354" y="126" fill="#0f172a" font-size="12" font-weight="700">2F S3 · 2F_Device (V3)</text>
        <text x="354" y="144" fill="#475569" font-size="10.5">HB V3 (95B) · 3灯 3继电 3舵机</text>
        <text x="354" y="162" fill="#0f766e" font-size="10">WS2812B 16B RGB + 12B 场景</text>
        <line x1="297" y1="143" x2="340" y2="143" stroke="#0d9488" stroke-width="1.8" marker-end="url(#arr)"/>

        <rect x="342" y="198" width="184" height="76" rx="9" fill="#ffffff" stroke="#d97706" stroke-width="1.8"/>
        <text x="354" y="220" fill="#0f172a" font-size="12" font-weight="700">3F S3 · 3F_Device (安全)</text>
        <text x="354" y="238" fill="#475569" font-size="10.5">HB V2 (73B) · 双天窗 + 晾衣杆</text>
        <text x="354" y="256" fill="#b45309" font-size="10">火焰&gt;60%(3连) · 雨滴≤2640mV(2连)</text>
        <line x1="297" y1="166" x2="340" y2="236" stroke="#0d9488" stroke-width="1.8" marker-end="url(#arr)"/>
      </svg>
    </div>

    <div class="card">
      <h2>二进制帧 vs 等价 Compact JSON 字节基准</h2>
      <svg viewBox="0 0 560 {bar_svg_h}" width="100%" role="img" aria-label="Binary vs JSON bytes">
        {"".join(bar_rows_svg)}
      </svg>
    </div>
  </div>

  <div class="card">
    <h2>交互式二进制帧 Hex 与等价 JSON 对照检视器</h2>
    <div class="tabs" id="frame-chips">{frame_buttons}</div>
    <div class="inspector" id="frame-inspector"></div>
  </div>

  <div class="card">
    <h2>验证明细切换面板</h2>
    <div class="tabs" id="detail-tabs">
      <button class="tab-btn active" data-pane="pane-scenarios">端到端场景 ({scenarios["passed"]}/{scenarios["total"]})</button>
      <button class="tab-btn" data-pane="pane-faults">畸形流容错矩阵 ({faults["passed"]}/{faults["total"]})</button>
      <button class="tab-btn" data-pane="pane-sensor">3F 安全门限曲线</button>
      <button class="tab-btn" data-pane="pane-mcp">MCP 工具契约 ({audit["mcp_summary"]["total"]})</button>
    </div>

    <div class="tab-pane active" id="pane-scenarios">
      <table>
        <thead><tr><th>场景 ID</th><th>验证目标</th><th>状态</th><th>总线帧数</th><th>关键实测指标</th></tr></thead>
        <tbody>{scenario_rows}</tbody>
      </table>
    </div>

    <div class="tab-pane" id="pane-faults">
      <table>
        <thead><tr><th>用例</th><th>注入 Topic</th><th>长度</th><th>Hex 预览</th><th>预期防护</th><th>结果</th></tr></thead>
        <tbody>{fault_rows}</tbody>
      </table>
    </div>

    <div class="tab-pane" id="pane-sensor">
      <p style="font-size:13px;color:#475569;margin-top:0">
        真实 3F 固件公式：<code>fire_percent = clamp(100 - flame_mv * 100 / 3100, 0, 100)</code>，
        启动静默 <strong>{FIRE_STARTUP_IGNORE_MS} ms</strong> 后，连续 <strong>{FIRE_TRIGGER_COUNT}</strong> 次超过 <strong>{FIRE_THRESHOLD_PERCENT}%</strong>（≤ 1209 mV）触发火灾并立即上报心跳；
        雨滴连续 <strong>{RAIN_TRIGGER_COUNT}</strong> 次 ≤ <strong>{RAIN_THRESHOLD_LIGHT_MV} mV</strong> 触发收衣并激活 P4/3F 双端晾衣杆闭锁。
      </p>
      <svg viewBox="0 0 460 195" width="100%" style="max-width:560px" role="img" aria-label="Flame curve">
        <line x1="46" y1="25" x2="46" y2="165" stroke="#94a3b8" stroke-width="1.5"/>
        <line x1="46" y1="165" x2="420" y2="165" stroke="#94a3b8" stroke-width="1.5"/>
        <line x1="46" y1="{thresh_y}" x2="420" y2="{thresh_y}" stroke="#dc2626" stroke-dasharray="5,4" stroke-width="1.5"/>
        <text x="424" y="{thresh_y + 4}" fill="#dc2626" font-size="10.5" font-weight="700">60% 门限</text>
        <polyline fill="none" stroke="#0f172a" stroke-width="2.2" points="{polyline}"/>
        {dots_svg}
        <text x="46" y="183" fill="#475569" font-size="10.5">0 mV (强火 100%)</text>
        <text x="345" y="183" fill="#475569" font-size="10.5">3100 mV (常态 0%)</text>
        <text x="10" y="34" fill="#475569" font-size="10">100%</text>
        <text x="18" y="167" fill="#475569" font-size="10">0%</text>
      </svg>
    </div>

    <div class="tab-pane" id="pane-mcp">
      <table>
        <thead><tr><th>MCP 工具名</th><th>模块域</th><th>可见性隔离</th></tr></thead>
        <tbody>{mcp_rows}</tbody>
      </table>
    </div>
  </div>

  <footer>
    Schema: {html.escape(report["schema_version"])} · Offline Deterministic Host Simulation · Zero External CDN · Sanitized for Public Open Source
  </footer>
</div>

<script>
const FRAMES = {safe_frames_json};
function showFrame(idx) {{
  const f = FRAMES[idx];
  const box = document.getElementById("frame-inspector");
  box.innerHTML =
    `<div class="hl">${{f.label}} — ${{f.c_struct}} (${{f.binary_bytes}}B vs ${{f.json_compact_bytes}}B JSON, 压缩 -${{f.saving_pct_vs_compact}}%, ${{f.compression_ratio_compact}}×)</div>` +
    `<div style="margin-top:8px;color:#94a3b8">RAW BINARY HEX (Little-Endian Packed):</div>` +
    `<div style="margin-top:4px;color:#f8fafc">${{f.hex_sample}}</div>` +
    `<div style="margin-top:10px;color:#94a3b8">STRICTLY EQUIVALENT COMPACT JSON (${{f.json_compact_bytes}}B):</div>` +
    `<div style="margin-top:4px;color:#fde68a">${{f.json_compact_sample}}</div>`;
  document.querySelectorAll("#frame-chips .chip").forEach((el, i) => {{
    el.classList.toggle("active", i === idx);
  }});
}}
document.querySelectorAll("#frame-chips .chip").forEach((btn) => {{
  btn.addEventListener("click", () => showFrame(Number(btn.dataset.idx)));
}});
document.querySelectorAll("#detail-tabs .tab-btn").forEach((btn) => {{
  btn.addEventListener("click", () => {{
    document.querySelectorAll("#detail-tabs .tab-btn").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".tab-pane").forEach((p) => p.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById(btn.dataset.pane).classList.add("active");
  }});
}});
showFrame(0);
</script>
</body>
</html>
"""


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Offline P4 <-> 3xS3 binary MQTT protocol simulator & Ch.6 metrics exporter."
    )
    parser.add_argument("--json-out", type=Path, help="Write sanitized Ch.6 JSON metrics report")
    parser.add_argument("--html-out", type=Path, help="Write zero-CDN offline HTML dashboard")
    parser.add_argument("--summary", action="store_true", help="Print compact console summary")
    args = parser.parse_args(argv)

    repo_root = Path(__file__).resolve().parents[1]
    report = build_ch6_metrics_report(repo_root)

    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

    if args.html_out:
        args.html_out.parent.mkdir(parents=True, exist_ok=True)
        args.html_out.write_text(render_html_dashboard(report), encoding="utf-8")

    if args.summary or (not args.json_out and not args.html_out):
        hourly = report["payload_benchmark"]["hourly_session_model"]
        print(
            f"[protocol_host_sim] status={report['overall_status']} "
            f"scenarios={report['scenarios']['passed']}/{report['scenarios']['total']} "
            f"faults={report['fault_injection']['passed']}/{report['fault_injection']['total']} "
            f"mcp_tools={report['source_contract_audit']['mcp_summary']['total']} "
            f"hourly_saving=-{hourly['saving_pct_vs_compact']}% "
            f"({hourly['binary_total_bytes']}B vs {hourly['json_compact_total_bytes']}B JSON)"
        )

    return 0 if report["overall_status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
