import signal
import time
import sys
import os
from datetime import datetime
from hmi.data_handler import DataHandler
from com.comm_bus import bus
from com.com_lib import generate_unique_id
from utils.logger import get_logger, output_dir, enable_vflash_logging, enable_uds_doip_logging, enable_tda4scp_logging, run_log_dir
from config.conf import flash_modes, MAX_RETRIES
logger = get_logger(__name__)

class RunCLI:
    def __init__(self, mode, input_config_file, json_data, session_id, **kwargs):
        self.mode = mode.strip().lower()
        self.config_path_json = input_config_file
        self.engine_data = json_data
        self.engine = None
        if self.mode == flash_modes.get("vflash").lower():
            self.vflash_path = kwargs.get("vflash_path", "")
            # self.dll_path = kwargs.get("dll_path", "")
        elif self.mode == flash_modes.get("uds_doip").lower():
            self.bin_file_path = kwargs.get("bin_file", "")
        self.dh = DataHandler()
        self.selected_device_ip = None
        self.ecu_name = 'UNKNOWN'
        self.session_id = session_id
        self.is_cleaning_up = False
        self.exit_requested = False
        self.discovered_devices = []
        # Register system signals (Terminal Close / Kill)
        signal.signal(signal.SIGTERM, self._handle_exit_signal)
        signal.signal(signal.SIGINT, self._handle_exit_signal)

    def update_progress(self, p, r=None):
        if self.mode == flash_modes.get("vflash", "vflash").lower():
            logger.info("Progress: %d%% | Remaining: %02ds",p,r,extra={"progress": True})
        elif self.mode in [flash_modes.get("uds_doip").lower(), flash_modes.get("tda4scp").lower()]:
            logger.info(f"****Progress: {p}%")
        if self.engine_data.get("check_timeout", False) and self.engine and hasattr(self.engine, 'sm_config'):
            elapsed = time.time() - self.engine.sm_config["start_time"]
            timeout_sec = self.engine.sm_config.get("timeout", 50000000) / 1000
            if elapsed > timeout_sec:
                logger.error(f"\nTimeout exceeded ({int(elapsed)}s). Aborting...")
                self.engine.abort(delinkdll=True)

    def on_complete(self, status, error_msg=None):
        if status == 0:
            logger.info("SUCCESS: Flashing Complete!")
        else:
            logger.error(f"FLASH FAILED: {error_msg}")
        self.flash_end_time = datetime.now()
        self.log_data_to_db('SUCCESS' if status == 0 else 'FAIL', start=False, error_msg=error_msg)


    def log_data_to_db(self, status, start=True, error_msg=None):
        if self.dh.flash_tb:
            if start:
                logger.debug(
                    f"flashid: {self.flash_id}, sessionid: {self.session_id}, start_time: {self.flash_start_time}, "
                    f"'', '', ecu_name: {self.ecu_name}, mode: {self.mode}, status: {status}, failure_reason:''")
                self.dh.log_flash_start(self.flash_id, self.session_id, self.flash_start_time, "", "",
                                        self.ecu_name, self.mode if self.mode == flash_modes.get("vflash").lower() else self.mode.upper(), status, "")
            else:
                logger.debug(
                    f"flashid: {self.flash_id}, sessionid: {self.session_id}, start_time: {self.flash_start_time}, "
                    f"end_time:{self.flash_end_time}, '', ecu_name: {self.ecu_name}, mode: {self.mode}, "
                    f"status: {status}, failure_reason: {error_msg}")
                self.dh.log_flash_end(self.flash_id, self.flash_end_time, status,
                                      failure_reason=error_msg if error_msg is not None else '')

    def update_cli_metrics(self, speed, eta):
        # \r goes to start of line
        # \033[K clears the rest of the line (prevents ghosting if the new string is shorter)
        sys.stdout.write(f"\rSpeed: {speed} | ETA: {eta}\033[K")
        sys.stdout.flush()

    def run_cli(self):
        logger.debug(f"Starting CLI Flashing Session in mode: {self.mode}")
        try:
            if self.mode == flash_modes.get("vflash").lower():
                enable_vflash_logging(run_log_dir)
                if not os.path.isfile(self.vflash_path): raise FileNotFoundError(
                    f"vFlash Project missing: {self.vflash_path}")
                # if not os.path.isfile(self.dll_path): raise FileNotFoundError(f"DLL missing: {self.dll_path}")
                # if os.path.getsize(self.dll_path) > self.engine_data.get("dll_size_limit", 104857600): raise RuntimeError(f"DLL Size Limit Exceeded for file: {self.dll_path}")
                # update the json file
                success, data = DataHandler.update_vflash_config_json(self.config_path_json, self.engine_data, self.vflash_path)
                if not success:
                    logger.warning(f"JSon file updation Failed: {data}")
                # engine_type = self.mode if self.mode == "others" else self.engine_data.get("vflash_engine", "vflash")
                self.engine = DataHandler.create_engine(self.mode, self.engine_data, is_cli=True)
                params = {"config_path": self.vflash_path, 'output_folder': output_dir}
                success, data = self.engine.validate_and_load(**params)
                self.ecu_name = data.get('ecu', '')
                if not success:
                    logger.error(f"Configuration Failed: {data} {params}")
                    return
                logger.info(f"{self.mode} Mode Initialized")
                self.engine.sm_config["timeout"] = self.engine_data.get("timeout_ms", 50000000)
                self.engine.sm_config["start_time"] = time.time()
                DataHandler.display_ecu_table(data)
                logger.info("Configuration Applied. Starting Flash Sequence...")
                self.flash_start_time = datetime.now()
                self.flash_id = generate_unique_id()
                self.log_data_to_db('IN_PROGRESS')
                self.engine.run_flash_sequence(self.vflash_path, self.update_progress, self.on_complete)
            # --- TDA4 SCP ---
            elif self.mode == flash_modes.get("tda4scp").lower():
                enable_tda4scp_logging(run_log_dir)
                # Pass engine_data directly as it contains passwords and file paths from JSON
                self.engine = DataHandler.create_engine(self.mode, self.engine_data.get("tda4_scp"), is_cli=True)

                # Use DataHandler for TDA4 validation (headless/no messagebox)
                success, data = DataHandler.validate_tda4_config(self.engine_data.get("tda4_scp"))
                if not success:
                    logger.error(f"TDA4 Configuration Validation Failed: {data}")
                    return
                logger.info(f"TDA4 Mode Initialized for Variant: {self.engine_data.get('tda4_scp').get('variant')}")
                self.engine.sm_config["timeout"] = self.engine_data.get("timeout_ms", 50000000)#bb
                self.engine.sm_config["start_time"] = time.time()
                self.engine.validate_and_load(self.engine_data.get("tda4_scp"))
                self.flash_start_time = datetime.now()
                self.flash_id = generate_unique_id()
                self.log_data_to_db('IN_PROGRESS')
                logger.info("Starting Flash Sequence...")
                self.engine.run_flash_sequence(self.update_progress, self.on_complete)

            # --- TDA4 ---
            elif self.mode == flash_modes.get("uds_doip").lower():
                enable_uds_doip_logging(run_log_dir)
                success, data = DataHandler.update_tda4_config_json(self.config_path_json, self.engine_data, self.bin_file_path)
                if not success:
                    logger.warning(f"JSon file updation Failed: {data}")
                # Pass engine_data directly as it contains passwords and file paths from JSON
                self.engine = DataHandler.create_engine(self.mode, self.engine_data.get("uds_doip"), is_cli=True)

                # Use DataHandler for TDA4 validation (headless/no messagebox)
                success = DataHandler.validate_inputs(DataHandler, self.bin_file_path)
                if not success:
                    logger.error(f"TDA4 Configuration Validation Failed: {data}")
                    return
                logger.info("TDA4 Configuration applied Successfully!")
                data = {'ecu': 'TDA4', 'cs_version': '1.2.3',
                       'flash_files': [{'file': 'firmware.bin'}, {'file': 'tda4flash.elf'}]}
                self.ecu_name = data.get('ecu', '')
                DataHandler.display_ecu_table(data)
                self.engine.sm_config["timeout"] = self.engine_data.get("timeout_ms", 50000000)
                self.engine.sm_config["start_time"] = time.time()
                logger.info(f"Scanning for hardware devices")
                self.engine.start_discovery()

                while True:
                    # 1. Check if the user signaled an exit (Ctrl+C)
                    if self.exit_requested:
                        logger.info("CLI loop interrupting for ABORT...")
                        # self.engine.process_event("ABORT", "User interrupted")
                        break
                    msg = bus.subscribe()

                    if msg:
                        if msg["type"] == "STEP_OK" and msg['data']['state'] == 'TRANSFER_DATA':
                            sys.stdout.write("\n")
                        if msg['type'] != 'FLASH_PROGRESS':
                            logger.info(f"[BUS] {msg['type']} → {msg['data']}")


                        # Logic to determine when the CLI should actually quit
                        if msg["type"] == "STATUS_LOG" and "HARDWARE_SELECTED" in str(msg["data"]):
                            # Connection succeeded! Now start the flash.
                            logger.info("Connection succeeded! Starting Flash Sequence...")
                            self.flash_start_time = datetime.now()
                            self.flash_id = generate_unique_id()
                            self.log_data_to_db('IN_PROGRESS')
                            self.engine.start_sequence(self.bin_file_path, self.selected_device_ip)

                        if msg["type"] == "STATUS_LOG" and "UDP_BROADCAST_COMPLETE" in msg["data"]:
                            print(f"checking UDP_BROADCAST_COMPLETE: {msg['data']}")

                            self.discovered_devices = self.engine.discovered_ecus
                            if not self.discovered_devices:
                                logger.error("No devices discovered.")
                                return
                            print("\n--- Available Devices ---")
                            for index, device in enumerate(self.discovered_devices, start=1):
                                print(f"{index}. {device}")

                            for i in range(MAX_RETRIES):
                                try:
                                    # Inform the user how many attempts they have left
                                    attempts_left = MAX_RETRIES - i
                                    choice_str = input(
                                        f"\nSelect a device (1-{len(self.discovered_devices)}) [{attempts_left} attempts left]: ")
                                    choice = int(choice_str)

                                    if 1 <= choice <= len(self.discovered_devices):
                                        selected_device = self.discovered_devices[choice - 1]

                                        # Extracting IP - adjusted to handle dict safely
                                        self.selected_device_ip = selected_device.get('ip', '')
                                        logger.info(f"Connecting to device: {self.selected_device_ip}")
                                        self.engine.select_hardware(self.selected_device_ip)

                                        # --- SUCCESS CASE ---
                                        break
                                    else:
                                        print(
                                            f"Invalid selection: {choice}. Please choose a number from the list.")

                                except ValueError:
                                    print("Invalid input. Please enter a numeric ID (e.g., 1).")

                            # --- FAILURE CASE ---
                            else:
                                # This block executes ONLY if the loop finishes without 'break'
                                print("")
                                logger.error("Maximum retries reached. No valid device selected. Exiting tool...")
                                # print("\n[!] Error: Too many failed attempts. Exiting tool...")
                                sys.exit(1)  # Graceful exit with error code

                        if msg["type"] == "STEP_OK":
                            if isinstance(msg['data'], dict):
                                self.update_progress(msg['data']['progress'])

                        if msg["type"] == "UDS_ERROR" or msg["type"] == "STEP_FAIL":
                            # logger.error(f"Fatal Error: {msg['data']}")
                            self.on_complete(1, str(msg['data']))
                            break
                        elif msg["type"] == "FLASH_PROGRESS":
                            speed, eta = self.engine.calculate_metrics(
                                msg['data']['sent'], msg['data']['total']
                            )
                            self.update_cli_metrics(speed, eta)
                        elif msg["type"] == "FLASH_COMPLETE":
                            # logger.info("Success!")
                            self.on_complete(0)
                            break
                    # Pass event to SM
                    self.engine.process_event(msg["type"], msg["data"])
                    time.sleep(0.05)
            else:
                raise ValueError(f"Unknown mode: {self.mode}")
        except Exception as e:
            logger.error(f"Runtime Error: {str(e)}")
        finally:
            self.safe_cleanup()

    def safe_cleanup(self):
        """Ensures cleanup happens exactly once."""
        if self.is_cleaning_up:
            return
        self.is_cleaning_up = True
        if not self.engine:
            return

        logger.info("[Cleanup] Begin")
        try:
            if self.mode in [flash_modes.get("vflash").lower(), flash_modes.get("tda4scp").lower()]:
                if self.engine and hasattr(self.engine, '_thread_active') and self.engine._thread_active:
                    self.engine.cleanup(delinkdll=True)
            elif self.mode == flash_modes.get("uds_doip").lower():
                if hasattr(self.engine, 'diag') and self.engine.diag:
                    tda4_active = getattr(self.engine, 'is_flashing', False)
                    self.engine.cleanup(abort=True if tda4_active else False)
            if hasattr(self, 'dh') and self.dh:
                try:
                    self.dh.db.close()  # Explicitly close DB/Handlers while sys is alive
                except Exception as e:
                    pass  # Silently fail if dh is already closed
            logger.info("[Cleanup] Complete!")
        except OSError as e:
            # Catch the WinError 10038 silently if the socket is already gone
            logger.debug(f"[Cleanup] Socket already closed: {e}")
        except Exception as e:
            logger.warning(f"[Cleanup] Encountered an issue: {e}")

    def _handle_exit_signal(self, signum, frame):
        """Callback for OS-level exit signals."""
        if self.exit_requested:
            # If the user hits Ctrl+C a second time, force exit
            logger.warning("Forcing immediate exit...")
            os._exit(signum)
        logger.warning(f"Received signal ({signum}). Initiating cleanup...")
        self.exit_requested = True
        if self.engine:
            if self.mode in [flash_modes.get("vflash").lower(), flash_modes.get("tda4scp").lower()]:
                if self.engine and hasattr(self.engine, '_thread_active') and not self.engine._thread_active:
                    sys.exit(signum)
                self.engine.abort(delinkdll=True)  # Send stop signal to DLL first

            self.safe_cleanup()
            sys.exit(signum)