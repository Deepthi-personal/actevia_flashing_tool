import json
import time
from CTkTable import CTkTable
from config.conf import flash_modes
import customtkinter as ctk
import tkinter as tk
from tkinter import filedialog, messagebox
from datetime import datetime
from utils.logger import (enable_vflash_logging, enable_uds_doip_logging, run_log_dir)
from .data_handler import DataHandler
from com.com_lib import update_time_config
from config.conf import timezones
import logging
from .data_handler import DataHandler
from .manufacturing_frame import ManufacturingFrame
logger = logging.getLogger(__name__)

class UIHandler:
    """Requirement: Input validation and SQL logging"""
    def __init__(self):
        pass

    # ================= UI SETUP =================
    def setup_ui(self, app):
        # Sidebar
        app.sidebar = ctk.CTkFrame(app, width=220, corner_radius=0, fg_color="#F2F2F2")
        app.sidebar.grid(row=0, column=0, sticky="nsew")
        app.sidebar.grid_propagate(False)

        ctk.CTkLabel(app.sidebar, text=app.ui["app"]["sidebar_title"],
                     font=("Arial", 16, "bold"), text_color="#333333").pack(pady=(20, 20))

        app.nav_btns = {}
        nav_items = [
            ("mode", app.ui["navigation"]["mode"]),
            ("info", app.ui["navigation"]["info"]),
            ("status", "ECU Status"),
            ("flash", app.ui["navigation"]["flash"]),
            ("logs", app.ui["navigation"]["logs"])
        ]
        for k, t in nav_items:
            btn = ctk.CTkButton(app.sidebar, text=f"  {t}", anchor="w", fg_color="transparent",
                                text_color="black", hover_color="#D1D1D1", font=("Arial", 12),
                                state="normal" if k == "mode" else "disabled", command=lambda x=k: self.show_frame(app, x))
            btn.pack(fill="x", padx=10, pady=2)
            app.nav_btns[k] = btn

        app.right_panel = ctk.CTkFrame(app, fg_color="transparent")
        app.right_panel.grid(row=0, column=1, sticky="nsew")
        app.right_panel.grid_columnconfigure(0, weight=1)
        app.right_panel.grid_rowconfigure(1, weight=1)
        app.right_panel.grid_rowconfigure(2, weight=0)

        app.header_frame = ctk.CTkFrame(app.right_panel, fg_color="transparent")
        app.header_frame.grid(row=0, column=0, sticky="ew", pady=(5, 0))
        app.header_frame.columnconfigure(0, weight=1)
        app.header_frame.columnconfigure(1, weight=0)
        # --- UPDATED: Hardware Health (Left) and Tool Status (Right) ---
        app.health_container = ctk.CTkFrame(app.header_frame, fg_color="transparent")
        app.health_container.grid(row=0, column=0, padx=20, sticky="w")

        app.health_led = ctk.CTkLabel(app.health_container, text="", width=15, height=15, corner_radius=7,
                                       fg_color="#808080")
        app.health_led.pack(side="left", padx=5)
        app.lbl_health_text = ctk.CTkLabel(app.health_container, text="DISCONNECTED", font=("Arial", 11, "bold"),
                                            text_color="grey")
        app.lbl_health_text.pack(side="left")

        app.led_container = ctk.CTkFrame(app.header_frame, fg_color="transparent", width=180, height=26)
        app.led_container.grid(row=0, column=1, padx=(10, 40), sticky="ne")
        app.led_container.pack_propagate(False)
        app.lbl_status_text = ctk.CTkLabel(app.led_container, text=app.ui["status"]["idle"],
                                            font=("Arial", 11, "bold"), text_color="gray", width=140, height=26, anchor="e")
        app.lbl_status_text.pack(side="left", padx=(0, 10))

        app.status_led = ctk.CTkLabel(app.led_container, text="", width=18, height=18, corner_radius=9,
                                       fg_color="#808080")
        app.status_led.pack(side="left", pady=4)
        # --- END UPDATE ---
        # -- Scroll bar
        app.content_container = ctk.CTkFrame(app.right_panel, fg_color="transparent")
        app.content_container.grid(row=1, column=0, sticky="nsew", padx=20, pady=(0, 10))
        app.content_container.grid_rowconfigure(0, weight=1)
        app.content_container.grid_columnconfigure(0, weight=1)

        # Canvas (acts as scroll area)
        app.canvas = tk.Canvas(app.content_container, highlightthickness=0)
        app.canvas.grid(row=0, column=0, sticky="nsew")

        # Vertical Scrollbar
        app.v_scroll = tk.Scrollbar(app.content_container, orient="vertical", command=app.canvas.yview)
        app.v_scroll.grid(row=0, column=1, sticky="ns")

        # Horizontal Scrollbar
        app.h_scroll = tk.Scrollbar(app.content_container, orient="horizontal", command=app.canvas.xview)
        app.h_scroll.grid(row=1, column=0, sticky="ew")

        # Configure canvas scrolling
        app.canvas.configure(yscrollcommand=app.v_scroll.set, xscrollcommand=app.h_scroll.set)

        # Inner frame (THIS replaces content_area)
        app.content_area = ctk.CTkFrame(app.canvas, fg_color="transparent")
        app.content_area.grid_columnconfigure(0, weight=1)

        # Add frame into canvas
        app.canvas_window = app.canvas.create_window((0, 0), window=app.content_area, anchor="nw")

        # Update scroll region dynamically
        def _on_frame_configure(event):
            app.canvas.configure(scrollregion=app.canvas.bbox("all"))

            # Force inner frame width = canvas width (NO extra space)
            canvas_width = app.canvas.winfo_width()
            app.canvas.itemconfig(app.canvas_window, width=canvas_width)

        app.content_area.bind("<Configure>", _on_frame_configure)
        # --- Bindings for scrolling anywhere in the container ---
        app.content_container.bind("<Enter>", lambda e: self.bind_mousewheel(app, e))
        app.content_container.bind("<Leave>", lambda e: self.unbind_mousewheel(app, e))
        app.content_area.bind("<Enter>", lambda e: self.bind_mousewheel(app, e))
        # -- End of Scroll bar
        app.trace_container = ctk.CTkFrame(app.right_panel, fg_color="#F2F2F2", height=150, corner_radius=0,
                                            border_width=1, border_color="#D1D1D1")
        app.trace_container.grid(row=2, column=0, sticky="nsew", padx=20, pady=(10, 20))

        log_header = ctk.CTkFrame(app.trace_container, fg_color="transparent", height=30)
        log_header.pack(fill="x", padx=5, pady=2)
        ctk.CTkLabel(log_header, text=app.ui["trace_log"]["header"], font=("Arial", 10, "bold"),
                     text_color="#444444").pack(side="left", padx=5)
        ctk.CTkButton(log_header, text=app.ui["trace_log"]["clear_button"], width=60, height=20,
                      command=lambda: self.clear_logs(app), **app.BUTTON_STYLE).pack(side="right", padx=10)

        app.trace_box = ctk.CTkTextbox(app.trace_container, height=120, state="disabled", font=("Consolas", 11),
                                        fg_color="white", border_width=1, border_color="#BCBCBC", wrap="none")
        app.trace_box.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        self.create_frames(app)

    def setup_menubar(self, app):
        """ Creates a professional menu bar for screen navigation """
        app.menubar = tk.Menu(app)

        # File Menu
        file_menu = tk.Menu(app.menubar, tearoff=0)
        file_menu.add_command(label="Export Logs", command=lambda: self.export_logs(app))
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=app.on_closing)
        app.menubar.add_cascade(label="File", menu=file_menu)

        # Navigation Menu
        app.nav_menu = tk.Menu(app.menubar, tearoff=0)
        app.nav_menu.add_command(label="1. Flash Mode", command=lambda: self.show_frame(app, "mode"))
        app.nav_menu.add_command(label="2. Project Config", command=lambda: self.show_frame(app, "info"), state="disabled")
        app.nav_menu.add_command(label="3. ECU Status", command=lambda: self.show_frame(app, "status"), state="disabled")
        app.nav_menu.add_command(label="4. Flashing", command=lambda: self.show_frame(app, "flash"), state="disabled")
        app.nav_menu.add_command(label="5. Logs", command=lambda: self.show_frame(app, "logs"), state="disabled")
        app.menubar.add_cascade(label="Screens", menu=app.nav_menu)

        more_menu = tk.Menu(app.menubar, tearoff=0)
        more_menu.add_command(label="Manufacturing", command=lambda: self.show_manufacturing(app))
        app.menubar.add_cascade(label="More", menu=more_menu)

        app.config(menu=app.menubar)


    def show_manufacturing(self, app):
        """Show Manufacturing as a full-page screen."""

        app.last_flash_view = getattr(app, "last_flash_view", "mode")

        # Hide the normal flash-tool layout completely.
        if hasattr(app, "sidebar"):
            app.sidebar.grid_remove()

        if hasattr(app, "right_panel"):
            app.right_panel.grid_remove()

        # manufacturing_frame is initialized as None in FlashToolApp,
        # so getattr(..., None) is required instead of hasattr(...).
        if getattr(app, "manufacturing_frame", None) is None:
            app.manufacturing_frame = ManufacturingFrame(app, app)

        app.manufacturing_frame.grid(
            row=0,
            column=0,
            columnspan=2,
            sticky="nsew"
        )

        app.manufacturing_frame.show_view("new_project")
        app.manufacturing_visible = True

    def close_manufacturing(self, app):
        """Close Manufacturing and restore the normal Flash Mode UI."""

        if getattr(app, "manufacturing_frame", None) is not None:
            app.manufacturing_frame.grid_remove()

        if hasattr(app, "sidebar"):
            app.sidebar.grid(row=0, column=0, sticky="nsew")

        if hasattr(app, "right_panel"):
            app.right_panel.grid(row=0, column=1, sticky="nsew")

        app.manufacturing_visible = False
        self.show_frame(app, getattr(app, "last_flash_view", "mode"))


    def create_frames(self, app):
        # 1. Mode Frame
        app.f_mode = ctk.CTkFrame(app.content_area, fg_color="transparent")
        app.f_mode.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(app.f_mode, text=app.ui["mode_frame"]["title"],
                     font=("Arial", 22, "bold")).pack(pady=(0, 10), anchor="n")
        app.mode_var = tk.StringVar(value=app.vflash_mode)
        app.mode_menu = ctk.CTkOptionMenu(app.f_mode, values=[app.vflash_mode, app.tda4_mode], variable=app.mode_var,
                                           fg_color= "white", button_color="white", button_hover_color="#D1D1D1",
                                           text_color = "black", command=lambda choice: self.on_mode_change(app, choice))
        app.mode_menu.pack(pady=10)

        app.btn_next_mode = ctk.CTkButton(app.f_mode, text="Next", width=100,
                                          command=lambda: self.unlock_workflow(app), **app.BUTTON_STYLE)
        app.btn_next_mode.pack(pady=40)

        # 2. Info Frame
        app.f_info = ctk.CTkFrame(app.content_area, fg_color="transparent")
        app.btn_next_i = ctk.CTkButton(
            app.f_info, text=app.ui["info_frame"]["next_button"], state="disabled",
            command=lambda: self.show_frame(app, "flash"), **app.BUTTON_STYLE
        )
        app.btn_next_i.grid(row=5, column=2, pady=20, sticky="se")

        # 3. ECU Status Frame (new)
        app.f_status = ctk.CTkFrame(app.content_area, fg_color="transparent")
        app.f_status.grid_columnconfigure(0, weight=1)  # center everything in this page

        # ===== Header =====
        title = ctk.CTkLabel(app.f_status, text="ECU Status",
                            font=("Arial", 22, "bold"))
        title.grid(row=0, column=0, pady=(10, 6), sticky="n")

        # Hardware line (under title)
        app.lbl_hw = ctk.CTkLabel(app.f_status, text="Hardware: Not connected",
                                font=("Arial", 14))
        app.lbl_hw.grid(row=1, column=0, pady=(0, 12), sticky="n")

        # ===== Button row under the header (side-by-side) =====
        btn_row = ctk.CTkFrame(app.f_status, fg_color="transparent")
        btn_row.grid(row=2, column=0, pady=(4, 24), sticky="n")
        # btn_row.grid_columnconfigure((0, 1), weight=0)

        app.btn_detect = ctk.CTkButton(
            btn_row,
            text="Detect Hardware",
            width=180,
            height=40,
            command=app.on_click_start_discovery,
            **app.BUTTON_STYLE
        )
        app.btn_detect.grid(row=0, column=0, padx=(0, 16))

        app.btn_get_pkgs = ctk.CTkButton(btn_row, text="Get Software Packages", width=200, height=40, state="disabled",
                                         command=app.on_click_get_packages, **app.BUTTON_STYLE)
        app.btn_get_pkgs.grid(row=0, column=1, padx=(16, 0))

        # ===== Packages section =====
        # ===== MAIN CONTAINER (DEVICE LIST + PACKAGES + TABLE) =====
        app.status_table_container = ctk.CTkFrame(app.f_status, fg_color="transparent")
        app.status_table_container.grid(row=3, column=0, sticky="n", pady=(10, 6))
        app.status_table_container.grid_columnconfigure(0, weight=1)

        # Create labels but keep them hidden until hardware connects
        app.lbl_curr_pkg = ctk.CTkLabel(app.status_table_container, text="Current: —", font=("Arial", 13), anchor="w")
        app.lbl_curr_pkg.is_persistent = True
        app.lbl_curr_pkg.grid(row=50, column=0, sticky="w", pady=(20, 5))
        app.lbl_curr_pkg.grid_remove()

        app.lbl_latest_pkg = ctk.CTkLabel(app.status_table_container, text="Latest: —", font=("Arial", 13), anchor="w")
        app.lbl_latest_pkg.is_persistent = True
        app.lbl_latest_pkg.grid(row=51, column=0, sticky="w", pady=(0, 10))
        app.lbl_latest_pkg.grid_remove()

        # ===== Before / After comparison =====
        # ctk.CTkLabel(self.f_status, text="Version Comparison (Before → After)",
        #             font=("Arial", 16, "bold")).grid(row=6, column=0, sticky="n", pady=(10, 4))
        app.lbl_compare = ctk.CTkLabel(app.status_table_container, text="", font=("Arial", 13), wraplength=600,
                                       justify="left", anchor="w")
        app.lbl_compare.is_persistent = True
        app.lbl_compare.grid(row=52, column=0, sticky="ew", padx=10, pady=(10, 10))
        app.lbl_compare.grid_remove()
        # ===== ECU Status: Current vs Target table =====
        # app.status_table_container = ctk.CTkFrame(app.f_status, fg_color="transparent")
        # app.status_table_container.grid(row=8, column=0, sticky="n", pady=(12, 6))
        # app.status_table_container.grid_columnconfigure(0, weight=1)
        app.status_table = None

        # ===== Bottom Button Bar for ECU Status (Back / Next) =====
        status_btn_row = ctk.CTkFrame(app.f_status, fg_color="transparent")
        status_btn_row.grid(row=4, column=0, sticky="n", pady=(20, 0))
        # status_btn_row.grid_columnconfigure(0, weight=1)

        app.btn_status_back = ctk.CTkButton(status_btn_row, text="Back", width=100,
                                            command=lambda: self.show_frame(app, "info"), **app.BUTTON_STYLE)
        app.btn_status_back.grid(row=0, column=0, padx=(0, 20))

        app.btn_status_next = ctk.CTkButton(status_btn_row, text="Next", width=100,
                                            command=lambda: self.show_frame(app, "flash"), **app.BUTTON_STYLE)
        app.btn_status_next.grid(row=0, column=1, padx=(0, 20))

        #JAN 27 upto here
        # 3. Flash Frame
        # 3. Flash Frame (EXTENSIVELY UPDATED FOR ITEM 7)
        app.f_flash = ctk.CTkFrame(app.content_area, fg_color="transparent")
        app.f_flash.grid_columnconfigure(0, weight=1)

        app.lbl_ecu = ctk.CTkLabel(app.f_flash, text=app.ui["flash_frame"]["ecu_status_pending"],
                                    font=("Arial", 18, "bold"), text_color="#666666")
        app.lbl_ecu.pack(anchor="nw", pady=(0, 5))

        app.table_container = ctk.CTkFrame(app.f_flash, fg_color="transparent", height=1)
        app.table_container.pack(fill="x", pady=(0, 0))
        app.table_container.pack_propagate(False)

        app.flash_controls = ctk.CTkFrame(app.f_flash, fg_color="transparent")
        app.flash_controls.pack(fill="x", pady=10)
        app.flash_controls.grid_columnconfigure(0, weight=2)
        app.flash_controls.grid_columnconfigure(1, weight=0)  # Start button column
        app.flash_controls.grid_columnconfigure(2, weight=1)  # Back button column
        # self.btn_start = ctk.CTkButton(self.f_flash, text=self.ui["flash_frame"]["start_button"], height=45,
        #                                fg_color="#28a745", font=("Arial", 14, "bold"), text_color="white",
        #                                command=self.start_flashing)
        # self.btn_start.pack(pady=10, anchor="n")
        # 1. Start Flash Button (Center)
        app.btn_start = ctk.CTkButton(app.flash_controls, text=app.ui["flash_frame"]["start_button"], height=45,
                                       width=120, fg_color="#28a745", font=("Arial", 14, "bold"), text_color="white",
                                       command=app.start_flashing)
        app.btn_start.grid(row=0, column=1, pady=5, padx=20, sticky="w")

        # 2. Back Button (Right End)
        app.btn_flash_back = ctk.CTkButton(app.flash_controls, text="Back", width=100,
                                            command=lambda: self.show_frame(app, "status"), **app.BUTTON_STYLE)
        app.btn_flash_back.grid(row=0, column=2, padx=(0, 20), sticky="e")
        app.prog = ctk.CTkProgressBar(app.f_flash, width=700, height=20)
        app.prog.set(0)
        app.prog.pack(pady=5)

        app.vflash_metrics_frame = ctk.CTkFrame(app.f_flash, fg_color="transparent")
        # We don't pack it yet; refresh_flash_view will handle that
        app.lbl_perc_vflash = ctk.CTkLabel(app.vflash_metrics_frame, text="0%", font=("Arial", 14, "bold"))
        app.lbl_perc_vflash.pack(pady=5)

        # --- ITEM 7: OTHERS MODE SPECIFIC UI ---
        app.others_metrics_frame = ctk.CTkFrame(app.f_flash, fg_color="transparent", width=750, height=35)
        app.others_metrics_frame.pack(pady=(0, 5))
        app.others_metrics_frame.pack_propagate(False)
        app.others_metrics_frame.columnconfigure(0, weight=0, minsize=80)  # Percentage
        app.others_metrics_frame.columnconfigure(1, weight=1, minsize=520)  # State (Expands)
        app.others_metrics_frame.columnconfigure(2, weight=0, minsize=150)  # Speed

        # 1. Percentage (Column 0 - Left)
        app.lbl_perc = ctk.CTkLabel(app.others_metrics_frame, text="0%", font=("Arial", 11, "bold"), width=80, anchor="w")
        app.lbl_perc.grid(row=0, column=0, sticky="w")
        # self.lbl_perc = ctk.CTkLabel(self.others_metrics_frame, text="0%", font=("Arial", 11), width=80, anchor="w")
        # self.lbl_perc.grid(row=0, column=0, sticky="w")
        # 2. State Machine State (Column 1 - Center)
        # By setting sticky="nsew" and anchor="center", it is physically locked in the middle
        app.lbl_sm_state = ctk.CTkLabel(app.others_metrics_frame, text="IDLE", font=("Arial", 11, "bold"),
                                         text_color="#1F538D", width=520, anchor="center")
        app.lbl_sm_state.grid(row=0, column=1, sticky="nsew")
        # self.lbl_sm_state = ctk.CTkLabel(self.others_metrics_frame, text="IDLE", font=("Arial", 11),
        #                                  text_color="Black", anchor="center")
        # self.lbl_sm_state.pack(expand=True, fill="both")

        # self.lbl_speed = ctk.CTkLabel(self.others_metrics_frame, text="0 KB/s", font=("Arial", 11), width=100, anchor="e")
        # self.lbl_speed.grid(row=0, column=2, sticky="e")
        # 3. Speed (Column 2 - Right)
        app.lbl_speed = ctk.CTkLabel(app.others_metrics_frame, text="0 KB/s", font=("Arial", 11), width=150, anchor="e")
        app.lbl_speed.grid(row=0, column=2, sticky="e")
        # Status Ovals Container
        app.oval_container = ctk.CTkFrame(app.f_flash, fg_color="transparent")
        app.oval_container.pack(pady=10, fill="x")

        app.step_indicators = {}
        steps = [
            ("PRE_PROGRAM", "Pre-Prog"), ("SESSION_SWITCH", "Session Switch"),
            ("SECURITY_UNLOCK", "Security Unlock"), ("ERASE_MEMORY", "Erase Memory"),
            ("REQUEST_DOWNLOAD", "Request Download"), ("TRANSFER_DATA", "Transfer Data"),
            ("TRANSFER_EXIT", "Transfer Exit"), ("ECU_RESET", "ECU Reset"),
            ("POST_PROGRAM", "Post-Prog")
        ]
        for col in range(9):
            app.oval_container.grid_columnconfigure(col, weight=1)
        # Create grid of indicators (3 rows of 3)
        for i, (key, label) in enumerate(steps):
            # Frame for each individual indicator + label
            f = ctk.CTkFrame(app.oval_container, fg_color="transparent")
            f.pack(side="left", padx=5)
            canvas = tk.Canvas(f, width=15, height=15, highlightthickness=0)
            oval = canvas.create_oval(2, 2, 13, 13, fill="grey")
            canvas.pack()
            lbl = ctk.CTkLabel(f, text=label, font=("Arial", 10), text_color="black")
            lbl.pack(side="top")
            app.step_indicators[key] = (canvas, oval)

        # 4. Manufacturing Frame  
        app.f_manufacturing = ctk.CTkFrame(app.content_area, fg_color="transparent")
        app.f_manufacturing.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(app.f_manufacturing,text="Manufacturing Mode",font=("Arial", 22, "bold")).pack(pady=10)
        # Logs Frame (Item Common 1)
        app.f_logs = ctk.CTkFrame(app.content_area, fg_color="transparent")
        ctk.CTkLabel(app.f_logs, text="Logs & Reports", font=("Arial", 20, "bold")).pack(pady=(5, 15))

        log_ctrl_frame = ctk.CTkFrame(app.f_logs, fg_color="transparent")
        log_ctrl_frame.pack(pady=5, fill="x", anchor="w")

        ctk.CTkLabel(log_ctrl_frame, text="Debug Level:", width=100, anchor="w").pack(side="left", padx=5)
        app.log_level_var = tk.StringVar(value="INFO")
        app.log_level_menu = ctk.CTkOptionMenu(log_ctrl_frame, values=["DEBUG", "INFO", "WARNING", "ERROR"],
                                               variable=app.log_level_var,
                                               command=app.update_logging_level,
                                                **app.DROPDOWNBOX_STYLE)
        app.log_level_menu.pack(side="left", padx=10)

        time_frame = ctk.CTkFrame(app.f_logs, fg_color="transparent")
        time_frame.pack(pady=5, fill="x", anchor="w")

        # Time Mode
        ctk.CTkLabel(time_frame, text="Time Mode:", width=100, anchor="w").pack(side="left", padx=5)

        app.time_mode_var = tk.StringVar(value="SYSTEM")

        app.time_mode_menu = ctk.CTkOptionMenu(
            time_frame,
            values=["SYSTEM", "EPOCH"],
            variable=app.time_mode_var,
            fg_color="white", button_color="white", button_hover_color="#D1D1D1", text_color="black",
            command=lambda choice: self.on_time_mode_change(app, choice)
        )
        app.time_mode_menu.pack(side="left", padx=10)

        # Timezone
        app.timezone_label = ctk.CTkLabel(time_frame, text="Timezone:")
        app.timezone_label.pack(side="left", padx=5)

        app.timezone_var = tk.StringVar(value="UTC+0")

        app.timezone_menu = ctk.CTkOptionMenu(
            time_frame,
            values=timezones,
            variable=app.timezone_var,
            fg_color="white", button_color="white", button_hover_color="#D1D1D1", text_color="black",
            command=lambda val: update_time_config(app.time_mode_var.get(), val)
        )
        app.timezone_menu.pack(side="left", padx=10)

        app.timezone_menu.configure(state="disabled")

        ctk.CTkButton(app.f_logs, text=app.ui["logs_frame"]["export_button"], width=140, height=30,
                      command=lambda: self.export_logs(app), **app.BUTTON_STYLE).pack(pady=3)

    def on_time_mode_change(self, app, mode):
        if mode == "SYSTEM":
            app.timezone_menu.configure(state="disabled")
            tzone = 0.0
        else:
            app.timezone_menu.configure(state="normal")
            tzone = app.timezone_var.get()

        update_time_config(mode, tzone)

    # def update_time_config(self, app):
    #     mode = app.time_mode_var.get()
    #
    #     if mode == "SYSTEM":
    #         offset = 0.0
    #     else:
    #         tz = app.timezone_var.get()
    #
    #         # Extract only UTC part
    #         tz = tz.split(" ")[0]  # "UTC+5:30"
    #         tz = tz.replace("UTC", "")  # "+5:30"
    #
    #         if ":" in tz:
    #             h, m = tz.split(":")
    #             offset = float(h) + float(m) / 60
    #         else:
    #             offset = float(tz)
    #
    #     set_time_mode(mode, offset)
    #     logger.info(f"{mode} time selected, Timezone:{app.timezone_var.get() if mode != 'SYSTEM' else 'SYSTEM DEFAULT'}")

    def rebuild_info_inputs(self, app, mode):
        for widget in app.f_info.winfo_children():
            widget.destroy()

        if not hasattr(app, "dynamic_inputs") or not isinstance(getattr(app, "dynamic_inputs"), dict):
            app.dynamic_inputs = {}
        else:
            app.dynamic_inputs.clear()

        app.f_info.grid_columnconfigure(1, weight=1)
        app.f_info.grid_rowconfigure(0, weight=0)
        app.f_info.grid_rowconfigure(5, weight=1, minsize=40)

        ctk.CTkLabel(app.f_info, text=app.ui["info_frame"]["title"], font=("Arial", 20, "bold")).grid(
            row=0, column=0, columnspan=3, pady=(0, 20), sticky="n"
        )
        ctk.CTkLabel(app.f_info, text="", height=10).grid(row=1, column=0, columnspan=3)

        if mode == app.vflash_mode:
            app.btn_next_mode.configure(state="normal")
            app.dynamic_inputs["config_path"] = self.add_row(
                app, app.f_info, app.ui["input_labels"]["load_vflash"], 1, lambda e: self.browse_vflash(e)
            )
            app.dh.load_default_vflash_config(app)

        elif mode == app.tda4_mode:
            app.btn_next_mode.configure(state="normal")
            app.dynamic_inputs["config_path"] = self.add_row(
                app, app.f_info, "Binary File:", 1, lambda e: self.browse_generic(e)
            )
            app.dh.load_default_config(app)

        button_frame = ctk.CTkFrame(app.f_info, fg_color="transparent", height=150)
        button_frame.grid(row=5, column=0, columnspan=3, pady=(5, 40), sticky="ew")
        button_frame.grid_columnconfigure(0, weight=0)
        button_frame.grid_columnconfigure(1, weight=0)
        button_frame.grid_columnconfigure(2, weight=0)
        button_frame.grid_anchor("center")

        app.btn_back = ctk.CTkButton(
            button_frame,
            text="Back",
            width=100,
            height=30,
            command=lambda: self.show_frame(app, "mode"),
            **app.BUTTON_STYLE
        )
        app.btn_back.grid(row=0, column=0, padx=(20, 10), sticky="e")

        app.btn_apply = ctk.CTkButton(
            button_frame,
            text="Apply Settings",
            width=120,
            height=30,
            command=app.handle_apply,
            **app.BUTTON_STYLE
        )
        app.btn_apply.grid(row=0, column=1, padx=10)

        app.btn_next_i = ctk.CTkButton(
            button_frame,
            text=app.ui["info_frame"]["next_button"],
            width=100,
            height=30,
            state="disabled",
            command=lambda: self.show_frame(app, "status"),
            **app.BUTTON_STYLE
        )
        app.btn_next_i.grid(row=0, column=2, padx=(10, 20), sticky="w")

    def browse_dll(self, e):
        p = filedialog.askopenfilename(filetypes=[("DLL", "*.dll")])
        if p: e.delete(0, 'end'); e.insert(0, p)

    def browse_vflash(self, e):
        p = filedialog.askopenfilename(filetypes=[(flash_modes.get("vflash"), "*.vflashpack")])
        if p: e.delete(0, 'end'); e.insert(0, p)

    def browse_generic(self, e):
        p = filedialog.askopenfilename()
        if p:
            e.delete(0, 'end')
            e.insert(0, p)

    def export_logs(self, app_instance):
        fname = f"flashlog_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
        p = filedialog.asksaveasfilename(defaultextension=".txt", initialfile=fname,
                                         filetypes=[("Text", "*.txt"), ("All Files", "*.*")])
        if p:
            with open(p, 'w') as f: f.write("\n".join(app_instance.session_logs))
            messagebox.showinfo("Export", "Logs saved successfully!")

    def clear_logs(self, app_instance):
        app_instance.session_logs = []
        app_instance.trace_box.configure(state="normal")
        app_instance.trace_box.delete("1.0", "end")
        app_instance.trace_box.configure(state="disabled")

    def lock_nav(self, app, state):
        for b in app.nav_btns.values():
            b.configure(state=state)
        app.nav_btns["mode"].configure(state="normal")
        # Sync Menu Bar
        menu_state = "normal" if state == "normal" else "disabled"
        app.nav_menu.entryconfigure("2. Project Config", state=menu_state)
        #JAN 27
        app.nav_menu.entryconfigure("3. ECU Status", state=menu_state)
        app.nav_menu.entryconfigure("4. Flashing", state=menu_state)
        app.nav_menu.entryconfigure("5. Logs", state=menu_state)

    def unlock_workflow(self, app):
        if app.mode_var.get() == app.vflash_mode or app.mode_var.get() == app.tda4_mode:
            self.lock_nav(app, "normal")
            self.show_frame(app, "info")
            app.nav_btns["mode"].configure(state="normal")
            app.write_log("Workflow unlocked", "INFO")

    def set_tool_status(self, app, state):
        colors = {"IDLE": "#808080", "RUNNING": "#28a745", "ERROR": "#dc3545", "SUCCESS": "#4A9FD8"}
        app.status_led.configure(fg_color=colors.get(state, "#808080"))
        app.lbl_status_text.configure(text=app.ui["status"].get(state.lower(), app.ui["status"]["idle"]))

    def add_row(self, app, parent_frame, label, row, cmd):
        ctk.CTkLabel(parent_frame, text=label).grid(row=row, column=0, padx=10, sticky="e")
        e = ctk.CTkEntry(parent_frame, width=500)  # date-20
        e.grid(row=row, column=1, padx=5, pady=8, sticky="ew")
        if cmd:
            ctk.CTkButton(parent_frame, text=app.ui["browse_buttons"]["browse"], width=90,
                          command=lambda: cmd(e), **app.BUTTON_STYLE).grid(row=row, column=2, padx=10)
        return e

    def refresh_flash_view(self, app):
        """
        Ensure Flashing screen always shows the expected default layout and states.
        Call this every time we enter the 'flash' screen.
        """
        if app.mode_var.get() == app.tda4_mode:
            # Show Others UI
            app.others_metrics_frame.pack(pady=(0, 5))
            app.oval_container.pack(pady=10, fill="x")
            # Hide vFlash UI
            app.vflash_metrics_frame.pack_forget()
        else:
            # Show vFlash UI (Only percentage)
            app.vflash_metrics_frame.pack(pady=10)
            # Hide Others UI
            app.others_metrics_frame.pack_forget()
            app.oval_container.pack_forget()

        # If settings not applied yet → show the "Configuration Pending" layout (like your screenshot)
        if not app.settings_applied:
            app.lbl_ecu.configure(
                text="Status: Configuration Pending",
                text_color="#666666",
                font=("Arial", 18, "bold")
            )
            # Keep Start disabled until Apply Settings succeeds
            app.btn_start.configure(
                state="disabled",
                text=app.ui["flash_frame"]["start_button"],
                fg_color="#28a745"
            )
            # Reset progress visuals
            app.prog.set(0)
            if app.mode_var.get() == app.tda4_mode:
                app.lbl_perc.configure(text="0%")
            elif app.mode_var.get() == app.vflash_mode:
                app.lbl_perc_vflash.configure(text="0%")
            return

        # When settings are applied, show the target ECU (you already set this in handle_apply)
        # and enable the Start button
        current_title = app.lbl_ecu.cget("text")
        if not current_title or "Target ECU:" not in current_title:
            # Fallback if nothing was set in handle_apply
            app.lbl_ecu.configure(
                text="Target ECU: —",
                text_color="black",
                font=("Arial", 18, "bold")
            )

        app.btn_start.configure(
            state="normal",
            text=app.ui["flash_frame"]["start_button"],
            fg_color="#28a745"
        )
        app.prog.set(0)
        if app.mode_var.get() == app.tda4_mode:
            app.lbl_perc.configure(text="0%")
        elif app.mode_var.get() == app.vflash_mode:
            app.lbl_perc_vflash.configure(text="0%")

    def update_step_ovals(self, app, current_state):
        """Helper to manage oval colors based on SM state (Item 7)."""
        mapping = {
            "PRE_PROGRAM": ["PRE_PROGRAM"],
            "SESSION_SWITCH": ["SESSION_SWITCH"],
            "SECURITY_KEY": ["SECURITY_UNLOCK"],  # Only turns green after Key (Seed is implied)
            "ERASE_COMPLETE": ["ERASE_MEMORY"],  # Only turns green after Complete
            "REQUEST_DOWNLOAD": ["REQUEST_DOWNLOAD"],
            "TRANSFER_DATA": ["TRANSFER_DATA"],
            "TRANSFER_EXIT": ["TRANSFER_EXIT"],
            "ECU_RESET": ["ECU_RESET"],
            "POST_PROGRAM": ["POST_PROGRAM"]
        }
        if current_state in mapping:
            for key in mapping[current_state]:
                if key in app.step_indicators:
                    canvas, oval = app.step_indicators[key]
                    canvas.itemconfig(oval, fill="#2ECC71")

    def format_target_table(self, app, data):
        # Clear previous table if exists
        for child in app.table_container.winfo_children():
            child.destroy()

        # Expand the container to fit the table
        app.table_container.configure(height=120)
        app.table_container.pack_configure(pady=(10, 20))

        value = [["ECU Attribute", "New", "Current"]]
        value.append(["SoftwareVersion", data.get('cs_version', 'NA'), 'NA'])
        value.append(
            ["Files", '\n'.join(f['file'] for f in data.get('flash_files', [])) if data.get('flash_files') else 'NA',
             'NA'])
        # Create scrollable frame
        scrollable_frame = ctk.CTkScrollableFrame(master=app.table_container, width=600, height=100)
        scrollable_frame.pack(fill="both", expand=True)

        app.table = CTkTable(master=scrollable_frame, values=value, corner_radius=0, fg_color="#D1D1D1", padx=1, pady=1,
                             colors=["#FFFFFF", "#F9F9F9"], header_color="#E0E0E0", text_color="black",
                             font=("Arial", 12))
        app.table.pack(fill="both", expand=True)
        app.table.edit_row(0, font=("Arial", 12, "bold"))

    def show_frame(self, app, name):
        """Show the selected normal flash-tool frame."""

        if getattr(app, "manufacturing_visible", False):
            if getattr(app, "manufacturing_frame", None) is not None:
                app.manufacturing_frame.grid_remove()

            if hasattr(app, "sidebar"):
                app.sidebar.grid(row=0, column=0, sticky="nsew")

            if hasattr(app, "right_panel"):
                app.right_panel.grid(row=0, column=1, sticky="nsew")

            app.manufacturing_visible = False

        if app.mode_var.get() not in [app.vflash_mode, app.tda4_mode] and name != "mode":
            return

        if hasattr(app, "engine") and app.engine and getattr(app.engine, "is_flashing", False):
            return

        for attr in ["f_mode", "f_info", "f_status", "f_flash", "f_logs"]:
            frame = getattr(app, attr, None)
            if frame:
                frame.grid_forget()

        if name == "logs":
            app.right_panel.grid_rowconfigure(1, weight=0)
            app.right_panel.grid_rowconfigure(2, weight=1)
            app.trace_container.grid_configure(pady=(0, 20), sticky="nsew")
        else:
            app.right_panel.grid_rowconfigure(1, weight=1)
            app.right_panel.grid_rowconfigure(2, weight=0)
            app.trace_container.grid_configure(pady=(10, 20), sticky="nsew")

        for k, b in app.nav_btns.items():
            b.configure(
                fg_color="#BFBFBF" if k == name else "transparent",
                font=("Arial", 12, "bold" if k == name else "normal")
            )

        if name == "status":
            if not app.app_state.get("ecu_id"):
                app.app_state["hardware_connected"] = False

        app.render_device_list()
        app.refresh_status_view()

        if name == "flash":
            self.refresh_flash_view(app)

        frame = getattr(app, f"f_{name}", None)
        if frame:
            frame.grid(row=0, column=0, sticky="n", padx=20, pady=(0, 10))

        app.last_flash_view = name

    def on_mode_change(self, app, choice):
        # Prevent mode change if currently busy
        if hasattr(app, 'engine') and app.engine and getattr(app.engine, "is_flashing", False):
            messagebox.showwarning("Busy", "Cannot change mode while a flash is in progress.")
            # Revert selection (logic depends on widget implementation)
            return

        # Clean up the previous engine instance before creating a new one
        if hasattr(app, 'engine') and app.engine is not None:

            # Todo: handle if engine is sm and mode! = tda4 then call the cleanup of sm and viceversa
            if app.engine.__class__.__name__ == 'StateMachine':
                enable_uds_doip_logging(run_log_dir)
                if app.mode_var.get() == app.vflash_mode:
                    app.engine.cleanup()
                    app.lbl_sm_state.configure(text="IDLE")
            elif app.engine.__class__.__name__ == 'FlashingEngine':
                enable_vflash_logging(run_log_dir)
                if app.mode_var.get() == app.tda4_mode:
                    app.engine.cleanup(delinkdll=True)

        if app.mode_var.get() == app.tda4_mode:
            enable_uds_doip_logging(run_log_dir)
        elif app.mode_var.get() == app.vflash_mode:
            enable_vflash_logging(run_log_dir)

        # Reset App State
        app.app_state.update({
            "hardware_connected": False,
            "ecu_id": None,
            "discovered_devices": [],
            "packages_loaded": False,
            "current_packages": None,
            "latest_package": None,
            "last_flash_before": None,
            "last_flash_after": None
        })
        # Reset UI Indicators
        app.health_led.configure(fg_color="#808080")
        app.lbl_health_text.configure(text="DISCONNECTED")
        try:
            app.engine = DataHandler.create_engine(choice, app.engine_data, is_cli=False)
            if app.engine and hasattr(app.engine, 'sm_config'):
                app.engine.sm_config["timeout"] = app.engine_data.get("timeout_ms", 500000)
        except Exception as e:
            app.write_log(f"Failed to load engine {choice}: {e}", "ERROR")
            app.engine = None

        app.settings_applied = False
        app.btn_next_i.configure(state="disabled")
        self.set_tool_status(app, "IDLE")
        self.show_frame(app, "mode")
        self.rebuild_info_inputs(app, choice)

    def safe_uiwidget_update(self, app, widget_attr, **kwargs):
        """Safely updates a widget property only if it still exists."""
        try:
            widget = getattr(app, widget_attr, None)
            if widget and widget.winfo_exists():
                widget.configure(**kwargs)
        except (tk.TclError, AttributeError):
            # Widget was destroyed or doesn't exist; ignore safely
            pass

    def safe_grid_action(self, app, attr_name, action="grid"):
        """Safely grids or removes a widget by attribute name."""
        try:
            widget = getattr(app, attr_name, None)
            if widget and widget.winfo_exists():
                if action == "grid":
                    widget.grid()
                else:
                    widget.grid_remove()
        except (tk.TclError, AttributeError):
            pass

    def _smooth_scroll(self, app, event):
        """Handles smooth scrolling for both axes and both OS types."""
        # 1. Determine direction (Vertical vs Horizontal)
        # Check if Shift key is pressed (state & 0x1 for Windows/Linux)
        is_shift_pressed = (event.state & 0x1) or (event.state & 0x0001)

        # 2. Determine scroll amount
        if event.num == 4 or event.delta > 0:  # Scroll Up / Left
            delta = -120
        elif event.num == 5 or event.delta < 0:  # Scroll Down / Right
            delta = 120
        else:
            return

        steps = 8  # Fewer steps for a snappier feel
        step_size = (delta / 120) * 2

        def perform_step(count):
            if count < steps:
                if is_shift_pressed:
                    # Scroll Horizontally
                    app.canvas.xview_scroll(int(step_size), "units")
                else:
                    # Scroll Vertically
                    app.canvas.yview_scroll(int(step_size), "units")

                app.after(10, lambda: perform_step(count + 1))

        perform_step(0)

    def bind_mousewheel(self, app, event):
        # Windows & MacOS
        app.canvas.bind_all("<MouseWheel>", lambda e: self._smooth_scroll(app, e))
        # Linux (Ubuntu)
        app.canvas.bind_all("<Button-4>", lambda e: self._smooth_scroll(app, e))
        app.canvas.bind_all("<Button-5>", lambda e: self._smooth_scroll(app, e))

    def unbind_mousewheel(self, app, event):
        app.canvas.unbind_all("<MouseWheel>")
        app.canvas.unbind_all("<Button-4>")
        app.canvas.unbind_all("<Button-5>")

    def hash_config(self, app):
        """Create a stable signature of the software configuration that affects flashing."""
        try:
            config_data = {
                "file": app.dynamic_inputs.get("config_path").get()
                if app.dynamic_inputs.get("config_path")
                else "",
                "ecu": app.app_state.get("ecu_id"),
                "mode": app.mode_var.get()
            }
            return json.dumps(config_data, sort_keys=True)
        except Exception:
            return "DEFAULT"

    def ensure_packages_fresh(self, app):
        """
        Make sure app_state has current and latest packages.
        If engine APIs exist, read them; otherwise keep what's already there.
        """
        # If we already have both, nothing to do
        if app.app_state.get("current_packages") and app.app_state.get("latest_package"):
            return

        curr = app.app_state.get("current_packages")
        latest = app.app_state.get("latest_package")

        try:
            if not curr and hasattr(app.engine, "get_current_versions"):
                curr = app.engine.get_current_versions()
            if not latest and hasattr(app.engine, "get_latest_versions"):
                latest = app.engine.get_latest_versions()
        except Exception as e:
            app.write_log(f"Package refresh error: {e}", "ERROR")

        # UI-only demo fallback if still missing
        if not curr:
            curr = {"Bootloader": "BL 1.00", "Application": "APP 2.05", "Calibration": "CAL 2024.10"}
        if not latest:
            latest = {"Bootloader": "BL 1.00", "Application": "APP 2.12", "Calibration": "CAL 2025.01"}

        app.app_state["current_packages"] = curr
        app.app_state["latest_package"] = latest

    def versions_to_text(self, d):
        # if not d:
        #     return "—"
        # return "; ".join(f"{k}: {v}" for k, v in d.items())
        if not d:
            return "—"

        cleaned = []
        for k, v in d.items():
            v = str(v).strip()

            # MODIFIED: remove unwanted leading characters
            v = v.lstrip("-_ ")

            cleaned.append(f"{k}: {v}")

        return "; ".join(cleaned)

    def dict_to_rows(self, params, target, current):
        """Helper to convert dicts to rows by parameter order."""
        rows = []
        for k in params:
            tv = target.get(k) if target else None
            cv = current.get(k) if current else None
            rows.append([k, tv if tv is not None else "—", cv if cv is not None else "—"])
        return rows

    def equal_versions(self, a, b):
        """Order-insensitive compare of version dicts."""
        return json.dumps(a or {}, sort_keys=True) == json.dumps(b or {}, sort_keys=True)

    def update_timer(self, app):
        if app.winfo_exists() and app.session_start_time and getattr(app.engine, "is_flashing", False):
            elapsed = time.time() - app.session_start_time
            mins, secs = divmod(int(elapsed), 60)
            # self.lbl_timer.configure(text=f"Session Time: {mins:02d}:{secs:02d}")
            app._timer_after_id = app.after(1000, lambda: self.update_timer(app))

