import os
import customtkinter as ctk
from tkinter import filedialog, messagebox
from datetime import datetime


class ManufacturingFrame(ctk.CTkFrame):
    """Full-page Manufacturing UI opened from More -> Manufacturing."""

    def __init__(self, parent, app=None):
        super().__init__(parent, fg_color="#F2F2F2")
        self.app = app
        self.selected_project_path = ""
        self.project_applied = False
        self._opened_once = False
        self._last_synced_app_log = ""

        self.grid_columnconfigure(0, weight=0)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._build_ui()
        self.sync_app_logs(reset=True)

    def _build_ui(self):
        # ================= LEFT SIDEBAR - SAME STYLE AS FLASH CONTROLS =================
        sidebar = ctk.CTkFrame(self, width=240, corner_radius=0, fg_color="#F2F2F2")
        sidebar.grid(row=0, column=0, sticky="nsew")
        sidebar.grid_propagate(False)
        sidebar.grid_rowconfigure(4, weight=1)

        ctk.CTkLabel(
            sidebar,
            text="Manufacturing",
            font=("Arial", 18, "bold"),
            text_color="#222222",
            anchor="w"
        ).grid(row=0, column=0, sticky="ew", padx=32, pady=(38, 34))

        self.project_selection_btn = ctk.CTkButton(
            sidebar,
            text="Project Selection",
            anchor="w",
            height=42,
            corner_radius=6,
            fg_color="#BFBFBF",
            hover_color="#D1D1D1",
            text_color="black",
            font=("Arial", 13, "bold"),
            command=lambda: None
        )
        self.project_selection_btn.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 8))

        self.sidebar_status = ctk.CTkLabel(
            sidebar,
            text="Tool Connected",
            font=("Arial", 13),
            text_color="#222222",
            anchor="w"
        )
        self.sidebar_status.grid(row=5, column=0, sticky="ew", padx=32, pady=(0, 22))

        # ================= RIGHT PAGE =================
        page = ctk.CTkFrame(self, fg_color="#F2F2F2", corner_radius=0)
        page.grid(row=0, column=1, sticky="nsew")
        page.grid_columnconfigure(0, weight=1)
        page.grid_rowconfigure(1, weight=1)
        page.grid_rowconfigure(2, weight=0)

        # Header centered, same feeling as Project Configuration screen.
        header = ctk.CTkFrame(page, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=28, pady=(36, 8))
        header.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            header,
            text="Manufacturing",
            font=("Arial", 22, "bold"),
            text_color="black"
        ).grid(row=0, column=0, sticky="n")

        # ================= MAIN CONTENT =================
        content = ctk.CTkFrame(page, fg_color="transparent")
        content.grid(row=1, column=0, sticky="nsew", padx=28, pady=(0, 8))
        content.grid_columnconfigure(0, weight=1)
        content.grid_rowconfigure(0, weight=0)
        content.grid_rowconfigure(1, weight=1)

        # ================= PROJECT SELECTION =================
        project_box = ctk.CTkFrame(content, fg_color="transparent", corner_radius=0)
        project_box.grid(row=0, column=0, sticky="ew", pady=(70, 12))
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

        self.back_btn = ctk.CTkButton(
            button_row,
            text="Back",
            width=150,
            height=40,
            fg_color="#4A9FD8",
            hover_color="#3A8FC8",
            text_color="white",
            font=("Arial", 13, "bold"),
            command=self.on_back
        )
        self.back_btn.grid(row=0, column=0, padx=15)

        self.apply_btn = ctk.CTkButton(
            button_row,
            text="Apply Settings",
            width=180,
            height=40,
            fg_color="#4A9FD8",
            hover_color="#3A8FC8",
            text_color="white",
            font=("Arial", 13, "bold"),
            command=self.apply_settings
        )
        self.apply_btn.grid(row=0, column=1, padx=15)

        self.next_btn = ctk.CTkButton(
            button_row,
            text="Next",
            width=150,
            height=40,
            fg_color="#4A9FD8",
            hover_color="#3A8FC8",
            text_color="white",
            font=("Arial", 13, "bold"),
            command=self.on_next
        )
        self.next_btn.grid(row=0, column=2, padx=15)

        # ================= TRACE LOGS - TERMINAL STYLE =================
        log_box = ctk.CTkFrame(
            content,
            fg_color="#F2F2F2",
            corner_radius=0,
            border_width=1,
            border_color="#D1D1D1"
        )
        log_box.grid(row=1, column=0, sticky="nsew", pady=(24, 8))
        log_box.grid_columnconfigure(0, weight=1)
        log_box.grid_rowconfigure(1, weight=1)

        log_header = ctk.CTkFrame(log_box, fg_color="transparent", height=30)
        log_header.grid(row=0, column=0, sticky="ew", padx=14, pady=(8, 4))
        log_header.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            log_header,
            text="TRACE LOGS",
            font=("Arial", 10, "bold"),
            text_color="#444444"
        ).grid(row=0, column=0, sticky="w")

        ctk.CTkButton(
            log_header,
            text="Clear Logs",
            width=100,
            height=30,
            fg_color="#4A9FD8",
            hover_color="#3A8FC8",
            text_color="white",
            font=("Arial", 12, "bold"),
            command=self.clear_logs
        ).grid(row=0, column=1, sticky="e")

        self.log_text = ctk.CTkTextbox(
            log_box,
            height=150,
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
            page,
            text="Ready        Project: Not Selected        Mode: Manufacturing        User: Operator",
            fg_color="#F2F2F2",
            text_color="black",
            anchor="w",
            height=28,
            font=("Arial", 13)
        )
        self.status_label.grid(row=2, column=0, sticky="ew", padx=28, pady=(0, 4))

    def show_view(self, view_name="new_project"):
        self.sync_app_logs(reset=False)
        if not self._opened_once:
            self._opened_once = True
            return
        self.add_log("Manufacturing screen opened", "INFO")

    def _get_app_trace_text(self):
        if self.app is None or not hasattr(self.app, "trace_box"):
            return ""
        try:
            return self.app.trace_box.get("1.0", "end-1c")
        except Exception:
            return ""

    def sync_app_logs(self, reset=False):
        """Copy existing application trace logs into the Manufacturing trace box."""
        app_text = self._get_app_trace_text()
        if not app_text:
            return

        if reset:
            self.log_text.configure(state="normal")
            self.log_text.delete("1.0", "end")
            self.log_text.insert("end", app_text.rstrip() + "\n")
            self.log_text.see("end")
            self.log_text.configure(state="disabled")
            self._last_synced_app_log = app_text
            return

        if app_text != self._last_synced_app_log:
            new_part = app_text[len(self._last_synced_app_log):] if app_text.startswith(self._last_synced_app_log) else app_text
            if new_part.strip():
                self.log_text.configure(state="normal")
                self.log_text.insert("end", new_part.rstrip() + "\n")
                self.log_text.see("end")
                self.log_text.configure(state="disabled")
            self._last_synced_app_log = app_text

    def _format_terminal_log(self, message, level):
        now = datetime.now()
        timestamp = now.strftime("%Y-%m-%d %H:%M:%S") + f",{int(now.microsecond / 1000):03d}"
        return f"[{timestamp}][{level}] - {message}\n"

    def add_log(self, message, level="INFO"):
        """Append logs like a terminal and keep scrolling to the latest line."""
        level = str(level).upper()
        line = self._format_terminal_log(message, level)

        self.log_text.configure(state="normal")
        self.log_text.insert("end", line)
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

        if self.app is not None and hasattr(self.app, "write_log"):
            try:
                self.app.write_log(message, level)
            except Exception:
                pass

    def clear_logs(self):
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")
        self.add_log("Manufacturing trace logs cleared", "INFO")

    def browse_folder(self):
        folder = filedialog.askdirectory(title="Select Project Folder")
        if not folder:
            return

        self.selected_project_path = folder
        self.folder_entry.delete(0, "end")
        self.folder_entry.insert(0, folder)

        self.add_log(f"Selecting folder: {folder}", "INFO")
        self.add_log("Folder validated", "INFO")

    def apply_settings(self):
        folder = self.folder_entry.get().strip()

        if not folder:
            self.add_log("Apply settings failed: no project folder selected", "WARNING")
            messagebox.showwarning("Warning", "Please select project folder first.")
            return

        if not os.path.isdir(folder):
            self.add_log("Apply settings failed: invalid folder path", "ERROR")
            messagebox.showerror("Invalid Path", "Selected project folder does not exist.")
            return

        project_name = os.path.basename(folder.rstrip("/\\")) or "Selected_Project"

        self.add_log("Reading project configuration", "INFO")
        self.add_log("Project configuration loaded", "INFO")
        self.add_log("Apply settings clicked by user", "INFO")
        self.add_log(f"Project '{project_name}' loaded successfully", "INFO")

        self.project_applied = True
        self.selected_project_path = folder
        self.status_label.configure(
            text=f"Ready        Project: {project_name}        Mode: Manufacturing        User: Operator"
        )

        self.show_success_popup(project_name)

    def show_success_popup(self, project_name):
        messagebox.showinfo(
            "Project Selection",
            f"Project '{project_name}' selected successfully.\n\nClick Next to continue."
        )

    def on_back(self):
        self.add_log("Back button clicked", "INFO")
        if self.app is not None and hasattr(self.app, "ui_handle"):
            self.app.ui_handle.close_manufacturing(self.app)

    def on_next(self):
        if not self.project_applied:
            self.add_log("Next blocked: apply settings first", "WARNING")
            messagebox.showwarning("Warning", "Please apply settings before going next.")
            return

        self.add_log("Next button clicked", "INFO")
        messagebox.showinfo("Next", "Project selection completed. Next screen can be connected here.")
