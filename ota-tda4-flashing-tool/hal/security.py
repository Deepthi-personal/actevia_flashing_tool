from udsoncan.client import Client
from com.comm_bus import bus
import binascii

class SecurityModule:
    def calculate_key_1(self, seed):
        # Your custom algorithm here
        return seed ^ 0x1234

def calculate_crc(data: bytes) -> int:
    """
    Standard CRC32 calculation.
    Placeholder until ECU security algorithm is provided.
    """
    return binascii.crc32(data) & 0xFFFFFFFF

def calculate_key(seed: bytes, level: int = None, params=None) -> bytes:
    """
    SecurityAccess key algorithm.
    udsoncan will introspect arguments automatically.
    """
    seed_val = int.from_bytes(seed, "big")
    key_val = seed_val ^ 0xA5A5
    return key_val.to_bytes(2, "big")
    # data = seed + b"\xA5\x5A"
    # crc = calculate_crc(data)
    # return crc.to_bytes(4, "big")

def configure_security(client: Client) -> None:
    """
    Registers the security algorithm with udsoncan client.
    This MUST be called before unlock_security().
    """
    client.config["security_algo"] = calculate_key
    client.config["security_algo_params"] = None

def unlock_security(client: Client, level: int = 0x01) -> None:
    """
    Performs SecurityAccess using udsoncan's built-in mechanism.
    """
    bus.publish("STATUS_LOG", f" Unlocking Security Level 0x{level:02X}")
    client.unlock_security_access(level)
    bus.publish("STATUS_LOG", "Security Unlocked")