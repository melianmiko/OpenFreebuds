import json

from openfreebuds.driver.huawei.driver.generic import OfbDriverHandlerHuawei
from openfreebuds.driver.huawei.package import HuaweiSppPackage

CMD_TWS_WEAR_STATE_READ = b"\x2b\x25"
CMD_TWE_WEAR_STATE_NOTIFY = b'+\x03'


class OfbHuaweiStateInEarHandler(OfbDriverHandlerHuawei):
    """
    TWS in-ear state detection handler
    """

    handler_id = "tws_in_ear"
    commands = [CMD_TWE_WEAR_STATE_NOTIFY, CMD_TWS_WEAR_STATE_READ]

    def __init__(self, w_read: bool = False, w_in_case: bool = False):
        """
        @param w_read: Device supports wear state read with CMD_TWS_WEAR_STATE command
        @param w_in_case: Also read in-case params (3, 4) for single-earbud wear detection
        """
        self.w_read = w_read
        self.w_in_case = w_in_case

    async def on_init(self):
        await self.driver.put_property("state", "in_ear", "false")
        if self.w_read:
            params = [1, 2, 3, 4] if self.w_in_case else [1, 2]
            resp = await self.driver.send_package(HuaweiSppPackage.read_rq(CMD_TWS_WEAR_STATE_READ, params))
            await self.on_package(resp)

    async def on_package(self, package: HuaweiSppPackage):
        if package.command_id == CMD_TWS_WEAR_STATE_READ:
            first = package.find_param(1)
            second = package.find_param(2)
            if len(first) == len(second) == 1:
                third = package.find_param(3)
                fourth = package.find_param(4)
                if len(third) == len(fourth) == 1:
                    worn = (first[0] == 1, second[0] == 1)
                    in_case = (third[0] == 1, fourth[0] == 1)
                    in_ear = any(worn) and all(w or c for w, c in zip(worn, in_case))
                else:
                    in_ear = first[0] == 1 and second[0] == 1
                await self.driver.put_property("state", "in_ear", json.dumps(in_ear))
            return

        value = package.find_param(8, 9)
        if len(value) == 1:
            await self.driver.put_property("state", "in_ear", json.dumps(value[0] == 1))
