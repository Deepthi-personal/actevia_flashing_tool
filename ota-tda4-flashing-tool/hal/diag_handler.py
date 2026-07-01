import time
import threading
from udsoncan.client import Client
from com.comm_bus import bus
from .tester_present import TesterPresentScheduler
from .flash_handler import FlashHandler
from .doip_discovery import discover_ecus
from udsoncan import NegativeResponseException, TimeoutException
from utils.logger import get_logger
logger = get_logger(__name__)

SESSION_DEFAULT     = 0x01
SESSION_PROGRAMMING = 0x02
SESSION_EXTENDED    = 0x03

class GenericDiagHandler:
    """
    Generic Diagnostic Handler
    Handles:
    - Connection & routing
    - Tester Present
    - Session control
    - Security access
    - Erase memory
    - Validation
    - ECU reset
    - Pre / Post programming sequences
    """
    def __init__(self, config):
        self.conn = None
        self.config = config
        self.client = None
        self.tester_present = None
        self._tp_thread = None
        self._tp_stop_event = threading.Event()
        self.lock = threading.RLock()

    def discover_ecu(self, callback):
        """Requirement: Auto Discovery (UDP/DoIP) with Simulation Fallback"""
        try:
            self.discovered_devices = {} # Key: VIN, Value: {ip, logical_addr}
            bus.publish("STATUS_LOG", "Broadcasting UDP Discovery...")
            # discovered_devices = DoIPClient.request_vehicle_identification()
            # time.sleep(1.5)

            # Mocking entities - in real use, replace with DoIPClient.get_entity()
            discovered_devices = [
                {"ip": "192.168.1.10", "la": "0x1001", "name": "Primary_Engine_Ctrl"},
                {"ip": "192.168.1.25", "la": "0x1002", "name": "Secondary_Body_Ctrl"}
            ]

            discovered_devices = discover_ecus()
            print(f"discover_ecus from doip discovery: {discovered_devices}")
            if not discovered_devices:
                bus.publish("HW_NOT_FOUND", "No ECU responded.")
            else:
                # self.discovered_ecus = {}  # Clear previous results
                #
                # for ecu in discovered_devices:
                #     # 1. Extract data from the response object
                #     vin = ecu.vin.decode('utf-8').strip('\x00')  # Clean null bytes
                #     ip_addr = ecu.address
                #     logical_addr = ecu.logical_address
                #
                #     # 2. Store for later use
                #     self.discovered_ecus[vin] = {
                #         "ip": ip_addr,
                #         "logical_address": logical_addr
                #     }
                #
                #     # 3. Publish just the VIN (or a summary) to the HMI
                #     bus.publish("HW_FOUND", {"vin": vin, "ip": ip_addr})
                #
                bus.publish("STATUS_LOG", f"{len(discovered_devices)} devices found")
                for ecu in discovered_devices:
                    bus.publish("HW_FOUND", ecu)
            # callback(self.discovered_devices)
            callback(discovered_devices)
        except Exception as e:
            bus.publish("UDS_ERROR", f"Discovery Fault: {str(e)}")

    def connect_hardware(self):
        try:
            bus.publish("STATUS_LOG", "[DOIP CONNECTION] Connecting to ECU (DoIP + Routing)")
            self.client = Client(self.conn, config=self.config)
            self.client.open()

            # Start Tester Present thread
            self.start_tester_present_thread()
            self.flash_handle = self.get_flash_handler()
        except Exception as e:
            print(f"******FAIL step:connect_hardware: {e}")
            if self.conn:
                self.conn.close()
            raise e

    # -------------------------------------------------
    # Tester Present Thread
    # -------------------------------------------------
    def start_tester_present_thread(self, interval=5):
        print("Starting Tester Present background thread")

        self.tester_present = TesterPresentScheduler(
            self.client,
            interval=interval
        )

        self._tp_stop_event.clear()
        self._tp_thread = threading.Thread(
            target=self.tester_present_loop,
            daemon=True
        )
        self._tp_thread.start()

    def tester_present_loop(self):
        while not self._tp_stop_event.is_set():
            if self._tp_stop_event.wait(timeout=0.5):
                break

            if self.tester_present:
                # Try to grab the lock. If the UI is flashing,
                # this will return False instead of making this thread wait.
                if self.lock.acquire(blocking=False):
                    try:
                        self.tester_present.check()
                    finally:
                        self.lock.release()
                else:
                    logger.debug("STATUS_LOG Skipping Tester Present: Flash thread has the lock")

    # -------------------------------------------------
    # 1. Session Switch
    # -------------------------------------------------
    def session_switch(self, session):
        bus.publish("STATUS_LOG", f"Switching diagnostic session to {hex(session)}")
        res = self.execute_command(self.client.change_session, session)
        bus.publish("STATUS_LOG", str(res))
        return res

    # -------------------------------------------------
    # 2. Erase Memory [start_routine]
    # -------------------------------------------------
    def start_routine(self, routine_id=0xF000, wait_time=5):
        bus.publish("STATUS_LOG", f"Starting Erase Memory Routine {hex(routine_id)}")
        return self.execute_command(self.client.start_routine, routine_id)

    # Erase Memory - WAIT
    # -------------------------------------------------
    def erase_memory_wait(self, wait_time):
        bus.publish("STATUS_LOG", "Waiting for Erase Memory")
        for _ in range(wait_time):
            time.sleep(1)
            self.tester_present.check()

    # -------------------------------------------------
    # Erase Memory - RESULT [get_routine_result]
    # -------------------------------------------------
    def get_routine_result(self, routine_id):
        res = self.execute_command(self.client.get_routine_result, routine_id)
        bus.publish("STATUS_LOG", f"Routine {hex(routine_id)} Completed")
        return res

    # -------------------------------------------------
    # 3. ECU Reset
    # -------------------------------------------------
    def ecu_reset(self, reset_type=0x03):
        bus.publish("STATUS_LOG", f"ECU Reset requested, type = {hex(reset_type)}")
        return self.execute_command(self.client.ecu_reset, reset_type)

    # -------------------------------------------------
    # 4. Validation
    # -------------------------------------------------
    def validation(self):
        bus.publish("STATUS_LOG", "Validation phase started")
        # Placeholder for checksum, signature, DID validation
        pass

    # -------------------------------------------------
    # 5. Pre-Programming Sequence
    # -------------------------------------------------
    def pre_prog_sequence(self):
        bus.publish("STATUS_LOG", "Pre-programming sequence start")

        # self.session_switch(SESSION_EXTENDED)
        # self.start_tester_present(interval=5)

        # self.read_vin()
        # self.security_access()

        # print("Pre-programming sequence end")
        return True

    # -------------------------------------------------
    #  Read VIN
    # -------------------------------------------------
    def read_vin(self):
        vin = self.client.read_data_by_identifier(0xF190)
        print(f"VIN: {vin}")

    # -------------------------------------------------
    # 6. Post-Programming Sequence
    # -------------------------------------------------
    def post_prog_sequence(self):
        bus.publish("STATUS_LOG", "Post-programming sequence start")

        # self.validation()
        self.session_switch(SESSION_DEFAULT)
        # self.ecu_reset(reset_type=0x03)

        # print("Post-programming sequence end")
        return True

    # Flash handler factory
    # -------------------------------------------------
    def get_flash_handler(self):
        return FlashHandler(self.client, self.tester_present)

    # -------------------------------------------------
    # Close
    # -------------------------------------------------
    def close(self, force_reset=False):
        bus.publish("STATUS_LOG", "Stopping Tester Present thread")
        self._tp_stop_event.set()
        if self._tp_thread and self._tp_thread.is_alive():
            self._tp_thread.join(timeout=0.5)
        if self.client:
            try:
                if force_reset:
                    logger.debug("[DIAG] Forcing ECU to Default Session (0x01)")
                    # Wrap in try-except to handle cases where the ECU already disconnected
                    try:
                        self.client.change_session(SESSION_DEFAULT)
                    except Exception:
                        pass
                logger.debug("[DIAG] Closing connection with hardware")
                bus.publish("STATUS_LOG", "Closing diagnostic connection")
                self.client.close()
            except Exception as e:
                print(f"Error during client close: {e}")
            finally:
                self.client = None
        if self.conn:
            try:
                self.conn.close()
            except Exception:
                pass

    def disconnect(self):
        """Safety cleanup to close sockets"""
        bus.publish("STATUS_LOG", "diag_handler disconnect method called")
        pass

    def execute_command(self, func, *args, **kwargs):
        """Thread-safe execution wrapper for all UDS services."""
        with self.lock:
            try:
                # If 'func' is already a Response object, this line fails
                # with "'Response' object is not callable"
                return func(*args, **kwargs)
            except NegativeResponseException as e:
                nrc_hex = f"0x{e.response.code:02X}"
                raise Exception(f"NRC_{nrc_hex}")
            except TimeoutException:
                raise Exception("TIMEOUT")
            except Exception as e:
                # This is where your error is being caught and renamed to COMM_ERROR
                raise Exception(f"COMM_ERROR: {str(e)}")