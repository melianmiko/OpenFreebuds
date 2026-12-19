import pytest

from openfreebuds.driver.huawei.driver.debug import FbDriverHuaweiGenericFixture
from openfreebuds.driver.huawei.handler import OfbHuaweiConfigAutoPauseHandler, OfbHuaweiSpatialAudioHandler, OfbHuaweiFeatureSwitchHandler
from openfreebuds.driver.huawei.package import HuaweiSppPackage


@pytest.mark.asyncio
async def test_auto_pause():
    get_auto_pause_rq = bytes.fromhex("5a0005002b110100772a")
    get_auto_pause_resp = bytes.fromhex("5a0006002b11010100cfc3")
    set_auto_pause_on_req = bytes.fromhex("5a0006002b10010101a956")
    set_auto_pause_on_resp = bytes.fromhex("5a0009002b107f04000186a0729d")

    driver = FbDriverHuaweiGenericFixture(
        handlers=[
            OfbHuaweiConfigAutoPauseHandler()
        ],
        package_response_model={
            get_auto_pause_rq: [get_auto_pause_resp],
            set_auto_pause_on_req: [set_auto_pause_on_resp],
        }
    )

    await driver.start()

    # Read
    await driver.send_package(HuaweiSppPackage.from_bytes(get_auto_pause_rq))
    assert await driver.get_property("config", "auto_pause") == "false"

    # Write
    await driver.set_property("config", "auto_pause", "true")
    assert await driver.get_property("config", "auto_pause") == "true"


@pytest.mark.asyncio
async def test_spatial_audio():
    read_rq = HuaweiSppPackage(b"\x2b\xb4", [(1, 24), (2, b""), (3, b"")], resp=b"\x2b\xb4").to_bytes()
    read_resp = HuaweiSppPackage(b"\x2b\xb4", [(1, 24), (2, 2), (3, 1)]).to_bytes()
    write_mode = HuaweiSppPackage.change_rq(b"\x2b\xb4", [(1, 24), (2, 1)]).to_bytes()
    write_effect = HuaweiSppPackage.change_rq(b"\x2b\xb4", [(1, 24), (3, 3)]).to_bytes()
    ack = HuaweiSppPackage(b"\x2b\xb4", [(127, bytes.fromhex("000186a0"))]).to_bytes()

    driver = FbDriverHuaweiGenericFixture(
        handlers=[OfbHuaweiSpatialAudioHandler()],
        package_response_model={
            read_rq: [read_resp],
            write_mode: [ack],
            write_effect: [ack],
        },
    )

    await driver.start()
    assert await driver.get_property("sound", "spatial_audio_mode") == "fixed"
    assert await driver.get_property("sound", "spatial_audio_effect") == "theater"

    await driver.set_property("sound", "spatial_audio_mode", "head_tracking")
    assert await driver.get_property("sound", "spatial_audio_mode") == "head_tracking"

    await driver.set_property("sound", "spatial_audio_effect", "concert_hall")
    assert await driver.get_property("sound", "spatial_audio_effect") == "concert_hall"


@pytest.mark.asyncio
async def test_feature_switch():
    read_adaptive = HuaweiSppPackage(b"\x2b\xb4", [(1, 2), (2, b"")], resp=b"\x2b\xb4").to_bytes()
    resp_adaptive = HuaweiSppPackage(b"\x2b\xb4", [(1, 2), (2, 0)]).to_bytes()
    read_conv = HuaweiSppPackage(b"\x2b\xb4", [(1, 27), (2, b"")], resp=b"\x2b\xb4").to_bytes()
    resp_conv = HuaweiSppPackage(b"\x2b\xb4", [(1, 27), (2, 1)]).to_bytes()
    write_adaptive = HuaweiSppPackage.change_rq(b"\x2b\xb4", [(1, 2), (2, 1)]).to_bytes()
    ack = HuaweiSppPackage(b"\x2b\xb4", [(127, bytes.fromhex("000186a0"))]).to_bytes()

    driver = FbDriverHuaweiGenericFixture(
        handlers=[OfbHuaweiFeatureSwitchHandler({"adaptive_audio": 2, "conversation_awareness": 27})],
        package_response_model={
            read_adaptive: [resp_adaptive],
            read_conv: [resp_conv],
            write_adaptive: [ack],
        },
    )

    await driver.start()
    assert await driver.get_property("config", "adaptive_audio") == "false"
    assert await driver.get_property("config", "conversation_awareness") == "true"

    await driver.set_property("config", "adaptive_audio", "true")
    assert await driver.get_property("config", "adaptive_audio") == "true"
