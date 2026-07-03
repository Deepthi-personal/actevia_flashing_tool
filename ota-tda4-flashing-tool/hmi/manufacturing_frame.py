import os
import customtkinter as ctk
from tkinter import filedialog, messagebox
from datetime import datetime
from .backend_operations import ManufacturingBackend  # Import the backend


class ManufacturingFrame(ctk.CTkFrame):
    """Full-page Manufacturing UI opened from More -> Manufacturing."""

    def __init__(self, parent, app=None):
        super().__init__(parent, fg_color="#F2F2F2")
        self.app = app
        self.selected_project_path = ""
        self.project_applied = False
        self._opened_once = False
        self.current_step = None
        self.processing_active = False
        self.board_connected = False  # Initially not connected
        self.board_ip = ""  # Will be set after connection
        self.current_operation_index = 0
        self.auto_execution_running = False
        self.ssh_client = None

        # Project selection saved paths
        self.project_folder = ""
        self.selected_images = {}
        self.flash_image_path = ""
        self.boot_image_path = ""
        self.single_image_path = ""
        self.custom_image_path = ""
        self.emmc_image_path = ""
        self.flash_saved = False
        self.boot_saved = False
        self.single_saved = False
        self.custom_saved = False
        self.emmc_saved = False

        # Initialize backend with log callback
        self.backend = ManufacturingBackend(self.add_log)

        self.grid_columnconfigure(0, weight=0)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._build_ui()
        self.sync_app_logs(reset=True)

    def _build_ui(self):
        # ================= LEFT SIDEBAR =================
        sidebar = ctk.CTkFrame(self, width=240, corner_radius=0, fg_color="#F2F2F2")
        sidebar.grid(row=0, column=0, sticky="nsew")
        sidebar.grid_propagate(False)
        sidebar.grid_rowconfigure(12, weight=1)

        ctk.CTkLabel(
            sidebar,
            text="Manufacturing",
            font=("Arial", 18, "bold"),
            text_color="#222222",
            anchor="w"
        ).grid(row=0, column=0, sticky="ew", padx=32, pady=(38, 34))

        # Project Selection Button
        self.project_selection_btn = ctk.CTkButton(
            sidebar,
            text="Project Selection",
            anchor="w",
            height=42,
            corner_radius=6,
            fg_color="#4A9FD8",
            hover_color="#3A8FC8",
            text_color="white",
            font=("Arial", 13, "bold"),
            command=lambda: self.show_step("project_selection")
        )
        self.project_selection_btn.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 8))

        # Connect to Board Button
        self.connect_board_btn = ctk.CTkButton(
            sidebar,
            text="Connect to Board",
            anchor="w",
            height=42,
            corner_radius=6,
            fg_color="#BFBFBF",
            hover_color="#D1D1D1",
            text_color="black",
            font=("Arial", 13, "bold"),
            command=lambda: self.show_step("connect_board")
        )
        self.connect_board_btn.grid(row=2, column=0, sticky="ew", padx=12, pady=(0, 8))

        # Step buttons
        self.step_buttons = []
        step_names = ["Step 1: Setup", "Step 2: Configuration", "Step 3: Parameters",
                      "Step 4: Validation", "Step 5: Processing", "Step 6: Complete"]

        for i, step_name in enumerate(step_names, start=3):
            btn = ctk.CTkButton(
                sidebar,
                text=step_name,
                anchor="w",
                height=38,
                corner_radius=6,
                fg_color="#BFBFBF",
                hover_color="#D1D1D1",
                text_color="black",
                font=("Arial", 12),
                command=lambda step=i-2: self.show_step(f"step_{step}"),
                state="normal"
            )
            btn.grid(row=i, column=0, sticky="ew", padx=12, pady=(0, 4))
            self.step_buttons.append(btn)

        # Sidebar Status
        self.sidebar_status = ctk.CTkLabel(
            sidebar,
            text="🔴 Board: Not Connected",
            font=("Arial", 13),
            text_color="#E74C3C",
            anchor="w"
        )
        self.sidebar_status.grid(row=13, column=0, sticky="ew", padx=32, pady=(0, 22))

        # ================= RIGHT PAGE =================
        self.page = ctk.CTkFrame(self, fg_color="#F2F2F2", corner_radius=0)
        self.page.grid(row=0, column=1, sticky="nsew")
        self.page.grid_columnconfigure(0, weight=1)
        self.page.grid_rowconfigure(0, weight=0)  # Header
        self.page.grid_rowconfigure(1, weight=1)  # Main content
        self.page.grid_rowconfigure(2, weight=0)  # Status bar

        # Header
        header = ctk.CTkFrame(self.page, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=28, pady=(36, 8))
        header.grid_columnconfigure(0, weight=1)

        self.header_label = ctk.CTkLabel(
            header,
            text="Manufacturing",
            font=("Arial", 22, "bold"),
            text_color="black"
        )
        self.header_label.grid(row=0, column=0, sticky="n")

        # ================= MAIN CONTENT AREA =================
        main_content = ctk.CTkFrame(self.page, fg_color="transparent")
        main_content.grid(row=1, column=0, sticky="nsew", padx=28, pady=(0, 8))
        main_content.grid_columnconfigure(0, weight=1)
        main_content.grid_rowconfigure(0, weight=1)  # Content area
        main_content.grid_rowconfigure(1, weight=0)  # Trace logs (fixed height)

        # ================= SCROLLABLE CONTENT AREA =================
        self.scrollable_frame = ctk.CTkScrollableFrame(
            main_content,
            fg_color="transparent",
            corner_radius=0
        )
        self.scrollable_frame.grid(row=0, column=0, sticky="nsew")
        self.scrollable_frame.grid_columnconfigure(0, weight=1)
        self.scrollable_frame.grid_rowconfigure(0, weight=1)

        # Content container inside scrollable area
        self.content = ctk.CTkFrame(self.scrollable_frame, fg_color="transparent")
        self.content.grid(row=0, column=0, sticky="nsew")
        self.content.grid_columnconfigure(0, weight=1)
        self.content.grid_rowconfigure(0, weight=1)

        # ================= TRACE LOGS WINDOW (FIXED HEIGHT) =================
        self.log_box = ctk.CTkFrame(
            main_content,
            fg_color="#F2F2F2",
            corner_radius=0,
            border_width=1,
            border_color="#D1D1D1",
            height=180
        )
        self.log_box.grid(row=1, column=0, sticky="nsew", pady=(8, 0))
        self.log_box.grid_columnconfigure(0, weight=1)
        self.log_box.grid_rowconfigure(1, weight=1)
        self.log_box.grid_propagate(False)

        log_header = ctk.CTkFrame(self.log_box, fg_color="transparent", height=30)
        log_header.grid(row=0, column=0, sticky="ew", padx=14, pady=(8, 4))
        log_header.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            log_header,
            text="TRACE LOGS",
            font=("Arial", 10, "bold"),
            text_color="#444444"
        ).grid(row=0, column=0, sticky="w")

        clear_btn = ctk.CTkButton(
            log_header,
            text="Clear Logs",
            width=100,
            height=30,
            fg_color="#4A9FD8",
            hover_color="#3A8FC8",
            text_color="white",
            font=("Arial", 12, "bold"),
            command=self.clear_logs
        )
        clear_btn.grid(row=0, column=1, sticky="e")

        self.log_text = ctk.CTkTextbox(
            self.log_box,
            height=120,
            fg_color="white",
            text_color="black",
            border_width=1,
            border_color="#BCBCBC",
            font=("Consolas", 11),
            wrap="none"
        )
        self.log_text.grid(row=1, column=0, sticky="nsew", padx=14, pady=(0, 12))
        self.log_text.configure(state="disabled")

        # ================= BOTTOM STATUS =================
        self.status_label = ctk.CTkLabel(
            self.page,
            text="Ready        Project: Not Selected        Mode: Manufacturing        User: debian        Board: Not Connected",
            fg_color="#F2F2F2",
            text_color="black",
            anchor="w",
            height=28,
            font=("Arial", 13)
        )
        self.status_label.grid(row=2, column=0, sticky="ew", padx=28, pady=(0, 4))

        # Show initial view
        self.show_step("project_selection")

    def clear_content(self):
        """Clear all widgets from content area except log box"""
        for widget in self.content.winfo_children():
            widget.destroy()

    def set_operation_button_idle(self, btn):
        """Default operation button style: white until operation is run."""
        btn.configure(
            fg_color="#FFFFFF",
            hover_color="#F2F2F2",
            text_color="black",
            border_width=1,
            border_color="#9CA3AF"
        )

    def set_operation_button_success(self, btn):
        """Turn operation button green after success."""
        btn.configure(
            fg_color="#2ECC71",
            hover_color="#27AE60",
            text_color="white",
            border_width=1,
            border_color="#27AE60"
        )
        current_text = btn.cget("text")
        if "✅" not in current_text:
            btn.configure(text=f"✅ {current_text}")

    def set_operation_button_error(self, btn):
        """Turn operation button red after failure/crash."""
        btn.configure(
            fg_color="#E74C3C",
            hover_color="#C0392B",
            text_color="white",
            border_width=1,
            border_color="#C0392B"
        )
        current_text = btn.cget("text")
        if "❌" not in current_text:
            btn.configure(text=f"❌ {current_text}")

    def run_operation_with_status(self, operation_func, btn):
        """Run operation and change button color based on result."""
        if not self.board_connected:
            messagebox.showwarning("Not Connected", "Please connect to the board first.")
            return False
            
        try:
            result = operation_func()
            if result is False:
                self.set_operation_button_error(btn)
                return False
            self.set_operation_button_success(btn)
            return True
        except Exception as e:
            self.add_log(f"Operation failed/crashed: {str(e)}", "ERROR")
            self.set_operation_button_error(btn)
            messagebox.showerror("Operation Failed", str(e))
            return False

    def show_step(self, step_name):
        """Display the appropriate step view in the right panel"""
        self.clear_content()
        self.current_step = step_name

        # Reset button colors
        self.project_selection_btn.configure(fg_color="#BFBFBF", hover_color="#D1D1D1", text_color="black")
        self.connect_board_btn.configure(fg_color="#BFBFBF", hover_color="#D1D1D1", text_color="black")
        for btn in self.step_buttons:
            btn.configure(fg_color="#BFBFBF", hover_color="#D1D1D1", text_color="black")

        # Highlight the active button
        if step_name == "project_selection":
            self.project_selection_btn.configure(fg_color="#4A9FD8", hover_color="#3A8FC8", text_color="white")
            self.show_project_selection()
            self.header_label.configure(text="Project Selection")
        elif step_name == "connect_board":
            self.connect_board_btn.configure(fg_color="#4A9FD8", hover_color="#3A8FC8", text_color="white")
            self.show_connect_board()
            self.header_label.configure(text="Connect to Board")
        elif step_name.startswith("step_"):
            idx = int(step_name.split("_")[1]) - 1
            if 0 <= idx < len(self.step_buttons):
                self.step_buttons[idx].configure(fg_color="#4A9FD8", hover_color="#3A8FC8", text_color="white")
            
            if step_name == "step_1":
                self.show_step1_setup()
                self.header_label.configure(text="Step 1: Setup")
            elif step_name == "step_2":
                self.show_step2_configuration()
                self.header_label.configure(text="Step 2: Configuration")
            elif step_name == "step_3":
                self.show_step3_parameters()
                self.header_label.configure(text="Step 3: Parameters")
            elif step_name == "step_4":
                self.show_step4_validation()
                self.header_label.configure(text="Step 4: Validation")
            elif step_name == "step_5":
                self.show_step5_processing()
                self.header_label.configure(text="Step 5: Processing")
            elif step_name == "step_6":
                self.show_step6_complete()
                self.header_label.configure(text="Step 6: Complete")

        self.add_log(f"Navigated to {step_name}", "INFO")

    # ================= CONNECT TO BOARD STEP =================
    def show_connect_board(self):
        """Display connection panel with IP selection and Connect button."""
        frame = ctk.CTkFrame(self.content, fg_color="transparent")
        frame.pack(fill="both", expand=True, pady=(20, 0))
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(0, weight=0)
        frame.grid_rowconfigure(1, weight=1)
        frame.grid_rowconfigure(2, weight=0)

        ctk.CTkLabel(
            frame,
            text="Connect to Board",
            font=("Arial", 22, "bold"),
            text_color="black"
        ).grid(row=0, column=0, sticky="n", pady=(0, 20))

        # Connection form
        form = ctk.CTkFrame(frame, fg_color="transparent")
        form.grid(row=1, column=0, sticky="n", pady=10)

        # IP Selection
        ctk.CTkLabel(form, text="Select Board IP:", font=("Arial", 14), text_color="black").grid(row=0, column=0, sticky="w", pady=(0, 5))

        self.board_ip_var = ctk.StringVar(value="192.168.1.50")
        ip_frame = ctk.CTkFrame(form, fg_color="transparent")
        ip_frame.grid(row=1, column=0, sticky="w", pady=(0, 10))
        ctk.CTkRadioButton(ip_frame, text="192.168.1.50", variable=self.board_ip_var, value="192.168.1.50").pack(side="left", padx=5)
        ctk.CTkRadioButton(ip_frame, text="192.168.1.100", variable=self.board_ip_var, value="192.168.1.100").pack(side="left", padx=5)

        # Connection info
        ctk.CTkLabel(
            form,
            text="Using credentials: debian / pass123",
            font=("Arial", 12),
            text_color="#666666"
        ).grid(row=2, column=0, sticky="w", pady=(0, 10))

        # Connect button
        self.connect_btn = ctk.CTkButton(
            form,
            text="Connect",
            width=150,
            height=40,
            fg_color="#2ECC71",
            hover_color="#27AE60",
            text_color="white",
            font=("Arial", 14, "bold"),
            command=self.connect_to_board
        )
        self.connect_btn.grid(row=3, column=0, pady=10)

        # Status / Auto Execute area
        self.connection_status = ctk.CTkLabel(form, text="", font=("Arial", 13), text_color="#2ECC71")
        self.connection_status.grid(row=4, column=0, pady=5)

        self.auto_execute_btn = ctk.CTkButton(
            form,
            text="▶ Auto Execute All Steps",
            width=250,
            height=40,
            fg_color="#4A9FD8",
            hover_color="#3A8FC8",
            text_color="white",
            font=("Arial", 14, "bold"),
            command=self.auto_execute_all_steps,
            state="disabled"
        )
        self.auto_execute_btn.grid(row=5, column=0, pady=10)

        # If already connected, show status and enable auto execute
        if self.board_connected:
            self.connection_status.configure(text=f"✅ Connected to {self.board_ip}", text_color="#2ECC71")
            self.connect_btn.configure(state="disabled", text="Connected")
            self.auto_execute_btn.configure(state="normal")
            self.sidebar_status.configure(text=f"🟢 Board: {self.board_ip}", text_color="#2ECC71")

        # Navigation buttons
        nav_frame = ctk.CTkFrame(frame, fg_color="transparent")
        nav_frame.grid(row=2, column=0, sticky="ew", pady=(30, 0))
        
        ctk.CTkButton(
            nav_frame,
            text="← Back to Project Selection",
            width=150,
            height=32,
            fg_color="#4A9FD8",
            hover_color="#3A8FC8",
            text_color="white",
            font=("Arial", 12, "bold"),
            command=lambda: self.show_step("project_selection")
        ).pack(side="left", padx=5)
        
        ctk.CTkButton(
            nav_frame,
            text="Next → Step 1",
            width=110,
            height=32,
            fg_color="#4A9FD8",
            hover_color="#3A8FC8",
            text_color="white",
            font=("Arial", 12, "bold"),
            command=lambda: self.show_step("step_1")
        ).pack(side="right", padx=5)

    def connect_to_board(self):
        """Attempt SSH connection using default credentials."""
        ip = self.board_ip_var.get()

        self.add_log(f"Attempting to connect to debian@{ip}...", "INFO")
        self.status_label.configure(text=f"⏳ Connecting to {ip}...")
        self.connect_btn.configure(state="disabled", text="Connecting...")
        self.update_idletasks()

        # Use backend's test_ssh_connection
        success, ssh_client, error = self.backend.test_ssh_connection(ip)

        if success:
            self.board_connected = True
            self.board_ip = ip
            self.ssh_client = ssh_client
            self.connection_status.configure(text=f"✅ Connected to {ip}", text_color="#2ECC71")
            self.connect_btn.configure(state="disabled", text="Connected")
            self.auto_execute_btn.configure(state="normal")
            self.sidebar_status.configure(text=f"🟢 Board: {ip}", text_color="#2ECC71")
            self.status_label.configure(text=f"✅ Board {ip} connected")
            self.add_log(f"✅ Successfully connected to {ip}", "SUCCESS")
            messagebox.showinfo("Connection Success", f"Connected to {ip} successfully!")
        else:
            self.board_connected = False
            self.board_ip = ""
            self.ssh_client = None
            self.connection_status.configure(text=f"❌ Connection failed: {error}", text_color="#E74C3C")
            self.connect_btn.configure(state="normal", text="Connect")
            self.auto_execute_btn.configure(state="disabled")
            self.sidebar_status.configure(text="🔴 Board: Not Connected", text_color="#E74C3C")
            self.status_label.configure(text=f"❌ Connection failed: {error}")
            self.add_log(f"❌ Connection failed: {error}", "ERROR")
            messagebox.showerror("Connection Failed", f"Could not connect to {ip}:\n{error}")

    # ================= AUTO EXECUTION ENGINE =================
    
    def auto_execute_all_steps(self):
        """Auto execute all steps from Step 1 to Step 6"""
        if self.auto_execution_running:
            return
        if not self.board_connected:
            messagebox.showwarning("Board Not Connected", "Please connect to a board first.")
            return

        self.auto_execution_running = True
        self.auto_execute_btn.configure(state="disabled", text="Running...")
        self.add_log("="*60, "INFO")
        self.add_log("🚀 STARTING AUTO EXECUTION OF ALL STEPS", "INFO")
        self.add_log("="*60, "INFO")
        
        # Start from Step 1
        self.show_step("step_1")
        self.after(500, self.execute_step1_operations)

    def execute_step1_operations(self, index=0):
        """Execute Step 1 operations one by one with highlighting"""
        if index >= len(self.operation_buttons):
            # Step 1 complete
            self.add_log("="*60, "SUCCESS")
            self.add_log("✅ STEP 1 COMPLETED SUCCESSFULLY!", "SUCCESS")
            self.add_log("="*60, "SUCCESS")
            self.status_label.configure(text="✅ Step 1 completed - Moving to Step 2...")
            
            # Highlight Step 1 button as completed
            if len(self.step_buttons) > 0:
                self.step_buttons[0].configure(fg_color="#2ECC71", hover_color="#27AE60", text_color="white")
            
            # Move to Step 2
            self.after(1500, self.execute_step2_operations)
            return
        
        btn = self.operation_buttons[index]
        op_name = btn.cget('text')
        
        # Highlight as running (orange)
        btn.configure(fg_color="#F39C12", hover_color="#E67E22", text_color="white")
        self.add_log(f"▶ [{index+1}/{len(self.operation_buttons)}] Executing: {op_name}", "INFO")
        self.status_label.configure(text=f"⏳ {op_name}...")
        self.update_idletasks()
        
        # Execute the command
        try:
            if not self.board_connected:
                raise Exception("Board not connected")
                
            self.operation_commands[index]()
            
            # Mark as completed (green)
            btn.configure(fg_color="#2ECC71", hover_color="#27AE60", text_color="white")
            current_text = btn.cget('text')
            if "✅" not in current_text:
                btn.configure(text=f"✅ {current_text}")
            
            self.add_log(f"✅ {op_name} completed successfully", "SUCCESS")
            self.status_label.configure(text=f"✅ {op_name} completed")
            
        except Exception as e:
            self.add_log(f"❌ Error executing {op_name}: {str(e)}", "ERROR")
            self.set_operation_button_error(btn)
            self.auto_execution_running = False
            self.auto_execute_btn.configure(state="normal", text="▶ Auto Execute All Steps")
            return
        
        # Wait before next operation
        self.after(500, lambda: self.execute_step1_operations(index + 1))

    def execute_step2_operations(self):
        """Execute Step 2 operations"""
        if not self.board_connected:
            self.add_log("Board not connected - cannot execute Step 2", "ERROR")
            self.auto_execution_running = False
            self.auto_execute_btn.configure(state="normal", text="▶ Auto Execute All Steps")
            return
            
        self.show_step("step_2")
        self.add_log("="*60, "INFO")
        self.add_log("▶ STARTING STEP 2: CONFIGURATION", "INFO")
        self.add_log("="*60, "INFO")
        self.status_label.configure(text="⏳ Starting Step 2...")
        self.update_idletasks()
        
        if not hasattr(self, 'step2_buttons') or len(self.step2_buttons) < 2:
            self.add_log("❌ Step 2 buttons not found", "ERROR")
            self.auto_execution_running = False
            self.auto_execute_btn.configure(state="normal", text="▶ Auto Execute All Steps")
            return
        
        # Execute File Transfer2
        btn1 = self.step2_buttons[0]
        btn1.configure(fg_color="#F39C12", hover_color="#E67E22", text_color="white")
        self.add_log("▶ Executing: File Transfer2", "INFO")
        self.status_label.configure(text="⏳ File Transfer2...")
        self.update_idletasks()
        
        try:
            self.file_transfer2()
            btn1.configure(fg_color="#2ECC71", hover_color="#27AE60", text_color="white")
            current_text = btn1.cget('text')
            if "✅" not in current_text:
                btn1.configure(text=f"✅ {current_text}")
            self.add_log("✅ File Transfer2 completed successfully", "SUCCESS")
        except Exception as e:
            self.add_log(f"❌ File Transfer2 failed: {str(e)}", "ERROR")
            self.set_operation_button_error(btn1)
            self.auto_execution_running = False
            self.auto_execute_btn.configure(state="normal", text="▶ Auto Execute All Steps")
            return
        
        self.after(500, self.execute_step2_operation2)

    def execute_step2_operation2(self):
        """Execute DD EMMC0 operation"""
        if not self.board_connected:
            self.add_log("Board not connected", "ERROR")
            self.auto_execution_running = False
            self.auto_execute_btn.configure(state="normal", text="▶ Auto Execute All Steps")
            return
            
        btn2 = self.step2_buttons[1]
        btn2.configure(fg_color="#F39C12", hover_color="#E67E22", text_color="white")
        self.add_log("▶ Executing: DD EMMC0", "INFO")
        self.status_label.configure(text="⏳ DD EMMC0...")
        self.update_idletasks()
        
        try:
            self.dd_emmc0()
            btn2.configure(fg_color="#2ECC71", hover_color="#27AE60", text_color="white")
            current_text = btn2.cget('text')
            if "✅" not in current_text:
                btn2.configure(text=f"✅ {current_text}")
            self.add_log("✅ DD EMMC0 completed successfully", "SUCCESS")
        except Exception as e:
            self.add_log(f"❌ DD EMMC0 failed: {str(e)}", "ERROR")
            self.set_operation_button_error(btn2)
            self.auto_execution_running = False
            self.auto_execute_btn.configure(state="normal", text="▶ Auto Execute All Steps")
            return
        
        # Step 2 complete
        self.add_log("="*60, "SUCCESS")
        self.add_log("✅ STEP 2 COMPLETED SUCCESSFULLY!", "SUCCESS")
        self.add_log("="*60, "SUCCESS")
        self.status_label.configure(text="✅ Step 2 completed - Moving to Step 3...")
        
        if len(self.step_buttons) > 1:
            self.step_buttons[1].configure(fg_color="#2ECC71", hover_color="#27AE60", text_color="white")
        
        self.after(1500, self.execute_step3_operations)

    def execute_step3_operations(self):
        """Execute Step 3 operations"""
        if not self.board_connected:
            self.add_log("Board not connected - cannot execute Step 3", "ERROR")
            self.auto_execution_running = False
            self.auto_execute_btn.configure(state="normal", text="▶ Auto Execute All Steps")
            return
            
        self.show_step("step_3")
        self.add_log("="*60, "INFO")
        self.add_log("▶ STARTING STEP 3: PARAMETERS", "INFO")
        self.add_log("="*60, "INFO")
        self.status_label.configure(text="⏳ Starting Step 3...")
        self.update_idletasks()
        
        if not hasattr(self, 'step3_buttons') or len(self.step3_buttons) < 4:
            self.add_log("❌ Step 3 buttons not found", "ERROR")
            self.auto_execution_running = False
            self.auto_execute_btn.configure(state="normal", text="▶ Auto Execute All Steps")
            return
        
        # Execute all 4 operations sequentially
        self.execute_step3_operation(0)

    def execute_step3_operation(self, index):
        """Execute Step 3 operation at given index"""
        if index >= len(self.step3_buttons):
            # Step 3 complete
            self.add_log("="*60, "SUCCESS")
            self.add_log("✅ STEP 3 COMPLETED SUCCESSFULLY!", "SUCCESS")
            self.add_log("="*60, "SUCCESS")
            self.status_label.configure(text="✅ Step 3 completed - Moving to Step 4...")
            
            if len(self.step_buttons) > 2:
                self.step_buttons[2].configure(fg_color="#2ECC71", hover_color="#27AE60", text_color="white")
            
            self.after(1500, self.execute_step4_operations)
            return
        
        btn = self.step3_buttons[index]
        operations = ["QNX Read in TDA4", "Set Unlock Boot0 & Boot1", "File Transfer3", "DD 3"]
        op_name = operations[index]
        
        btn.configure(fg_color="#F39C12", hover_color="#E67E22", text_color="white")
        self.add_log(f"▶ [{index+1}/{len(self.step3_buttons)}] Executing: {op_name}", "INFO")
        self.status_label.configure(text=f"⏳ {op_name}...")
        self.update_idletasks()
        
        try:
            # Call the appropriate function
            if index == 0:
                self.qnx_read_in_tda4()
            elif index == 1:
                self.set_unlock_boot_step3()
            elif index == 2:
                self.file_transfer3()
            elif index == 3:
                self.dd_operation_step3()
            
            btn.configure(fg_color="#2ECC71", hover_color="#27AE60", text_color="white")
            current_text = btn.cget('text')
            if "✅" not in current_text:
                btn.configure(text=f"✅ {current_text}")
            self.add_log(f"✅ {op_name} completed successfully", "SUCCESS")
            
        except Exception as e:
            self.add_log(f"❌ {op_name} failed: {str(e)}", "ERROR")
            self.set_operation_button_error(btn)
            self.auto_execution_running = False
            self.auto_execute_btn.configure(state="normal", text="▶ Auto Execute All Steps")
            return
        
        self.after(500, lambda: self.execute_step3_operation(index + 1))

    def execute_step4_operations(self):
        """Execute Step 4 operations"""
        if not self.board_connected:
            self.add_log("Board not connected - cannot execute Step 4", "ERROR")
            self.auto_execution_running = False
            self.auto_execute_btn.configure(state="normal", text="▶ Auto Execute All Steps")
            return
            
        self.show_step("step_4")
        self.add_log("="*60, "INFO")
        self.add_log("▶ STARTING STEP 4: FLASH TO EMMC", "INFO")
        self.add_log("="*60, "INFO")
        self.status_label.configure(text="⏳ Starting Step 4...")
        self.update_idletasks()
        
        if not hasattr(self, 'step4_buttons') or len(self.step4_buttons) < 1:
            self.add_log("❌ Step 4 buttons not found", "ERROR")
            self.auto_execution_running = False
            self.auto_execute_btn.configure(state="normal", text="▶ Auto Execute All Steps")
            return
        
        btn = self.step4_buttons[0]
        btn.configure(fg_color="#F39C12", hover_color="#E67E22", text_color="white")
        self.add_log("▶ Executing: Flash to /dev/emmc0", "INFO")
        self.status_label.configure(text="⏳ Flash to /dev/emmc0...")
        self.update_idletasks()
        
        try:
            self.flash_to_emmc0_step4()
            btn.configure(fg_color="#2ECC71", hover_color="#27AE60", text_color="white")
            current_text = btn.cget('text')
            if "✅" not in current_text:
                btn.configure(text=f"✅ {current_text}")
            self.add_log("✅ Flash to /dev/emmc0 completed successfully", "SUCCESS")
        except Exception as e:
            self.add_log(f"❌ Flash to /dev/emmc0 failed: {str(e)}", "ERROR")
            self.set_operation_button_error(btn)
            self.auto_execution_running = False
            self.auto_execute_btn.configure(state="normal", text="▶ Auto Execute All Steps")
            return
        
        self.add_log("="*60, "SUCCESS")
        self.add_log("✅ STEP 4 COMPLETED SUCCESSFULLY!", "SUCCESS")
        self.add_log("="*60, "SUCCESS")
        self.status_label.configure(text="✅ Step 4 completed - Moving to Step 5...")
        
        if len(self.step_buttons) > 3:
            self.step_buttons[3].configure(fg_color="#2ECC71", hover_color="#27AE60", text_color="white")
        
        self.after(1500, self.execute_step5_operations)

    def execute_step5_operations(self):
        """Execute Step 5 operations"""
        if not self.board_connected:
            self.add_log("Board not connected - cannot execute Step 5", "ERROR")
            self.auto_execution_running = False
            self.auto_execute_btn.configure(state="normal", text="▶ Auto Execute All Steps")
            return
            
        self.show_step("step_5")
        self.add_log("="*60, "INFO")
        self.add_log("▶ STARTING STEP 5: CUSTOMER RELEASE TDA4 NOR", "INFO")
        self.add_log("="*60, "INFO")
        self.status_label.configure(text="⏳ Starting Step 5...")
        self.update_idletasks()
        
        if not hasattr(self, 'step5_buttons') or len(self.step5_buttons) < 1:
            self.add_log("❌ Step 5 buttons not found", "ERROR")
            self.auto_execution_running = False
            self.auto_execute_btn.configure(state="normal", text="▶ Auto Execute All Steps")
            return
        
        btn = self.step5_buttons[0]
        btn.configure(fg_color="#F39C12", hover_color="#E67E22", text_color="white")
        self.add_log("▶ Executing: Customer Release TDA4 NOR", "INFO")
        self.status_label.configure(text="⏳ Customer Release TDA4 NOR...")
        self.update_idletasks()
        
        try:
            self.customer_release_tda4_nor()
            btn.configure(fg_color="#2ECC71", hover_color="#27AE60", text_color="white")
            current_text = btn.cget('text')
            if "✅" not in current_text:
                btn.configure(text=f"✅ {current_text}")
            self.add_log("✅ Customer Release TDA4 NOR completed successfully", "SUCCESS")
        except Exception as e:
            self.add_log(f"❌ Customer Release TDA4 NOR failed: {str(e)}", "ERROR")
            self.set_operation_button_error(btn)
            self.auto_execution_running = False
            self.auto_execute_btn.configure(state="normal", text="▶ Auto Execute All Steps")
            return
        
        self.add_log("="*60, "SUCCESS")
        self.add_log("✅ STEP 5 COMPLETED SUCCESSFULLY!", "SUCCESS")
        self.add_log("="*60, "SUCCESS")
        self.status_label.configure(text="✅ Step 5 completed - Moving to Step 6...")
        
        if len(self.step_buttons) > 4:
            self.step_buttons[4].configure(fg_color="#2ECC71", hover_color="#27AE60", text_color="white")
        
        self.after(1500, self.execute_step6_complete)

    def execute_step6_complete(self):
        """Execute Step 6 - Complete"""
        self.show_step("step_6")
        self.add_log("="*60, "SUCCESS")
        self.add_log("🎉 ALL STEPS COMPLETED SUCCESSFULLY!", "SUCCESS")
        self.add_log("="*60, "SUCCESS")
        
        if len(self.step_buttons) > 5:
            self.step_buttons[5].configure(fg_color="#2ECC71", hover_color="#27AE60", text_color="white")
        
        self.status_label.configure(text="✅ All manufacturing steps completed!")
        self.auto_execution_running = False
        self.auto_execute_btn.configure(state="normal", text="▶ Auto Execute All Steps")
        
        messagebox.showinfo(
            "Auto Execution Complete",
            "✅ All manufacturing steps have been completed successfully!\n\n"
            "Step 1: Setup ✓\n"
            "Step 2: Configuration ✓\n"
            "Step 3: Parameters ✓\n"
            "Step 4: Flash to EMMC ✓\n"
            "Step 5: Customer Release TDA4 NOR ✓\n"
            "Step 6: Complete ✓"
        )

    # ================= PROJECT SELECTION =================
    
    def show_project_selection(self):
        """Show project selection page with centered folder browse + image dropdowns."""
        project_box = ctk.CTkFrame(self.content, fg_color="transparent", corner_radius=0)
        project_box.grid(row=0, column=0, sticky="nsew", pady=(8, 0))

        # Center the form
        project_box.grid_columnconfigure(0, weight=1)
        project_box.grid_columnconfigure(1, weight=0)
        project_box.grid_columnconfigure(2, weight=0)
        project_box.grid_columnconfigure(3, weight=0)
        project_box.grid_columnconfigure(4, weight=1)

        ctk.CTkLabel(
            project_box,
            text="Project Selection",
            font=("Arial", 22, "bold"),
            text_color="black"
        ).grid(row=0, column=0, columnspan=5, sticky="n", pady=(0, 12))

        ctk.CTkLabel(
            project_box,
            text="Select the project folder and choose images.",
            font=("Arial", 14),
            text_color="#333333"
        ).grid(row=1, column=0, columnspan=5, sticky="n", pady=(0, 26))

        label_font = ("Arial", 14)
        input_font = ("Arial", 14)
        button_font = ("Arial", 13, "bold")
        input_width = 360
        button_width = 105
        row_pady = 5

        ctk.CTkLabel(
            project_box,
            text="Project Folder:",
            font=label_font,
            text_color="black"
        ).grid(row=2, column=1, sticky="e", padx=(0, 16), pady=row_pady)

        self.folder_entry = ctk.CTkEntry(
            project_box,
            width=input_width,
            height=34,
            fg_color="white",
            border_color="#9CA3AF",
            border_width=1,
            text_color="black",
            font=input_font,
            placeholder_text="Select project folder"
        )
        self.folder_entry.grid(row=2, column=2, sticky="w", pady=row_pady)

        ctk.CTkButton(
            project_box,
            text="Browse",
            width=button_width,
            height=34,
            fg_color="#4A9FD8",
            hover_color="#3A8FC8",
            text_color="white",
            font=button_font,
            command=self.browse_folder
        ).grid(row=2, column=3, sticky="w", padx=(22, 0), pady=row_pady)

        self.image_vars = {}
        self.image_dropdowns = {}

        image_rows = [
            ("Flash Image:", "flash_image"),
            ("Boot Image:", "boot_image"),
            ("Single Image:", "single_image"),
            ("Custom Image:", "custom_image"),
            ("eMMC Image:", "emmc_image"),
        ]

        default_values = ["Select image..."]

        for row_index, (label_text, key) in enumerate(image_rows, start=3):
            ctk.CTkLabel(
                project_box,
                text=label_text,
                font=label_font,
                text_color="black"
            ).grid(row=row_index, column=1, sticky="e", padx=(0, 16), pady=row_pady)

            saved_value = "Select image..."
            saved_path = getattr(self, f"{key}_path", "")
            if saved_path:
                saved_value = os.path.basename(saved_path)

            self.image_vars[key] = ctk.StringVar(value=saved_value)

            dropdown = ctk.CTkOptionMenu(
                project_box,
                values=default_values,
                variable=self.image_vars[key],
                width=input_width,
                height=34,
                fg_color="white",
                button_color="#4A9FD8",
                button_hover_color="#3A8FC8",
                text_color="black",
                font=input_font
            )
            dropdown.grid(row=row_index, column=2, sticky="w", pady=row_pady)
            self.image_dropdowns[key] = dropdown

            ctk.CTkButton(
                project_box,
                text="Save",
                width=button_width,
                height=34,
                fg_color="#4A9FD8",
                hover_color="#3A8FC8",
                text_color="white",
                font=button_font,
                command=lambda image_key=key: self.save_image_selection(image_key)
            ).grid(row=row_index, column=3, sticky="w", padx=(22, 0), pady=row_pady)

        button_row = ctk.CTkFrame(project_box, fg_color="transparent")
        button_row.grid(row=8, column=0, columnspan=5, sticky="n", pady=(28, 8))

        ctk.CTkButton(
            button_row,
            text="Back",
            width=130,
            height=34,
            fg_color="#4A9FD8",
            hover_color="#3A8FC8",
            text_color="white",
            font=button_font,
            command=self.on_back
        ).grid(row=0, column=0, padx=(0, 26))

        ctk.CTkButton(
            button_row,
            text="Next",
            width=130,
            height=34,
            fg_color="#4A9FD8",
            hover_color="#3A8FC8",
            text_color="white",
            font=button_font,
            command=lambda: self.show_step("connect_board")
        ).grid(row=0, column=1, padx=(26, 0))

        if self.selected_project_path:
            self.folder_entry.insert(0, self.selected_project_path)
            self.load_images_from_folder(self.selected_project_path)

    def browse_folder(self):
        """Browse project folder and load image files into dropdown boxes."""
        folder = filedialog.askdirectory(title="Select Project Folder")
        if not folder:
            self.add_log("Folder selection cancelled", "INFO")
            return

        self.project_folder = folder
        self.selected_project_path = folder
        self.folder_entry.delete(0, "end")
        self.folder_entry.insert(0, folder)

        self.add_log(f"Selected project folder: {folder}", "INFO")
        self.load_images_from_folder(folder)

    def load_images_from_folder(self, folder):
        """Load image files from selected project folder into all image dropdowns."""
        valid_ext = (".bin", ".img", ".hex", ".elf", ".srec", ".mot")

        try:
            images = [
                file_name for file_name in os.listdir(folder)
                if os.path.isfile(os.path.join(folder, file_name))
                and file_name.lower().endswith(valid_ext)
            ]
            images.sort()

            if not images:
                images = ["No image files found"]

            for dropdown in self.image_dropdowns.values():
                dropdown.configure(values=images)

            for var in self.image_vars.values():
                var.set(images[0])

            if images == ["No image files found"]:
                self.add_log("No image files found in selected project folder", "WARNING")
            else:
                self.add_log(f"Loaded {len(images)} image file(s) from project folder", "INFO")

        except Exception as e:
            self.add_log(f"Failed to load images: {str(e)}", "ERROR")
            messagebox.showerror("Error", f"Failed to read project folder:\n{str(e)}")

    def save_image_selection(self, image_key):
        """Save selected image path into separate variables and saved flags."""
        selected_image = self.image_vars[image_key].get()

        if not selected_image or selected_image in ["Select image...", "No image files found"]:
            messagebox.showwarning("Warning", "Please select a valid image first.")
            return

        if not self.selected_project_path:
            messagebox.showwarning("Warning", "Please select a project folder first.")
            return

        selected_path = os.path.join(self.selected_project_path, selected_image)
        self.selected_images[image_key] = selected_path

        if image_key == "flash_image":
            self.flash_image_path = selected_path
            self.flash_saved = True
            label = "Flash Image"
        elif image_key == "boot_image":
            self.boot_image_path = selected_path
            self.boot_saved = True
            label = "Boot Image"
        elif image_key == "single_image":
            self.single_image_path = selected_path
            self.single_saved = True
            label = "Single Image"
        elif image_key == "custom_image":
            self.custom_image_path = selected_path
            self.custom_saved = True
            label = "Custom Image"
        elif image_key == "emmc_image":
            self.emmc_image_path = selected_path
            self.emmc_saved = True
            label = "eMMC Image"
        else:
            label = image_key

        self.add_log(f"Saved {label}: {selected_path}", "SUCCESS")
        self.status_label.configure(text="Ready        Project: Selected        Mode: Manufacturing        User: debian        Board: Ready")
        messagebox.showinfo("Saved", f"{label} saved:\n{selected_path}")

    def get_saved_image_path(self, image_key):
        """Return saved image path for selected project image key."""
        mapping = {
            "flash_image": (self.flash_image_path, self.flash_saved, "Flash Image"),
            "boot_image": (self.boot_image_path, self.boot_saved, "Boot Image"),
            "single_image": (self.single_image_path, self.single_saved, "Single Image"),
            "custom_image": (self.custom_image_path, self.custom_saved, "Custom Image"),
            "emmc_image": (self.emmc_image_path, self.emmc_saved, "eMMC Image"),
        }
        image_path, saved, label = mapping.get(image_key, ("", False, image_key))
        if not saved or not image_path:
            messagebox.showwarning("Image Not Saved", f"Please save {label} in Project Selection first.")
            self.add_log(f"{label} is not saved. Go to Project Selection and click Save.", "WARNING")
            return None
        if not os.path.exists(image_path):
            messagebox.showerror("File Missing", f"Saved {label} path does not exist:\n{image_path}")
            self.add_log(f"Saved {label} path missing: {image_path}", "ERROR")
            return None
        return image_path

    def on_back(self):
        """Handle back button"""
        self.add_log("Back button clicked - returning to main menu", "INFO")
        # Close SSH connections before exiting
        self.backend.close_ssh_connections()
        if self.app is not None and hasattr(self.app, "ui_handle"):
            self.app.ui_handle.close_manufacturing(self.app)

    # ================= STEP 1: SETUP =================
    
    def show_step1_setup(self):
        """Step 1: Manufacturing Operations with 5 buttons (no auto-execute)"""
        frame = ctk.CTkFrame(self.content, fg_color="transparent")
        frame.pack(fill="both", expand=True, pady=(20, 0))
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(0, weight=0)
        frame.grid_rowconfigure(1, weight=1)
        frame.grid_rowconfigure(2, weight=0)

        title_text = "Manufacturing Operations"
        if self.board_connected:
            title_text += f" (Board: {self.board_ip})"
        else:
            title_text += " (Board: Not Connected - Please Connect First)"
        
        ctk.CTkLabel(
            frame,
            text=title_text,
            font=("Arial", 18, "bold"),
            text_color="black"
        ).grid(row=0, column=0, sticky="w", pady=(0, 20))

        operations_frame = ctk.CTkFrame(frame, fg_color="transparent")
        operations_frame.grid(row=1, column=0, sticky="nsew", pady=5)
        operations_frame.grid_columnconfigure(0, weight=1)
        operations_frame.grid_columnconfigure(1, weight=1)

        self.operation_buttons = []
        self.operation_commands = []
        operations = [
            {
                "name": "Delete Complete EMMC",
                "icon": "🗑️",
                "command": self.delete_complete_emmc,
                "tooltip": "Delete complete EMMC using dd command"
            },
            {
                "name": "Set Unlock Boot0 & Boot1",
                "icon": "🔓",
                "command": self.set_unlock_boot,
                "tooltip": "Unlock boot0 and boot1 partitions"
            },
            {
                "name": "Set Boot Conditions",
                "icon": "⚙️",
                "command": self.set_boot_conditions,
                "tooltip": "Configure boot conditions"
            },
            {
                "name": "File Transfer",
                "icon": "📁",
                "command": self.file_transfer,
                "tooltip": "Transfer files between locations"
            },
            {
                "name": "DD Operation",
                "icon": "💾",
                "command": self.dd_operation,
                "tooltip": "Perform DD operation"
            }
        ]

        for i, op in enumerate(operations):
            row = i // 2
            col = i % 2
            
            btn_frame = ctk.CTkFrame(operations_frame, fg_color="transparent")
            btn_frame.grid(row=row, column=col, sticky="nsew", padx=10, pady=8)
            btn_frame.grid_columnconfigure(0, weight=1)
            btn_frame.grid_rowconfigure(0, weight=1)
            
            button_text = f"{op['icon']}  {op['name']}"
            
            btn = ctk.CTkButton(
                btn_frame,
                text=button_text,
                height=42,
                width=220,
                corner_radius=8,
                fg_color="#FFFFFF",
                hover_color="#F2F2F2",
                text_color="black",
                font=("Arial", 12, "bold"),
                border_width=1,
                border_color="#9CA3AF"
            )
            btn.pack(fill="both", expand=True, padx=3, pady=3)
            self.operation_buttons.append(btn)
            self.set_operation_button_idle(btn)
            btn.configure(command=lambda cmd=op["command"], b=btn: self.run_operation_with_status(cmd, b))
            self.operation_commands.append(op["command"])
            
            btn.bind("<Enter>", lambda e, msg=op["tooltip"]: self.status_label.configure(text=f"🛈 {msg}"))
            btn.bind("<Leave>", lambda e: self.status_label.configure(
                text=f"Ready        Project: {self.selected_project_path}        Mode: Manufacturing        User: debian        Board: {self.board_ip if self.board_connected else 'Not Connected'}"
            ))

        nav_frame = ctk.CTkFrame(frame, fg_color="transparent")
        nav_frame.grid(row=2, column=0, sticky="ew", pady=(20, 0))
        
        ctk.CTkButton(
            nav_frame,
            text="← Back to Connect Board",
            width=150,
            height=32,
            fg_color="#4A9FD8",
            hover_color="#3A8FC8",
            text_color="white",
            font=("Arial", 12, "bold"),
            command=lambda: self.show_step("connect_board")
        ).pack(side="left", padx=5)
        
        ctk.CTkButton(
            nav_frame,
            text="Next → Step 2",
            width=110,
            height=32,
            fg_color="#4A9FD8",
            hover_color="#3A8FC8",
            text_color="white",
            font=("Arial", 12, "bold"),
            command=lambda: self.show_step("step_2")
        ).pack(side="right", padx=5)

    # ================= STEP 1 OPERATION HANDLERS =================
    
    def delete_complete_emmc(self):
        """Handle Delete Complete EMMC operation"""
        if not self.board_connected:
            self.add_log("Board not connected. Please connect to board first.", "ERROR")
            return False
            
        self.add_log("Erasing all data on the EMMC device...", "INFO")
        return self.backend.delete_complete_emmc()

    def set_unlock_boot(self):
        """Handle Set Unlock Boot0 & Boot1 operation"""
        if not self.board_connected:
            self.add_log("Board not connected. Please connect to board first.", "ERROR")
            return False
            
        self.add_log("Writing to EMMC EXT CSD register 179 with value 0x49", "INFO")
        self.add_log("Unlocking Boot0 and Boot1 partitions...", "INFO")
        return self.backend.set_unlock_boot0_boot1()

    def set_boot_conditions(self):
        """Handle Set Boot Conditions operation"""
        if not self.board_connected:
            self.add_log("Board not connected. Please connect to board first.", "ERROR")
            return False
            
        self.add_log("Writing to EMMC EXT CSD register 177 with value 0x55", "INFO")
        self.add_log("Configuring boot conditions...", "INFO")
        return self.backend.set_boot_conditions()

    def file_transfer(self):
        """Handle Step 1 File Transfer using saved Flash Image."""
        if not self.board_connected:
            self.add_log("Board not connected. Please connect to board first.", "ERROR")
            return False

        file_path = self.get_saved_image_path("flash_image")
        if not file_path:
            return False

        board_ip = self.board_ip
        file_name = os.path.basename(file_path)
        file_size_mb = os.path.getsize(file_path) / (1024 * 1024)
        self.add_log(f"Board IP: {board_ip}", "INFO")
        self.add_log(f"Using saved Flash Image: {file_path}", "INFO")
        self.add_log(f"File size: {file_size_mb:.2f} MB", "INFO")
        self.status_label.configure(text=f"⏳ Transferring {file_name}...")

        result = self.backend.transfer_file_scp(file_path, board_ip, "/tmp/")
        if result:
            self.add_log(f"✓ File '{file_name}' transferred successfully", "SUCCESS")
            self.status_label.configure(text=f"✅ File Transfer completed to {board_ip}")
        return result

    def dd_operation(self):
        """Handle DD Operation"""
        if not self.board_connected:
            self.add_log("Board not connected. Please connect to board first.", "ERROR")
            return False
            
        self.add_log("Performing DD operation...", "INFO")
        return self.backend.dd_operation()

    # ================= STEP 2: CONFIGURATION =================
    
    def show_step2_configuration(self):
        """Step 2: Configuration with 2 buttons - File Transfer2 and DD EMMC0"""
        frame = ctk.CTkFrame(self.content, fg_color="transparent")
        frame.pack(fill="both", expand=True, pady=(20, 0))
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(0, weight=0)
        frame.grid_rowconfigure(1, weight=1)
        frame.grid_rowconfigure(2, weight=0)

        title_text = "Step 2: Configuration"
        if self.board_connected:
            title_text += f" (Board: {self.board_ip})"
        else:
            title_text += " (Board: Not Connected - Please Connect First)"
        
        ctk.CTkLabel(
            frame,
            text=title_text,
            font=("Arial", 20, "bold"),
            text_color="black"
        ).grid(row=0, column=0, sticky="w", pady=(0, 18))

        operations_frame = ctk.CTkFrame(frame, fg_color="transparent")
        operations_frame.grid(row=1, column=0, sticky="nsew", pady=10)
        operations_frame.grid_columnconfigure(0, weight=1)
        operations_frame.grid_columnconfigure(1, weight=1)
        operations_frame.grid_rowconfigure(0, weight=1)

        self.step2_buttons = []

        operations = [
            {
                "name": "File Transfer2",
                "icon": "📁",
                "command": self.file_transfer2,
                "tooltip": "Transfer files to board using SCP"
            },
            {
                "name": "DD EMMC0",
                "icon": "💾",
                "command": self.dd_emmc0,
                "tooltip": "DD operation on /dev/emmc0"
            }
        ]

        for i, op in enumerate(operations):
            btn_frame = ctk.CTkFrame(operations_frame, fg_color="transparent")
            btn_frame.grid(row=0, column=i, sticky="nsew", padx=12, pady=8)
            btn_frame.grid_columnconfigure(0, weight=1)
            btn_frame.grid_rowconfigure(0, weight=1)
            
            button_text = f"{op['icon']}  {op['name']}"
            
            btn = ctk.CTkButton(
                btn_frame,
                text=button_text,
                height=50,
                width=240,
                corner_radius=8,
                fg_color="#FFFFFF",
                hover_color="#F2F2F2",
                text_color="black",
                font=("Arial", 12, "bold"),
                border_width=1,
                border_color="#9CA3AF"
            )
            btn.pack(fill="both", expand=True, padx=5, pady=5)
            self.step2_buttons.append(btn)
            self.set_operation_button_idle(btn)
            btn.configure(command=lambda cmd=op["command"], b=btn: self.run_operation_with_status(cmd, b))
            
            btn.bind("<Enter>", lambda e, msg=op["tooltip"]: self.status_label.configure(text=f"🛈 {msg}"))
            btn.bind("<Leave>", lambda e: self.status_label.configure(
                text=f"Ready        Project: {self.selected_project_path}        Mode: Manufacturing        User: debian        Board: {self.board_ip if self.board_connected else 'Not Connected'}"
            ))

        nav_frame = ctk.CTkFrame(frame, fg_color="transparent")
        nav_frame.grid(row=2, column=0, sticky="ew", pady=(30, 0))
        
        ctk.CTkButton(
            nav_frame,
            text="← Back to Step 1",
            width=150,
            height=32,
            fg_color="#4A9FD8",
            hover_color="#3A8FC8",
            text_color="white",
            font=("Arial", 12, "bold"),
            command=lambda: self.show_step("step_1")
        ).pack(side="left", padx=5)
        
        ctk.CTkButton(
            nav_frame,
            text="Next → Step 3",
            width=110,
            height=32,
            fg_color="#4A9FD8",
            hover_color="#3A8FC8",
            text_color="white",
            font=("Arial", 12, "bold"),
            command=lambda: self.show_step("step_3")
        ).pack(side="right", padx=5)

    # ================= STEP 2 OPERATION HANDLERS =================
    
    def file_transfer2(self):
        """Handle File Transfer2 operation - Step 2.1 using saved Boot Image."""
        if not self.board_connected:
            self.add_log("Board not connected. Please connect to board first.", "ERROR")
            return False

        file_path = self.get_saved_image_path("boot_image")
        if not file_path:
            return False

        board_ip = self.board_ip
        file_name = os.path.basename(file_path)
        file_size_mb = os.path.getsize(file_path) / (1024 * 1024)
        self.add_log(f"Board IP: {board_ip}", "INFO")
        self.add_log(f"Using saved Boot Image: {file_path}", "INFO")
        self.add_log(f"File size: {file_size_mb:.2f} MB", "INFO")
        self.status_label.configure(text=f"⏳ Transferring {file_name} (File Transfer2)...")

        result = self.backend.transfer_file_scp_step2(file_path, board_ip, "/tmp/")
        if result:
            self.add_log(f"✓ File '{file_name}' transferred successfully", "SUCCESS")
            self.status_label.configure(text=f"✅ File Transfer2 completed to {board_ip}")
        return result

    def dd_emmc0(self):
        """Handle DD EMMC0 operation - Step 2.2"""
        if not self.board_connected:
            self.add_log("Board not connected. Please connect to board first.", "ERROR")
            return False
            
        self.add_log("="*60, "INFO")
        self.add_log("DD EMMC0 OPERATION", "INFO")
        self.add_log("="*60, "INFO")
        
        self.add_log("Command: sudo dd if=/dev/zero of=/dev/emmc0 bs=1M status=progress", "INFO")
        self.add_log("This will erase all data on /dev/emmc0 device", "WARNING")
        self.add_log("Performing DD operation on /dev/emmc0...", "INFO")
        
        self.status_label.configure(text="⏳ Executing: DD EMMC0...")
        result = self.backend.dd_operation(if_path="/dev/zero", of_path="/dev/emmc0", bs="1M")
        
        if result:
            self.add_log("="*60, "INFO")
            self.add_log("DD EMMC0 OPERATION COMPLETE", "SUCCESS")
            self.add_log("="*60, "INFO")
            self.add_log("✓ DD operation on /dev/emmc0 completed successfully", "SUCCESS")
            self.add_log("  Input: /dev/zero", "INFO")
            self.add_log("  Output: /dev/emmc0", "INFO")
            self.add_log("  Block size: 1M", "INFO")
            self.status_label.configure(text="✅ DD EMMC0 completed")
        
        return result

    # ================= STEP 3: PARAMETERS =================
    
    def show_step3_parameters(self):
        """Step 3: Parameters with 4 buttons"""
        frame = ctk.CTkFrame(self.content, fg_color="transparent")
        frame.pack(fill="both", expand=True, pady=(20, 0))
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(0, weight=0)
        frame.grid_rowconfigure(1, weight=1)
        frame.grid_rowconfigure(2, weight=0)

        title_text = "Step 3: Parameters"
        if self.board_connected:
            title_text += f" (Board: {self.board_ip})"
        else:
            title_text += " (Board: Not Connected - Please Connect First)"
        
        ctk.CTkLabel(
            frame,
            text=title_text,
            font=("Arial", 20, "bold"),
            text_color="black"
        ).grid(row=0, column=0, sticky="w", pady=(0, 18))

        operations_frame = ctk.CTkFrame(frame, fg_color="transparent")
        operations_frame.grid(row=1, column=0, sticky="nsew", pady=10)
        operations_frame.grid_columnconfigure(0, weight=1)
        operations_frame.grid_columnconfigure(1, weight=1)
        operations_frame.grid_rowconfigure(0, weight=1)
        operations_frame.grid_rowconfigure(1, weight=1)

        self.step3_buttons = []

        operations = [
            {
                "name": "QNX Read in TDA4",
                "icon": "📖",
                "command": self.qnx_read_in_tda4,
                "tooltip": "Read EMMC EXT CSD register 179"
            },
            {
                "name": "Set Unlock Boot0 & Boot1",
                "icon": "🔓",
                "command": self.set_unlock_boot_step3,
                "tooltip": "Unlock boot0 and boot1 partitions"
            },
            {
                "name": "File Transfer3",
                "icon": "📁",
                "command": self.file_transfer3,
                "tooltip": "Transfer files to board using SCP"
            },
            {
                "name": "DD 3",
                "icon": "💾",
                "command": self.dd_operation_step3,
                "tooltip": "DD operation on /dev/emmc3"
            }
        ]

        for i, op in enumerate(operations):
            row = i // 2
            col = i % 2
            
            btn_frame = ctk.CTkFrame(operations_frame, fg_color="transparent")
            btn_frame.grid(row=row, column=col, sticky="nsew", padx=12, pady=8)
            btn_frame.grid_columnconfigure(0, weight=1)
            btn_frame.grid_rowconfigure(0, weight=1)
            
            button_text = f"{op['icon']}  {op['name']}"
            
            btn = ctk.CTkButton(
                btn_frame,
                text=button_text,
                height=50,
                width=240,
                corner_radius=8,
                fg_color="#FFFFFF",
                hover_color="#F2F2F2",
                text_color="black",
                font=("Arial", 12, "bold"),
                border_width=1,
                border_color="#9CA3AF"
            )
            btn.pack(fill="both", expand=True, padx=5, pady=5)
            self.step3_buttons.append(btn)
            self.set_operation_button_idle(btn)
            btn.configure(command=lambda cmd=op["command"], b=btn: self.run_operation_with_status(cmd, b))
            
            btn.bind("<Enter>", lambda e, msg=op["tooltip"]: self.status_label.configure(text=f"🛈 {msg}"))
            btn.bind("<Leave>", lambda e: self.status_label.configure(
                text=f"Ready        Project: {self.selected_project_path}        Mode: Manufacturing        User: debian        Board: {self.board_ip if self.board_connected else 'Not Connected'}"
            ))

        nav_frame = ctk.CTkFrame(frame, fg_color="transparent")
        nav_frame.grid(row=2, column=0, sticky="ew", pady=(30, 0))
        
        ctk.CTkButton(
            nav_frame,
            text="← Back to Step 2",
            width=150,
            height=32,
            fg_color="#4A9FD8",
            hover_color="#3A8FC8",
            text_color="white",
            font=("Arial", 12, "bold"),
            command=lambda: self.show_step("step_2")
        ).pack(side="left", padx=5)
        
        ctk.CTkButton(
            nav_frame,
            text="Next → Step 4",
            width=110,
            height=32,
            fg_color="#4A9FD8",
            hover_color="#3A8FC8",
            text_color="white",
            font=("Arial", 12, "bold"),
            command=lambda: self.show_step("step_4")
        ).pack(side="right", padx=5)

    # ================= STEP 3 OPERATION HANDLERS =================
    
    def qnx_read_in_tda4(self):
        """Handle QNX Read in TDA4 operation - Step 3.1"""
        if not self.board_connected:
            self.add_log("Board not connected. Please connect to board first.", "ERROR")
            return False
        
        self.add_log("="*60, "INFO")
        self.add_log("QNX READ IN TDA4 - STEP 3.1", "INFO")
        self.add_log("="*60, "INFO")
        self.add_log(f"Board IP: {self.board_ip}", "INFO")
        self.add_log("Command: ./qnx_emmc_ext_csd_aptiv -r 179", "INFO")
        self.add_log("Reading EMMC EXT CSD register 179...", "INFO")
        
        self.status_label.configure(text="⏳ QNX Read in TDA4...")
        result = self.backend.qnx_read_in_tda4(self.board_ip)
        
        if result:
            self.add_log("✓ QNX Read in TDA4 completed successfully!", "SUCCESS")
            self.status_label.configure(text="✅ QNX Read in TDA4 completed")
        else:
            self.add_log("✗ QNX Read in TDA4 failed!", "ERROR")
            self.status_label.configure(text="❌ QNX Read in TDA4 failed")
            messagebox.showerror("QNX Read Failed", "QNX read operation failed!\n\nPlease check the logs for details.")
        
        return result

    def set_unlock_boot_step3(self):
        """Handle Set Unlock Boot0 & Boot1 operation - Step 3.2"""
        if not self.board_connected:
            self.add_log("Board not connected. Please connect to board first.", "ERROR")
            return False
        
        self.add_log("="*60, "INFO")
        self.add_log("SET UNLOCK BOOT0 & BOOT1 - STEP 3.2", "INFO")
        self.add_log("="*60, "INFO")
        self.add_log(f"Board IP: {self.board_ip}", "INFO")
        self.add_log("Command: ./qnx_emmc_ext_csd_aptiv -w 179 0x49", "INFO")
        self.add_log("Writing to EMMC EXT CSD register 179 with value 0x49", "INFO")
        self.add_log("Unlocking Boot0 and Boot1 partitions...", "INFO")
        
        if not messagebox.askyesno(
            "Confirm Unlock Boot",
            "This will write to EMMC EXT CSD register 179.\n\n"
            "Command: ./qnx_emmc_ext_csd_aptiv -w 179 0x49\n\n"
            "This operation will unlock Boot0 and Boot1 partitions.\n\n"
            "Are you sure you want to continue?"
        ):
            self.add_log("Operation cancelled by user", "WARNING")
            return False
        
        self.status_label.configure(text="⏳ Set Unlock Boot0 & Boot1...")
        result = self.backend.set_unlock_boot0_boot1_step3(self.board_ip)
        
        if result:
            self.add_log("✓ Boot0 and Boot1 unlocked successfully!", "SUCCESS")
            self.add_log("  Register 179 written with value 0x49", "INFO")
            self.status_label.configure(text="✅ Set Unlock Boot0 & Boot1 completed")
            messagebox.showinfo("Unlock Complete", "Boot0 and Boot1 unlocked successfully!")
        else:
            self.add_log("✗ Unlock Boot0 & Boot1 failed!", "ERROR")
            self.status_label.configure(text="❌ Unlock Boot0 & Boot1 failed")
            messagebox.showerror("Unlock Failed", "Failed to unlock Boot0 and Boot1!\n\nPlease check the logs for details.")
        
        return result

    def file_transfer3(self):
        """Handle File Transfer3 operation - Step 3.3 using saved Single Image."""
        self.add_log("="*60, "INFO")
        self.add_log("FILE TRANSFER3 - STEP 3.3", "INFO")
        self.add_log("="*60, "INFO")

        if not self.board_connected:
            self.add_log("Board not connected. Please connect to board first.", "ERROR")
            return False

        file_path = self.get_saved_image_path("single_image")
        if not file_path:
            return False

        board_ip = self.board_ip
        file_name = os.path.basename(file_path)
        file_size_mb = os.path.getsize(file_path) / (1024 * 1024)
        self.add_log(f"Board IP: {board_ip}", "INFO")
        self.add_log(f"Using saved Single Image: {file_path}", "INFO")
        self.add_log(f"File size: {file_size_mb:.2f} MB", "INFO")
        self.status_label.configure(text=f"⏳ Transferring {file_name} (File Transfer3)...")

        result = self.backend.file_transfer3(file_path, board_ip, "/tmp/")
        if result:
            self.add_log(f"✓ File '{file_name}' transferred successfully!", "SUCCESS")
            self.status_label.configure(text=f"✅ File Transfer3 completed to {board_ip}")
        else:
            self.add_log("✗ File Transfer3 failed!", "ERROR")
            self.status_label.configure(text="❌ File Transfer3 failed")
            messagebox.showerror("Transfer Failed", "File Transfer3 failed!\n\nPlease check the logs for details.")
        
        return result

    def dd_operation_step3(self):
        """Handle DD 3 operation - Step 3.4"""
        self.add_log("="*60, "INFO")
        self.add_log("DD 3 - STEP 3.4", "INFO")
        self.add_log("="*60, "INFO")
        
        if not self.board_connected:
            self.add_log("Board not connected. Please connect to board first.", "ERROR")
            return False
        
        board_ip = self.board_ip
        self.add_log(f"Board IP: {board_ip}", "INFO")
        
        file_path = filedialog.askopenfilename(
            title="Select Image File for DD 3 Operation",
            filetypes=[
                ("Image files", "*.img"),
                ("All files", "*.*"),
                ("Binary files", "*.bin"),
            ]
        )
        
        if not file_path:
            self.add_log("DD 3 operation cancelled by user", "WARNING")
            self.status_label.configure(text="❌ DD 3 cancelled")
            return False
        
        self.add_log(f"Selected image file: {file_path}", "INFO")
        file_name = os.path.basename(file_path)
        file_size = os.path.getsize(file_path) if os.path.exists(file_path) else 0
        file_size_mb = file_size / (1024 * 1024)
        self.add_log(f"File size: {file_size_mb:.2f} MB", "INFO")
        
        if not messagebox.askyesno(
            "Confirm DD 3 Operation",
            "This will perform DD operation on /dev/emmc3.\n\n"
            f"File: {file_name}\n"
            f"Size: {file_size_mb:.2f} MB\n\n"
            "Command: dd if=/tmp/<file_name> of=/dev/emmc3 bs=1M status=progress\n\n"
            "This operation will write to /dev/emmc3.\n\n"
            "Are you sure you want to continue?"
        ):
            self.add_log("Operation cancelled by user", "WARNING")
            return False
        
        self.add_log(f"Command: dd if=/tmp/{file_name} of=/dev/emmc3 bs=1M status=progress", "INFO")
        self.status_label.configure(text=f"⏳ DD 3: Writing {file_name} to /dev/emmc3...")
        
        result = self.backend.dd_operation_step3(file_path, board_ip, "/dev/emmc3")
        
        if result:
            self.add_log("="*60, "INFO")
            self.add_log("DD 3 OPERATION COMPLETE", "SUCCESS")
            self.add_log("="*60, "INFO")
            self.add_log(f"✓ DD 3 operation completed successfully!", "SUCCESS")
            self.add_log(f"  Input file: /tmp/{file_name}", "INFO")
            self.add_log(f"  Output device: /dev/emmc3", "INFO")
            self.add_log(f"  File size: {file_size_mb:.2f} MB", "INFO")
            self.add_log("  Block size: 1M", "INFO")
            self.status_label.configure(text=f"✅ DD 3 completed")
            messagebox.showinfo("DD 3 Complete", "DD 3 operation completed successfully!")
        else:
            self.add_log("✗ DD 3 operation failed!", "ERROR")
            self.status_label.configure(text="❌ DD 3 failed")
            messagebox.showerror("DD 3 Failed", "DD 3 operation failed!\n\nPlease check the logs for details.")
        
        return result

    # ================= STEP 4: VALIDATION =================

    def show_step4_validation(self):
        """Step 4: Validation with Flash Operation"""
        frame = ctk.CTkFrame(self.content, fg_color="transparent")
        frame.pack(fill="both", expand=True, pady=(20, 0))
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(0, weight=0)
        frame.grid_rowconfigure(1, weight=1)
        frame.grid_rowconfigure(2, weight=0)

        title_text = "Step 4: Flash to EMMC"
        if self.board_connected:
            title_text += f" (Board: {self.board_ip})"
        else:
            title_text += " (Board: Not Connected - Please Connect First)"
        
        ctk.CTkLabel(
            frame,
            text=title_text,
            font=("Arial", 20, "bold"),
            text_color="black"
        ).grid(row=0, column=0, sticky="w", pady=(0, 18))

        # Description frame
        desc_frame = ctk.CTkFrame(frame, fg_color="#F8F9FA", corner_radius=10, border_width=1, border_color="#D1D1D1")
        desc_frame.grid(row=1, column=0, sticky="ew", pady=10, padx=5)
        desc_frame.grid_columnconfigure(0, weight=1)
        
        ctk.CTkLabel(
            desc_frame,
            text="📋 Flash Operation Steps",
            font=("Arial", 16, "bold"),
            text_color="black"
        ).grid(row=0, column=0, sticky="w", padx=15, pady=(15, 10))
        
        steps = [
            "1️⃣ Transfer compressed image file to /tmp/ on the board",
            "2️⃣ Unzip/Extract file (3GB compressed → 29GB extracted)",
            "3️⃣ Flash extracted image to /dev/emmc0"
        ]
        
        for i, step in enumerate(steps):
            ctk.CTkLabel(
                desc_frame,
                text=step,
                font=("Arial", 13),
                text_color="#333333"
            ).grid(row=i+1, column=0, sticky="w", padx=15, pady=4)
        
        ctk.CTkLabel(
            desc_frame,
            text="⚠️ Warning: This will erase all data on /dev/emmc0!",
            font=("Arial", 13, "bold"),
            text_color="#E74C3C"
        ).grid(row=4, column=0, sticky="w", padx=15, pady=(10, 15))

        # Operations Container - Centered
        operations_frame = ctk.CTkFrame(frame, fg_color="transparent")
        operations_frame.grid(row=2, column=0, sticky="nsew", pady=10)
        operations_frame.grid_columnconfigure(0, weight=1)

        self.step4_buttons = []

        # Flash Button
        btn_frame = ctk.CTkFrame(operations_frame, fg_color="transparent")
        btn_frame.grid(row=0, column=0, sticky="nsew", padx=100, pady=20)
        btn_frame.grid_columnconfigure(0, weight=1)
        btn_frame.grid_rowconfigure(0, weight=1)
        
        btn = ctk.CTkButton(
            btn_frame,
            text="🚀 Flash to /dev/emmc0",
            height=60,
            width=400,
            corner_radius=10,
            fg_color="#E74C3C",
            hover_color="#C0392B",
            text_color="white",
            font=("Arial", 16, "bold")
        )
        btn.pack(fill="both", expand=True, padx=5, pady=5)
        self.step4_buttons.append(btn)
        self.set_operation_button_idle(btn)
        btn.configure(command=lambda b=btn: self.run_operation_with_status(self.flash_to_emmc0_step4, b))
        
        btn.bind("<Enter>", lambda e: self.status_label.configure(text="🛈 Flash extracted image to /dev/emmc0"))
        btn.bind("<Leave>", lambda e: self.status_label.configure(
            text=f"Ready        Project: {self.selected_project_path}        Mode: Manufacturing        User: debian        Board: {self.board_ip if self.board_connected else 'Not Connected'}"
        ))

        # Navigation buttons
        nav_frame = ctk.CTkFrame(frame, fg_color="transparent")
        nav_frame.grid(row=3, column=0, sticky="ew", pady=(30, 0))
        
        ctk.CTkButton(
            nav_frame,
            text="← Back to Step 3",
            width=150,
            height=32,
            fg_color="#4A9FD8",
            hover_color="#3A8FC8",
            text_color="white",
            font=("Arial", 12, "bold"),
            command=lambda: self.show_step("step_3")
        ).pack(side="left", padx=5)
        
        ctk.CTkButton(
            nav_frame,
            text="Next → Step 5",
            width=110,
            height=32,
            fg_color="#4A9FD8",
            hover_color="#3A8FC8",
            text_color="white",
            font=("Arial", 12, "bold"),
            command=lambda: self.show_step("step_5")
        ).pack(side="right", padx=5)

    def flash_to_emmc0_step4(self):
        """Handle Flash to /dev/emmc0 operation - Step 4 using saved Custom Image."""
        self.add_log("="*60, "INFO")
        self.add_log("STEP 4: FLASH TO /dev/emmc0", "INFO")
        self.add_log("="*60, "INFO")
        
        if not self.board_connected:
            self.add_log("Board not connected. Please connect to board first.", "ERROR")
            return False
        
        file_path = self.get_saved_image_path("custom_image")
        if not file_path:
            return False
        
        board_ip = self.board_ip
        file_name = os.path.basename(file_path)
        file_size_gb = os.path.getsize(file_path) / (1024 * 1024 * 1024)
        self.add_log(f"Using saved Custom Image: {file_path}", "INFO")
        
        if not messagebox.askyesno(
            "Confirm Flash Operation",
            f"Flash {file_name} to /dev/emmc0?\n\n"
            f"Size: {file_size_gb:.2f} GB\n\n"
            "This will erase /dev/emmc0."
        ):
            self.add_log("Flash operation cancelled by user", "WARNING")
            return False
        
        self.status_label.configure(text="⏳ Starting flash operation...")
        result = self.backend.step4_complete_operation(file_path, board_ip)
        
        if result:
            self.add_log("STEP 4 COMPLETE: FLASH OPERATION SUCCESSFUL!", "SUCCESS")
            self.status_label.configure(text="✅ Flash to /dev/emmc0 completed")
        else:
            self.add_log("✗ Step 4 flash operation failed!", "ERROR")
            self.status_label.configure(text="❌ Flash operation failed")
            messagebox.showerror("Flash Failed", "Step 4 flash operation failed!\n\nPlease check the logs for details.")
        
        return result

    # ================= STEP 5: PROCESSING =================

    def show_step5_processing(self):
        """Step 5: Customer Release TDA4 NOR"""
        frame = ctk.CTkFrame(self.content, fg_color="transparent")
        frame.pack(fill="both", expand=True, pady=(20, 0))
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(0, weight=0)
        frame.grid_rowconfigure(1, weight=1)
        frame.grid_rowconfigure(2, weight=0)

        title_text = "Step 5: Customer Release TDA4 NOR"
        if self.board_connected:
            title_text += f" (Board: {self.board_ip})"
        else:
            title_text += " (Board: Not Connected - Please Connect First)"
        
        ctk.CTkLabel(
            frame,
            text=title_text,
            font=("Arial", 20, "bold"),
            text_color="black"
        ).grid(row=0, column=0, sticky="w", pady=(0, 18))

        # Description frame
        desc_frame = ctk.CTkFrame(frame, fg_color="#F8F9FA", corner_radius=10, border_width=1, border_color="#D1D1D1")
        desc_frame.grid(row=1, column=0, sticky="ew", pady=10, padx=5)
        desc_frame.grid_columnconfigure(0, weight=1)
        
        ctk.CTkLabel(
            desc_frame,
            text="📋 Customer Release TDA4 NOR Steps",
            font=("Arial", 16, "bold"),
            text_color="black"
        ).grid(row=0, column=0, sticky="w", padx=15, pady=(15, 10))
        
        steps = [
            "1️⃣ Transfer image file to /tmp/ on the board",
            "2️⃣ Wait for 2 minutes (preparation time)",
            "3️⃣ Erase /dev/fs1 partition",
            "4️⃣ Flash image to /dev/fs1 with 64k block size"
        ]
        
        for i, step in enumerate(steps):
            ctk.CTkLabel(
                desc_frame,
                text=step,
                font=("Arial", 13),
                text_color="#333333"
            ).grid(row=i+1, column=0, sticky="w", padx=15, pady=4)
        
        ctk.CTkLabel(
            desc_frame,
            text="⚠️ Warning: This will erase all data on /dev/fs1!",
            font=("Arial", 13, "bold"),
            text_color="#E74C3C"
        ).grid(row=5, column=0, sticky="w", padx=15, pady=(10, 15))
        
        ctk.CTkLabel(
            desc_frame,
            text="⏱️ The wait time of 2 minutes is required for system preparation.",
            font=("Arial", 12),
            text_color="#F39C12"
        ).grid(row=6, column=0, sticky="w", padx=15, pady=(0, 15))

        # Operations Container - Centered
        operations_frame = ctk.CTkFrame(frame, fg_color="transparent")
        operations_frame.grid(row=2, column=0, sticky="nsew", pady=10)
        operations_frame.grid_columnconfigure(0, weight=1)

        self.step5_buttons = []

        # Flash Button
        btn_frame = ctk.CTkFrame(operations_frame, fg_color="transparent")
        btn_frame.grid(row=0, column=0, sticky="nsew", padx=100, pady=20)
        btn_frame.grid_columnconfigure(0, weight=1)
        btn_frame.grid_rowconfigure(0, weight=1)
        
        btn = ctk.CTkButton(
            btn_frame,
            text="🚀 Customer Release TDA4 NOR",
            height=60,
            width=400,
            corner_radius=10,
            fg_color="#9B59B6",
            hover_color="#8E44AD",
            text_color="white",
            font=("Arial", 16, "bold")
        )
        btn.pack(fill="both", expand=True, padx=5, pady=5)
        self.step5_buttons.append(btn)
        self.set_operation_button_idle(btn)
        btn.configure(command=lambda b=btn: self.run_operation_with_status(self.customer_release_tda4_nor, b))
        
        btn.bind("<Enter>", lambda e: self.status_label.configure(text="🛈 Flash image to /dev/fs1 with 64k block size"))
        btn.bind("<Leave>", lambda e: self.status_label.configure(
            text=f"Ready        Project: {self.selected_project_path}        Mode: Manufacturing        User: debian        Board: {self.board_ip if self.board_connected else 'Not Connected'}"
        ))

        # Navigation buttons
        nav_frame = ctk.CTkFrame(frame, fg_color="transparent")
        nav_frame.grid(row=3, column=0, sticky="ew", pady=(30, 0))
        
        ctk.CTkButton(
            nav_frame,
            text="← Back to Step 4",
            width=150,
            height=32,
            fg_color="#4A9FD8",
            hover_color="#3A8FC8",
            text_color="white",
            font=("Arial", 12, "bold"),
            command=lambda: self.show_step("step_4")
        ).pack(side="left", padx=5)
        
        ctk.CTkButton(
            nav_frame,
            text="Next → Step 6",
            width=110,
            height=32,
            fg_color="#4A9FD8",
            hover_color="#3A8FC8",
            text_color="white",
            font=("Arial", 12, "bold"),
            command=lambda: self.show_step("step_6")
        ).pack(side="right", padx=5)

    def customer_release_tda4_nor(self):
        """Handle Customer Release TDA4 NOR operation - Step 5 using saved eMMC Image."""
        self.add_log("="*60, "INFO")
        self.add_log("STEP 5: CUSTOMER RELEASE TDA4 NOR", "INFO")
        self.add_log("="*60, "INFO")
        
        if not self.board_connected:
            self.add_log("Board not connected. Please connect to board first.", "ERROR")
            return False
        
        file_path = self.get_saved_image_path("emmc_image")
        if not file_path:
            return False
        
        board_ip = self.board_ip
        file_name = os.path.basename(file_path)
        file_size_gb = os.path.getsize(file_path) / (1024 * 1024 * 1024)
        self.add_log(f"Using saved eMMC Image: {file_path}", "INFO")
        
        if not messagebox.askyesno(
            "Confirm Customer Release TDA4 NOR",
            f"Use {file_name} for Step 5?\n\n"
            f"Size: {file_size_gb:.2f} GB\n\n"
            "This will erase /dev/fs1."
        ):
            self.add_log("Customer Release TDA4 NOR cancelled by user", "WARNING")
            return False
        
        self.status_label.configure(text="⏳ Starting Customer Release TDA4 NOR...")
        result = self.backend.step5_customer_release_tda4_nor(file_path, board_ip)
        
        if result:
            self.add_log("STEP 5 COMPLETE: CUSTOMER RELEASE TDA4 NOR SUCCESSFUL!", "SUCCESS")
            self.status_label.configure(text="✅ Customer Release TDA4 NOR completed")
        else:
            self.add_log("✗ Step 5 Customer Release TDA4 NOR failed!", "ERROR")
            self.status_label.configure(text="❌ Customer Release TDA4 NOR failed")
            messagebox.showerror("Step 5 Failed", "Customer Release TDA4 NOR failed!\n\nPlease check the logs for details.")
        
        return result

    # ================= STEP 6: COMPLETE =================

    def show_step6_complete(self):
        """Step 6: Complete"""
        frame = ctk.CTkFrame(self.content, fg_color="transparent")
        frame.pack(fill="both", expand=True, pady=(20, 0))
        
        ctk.CTkLabel(
            frame,
            text="✓ Setup Complete!",
            font=("Arial", 28, "bold"),
            text_color="#2ECC71"
        ).pack(anchor="w", pady=(50, 20))
        
        ctk.CTkLabel(
            frame,
            text="All manufacturing steps have been completed successfully.",
            font=("Arial", 16),
            text_color="black"
        ).pack(anchor="w", pady=10)
        
        nav_frame = ctk.CTkFrame(frame, fg_color="transparent")
        nav_frame.pack(fill="x", pady=(30, 0))
        
        ctk.CTkButton(
            nav_frame,
            text="← Back to Step 5",
            width=150,
            height=40,
            fg_color="#4A9FD8",
            hover_color="#3A8FC8",
            text_color="white",
            font=("Arial", 13, "bold"),
            command=lambda: self.show_step("step_5")
        ).pack(side="left", padx=5)
        
        ctk.CTkButton(
            nav_frame,
            text="Finish",
            width=150,
            height=40,
            fg_color="#2ECC71",
            hover_color="#27AE60",
            text_color="white",
            font=("Arial", 13, "bold"),
            command=self.finish_setup
        ).pack(side="right", padx=5)

    def finish_setup(self):
        """Handle finish button"""
        self.add_log("Setup completed", "SUCCESS")
        # Close SSH connections
        self.backend.close_ssh_connections()
        messagebox.showinfo("Success", "Manufacturing setup completed!")

    # ================= TRACE LOG FUNCTIONS =================
    
    def add_log(self, message, level="INFO"):
        """Add a log message to the trace log window"""
        level = str(level).upper()
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        log_line = f"[{timestamp}][{level}] - {message}\n"
        
        if hasattr(self, 'log_text'):
            self.log_text.configure(state="normal")
            self.log_text.insert("end", log_line)
            self.log_text.see("end")
            self.log_text.configure(state="disabled")
        
        if self.app is not None and hasattr(self.app, "write_log"):
            try:
                self.app.write_log(message, level)
            except Exception:
                pass

    def clear_logs(self):
        """Clear all logs from the trace log window"""
        if hasattr(self, 'log_text'):
            self.log_text.configure(state="normal")
            self.log_text.delete("1.0", "end")
            self.log_text.configure(state="disabled")
            self.add_log("Trace logs cleared", "INFO")

    def sync_app_logs(self, reset=False):
        """Sync logs from main app trace box (if available)"""
        if self.app is None or not hasattr(self.app, "trace_box"):
            return
        
        try:
            app_text = self.app.trace_box.get("1.0", "end-1c")
            if not app_text:
                return
            
            if reset:
                self.log_text.configure(state="normal")
                self.log_text.delete("1.0", "end")
                self.log_text.insert("end", app_text.rstrip() + "\n")
                self.log_text.see("end")
                self.log_text.configure(state="disabled")
            else:
                if not hasattr(self, '_last_synced_log'):
                    self._last_synced_log = app_text
                    return
                
                if app_text != self._last_synced_log:
                    if app_text.startswith(self._last_synced_log):
                        new_part = app_text[len(self._last_synced_log):]
                    else:
                        new_part = app_text
                    
                    if new_part.strip():
                        self.log_text.configure(state="normal")
                        self.log_text.insert("end", new_part.rstrip() + "\n")
                        self.log_text.see("end")
                        self.log_text.configure(state="disabled")
                    
                    self._last_synced_log = app_text
        except Exception:
            pass

    def show_view(self, view_name="new_project"):
        """Called when this view is shown"""
        self.sync_app_logs(reset=False)
        if not self._opened_once:
            self._opened_once = True
            return
        self.add_log("Manufacturing screen opened", "INFO")