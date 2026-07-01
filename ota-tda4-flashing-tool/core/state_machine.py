import threading
import time
import errno
import datetime
import re
import os
import base64
from com.comm_bus import bus
from hal.security import configure_security, unlock_security
from hal.diag_handler import GenericDiagHandler
from hal.doip_connection import DoIPConnection
from udsoncan import configs, NegativeResponseException, TimeoutException
from udsoncan.common.DidCodec import AsciiCodec
from utils.logger import get_logger
logger = get_logger(__name__)

class StateMachine:
    def __init__(self, is_cli=False):
        # self.logger = logger

        # ----------------------------
        # State / runtime data
        # ----------------------------
        self.is_cli = is_cli
        self.is_flashing = False
        self._abort_event = threading.Event()
        self.state = "IDLE"
        self.last_passed_step = "NONE"
        self.start_time = None

        self.target_ecu = None
        self.discovered_ecus = []

        self.max_retries = 3
        self.retry_delay = 2

        self.current_step = 0
        self.file_path = None
        self.transfer_params = None
        
        # -----------------------------
        # Connection retry config
        # -----------------------------
        self.max_connect_retries = 5
        self.connect_retry_delay = 3  # seconds
        self.current_connect_retries = 0

        bus.publish("STATUS_LOG", f"State: {self.state}")

        # ----------------------------
        # NRC retry strategy
        # ----------------------------
        self.nrc_strategy = {
            "0x21": True,
            "0x78": True,
            "0x7F": True,
            "TIMEOUT": True,
            "0x10": False,
            "0x33": False,
            "0x24": False,
        }
        self.sm_config = {
            "running": False,
            "progress": 0,
            "result": None,
            "start_time": 0.0,
            "timeout": 0  # You can also make this configurable
        }
        self.progress_states = {
            "PRE_PROGRAM": 5,
            "SESSION_SWITCH": 10,
            "SECURITY_SEED": 15,
            "SECURITY_KEY": 20,
            "ERASE_BEGIN": 25,
            "ERASE_COMPLETE": 40,
            "REQUEST_DOWNLOAD": 45,
            "TRANSFER_DATA": 70,
            "TRANSFER_EXIT": 80,
            "ECU_RESET": 90,
            "POST_PROGRAM": 100
        }

        # ----------------------------
        # UDS configuration
        # ----------------------------
        self.my_config = configs.default_client_config.copy()
        self.my_config["data_identifiers"] = {
            0xF190: AsciiCodec(17)
        }

        self.diag = GenericDiagHandler(self.my_config)
        self.MEMORY_ADDRESS = 0x4096 #Todo: recheck in actual ECU 0x00400000

        # ----------------------------
        # Flow definition (ORDER UNCHANGED)
        # ----------------------------
        self.flow = [
            ("PRE_PROGRAM",
             lambda: self.diag.pre_prog_sequence(),
             "PRE_PROGRAMMING_SEQUENCE", self.progress_states["PRE_PROGRAM"]),

            ("SESSION_SWITCH",
             lambda: self.diag.session_switch(0x03),
             "SESSION_SWITCH_10x03", self.progress_states["SESSION_SWITCH"]),

            ("SECURITY_SEED",
             lambda: configure_security(self.diag.client),
             "SECURITY_SEED_RECV", self.progress_states["SECURITY_SEED"]),

            ("SECURITY_KEY",
             lambda: unlock_security(self.diag.client, level=0x01),
             "SECURITY_KEY_SENT", self.progress_states["SECURITY_KEY"]),

            ("ERASE_BEGIN",
             lambda: self.diag.start_routine(0xF000),
             "ERASE_BEGIN_0x31", self.progress_states["ERASE_BEGIN"]),

            ("ERASE_COMPLETE",
             lambda: self.diag.get_routine_result(0xF000),
             "ERASE_COMPLETE_0x31", self.progress_states["ERASE_COMPLETE"]),

            ("REQUEST_DOWNLOAD",
             self._request_download_step,
             "REQUESTING_DOWNLOAD", self.progress_states["REQUEST_DOWNLOAD"]),

            ("TRANSFER_DATA",
             self._transfer_data_step,
             "TRANSFERRING_DATA", self.progress_states["TRANSFER_DATA"]),

            ("TRANSFER_EXIT",
             lambda: self.diag.flash_handle.transfer_exit(self.file_path),
             "EXITING_DATA_TRANSFER", self.progress_states["TRANSFER_EXIT"]),

            ("ECU_RESET",
             lambda: self.diag.ecu_reset(reset_type=0x03),
             "ECU_RESET_0x11", self.progress_states["ECU_RESET"]),

            ("POST_PROGRAM",
             lambda: self.diag.post_prog_sequence(),
             "POST_PROGRAMMING_SEQUENCE", self.progress_states["POST_PROGRAM"]),
        ]

    def _get_encoded_data(self):
        """Encodes file content based on type: Base64 for binary, ASCII for text."""
        with open(self.file_path, "rb") as f:
            raw_data = f.read()

        # Determine file type
        file_ext = os.path.splitext(self.file_path)[1].lower()

        if file_ext in ['.txt', '.csv', '.ascii']:
            # ASCII for text files (strip non-ascii for safety)
            return raw_data.decode('utf-8', errors='ignore').encode('ascii', errors='ignore')
        else:
            # Base64 encoded binary data for all other types
            return base64.b64encode(raw_data)

    def _schedule_reconnect(self):
        """
        Blocking, event-driven retry scheduler.
        NO polling. NO busy-wait.
        """

        def retry_worker():
            time.sleep(self.connect_retry_delay)  # ✅ blocking sleep
            bus.publish("CONNECT_RETRY", None)

        threading.Thread(
            target=retry_worker,
            daemon=True
        ).start()
    # ==========================================================
    # Utility
    # ==========================================================
    def _update_status(self, state, step, *args):
        ts = datetime.datetime.now().strftime("%H:%M:%S.%f")[:-3]
        self.state = state
        self.last_passed_step = step
        bus.publish("STATUS_LOG", f"{state} -> {step} {args[0] if len(args) else''}")

    # ==========================================================
    # Discovery
    # ==========================================================
    def start_discovery(self):
        self._update_status("DISCOVERING", "UDP_BROADCAST_START")
        threading.Thread(
            target=self.diag.discover_ecu,
            args=(self.on_discovery_complete,),
            daemon=True
        ).start()

    def on_discovery_complete(self, ecu_map):
        self.discovered_ecus = ecu_map
        self._update_status("DISCOVERING", "UDP_BROADCAST_COMPLETE")

    # ==========================================================
    # Hardware selection
    # ==========================================================
    def select_hardware(self, ecu_ip):
        print(f"ecu_ip: {ecu_ip}")
        self.last_used_ip = ecu_ip
        ip = ecu_ip.split(" ")[0]
        self.target_ecu = next(
            (d for d in self.discovered_ecus if d["ip"] == ip),
            None
        )

        # ---- CONNECT ATTEMPT (EVENT-DRIVEN) ----
        try:
            self.conn = DoIPConnection(
                ecu_ip=ecu_ip,
                tester_addr=0x0E00,
                ecu_addr=0x0E01
            )

            self.diag.conn = self.conn

            bus.publish("STATUS_LOG", "Connecting to ECU (DoIP + Routing)")
            self.diag.connect_hardware()

            # SUCCESS
            self.current_connect_retries = 0
            self._update_status("INITIALIZED", "HARDWARE_SELECTED")

        except Exception as e:
            print(f"******CONNECTION_FAILED: {e}")
            # FAILURE → trigger retry flow
            bus.publish("CONNECT_FAILED", str(e))
    # ==========================================================
    # Flash start
    # ==========================================================

    def start_sequence(self, file_path, target_ip):
        if self.state != "INITIALIZED":
            bus.publish(
                "STATUS_LOG",
                "Flash sequence cannot start: ECU not connected yet"
            )
            return
        self._abort_event.clear()
        self.file_path = file_path
        self.current_step = 0
        self.start_time = time.time()
        logger.debug("******* STARTING FLASH SEQUENCE *******")
        bus.publish("STATUS_LOG", "FLASHING_SEQUENCE_STARTED")
        self._trigger_current_step()


    # ==========================================================
    # Step execution
    # ==========================================================
    def _trigger_current_step(self):
        self.is_flashing = True
        if self.current_step >= len(self.flow):
            self.is_flashing = False
            self._update_status("SUCCESS", "ALL_STEPS_PASSED")
            bus.publish("FLASH_COMPLETE", "Flashing completed successfully!")
            logger.debug("******* FLASH SEQUENCE COMPLETED SUCCESSFULLY *******")
            return

        state, fn, step_name, progress = self.flow[self.current_step]
        self._update_status(state, step_name, progress)

        threading.Thread(
            target=self._execute_step_with_retry,
            args=(fn, step_name, state, progress),
            daemon=True
        ).start()

    def _execute_step_with_retry(self, step_fn, step_name, state, progress):
        attempts = 0

        while attempts <= self.max_retries:
            if self._abort_event.is_set():
                bus.publish("STEP_FAIL", {
                    "state": state, "step": step_name,
                    "error": "Abort Requested", "exception": "Abort Requested",
                    "progress": progress
                })
                return

            try:
                # Acquire the lock before executing the UDS step
                with self.diag.lock:
                    result = step_fn()

                if self._abort_event.is_set():
                    raise Exception("Abort Requested")

                bus.publish("STEP_OK", {"state": state, "step": step_name, "result": result, "progress": progress})
                return

            except (NegativeResponseException, TimeoutException, Exception) as e:
                if self._abort_event.is_set():
                    bus.publish("STEP_FAIL", {"state": state, "step": step_name, "error": "Abort Requested", "exception": str(e),
                                              "progress": progress})
                    return

                attempts += 1
                nrc = self._extract_nrc(e)
                retryable = self.nrc_strategy.get(nrc, False)

                if retryable and attempts <= self.max_retries:
                    bus.publish("STATUS_LOG", f"Retry {attempts}/{self.max_retries} for {step_name} (NRC={nrc})")
                    for _ in range(int(self.retry_delay * 10)):
                        if self._abort_event.is_set(): return
                        time.sleep(0.1)
                    continue

                bus.publish("STEP_FAIL", {"state": state, "step": step_name, "error": nrc, "exception": str(e),
                                          "progress": progress})
                logger.debug("******* FLASH SEQUENCE FAILED *******")
                return

    # ==========================================================
    # Event handling (CORE of event-driven design)
    # ==========================================================
    def process_event(self, event_type, data):
        # print(f"[SM] Received {(event_type,data)}")
        if event_type == "STEP_OK":
            self.last_passed_step = data["step"]
            self.current_step += 1
            # time.sleep(2)
            self._trigger_current_step()

        elif event_type == "STEP_FAIL":
            self.state = "FAULT"
            bus.publish(
                "UDS_ERROR",
                f"Failed at {data['step']} NRC={data['error']}"
            )
            if hasattr(self, 'diag') and self.diag:
                self.diag.close()
            self.is_flashing = False
            self.state = "IDLE"

        elif event_type == "HW_FOUND":
            if data not in self.discovered_ecus:
                self.discovered_ecus.append(data)

            display = [f"{e['ip']}" for e in self.discovered_ecus]
            bus.publish("UPDATE_HW_LIST", display)

        elif event_type == "HW_NOT_FOUND":
            self._update_status("DISCOVERING", "DISCOVERY_FAILED")
            bus.publish("UI_NOTIFY", "Discovery finished: No devices.")
        
        elif event_type == "CONNECT_FAILED":
            if self.current_connect_retries >= self.max_connect_retries:
                bus.publish(
                    "UDS_ERROR",
                    f"ECU not reachable after {self.max_connect_retries} attempts"
                )
                self.current_connect_retries = 0
                self.state = "FAULT"
                return

            self.current_connect_retries += 1
            print(f"Retrying ECU connection ({self.current_connect_retries}/{self.max_connect_retries})")
            bus.publish(
                "STATUS_LOG",
                f"Retrying ECU connection "
                f"({self.current_connect_retries}/{self.max_connect_retries})"
            )
            self._schedule_reconnect()

        elif event_type == "CONNECT_RETRY":
            # Re-attempt the full hardware selection logic
            print(f"Attempting retry {self.current_connect_retries}/{self.max_connect_retries}...")
            self.select_hardware(self.last_used_ip)

        elif event_type == "CONNECTION_LOST":
            self.state = "FAULT"
            bus.publish("CONNECT_FAILED", "ECU connection lost")
            # bus.publish("STATUS_LOG", "ECU connection lost")
            #self.diag.close()

        elif event_type == "CONNECTION_ALIVE":
            bus.publish("STATUS_LOG", "ECU connection alive")

        elif event_type == "FLASH_COMPLETE":
            self.diag.close()
            self.is_flashing = False
            self.sm_config["running"] = False
            self.state = "IDLE"

        elif event_type == "ABORT":
            print("[SM] ABORT received")
            self._abort_event.set()
            self.is_flashing = False
            self.sm_config["running"] = False
            time.sleep(0.05)
            # Close hardware resources
            if hasattr(self, 'diag') and self.diag:
                self.diag.close()
            self.state = "IDLE"
            bus.publish("STATUS_LOG", "Flashing sequence aborted and resources cleaned.")
            print("[SM] ABORT complete")

    # ==========================================================
    # Flash helper steps
    # ==========================================================
    def _request_download_step(self):
        # Pre-calculate encoded data to get the true transmission size
        encoded_data = self._get_encoded_data()
        encoded_size = len(encoded_data)
        logger.info(f"Encoded File Size: {encoded_size}")

        resp = self.diag.flash_handle.select_transfer_type(
            "memory",
            firmware_file=self.file_path,
            memory_address=self.MEMORY_ADDRESS,
            encoded_size=encoded_size  # New parameter
        )
        # Store encoded_data in memory temporarily for the next step
        # to avoid double-processing and ensure size consistency
        self._current_encoded_buffer = encoded_data
        self.transfer_params = resp
        return resp

    def _transfer_data_step(self):
        """StateMachine-controlled transfer loop with per-chunk retry logic."""
        # Use existing transfer_params from REQUEST_DOWNLOAD step
        encoded_buffer = getattr(self, "_current_encoded_buffer", self._get_encoded_data())
        firmware_size = len(encoded_buffer) # self.transfer_params[0]
        max_data_per_block = self.transfer_params[1] - 2

        block_counter = 1
        bytes_sent = 0
        last_update_time = 0
        update_interval = 0.1

        # Note: We do NOT use 'try/except' inside here anymore,
        # so that errors bubble up to _execute_step_with_retry naturally.
        while bytes_sent < firmware_size:
            if self._abort_event.is_set():
                raise Exception("Abort Requested")

            remaining = firmware_size - bytes_sent
            # Slice from the encoded buffer
            chunk = encoded_buffer[bytes_sent: bytes_sent + min(max_data_per_block, remaining)]

            if not chunk:
                break

            # --- CHUNK RETRY LOGIC ---
            success = False
            for attempt in range(self.max_retries):
                if self._abort_event.is_set():
                    raise Exception("Abort Requested")
                try:
                    self.diag.execute_command(
                        self.diag.flash_handle.transfer_data,
                        block_counter,
                        chunk
                    )
                    success = True
                    break
                except Exception as e:
                    if self._abort_event.is_set():
                        raise Exception("Abort Requested")
                    bus.publish("STATUS_LOG",
                                f"Block {block_counter} failed. Retry {attempt + 1}/{self.max_retries}")
                    for _ in range(int(self.retry_delay * 10)):
                        if self._abort_event.is_set(): raise Exception("Abort Requested")
                        time.sleep(0.1)

            if not success:
                raise Exception(f"Block {block_counter} failed after all retries.")
            # --- END RETRY LOGIC ---

            bytes_sent += len(chunk)
            block_counter = (block_counter + 1) & 0xFF
            # bus.publish("FLASH_PROGRESS", {"sent": bytes_sent, "total": firmware_size})
            current_time = time.time()
            if (current_time - last_update_time) > update_interval or bytes_sent == firmware_size:
                bus.publish("FLASH_PROGRESS", {"sent": bytes_sent, "total": firmware_size})
                last_update_time = current_time

        # Cleanup buffer from memory after successful transfer
        if hasattr(self, "_current_encoded_buffer"):
            del self._current_encoded_buffer

        return True  # Only reached if every single block succeeded

    # ==========================================================
    # Metrics
    # ==========================================================
    def calculate_metrics(self, sent, total):
        elapsed = time.time() - self.start_time
        # if elapsed < 0.1:
        #     return "Calculating...", "--"

        bps = sent / elapsed
        kbps = bps / 1024
        eta = (total - sent) / bps if bps > 0 else 0
        return f"{kbps:.2f} KB/s", f"{eta:.1f}s"

    # ==========================================================
    # NRC extraction
    # ==========================================================
    def _extract_nrc(self, error):
        s = str(error)
        match = re.search(r'0x([0-9A-Fa-f]{2})', s)
        if match:
            return f"0x{match.group(1).upper()}"
        if "TIMEOUT" in s.upper():
            return "TIMEOUT"
        return s

    def cleanup(self, abort=False):
        """Unified cleanup to ensure hardware is released."""
        if not hasattr(self, 'diag') or self.diag is None:
            self.is_flashing = False
            return
        print("[SM] Initiating cleanup...")
        try:
            # if abort and self.is_flashing:
            #     print("[SM] Initiated ABORT event...")
            #     self._abort_event.set()
            #     bus.publish("ABORT", "User interrupted")
            # else:
            #     self._abort_event.set()  # Ensure worker threads stop
            #     self.sm_config["running"] = False
            #     self.is_flashing = False
            #     self.state = "IDLE"
            #     if self.diag:
            #         self.diag.close()
            #         bus.publish("DISCONNECT", "User interrupted")
            # print("[SM] Cleanup complete")
            # 1. Signal any internal loops (like _transfer_data_step) to stop
            self._abort_event.set()

            # 2. Call the DiagHandler close sequence immediately
            # We pass abort as force_reset to ensure session reset on exit
            self.diag.close(force_reset=abort)

            # 3. Clean up internal state
            self.sm_config["running"] = False
            self.state = "IDLE"

            bus.publish("STATUS_LOG", "Hardware resources released.")
            print("[SM] Cleanup complete")
        except Exception as e:
            if isinstance(e, OSError):
                ignore_codes = [
                    errno.EBADF,  # Bad file descriptor (Socket closed)
                    errno.ENOTSOCK,  # Operation on non-socket
                    errno.ECONNABORTED,  # Software caused connection abort
                    errno.ECONNRESET  # Connection reset by peer
                ]
                if e.errno in ignore_codes:
                    # This is a graceful shutdown; stop the scheduler quietly
                    self.connection_alive = False
                    return
            bus.publish("WARN", f"Cleanup failed safely: {e}")
        finally:
            # Crucial: HMI's wait-loop relies on this being False
            self.is_flashing = False

    def disconnect(self, device_id):
        print("[SM] close connection")
        self.cleanup()

    # def abort(self, **kwargs):
    #     device_id = kwargs.get("device_id", "")
    #     self.disconnect(device_id)
        # self.cleanup()
