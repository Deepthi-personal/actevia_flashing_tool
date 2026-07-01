import argparse
import sys
import time
from pathlib import Path

# Allow running as a standalone file from repo root without extra PYTHONPATH setup.
ROOT_DIR = Path(__file__).resolve().parent
HAL_DIR = ROOT_DIR / "hal"
if str(HAL_DIR) not in sys.path:
    sys.path.insert(0, str(HAL_DIR))
ECU_WAKEUP_DELAY = 10

from hal.diag_handler import GenericDiagHandler
from hal.doip_connection import DoIPConnection
from hal.doip_discovery import discover_ecus
from hal.security import configure_security, unlock_security
from udsoncan import configs
from udsoncan.common.DidCodec import AsciiCodec
from udsoncan import NegativeResponseException, TimeoutException


def parse_hex_or_int(value: str) -> int:
    """Accepts 0xNNNN or decimal."""
    return int(value, 0)


def build_udsoncan_config(read_did: int, ascii_length: int):
    cfg = configs.default_client_config.copy()
    if ascii_length > 0:
        cfg["data_identifiers"] = {read_did: AsciiCodec(ascii_length)}
    return cfg


def discover_target_ip(cli_ip: str, use_discovery: bool) -> str:
    if cli_ip:
        return cli_ip
    if not use_discovery:
        raise RuntimeError("Target IP is required (use --ip or --discover).")

    devices = discover_ecus()
    if not devices:
        raise RuntimeError("No ECU found during DoIP discovery.")

    return devices[0]["ip"]


def connect_with_retries(diag: GenericDiagHandler, ip: str, tester_addr: int, ecu_addr: int, retries: int, delay: float):
    last_error = None
    for attempt in range(1, retries + 1):
        try:
            diag.conn = DoIPConnection(
                ecu_ip=ip,
                tester_addr=tester_addr,
                ecu_addr=ecu_addr
            )
            diag.connect_hardware()
            return
        except Exception as exc:
            last_error = exc
            if attempt < retries:
                time.sleep(delay)
    raise RuntimeError(f"DoIP connection failed after {retries} attempt(s): {last_error}")


def read_did_with_retries(diag: GenericDiagHandler, did: int, retries: int, delay: float):
    last_error = None
    for attempt in range(1, retries + 1):
        try:
            return diag.execute_command(diag.client.read_data_by_identifier, did)
        except (NegativeResponseException, TimeoutException, Exception) as exc:
            last_error = exc
            if attempt < retries:
                time.sleep(delay)
    raise RuntimeError(f"Failed to read DID 0x{did:04X} after {retries} attempt(s): {last_error}")

def ecu_reset(diag: GenericDiagHandler, did: int):
    """ perform a ecu reset """
    try:
        print(f"Performing ECU reset: {hex(did)}")
        return diag.execute_command(diag.client.ecu_reset, did)
    except (NegativeResponseException, TimeoutException, Exception) as exc:
        raise RuntimeError(f"Failed to perform {hex(did)} ECU reset: {exc}")

def security_configuration(diag: GenericDiagHandler, retries: int, delay: float):
    last_error = None
    for attempt in range(1, retries + 1):
        try:
            return diag.execute_command(configure_security, diag.client)
        except (NegativeResponseException, TimeoutException, Exception) as exc:
            last_error = exc
            if attempt < retries:
                time.sleep(delay)
    raise RuntimeError(f"Security configuration failed after {retries} attempt(s): {last_error}")

def security_unlock(diag: GenericDiagHandler, level: int, retries: int, delay: float):
    last_error = None
    for attempt in range(1, retries + 1):
        try:
            return diag.execute_command(unlock_security, diag.client, level=level)
        except (NegativeResponseException, TimeoutException, Exception) as exc:
            last_error = exc
            if attempt < retries:
                time.sleep(delay)
    raise RuntimeError(f"Security unlock failed for level {hex(level)} after {retries} attempt(s): {last_error}")

def decode_did_response(resp):
    """
    Return a user-friendly value from udsoncan DID response.
    Falls back safely when codec/output shape differs.
    """
    # Preferred path when udsoncan decoded value is available.
    if hasattr(resp, "service_data") and hasattr(resp.service_data, "values"):
        values = resp.service_data.values
        if isinstance(values, dict) and values:
            first_value = next(iter(values.values()))
            if isinstance(first_value, (bytes, bytearray)):
                try:
                    return first_value.decode("ascii", errors="replace").strip("\x00")
                except Exception:
                    return first_value.hex()
            return str(first_value)

    # Fallback: try raw payload and remove SID(0x62)+DID(2 bytes).
    if hasattr(resp, "data") and isinstance(resp.data, (bytes, bytearray)):
        payload = bytes(resp.data)
        if len(payload) >= 3:
            payload = payload[3:]
        try:
            return payload.decode("ascii", errors="replace").strip("\x00")
        except Exception:
            return payload.hex()

    return str(resp)


def main():
    parser = argparse.ArgumentParser(
        description="Standalone DoIP + UDS script to read ECU software version DID."
    )
    parser.add_argument("--ip", help="Target ECU IP address")
    parser.add_argument("--discover", action="store_true", help="Auto-discover ECU IP over DoIP broadcast")
    parser.add_argument("--did", default="0xF188", help="DID to read (default: 0xF188)")
    parser.add_argument("--session", default="0x03", help="Session to switch before DID read (default: 0x03)")
    parser.add_argument("--tester-addr", default="0x0E00", help="Tester logical address (default: 0x0E00)")
    parser.add_argument("--ecu-addr", default="0x0E01", help="ECU logical address (default: 0x0E01)")
    parser.add_argument("--connect-retries", type=int, default=3, help="Connection retries (default: 3)")
    parser.add_argument("--read-retries", type=int, default=3, help="DID read retries (default: 3)")
    parser.add_argument("--retry-delay", type=float, default=1.5, help="Retry delay in seconds (default: 1.5)")
    parser.add_argument(
        "--ascii-len",
        type=int,
        default=32,
        help="Expected ASCII length for DID codec; set 0 to disable ASCII codec (default: 32)"
    )
    parser.add_argument("--version", action="store_true", help="Fetch sw version")
    parser.add_argument("--reset", action="store_true", help="Perform ECU reset")
    parser.add_argument("--reset-type", default="0x01", help="Type of ECU reset to perform (default: 0x01)")
    parser.add_argument("--security-level", default="0x01", help="Type of security level to unlock (default: 0x01)")
    args = parser.parse_args()

    did = parse_hex_or_int(args.did)
    session = parse_hex_or_int(args.session)
    tester_addr = parse_hex_or_int(args.tester_addr)
    ecu_addr = parse_hex_or_int(args.ecu_addr)

    diag = None
    try:
        target_ip = discover_target_ip(args.ip, args.discover)
        cfg = build_udsoncan_config(did, args.ascii_len)
        diag = GenericDiagHandler(cfg)

        connect_with_retries(
            diag=diag,
            ip=target_ip,
            tester_addr=tester_addr,
            ecu_addr=ecu_addr,
            retries=max(1, args.connect_retries),
            delay=max(0.0, args.retry_delay),
        )

        diag.execute_command(diag.client.change_session, session)
        if args.reset:
            security_configuration(diag, retries=max(1, args.read_retries), delay=max(0.0, args.retry_delay))
            security_unlock(diag, parse_hex_or_int(args.security_level), retries=max(1, args.read_retries), delay=max(0.0, args.retry_delay))
            ecu_reset(diag, parse_hex_or_int(args.reset_type))
            print(f"waiting for {ECU_WAKEUP_DELAY}s")
            time.sleep(ECU_WAKEUP_DELAY)
            print(f"ECU reset {parse_hex_or_int(args.reset_type)} completed")
        if not args.version:
            return 0
        sw_version = read_did_with_retries(
            diag=diag,
            did=did,
            retries=max(1, args.read_retries),
            delay=max(0.0, args.retry_delay),
        )
        decoded_value = decode_did_response(sw_version)

        print(f"Connected ECU IP: {target_ip}")
        print(f"Session: 0x{session:02X}")
        print(f"DID 0x{did:04X} decoded value: {decoded_value}")
        print(f"DID 0x{did:04X} raw response: {sw_version}")
        return 0

    except Exception as exc:
        print(f"ERROR: {exc}")
        return 1
    finally:
        if diag is not None:
            try:
                diag.close()
            except Exception:
                pass


if __name__ == "__main__":
    # python "c:\Actevia\Flashing\ActFlashTool\Cursor_Integration\integrated_phase123\standalone_doip_sw_version.py" - -help
    sys.exit(main())

