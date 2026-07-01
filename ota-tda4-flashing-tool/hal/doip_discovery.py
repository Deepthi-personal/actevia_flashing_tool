import socket
from doipclient.messages import VehicleIdentificationRequest, VehicleIdentificationResponse
from utils.logger import get_logger

logger = get_logger(__name__)
DOIP_PORT = 13401
BUFFER_SIZE = 4096
TIMEOUT = 3

def build_doip_packet(payload_type, payload):
    return (
        b'\x02' +
        b'\xfd' +
        payload_type.to_bytes(2, "big") +
        len(payload).to_bytes(4, "big") +
        payload
    )

def discover_ecus():
    devices = []
    seen = set()

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    sock.settimeout(TIMEOUT)

    request = VehicleIdentificationRequest()
    payload = request.pack()
    packet = build_doip_packet(0x0001, payload)
    # LOG REQUEST
    payload_str = payload.hex().upper() if payload else "EMPTY"

    logger.info(
        "Sending DoIP Message: Type: 0x0001 (Vehicle Identification Request), Payload: %s",
        payload_str
    )

    try:
        sock.sendto(packet, ("255.255.255.255", DOIP_PORT))

        while True:
            try:
                data, addr = sock.recvfrom(BUFFER_SIZE)

                payload_type = int.from_bytes(data[2:4], "big")

                if payload_type == 0x0004:
                    payload_length = int.from_bytes(data[4:8], "big")
                    payload = data[8:8 + payload_length]

                    response = VehicleIdentificationResponse.unpack(payload, payload_length)

                    ecu_id = (addr[0], response.logical_address)

                    if ecu_id in seen:
                        continue

                    seen.add(ecu_id)

                    # LOG ONLY UNIQUE
                    logger.info("Received DoIP Message: Type: 0x0004 (Vehicle Identification Response), Payload: %s",
                                payload.hex().upper())
                    logger.info("VIN: %s", response.vin)
                    logger.info("Logical Address: %s", hex(response.logical_address))
                    logger.info("ECU IP: %s", addr[0])

                    print("ECU FOUND AT:", addr[0])  # DEBUG

                    devices.append({
                        "ip": addr[0],   # REAL IP
                        "vin": response.vin,
                        "logical_address": hex(response.logical_address),
                        "status": "Available"
                    })

            except socket.timeout:
                break

    finally:
        sock.close()

    return devices