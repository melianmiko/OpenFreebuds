from openfreebuds.driver.huawei.utils import crc16_xmodem, build_table_row
from openfreebuds.exceptions import OfbPackageChecksumError


def read_variable_tlvs(data: bytes):
    """HONOR encodes lengths in big-endian groups of seven bits."""
    pos = 0
    while pos < len(data):
        tag = data[pos]
        pos += 1
        length = 0
        for part in data[pos:pos + 3]:  # At most three groups for a 16-bit frame.
            pos += 1
            length = (length << 7) | (part & 0x7f)
            if part < 0x80:
                break
        else:
            raise ValueError("Invalid TLV length")
        if pos + length > len(data):
            raise ValueError("Truncated TLV value")
        yield tag, data[pos:pos + length]
        pos += length


class HuaweiSppPackage:
    @staticmethod
    def change_rq(cmd: bytes, parameters: list[tuple[int, bytes | int]]):
        return HuaweiSppPackage(cmd=cmd, resp=cmd, parameters=parameters)

    @staticmethod
    def change_rq_nowait(cmd: bytes, parameters: list[tuple[int, bytes | int]]):
        return HuaweiSppPackage(cmd=cmd, parameters=parameters)

    @staticmethod
    def read_rq(cmd: bytes, parameters: list[int]):
        return HuaweiSppPackage(cmd=cmd,
                                resp=cmd,
                                parameters=[(i, b"") for i in parameters])

    def __init__(self, cmd: bytes, parameters: list[tuple[int, bytes | int]] = None, resp: bytes = b""):
        """
        Build new package
        """
        assert len(cmd) == 2
        self.command_id = cmd
        self.response_id = resp
        self.parameters: dict[int, bytes] = {}

        if parameters is not None:
            for p_type, p_value in parameters:
                if isinstance(p_value, int):
                    p_value = p_value.to_bytes(1, signed=True, byteorder="big")
                self.parameters[p_type] = p_value

    def __str__(self):
        out = [f"command={self.command_id.hex()}"]
        for p_type in self.parameters:
            p_value = self.parameters[p_type]
            out.append(f"param_{p_type}={p_value}")
        return ", ".join(out)

    def to_table_string(self):
        """
        Pretty-print this pacakge contents
        """
        hex_len = 40
        for p_type in self.parameters:
            cand_l = self.parameters[p_type].hex()
            if len(cand_l) > hex_len:
                hex_len = len(cand_l)

        out = build_table_row(12, "COMMAND_ID")
        out += build_table_row(10, "2 bytes")
        out += build_table_row(hex_len, self.command_id.hex(), []) + "\n"

        out += (30 + hex_len) * "=" + "\n"
        for p_type in self.parameters:
            p_value = self.parameters[p_type]
            out += build_table_row(12, f"PARAM {p_type}")
            out += build_table_row(10, f"{len(p_value)} bytes")
            out += build_table_row(hex_len, p_value.hex())

            if all(c < 128 for c in p_value):
                # ASCII string
                out += p_value.decode("ascii")
            out += "\n"
        return out

    def find_param(self, *args) -> bytes:
        """
        Get parameter value by one of provided types
        """
        for p_type in args:
            if p_type in self.parameters:
                return self.parameters[p_type]

        return b""

    def to_bytes(self):
        """
        Convert this package to bytes.
        Used to send them to device
        """
        # Build body (command_id + parameters)
        body = self.command_id
        for p_type in self.parameters:
            p_value = self.parameters[p_type]
            p_type = p_type.to_bytes(1, byteorder="big")
            p_length = len(p_value).to_bytes(1, byteorder="big")
            body += p_type + p_length + p_value

        # Build package
        result = b"Z" + (len(body) + 1).to_bytes(2, byteorder="big") + b"\x00" + body
        result += crc16_xmodem(result)
        return result

    @staticmethod
    def re_checksum(data: bytes):
        return HuaweiSppPackage.from_bytes(data, validate_checksum=False).to_bytes()

    @staticmethod
    def from_bytes(data: bytes, validate_checksum=False, variable_tlv_commands=()):
        """
        Create Package from bytes.
        Used to parse incoming data.
        """
        assert data[0] == 90
        assert data[3] == 0

        if validate_checksum:
            crc_data = data[0:-2]
            crc_value = data[-2:]
            if crc16_xmodem(crc_data) != crc_value:
                raise OfbPackageChecksumError(f"{crc16_xmodem(crc_data)} != {crc_value}")

        length = int.from_bytes(data[1:3], byteorder="big")

        command_id = data[4:6]
        package = HuaweiSppPackage(command_id)
        if command_id in variable_tlv_commands:
            package.parameters = dict(read_variable_tlvs(data[6:length + 3]))
            return package

        position = 6
        while position < length + 3:
            p_type = data[position]
            p_length = data[position + 1]
            p_value = data[position + 2:position + p_length + 2]
            package.parameters[p_type] = p_value
            position += p_length + 2

        return package
