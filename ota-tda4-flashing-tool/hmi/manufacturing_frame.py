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
        self.board_connected = False
        self.board_ip = None
        self.current_operation_index = 0  # Track which operation is being executed
        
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
        sidebar.grid_rowconfigure(10, weight=1)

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
            text="🔌 Connect to Board",
            anchor="w",
            height=42,
            corner_radius=6,
            fg_color="#2ECC71",
            hover_color="#27AE60",
            text_color="white",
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
                state="disabled"  # Initially disabled until board is connected
            )
            btn.grid(row=i, column=0, sticky="ew", padx=12, pady=(0, 4))
            self.step_buttons.append(btn)

        # Sidebar Status
        self.sidebar_status = ctk.CTkLabel(
            sidebar,
            text="🔴 Board Not Connected",
            font=("Arial", 13),
            text_color="#E74C3C",
            anchor="w"
        )
        self.sidebar_status.grid(row=12, column=0, sticky="ew", padx=32, pady=(0, 22))

        # ================= RIGHT PAGE =================
        self.page = ctk.CTkFrame(self, fg_color="#F2F2F2", corner_radius=0)
        self.page.grid(row=0, column=1, sticky="nsew")
        self.page.grid_columnconfigure(0, weight=1)
        self.page.grid_rowconfigure(0, weight=0)
        self.page.grid_rowconfigure(1, weight=1)
        self.page.grid_rowconfigure(2, weight=0)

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

        # Scrollable content area
        self.scrollable_frame = ctk.CTkScrollableFrame(
            self.page,
            fg_color="transparent",
            corner_radius=0
        )
        self.scrollable_frame.grid(row=1, column=0, sticky="nsew", padx=28, pady=(0, 8))
        self.scrollable_frame.grid_columnconfigure(0, weight=1)
        self.scrollable_frame.grid_rowconfigure(0, weight=1)

        # Content container
        self.content = ctk.CTkFrame(self.scrollable_frame, fg_color="transparent")
        self.content.grid(row=0, column=0, sticky="nsew")
        self.content.grid_columnconfigure(0, weight=1)
        self.content.grid_rowconfigure(0, weight=1)
        self.content.grid_rowconfigure(1, weight=0)

        # ================= TRACE LOGS WINDOW =================
        self.log_box = ctk.CTkFrame(
            self.content,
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
            text="Ready        Project: Not Selected        Mode: Manufacturing        User: Operator        Board: Not Connected",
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
            if widget != self.log_box:
                widget.destroy()

    def show_step(self, step_name):
        """Display the appropriate step view in the right panel"""
        self.clear_content()
        self.current_step = step_name

        # Update button colors
        # Project Selection
        if step_name == "project_selection":
            self.project_selection_btn.configure(fg_color="#4A9FD8", hover_color="#3A8FC8", text_color="white")
        else:
            self.project_selection_btn.configure(fg_color="#BFBFBF", hover_color="#D1D1D1", text_color="black")
        
        # Connect Board
        if step_name == "connect_board":
            self.connect_board_btn.configure(fg_color="#2ECC71", hover_color="#27AE60", text_color="white")
        else:
            if self.board_connected:
                self.connect_board_btn.configure(fg_color="#2ECC71", hover_color="#27AE60", text_color="white")
            else:
                self.connect_board_btn.configure(fg_color="#BFBFBF", hover_color="#D1D1D1", text_color="black")
        
        # Step buttons
        for i, btn in enumerate(self.step_buttons, start=1):
            if step_name == f"step_{i}":
                btn.configure(fg_color="#4A9FD8", hover_color="#3A8FC8", text_color="white")
            else:
                btn.configure(fg_color="#BFBFBF", hover_color="#D1D1D1", text_color="black")

        # Show appropriate view
        if step_name == "project_selection":
            self.show_project_selection()
            self.header_label.configure(text="Project Selection")
        elif step_name == "connect_board":
            self.show_connect_board()
            self.header_label.configure(text="Connect to Board")
        elif step_name == "step_1":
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

    def show_connect_board(self):
        """Show the Connect to Board screen with REAL hardware detection and scanning"""
        frame = ctk.CTkFrame(self.content, fg_color="transparent")
        frame.grid(row=0, column=0, sticky="nsew", pady=(20, 0))
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(0, weight=0)
        frame.grid_rowconfigure(1, weight=0)
        frame.grid_rowconfigure(2, weight=0)
        frame.grid_rowconfigure(3, weight=0)
        frame.grid_rowconfigure(4, weight=0)
        frame.grid_rowconfigure(5, weight=0)
        frame.grid_rowconfigure(6, weight=1)

        # Title
        ctk.CTkLabel(
            frame,
            text="🔌 Connect to Board",
            font=("Arial", 24, "bold"),
            text_color="black"
        ).grid(row=0, column=0, sticky="w", pady=(0, 15))

        # Description
        ctk.CTkLabel(
            frame,
            text="Scan for boards and connect to the target board to enable manufacturing operations",
            font=("Arial", 14),
            text_color="#555555"
        ).grid(row=1, column=0, sticky="w", pady=(0, 25))

        # Scan & Connect Section
        scan_frame = ctk.CTkFrame(frame, fg_color="#F8F9FA", corner_radius=10, border_width=1, border_color="#D1D1D1")
        scan_frame.grid(row=2, column=0, sticky="ew", pady=10, padx=5)
        scan_frame.grid_columnconfigure(0, weight=1)
        scan_frame.grid_columnconfigure(1, weight=0)

        ctk.CTkLabel(
            scan_frame,
            text="🔍 Scan Network for Boards",
            font=("Arial", 14, "bold"),
            text_color="black"
        ).grid(row=0, column=0, sticky="w", padx=15, pady=(10, 5))

        self.scan_status_label = ctk.CTkLabel(
            scan_frame,
            text="Click 'Scan' to detect available boards on the network",
            font=("Arial", 12),
            text_color="#666666"
        )
        self.scan_status_label.grid(row=1, column=0, sticky="w", padx=15, pady=(0, 5))

        # Scan Button
        self.scan_btn = ctk.CTkButton(
            scan_frame,
            text="🔍 Scan for Boards",
            width=150,
            height=35,
            fg_color="#4A9FD8",
            hover_color="#3A8FC8",
            text_color="white",
            font=("Arial", 12, "bold"),
            command=self.scan_for_boards
        )
        self.scan_btn.grid(row=0, column=1, rowspan=2, sticky="e", padx=15, pady=10)

        # Detected Boards List
        self.boards_frame = ctk.CTkFrame(frame, fg_color="transparent")
        self.boards_frame.grid(row=3, column=0, sticky="ew", pady=10)
        self.boards_frame.grid_columnconfigure(0, weight=1)

        # IP Address Selection
        ip_frame = ctk.CTkFrame(frame, fg_color="transparent")
        ip_frame.grid(row=4, column=0, sticky="w", pady=10)
        
        ctk.CTkLabel(
            ip_frame,
            text="Select Board IP:",
            font=("Arial", 14, "bold"),
            text_color="black"
        ).pack(side="left", padx=(0, 15))

        # IP Address dropdown - initially empty
        self.ip_var = ctk.StringVar(value="Select an IP...")
        self.ip_dropdown = ctk.CTkOptionMenu(
            ip_frame,
            values=["Select an IP..."],
            variable=self.ip_var,
            width=200,
            height=35,
            fg_color="white",
            button_color="#4A9FD8",
            button_hover_color="#3A8FC8",
            text_color="black",
            font=("Arial", 14)
        )
        self.ip_dropdown.pack(side="left", padx=5)

        # Connection Status
        self.connection_status_frame = ctk.CTkFrame(frame, fg_color="transparent")
        self.connection_status_frame.grid(row=5, column=0, sticky="w", pady=15)
        
        self.connection_status_label = ctk.CTkLabel(
            self.connection_status_frame,
            text="⚪ Not Connected",
            font=("Arial", 14, "bold"),
            text_color="#95A5A6"
        )
        self.connection_status_label.pack(side="left", padx=(0, 20))

        # Connect Button
        self.connect_btn = ctk.CTkButton(
            frame,
            text="🔌 Connect & Test",
            width=200,
            height=45,
            fg_color="#2ECC71",
            hover_color="#27AE60",
            text_color="white",
            font=("Arial", 14, "bold"),
            command=self.connect_to_board,
            state="disabled"  # Disabled until board is selected
        )
        self.connect_btn.grid(row=6, column=0, sticky="w", pady=10)

        # Board info
        self.board_info_label = ctk.CTkLabel(
            frame,
            text="🔍 Instructions:\n"
                "  1. Click 'Scan for Boards' to detect available boards\n"
                "  2. Select a board from the dropdown\n"
                "  3. Click 'Connect & Test' to verify connection\n"
                "  4. Connection requires: Ping + SSH",
            font=("Arial", 12),
            text_color="#555555"
        )
        self.board_info_label.grid(row=7, column=0, sticky="w", pady=(10, 0))

    def scan_for_boards(self):
        """Scan for available boards on the network"""
        self.add_log("="*60, "INFO")
        self.add_log("SCANNING NETWORK FOR BOARDS", "INFO")
        self.add_log("="*60, "INFO")
        
        self.scan_status_label.configure(text="⏳ Scanning network...", text_color="#F39C12")
        self.scan_btn.configure(state="disabled", text="⏳ Scanning...")
        self.update_idletasks()
        
        # Clear previous detected boards
        for widget in self.boards_frame.winfo_children():
            widget.destroy()
        
        # Scan network
        detected_ips = self.backend.scan_network_for_boards("192.168.1.")
        
        if detected_ips:
            ip_options = ["Select an IP..."] + detected_ips
            self.ip_dropdown.configure(values=ip_options)
            self.ip_var.set(detected_ips[0])
            self.connect_btn.configure(state="normal")
            
            self.scan_status_label.configure(
                text=f"✅ Found {len(detected_ips)} board(s) on the network",
                text_color="#2ECC71"
            )
            
            # Show detected boards in a list
            for i, ip in enumerate(detected_ips):
                board_frame = ctk.CTkFrame(self.boards_frame, fg_color="#E8F5E9", corner_radius=5)
                board_frame.grid(row=i, column=0, sticky="ew", pady=2, padx=5)
                board_frame.grid_columnconfigure(0, weight=1)
                board_frame.grid_columnconfigure(1, weight=0)
                
                ctk.CTkLabel(
                    board_frame,
                    text=f"🟢 {ip}",
                    font=("Arial", 12, "bold"),
                    text_color="#2ECC71"
                ).grid(row=0, column=0, sticky="w", padx=10, pady=5)
                
                ctk.CTkLabel(
                    board_frame,
                    text="Online",
                    font=("Arial", 10),
                    text_color="#2ECC71"
                ).grid(row=0, column=1, sticky="e", padx=10, pady=5)
            
            self.add_log(f"Scan complete: Found {len(detected_ips)} board(s)", "SUCCESS")
            messagebox.showinfo(
                "Scan Complete",
                f"Found {len(detected_ips)} board(s) on the network.\n\n"
                f"Detected IPs: {', '.join(detected_ips)}\n\n"
                "Please select a board and click Connect."
            )
        else:
            self.scan_status_label.configure(
                text="❌ No boards found. Please check network connection.",
                text_color="#E74C3C"
            )
            self.connect_btn.configure(state="disabled")
            self.add_log("Scan complete: No boards found", "ERROR")
            messagebox.showerror(
                "No Boards Found",
                "No boards found on the network.\n\n"
                "Please check:\n"
                "• Board is powered on\n"
                "• Ethernet cable is connected\n"
                "• Network is configured properly"
            )
        
        self.scan_btn.configure(state="normal", text="🔍 Scan for Boards")

    def connect_to_board(self):
        """
        REAL BOARD CONNECTION with hardware detection
        - Pings the board
        - Tests SSH connection
        - Only proceeds if both are successful
        """
        self.add_log("="*60, "INFO")
        self.add_log("REAL BOARD CONNECTION", "INFO")
        self.add_log("="*60, "INFO")
        
        # Get selected IP
        ip = self.ip_var.get()
        if not ip or ip == "Select an IP...":
            messagebox.showwarning("Warning", "Please select a board IP address")
            return
        
        self.add_log(f"Attempting to connect to board at IP: {ip}", "INFO")
        self.status_label.configure(text=f"⏳ Testing connection to {ip}...")
        self.connect_btn.configure(text="⏳ Testing...", state="disabled")
        self.connection_status_label.configure(text="⏳ Testing connection...", text_color="#F39C12")
        
        self.update_idletasks()
        
        try:
            # Step 1: Ping the board
            self.add_log("Step 1: Pinging board...", "INFO")
            ping_success, ping_msg = self.backend.ping_host_real(ip)
            
            if not ping_success:
                self.add_log(f"✗ Ping failed: {ping_msg}", "ERROR")
                self.connection_status_label.configure(text="❌ Network Unreachable", text_color="#E74C3C")
                self.status_label.configure(text=f"❌ Cannot reach {ip}")
                self.connect_btn.configure(text="🔌 Connect & Test", state="normal")
                
                messagebox.showerror(
                    "Network Error",
                    f"Cannot reach board at {ip}.\n\n"
                    "Please check:\n"
                    "• Board is powered on\n"
                    "• Ethernet cable is connected\n"
                    "• IP address is correct\n"
                    "• Network is configured properly\n\n"
                    f"Error: {ping_msg}"
                )
                return
            
            self.add_log(f"✓ Ping successful: {ping_msg}", "SUCCESS")
            self.connection_status_label.configure(text="⏳ Testing SSH...", text_color="#F39C12")
            self.status_label.configure(text=f"⏳ Testing SSH on {ip}...")
            self.update_idletasks()
            
            # Step 2: Test SSH connection
            self.add_log("Step 2: Testing SSH connection...", "INFO")
            ssh_success, ssh_msg = self.backend.test_ssh_connection_real(ip)
            
            if not ssh_success:
                self.add_log(f"✗ SSH failed: {ssh_msg}", "ERROR")
                self.connection_status_label.configure(text="❌ SSH Failed", text_color="#E74C3C")
                self.status_label.configure(text=f"❌ SSH connection to {ip} failed")
                self.connect_btn.configure(text="🔌 Connect & Test", state="normal")
                
                messagebox.showerror(
                    "SSH Connection Failed",
                    f"SSH connection to {ip} failed.\n\n"
                    "Please check:\n"
                    "• SSH service is running on board\n"
                    "• Correct username/password (default: root)\n"
                    "• Firewall is not blocking SSH\n"
                    "• Board is ready for SSH connections\n\n"
                    f"Error: {ssh_msg}"
                )
                return
            
            self.add_log(f"✓ SSH successful: {ssh_msg}", "SUCCESS")
            
            # Connection successful
            self.board_connected = True
            self.board_ip = ip
            
            self.add_log("="*60, "SUCCESS")
            self.add_log(f"✓ SUCCESSFULLY CONNECTED TO BOARD AT {ip}", "SUCCESS")
            self.add_log("="*60, "SUCCESS")
            
            # Update UI
            self.connection_status_label.configure(text=f"✅ Connected to {ip}", text_color="#2ECC71")
            self.status_label.configure(text=f"✅ Connected to {ip}")
            self.connect_btn.configure(text="✅ Connected", fg_color="#2ECC71", state="normal")
            self.sidebar_status.configure(text=f"🟢 Board Connected: {ip}", text_color="#2ECC71")
            self.scan_status_label.configure(
                text=f"✅ Board connected at {ip} - Ready for operations",
                text_color="#2ECC71"
            )
            
            # Enable step buttons
            for btn in self.step_buttons:
                btn.configure(state="normal")
            
            # Show board info
            self.board_info_label.configure(
                text=f"✅ Board connected successfully!\n"
                    f"   IP: {ip}\n"
                    f"   Status: Ready for manufacturing operations\n"
                    f"   Connection: SSH via Ethernet\n"
                    f"   SSH: Verified"
            )
            
            # Show success popup
            messagebox.showinfo(
                "Connection Successful",
                f"✅ Successfully connected to board at {ip}!\n\n"
                "Network: ✓ Reachable\n"
                "SSH: ✓ Connected\n\n"
                "Click OK to proceed to Step 1."
            )
            
            # Auto-navigate to Step 1
            self.add_log("Auto-navigating to Step 1...", "INFO")
            self.show_step("step_1")
            
            # Auto-execute all Step 1 operations with visual progress
            self.after(500, self.auto_execute_step1_operations)
            
        except Exception as e:
            self.add_log(f"✗ Connection error: {str(e)}", "ERROR")
            self.connection_status_label.configure(text="❌ Connection Error", text_color="#E74C3C")
            self.status_label.configure(text=f"❌ Error connecting to {ip}")
            self.connect_btn.configure(text="🔌 Connect & Test", state="normal")
        
            messagebox.showerror("Connection Error", f"Error connecting to board: {str(e)}")
    def auto_execute_step1_operations(self):
        """Auto-execute all Step 1 operations with visual progress"""
        self.add_log("="*60, "INFO")
        self.add_log("AUTO-EXECUTING STEP 1 OPERATIONS", "INFO")
        self.add_log("="*60, "INFO")
        
        # Execute operations one by one with visual highlighting
        self.execute_next_operation(0)

    def execute_next_operation(self, index):
        """Execute the next operation in sequence with visual feedback"""
        if index >= 5:  # All 5 operations completed
            self.add_log("="*60, "SUCCESS")
            self.add_log("ALL STEP 1 OPERATIONS COMPLETED!", "SUCCESS")
            self.add_log("="*60, "SUCCESS")
            self.highlight_completed_buttons()
            # Auto-navigate to Step 2
            self.after(1000, lambda: self.show_step("step_2"))
            return
        
        # Define operations
        operations = [
            {
                "name": "Delete Complete EMMC",
                "func": self.delete_complete_emmc,
                "log": "Deleting complete EMMC...",
                "cmd": "dd if=/dev/zero of=/dev/emmc0 bs=1M status=progress"
            },
            {
                "name": "Set Unlock Boot0 & Boot1",
                "func": self.set_unlock_boot,
                "log": "Unlocking Boot0 and Boot1 partitions...",
                "cmd": "./qnx_emmc_ext_csd_aptiv -w 179 0x49"
            },
            {
                "name": "Set Boot Conditions",
                "func": self.set_boot_conditions,
                "log": "Configuring boot conditions...",
                "cmd": "./qnx_emmc_ext_csd_aptiv -w 177 0x55"
            },
            {
                "name": "File Transfer",
                "func": self.file_transfer,
                "log": "Selecting file to transfer...",
                "cmd": "scp -o StrictHostKeyChecking=no file root@board:/tmp/"
            },
            {
                "name": "DD Operation",
                "func": self.dd_operation,
                "log": "Performing DD operation...",
                "cmd": "dd if=/dev/zero of=/dev/emmc bs=1M status=progress"
            }
        ]
        
        op = operations[index]
        
        # Highlight the current button (yellow/orange for "in progress")
        self.highlight_operation_button(index, "in_progress")
        
        # Log the operation
        self.add_log(f"▶ Executing: {op['name']}", "INFO")
        self.add_log(f"   Command: {op['cmd']}", "INFO")
        self.status_label.configure(text=f"⏳ {op['name']}...")
        
        # Execute the operation
        op["func"]()
        
        # Mark as completed (green)
        self.highlight_operation_button(index, "completed")
        self.add_log(f"✓ {op['name']} completed successfully", "SUCCESS")
        self.status_label.configure(text=f"✅ {op['name']} completed")
        
        # Wait before executing next operation
        self.after(500, lambda: self.execute_next_operation(index + 1))

    def highlight_operation_button(self, index, state):
        """Highlight a specific operation button in Step 1"""
        if hasattr(self, 'operation_buttons') and index < len(self.operation_buttons):
            btn = self.operation_buttons[index]
            if state == "in_progress":
                btn.configure(fg_color="#F39C12", hover_color="#E67E22", text_color="white")
                current_text = btn.cget('text')
                if "⏳" not in current_text:
                    btn.configure(text=f"⏳ {current_text}")
            elif state == "completed":
                btn.configure(fg_color="#2ECC71", hover_color="#27AE60", text_color="white")
                current_text = btn.cget('text')
                if "⏳" in current_text:
                    current_text = current_text.replace("⏳", "").strip()
                if "✅" not in current_text:
                    btn.configure(text=f"✅ {current_text}")

    def highlight_completed_buttons(self):
        """Highlight all step buttons as completed"""
        for btn in self.step_buttons:
            btn.configure(fg_color="#2ECC71", hover_color="#27AE60", text_color="white")

    def show_project_selection(self):
        """Show the project selection view"""
        project_box = ctk.CTkFrame(self.content, fg_color="transparent", corner_radius=0)
        project_box.grid(row=0, column=0, sticky="nsew", pady=(20, 0))
        project_box.grid_columnconfigure(0, weight=1)
        project_box.grid_columnconfigure(1, weight=0)
        project_box.grid_columnconfigure(2, weight=0)
        project_box.grid_columnconfigure(3, weight=0)
        project_box.grid_columnconfigure(4, weight=0)

        ctk.CTkLabel(
            project_box,
            text="Project Selection",
            font=("Arial", 22, "bold"),
            text_color="black"
        ).grid(row=0, column=0, columnspan=5, sticky="n", pady=(0, 38))

        ctk.CTkLabel(
            project_box,
            text="Project Folder:",
            font=("Arial", 14),
            text_color="black"
        ).grid(row=1, column=0, sticky="e", padx=(0, 10), pady=8)

        self.folder_entry = ctk.CTkEntry(
            project_box,
            width=620,
            height=40,
            fg_color="white",
            border_color="#9CA3AF",
            border_width=2,
            text_color="black",
            font=("Arial", 14),
            placeholder_text="Select project folder"
        )
        self.folder_entry.grid(row=1, column=1, columnspan=2, sticky="ew", padx=(0, 24), pady=8)

        self.browse_btn = ctk.CTkButton(
            project_box,
            text="Browse",
            width=135,
            height=40,
            fg_color="#4A9FD8",
            hover_color="#3A8FC8",
            text_color="white",
            font=("Arial", 13, "bold"),
            command=self.browse_folder
        )
        self.browse_btn.grid(row=1, column=3, sticky="w", pady=8)

        button_row = ctk.CTkFrame(project_box, fg_color="transparent")
        button_row.grid(row=2, column=0, columnspan=5, sticky="n", pady=(22, 8))

        ctk.CTkButton(
            button_row,
            text="Back",
            width=150,
            height=40,
            fg_color="#4A9FD8",
            hover_color="#3A8FC8",
            text_color="white",
            font=("Arial", 13, "bold"),
            command=self.on_back
        ).grid(row=0, column=0, padx=15)

        ctk.CTkButton(
            button_row,
            text="Apply Settings",
            width=180,
            height=40,
            fg_color="#4A9FD8",
            hover_color="#3A8FC8",
            text_color="white",
            font=("Arial", 13, "bold"),
            command=self.apply_settings
        ).grid(row=0, column=1, padx=15)

        ctk.CTkButton(
            button_row,
            text="Next → Connect Board",
            width=180,
            height=40,
            fg_color="#2ECC71",
            hover_color="#27AE60",
            text_color="white",
            font=("Arial", 13, "bold"),
            command=lambda: self.show_step("connect_board")
        ).grid(row=0, column=2, padx=15)

    def show_step1_setup(self):
        """Step 1: Manufacturing Operations with 5 buttons - Compact version"""
        frame = ctk.CTkFrame(self.content, fg_color="transparent")
        frame.grid(row=0, column=0, sticky="nsew", pady=(20, 0))
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(0, weight=0)
        frame.grid_rowconfigure(1, weight=1)
        frame.grid_rowconfigure(2, weight=0)

        title_text = "Manufacturing Operations"
        if self.board_connected:
            title_text += f" (Board: {self.board_ip})"
        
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
        operations = [
            {
                "name": "Delete Complete EMMC",
                "icon": "🗑️",
                "color": "#E74C3C",
                "hover": "#C0392B",
                "command": self.delete_complete_emmc,
                "tooltip": "Delete complete EMMC using dd command"
            },
            {
                "name": "Set Unlock Boot0 & Boot1",
                "icon": "🔓",
                "color": "#F39C12",
                "hover": "#E67E22",
                "command": self.set_unlock_boot,
                "tooltip": "Unlock boot0 and boot1 partitions"
            },
            {
                "name": "Set Boot Conditions",
                "icon": "⚙️",
                "color": "#3498DB",
                "hover": "#2980B9",
                "command": self.set_boot_conditions,
                "tooltip": "Configure boot conditions"
            },
            {
                "name": "File Transfer",
                "icon": "📁",
                "color": "#000080",
                "hover": "#27AE60",
                "command": self.file_transfer,
                "tooltip": "Transfer files between locations"
            },
            {
                "name": "DD Operation",
                "icon": "💾",
                "color": "#9B59B6",
                "hover": "#8E44AD",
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
                height=50,
                width=250,
                corner_radius=8,
                fg_color=op["color"],
                hover_color=op["hover"],
                text_color="white",
                font=("Arial", 12, "bold"),
                command=op["command"]
            )
            btn.pack(fill="both", expand=True, padx=3, pady=3)
            self.operation_buttons.append(btn)
            
            btn.bind("<Enter>", lambda e, msg=op["tooltip"]: self.status_label.configure(text=f"🛈 {msg}"))
            btn.bind("<Leave>", lambda e: self.status_label.configure(
                text=f"Ready        Project: {self.selected_project_path}        Mode: Manufacturing        User: Operator        Board: {self.board_ip if self.board_connected else 'Not Connected'}"
            ))

        nav_frame = ctk.CTkFrame(frame, fg_color="transparent")
        nav_frame.grid(row=2, column=0, sticky="ew", pady=(20, 0))
        
        ctk.CTkButton(
            nav_frame,
            text="← Back to Connect Board",
            width=180,
            height=35,
            fg_color="#4A9FD8",
            hover_color="#3A8FC8",
            text_color="white",
            font=("Arial", 12, "bold"),
            command=lambda: self.show_step("connect_board")
        ).pack(side="left", padx=5)
        
        ctk.CTkButton(
            nav_frame,
            text="Next → Step 2",
            width=120,
            height=35,
            fg_color="#4A9FD8",
            hover_color="#3A8FC8",
            text_color="white",
            font=("Arial", 12, "bold"),
            command=lambda: self.show_step("step_2")
        ).pack(side="right", padx=5)

    # ================= STEP 2: CONFIGURATION =================
    
    def show_step2_configuration(self):
        """Step 2: Configuration with 2 buttons - File Transfer2 and DD EMMC0"""
        frame = ctk.CTkFrame(self.content, fg_color="transparent")
        frame.grid(row=0, column=0, sticky="nsew", pady=(40, 0))
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(0, weight=0)
        frame.grid_rowconfigure(1, weight=1)
        frame.grid_rowconfigure(2, weight=0)

        title_text = "Step 2: Configuration"
        if self.board_connected:
            title_text += f" (Board: {self.board_ip})"
        
        ctk.CTkLabel(
            frame,
            text=title_text,
            font=("Arial", 20, "bold"),
            text_color="black"
        ).grid(row=0, column=0, sticky="w", pady=(0, 30))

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
                "color": "#2ECC71",
                "hover": "#27AE60",
                "command": self.file_transfer2,
                "tooltip": "Transfer files to board using SCP"
            },
            {
                "name": "DD EMMC0",
                "icon": "💾",
                "color": "#9B59B6",
                "hover": "#8E44AD",
                "command": self.dd_emmc0,
                "tooltip": "DD operation on /dev/emmc0"
            }
        ]

        for i, op in enumerate(operations):
            btn_frame = ctk.CTkFrame(operations_frame, fg_color="transparent")
            btn_frame.grid(row=0, column=i, sticky="nsew", padx=30, pady=20)
            btn_frame.grid_columnconfigure(0, weight=1)
            btn_frame.grid_rowconfigure(0, weight=1)
            
            button_text = f"{op['icon']}  {op['name']}"
            
            btn = ctk.CTkButton(
                btn_frame,
                text=button_text,
                height=80,
                width=300,
                corner_radius=10,
                fg_color=op["color"],
                hover_color=op["hover"],
                text_color="white",
                font=("Arial", 14, "bold"),
                command=op["command"]
            )
            btn.pack(fill="both", expand=True, padx=5, pady=5)
            self.step2_buttons.append(btn)
            
            btn.bind("<Enter>", lambda e, msg=op["tooltip"]: self.status_label.configure(text=f"🛈 {msg}"))
            btn.bind("<Leave>", lambda e: self.status_label.configure(
                text=f"Ready        Project: {self.selected_project_path}        Mode: Manufacturing        User: Operator        Board: {self.board_ip if self.board_connected else 'Not Connected'}"
            ))

        nav_frame = ctk.CTkFrame(frame, fg_color="transparent")
        nav_frame.grid(row=2, column=0, sticky="ew", pady=(30, 0))
        
        ctk.CTkButton(
            nav_frame,
            text="← Back to Step 1",
            width=180,
            height=35,
            fg_color="#4A9FD8",
            hover_color="#3A8FC8",
            text_color="white",
            font=("Arial", 12, "bold"),
            command=lambda: self.show_step("step_1")
        ).pack(side="left", padx=5)
        
        ctk.CTkButton(
            nav_frame,
            text="Next → Step 3",
            width=120,
            height=35,
            fg_color="#4A9FD8",
            hover_color="#3A8FC8",
            text_color="white",
            font=("Arial", 12, "bold"),
            command=lambda: self.show_step("step_3")
        ).pack(side="right", padx=5)

    # ================= STEP 2 OPERATION HANDLERS =================
    
    def file_transfer2(self):
        """Handle File Transfer2 operation - Step 2.1"""
        self.add_log("="*60, "INFO")
        self.add_log("FILE TRANSFER2 OPERATION", "INFO")
        self.add_log("="*60, "INFO")
        
        if not self.board_connected:
            self.add_log("Board not connected. Please connect to board first.", "WARNING")
            messagebox.showwarning("Not Connected", "Please connect to the board first.")
            return
        
        board_ip = self.board_ip
        self.add_log(f"Board IP: {board_ip}", "INFO")
        self.add_log("Selecting file to transfer...", "INFO")
        
        file_path = filedialog.askopenfilename(
            title="Select File to Transfer to Board (File Transfer2)",
            filetypes=[
                ("All files", "*.*"),
                ("Image files", "*.img"),
                ("Binary files", "*.bin"),
                ("Text files", "*.txt")
            ]
        )
        
        if not file_path:
            self.add_log("File transfer cancelled by user", "WARNING")
            self.status_label.configure(text="❌ Transfer cancelled")
            return
        
        self.add_log(f"Selected file: {file_path}", "INFO")
        file_name = os.path.basename(file_path)
        file_size = os.path.getsize(file_path) if os.path.exists(file_path) else 0
        file_size_mb = file_size / (1024 * 1024)
        self.add_log(f"File size: {file_size_mb:.2f} MB", "INFO")
        
        self.add_log(f"Transferring {file_name} to root@{board_ip}:/tmp/...", "INFO")
        self.status_label.configure(text=f"⏳ Transferring {file_name} (File Transfer2)...")
        
        self.backend.transfer_file_scp(file_path, board_ip, "/tmp/")
        
        self.add_log("="*60, "INFO")
        self.add_log("FILE TRANSFER2 COMPLETE", "SUCCESS")
        self.add_log("="*60, "INFO")
        self.add_log(f"✓ File '{file_name}' transferred successfully!", "SUCCESS")
        self.add_log(f"  Source: {file_path}", "INFO")
        self.add_log(f"  Destination: root@{board_ip}:/tmp/{file_name}", "INFO")
        self.add_log(f"  File size: {file_size_mb:.2f} MB", "INFO")
        
        self.status_label.configure(text=f"✅ File Transfer2 completed to {board_ip}")
        
        if hasattr(self, 'step2_buttons') and len(self.step2_buttons) > 0:
            btn = self.step2_buttons[0]
            btn.configure(fg_color="#2ECC71", hover_color="#27AE60", text_color="white")
            current_text = btn.cget('text')
            if "✅" not in current_text:
                btn.configure(text=f"✅ {current_text}")

    def dd_emmc0(self):
        """Handle DD EMMC0 operation - Step 2.2"""
        self.add_log("="*60, "INFO")
        self.add_log("DD EMMC0 OPERATION", "INFO")
        self.add_log("="*60, "INFO")
        
        if not self.board_connected:
            self.add_log("Board not connected. Please connect to board first.", "WARNING")
            messagebox.showwarning("Not Connected", "Please connect to the board first.")
            return
        
        self.add_log("Command: dd if=/dev/zero of=/dev/emmc0 bs=1M status=progress", "INFO")
        self.add_log("This will erase all data on /dev/emmc0 device", "WARNING")
        self.add_log("Performing DD operation on /dev/emmc0...", "INFO")
        
        self.status_label.configure(text="⏳ Executing: DD EMMC0...")
        self.backend.dd_operation(if_path="/dev/zero", of_path="/dev/emmc0", bs="1M")
        
        self.add_log("="*60, "INFO")
        self.add_log("DD EMMC0 OPERATION COMPLETE", "SUCCESS")
        self.add_log("="*60, "INFO")
        self.add_log("✓ DD operation on /dev/emmc0 completed successfully", "SUCCESS")
        self.add_log("  Input: /dev/zero", "INFO")
        self.add_log("  Output: /dev/emmc0", "INFO")
        self.add_log("  Block size: 1M", "INFO")
        
        self.status_label.configure(text="✅ DD EMMC0 completed")
        
        if hasattr(self, 'step2_buttons') and len(self.step2_buttons) > 1:
            btn = self.step2_buttons[1]
            btn.configure(fg_color="#2ECC71", hover_color="#27AE60", text_color="white")
            current_text = btn.cget('text')
            if "✅" not in current_text:
                btn.configure(text=f"✅ {current_text}")

    # ================= STEP 1 OPERATION HANDLERS =================
    
    def delete_complete_emmc(self):
        """Handle Delete Complete EMMC operation - No Popup"""
        self.add_log("Erasing all data on the EMMC device...", "INFO")
        self.backend.delete_complete_emmc()
        self.add_log("✓ Delete Complete EMMC operation completed successfully", "SUCCESS")

    def set_unlock_boot(self):
        """Handle Set Unlock Boot0 & Boot1 operation - No Popup"""
        self.add_log("Writing to EMMC EXT CSD register 179 with value 0x49", "INFO")
        self.add_log("Unlocking Boot0 and Boot1 partitions...", "INFO")
        self.backend.set_unlock_boot0_boot1()
        self.add_log("✓ Boot0 and Boot1 unlocked successfully", "SUCCESS")

    def set_boot_conditions(self):
        """Handle Set Boot Conditions operation - No Popup"""
        self.add_log("Writing to EMMC EXT CSD register 177 with value 0x55", "INFO")
        self.add_log("Configuring boot conditions...", "INFO")
        self.add_log("  - Boot mode configuration", "INFO")
        self.add_log("  - Boot partition selection", "INFO")
        self.add_log("  - Boot bus conditions", "INFO")
        self.backend.set_boot_conditions()
        self.add_log("✓ Boot conditions configured successfully", "SUCCESS")
        self.add_log("Register 177 written with value 0x55", "INFO")

    def file_transfer(self):
        """Handle File Transfer operation - No Popup"""
        if not self.board_connected:
            self.add_log("Board not connected. Please connect to board first.", "WARNING")
            messagebox.showwarning("Not Connected", "Please connect to the board first.")
            return
        
        board_ip = self.board_ip
        self.add_log(f"Board IP: {board_ip}", "INFO")
        self.add_log("Selecting file to transfer...", "INFO")
        
        file_path = filedialog.askopenfilename(
            title="Select File to Transfer to Board",
            filetypes=[
                ("All files", "*.*"),
                ("Image files", "*.img"),
                ("Binary files", "*.bin"),
                ("Text files", "*.txt")
            ]
        )
        
        if not file_path:
            self.add_log("File transfer cancelled by user", "WARNING")
            self.status_label.configure(text="❌ Transfer cancelled")
            return
        
        self.add_log(f"Selected file: {file_path}", "INFO")
        file_name = os.path.basename(file_path)
        file_size = os.path.getsize(file_path) if os.path.exists(file_path) else 0
        file_size_mb = file_size / (1024 * 1024)
        self.add_log(f"File size: {file_size_mb:.2f} MB", "INFO")
        
        self.add_log(f"Transferring {file_name} to root@{board_ip}:/tmp/...", "INFO")
        self.status_label.configure(text=f"⏳ Transferring {file_name}...")
        
        self.backend.transfer_file_scp(file_path, board_ip, "/tmp/")
        
        self.add_log(f"✓ File '{file_name}' transferred successfully!", "SUCCESS")
        self.add_log(f"  Destination: root@{board_ip}:/tmp/{file_name}", "INFO")
        self.add_log(f"  File size: {file_size_mb:.2f} MB", "INFO")
        
        self.status_label.configure(text=f"✅ File transferred to {board_ip}")

    def dd_operation(self):
        """Handle DD Operation - No Popup"""
        self.add_log("Performing DD operation...", "INFO")
        self.backend.dd_operation()
        self.add_log("✓ DD operation completed successfully", "SUCCESS")

    # ================= STEP 3: PARAMETERS =================
    
    def show_step3_parameters(self):
        """Step 3: Parameters with 4 buttons"""
        frame = ctk.CTkFrame(self.content, fg_color="transparent")
        frame.grid(row=0, column=0, sticky="nsew", pady=(40, 0))
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(0, weight=0)
        frame.grid_rowconfigure(1, weight=1)
        frame.grid_rowconfigure(2, weight=0)

        title_text = "Step 3: Parameters"
        if self.board_connected:
            title_text += f" (Board: {self.board_ip})"
        
        ctk.CTkLabel(
            frame,
            text=title_text,
            font=("Arial", 20, "bold"),
            text_color="black"
        ).grid(row=0, column=0, sticky="w", pady=(0, 30))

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
                "color": "#E74C3C",
                "hover": "#C0392B",
                "command": self.qnx_read_in_tda4,
                "tooltip": "Read EMMC EXT CSD register 179"
            },
            {
                "name": "Set Unlock Boot0 & Boot1",
                "icon": "🔓",
                "color": "#F39C12",
                "hover": "#E67E22",
                "command": self.set_unlock_boot_step3,
                "tooltip": "Unlock boot0 and boot1 partitions"
            },
            {
                "name": "File Transfer3",
                "icon": "📁",
                "color": "#2ECC71",
                "hover": "#27AE60",
                "command": self.file_transfer3,
                "tooltip": "Transfer files to board using SCP"
            },
            {
                "name": "DD 3",
                "icon": "💾",
                "color": "#9B59B6",
                "hover": "#8E44AD",
                "command": self.dd_operation_step3,
                "tooltip": "DD operation on /dev/emmc3"
            }
        ]

        for i, op in enumerate(operations):
            row = i // 2
            col = i % 2
            
            btn_frame = ctk.CTkFrame(operations_frame, fg_color="transparent")
            btn_frame.grid(row=row, column=col, sticky="nsew", padx=30, pady=20)
            btn_frame.grid_columnconfigure(0, weight=1)
            btn_frame.grid_rowconfigure(0, weight=1)
            
            button_text = f"{op['icon']}  {op['name']}"
            
            btn = ctk.CTkButton(
                btn_frame,
                text=button_text,
                height=80,
                width=300,
                corner_radius=10,
                fg_color=op["color"],
                hover_color=op["hover"],
                text_color="white",
                font=("Arial", 14, "bold"),
                command=op["command"]
            )
            btn.pack(fill="both", expand=True, padx=5, pady=5)
            self.step3_buttons.append(btn)
            
            btn.bind("<Enter>", lambda e, msg=op["tooltip"]: self.status_label.configure(text=f"🛈 {msg}"))
            btn.bind("<Leave>", lambda e: self.status_label.configure(
                text=f"Ready        Project: {self.selected_project_path}        Mode: Manufacturing        User: Operator        Board: {self.board_ip if self.board_connected else 'Not Connected'}"
            ))

        nav_frame = ctk.CTkFrame(frame, fg_color="transparent")
        nav_frame.grid(row=2, column=0, sticky="ew", pady=(30, 0))
        
        ctk.CTkButton(
            nav_frame,
            text="← Back to Step 2",
            width=180,
            height=35,
            fg_color="#4A9FD8",
            hover_color="#3A8FC8",
            text_color="white",
            font=("Arial", 12, "bold"),
            command=lambda: self.show_step("step_2")
        ).pack(side="left", padx=5)
        
        ctk.CTkButton(
            nav_frame,
            text="Next → Step 4",
            width=120,
            height=35,
            fg_color="#4A9FD8",
            hover_color="#3A8FC8",
            text_color="white",
            font=("Arial", 12, "bold"),
            command=lambda: self.show_step("step_4")
        ).pack(side="right", padx=5)

    # ================= STEP 3 OPERATION HANDLERS =================
    
    def qnx_read_in_tda4(self):
        """Handle QNX Read in TDA4 operation - Step 3.1"""
        self.add_log("="*60, "INFO")
        self.add_log("QNX READ IN TDA4 - STEP 3.1", "INFO")
        self.add_log("="*60, "INFO")
        
        if not self.board_connected:
            self.add_log("Board not connected. Please connect to board first.", "WARNING")
            messagebox.showwarning("Not Connected", "Please connect to the board first.")
            return
        
        board_ip = self.board_ip
        self.add_log(f"Board IP: {board_ip}", "INFO")
        self.add_log("Command: ./qnx_emmc_ext_csd_aptiv -r 179", "INFO")
        self.add_log("Reading EMMC EXT CSD register 179...", "INFO")
        self.status_label.configure(text="⏳ QNX Read in TDA4...")
        
        success = self.backend.qnx_read_in_tda4(board_ip)
        
        if success:
            self.add_log("✓ QNX Read in TDA4 completed successfully!", "SUCCESS")
            self.status_label.configure(text="✅ QNX Read in TDA4 completed")
            
            if hasattr(self, 'step3_buttons') and len(self.step3_buttons) > 0:
                btn = self.step3_buttons[0]
                btn.configure(fg_color="#2ECC71", hover_color="#27AE60", text_color="white")
                current_text = btn.cget('text')
                if "✅" not in current_text:
                    btn.configure(text=f"✅ {current_text}")
            
            messagebox.showinfo("QNX Read Complete", "QNX read operation completed successfully!\n\nRegister 179 value has been read.")
        else:
            self.add_log("✗ QNX Read in TDA4 failed!", "ERROR")
            self.status_label.configure(text="❌ QNX Read in TDA4 failed")
            messagebox.showerror("QNX Read Failed", "QNX read operation failed!\n\nPlease check the logs for details.")

    def set_unlock_boot_step3(self):
        """Handle Set Unlock Boot0 & Boot1 operation - Step 3.2"""
        self.add_log("="*60, "INFO")
        self.add_log("SET UNLOCK BOOT0 & BOOT1 - STEP 3.2", "INFO")
        self.add_log("="*60, "INFO")
        
        if not self.board_connected:
            self.add_log("Board not connected. Please connect to board first.", "WARNING")
            messagebox.showwarning("Not Connected", "Please connect to the board first.")
            return
        
        board_ip = self.board_ip
        self.add_log(f"Board IP: {board_ip}", "INFO")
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
            return
        
        self.status_label.configure(text="⏳ Set Unlock Boot0 & Boot1...")
        
        success = self.backend.set_unlock_boot0_boot1_step3(board_ip)
        
        if success:
            self.add_log("✓ Boot0 and Boot1 unlocked successfully!", "SUCCESS")
            self.add_log("  Register 179 written with value 0x49", "INFO")
            self.status_label.configure(text="✅ Set Unlock Boot0 & Boot1 completed")
            
            if hasattr(self, 'step3_buttons') and len(self.step3_buttons) > 1:
                btn = self.step3_buttons[1]
                btn.configure(fg_color="#2ECC71", hover_color="#27AE60", text_color="white")
                current_text = btn.cget('text')
                if "✅" not in current_text:
                    btn.configure(text=f"✅ {current_text}")
            
            messagebox.showinfo("Unlock Complete", "Boot0 and Boot1 unlocked successfully!")
        else:
            self.add_log("✗ Unlock Boot0 & Boot1 failed!", "ERROR")
            self.status_label.configure(text="❌ Unlock Boot0 & Boot1 failed")
            messagebox.showerror("Unlock Failed", "Failed to unlock Boot0 and Boot1!\n\nPlease check the logs for details.")

    def file_transfer3(self):
        """Handle File Transfer3 operation - Step 3.3"""
        self.add_log("="*60, "INFO")
        self.add_log("FILE TRANSFER3 - STEP 3.3", "INFO")
        self.add_log("="*60, "INFO")
        
        if not self.board_connected:
            self.add_log("Board not connected. Please connect to board first.", "WARNING")
            messagebox.showwarning("Not Connected", "Please connect to the board first.")
            return
        
        board_ip = self.board_ip
        self.add_log(f"Board IP: {board_ip}", "INFO")
        self.add_log("Selecting file to transfer (File Transfer3)...", "INFO")
        
        file_path = filedialog.askopenfilename(
            title="Select File to Transfer to Board (File Transfer3)",
            filetypes=[
                ("All files", "*.*"),
                ("Image files", "*.img"),
                ("Binary files", "*.bin"),
                ("Text files", "*.txt")
            ]
        )
        
        if not file_path:
            self.add_log("File transfer cancelled by user", "WARNING")
            self.status_label.configure(text="❌ Transfer cancelled")
            return
        
        self.add_log(f"Selected file: {file_path}", "INFO")
        file_name = os.path.basename(file_path)
        file_size = os.path.getsize(file_path) if os.path.exists(file_path) else 0
        file_size_mb = file_size / (1024 * 1024)
        self.add_log(f"File size: {file_size_mb:.2f} MB", "INFO")
        
        self.add_log(f"Command: scp {file_name} root@{board_ip}:/tmp/", "INFO")
        self.status_label.configure(text=f"⏳ Transferring {file_name} (File Transfer3)...")
        
        success = self.backend.file_transfer3(file_path, board_ip, "/tmp/")
        
        if success:
            self.add_log("="*60, "INFO")
            self.add_log("FILE TRANSFER3 COMPLETE", "SUCCESS")
            self.add_log("="*60, "INFO")
            self.add_log(f"✓ File '{file_name}' transferred successfully!", "SUCCESS")
            self.add_log(f"  Source: {file_path}", "INFO")
            self.add_log(f"  Destination: root@{board_ip}:/tmp/{file_name}", "INFO")
            self.add_log(f"  File size: {file_size_mb:.2f} MB", "INFO")
            
            self.status_label.configure(text=f"✅ File Transfer3 completed to {board_ip}")
            
            if hasattr(self, 'step3_buttons') and len(self.step3_buttons) > 2:
                btn = self.step3_buttons[2]
                btn.configure(fg_color="#2ECC71", hover_color="#27AE60", text_color="white")
                current_text = btn.cget('text')
                if "✅" not in current_text:
                    btn.configure(text=f"✅ {current_text}")
            
            messagebox.showinfo("Transfer Complete", f"File '{file_name}' transferred successfully!")
        else:
            self.add_log("✗ File Transfer3 failed!", "ERROR")
            self.status_label.configure(text="❌ File Transfer3 failed")
            messagebox.showerror("Transfer Failed", "File transfer failed!\n\nPlease check the logs for details.")

    def dd_operation_step3(self):
        """Handle DD 3 operation - Step 3.4"""
        self.add_log("="*60, "INFO")
        self.add_log("DD 3 - STEP 3.4", "INFO")
        self.add_log("="*60, "INFO")
        
        if not self.board_connected:
            self.add_log("Board not connected. Please connect to board first.", "WARNING")
            messagebox.showwarning("Not Connected", "Please connect to the board first.")
            return
        
        board_ip = self.board_ip
        self.add_log(f"Board IP: {board_ip}", "INFO")
        self.add_log("Selecting image file for DD 3 operation...", "INFO")
        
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
            return
        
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
            return
        
        self.add_log(f"Command: dd if=/tmp/{file_name} of=/dev/emmc3 bs=1M status=progress", "INFO")
        self.status_label.configure(text=f"⏳ DD 3: Writing {file_name} to /dev/emmc3...")
        
        success = self.backend.dd_operation_step3(file_path, board_ip, "/dev/emmc3")
        
        if success:
            self.add_log("="*60, "INFO")
            self.add_log("DD 3 OPERATION COMPLETE", "SUCCESS")
            self.add_log("="*60, "INFO")
            self.add_log(f"✓ DD 3 operation completed successfully!", "SUCCESS")
            self.add_log(f"  Input file: /tmp/{file_name}", "INFO")
            self.add_log(f"  Output device: /dev/emmc3", "INFO")
            self.add_log(f"  File size: {file_size_mb:.2f} MB", "INFO")
            self.add_log("  Block size: 1M", "INFO")
            
            self.status_label.configure(text=f"✅ DD 3 completed")
            
            if hasattr(self, 'step3_buttons') and len(self.step3_buttons) > 3:
                btn = self.step3_buttons[3]
                btn.configure(fg_color="#2ECC71", hover_color="#27AE60", text_color="white")
                current_text = btn.cget('text')
                if "✅" not in current_text:
                    btn.configure(text=f"✅ {current_text}")
            
            messagebox.showinfo("DD 3 Complete", "DD 3 operation completed successfully!")
        else:
            self.add_log("✗ DD 3 operation failed!", "ERROR")
            self.status_label.configure(text="❌ DD 3 failed")
            messagebox.showerror("DD 3 Failed", "DD 3 operation failed!\n\nPlease check the logs for details.")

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

    # ================= OTHER FUNCTIONS =================
    
    def show_view(self, view_name="new_project"):
        """Called when this view is shown"""
        self.sync_app_logs(reset=False)
        if not self._opened_once:
            self._opened_once = True
            return
        self.add_log("Manufacturing screen opened", "INFO")

    def browse_folder(self):
        """Browse for project folder"""
        folder = filedialog.askdirectory(title="Select Project Folder")
        if not folder:
            self.add_log("Folder selection cancelled", "INFO")
            return

        self.selected_project_path = folder
        self.folder_entry.delete(0, "end")
        self.folder_entry.insert(0, folder)
        self.add_log(f"Selected folder: {folder}", "INFO")

    def apply_settings(self):
        """Apply project settings"""
        folder = self.folder_entry.get().strip()

        if not folder:
            self.add_log("Apply settings failed: no project folder selected", "WARNING")
            messagebox.showwarning("Warning", "Please select project folder first.")
            return

        if not os.path.isdir(folder):
            self.add_log(f"Apply settings failed: invalid folder path '{folder}'", "ERROR")
            messagebox.showerror("Invalid Path", "Selected project folder does not exist.")
            return

        project_name = os.path.basename(folder.rstrip("/\\")) or "Selected_Project"
        
        self.add_log("Reading project configuration", "INFO")
        self.add_log("Project configuration loaded", "INFO")
        self.add_log(f"Project '{project_name}' loaded successfully", "INFO")

        self.project_applied = True
        self.selected_project_path = folder
        self.status_label.configure(
            text=f"Ready        Project: {project_name}        Mode: Manufacturing        User: Operator"
        )
        
        messagebox.showinfo(
            "Project Selection",
            f"Project '{project_name}' selected successfully.\n\nClick Next to continue."
        )

    def on_back(self):
        """Handle back button"""
        self.add_log("Back button clicked - returning to main menu", "INFO")
        if self.app is not None and hasattr(self.app, "ui_handle"):
            self.app.ui_handle.close_manufacturing(self.app)

    # ================= STUB FUNCTIONS FOR OTHER STEPS =================
    
    def show_step4_validation(self):
        """Step 4: Validation (placeholder)"""
        frame = ctk.CTkFrame(self.content, fg_color="transparent")
        frame.grid(row=0, column=0, sticky="nsew", pady=(40, 0))
        
        ctk.CTkLabel(
            frame,
            text="Step 4: Validation",
            font=("Arial", 20, "bold"),
            text_color="black"
        ).pack(anchor="w", pady=(0, 30))
        
        ctk.CTkLabel(
            frame,
            text="Validation view (to be implemented)",
            font=("Arial", 14),
            text_color="gray"
        ).pack(pady=20)
        
        nav_frame = ctk.CTkFrame(frame, fg_color="transparent")
        nav_frame.pack(fill="x", pady=(40, 0))
        
        ctk.CTkButton(
            nav_frame,
            text="Back",
            width=150,
            height=40,
            fg_color="#4A9FD8",
            hover_color="#3A8FC8",
            text_color="white",
            font=("Arial", 13, "bold"),
            command=lambda: self.show_step("step_3")
        ).pack(side="left", padx=5)
        
        ctk.CTkButton(
            nav_frame,
            text="Next →",
            width=150,
            height=40,
            fg_color="#4A9FD8",
            hover_color="#3A8FC8",
            text_color="white",
            font=("Arial", 13, "bold"),
            command=lambda: self.show_step("step_5")
        ).pack(side="right", padx=5)

    def show_step5_processing(self):
        """Step 5: Processing (placeholder)"""
        frame = ctk.CTkFrame(self.content, fg_color="transparent")
        frame.grid(row=0, column=0, sticky="nsew", pady=(40, 0))
        
        ctk.CTkLabel(
            frame,
            text="Step 5: Processing",
            font=("Arial", 20, "bold"),
            text_color="black"
        ).pack(anchor="w", pady=(0, 30))
        
        ctk.CTkLabel(
            frame,
            text="Processing view (to be implemented)",
            font=("Arial", 14),
            text_color="gray"
        ).pack(pady=20)
        
        nav_frame = ctk.CTkFrame(frame, fg_color="transparent")
        nav_frame.pack(fill="x", pady=(40, 0))
        
        ctk.CTkButton(
            nav_frame,
            text="Back",
            width=150,
            height=40,
            fg_color="#4A9FD8",
            hover_color="#3A8FC8",
            text_color="white",
            font=("Arial", 13, "bold"),
            command=lambda: self.show_step("step_4")
        ).pack(side="left", padx=5)
        
        ctk.CTkButton(
            nav_frame,
            text="Next →",
            width=150,
            height=40,
            fg_color="#4A9FD8",
            hover_color="#3A8FC8",
            text_color="white",
            font=("Arial", 13, "bold"),
            command=lambda: self.show_step("step_6")
        ).pack(side="right", padx=5)

    def show_step6_complete(self):
        """Step 6: Complete (placeholder)"""
        frame = ctk.CTkFrame(self.content, fg_color="transparent")
        frame.grid(row=0, column=0, sticky="nsew", pady=(40, 0))
        
        ctk.CTkLabel(
            frame,
            text="✓ Setup Complete!",
            font=("Arial", 28, "bold"),
            text_color="#2ECC71"
        ).pack(anchor="w", pady=(50, 20))
        
        ctk.CTkLabel(
            frame,
            text="All steps have been configured.",
            font=("Arial", 16),
            text_color="black"
        ).pack(anchor="w", pady=10)
        
        nav_frame = ctk.CTkFrame(frame, fg_color="transparent")
        nav_frame.pack(fill="x", pady=(30, 0))
        
        ctk.CTkButton(
            nav_frame,
            text="Back",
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
        messagebox.showinfo("Success", "Manufacturing setup completed!")
    # ================= STEP 4: VALIDATION =================

    def show_step4_validation(self):
        """Step 4: Validation with Flash Operation"""
        frame = ctk.CTkFrame(self.content, fg_color="transparent")
        frame.grid(row=0, column=0, sticky="nsew", pady=(40, 0))
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(0, weight=0)
        frame.grid_rowconfigure(1, weight=1)
        frame.grid_rowconfigure(2, weight=0)

        title_text = "Step 4: Flash to EMMC"
        if self.board_connected:
            title_text += f" (Board: {self.board_ip})"
        
        ctk.CTkLabel(
            frame,
            text=title_text,
            font=("Arial", 20, "bold"),
            text_color="black"
        ).grid(row=0, column=0, sticky="w", pady=(0, 30))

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
            font=("Arial", 16, "bold"),
            command=self.flash_to_emmc0_step4
        )
        btn.pack(fill="both", expand=True, padx=5, pady=5)
        self.step4_buttons.append(btn)
        
        btn.bind("<Enter>", lambda e: self.status_label.configure(text="🛈 Flash extracted image to /dev/emmc0"))
        btn.bind("<Leave>", lambda e: self.status_label.configure(
            text=f"Ready        Project: {self.selected_project_path}        Mode: Manufacturing        User: Operator        Board: {self.board_ip if self.board_connected else 'Not Connected'}"
        ))

        # Navigation buttons
        nav_frame = ctk.CTkFrame(frame, fg_color="transparent")
        nav_frame.grid(row=3, column=0, sticky="ew", pady=(30, 0))
        
        ctk.CTkButton(
            nav_frame,
            text="← Back to Step 3",
            width=180,
            height=35,
            fg_color="#4A9FD8",
            hover_color="#3A8FC8",
            text_color="white",
            font=("Arial", 12, "bold"),
            command=lambda: self.show_step("step_3")
        ).pack(side="left", padx=5)
        
        ctk.CTkButton(
            nav_frame,
            text="Next → Step 5",
            width=120,
            height=35,
            fg_color="#4A9FD8",
            hover_color="#3A8FC8",
            text_color="white",
            font=("Arial", 12, "bold"),
            command=lambda: self.show_step("step_5")
        ).pack(side="right", padx=5)

    def flash_to_emmc0_step4(self):
        """Handle Flash to /dev/emmc0 operation - Step 4"""
        self.add_log("="*60, "INFO")
        self.add_log("STEP 4: FLASH TO /dev/emmc0", "INFO")
        self.add_log("="*60, "INFO")
        
        # Check if board is connected
        if not self.board_connected:
            self.add_log("Board not connected. Please connect to board first.", "WARNING")
            messagebox.showwarning("Not Connected", "Please connect to the board first.")
            return
        
        board_ip = self.board_ip
        self.add_log(f"Board IP: {board_ip}", "INFO")
        self.add_log("Selecting compressed image file for flashing...", "INFO")
        
        # Select compressed image file
        file_path = filedialog.askopenfilename(
            title="Select Compressed Image File (.img, .gz, .zip, .tar.gz)",
            filetypes=[
                ("Image files", "*.img"),
                ("GZIP files", "*.gz"),
                ("ZIP files", "*.zip"),
                ("TAR.GZ files", "*.tar.gz"),
                ("All files", "*.*"),
            ]
        )
        
        if not file_path:
            self.add_log("Flash operation cancelled by user", "WARNING")
            self.status_label.configure(text="❌ Flash cancelled")
            return
        
        self.add_log(f"Selected file: {file_path}", "INFO")
        file_name = os.path.basename(file_path)
        file_size = os.path.getsize(file_path) if os.path.exists(file_path) else 0
        file_size_mb = file_size / (1024 * 1024)
        file_size_gb = file_size / (1024 * 1024 * 1024)
        self.add_log(f"Compressed file size: {file_size_mb:.2f} MB ({file_size_gb:.2f} GB)", "INFO")
        self.add_log("Extracted size will be approximately 29 GB", "INFO")
        
        # Ask for confirmation before flashing
        if not messagebox.askyesno(
            "Confirm Flash Operation",
            "This will perform the following operations:\n\n"
            f"1️⃣ Transfer '{file_name}' to /tmp/ on the board\n"
            f"   (Compressed size: {file_size_gb:.2f} GB)\n\n"
            "2️⃣ Unzip/Extract the file (3GB → 29GB)\n\n"
            "3️⃣ Flash extracted image to /dev/emmc0\n\n"
            "⚠️ This will erase all data on /dev/emmc0!\n\n"
            "This process may take several minutes.\n\n"
            "Are you sure you want to continue?"
        ):
            self.add_log("Flash operation cancelled by user", "WARNING")
            return
        
        self.status_label.configure(text="⏳ Starting flash operation...")
        
        # Execute complete Step 4 operation
        success = self.backend.step4_complete_operation(file_path, board_ip)
        
        if success:
            self.add_log("="*60, "SUCCESS")
            self.add_log("STEP 4 COMPLETE: FLASH OPERATION SUCCESSFUL!", "SUCCESS")
            self.add_log("="*60, "SUCCESS")
            
            self.status_label.configure(text="✅ Flash to /dev/emmc0 completed")
            
            # Highlight the button as completed
            if hasattr(self, 'step4_buttons') and len(self.step4_buttons) > 0:
                btn = self.step4_buttons[0]
                btn.configure(fg_color="#2ECC71", hover_color="#27AE60", text_color="white")
                current_text = btn.cget('text')
                if "✅" not in current_text:
                    btn.configure(text=f"✅ {current_text}")
            
            messagebox.showinfo(
                "Flash Complete",
                "✅ Flash operation completed successfully!\n\n"
                "The image has been flashed to /dev/emmc0.\n\n"
                "You can now proceed to Step 5."
            )
        else:
            self.add_log("✗ Flash operation failed!", "ERROR")
            self.status_label.configure(text="❌ Flash to /dev/emmc0 failed")
            messagebox.showerror(
                "Flash Failed",
                "Flash operation failed!\n\n"
                "Please check the logs for details.\n\n"
                "Possible issues:\n"
                "• Insufficient space on board\n"
                "• Network connection issues\n"
                "• File corruption\n"
                "• Permission issues"
            )
    # ================= STEP 5: PROCESSING =================

    def show_step5_processing(self):
        """Step 5: Customer Release TDA4 NOR"""
        frame = ctk.CTkFrame(self.content, fg_color="transparent")
        frame.grid(row=0, column=0, sticky="nsew", pady=(40, 0))
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(0, weight=0)
        frame.grid_rowconfigure(1, weight=1)
        frame.grid_rowconfigure(2, weight=0)

        title_text = "Step 5: Customer Release TDA4 NOR"
        if self.board_connected:
            title_text += f" (Board: {self.board_ip})"
        
        ctk.CTkLabel(
            frame,
            text=title_text,
            font=("Arial", 20, "bold"),
            text_color="black"
        ).grid(row=0, column=0, sticky="w", pady=(0, 30))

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
            font=("Arial", 16, "bold"),
            command=self.customer_release_tda4_nor
        )
        btn.pack(fill="both", expand=True, padx=5, pady=5)
        self.step5_buttons.append(btn)
        
        btn.bind("<Enter>", lambda e: self.status_label.configure(text="🛈 Flash image to /dev/fs1 with 64k block size"))
        btn.bind("<Leave>", lambda e: self.status_label.configure(
            text=f"Ready        Project: {self.selected_project_path}        Mode: Manufacturing        User: Operator        Board: {self.board_ip if self.board_connected else 'Not Connected'}"
        ))

        # Navigation buttons
        nav_frame = ctk.CTkFrame(frame, fg_color="transparent")
        nav_frame.grid(row=3, column=0, sticky="ew", pady=(30, 0))
        
        ctk.CTkButton(
            nav_frame,
            text="← Back to Step 4",
            width=180,
            height=35,
            fg_color="#4A9FD8",
            hover_color="#3A8FC8",
            text_color="white",
            font=("Arial", 12, "bold"),
            command=lambda: self.show_step("step_4")
        ).pack(side="left", padx=5)
        
        ctk.CTkButton(
            nav_frame,
            text="Next → Step 6",
            width=120,
            height=35,
            fg_color="#4A9FD8",
            hover_color="#3A8FC8",
            text_color="white",
            font=("Arial", 12, "bold"),
            command=lambda: self.show_step("step_6")
        ).pack(side="right", padx=5)

    def customer_release_tda4_nor(self):
        """Handle Customer Release TDA4 NOR operation - Step 5"""
        self.add_log("="*60, "INFO")
        self.add_log("STEP 5: CUSTOMER RELEASE TDA4 NOR", "INFO")
        self.add_log("="*60, "INFO")
        
        # Check if board is connected
        if not self.board_connected:
            self.add_log("Board not connected. Please connect to board first.", "WARNING")
            messagebox.showwarning("Not Connected", "Please connect to the board first.")
            return
        
        board_ip = self.board_ip
        self.add_log(f"Board IP: {board_ip}", "INFO")
        self.add_log("Selecting image file for Customer Release TDA4 NOR...", "INFO")
        
        # Select image file
        file_path = filedialog.askopenfilename(
            title="Select Image File for Customer Release TDA4 NOR",
            filetypes=[
                ("Image files", "*.img"),
                ("All files", "*.*"),
                ("Binary files", "*.bin"),
            ]
        )
        
        if not file_path:
            self.add_log("Customer Release TDA4 NOR cancelled by user", "WARNING")
            self.status_label.configure(text="❌ TDA4 NOR cancelled")
            return
        
        self.add_log(f"Selected image file: {file_path}", "INFO")
        file_name = os.path.basename(file_path)
        file_size = os.path.getsize(file_path) if os.path.exists(file_path) else 0
        file_size_mb = file_size / (1024 * 1024)
        file_size_gb = file_size / (1024 * 1024 * 1024)
        self.add_log(f"File size: {file_size_mb:.2f} MB ({file_size_gb:.2f} GB)", "INFO")
        
        # Ask for confirmation before proceeding
        if not messagebox.askyesno(
            "Confirm Customer Release TDA4 NOR",
            "This will perform the following operations:\n\n"
            f"1️⃣ Transfer '{file_name}' to /tmp/ on the board\n"
            f"   (File size: {file_size_gb:.2f} GB)\n\n"
            "2️⃣ Wait for 2 minutes (preparation time)\n\n"
            "3️⃣ Erase /dev/fs1 partition\n\n"
            "4️⃣ Flash image to /dev/fs1 with 64k block size\n\n"
            "⚠️ This will erase all data on /dev/fs1!\n\n"
            "This process may take several minutes.\n\n"
            "Are you sure you want to continue?"
        ):
            self.add_log("Customer Release TDA4 NOR cancelled by user", "WARNING")
            return
        
        self.status_label.configure(text="⏳ Starting Customer Release TDA4 NOR...")
        
        # Execute complete Step 5 operation
        success = self.backend.step5_customer_release_tda4_nor(file_path, board_ip)
        
        if success:
            self.add_log("="*60, "SUCCESS")
            self.add_log("STEP 5 COMPLETE: CUSTOMER RELEASE TDA4 NOR SUCCESSFUL!", "SUCCESS")
            self.add_log("="*60, "SUCCESS")
            
            self.status_label.configure(text="✅ Customer Release TDA4 NOR completed")
            
            # Highlight the button as completed
            if hasattr(self, 'step5_buttons') and len(self.step5_buttons) > 0:
                btn = self.step5_buttons[0]
                btn.configure(fg_color="#2ECC71", hover_color="#27AE60", text_color="white")
                current_text = btn.cget('text')
                if "✅" not in current_text:
                    btn.configure(text=f"✅ {current_text}")
            
            messagebox.showinfo(
                "Customer Release TDA4 NOR Complete",
                "✅ Customer Release TDA4 NOR completed successfully!\n\n"
                "The image has been flashed to /dev/fs1.\n\n"
                "Operations completed:\n"
                "✓ File transferred to /tmp/\n"
                "✓ 2-minute wait completed\n"
                "✓ /dev/fs1 erased\n"
                "✓ Image flashed to /dev/fs1 with 64k block size\n\n"
                "You can now proceed to Step 6."
            )
        else:
            self.add_log("✗ Customer Release TDA4 NOR failed!", "ERROR")
            self.status_label.configure(text="❌ Customer Release TDA4 NOR failed")
            messagebox.showerror(
                "Customer Release TDA4 NOR Failed",
                "Customer Release TDA4 NOR operation failed!\n\n"
                "Please check the logs for details.\n\n"
                "Possible issues:\n"
                "• Insufficient space on board\n"
                "• Network connection issues\n"
                "• File corruption\n"
                "• Permission issues\n"
                "• /dev/fs1 not available"
            )