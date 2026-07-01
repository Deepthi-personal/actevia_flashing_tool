
successful_activation_response = bytearray(
    [
        int(x, 16)
        for x in "02 fd 00 06 00 00 00 09 0e 00 00 37 10 00 00 00 00".split(" ")
    ]
)

import base64
import socket
import struct
import threading
import time
from datetime import datetime

# ===================================================

SECURITY_UNLOCKED = False
LAST_SEED = b"\x00\x00"
ERASE_IN_PROGRESS = False
DOWNLOAD_ACTIVE = False
EXPECTED_SIZE = 0
RECEIVED_SIZE = 0
file= None

def calculate_key(seed: bytes) -> bytes:
    seed_val = int.from_bytes(seed, "big")
    key_val = seed_val ^ 0xA5A5
    return key_val.to_bytes(2, "big")

SECURITY_KEY_ATTEMPTS = 0


class MockDoIPECU:
    def __init__(self, host='0.0.0.0', port=13400):
        self.host = host
        self.port = port
        self.server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

    def build_doip_pkt(self, payload_type, payload):
        return struct.pack("!BBHI", 0x02, 0xFD, payload_type, len(payload)) + payload

    @staticmethod
    def _recv_exact(conn, size):
        """Read exactly `size` bytes from TCP stream."""
        data = b""
        while len(data) < size:
            chunk = conn.recv(size - len(data))
            if not chunk:
                return None
            data += chunk
        return data

    def handle_client(self, conn):
        global SECURITY_UNLOCKED
        global LAST_SEED
        global ERASE_IN_PROGRESS
        global DOWNLOAD_ACTIVE
        global EXPECTED_SIZE
        global RECEIVED_SIZE
        global SECURITY_KEY_ATTEMPTS
        global file

        
        # Disable Nagle's algorithm to send immediately
        conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        print(f"[{datetime.now().strftime('%H:%M:%S')}][ECU] Connected to tester")
        try:
            while True:
                header = self._recv_exact(conn, 8)
                if not header:
                    print(f"[{datetime.now().strftime('%H:%M:%S')}]***********Client disconnected gracefully")
                    break

                _, _, p_type, p_len = struct.unpack("!BBHI", header)
                payload = self._recv_exact(conn, p_len)
                if payload is None:
                    print(f"[{datetime.now().strftime('%H:%M:%S')}][ECU] Incomplete payload received")
                    break

                if p_type == 0x0005:  # Routing Activation Request
                    print(f"[{datetime.now().strftime('%H:%M:%S')}][ECU] Activation Req received. Using Code 16 for Success.")

                    time.sleep(0.1)  # Keep the stability delay

                    # Construct 13-byte response payload
                    # Tester (2), ECU (2), Status (1), Reserved (8)
                    res_payload = struct.pack(
                        "!HHBLL",
                        0x0E00,  # Tester Address
                        0x0001,  # ECU Address
                        16,#0x00,
                        0x00000000,  # Reserved
                        0x00000000  # Reserved
                    )

                    full_packet = self.build_doip_pkt(0x0006, res_payload)
                    conn.sendall(full_packet)
                    print(f"[{datetime.now().strftime('%H:%M:%S')}][ECU] Sent Activation SUCCESS (Code 16). Hex: {full_packet.hex()}")

                elif p_type == 0x8001:  # Diagnostic Message
                    sa, ta = struct.unpack("!HH", payload[:4])
                    uds_payload = payload[4:]
                    print(f"[{datetime.now().strftime('%H:%M:%S')}][ECU] UDS Req received: {uds_payload.hex()}")
                    ack_packet = struct.pack("!HHB", ta, sa, 0x00)
                    conn.sendall(self.build_doip_pkt(0x8002, ack_packet))
                    if uds_payload[0] == 0x10:
                        requested_session = uds_payload[1]
                        # Response: 0x50 (Positive SID) + Subfunction + Timing Params
                        uds_res = struct.pack("!BBHH",
                                              0x50,  # Service ID (0x10 + 0x40)
                                              requested_session,  # Echo the session (0x03)
                                              0x0032,  # P2 timing (50ms)
                                              0x01F4  # P2* timing (500ms)
                                              )
                        res_msg = struct.pack("!HH", ta, sa) + uds_res
                        conn.sendall(self.build_doip_pkt(0x8001, res_msg))
                        print(f"[{datetime.now().strftime('%H:%M:%S')}][ECU] Sent Positive Response for Session {hex(requested_session)}")
                    # ReadDataByIdentifier (0x22)
                    elif uds_payload[0] == 0x22 and len(uds_payload) >= 3:
                        did = int.from_bytes(uds_payload[1:3], "big")
                        print(f"[{datetime.now().strftime('%H:%M:%S')}][ECU] ReadDataByIdentifier request for DID {hex(did)}")

                        did_map = {
                            0xF191: b"P600-7050140-AB",
                            0xF180: b"P600-705AB00-AAAAE",
                            0xF188: b"P600-705AB50-AAAAE",
                            0xF112: b"P600-705AB52-AAAAE",
                            0xF113: b"P600-705AB51-AAAAE",
                            # Keep VIN support for backward compatibility.
                            0xF190: b"TESTVIN123456789X",
                        }

                        if did in did_map:
                            value = did_map[did]
                            uds_res = b"\x62" + uds_payload[1:3] + value
                            print(f"[{datetime.now().strftime('%H:%M:%S')}][ECU] Sent DID {hex(did)} response: {value.decode(errors='replace')}")
                        else:
                            uds_res = b"\x7F\x22\x31"  # RequestOutOfRange
                            print(f"[{datetime.now().strftime('%H:%M:%S')}][ECU] DID {hex(did)} not supported. Sent NRC 0x31")

                        res_msg = struct.pack("!HH", ta, sa) + uds_res
                        conn.sendall(self.build_doip_pkt(0x8001, res_msg))
                    ###SecurityAccess (0x27)
                    # =======================
                    # SecurityAccess (0x27)
                    # =======================

                    # Request Seed (27 01)
                    elif uds_payload[0] == 0x27 and uds_payload[1] == 0x01:
                        LAST_SEED = b"\x12\x34"
                        uds_res = b"\x67\x01" + LAST_SEED
                        
                        #SECURITY_KEY_ATTEMPTS = 0   # ✅ reset for new challenge
                        
                        res_msg = struct.pack("!HH", ta, sa) + uds_res
                        conn.sendall(self.build_doip_pkt(0x8001, res_msg))

                        print(f"[{datetime.now().strftime('%H:%M:%S')}][ECU] Sent SecurityAccess Seed")

                    # # Send Key (27 02)
                    # elif uds_payload[0] == 0x27 and uds_payload[1] == 0x02:
                    #     received_key = uds_payload[2:]

                    #     # SAME algorithm as tester
                    #     seed_val = int.from_bytes(LAST_SEED, "big")
                    #     expected_key = (seed_val ^ 0xA5A5).to_bytes(2, "big")

                    #     print(f"[ECU] Received key: {received_key.hex()}")
                    #     print(f"[ECU] Expected key: {expected_key.hex()}")

                    #     if received_key == expected_key:
                    #         SECURITY_UNLOCKED = True
                    #         uds_res =  b"\x67\x02"
                    #         print("[ECU] Security Unlocked")
                    #     else:
                    #         uds_res = b"\x7F\x27\x35"  # InvalidKey

                    #     # 🔴 THIS WAS MISSING
                    #     res_msg = struct.pack("!HH", ta, sa) + uds_res
                    #     conn.sendall(self.build_doip_pkt(0x8001, res_msg))

                    elif uds_payload[0] == 0x27 and uds_payload[1] == 0x02:
                        SECURITY_KEY_ATTEMPTS += 1
                        print(f"[{datetime.now().strftime('%H:%M:%S')}][ECU] Security key attempt #{SECURITY_KEY_ATTEMPTS}")

                        if SECURITY_KEY_ATTEMPTS <= 3:
                            uds_res = b"\x7F\x27\x21"  # BusyRepeatRequest
                            print(f"[{datetime.now().strftime('%H:%M:%S')}][ECU] Sending retryable NRC 0x21")
                        else:
                            uds_res = b"\x67\x02"
                            SECURITY_UNLOCKED = True
                            print(f"[{datetime.now().strftime('%H:%M:%S')}][ECU] Security unlocked")

                        conn.sendall(
                            self.build_doip_pkt(
                                0x8001, struct.pack("!HH", ta, sa) + uds_res
                            )
                        )


                    ##RoutineControl – Erase Flash (0x31)
                    elif uds_payload[0] == 0x31:
                        if not SECURITY_UNLOCKED:
                            uds_res = b"\x7F\x31\x33"  # SecurityAccessDenied

                        else:
                            subfunc = uds_payload[1]
                            routine_id = uds_payload[2:4]

                            if routine_id == b"\xF0\x00" and subfunc == 0x01:
                                ERASE_IN_PROGRESS = True
                                uds_res = b"\x71\x01" + routine_id
                                print(f"[{datetime.now().strftime('%H:%M:%S')}][ECU] Erase started")

                            elif routine_id == b"\xF0\x00" and subfunc == 0x03:
                                ERASE_IN_PROGRESS = False
                                uds_res = b"\x71\x03" + routine_id + b"\x00"
                                print(f"[{datetime.now().strftime('%H:%M:%S')}][ECU] Erase completed")

                            else:
                                uds_res = b"\x7F\x31\x31"  # RequestOutOfRange

                        res_msg = struct.pack("!HH", ta, sa) + uds_res
                        conn.sendall(self.build_doip_pkt(0x8001, res_msg))
                    ##RequestDownload (0x34)
                    elif uds_payload[0] == 0x34:
                        if not SECURITY_UNLOCKED:
                            uds_res = b"\x7F\x34\x33"
                        else:
                            EXPECTED_SIZE = int.from_bytes(uds_payload[-4:], "big")
                            RECEIVED_SIZE = 0
                            DOWNLOAD_ACTIVE = True
                            file = open("received.bin", "wb")

                            # MAX_BLOCK_LEN = 1024
                            # MAX_BLOCK_LEN = MAX_BLOCK_LEN * 100 * 100 # 100KB # 100MB
                            #uds_res = bytes([0x74, 0x20, 0x01, 0x00])  # Max block length
                            # uds_res = bytes([0x74, 0x20, (MAX_BLOCK_LEN >> 8) & 0xFF, MAX_BLOCK_LEN & 0xFF])
                            MAX_BLOCK_LEN = 1024 * 100 * 100  # 10,240,000
                            uds_res = bytes([0x74, 0x20, (MAX_BLOCK_LEN >> 8) & 0xFF, MAX_BLOCK_LEN & 0xFF])

                            print(f"[{datetime.now().strftime('%H:%M:%S')}][ECU] Download accepted, size={EXPECTED_SIZE}")

                        res_msg = struct.pack("!HH", ta, sa) + uds_res
                        conn.sendall(self.build_doip_pkt(0x8001, res_msg))

                    #TransferData (0x36)
                    elif uds_payload[0] == 0x36:
                        if not DOWNLOAD_ACTIVE:
                            uds_res = b"\x7F\x36\x24" # NRC 0x24: Sequence Error
                        else:
                            block_counter = uds_payload[1]
                            # The payload starts at index 2 (after 0x36 and block_counter)
                            actual_data_received = uds_payload[2:]
                            RECEIVED_SIZE += len(actual_data_received)
                            file.write(actual_data_received)

                            uds_res = b"\x76" + bytes([block_counter])
                            print(f"[{datetime.now().strftime('%H:%M:%S')}][ECU] TransferData block={block_counter} {RECEIVED_SIZE}/{EXPECTED_SIZE}")

                        res_msg = struct.pack("!HH", ta, sa) + uds_res
                        conn.sendall(self.build_doip_pkt(0x8001, res_msg))
                    ##RequestTransferExit (0x37)
                    elif uds_payload[0] == 0x37:
                        print(f"[ECU] EXPECTED={EXPECTED_SIZE} RECEIVED={RECEIVED_SIZE}")
                        if file:
                            file.close()
                        if RECEIVED_SIZE != EXPECTED_SIZE:
                            print(f"[{datetime.now().strftime('%H:%M:%S')}] [ERROR] Size mismatch! Expected {EXPECTED_SIZE}, got {RECEIVED_SIZE}")
                            uds_res = b"\x7F\x37\x31"
                        else:
                            DOWNLOAD_ACTIVE = False
                            uds_res = b"\x77"
                            print(f"[{datetime.now().strftime('%H:%M:%S')}][ECU] Download finished")
                            print(f"[ECU]saved at:{__import__('os').getcwd()}")  # xxx added

                        res_msg = struct.pack("!HH", ta, sa) + uds_res
                        conn.sendall(self.build_doip_pkt(0x8001, res_msg))
                        if RECEIVED_SIZE == EXPECTED_SIZE:
                            # --- DECODING LOGIC ---
                            try:
                                # Read the 6.35MB encoded file back from disk
                                with open("received.bin", "rb") as f:
                                    encoded_content = f.read()

                                # Decode the WHOLE thing at once
                                decoded_content = base64.b64decode(encoded_content)

                                # Overwrite the file with the REAL 4.76MB binary
                                with open("received.bin", "wb") as f:
                                    f.write(decoded_content)

                                print(
                                    f"[{datetime.now().strftime('%H:%M:%S')}][ECU] Base64 Decoded. Final Size: {len(decoded_content)}")
                            except Exception as e:
                                print(f"[ECU] Post-transfer decoding failed: {e}")
                            # --------------------------
                    ##RequestFileTransfer (0x38)
                    elif uds_payload[0] == 0x38:
                        if not SECURITY_UNLOCKED:
                            uds_res = b"\x7F\x38\x33"
                        else:
                            # mode = uds_payload[1]

                            # 🔴 INITIALIZE FILE TRANSFER STATE
                            # EXPECTED_SIZE = int.from_bytes(uds_payload[-4:], "big")
                            idx = 1
                            mode = uds_payload[idx]
                            idx += 1

                            path_len = int.from_bytes(uds_payload[idx:idx+2], "big")
                            idx += 2
                            file_path = uds_payload[idx:idx+path_len].decode()
                            idx += path_len
                            dfi = uds_payload[idx]
                            idx += 1
                            size_len = uds_payload[idx]
                            idx += 1
                            EXPECTED_SIZE = int.from_bytes(uds_payload[idx:idx+size_len], "big")
                            RECEIVED_SIZE = 0
                            DOWNLOAD_ACTIVE = True
                            MAX_BLOCK_LEN = 500
                            uds_res = bytes([
                                0x78, mode, 0x02,
                                (MAX_BLOCK_LEN >> 8) & 0xFF,
                                MAX_BLOCK_LEN & 0xFF,
                                0x00
                            ])
                            print(f"[{datetime.now().strftime('%H:%M:%S')}][ECU] File transfer accepted, size={EXPECTED_SIZE}")

                        res_msg = struct.pack("!HH", ta, sa) + uds_res
                        conn.sendall(self.build_doip_pkt(0x8001, res_msg))
                    # Tester Present (0x3E)
                    elif uds_payload[0] == 0x3E:
                        # Positive response (optional but safe)
                        # uds_res = b"\x7E\x00"
                        # res_msg = struct.pack("!HH", ta, sa) + uds_res
                        # conn.sendall(self.build_doip_pkt(0x8001, res_msg))
                        print(f"[{datetime.now().strftime('%H:%M:%S')}][ECU] Tester Present received")
                    # =======================
                    # ECU Reset (0x11)
                    # =======================
                    elif uds_payload[0] == 0x11:
                        reset_type = uds_payload[1]

                        # Optional: protect reset with security
                        if not SECURITY_UNLOCKED:
                            uds_res = b"\x7F\x11\x33"  # SecurityAccessDenied
                            print(f"[{datetime.now().strftime('%H:%M:%S')}][ECU] ECU Reset denied (Security locked)")

                        elif reset_type in (0x01, 0x02, 0x03, 0x04):
                            # Positive response
                            uds_res = bytes([0x51, reset_type])
                            print(f"[{datetime.now().strftime('%H:%M:%S')}][ECU] ECU Reset accepted (type={hex(reset_type)})")

                            # OPTIONAL: simulate reset behavior
                            def delayed_reset():
                                global SECURITY_UNLOCKED, DOWNLOAD_ACTIVE, ERASE_IN_PROGRESS
                                time.sleep(0.5)
                                SECURITY_UNLOCKED = False
                                DOWNLOAD_ACTIVE = False
                                ERASE_IN_PROGRESS = False
                                print(f"[{datetime.now().strftime('%H:%M:%S')}][ECU] ECU Reset completed (internal state cleared)")

                            threading.Thread(target=delayed_reset, daemon=True).start()

                        else:
                            uds_res = b"\x7F\x11\x12"  # SubFunctionNotSupported
                            print(f"[{datetime.now().strftime('%H:%M:%S')}][ECU] ECU Reset sub-function not supported")

                        res_msg = struct.pack("!HH", ta, sa) + uds_res
                        conn.sendall(self.build_doip_pkt(0x8001, res_msg))                     
        except Exception as e:
            print(f"[ECU] Error: {e}")
        finally:
            conn.close()

    # ================= UDP DISCOVERY =================
    def udp_discovery_server(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
        except:
            pass

        sock.bind(("0.0.0.0", 13401))

        print("[ECU] UDP Discovery Started")

        while True:
            data, addr = sock.recvfrom(4096)
            print(f"[{datetime.now().strftime('%H:%M:%S')}][UDP] Received Discovery Request from {addr}", flush=True)
            vin = b"TESTVIN123456789X"
            payload = struct.pack("!17sH6s6sB",
                                  vin, 0x0001,
                                  b'\x00'*6, b'\x00'*6, 0)

            sock.sendto(self.build_doip_pkt(0x0004, payload), addr)

            print(f"[{datetime.now().strftime('%H:%M:%S')}][UDP] Sent Announcement (Type 0x0004) to {addr}", flush=True)

    def start(self):
        threading.Thread(target=self.udp_discovery_server, daemon=True).start()

        self.server.bind((self.host, self.port))
        self.server.listen(1)
        print(f"[{datetime.now().strftime('%H:%M:%S')}][*] Mock ECU listening on {self.host}:{self.port}", flush=True)
        while True:
            conn, addr = self.server.accept()
            print(f"[{datetime.now().strftime('%H:%M:%S')}][ECU] Connection from {addr}", flush=True)
            threading.Thread(target=self.handle_client, args=(conn,), daemon=True).start()


if __name__ == "__main__":
    MockDoIPECU(host='0.0.0.0').start()