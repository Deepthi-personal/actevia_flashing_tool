import ctypes
import os
import platform
import shutil
from datetime import datetime
import xml.etree.ElementTree as ET
from utils.constants import VFlashStatus, VFlashResult, VFlashReportOptions
from com.com_lib import extract_filesfrom_fpack, parse_s19
from ctypes import (
    c_int, c_uint, c_char_p, c_void_p,
    POINTER, CFUNCTYPE, byref, create_string_buffer, c_char
)
if os.name == 'nt':
    # Windows: WINFUNCTYPE exists
    from ctypes import WINFUNCTYPE
else:
    # Linux/Mac: WINFUNCTYPE does not exist,
    # we use CFUNCTYPE (cdecl) instead.
    from ctypes import CFUNCTYPE as WINFUNCTYPE
from utils.logger import get_logger

logger = get_logger(__name__)


class VectorvFlashAbstraction:
    VFLASH_AUTOMATION_OK = 0
    MAX_ERROR_LEN = 1024

    CallbackProgress = WINFUNCTYPE(None, c_int, c_int)
    CallbackStatus = WINFUNCTYPE(None, c_uint)

    def __init__(self):
        self.vflash = None
        self.project_handle = c_int()
        self._p_cb = None
        self._s_cb = None
        self.last_status = VFlashStatus.FS_Initialstate
        self.last_result = VFlashResult.FR_Initialstate
        self.last_error = ""
        self._session_active = False
        self.load_flag = False
        self.init_flag = False
        self.report_flag = False

    def link_hardware(self, **kwargs):
        dll_path = None
        arch = '64' if platform.architecture()[0] == '64bit' else ''
        for path in os.environ.get('PATH', '').split(';'):
            candidate = os.path.join(path, f'vFlashAutomation{arch}.dll')
            if os.path.isfile(candidate):
                dll_path = candidate
                break
        logger.debug(f"DLL filepath: {dll_path}")
        if dll_path is None:
            err_str = self.get_error_code(VFlashResult.FR_ProjectPathInvalid, check_status=False, step='link_hardware')
            return False, f"Missing DLL Path {err_str}"
        try:
            self.vflash = ctypes.cdll.LoadLibrary(dll_path)
            self.vflash.vFlashInitialize.argtypes = []
            self.vflash.vFlashInitialize.restype = c_int
            self.vflash.vFlashDeinitialize.restype = c_int
            self.vflash.vFlashDeinitialize.argtypes = []  # It takes no arguments
            self.vflash.vFlashLoadProject.argtypes = [c_char_p, POINTER(c_int)]
            self.vflash.vFlashLoadProject.restype = c_int
            self.vflash.vFlashStart.argtypes = [c_int, self.CallbackProgress, self.CallbackStatus]
            self.vflash.vFlashStart.restype = c_int
            self.vflash.vFlashStop.restype = c_int
            self.vflash.vFlashStop.argtypes = []
            self.vflash.vFlashGetLastError.argtypes = [POINTER(c_char_p), c_uint]
            self.vflash.vFlashGetLastError.restype = None
            self.vflash.vFlashActivateReporting.argtypes = [c_int, c_char_p, c_int]
            self.vflash.vFlashActivateReporting.restype = c_int
            self.vflash.vFlashUnloadProject.argtypes = [c_int]
            self.vflash.vFlashUnloadProject.restype = c_int
            self.vflash.vFlashDeactivateReporting.argtypes = [c_int]
            self.vflash.vFlashDeactivateReporting.restype = c_int
            return True, "DLL Loaded successfully"
        except Exception as e:
            err_str = self.get_error_code(VFlashResult.FR_InitializationError, check_status=False, step='link_hardware')
            return False, f"DLL load failed: {str(e)} {err_str}"

    def parse_project_details(self, **kwargs):
        vflashpack_path = kwargs.get('config_path')
        extract_folder = kwargs.get('output_folder')
        temp_dir = None
        if not vflashpack_path or not vflashpack_path.endswith('.vflashpack'):
            # err_str = self.get_error_code(VFlashResult.FR_ProjectPathInvalid, check_status=False, step='parse_project_details')
            return False, f"Missing Config Path {vflashpack_path}"
        try:
            # Step 1: Extract
            status, files, temp_dir = extract_filesfrom_fpack(vflashpack_path, extract_folder)

            if not status or not files:
                return False, f"Extraction Failed for {vflashpack_path}"

            # Step 2: Locate .vflash file
            vflash_file = next((f for f in files if f.lower().endswith(".vflash")), None)

            if not vflash_file:
                return False, "No .vflash file found"

            # Step 3: Parse .vflash XML
            tree = ET.parse(vflash_file)
            root = tree.getroot()

            ecu = "Unknown ECU"
            cs_version = "N/A"
            product_identifier = "N/A"
            flash_files = []

            # ECU Name extraction
            for node in root.iter():
                if any(x in node.tag for x in ['EcuName', 'Name']):
                    if node.text and len(node.text.strip()) > 1:
                        ecu = node.text.strip()
                        break
            # bins = [os.path.basename(df.find('Path').text) for df in root.iter('DataFile') if
            #         df.find('Path') is not None]
            # attr_values = {
            #     "CS_Version": "N/A",
            #     "Product_Identifier": "N/A"
            # }
            # #SW and HW Version exttraction
            # for datablock in root.findall(".//Configuration/FlashData/NativeFlashData/Datablock"):
            #     attrs = datablock.find("DatablockAttributes")
            #     if attrs is None:
            #         continue
            #     for attr in attrs.findall("DatablockAttribute"):
            #         qualifier = attr.findtext("Qualifier")
            #         if qualifier in attr_values:
            #             attr_values[qualifier] = attr.findtext("Value")
            #
            # cs_version = attr_values["CS_Version"]
            # product_identifier = attr_values["Product_Identifier"]
            # valid_exts = (".hex", ".bin", ".img", ".sig")
            # flash_files = []
            # seen_paths = set()
            # #Binaries extraction
            # for path_node in root.findall(".//*[@AbsolutePath]"):
            #     abs_path = path_node.attrib.get("AbsolutePath", "")
            #     if not abs_path:
            #         continue
            #     ext = os.path.splitext(abs_path)[1].lower()
            #     if ext not in valid_exts or abs_path in seen_paths:
            #         continue
            #     flash_files.append({
            #         "file": os.path.basename(abs_path),
            #         "type": ext.replace(".", "").upper(),
            #         "path": abs_path
            #     })
            #     seen_paths.add(abs_path)
            valid_exts = (".hex", ".bin", ".img", ".sig", ".s19", ".crc")
            seen_paths = set()

            # Extract flash files from extracted directory
            for file_path in files:
                ext = os.path.splitext(file_path)[1].lower()
                if ext in valid_exts and file_path not in seen_paths:
                    flash_files.append({
                        "file": os.path.basename(file_path),
                        "type": ext.replace(".", "").upper(),
                        "path": file_path
                    })
                    seen_paths.add(file_path)

            # Step 4: Parse S19 for software version
            s19_file = next((f for f in files if f.lower().endswith(".s19")), None)

            if s19_file:
                versions = parse_s19(s19_file)
                if versions:
                    cs_version = '\n'.join(versions)
            # logger.debug(f"software versions: {cs_version}")

            # return True, {"ecu": ecu, "cs_version": cs_version, "product_identifier":product_identifier, "flash_files": flash_files}
            return True, {
                "ecu": ecu,
                "cs_version": cs_version,
                "product_identifier": product_identifier,
                "flash_files": flash_files
            }

        except Exception as e:
            # err_str = self.get_error_code(VFlashResult.FR_InconsistentProject, check_status=False, step='parse_project_details')
            return False, f"Project Parsing Failed: {str(e)}"
        finally:
            # delete temp folder
            if temp_dir and os.path.exists(temp_dir):
                shutil.rmtree(temp_dir, ignore_errors=True)

    def initialize(self):
        if not self.vflash:
            self.get_error_code(VFlashStatus.FS_InitializingFlashLibraryFailed, check_status=False,
                                step='initialize_precheck')
            return False
        logger.debug("Initializing...")
        ret = self.vflash.vFlashInitialize()
        if ret != self.VFLASH_AUTOMATION_OK:
            self.get_error_code(ret, check_status=False, step='vFlashInitialize')
            return False

        self.last_result = VFlashResult.FR_Success
        self.init_flag = True
        logger.debug("Initialization Successful!")
        return True

    def load_project(self, path):
        logger.debug("Loading Project...")
        ret = self.vflash.vFlashLoadProject(path.encode('utf-8'), byref(self.project_handle))
        logger.debug(f"load_project return value: {ret}")
        if ret != self.VFLASH_AUTOMATION_OK:
            self.get_error_code(ret, check_status=False, step='load_project')
            return False
        self.last_result = VFlashResult.FR_Success
        logger.debug("Project loading Successful!")
        self.load_flag = True
        return True

    def activate_reporting(self, fpath: str):
        if not self.load_flag:
            logger.error("Cannot activate reporting: Project not loaded")
            return False
        logger.debug("Activating reporting....")
        # create only if it doesn't exist
        os.makedirs(fpath, exist_ok=True)
        logger.debug(f"log folder path: {fpath}")
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filepath = os.path.join(fpath, f"flash_log_{timestamp}.txt")
        logger.debug(f"log file path: {fpath}")
        ret = self.vflash.vFlashActivateReporting(self.project_handle, filepath.encode("utf-8"),
                                                  VFlashReportOptions.RO_Default)
        logger.debug("vFlashActivateReporting invoked")
        if ret != self.VFLASH_AUTOMATION_OK:
            self.get_error_code(ret, check_status=False, step='activate_reporting')
            return False
        self.last_result = VFlashResult.FR_Success
        self.report_flag = True
        logger.debug("Report activation successful!")
        return True

    def start_flash(self, progress_cb, status_cb):
        self._p_cb = self.CallbackProgress(progress_cb)
        self._s_cb = self.CallbackStatus(status_cb)
        logger.debug("Attempting to start vFlash sequence...")
        ret = self.vflash.vFlashStart(self.project_handle, self._p_cb, self._s_cb)
        logger.debug(f"start flash return value: {ret}")
        if ret != self.VFLASH_AUTOMATION_OK:
            self.get_error_code(ret, check_status=False, step='start_flash')
            self._session_active = False
            return False
        logger.debug(f"flash in progress")
        self.last_result = VFlashStatus.FS_Running
        self._session_active = True
        logger.info("Flash sequence started successfully. Communication active.")
        return True

    def unload_project(self):
        if self.load_flag and self.project_handle.value is not None:
            logger.debug(f"Attempting to unload the projecthandle: {self.project_handle.value}")
            ret = self.vflash.vFlashUnloadProject(self.project_handle)
            if ret != self.VFLASH_AUTOMATION_OK:
                self.get_error_code(ret, check_status=False, step='unload_project')
                self._session_active = False
                return False
            self.last_result = VFlashResult.FR_Success
            self.project_handle = c_int()
            self.load_flag = False
            return True
        else:
            logger.debug("Project not loaded...Skipping unload project...")
            return

    def deactivate_reporting(self):
        if self.report_flag:
            logger.debug("Deactivating reporting....")
            ret = self.vflash.vFlashDeactivateReporting(self.project_handle)
            if ret != self.VFLASH_AUTOMATION_OK:
                self.get_error_code(ret, check_status=False, step='deactivate_reporting')
                return False
            self.last_result = VFlashResult.FR_Success
            self.report_flag = False
            logger.debug("Report deactivation Successful!")
            return True
        else:
            logger.debug("Reporting not activated.. Skipping Deactivating")
            return True

    def deinitialize(self):
        if not self.vflash:
            return  # DLL isn't even loaded
            # If the session is already False, we don't need to call the DLL again
        if not self._session_active and not self.init_flag:
            logger.debug("Already deinitialized. Skipping.")
            return

        logger.debug("Deinitializing vFlash project handles...")
        if self.init_flag is True:
            ret = self.vflash.vFlashDeinitialize()
            self._session_active = False
            logger.debug(f"Deinitializing return value: {ret}")
            if ret != self.VFLASH_AUTOMATION_OK:
                self.get_error_code(ret, check_status=False, step='deinitialize')
            self._p_cb = None  # Clear callback references
            self._s_cb = None
            self.init_flag = False
            # self.vflash = None
            # self.project_handle = None
            logger.debug("vFlash project handles cleared.")
        else:
            logger.debug("Not Initialized. Skipping Deinitialize")
            return

    def stop_flash(self):
        logger.debug("entering to stop flash")
        if self.vflash and self._session_active:
            ret = self.vflash.vFlashStop()
            logger.debug(f"stop flash return value: {ret}")
            if ret == self.VFLASH_AUTOMATION_OK:
                self._session_active = False
                logger.info("vFlashStop command accepted by DLL.")
                return True
            else:
                self.get_error_code(ret, check_status=False, step='stop_flash')
                return False
        else:
            logger.debug("Stop requested but no vFlash session was active.")
            return False

    def shutdown(self, stopflash=False, delinkdll=False):
        """Full cleanup: Stops flash, deinitializes, and clears memory."""
        logger.debug("Shutting down...")
        # 1. Stop any active flash
        if stopflash:
            logger.debug("Initiate Stop Flash")
            self.stop_flash()
        # 2. Unload project
        if self.load_flag:
            logger.debug("Initiate Unload Project")
            self.unload_project()
        # 3. Deactivate Reporting
        if self.report_flag:
            logger.debug("Initiate Report Deactivation")
            self.deactivate_reporting()
        # 4. Release the engine
        if self.init_flag is True and delinkdll is True:
            logger.debug("Initiate Deinitialization")
            self.deinitialize()
        # 3. Clear handles and callbacks to allow Garbage Collection
        self._p_cb = None
        self._s_cb = None
        logger.debug("System shutdown complete")

    def get_error(self):
        if not self.vflash:
            return "Hardware not linked"
        try:
            error_message_len = ctypes.c_uint(self.MAX_ERROR_LEN)
            error_message = ctypes.create_string_buffer(self.MAX_ERROR_LEN)
            # The C function expects a pointer to a pointer, i.e. "char **errorText"
            pointer_to_message_array = ctypes.cast(error_message, ctypes.c_char_p)
            result = self.vflash.vFlashGetLastError(ctypes.byref(pointer_to_message_array), error_message_len)
            return error_message.value.decode('utf-8')
        except Exception as e:
            return e

    def get_error_code(self, value, check_status=True, step=""):
        """
        Translates integer codes into Enum members and updates state.
        """
        enum_class = VFlashStatus if check_status else VFlashResult
        unknown_val = VFlashStatus.FS_UnknownError if check_status else VFlashResult.FR_UnknownError
        logger.debug(
        "get_error_code called | value=%s | check_status=%s | step='%s'",
        value, check_status, step
        )
        try:
            status_member = enum_class(value)
        except ValueError:
            status_member = unknown_val

        if check_status:
            self.last_status = status_member
        else:
            self.last_result = status_member

        error_msg = f"'{self.get_error()}' ({status_member.name} Code: {value})"
        self.last_error = error_msg
        logger.warning(f"Step:'{step}'|Error: {error_msg}")
        return error_msg
