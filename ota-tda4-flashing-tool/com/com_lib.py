import os
import zipfile
import tempfile
import bincopy
import re
import uuid
import psutil
import socket
import platform
import json
import subprocess
import serial.tools.list_ports
from datetime import datetime, timezone, timedelta
import logging


os_type = platform.system()
logger = logging.getLogger(__name__)

# -----------------------------------------------------------
# Utility: Calculate file hash (used to detect changes)
# -----------------------------------------------------------
# def _calculate_hash(filepath):
#     hash_sha256 = hashlib.sha256()
#     with open(filepath, "rb") as f:
#         for chunk in iter(lambda: f.read(4096), b""):
#             hash_sha256.update(chunk)
#     return hash_sha256.hexdigest()


# # -----------------------------------------------------------
# # Extract vflashpack only if needed
# # Returns: (True, [list_of_extracted_files]) OR (False, [])
# # -----------------------------------------------------------
# def extract_filesfrom_fpack(fpack_path, folder_path):
#     try:
#         if not os.path.isfile(fpack_path):
#             return False, []
#
#         if not zipfile.is_zipfile(fpack_path):
#             return False, []
#
#         os.makedirs(folder_path, exist_ok=True)
#
#         # Create a hash file to detect changes
#         hash_file = os.path.join(folder_path, ".fpack_hash")
#         new_hash = _calculate_hash(fpack_path)
#
#         # Check if already extracted and unchanged
#         if os.path.exists(hash_file):
#             with open(hash_file, "r") as hf:
#                 old_hash = hf.read().strip()
#
#             if old_hash == new_hash:
#                 logger.debug("No change, return existing extracted files")
#                 extracted_files = []
#                 for root, _, files in os.walk(folder_path):
#                     for file in files:
#                         if not file.startswith("."):
#                             extracted_files.append(os.path.join(root, file))
#                 return True, extracted_files
#
#         logger.debug("Extract since new or changed")
#         with zipfile.ZipFile(fpack_path, 'r') as z:
#             z.extractall(folder_path)
#
#         # Save new hash
#         with open(hash_file, "w") as hf:
#             hf.write(new_hash)
#
#         # Collect extracted files
#         extracted_files = []
#         for root, _, files in os.walk(folder_path):
#             for file in files:
#                 if not file.startswith("."):
#                     extracted_files.append(os.path.join(root, file))
#
#         return True, extracted_files
#
#     except Exception:
#         return False, []


# -----------------------------------------------------------
# Main Function
# -----------------------------------------------------------
# def parse_project_details(**kwargs):
#     try:
#         vflashpack_path = kwargs.get('config_path')
#         extract_folder = kwargs.get('outpur_folder')
#         if not vflashpack_path:
#             return False, "Missing vflashpack Path"
#
#         # Step 1: Extract
#         status, files = extract_filesfrom_fpack(vflashpack_path, extract_folder)
#
#         if not status or not files:
#             return False, "Extraction Failed"
#
#         # Step 2: Locate .vflash file
#         vflash_file = next((f for f in files if f.lower().endswith(".vflash")), None)
#
#         if not vflash_file:
#             return False, "No .vflash file found"
#
#         # Step 3: Parse .vflash XML
#         tree = ET.parse(vflash_file)
#         root = tree.getroot()
#
#         ecu = "Unknown ECU"
#         cs_version = "N/A"
#         product_identifier = "N/A"
#         flash_files = []
#
#         # ECU Name extraction
#         for node in root.iter():
#             if any(x in node.tag for x in ['EcuName', 'Name']):
#                 if node.text and len(node.text.strip()) > 1:
#                     ecu = node.text.strip()
#                     break
#
#         # Extract Product Identifier / CS Version if present
#         # for attr in root.iter():
#         #     tag = attr.tag.lower()
#         #     if "cs_version" in tag and attr.text:
#         #         cs_version = attr.text.strip()
#         #     if "product_identifier" in tag and attr.text:
#         #         product_identifier = attr.text.strip()
#
#         valid_exts = (".hex", ".bin", ".img", ".sig", ".s19", ".crc")
#         seen_paths = set()
#
#         # Extract flash files from extracted directory
#         for file_path in files:
#             ext = os.path.splitext(file_path)[1].lower()
#             if ext in valid_exts and file_path not in seen_paths:
#                 flash_files.append({
#                     "file": os.path.basename(file_path),
#                     "type": ext.replace(".", "").upper(),
#                     "path": file_path
#                 })
#                 seen_paths.add(file_path)
#
#         # Step 4: Parse S19 for software version
#         s19_file = next((f for f in files if f.lower().endswith(".s19")), None)
#
#         if s19_file:
#             versions = parse_s19(s19_file)
#             if versions:
#                 cs_version = ', '.join(versions)
#
#         return True, {
#             "ecu": ecu,
#             "cs_version": cs_version,
#             "product_identifier": product_identifier,
#             "flash_files": flash_files
#         }
#
#     except Exception as e:
#         return False, f"Project Parsing Failed: {str(e)}"
#
# -----------------------------------------------------------
# Extract vflashpack into TEMP folder
# Returns: (True, [files], temp_dir) OR (False, [], None)
# -----------------------------------------------------------
def get_network_interfaces():

    interfaces = {}

    stats = psutil.net_if_stats()
    addrs = psutil.net_if_addrs()

    for name, stat in stats.items():

        if stat.isup and "loopback" not in name.lower():

            ip = None
            mac = None

            if name in addrs:

                for addr in addrs[name]:

                    if addr.family == socket.AF_INET:
                        ip = addr.address

                    if addr.family == psutil.AF_LINK:
                        mac = addr.address

            interfaces[name] = {"ip": ip, "mac": mac}

    return interfaces

def get_usb_devices(wmi_obj=None):
    devices = {}
    if os_type == "Windows":
        import wmi
        # If no WMI object is passed, create one (fallback)
        c = wmi_obj if wmi_obj else wmi.WMI()

        # c.Win32_PnPEntity():
        for usb in c.query(
            "SELECT DeviceID, Name FROM Win32_PnPEntity WHERE PNPClass = 'USB'"
        ):
            # if usb.PNPClass == "USB":
            if usb.Name:
                devices[usb.DeviceID] = usb.Name
    elif os_type == "Linux":
        try:
            result = subprocess.check_output("lsusb", text=True)#, shell=True).decode()
            for line in result.splitlines():
                if line.strip():
                    devices[line] = line.strip()
        except Exception:
            pass

    return devices

def identify_usb_type(device_name):

    name = device_name.lower()

    if "storage" in name or "mass" in name:
        return "USB Storage Device"

    elif "serial" in name:
        return "USB Serial Device"

    elif "composite" in name:
        return "Composite USB Device (phone/webcam)"

    elif "mouse" in name or "keyboard" in name:
        return "Human Interface Device"

    else:
        return "Generic USB Device"

def get_com_ports():

    return {port.device: port.description for port in serial.tools.list_ports.comports()}

def get_storage_devices():

    drives = {}

    partitions = psutil.disk_partitions()

    for p in partitions:
        drives[p.device] = p.mountpoint

    return drives

def run_verification(device_type):

    print("\nVerification Command Suggestions:")

    if device_type == "NETWORK":
        if os_type == "Windows":
            print("Example: ping 8.8.8.8")
        else:
            print("Example: ping -c 4 8.8.8.8")

    elif device_type == "USB":
        if os_type == "Windows":
            print("Example: powershell Get-PnpDevice -PresentOnly -Class USB")
        else:
            print("Example: lsusb")

    elif device_type == "COM":
        if os_type == "Windows":
            print("Example: mode")
        else:
            print("Example: ls /dev/tty*")

    elif device_type == "STORAGE":
        if os_type == "Windows":
            print("Example: fsutil fsinfo drives")
        else:
            print("Example: lsblk")

    cmd = input("Enter command to verify device: ")

    try:
        subprocess.run(cmd, shell=True)
    except:
        print("Command execution failed")

def detect_all_devices(wmi_obj=None):
    devices = []
    # Network
    for name in get_network_interfaces():
        devices.append({"type": "Ethernet", "name": name, "status": "Available"})
    # USB
    for dev in get_usb_devices(wmi_obj).values():
        devices.append({"type": "USB", "name": dev, "status": "Available"})

    # COM
    for port, desc in get_com_ports().items():
        devices.append({"type": "COM", "name": f"{port} - {desc}", "status": "Available"})

    return devices

def generate_unique_id():
    return str(uuid.uuid4())

def extract_filesfrom_fpack(fpack_path, folder_path):
    try:
        if not os.path.isfile(fpack_path):
            return False, [], None

        if not zipfile.is_zipfile(fpack_path):
            return False, [], None

        os.makedirs(folder_path, exist_ok=True)

        # Create unique temp directory under folder_path
        temp_dir = tempfile.mkdtemp(prefix="vflashpack_", dir=folder_path)

        # Extract into temp folder
        with zipfile.ZipFile(fpack_path, 'r') as z:
            z.extractall(temp_dir)

        # Collect extracted files
        extracted_files = []
        for root, _, files in os.walk(temp_dir):
            for file in files:
                extracted_files.append(os.path.join(root, file))

        return True, extracted_files, temp_dir

    except Exception:
        return False, [], None

# -----------------------------------------------------------
# S19 Parser (unchanged logic, safe handling)
# -----------------------------------------------------------
def parse_s19(s19file):
    sw_versions = []
    try:
        f = bincopy.BinFile()
        f.add_srec_file(s19file)

        binary_data = f.as_binary()

        marker = b'Dem_EventEntry_Implementation.h'
        marker_pos = binary_data.find(marker)

        version_pattern = re.compile(
            rb'[Cc]\d+(?:\.\d+)?-RC?\d+-AB\d+(?!\d)'
        )

        if marker_pos == -1:
            search_area = binary_data
        else:
            search_area = binary_data[marker_pos:]

        matches = version_pattern.findall(search_area)
        unique_versions = list(dict.fromkeys(matches))
        sw_versions = [v.decode(errors="ignore") for v in unique_versions]

    except Exception:
        return []
    return sw_versions


def get_interfaces():
    system = platform.system()

    if system == "Windows":
        cmd = [
            "powershell",
            "-Command",
            "Get-NetAdapter | ConvertTo-Json"
        ]

        result = subprocess.run(cmd, capture_output=True, text=True)

        if result.returncode != 0:
            return {"interfaces": [], "stderr": result.stderr.strip()}

        data = json.loads(result.stdout)

        # Convert to list if only one adapter exists
        if isinstance(data, dict):
            data = [data]

        interfaces = []
        for adapter in data:
            interfaces.append({
                "name": adapter.get("Name"),
                "status": adapter.get("Status"),
                "mac": adapter.get("MacAddress"),
                "type": adapter.get("InterfaceDescription")
            })

        return {"interfaces": interfaces, "stderr": result.stderr.strip()}

    elif system == "Linux":
        cmd = ["ip", "-br", "link"]

        result = subprocess.run(cmd, capture_output=True, text=True)

        if result.returncode != 0:
            return {"interfaces": [], "stderr": result.stderr.strip()}

        interfaces = []

        for line in result.stdout.splitlines():
            parts = line.split()
            name = parts[0]
            status = parts[1]

            interfaces.append({
                "name": name,
                "status": status,
                "mac": None,
                "type": None
            })

        return {"interfaces": interfaces, "stderr": result.stderr.strip()}

    else:
        raise NotImplementedError(f"{system} not supported")

def get_static_ip_cmd(interface, ipaddr):
    # Handle for windowsand linux
    pass


# def subnet_to_prefix(subnet):
#     return sum(bin(int(x)).count("1") for x in subnet.split("."))

def subnet_to_prefix(subnet):
    # Convert subnet mask (e.g., 255.255.255.0) to CIDR prefix (e.g., 24)
    return sum([bin(int(x)).count('1') for x in subnet.split('.')])

config = {
    "TIME_MODE": "SYSTEM",
    "TIME_OFFSET": 0.0
}

def set_time_mode(mode, offset):
    config["TIME_MODE"] = mode
    config["TIME_OFFSET"] = offset

#MODIFIED EPOCH TIME START
def get_current_timestamp():
    # If SYSTEM → use system time
    if config["TIME_MODE"] == "SYSTEM":
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S,%f")[:-3]

    # If EPOCH → use selected timezone offset but still readable
    tz = timezone(timedelta(hours=config["TIME_OFFSET"]))
    now = datetime.now(tz)

    return now.strftime("%Y-%m-%d %H:%M:%S,%f")[:-3]

def update_time_config(mode, tzone):
    if mode == "SYSTEM":
        offset = 0.0
    else:
        # tzone is now the string "UTC+5:30 (India/Sri Lanka)"
        tz = str(tzone).split(" ")[0]  # Get "UTC+5:30"
        tz = tz.replace("UTC", "")     # Get "+5:30" or "+5"

        try:
            if ":" in tz:
                h, m = tz.split(":")
                # h will be "+5", m will be "30"
                offset = float(h) + (float(m) / 60 if float(h) >= 0 else -float(m) / 60)
            else:
                # Handles cases like "+5" or "-8"
                offset = float(tz)
        except ValueError as e:
            logger.error(f"Could not parse timezone offset from {tz}: {e}")
            offset = 0.0

    set_time_mode(mode, offset)
    logger.info(f"{mode} time selected, Offset: {offset}h (from {tzone if mode != 'SYSTEM' else 'SYSTEM'})")
# if __name__ == "__main__":
#
#     # result = get_interfaces()
#     #
#     # for iface in result["interfaces"]:
#     #     print(iface["name"], iface["status"])
#
#     interface = "ethernet 3"
#
#     # result = is_interface_up(interface)
#
#     # print("Status:", result["status"])
    # print("stderr:", result["stderr"])