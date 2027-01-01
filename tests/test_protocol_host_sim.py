"""Comprehensive offline pytest suite for xiaozhi_p4 binary MQTT protocol & host simulator."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = REPO_ROOT / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import protocol_host_sim as sim

# ============================================================================
# 1. Wire Format, Struct Sizes & C Header ABI Alignment
# ============================================================================


def test_packed_struct_wire_sizes() -> None:
    assert sim.CMD_PACKET_STRUCT.size == 8
    assert sim.SCENE_PACKET_STRUCT.size == 12
    assert sim.RGB_LIGHT_PACKET_STRUCT.size == 16
    assert sim.HEARTBEAT_V1_STRUCT.size == 17
    assert sim.ANNOUNCE_V2_STRUCT.size == 28
    assert sim.HEARTBEAT_V2_STRUCT.size == 73
    assert sim.HEARTBEAT_V3_STRUCT.size == 95


def test_c_header_sizeof_abi_cross_check(tmp_path: Path) -> None:
    gcc = shutil.which("gcc")
    if not gcc:
        pytest.skip("gcc not available on PATH")

    probe_c = tmp_path / "probe_sizeof.c"
    probe_exe = tmp_path / "probe_sizeof.exe"
    header_include = (REPO_ROOT / "shared").as_posix()
    probe_c.write_text(
        """#include <stdio.h>
#include <stddef.h>
#include "mqtt_iot_protocol.h"
int main(void) {
    printf("cmd=%zu\\n", sizeof(iot_command_packet_t));
    printf("scene=%zu\\n", sizeof(iot_scene_packet_t));
    printf("rgb=%zu\\n", sizeof(iot_rgb_light_packet_t));
    printf("hb1=%zu\\n", sizeof(iot_heartbeat_packet_t));
    printf("ann2=%zu\\n", sizeof(iot_announce_v2_packet_t));
    printf("hb2=%zu\\n", sizeof(iot_heartbeat_v2_packet_t));
    printf("hb3=%zu\\n", sizeof(iot_heartbeat_v3_packet_t));
    printf("hb2_main_power_off=%zu\\n", offsetof(iot_heartbeat_v2_packet_t, main_power_status));
    printf("hb3_rgb_count_off=%zu\\n", offsetof(iot_heartbeat_v3_packet_t, rgb_count));
    return 0;
}
""",
        encoding="utf-8",
    )
    subprocess.run(
        [gcc, "-std=c11", f"-I{header_include}", str(probe_c), "-o", str(probe_exe)],
        check=True,
        capture_output=True,
        text=True,
    )
    out = subprocess.run([str(probe_exe)], check=True, capture_output=True, text=True).stdout
    parsed = dict(line.split("=") for line in out.strip().splitlines())
    assert int(parsed["cmd"]) == sim.CMD_PACKET_STRUCT.size == 8
    assert int(parsed["scene"]) == sim.SCENE_PACKET_STRUCT.size == 12
    assert int(parsed["rgb"]) == sim.RGB_LIGHT_PACKET_STRUCT.size == 16
    assert int(parsed["hb1"]) == sim.HEARTBEAT_V1_STRUCT.size == 17
    assert int(parsed["ann2"]) == sim.ANNOUNCE_V2_STRUCT.size == 28
    assert int(parsed["hb2"]) == sim.HEARTBEAT_V2_STRUCT.size == 73
    assert int(parsed["hb3"]) == sim.HEARTBEAT_V3_STRUCT.size == 95
    assert int(parsed["hb2_main_power_off"]) == 65
    assert int(parsed["hb3_rgb_count_off"]) == 73


def test_all_packet_roundtrips_and_le_sensor_encoding() -> None:
    cmd = sim.CommandPacket(sim.IotCommand.SET_SERVO, 1, 6, 135)
    raw = cmd.pack()
    assert len(raw) == 8
    assert sim.CommandPacket.unpack(raw) == cmd

    for mv in (0, 255, 256, 1209, 2640, 3100, 65535):
        sp = sim.CommandPacket.sensor_report(3, sim.IotSensorType.FLAME_MV, mv)
        decoded = sim.CommandPacket.unpack(sp.pack())
        assert decoded.command == sim.IotCommand.SENSOR_REPORT
        assert decoded.sensor_value_u16() == mv

    ann = sim.AnnounceV2Packet(device_id=2, gpio_index=16, value=1, device_name="2F_Device")
    assert sim.AnnounceV2Packet.unpack(ann.pack()) == ann

    hb1 = sim.HeartbeatV1Packet(device_id=1, mac_str="A10000000001")
    assert sim.HeartbeatV1Packet.unpack(hb1.pack()) == hb1

    rgb = sim.RgbLightPacket(
        device_id=2, index=0, red=12, green=34, blue=56, brightness=78, effect=2, speed=9
    )
    assert sim.RgbLightPacket.unpack(rgb.pack()) == rgb

    scene = sim.ScenePacket(scene_id=sim.IotSceneId.MOVIE, source=sim.IotSource.VOICE)
    assert sim.ScenePacket.unpack(scene.pack()) == scene

    hb2 = sim.HeartbeatV2Packet(
        device_id=3,
        device_name="3F_Device",
        mac_str="A30000000003",
        light_count=1,
        relay_count=0,
        servo_count=3,
        sensor_count=2,
        lights=(1, 0, 0),
        servos=(4, 0, 2),
        smoke_mv=2900,
        rain_mv=2100,
        fire_status=0,
        rain_status=1,
        uptime_s=123456,
        main_power_status=1,
    )
    assert sim.HeartbeatV2Packet.unpack(hb2.pack()) == hb2

    hb3 = sim.HeartbeatV3Packet(
        v2=sim.HeartbeatV2Packet(
            protocol_version=sim.IOT_PROTOCOL_VERSION_V3,
            device_id=2,
            device_name="2F_Device",
            mac_str="A20000000002",
        ),
        rgb_count=1,
        rgb_on=(1, 0),
        rgb_red=(255, 0),
        rgb_green=(160, 0),
        rgb_blue=(80, 0),
        rgb_brightness=(65, 0),
        rgb_effect=(1, 0),
        current_scene=sim.IotSceneId.HOME,
    )
    assert sim.HeartbeatV3Packet.unpack(hb3.pack()) == hb3


@pytest.mark.parametrize(
    ("cls", "min_len"),
    [
        (sim.CommandPacket, 8),
        (sim.ScenePacket, 12),
        (sim.RgbLightPacket, 16),
        (sim.HeartbeatV1Packet, 17),
        (sim.AnnounceV2Packet, 28),
        (sim.HeartbeatV2Packet, 73),
        (sim.HeartbeatV3Packet, 95),
    ],
)
def test_truncated_packets_raise_decode_error(cls: type, min_len: int) -> None:
    with pytest.raises(sim.ProtocolDecodeError):
        cls.unpack(b"\x00" * (min_len - 1))


# ============================================================================
# 2. Binary vs Equivalent JSON Payload Compression Benchmark
# ============================================================================


def test_payload_compression_benchmark_strictly_saves_bytes() -> None:
    bench = sim.build_payload_benchmark()
    frames = bench["frames"]
    assert len(frames) == 8
    for f in frames:
        assert f["binary_bytes"] < f["json_compact_bytes"] <= f["json_standard_bytes"]
        assert f["saving_pct_vs_compact"] > 50.0
        assert f["compression_ratio_compact"] > 2.0

    hourly = bench["hourly_session_model"]
    assert hourly["total_frames"] == 3552
    assert hourly["binary_total_bytes"] < hourly["json_compact_total_bytes"]
    assert hourly["saving_pct_vs_compact"] > 75.0


# ============================================================================
# 3. Full P4 <-> 3xS3 Protocol Scenarios & Edge Cases
# ============================================================================


def test_all_eight_end_to_end_scenarios_pass() -> None:
    scenarios = sim.run_all_scenarios()
    assert len(scenarios) == 8
    for s in scenarios:
        assert s["passed"], f"Scenario failed: {s}"


def test_1f_emergency_and_mac_fallback_response() -> None:
    clock = sim.VirtualClock(initial_ms=5000)
    bus = sim.InMemoryMqttBus(clock)
    host = sim.P4HostController(bus, clock)
    s1 = sim.SlaveFloorNode(1, bus, clock)
    host.connect()
    s1.connect()
    s1.publish_heartbeat()

    host.send_broadcast(sim.IotCommand.EMERGENCY)
    assert s1.lights[0] == 1
    assert s1.servos[0] == 2  # SERVO_90
    assert host.devices["floor1_hall_light"].power_on is True

    # Test MAC-based floor lookup when resp payload carries device_id=0
    ack_zero_dev = sim.CommandPacket(sim.IotCommand.SET_LIGHT, 0, 0, 0).pack()
    bus.publish(
        "sim_injector",
        f"{sim.MQTT_TOPIC_RESP_PREFIX}{s1.mac}",
        ack_zero_dev,
        allow_disconnected_inject=True,
    )
    assert host.devices["floor1_hall_light"].power_on is False


def test_3f_servo_mechanical_limits_and_hanger_quantization() -> None:
    clock = sim.VirtualClock(initial_ms=10_000)
    bus = sim.InMemoryMqttBus(clock)
    host = sim.P4HostController(bus, clock)
    s3 = sim.SlaveFloorNode(3, bus, clock)
    host.connect()
    s3.connect()
    s3.publish_heartbeat()

    # Right skylight accepts only 90 or 180; 45 must be rejected
    before = s3.rx_malformed_count
    host.send_command(3, sim.IotCommand.SET_SERVO, 6, 45)
    assert s3.rx_malformed_count == before + 1
    assert s3.servos[0] == 4  # remains closed 180

    # Left skylight accepts only 0 or 90; 135 must be rejected
    host.send_command(3, sim.IotCommand.SET_SERVO, 7, 135)
    assert s3.rx_malformed_count == before + 2
    assert s3.servos[1] == 0

    # Hanger 5-bucket quantization: <=12->0, <=57->25, <=112->90, <=157->135, >157->180
    for requested, expected in ((10, 0), (40, 25), (100, 90), (140, 135), (180, 180)):
        host.send_command(3, sim.IotCommand.SET_SERVO, 8, requested)
        assert host.devices["floor3_hanger"].value == expected


def test_3f_flame_startup_ignore_and_rain_dry_keeps_hanger_collected() -> None:
    clock = sim.VirtualClock(initial_ms=0)
    bus = sim.InMemoryMqttBus(clock)
    host = sim.P4HostController(bus, clock)
    s3 = sim.SlaveFloorNode(3, bus, clock)
    host.connect()
    s3.connect()

    # Within first 3000ms startup ignore window, 0mV must NOT trigger fire
    for _ in range(4):
        clock.advance_ms(500)
        res = s3.sample_sensors_3f(flame_mv=0, rain_mv=3000)
        assert res["fire_status"] == sim.FireStatus.NORMAL

    # Extend hanger, trigger rain (2 samples <=2640mV), then dry (>2640mV)
    s3.servos[2] = 4
    clock.advance_ms(1500)
    s3.sample_sensors_3f(flame_mv=3000, rain_mv=2640)
    s3.sample_sensors_3f(flame_mv=3000, rain_mv=2640)
    assert s3.rain_status == sim.RainStatus.RAINING
    assert s3.servos[2] == 0

    s3.sample_sensors_3f(flame_mv=3000, rain_mv=2900)
    assert s3.rain_status == sim.RainStatus.DRY
    assert s3.servos[2] == 0  # stays collected after rain clears


def test_rgb_blink_cancelled_by_new_command_and_disconnect() -> None:
    _clock, _bus, host, slaves = sim._make_cluster()
    assert host.start_rgb_blink(2, 0, 255, 100, 0, 90, 4) is True
    assert host.rgb_blink.active is True

    # Sending a normal RGB command must cancel blink immediately
    host.send_rgb_light(2, 0, 10, 20, 30, 50, sim.IotLightEffect.BREATHE, 2)
    assert host.rgb_blink.active is False
    assert slaves[2].rgb.effect == int(sim.IotLightEffect.BREATHE)

    # Legacy non-red warning effect routes to P4 blink, red warning stays native WARNING
    assert host.mcp_call(
        "self.iot.set_rgb_light",
        {"red": 0, "green": 255, "blue": 0, "brightness": 70, "effect": 3, "blink_count": 2},
    )
    assert host.rgb_blink.active is True
    host.disconnect()
    assert host.rgb_blink.active is False


# ============================================================================
# 4. Fault Injection, Real Source Audit & Ch.6 Sanitized Export Verification
# ============================================================================


def test_all_fourteen_fault_injection_vectors_survive() -> None:
    faults = sim.run_fault_injection_suite()
    assert len(faults) == 14
    for f in faults:
        assert f["passed"], f"Fault vector failed: {f}"


def test_repo_source_contract_audit_passes() -> None:
    audit = sim.audit_repo_sources(REPO_ROOT)
    assert audit["all_passed"], f"Source audit failed: {audit['checks']}"
    assert audit["mcp_summary"]["total"] == 28
    assert audit["mcp_summary"]["domains"] == {"iot": 20, "face": 6, "gesture": 2}
    assert audit["mcp_summary"]["user_only"] == 5
    assert audit["mcp_summary"]["ai_visible"] == 23


def test_ch6_json_and_zero_cdn_html_export_sanitized(tmp_path: Path) -> None:
    json_out = tmp_path / "ch6_metrics.json"
    html_out = tmp_path / "dashboard.html"
    rc = sim.main(["--json-out", str(json_out), "--html-out", str(html_out)])
    assert rc == 0

    raw_json = json_out.read_text(encoding="utf-8")
    raw_html = html_out.read_text(encoding="utf-8")
    data = json.loads(raw_json)
    assert data["overall_status"] == "PASS"
    assert data["schema_version"] == "xiaozhi-p4-ch6-metrics/v1.1"
    assert data["sanitization"]["offline_zero_network"] is True

    # Zero-CDN & strict sanitization checks on BOTH JSON and HTML outputs
    for content in (raw_json, raw_html):
        assert not re.search(r"https?://", content, re.IGNORECASE)
        assert not re.search(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", content)
        assert not re.search(r"[A-Za-z]:\\", content)
        assert not re.search(r"(?:Users|home)/[A-Za-z0-9._-]+/", content)
        assert not re.search(r"(?:sk-|ghp_)[A-Za-z0-9]{10,}", content)
