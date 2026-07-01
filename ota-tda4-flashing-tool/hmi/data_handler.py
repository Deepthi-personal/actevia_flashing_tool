import time
import os
import platform
import ipaddress
import json
from datetime import datetime
from tabulate import tabulate
from hal.vector_vflash import VectorvFlashAbstraction
from core.flashing_engine import FlashingEngine
from core.state_machine import StateMachine
from core.tda4_engine import TDA4Engine
from core.mock_vflash_engine import MockVFlashEngine
from db.db_handler import Database
from config.conf import flash_modes, db_name, flash_history_table, parent_table


class DataHandler:
    """Requirement: Input validation and SQL logging"""
    def __init__(self):
        self.db = Database()
        self.db.connect(db_name)
        self.flash_tb = True if len(self.create_flash_history_table()) == 0 else False

    def __del__(self):
        """Object destructor to ensure connection doesn't hang."""
        if hasattr(self, 'db') and self.db and self.db.db_conn:
            self.db.close()

    @staticmethod
    def create_engine(mode: str, engine_config: dict, is_cli=False):
        mode = mode.strip().lower()
        if mode == flash_modes.get("vflash").lower():
            engine_type = engine_config.get('vflash_engine', 'vflash').strip().lower()
            if engine_type == "mock":
                return MockVFlashEngine()
            os_type = platform.system()  # 'Windows' or 'Linux'
            if os_type == "Windows":
                abstraction = VectorvFlashAbstraction()
                return FlashingEngine(abstraction, is_cli=is_cli)
            elif os_type == "Linux":
                # You would likely need a completely different Abstraction
                # using something like 'SocketCAN' instead of Vector DLLs
                raise NotImplementedError("Vector Vflash does not support Linux")
        elif mode == "mock":
            return MockVFlashEngine()
        elif mode == flash_modes.get("tda4scp").lower():
            # raise NotImplementedError("Engines for 'others' are not yet implemented.")
            # abstraction = TDA4FlasherHAL()
            return TDA4Engine(is_cli=is_cli)
        elif mode == flash_modes.get("uds_doip").lower():
            return StateMachine(is_cli=is_cli)
        else:
            raise ValueError(f"Unknown mode: {mode}")

    @staticmethod
    def validate_vflash_paths(vflash_path, messagebox):
        errors = []

        # Normalize inputs (handle None and spaces)
        # dll_path = (dll_path or "").strip()
        vflash_path = (vflash_path or "").strip()
        # ---- DLL path checks ----
        # if not dll_path:
        #     errors.append("DLL file path is empty.")
        # elif not os.path.isfile(dll_path):
        #     errors.append(f"DLL file does not exist:\n{dll_path}")
        # ---- vFlash path checks ----
        if not vflash_path:
            errors.append("vFlash file path is empty.")
        elif not os.path.isfile(vflash_path):
            errors.append(f"vFlash file does not exist:\n{vflash_path}")
        if errors:
            messagebox.showerror(
                "Invalid Configuration Paths",
                "\n\n".join(errors)
            )
            return False
        return True

    @staticmethod
    def validate_inputs(cls, file_path, messagebox=None):
        if messagebox is None:
            return cls.validate_inputs_from_gui(file_path)
        errors = []
        file_path = (file_path or "").strip()
        if not file_path:
            errors.append("file path is empty.")
        if not os.path.isfile(file_path):
            errors.append(f"File does not exist:\n{file_path}")
        if errors:
            messagebox.showerror(
                "Invalid Configuration Paths",
                "\n\n".join(errors)
            )
            return False
        return True

    @staticmethod
    def is_valid_ip(ip_string):
        try:
            ipaddress.ip_address(ip_string)
            return True
        except ValueError:
            return False

    @staticmethod
    def validate_tda4_config(config_data):
        """
        Validates the paths for the TDA4 upflash procedure.
        Checks for mandatory boot and image files defined in the config.
        """
        errors = []
        if not config_data.get("variant"):
            errors.append(f"Variant name not valid: {config_data.get('variant')}")
        # if not config_data.get("passwords", {}).get('qnx', ''):
        #     errors.append(f"Invalid qnx password")
        # if not config_data.get("passwords", {}).get('emmc', ''):
        #     errors.append(f"Invalid emmc password")
        network = config_data.get("network", {})
        variant_ip = network.get(f'{config_data.get("variant")}_ip')
        if not DataHandler.is_valid_ip(network.get(f"{config_data.get('variant')}_ip")):
            errors.append(f"Invalid targetip: {variant_ip}")
        tiny_ip = network.get(f"{config_data.get('tiny_ip')}")
        if not DataHandler.is_valid_ip(network.get("tiny_ip")):
            errors.append(f"Invalid tinyqnxip: {tiny_ip}")
        if not network.get("user"):
            errors.append(f"Invalid username: {network.get('user')}")

        src = config_data.get("src", {})
        # Mandatory files based on your 14-step standalone script
        required_keys = ["boot_scr", "tiny_ifs", "dtb", "ethfw", "nor", "boot0", "emmc"]

        for key in required_keys:
            path = src.get(key, "").strip()
            from pathlib import Path
            if not path:
                errors.append(f"Missing path for: {key}")
            elif not os.path.isfile(path):
                errors.append(f"File not found for {key}:\n{path}")

        if errors:
            return False, ",".join(errors)
        return True, "Validation Success"


    @staticmethod
    def validate_inputs_from_gui(file_path):
        if not file_path or not os.path.exists(file_path):
            return False, "Firmware file not found!"
        return True, "Valid"

    def log_event(self, level, msg):
        # Requirement: Initializes Logger Module and logs appropriately
        timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        print(f"[{level}] {timestamp}: {msg}")

    @staticmethod
    def display_ecu_table(data):
        # 1. Prepare the Binary File list (joining names with newlines)
        files = "\n".join([f['file'] for f in data.get('flash_files', [])]) if data.get('flash_files') else 'NA'

        # 2. Define Table Headers (Matches your GUI logic)
        headers = ["Attribute", "New", "Current"]

        # 3. Structure the rows
        # We use \n within strings; tabulate handles multi-line cells automatically.
        table_rows = [
            ["SoftwareVersion", data.get('cs_version', 'NA'), "NA"],
            ["Files", files, "NA"]
        ]

        # 4. Print the table using 'grid' or 'fancy_grid' for a polished look
        print("\n" + "=" * 20 + " ECU FLASH DETAILS " + "=" * 20)
        print(f"ECU Name: {data.get('ecu')}")
        print(tabulate(table_rows, headers=headers, tablefmt="grid"))

    def load_default_config(self, app):
        cfg = app.json_data
        try:

            other_cfg = cfg.get("uds_doip", {})
            bin_path = other_cfg.get("bin_file", "")

            if "config_path" in app.dynamic_inputs and bin_path:
                app.dynamic_inputs["config_path"].delete(0, "end")
                app.dynamic_inputs["config_path"].insert(0, bin_path)

            app.write_log("Default binary paths loaded from config_path.json", "DEBUG")

        except Exception as e:
            app.write_log(f"Failed to load configuration: {e}", "ERROR")

    def load_default_vflash_config(self, app):
        cfg = app.json_data
        try:

            vflash_cfg = cfg.get(app.vflash_mode, {})
            # dll_path = vflash_cfg.get("dll_path", "")
            vflash_path = vflash_cfg.get("vflash_path", "")

            # if "dll_path" in app.dynamic_inputs and dll_path:
            #     app.dynamic_inputs["dll_path"].delete(0, "end")
            #     app.dynamic_inputs["dll_path"].insert(0, dll_path)

            if "config_path" in app.dynamic_inputs and vflash_path:
                app.dynamic_inputs["config_path"].delete(0, "end")
                app.dynamic_inputs["config_path"].insert(0, vflash_path)

            app.write_log("Default vFlash paths loaded from config_path.json", "DEBUG")

        except Exception as e:
            app.write_log(f"Failed to load configuration: {e}", "ERROR")

    @staticmethod
    def update_vflash_config_json(json_file_path, config_json, ui_vflash_path):
        config_file = json_file_path #os.path.join(os.getcwd(), "config_path.json")
        # json_dll = ""
        json_vflash = ""
        data = config_json
        # Load existing config
        try:
            vflash = data.get(flash_modes.get("vflash"), {})
            # json_dll = vflash.get("dll_path", "")
            json_vflash = vflash.get("vflash_path", "")
        except Exception as e:
            print(f"Failed to read config_path.json: {e}")
            return False, f"Failed to read config_path.json: {e}"
        # Normalize paths for safe comparison
        # ui_dll_norm = os.path.normpath(ui_dll_path)
        ui_vflash_norm = os.path.normpath(ui_vflash_path)
        # json_dll_norm = os.path.normpath(json_dll) if json_dll else ""
        json_vflash_norm = os.path.normpath(json_vflash) if json_vflash else ""
        # Compare
        if ui_vflash_norm == json_vflash_norm:
            # Nothing changed
            print("UI paths match JSON. No update needed")
            return True, "UI paths match JSON. No update needed"
        # Update JSON only if different
        data[flash_modes.get("vflash")] = {
            "vflash_path": ui_vflash_path
        }
        try:
            with open(config_file, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=4)
            print("config.json updated",)
            return True, "config.json updated",
        except Exception as e:
            print(f"Failed to update config_path.json: {e}")
            return False, f"Failed to update config_path.json: {e}"

    @staticmethod
    def update_tda4_config_json(json_file_path, config_json, ui_bin_fpath):
        print(f"Working on json file update")
        config_file = json_file_path #os.path.join(os.getcwd(), "config_path.json")
        bin_fpath = ""
        data = config_json
        # Load existing config
        try:
            others = data.get("uds_doip", {})
            bin_fpath = others.get("bin_file", "")
        except Exception as e:
            print(f"Failed to read config_path.json: {e}")
            return False, f"Failed to read config_path.json: {e}"
        # Normalize paths for safe comparison
        ui_bin_norm = os.path.normpath(ui_bin_fpath)
        json_bin_norm = os.path.normpath(bin_fpath) if bin_fpath else ""
        # Compare
        if ui_bin_norm == json_bin_norm:
            print("UI paths match JSON. No update needed")
            return True, "UI paths match JSON. No update needed" # Nothing changed
        # Update JSON only if different
        data["uds_doip"] = {
            "bin_file": ui_bin_fpath
        }
        try:
            with open(config_file, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=4)

            print("config.json updated")
            return True, "config.json updated"
        except Exception as e:
            print(f"Failed to update config.json: {e}")
            return False, f"Failed to update config.json: {e}"

    def create_flash_history_table(self):
        return self.db.create_table(flash_history_table, parent_table.get(flash_history_table))

    def log_flash_start(self, *args):
        self.db.insert_data(flash_history_table, list(parent_table.get(flash_history_table).get("columns").keys()), args)

    def log_flash_end(self, flash_id, end_time, status, failure_reason=None):
        self.db.update_flash_end(
            flash_history_table, flash_id, end_time, status, failure_reason=failure_reason
        )

