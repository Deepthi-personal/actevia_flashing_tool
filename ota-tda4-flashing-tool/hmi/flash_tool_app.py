import logging
import customtkinter as ctk
import tkinter as tk
from tkinter import filedialog, messagebox
import threading
import time
from datetime import datetime
import platform
import yaml
import os
import json
import queue
from CTkTable import *
from utils.logger import (get_logger, set_runtime_log_level, log_levels, output_dir, setup_logger,
                          enable_vflash_logging, enable_uds_doip_logging, run_log_dir)
from com.comm_bus import bus
from com.com_lib import generate_unique_id, detect_all_devices
from .data_handler import DataHandler
from .ui_handler import UIHandler
from config.conf import flash_modes

logger = get_logger(__name__)
if platform.system() == "Windows":
    import pythoncom
    import wmi
else:
    pythoncom = None
    wmi = None


class FlashToolApp(ctk.CTk):
    def __init__(self, input_config_file, json_data, log_queue, session_id):
        super().__init__()
        # ---------------- CONFIG PATHS (ADD HERE) ----------------
        self.config_path_json = input_config_file
        self.json_data = json_data
        self.dh = DataHandler()
        self.exit_requested = False
        self.monitoring_active = False
        self.session_id = session_id
        #JAN 28
        self.demo_mode = True
        self.BUTTON_STYLE = {
            "fg_color": "#4A9FD8",
            "hover_color": "#3A8FC8",
            "text_color": "white",
            "font": ("Arial", 12, "bold")
        }
        self.DROPDOWNBOX_STYLE = {
            # Main button colors
            "fg_color": "white",  # Dark grey for the main box
            "button_color": "white", #"#9E9E9E",  # Darker grey for the arrow box
            "button_hover_color": "#D1D1D1", # "gray",  # Even darker when hovering
            # Text colors
            "text_color": "black",
            # Dropdown colors (the list that pops up)
            "dropdown_fg_color": "white",  # Background of the list
            "dropdown_hover_color": "#D1D1D1",  # Hover color inside the list
            "dropdown_text_color": "black"
        }
        self._last_state_text = ""
        self.completion_ui_triggered = False
        # Load UI Strings
        yaml_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config", "ui_strings.yaml")
        with open(yaml_path, "r", encoding="utf-8") as f:
            self.ui = yaml.safe_load(f)
        self.log_queue = log_queue
        self.ui_logger = logging.getLogger("hmi.flash_tool_app")

        self.vflash_mode = self.ui["flash_modes"]["vflash"]
        self.tda4_mode = self.ui["flash_modes"]["uds_doip"]
        flash_modes.update(self.ui["flash_modes"])

        # Window Setup
        self.title(self.ui["app"]["title"])
        # Define window dimensions
        window_width = 900
        window_height = 600

        # Get screen dimensions
        screen_width = self.winfo_screenwidth()
        screen_height = self.winfo_screenheight()
        # self.update_idletasks()
        # Calculate coordinates for centering
        center_x = int(screen_width / 2 - window_width / 2)
        center_y = int(screen_height / 2 - window_height / 2)

        # Set the geometry (Width x Height + X + Y)
        self.geometry(f"{window_width}x{window_height}+{center_x}+{center_y}")
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.ui_handle = UIHandler()
        self.session_logs = []
        self.settings_applied = False
        self.session_start_time = 0
        self.engine_data = self.json_data
        self.engine = None #FlashingFactory.create_engine("vflash", self.engine_data)
        #JAN 27
        # ---- Persistent app state (survives screen switches) ----
        self.app_state = {
            "hardware_connected": False,
            "ecu_id": None,
            "connecting_id": None,
            "discovered_devices": [],
            "current_packages": None,     # dict of versions read from ECU
            "latest_package": None,       # dict of latest available versions
            "last_flash_before": None,    # dict: versions before last flash
            "last_flash_after": None,     # dict: versions after last flash
            "packages_loaded": False,   # <-- FEB 3
        }
        # self.engine.sm_config["timeout"] = self.engine_data.get("timeout_ms", 500000)

        # Dynamic input widgets created by UIHandler.rebuild_info_inputs().
        # handle_apply() reads this dictionary.
        self.dynamic_inputs = {}

        # Manufacturing mode state.
        self.manufacturing_visible = False
        self.manufacturing_frame = None
        self.last_flash_view = "mode"

        # Initialize UI
        self.ui_handle.setup_menubar(self)
        self.ui_handle.setup_ui(self)
        self.process_log_queue()
        self.ui_handle.on_mode_change(self, self.vflash_mode)
        self.write_log(self.ui["messages"]["app_launched"], "INFO")
        self.ui_handle.show_frame(self, "mode")
        self.protocol("WM_DELETE_WINDOW", self.on_closing)
        # Tracks last flashed configuration (so we can detect no-change re-clicks)
        self.last_config_hash = None
        self.last_flash_time = None
        threading.Thread(
            target=self._event_listener,
            daemon=True
        ).start()

    def process_log_queue(self):
        """
        The 'Consumer' - This runs strictly on the Main Thread.
        It pulls logs from the queue and updates the UI.
        """
        logs_to_process = []
        try:
            # Pull as many logs as available without blocking
            while True:
                msg, level = self.log_queue.get_nowait()
                logs_to_process.append((msg, level))
                # self._update_trace_box(msg, level)
        except queue.Empty:
            pass

        if logs_to_process:
            # Open the widget once for the entire batch
            self.trace_box.configure(state="normal")
            current_visible_level = logging.getLogger("flash").getEffectiveLevel()
            for msg, level in logs_to_process:
                # Check level
                lvl_num = getattr(logging, level.upper(), 20)
                if lvl_num >= current_visible_level:
                    self.session_logs.append(msg)
                    self.trace_box.insert("end", msg + "\n")

                    if level == "ERROR":
                        self.trace_box.tag_add("err", "end-2l", "end-1c")
                        self.trace_box.tag_config("err", foreground="red")

            self.trace_box.see("end")
            self.trace_box.configure(state="disabled")

            # Schedule the next check
        if self.winfo_exists():
            self.after(100, self.process_log_queue)

    def _event_listener(self):
        """Blocking event-driven listener (NO polling)"""
        while True:
            msg = bus.subscribe()   #  BLOCKS HERE
            self.after(0, self._handle_event, msg)

    def _handle_event(self, msg):
        # Update Hardware Health Indicator (Common 3)
        if self.mode_var.get() == self.tda4_mode or self.engine.__class__.__name__ == 'StateMachine':
            m_type, m_data = msg["type"], msg["data"]
            # if m_type != "FLASH_PROGRESS":
            logging.getLogger("flash").debug(f"[BUS] {m_type} -> {m_data}")
            if m_type == "STATUS_LOG" and "UDP_BROADCAST_COMPLETE" in str(m_data): #m_type == "UPDATE_HW_LIST":
                print(f"discovery complete: {m_data}")
                self.app_state["discovered_devices"] = [each_device.get('ip', '') for each_device in self.engine.discovered_ecus]
                self.btn_detect.configure(text="Detect Hardware", state="normal")
                self.render_device_list(discovery_failed=False if self.app_state["discovered_devices"] else True)
            elif m_type == "STATUS_LOG" and "ECU connection alive" in str(m_data):
                print("Inside connection alive")
                self.app_state["hardware_connected"] = True
                self.app_state["ecu_id"] = self.selected_device_id
                self.app_state["connecting_id"] = None
                self.render_device_list()
                self.refresh_status_view()
                self.write_log("Connection Restored", "INFO")
            elif "ECU connection lost" in str(m_data):
                self.write_log("Connection Lost..", "INFO")
                print("ECU connection lost")
                self.app_state.update({
                    "ecu_id": None,
                    "hardware_connected": False,
                    "packages_loaded": False,
                    "connecting_id" : None
                })
                self.ui_handle.safe_uiwidget_update(self, "lbl_sm_state", text="IDLE")
                self.after(0, self.perform_safe_cleanup)

                # ----------------MODIFIED CLEAR PACKAGES ----------------
                # self.app_state["packages_loaded"] = False
                # self.app_state["current_packages"] = {}
                # self.app_state["latest_package"] = {}
                # self.app_state["last_flash_before"] = None
                # self.app_state["last_flash_after"] = None

                # ----------------MODIFIED CLEAR TABLE ONLY ----------------
                # FORCE CLEAR TABLE (STRONG FIX)
                # for child in self.status_table_container.winfo_children():
                #     child.destroy()  # MODIFIED (remove ALL children, safe here)
                #
                # self.render_device_list()
                # self.refresh_status_view()
            elif m_type == "CONNECT_RETRY":
                self.write_log("Retrying connection..", "INFO")
                print("Inside Connect Retry")
                self.ui_handle.safe_uiwidget_update(self, "lbl_sm_state", text="IDLE")
                self.app_state["connecting_id"] = self.selected_device_id
                self.app_state["ecu_id"] = None
                self.app_state["hardware_connected"] = False
                self.render_device_list()
            elif m_type == "UDS_ERROR" and "ECU not reachable after " in m_data:
                print("Inside ECU not reachable after attempts")
                # Reset UI if a connection attempt failed
                self.selected_device_id = None
                self.ui_handle.safe_uiwidget_update(self, "lbl_sm_state", text="IDLE")
                self.app_state["connecting_id"] = None
                self.app_state["hardware_connected"] = False
                self.app_state["ecu_id"] = None
                self.render_device_list()
                self.write_log("Connection Lost", "INFO")
                messagebox.showerror("Connection Error", f"{str(m_data)}")
            elif m_type == "STATUS_LOG":
                if m_data in "Download accepted, max block length":
                    print(m_data)
                log_str = str(m_data)
                try:
                    if "->" in log_str:
                        new_state = log_str.split("->")[0].split()[-1].strip()
                        print(f"*****{log_str}")
                        if new_state == "INITIALIZED":
                            self.app_state.update({
                                "hardware_connected": True,
                                "ecu_id": self.selected_device_id,
                                "connecting_id": None
                            })
                            self.render_device_list()
                            self.after(0, self.refresh_status_view)
                        if new_state != self._last_state_text:
                            self.after(0, lambda s=new_state: self.ui_handle.safe_uiwidget_update(self, "lbl_sm_state",text=s))
                            self._last_state_text = new_state
                except Exception as e:
                    logger.error(f"Status log parse error: {e}")
            elif m_type == "STEP_OK":
                if isinstance(m_data, dict):
                    self.prog.set(m_data["progress"]/100)
                    self.lbl_perc.configure(text=f"{m_data['progress']}%")
                    self.ui_handle.update_step_ovals(self, m_data["state"])
            elif m_type == "FLASH_PROGRESS":
                speed, eta = self.engine.calculate_metrics(
                    m_data['sent'], m_data['total']
                )
                self.lbl_speed.configure(text=f"{speed} | ETA: {eta}")
            elif m_type == "FLASH_COMPLETE":
                self.on_complete(0)
            elif m_type == "UDS_ERROR" or m_type == "STEP_FAIL":
                self.render_device_list()
                self.on_complete(1, str(m_data))
            # Forward to StateMachine
            self.engine.process_event(m_type, m_data)

    # ================= UI SETUP =================
    def update_logging_level(self, level):
        """Item Common 1: Set global logging level based on dropdown."""
        # numeric_level = getattr(logging, level.upper(), None)
        self.log_filter_active = True
        level = level.strip().upper()
        # logging.getLogger().setLevel(level)
        if level in log_levels:
            logger.info(f"Setting log level to user value: {level}")
            set_runtime_log_level(level)
        self.write_log(f"Logging level set to {level}", "INFO")

    def write_log(self, message, level):
        """Thread-safe logging to the UI."""
        lvl_num = getattr(logging, level.upper(), logging.INFO)
        # This triggers the GuiLogHandler.emit()
        self.ui_logger.log(lvl_num, message)
    # ================= ACTIONS =================
    def handle_apply(self):
        payload = {k: v.get() for k, v in self.dynamic_inputs.items()}
        payload.update({'output_folder': output_dir})
        data = {}
        success = False
        # Save updated paths back to JSON (vflash only)
        if self.mode_var.get() == self.vflash_mode:
            # dll_path = payload.get("dll_path", "")
            vflash_path = payload.get("config_path", "")

            if not DataHandler.validate_vflash_paths(vflash_path, messagebox):
                self.write_log("Apply failed: Invalid vFlash paths", "ERROR")
                return
            # if os.path.getsize(dll_path) > self.engine_data.get("dll_size_limit", 104857600):
            #     self.write_log("DLL Size Limit Exceeded", "ERROR")
            #     messagebox.showerror("Size Limit", "DLL Size Limit Exceeded")
            #     return
            # Save only VALID paths back to JSON
            DataHandler.update_vflash_config_json(self.config_path_json, self.json_data, vflash_path)
            success, data = self.engine.validate_and_load(**payload)
        elif self.mode_var.get() == self.tda4_mode:
            bin_file_path = payload.get("config_path", "")
            if not DataHandler.validate_inputs(DataHandler, bin_file_path, messagebox):
                self.write_log("Apply failed: Invalid input file paths", "ERROR")
                # messagebox.showerror("Invalid Inputs", "Apply failed: Invalid input file paths")
                return
            DataHandler.update_tda4_config_json(self.config_path_json, self.json_data, bin_file_path)
            success, data = True, {'ecu': 'TDA4', 'cs_version': '1.2.3', 'flash_files': [{'file':'firmware.bin'}, {'file':'tda4flash.elf'}]}
        if success:
            self.settings_applied = True
            self.ecu_name = data.get('ecu', '')
            self.lbl_ecu.configure(text=f"Target ECU: {data.get('ecu')}", text_color="black",
                                   font=("Arial", 18, "bold"))
            table_text = self.ui_handle.format_target_table(self, data)
            self.btn_next_i.configure(state="normal")
            self.write_log("Configuration Applied.", "INFO")
            messagebox.showinfo("Configuration Applied", f"Configuration Applied Successfully!")
        else:
            self.write_log(data, "ERROR")
            messagebox.showerror(self.ui["messages"]["error_title"], data)

    # ================== JAN 27 — MINIMAL ADDITIONS ==================
    def on_click_start_discovery(self):
        # -------------------- DISCONNECT CASE (handle first) --------------------
        if self.app_state.get("hardware_connected"):
            try:
                if hasattr(self.engine, "disconnect"):
                    self.engine.disconnect(self.app_state.get("ecu_id"))
            except Exception as e:
                self.write_log(f"Disconnect error: {e}", "ERROR")

            # Reset persistent state
            self.app_state.update({
                "hardware_connected": False,     # <-- FIXED: must be False
                "ecu_id": None,
                "current_packages": None,
                "latest_package": None,
                "packages_loaded": False,   # <-- FEB 3
            })

            # Reset UI
            self.btn_detect.configure(text="Detect Hardware", state="normal")  # remain enabled
            self.lbl_hw.configure(text="Hardware: Not connected", text_color="#666666")
            self.btn_get_pkgs.configure(state="disabled")
            self.lbl_curr_pkg.grid_remove()
            self.lbl_latest_pkg.grid_remove()

            # Clear table
            # for child in self.status_table_container.winfo_children():
            #     child.destroy()
            # ctk.CTkLabel(
            #     self.status_table_container,
            #     text="No ECU details yet. Detect & Get Software packages.",
            #     font=("Arial", 12), text_color="#666666"
            # ).grid(row=0, column=0, sticky="n", padx=2, pady=2)

            self.refresh_status_view()
            self.write_log("Disconnected.", "INFO")
            return
        # -------------------- START SCAN CASE --------------------
        self.app_state["discovered_devices"] = []
        if self.mode_var.get() == self.tda4_mode:
            self.btn_detect.configure(text="Scanning...", state="disabled")
            self.write_log("Searching for DoIP devices...", "INFO")
            self.engine.start_discovery()
        elif self.mode_var.get() == self.vflash_mode:
            if self.monitoring_active:
                self.write_log("Scan already in progress...", "DEBUG")
                return
            self.btn_detect.configure(text="Scanning...", state="disabled")
            self.write_log("Scanning for Vector Hardware...", "INFO")
            self.monitoring_active = True
            def mock_discovery():
                # import time
                # time.sleep(1)  # Simulate scan
                # time.sleep(1)  # Simulate scan
                # self.app_state["discovered_devices"] = ["VN5620_CH1", "VN1640_CH2"]
                if platform.system() == "Windows" and pythoncom:
                    pythoncom.CoInitialize()
                try:
                    wmi_conn = wmi.WMI()
                    devices = detect_all_devices(wmi_obj=wmi_conn)
                    current_scan_results = []
                    valid_keywords = ("usb mass", "flash disk", "removable", "com", "serial", "ethernet")
                    for d in devices:
                        name = d["name"].lower()
                        # Temporary debug line inside the for loop:
                        self.write_log(f"System sees: {d['name']} | Class: {d.get('type')}", "DEBUG")
                        is_valid = any(kw in name for kw in valid_keywords)
                        is_not_loopback = "loopback" not in name

                        # ONLY allow real external devices
                        if is_valid and is_not_loopback:
                            formatted_name = f"{d['name']} ({d['type']})"
                            current_scan_results.append(formatted_name)
                    self.app_state["discovered_devices"] = current_scan_results
                    self.write_log(f"Scan complete. Found {len(current_scan_results)} compatible devices.", "INFO")
                    # 4. Trigger the UI refresh
                    self.after(0, self.render_device_list)
                    # MODIFIED START
                    if self.mode_var.get() == self.vflash_mode:
                        self.after(0, lambda: self.btn_status_next.configure(state="normal"))
                        self.after(0, lambda: self.btn_get_pkgs.configure(state="normal"))
                    # MODIFIED END
                except Exception as e:
                    self.write_log(f"Monitoring error: {e}", "ERROR")
                finally:
                    if platform.system() == "Windows" and pythoncom:
                        pythoncom.CoUninitialize()
                    self.monitoring_active = False
                    self.after(0, lambda: self.btn_detect.configure(text="Detect Hardware", state="normal"))
            threading.Thread(target=mock_discovery, daemon=True).start()

    def handle_device_action(self, device_id):
        if self.mode_var.get() == self.tda4_mode:
            # If already connected to THIS device, disconnect
            if self.app_state["hardware_connected"] and self.app_state["ecu_id"] == device_id:
                self.engine.disconnect(device_id)
                self.app_state.update({"hardware_connected": False, "ecu_id": None})
                # MODIFIED: clear packages + table on disconnect
                self.app_state["packages_loaded"] = False
                self.app_state["current_packages"] = {}
                self.app_state["latest_package"] = {}
                self.app_state["last_flash_before"] = None
                self.app_state["last_flash_after"] = None

                # MODIFIED: remove ONLY table
                for child in self.status_table_container.winfo_children():
                    if getattr(child, "is_table_row", False):
                        child.destroy()
                self.write_log(f"Disconnected from {device_id}", "INFO")
                self.selected_device_id = None
            else:
                # Logic to Connect
                self.app_state["connecting_id"] = device_id
                self.write_log(f"Connecting to {device_id}...", "INFO")
                self.selected_device_id = device_id
                self.engine.select_hardware(device_id)
        elif self.mode_var.get() == self.vflash_mode:
            if self.app_state["hardware_connected"] and self.app_state["ecu_id"] == device_id:
                # self.engine.disconnect(device_id)
                self.app_state.update({
                    "hardware_connected": False,
                    "ecu_id": None
                })

                # MODIFIED: clear packages + table on disconnect
                self.app_state["packages_loaded"] = False
                self.app_state["current_packages"] = {}
                self.app_state["latest_package"] = {}
                self.app_state["last_flash_before"] = None
                self.app_state["last_flash_after"] = None

                # MODIFIED: remove ONLY table
                for child in self.status_table_container.winfo_children():
                    if getattr(child, "is_table_row", False):
                        child.destroy()
                self.write_log(f"Disconnected from {device_id}", "INFO")
                self.selected_device_id = None
            else:
                self.app_state.update({"hardware_connected": True, "ecu_id": device_id})
                # self.app_state["connecting_id"] = device_id
                self.write_log(f"Connecting to {device_id}...", "INFO")
                # self.btn_get_pkgs.configure(state="normal")
                self.selected_device_id = device_id
        self.render_device_list()
        self.refresh_status_view()

    def perform_safe_cleanup(self):
        # Only clear if container exists
        if hasattr(self, "status_table_container") and self.status_table_container.winfo_exists():
            for child in self.status_table_container.winfo_children():
                child.destroy()

        self.render_device_list()
        self.refresh_status_view()

    def render_device_list(self, discovery_failed=False):
        # ===== GLOBAL INDICATOR UPDATE =====
        lbl_health_text, health_led_color = (
            ("CONNECTED", "#2ECC71") if self.app_state["hardware_connected"]
            else ("CONNECTING...", "#F39C12") if self.app_state.get("connecting_id")
            else ("DISCONNECTED", "#808080")
        )

        # self.health_led.configure(fg_color=health_led_color)
        # self.lbl_health_text.configure(text=lbl_health_text)
        # MODIFIED START
        if self.mode_var.get() == self.vflash_mode:
            self.health_led.pack_forget()
            self.lbl_health_text.pack_forget()
        else:
            self.health_led.pack(side="left", padx=5)
            self.lbl_health_text.pack(side="left")
            self.health_led.configure(fg_color=health_led_color)
            self.lbl_health_text.configure(text=lbl_health_text)
        # MODIFIED END

        # Buttons control
        self.btn_get_pkgs.configure(
            state="normal" if lbl_health_text == "CONNECTED" else "disabled"
        )

        if hasattr(self, "btn_status_next"):
            self.btn_status_next.configure(
                state="normal" if lbl_health_text == "CONNECTED" else "disabled"
            )
        # ONLY CLEAR DEVICE ROWS (NOT EVERYTHING)
        for child in self.status_table_container.winfo_children():
            if getattr(child, "is_device_row", False): # MODIFIED
                child.destroy()

        devices = self.app_state.get("discovered_devices", [])
        connected_id = self.app_state.get("ecu_id")

        if not devices:
            if discovery_failed:
                messagebox.showerror("Discovery Error", "No devices found on scanning.")
            ctk.CTkLabel(self.status_table_container, text="No devices found. Click Detect.").grid(row=0, column=0)
            return

        # ===== HEADER =====
        header_f = ctk.CTkFrame(self.status_table_container, fg_color="transparent")
        header_f.is_device_row = True # ADDED
        header_f.grid(row=0, column=0, sticky="ew", pady=(0, 10))

        # ctk.CTkLabel(header_f, text="Hardware Found", font=("Arial", 12, "bold"), width=200).pack(side="left")
        # ctk.CTkLabel(header_f, text="Connection Status", font=("Arial", 12, "bold"), width=150).pack(side="left")
        if self.mode_var.get() == self.vflash_mode:
            # VFLASH → use grid
            header_f.grid_columnconfigure(0, weight=3)
            header_f.grid_columnconfigure(1, weight=1)

            ctk.CTkLabel(header_f, text="Hardware Found", font=("Arial", 12, "bold")).grid(row=0, column=0, sticky="w", padx=(5, 0))
            ctk.CTkLabel(header_f, text="Connection Status", font=("Arial", 12, "bold")).grid(row=0, column=1, sticky="e", padx=(0, 10))

        else:
            # TDA4 → restore ORIGINAL
            ctk.CTkLabel(header_f, text="Hardware Found", font=("Arial", 12, "bold"), width=200).pack(side="left")
            ctk.CTkLabel(header_f, text="Connection Status", font=("Arial", 12, "bold"), width=150).pack(side="left")

        # ===== DEVICE ROWS =====
        for i, dev_id in enumerate(devices):

            is_connected = (dev_id == connected_id and self.app_state["hardware_connected"])
            is_connecting = (dev_id == self.app_state.get("connecting_id"))

            # MODIFIED START
            if self.mode_var.get() == self.vflash_mode:
                status_text, status_color = "Available", "#666666"
                btn_text, btn_color = "", None
                btn_state = "disabled"
            else:
                if is_connected:
                    status_text, status_color = "Connected", "#2ECC71"
                    btn_text, btn_color = "Disconnect", "#E74C3C"
                    btn_state = "normal"
                elif is_connecting:
                    status_text, status_color = "Connecting..", "#666666"
                    btn_text, btn_color = "Connecting..", None
                    btn_state = "disabled"
                else:
                    status_text, status_color = "Available", "#666666"
                    btn_text, btn_color = "Connect", None
                    btn_state = "normal"
            # MODIFIED END

            row_frame = ctk.CTkFrame(self.status_table_container, corner_radius=6)
            row_frame.is_device_row = True # ADDED
            row_frame.grid(row=i + 1, column=0, sticky="ew", pady=2, padx=5)

            # Name
            # ctk.CTkLabel(row_frame, text=dev_id, width=200, anchor="w").pack(side="left")
            # MODIFIED START
            if self.mode_var.get() == self.vflash_mode:
                # VFLASH → grid layout
                row_frame.grid_columnconfigure(0, weight=3)
                row_frame.grid_columnconfigure(1, weight=1)
                row_frame.grid_columnconfigure(2, weight=0)

                ctk.CTkLabel(
                    row_frame,
                    text=dev_id,
                    anchor="w",
                    wraplength=500,
                    justify="left"
                ).grid(row=0, column=0, sticky="w", padx=(5, 0))

                ctk.CTkLabel(
                    row_frame,
                    text=status_text,
                    text_color=status_color,
                    anchor="e",
                    width=120
                ).grid(row=0, column=1, sticky="e", padx=(0, 10))
                # No button in vflash
            else:
                # TDA4 → ORIGINAL layout
                ctk.CTkLabel(row_frame, text=dev_id, width=200, anchor="w").pack(side="left")

                ctk.CTkLabel(row_frame, text=status_text, text_color=status_color, width=120).pack(side="left")

                ctk.CTkButton(
                    row_frame,
                    text=btn_text,
                    state=btn_state,
                    fg_color=btn_color,
                    command=lambda d=dev_id: self.handle_device_action(d)
                ).pack(side="right", padx=10)
            # MODIFIED END

            # Status
            """if is_connected:
                status_text, status_color = "Connected", "#2ECC71"
                btn_text, btn_color = "Disconnect", "#E74C3C"
                btn_state = "normal"
            elif is_connecting:
                status_text, status_color = "Connecting..", "#666666"
                btn_text, btn_color = "Connecting..", None
                btn_state = "disabled"
            else:
                status_text, status_color = "Available", "#666666"
                btn_text, btn_color = "Connect", None
                btn_state = "normal"""

            # ctk.CTkLabel(row_frame, text=status_text, text_color=status_color, width=120).pack(side="left")

    def refresh_status_view(self):
        """Reflect persisted state on the ECU Status screen."""
        if not self.winfo_exists(): return
        st = self.app_state

        # ---------------- Hardware label + Detect/Disconnect button ----------------
        """if st.get("hardware_connected"):
            ecu_id = st.get("ecu_id") or "Unknown"
            self.ui_handle.safe_uiwidget_update(self, "lbl_hw", text=f"Hardware: Connected ({ecu_id})", text_color="green")
            self.ui_handle.safe_uiwidget_update(self, "btn_detect", text="Detect Hardware", state="normal")
            self.ui_handle.safe_uiwidget_update(self, "btn_get_pkgs", state="normal")   # keep enabled when connected
        else:
            self.ui_handle.safe_uiwidget_update(self, "lbl_hw", text="Hardware: Not connected", text_color="#666666")
            self.ui_handle.safe_uiwidget_update(self, "btn_detect", text="Detect Hardware", state="normal")
            self.ui_handle.safe_uiwidget_update(self, "btn_get_pkgs", state="disabled")

            # Crucial fix for Part 1 crash:
            for attr in ["lbl_curr_pkg", "lbl_latest_pkg", "lbl_compare"]:
                self.ui_handle.safe_grid_action(self, attr, action="remove")
            return"""
        # MODIFIED START
        if self.mode_var.get() == self.vflash_mode:
            # VFLASH: always allow
            self.ui_handle.safe_uiwidget_update(self, "lbl_hw", text="Hardware: Detected", text_color="black")
            self.ui_handle.safe_uiwidget_update(self, "btn_detect", text="Detect Hardware", state="normal")
            self.ui_handle.safe_uiwidget_update(self, "btn_get_pkgs", state="normal")
        else:
            if st.get("hardware_connected"):
                ecu_id = st.get("ecu_id") or "Unknown"
                self.ui_handle.safe_uiwidget_update(self, "lbl_hw", text=f"Hardware: Connected ({ecu_id})",
                                                    text_color="green")
                self.ui_handle.safe_uiwidget_update(self, "btn_detect", text="Detect Hardware", state="normal")
                self.ui_handle.safe_uiwidget_update(self, "btn_get_pkgs", state="normal")
                self.ui_handle.safe_uiwidget_update(self, "lbl_sm_state", text="INITIALIZED")
            else:
                self.ui_handle.safe_uiwidget_update(self, "lbl_hw", text="Hardware: Not connected",
                                                    text_color="#666666")
                self.ui_handle.safe_uiwidget_update(self, "btn_detect", text="Detect Hardware", state="normal")
                self.ui_handle.safe_uiwidget_update(self, "btn_get_pkgs", state="disabled")
                self.ui_handle.safe_uiwidget_update(self, "lbl_sm_state", text="IDLE")
                for attr in ["lbl_curr_pkg", "lbl_latest_pkg", "lbl_compare"]:
                    self.ui_handle.safe_grid_action(self, attr, action="remove")
                return
        # MODIFIED END

        # ---------------- Connected BUT packages not loaded yet ----------------
        # (show only hint message until user clicks "Get Software Packages")
        if not st.get("packages_loaded") or not getattr(self, "packages_requested", False):
            # Clear table
            if hasattr(self, "status_table_container") and self.status_table_container.winfo_exists():
                for child in self.status_table_container.winfo_children():
                    if getattr(child, "is_table_row", False): # MODIFIED
                        child.destroy()

            for attr in ["lbl_curr_pkg", "lbl_latest_pkg", "lbl_compare"]:
                self.ui_handle.safe_grid_action(self, attr, action="remove")

            self.ui_handle.safe_uiwidget_update(self, "btn_status_next", state="normal")
            return  # stop here until packages are fetched

        # ---------------- Packages visible ONLY after packages_loaded=True ----------------
        if not hasattr(self, "lbl_curr_pkg") or not self.lbl_curr_pkg.winfo_exists():
            # Re-initialize the labels exactly as they were in __init__
            # Use the parent frame where they should live (e.g., self.status_table_container)
            self.lbl_curr_pkg = ctk.CTkLabel(self.status_table_container, text="", font=("Arial", 12))
            self.lbl_latest_pkg = ctk.CTkLabel(self.status_table_container, text="", font=("Arial", 12))
            self.lbl_compare = ctk.CTkLabel(self.status_table_container, text="", font=("Arial", 11, "italic"),
                                            text_color="blue")

            # Re-grid them to their original positions
            self.lbl_curr_pkg.grid(row=5, column=0, sticky="w", padx=20, pady=(10, 0))
            self.lbl_latest_pkg.grid(row=6, column=0, sticky="w", padx=20, pady=(0, 10))
            self.lbl_compare.grid(row=7, column=0, sticky="w", padx=20)

        self.ui_handle.safe_grid_action(self, "lbl_curr_pkg", "grid")
        self.ui_handle.safe_grid_action(self, "lbl_latest_pkg", "grid")

        print(f"Current: {self.ui_handle.versions_to_text(st.get('current_packages'))}")
        print(f"Latest: {self.ui_handle.versions_to_text(st.get('latest_package'))}")
        # Packages
        self.ui_handle.safe_uiwidget_update(self, "lbl_curr_pkg", text=f"Current: {self.ui_handle.versions_to_text(st.get('current_packages'))}")
        self.ui_handle.safe_uiwidget_update(self, "lbl_latest_pkg", text=f"Latest: {self.ui_handle.versions_to_text(st.get('latest_package'))}")

        # Before/After comparison
        if st.get("last_flash_before") and st.get("last_flash_after"):
            before = self.ui_handle.versions_to_text(st["last_flash_before"])
            after = self.ui_handle.versions_to_text(st["last_flash_after"])
            self.ui_handle.safe_grid_action(self, "lbl_compare", "grid")
            self.ui_handle.safe_uiwidget_update(self, "lbl_compare", text=f"{before}  →  {after}")
        else:
            self.ui_handle.safe_grid_action(self,"lbl_compare", "remove") # MODIFIED

        # Next enabled only after packages loaded (or you can keep only connection)
        # self.ui_handle.safe_uiwidget_update(self, "btn_status_next", state="normal")
        if self.mode_var.get() == self.vflash_mode:
            self.ui_handle.safe_uiwidget_update(self, "btn_status_next", state="normal")
        else:
            self.ui_handle.safe_uiwidget_update(
                self,
                "btn_status_next",
                state="normal" if st.get("hardware_connected") else "disabled"
            )

        # Render table only when packages are loaded
        try:
            self.render_ecu_status_table()
        except Exception as e:
            self.write_log(f"Table render failed: {e}", "ERROR")
        self.packages_requested = False

    def render_ecu_status_table(self):
        """
        Renders a table with 'Parameter | Target ECU | Current ECU'
        Target = latest package (self.app_state['latest_package'])
        Current = current ECU versions (self.app_state['current_packages'])
        """
        # Clear previous table
        for child in self.status_table_container.winfo_children():
            if getattr(child, "is_table_row", False):
                child.destroy()
        self.status_table = None

        target = self.app_state.get("latest_package")
        current = self.app_state.get("current_packages")

        # If no data yet, show empty state text
        if not target and not current:
            lbl = ctk.CTkLabel(self.status_table_container, text="No ECU details yet. Detect & Get Software packages.",
                            font=("Arial", 12), text_color="#666666")
            lbl.is_table_row = True
            lbl.grid(row=0, column=0, sticky="w", padx=2, pady=2)
            return

        # Collect all parameter keys
        key_set = set()
        if isinstance(target, dict): key_set |= set(target.keys())
        if isinstance(current, dict): key_set |= set(current.keys())
        params = sorted(list(key_set)) if key_set else ["Application", "Calibration", "Bootloader"]

        # Build values
        values = [["Parameter", "Target ECU", "Current ECU"]]  # header
        values += self.ui_handle.dict_to_rows(params, target or {}, current or {})

        # Create table
        tbl = CTkTable(
            master=self.status_table_container,
            values=values,
            corner_radius=0,
            fg_color="#D1D1D1",
            padx=1, pady=1,
            colors=["#FFFFFF", "#F9F9F9"],
            header_color="#E0E0E0",
            text_color="black",
            font=("Arial", 12)
        )
        tbl.is_table_row = True
        tbl.grid(row=100, column=0, sticky="ew")
        tbl.edit_row(0, font=("Arial", 12, "bold"))
        self.status_table = tbl

    def on_click_get_packages(self):
        """Fetch current and latest software packages and persist them."""
        self.packages_requested = True
        """if not self.app_state.get("hardware_connected"):
            messagebox.showinfo("Info", "Please connect hardware first.")
            return"""
        # MODIFIED START
        if self.mode_var.get() != self.vflash_mode:
            if not self.app_state.get("hardware_connected"):
                messagebox.showinfo("Info", "Please connect hardware first.")
                return

            # FEB 3 NEW: Configuration must be applied before fetching packages
        """if not self.settings_applied:
            messagebox.showwarning("Configuration Required", "Please apply the configuration first.")
            self.write_log("Get Software Packages blocked: configuration not applied.", "WARNING")
            return"""
        if self.mode_var.get() != self.vflash_mode:
            if not self.settings_applied:
                messagebox.showwarning("Configuration Required", "Please apply the configuration first.")
                self.write_log("Get Software Packages blocked: configuration not applied.", "WARNING")
                return
        # MODIFIED END

        curr = None
        latest = None

        # Try engine if present (future-safe)
        try:
            if hasattr(self.engine, "get_current_versions"):
                curr = self.engine.get_current_versions()
            if hasattr(self.engine, "get_latest_versions"):
                latest = self.engine.get_latest_versions()
        except Exception as e:
            self.write_log(f"Package fetch error: {e}", "ERROR")
            # Do NOT return; fall through to UI-only defaults below

        # UI-only defaults (or if engine returned nothing)
        if not curr:
            curr = {
                "Bootloader": "BL 1.00",
                "Application": "APP 2.05",
                "Calibration": "CAL 2024.10",
            }
        if not latest:
            latest = {
                "Bootloader": "BL 1.00",
                "Application": "APP 2.12",
                "Calibration": "CAL 2025.01",
            }

        self.app_state["current_packages"] = curr
        self.app_state["latest_package"] = latest
        self.app_state["packages_loaded"] = True # FEB 3
        self.packages_requested = True # MODIFIED

        # self.lbl_curr_pkg.grid() #FEB 3
        # self.lbl_latest_pkg.grid() #FEB 3

        # self.lbl_curr_pkg.configure(text=f"Current: {self.ui_handle.versions_to_text(curr)}")
        # self.lbl_latest_pkg.configure(text=f"Latest: {self.ui_handle.versions_to_text(latest)}")

        # self.render_ecu_status_table()
        self.refresh_status_view()
        self.write_log("Software packages updated.", "INFO")

    # def start_flashing(self):
    #     # FEB 3 1) Hardware must be connected
    #     if not self.app_state.get("hardware_connected"):
    #         messagebox.showwarning("Hardware Required", "Please detect and connect the hardware first.")
    #         self.write_log("Start Flash blocked: hardware not connected.", "WARNING")
    #         return
    #     # 2) Configuration must be applied
    #     if not self.settings_applied:
    #         messagebox.showwarning("Warning", "Please apply configuration first.")
    #         return
    #          #  JAN 28 Make sure we have packages to compare
    #     # self.ui_handle.ensure_packages_fresh(self)
    #     # --------- JAN 27 Already Updated guard (ADD THIS BLOCK) ----------
    #     # Requires that on "Get Software Packages" you saved:
    #     # self.app_state["current_packages"] and self.app_state["latest_package"]
    #     # curr = self.app_state.get("current_packages")
    #     # latest = self.app_state.get("latest_package")
    #     # if curr and latest and self.ui_handle.equal_versions(curr, latest):
    #     #     messagebox.showinfo("Already Updated", "ECU already has the latest software package.")
    #     #     self.write_log("Re-flash blocked: ECU already at latest package.", "INFO")
    #     #     return
    #     # --------------------------------------------------------
    #
    #      # JAN 29--- Guard B: Same configuration as last successful flash AND versions equal ---
    #     # cfg_now = self.ui_handle.hash_config(self)
    #     # if self.last_config_hash and self.last_config_hash == cfg_now and self.ui_handle.equal_versions(curr, latest):
    #     #     messagebox.showinfo("Already Updated", "ECU already has the latest software package.")
    #     #     self.write_log("Re-flash blocked: same configuration as last flash and no version delta.", "INFO")
    #     #     return
    #     if self.engine and hasattr(self.engine, 'is_flashing') and self.engine.is_flashing:
    #         self.write_log("Abort requested...", "WARNING")
    #         self.btn_start.configure(state="disabled", text="Aborting...")
    #         self.exit_requested = True
    #         if self.mode_var.get() == self.vflash_mode:
    #             self.engine.abort(device_id=self.app_state.get("ecu_id"))
    #             if hasattr(self.engine, '_thread_active') and self.engine._thread_active:
    #                 self.write_log("Hardware is still cleaning up. Please wait...", "WARNING")
    #                 return
    #             # Brief delay to allow DoIP/TCP to close before resetting UI
    #             # self.after(1500, lambda: self.on_complete(1, "User Aborted"))
    #             self.ui_handle.set_tool_status(self,"IDLE")
    #         elif self.mode_var.get() == self.tda4_mode:
    #             # Immediate UI feedback for abort
    #             self.engine.cleanup(abort=True)
    #         # Immediate UI feedback for abort
    #         # self.btn_start.configure(state="disabled", text="Aborting...")
    #         # Brief delay to allow DoIP/TCP to close before resetting UI
    #         # self.after(1500, lambda: self.on_complete(1, "User Aborted"))
    #         # self.ui_handle.set_tool_status(self, "IDLE")
    #         return
    #     # START LOGIC
    #     self.completion_ui_triggered = False
    #     self.btn_start.configure(text="ABORT", fg_color="#dc3545")
    #     self.ui_handle.set_tool_status(self, "RUNNING")
    #
    #     # Reset ovals for 'Others' mode
    #     if self.mode_var.get() == self.tda4_mode:
    #         for canvas, oval in self.step_indicators.values():
    #             canvas.itemconfig(oval, fill="grey")
    #             # oval.configure(fg_color="grey")
    #     if self.engine and hasattr(self.engine, 'is_flashing') and not self.engine.is_flashing:
    #         self.session_start_time = time.time()
    #         self.flash_start_time = datetime.now()
    #         self.ui_handle.update_timer(self)
    #         self.flash_id = generate_unique_id()
    #         if self.dh.flash_tb:
    #             print(f"flashid: {self.flash_id}, sessionid: {self.session_id}, start_time: {self.flash_start_time}, '', '', ecu_name: {self.ecu_name}, mode: {self.mode_var.get()}, status: {'IN_PROGRESS'}, failure_reason:''")
    #             self.dh.log_flash_start(self.flash_id, self.session_id, self.flash_start_time, "", "", self.ecu_name, self.mode_var.get(), "IN_PROGRESS", "")
    #         self.btn_start.configure(text=self.ui["flash_frame"]["abort_button"], fg_color="#dc3545")
    #         self.ui_handle.lock_nav(self, "disabled")
    #         #JAN 28
    #         # if hasattr(self, "btn_flash_back"):  # if you added the back button
    #         self.btn_flash_back.configure(state="disabled")
    #         self.nav_btns["mode"].configure(state="disabled")
    #         self.nav_btns["flash"].configure(state="disabled", text_color_disabled="#A0A0A0")
    #         self.ui_handle.set_tool_status(self,"RUNNING")
    #
    #         conf_path = self.dynamic_inputs['config_path'].get()
    #         if self.mode_var.get() == self.vflash_mode:
    #             threading.Thread(
    #                 target=self.engine.run_flash_sequence,
    #                 args=(conf_path, self.update_progress, self.on_complete),
    #                 daemon=True
    #             ).start()
    #         elif self.mode_var.get() == self.tda4_mode:
    #             self.engine.start_sequence(self.json_data.get("uds_doip", {}).get("bin_file", ""),
    #                                        self.app_state["ecu_id"])

    def start_flashing(self):
        # FEB 3 1) Hardware must be connected
        """if not self.app_state.get("hardware_connected"):
            messagebox.showwarning("Hardware Required", "Please detect and connect the hardware first.")
            self.write_log("Start Flash blocked: hardware not connected.", "WARNING")
            return"""
        if self.mode_var.get() != self.vflash_mode:
            if not self.app_state.get("hardware_connected"):
                messagebox.showwarning("Hardware Required", "Please detect and connect the hardware first.")
                return

        # 2) Configuration must be applied
        if not self.settings_applied:
            messagebox.showwarning("Warning", "Please apply configuration first.")
            return
             #  JAN 28 Make sure we have packages to compare
        # self.ui_handle.ensure_packages_fresh(self)
        # --------- JAN 27 Already Updated guard (ADD THIS BLOCK) ----------
        # Requires that on "Get Software Packages" you saved:
        # self.app_state["current_packages"] and self.app_state["latest_package"]
        # curr = self.app_state.get("current_packages")
        # latest = self.app_state.get("latest_package")
        # if curr and latest and self.ui_handle.equal_versions(curr, latest):
        #     messagebox.showinfo("Already Updated", "ECU already has the latest software package.")
        #     self.write_log("Re-flash blocked: ECU already at latest package.", "INFO")
        #     return
        # --------------------------------------------------------

         # JAN 29--- Guard B: Same configuration as last successful flash AND versions equal ---
        # cfg_now = self.ui_handle.hash_config(self)
        # if self.last_config_hash and self.last_config_hash == cfg_now and self.ui_handle.equal_versions(curr, latest):
        #     messagebox.showinfo("Already Updated", "ECU already has the latest software package.")
        #     self.write_log("Re-flash blocked: same configuration as last flash and no version delta.", "INFO")
        #     return
        if self.engine and hasattr(self.engine, 'is_flashing'):
            if self.mode_var.get() == self.vflash_mode:
                self.write_log("Abort requested...", "WARNING")
                self.exit_requested = True
                if self.engine.is_flashing:
                    self.btn_start.configure(text="Aborting...", state="disabled")
                    self.engine.abort(device_id=self.app_state.get("ecu_id"))
                    return
                if hasattr(self.engine, '_thread_active') and self.engine._thread_active:
                    self.btn_start.configure(text="Aborting...", state="disabled")
                    self.write_log("Hardware is still cleaning up. Please wait...", "WARNING")
                    return
                self.ui_handle.set_tool_status(self,"IDLE")
            elif self.mode_var.get() == self.tda4_mode:
                if self.engine.is_flashing:
                    self.write_log("Abort requested...", "WARNING")
                    self.btn_start.configure(text="Aborting...", state="disabled")
                    self.exit_requested = True
                    self.engine.cleanup(abort=True)
                    self.after(1500, lambda: self.on_complete(1, "User Aborted"))
                    return
            # Immediate UI feedback for abort
            # self.btn_start.configure(state="disabled", text="Aborting...")
            # Brief delay to allow DoIP/TCP to close before resetting UI
            # self.after(1500, lambda: self.on_complete(1, "User Aborted"))
            # self.ui_handle.set_tool_status(self, "IDLE")


        # Reset ovals for 'Others' mode
        if self.mode_var.get() == self.tda4_mode:
            for canvas, oval in self.step_indicators.values():
                canvas.itemconfig(oval, fill="grey")
                # oval.configure(fg_color="grey")
        if self.engine and hasattr(self.engine, 'is_flashing') and not self.engine.is_flashing:
            # START LOGIC
            self.completion_ui_triggered = False
            self.session_start_time = time.time()
            self.flash_start_time = datetime.now()
            self.ui_handle.update_timer(self)
            self.flash_id = generate_unique_id()
            if self.dh.flash_tb:
                print(f"flashid: {self.flash_id}, sessionid: {self.session_id}, start_time: {self.flash_start_time}, '', '', ecu_name: {self.ecu_name}, mode: {self.mode_var.get()}, status: {'IN_PROGRESS'}, failure_reason:''")
                self.dh.log_flash_start(self.flash_id, self.session_id, self.flash_start_time, "", "", self.ecu_name, self.mode_var.get(), "IN_PROGRESS", "")
            self.btn_start.configure(text=self.ui["flash_frame"]["abort_button"], fg_color="#dc3545")
            self.ui_handle.lock_nav(self, "disabled")
            #JAN 28
            # if hasattr(self, "btn_flash_back"):  # if you added the back button
            self.btn_flash_back.configure(state="disabled")
            self.nav_btns["mode"].configure(state="disabled")
            self.nav_btns["flash"].configure(state="disabled", text_color_disabled="#A0A0A0")
            self.ui_handle.set_tool_status(self,"RUNNING")

            conf_path = self.dynamic_inputs['config_path'].get()
            if self.mode_var.get() == self.vflash_mode:
                threading.Thread(
                    target=self.engine.run_flash_sequence,
                    args=(conf_path, self.update_progress, self.on_complete),
                    daemon=True
                ).start()
            elif self.mode_var.get() == self.tda4_mode:
                self.engine.start_sequence(self.json_data.get("uds_doip", {}).get("bin_file", ""),
                                           self.app_state["ecu_id"])

    def update_progress(self, p, r):
        """Thread-safe progress updates."""
        if self.winfo_exists():
            self.write_log(f"Flash Progress: {p}%", "INFO")
            self.after(0, lambda: self._safe_ui_update(p, r))

            # Access state from the engine (correct way)
            if self.engine_data.get("check_timeout", False) and hasattr(self.engine, 'sm_config'):
                if self.engine.sm_config["start_time"] > 0:
                    elapsed = time.time() - self.engine.sm_config["start_time"]
                    if elapsed > (self.engine.sm_config["timeout"] / 1000):
                        self.write_log("Timeout exceeded! Initiating safety stop...", "ERROR")
                        self.engine.abort()

    def _safe_ui_update(self, p, r):
        """Final check inside the main thread before touching widgets."""
        if self.winfo_exists():
            self.prog.set(p / 100)
            if self.mode_var.get() == self.vflash_mode:
                self.lbl_perc_vflash.configure(text=f"{'Progress' if p < 100 else 'Complete'}: {p}% | Remaining: {r}s")

    def on_complete(self, status, error_msg=None):
        """Callback from engine when flash finishes or aborts."""
        try:
            if self.winfo_exists():
                self.after(0, self._ui_on_complete, status, error_msg)
        except Exception:
            # If the Tcl interpreter is already dead, winfo_exists() might throw
            # an error itself. We catch it and do nothing (silent exit).
            pass

    def _ui_on_complete(self, status, error_msg):
        """Item Others 4: Only show version comparison if status is 0 (Success)."""
        if not self.winfo_exists() or getattr(self, '_is_closing', False):
            logger.debug("Suppressing UI update: Tool is closing.")
            return
        logger.debug(f"values are {status} {error_msg}")
        if self.completion_ui_triggered:
            return
        self.completion_ui_triggered = True
        logger.debug(f"Handling completion: status={status}, msg={error_msg}")

        if status == 0:
            self.ui_handle.set_tool_status(self, "SUCCESS")
            self.write_log("Flashing successful.", "INFO")

            # Record versions ONLY on success
            before = self.app_state.get("current_packages")
            after = self.engine.get_current_versions() if hasattr(self.engine,
                                                                  "get_current_versions") else self.app_state.get(
                "latest_package")

            self.app_state["last_flash_before"] = before
            self.app_state["last_flash_after"] = after
            self.app_state["current_packages"] = after
        else:
            self.ui_handle.set_tool_status(self, "ERROR")
            # Do NOT update last_flash_before/after here
            # if error_msg != "User Aborted":
            #     messagebox.showerror("Flash Error", f"Failed: {error_msg}")
        self.refresh_status_view()
        if self.dh.flash_tb:
            self.flash_end_time = datetime.now()
            print(
                f"flashid: {self.flash_id}, sessionid: {self.session_id}, start_time: {self.flash_start_time}, "
                f"end_time:{self.flash_end_time}, '', ecu_name: {self.ecu_name}, "
                f"mode: {self.mode_var.get()}, status: {'SUCCESS' if status==0 else 'FAIL'}, failure_reason: {error_msg}")
            self.dh.log_flash_end(self.flash_id, self.flash_end_time, "SUCCESS" if status==0 else "FAIL", failure_reason=error_msg if error_msg is not None else '')

        self.after(100, lambda: self._show_final_popup(status, error_msg))

    def _show_final_popup(self, status, error_msg):
        if status != 0:
            messagebox.showerror("Flash Error", f"FLASH FAILED: {error_msg}")
            self.write_log(f"FLASH FAILED: {error_msg}", "ERROR")
        else:
            messagebox.showinfo("Success", "Flashing Complete!")
            self.write_log(f"FLASH SUCCESS: Flashing Complete!", "INFO")
        if self.mode_var.get() == self.tda4_mode:
            self.lbl_perc.configure(text="0%")
            self.lbl_sm_state.configure(text="IDLE")
            self.lbl_health_text.configure(text="DISCONNECTED")
            self.health_led.configure(fg_color="#808080")
            self.lbl_speed.configure(text="0 KB/s")
            if hasattr(self, 'step_indicators'):
                for canvas, oval in self.step_indicators.values():
                    canvas.itemconfig(oval, fill="grey")
            self.app_state["hardware_connected"] = False
        elif self.mode_var.get() == self.vflash_mode:
            self.lbl_perc_vflash.configure(text="0%")
            self.lbl_health_text.configure(text="DISCONNECTED")
            self.health_led.configure(fg_color="#808080")
        self.btn_start.configure(text="Start Flash", fg_color="#28a745", state="normal")
        self.ui_handle.lock_nav(self, "normal")
        self.btn_flash_back.configure(state="normal")
        self.prog.set(0)
        self.ui_handle.set_tool_status(self, "IDLE")

    def on_closing(self):
        """ Handles safe shutdown of hardware and background threads. """
        try:
            self.dh.db.close()
            if hasattr(self, '_is_closing') and self._is_closing:
                return
            self._is_closing = True
            if hasattr(self, 'engine') and self.engine and self.engine.is_flashing:
                if not messagebox.askokcancel("Quit", "A flash is in progress. Exit anyway?"):
                    self.write_log("Exit aborted by user.", "INFO")
                    self._is_closing = False
                    return

                self.write_log("Stopping hardware before exit...", "WARNING")
                if self.mode_var.get() == self.vflash_mode:
                    self.engine.abort(delinkdll=True)
                elif self.mode_var.get() == self.tda4_mode:
                    self.engine.cleanup(abort=True)
                self._check_cleanup_and_close(timeout_counter=0)
                # if hasattr(self, '_timer_after_id'):
                #     self.after_cancel(self._timer_after_id)

                    # Wait slightly for the engine to receive the abort signal
                # self.after(200, self._final_destroy)
            else:
                # If engine exists but not flashing, just cleanup DLL handles
                # if hasattr(self, 'engine') and self.engine:
                #     self.engine.cleanup()
                self._final_destroy()

        except Exception as e:
            self.write_log(f"Emergency shutdown error: {e}", "ERROR")
            self._final_destroy()

    def _check_cleanup_and_close(self, timeout_counter=0):
        """Wait for the engine guard to drop before destroying the window."""
        vflash_active = False
        tda4_active = False
        if hasattr(self, 'engine') and self.engine:
            vflash_active = getattr(self.engine, '_thread_active', False)
            tda4_active = getattr(self.engine, 'is_flashing', False)
            logger.debug(f"Wait Check {timeout_counter}: vFlash={vflash_active}, TDA4={tda4_active}")

            # If hardware is still active and we haven't timed out
            if (vflash_active or tda4_active) and timeout_counter < 50:
                logger.debug(f"Waiting for hardware thread cleanup...({timeout_counter})")
                self.after(100, lambda: self._check_cleanup_and_close(timeout_counter + 1))
                return
        if timeout_counter >= 50:
            logger.warning("Cleanup timed out. Forcing destruction.")

        logger.debug("Conditions met. Attempting final destruction.")
        self._final_destroy()

    def _final_destroy(self):
        """Internal helper to ensure cleanup and window destruction."""
        try:
            logger.debug("Executing final destroy...")
            # try:
            #     bus.unsubscribe_all()  # Or however you stop your event listener
            # except:
            #     pass
            if hasattr(self, 'engine') and self.engine:
                if self.mode_var.get() == self.vflash_mode:
                    self.engine.cleanup(delinkdll=True)
                elif self.mode_var.get() == self.tda4_mode:
                    print(f"self.engine.is_flashing: {self.engine.is_flashing}")
                    tda4_active = getattr(self.engine, 'is_flashing', False)
                    self.engine.cleanup(abort=True if tda4_active else False)
        except Exception as e:
            print(f"Final destroy cleanup error: {e}")
        self.quit()  # Stop the mainloop
        self.destroy()