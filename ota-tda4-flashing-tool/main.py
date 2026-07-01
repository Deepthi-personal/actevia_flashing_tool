import argparse
import sys
import os
import json
import getpass
import queue
import logging
import platform
# -------------------------------
# 1. Setup logging FIRST
# -------------------------------
from utils.logger import setup_logger, get_logger, resource_path, set_runtime_log_level, log_levels, GuiLogHandler, CustomFormatter
from com.com_lib import generate_unique_id, update_time_config
from config.conf import flash_modes, timezones

os_type = platform.system()
setup_logger(user_level="INFO")
logger = get_logger(__name__)
SESSION_ID = generate_unique_id()
logger.info(f"Flash Tool Application starting | Session ID: {SESSION_ID}")

def load_config(input_config_file, uds_doip=False, tda4=False):
    config_path = resource_path(input_config_file, is_config=True)
    abs_path = os.path.abspath(config_path)
    if not os.path.isfile(abs_path):
        if uds_doip:
            default_structure = {"uds_doip": {"bin_file": ""}}
        elif tda4:
            default_structure = {"network": {}, "windows": {}, "dst": {}}
        else:
            default_structure = {"vflash": {"vflash_path": ""}}
        try:
            with open(config_path, "w") as f:
                json.dump(default_structure, f, indent=4)
        except Exception as e:
            raise RuntimeError(f"Could not create default config at {abs_path}: {e}")
    try:
        with open(abs_path, "r", encoding="utf-8") as f:
            return json.load(f), abs_path
    except json.JSONDecodeError as e:
        raise RuntimeError(f"Syntax error in engine_config.json: {e.msg} at line {e.lineno}")
    except PermissionError:
        raise RuntimeError(f"Permission denied: Cannot read {abs_path}. Check if the file is open elsewhere.")
    except Exception as e:
        raise RuntimeError(f"Unexpected error loading engine config: {str(e)}")

def main():
    common_args = argparse.ArgumentParser(add_help=False)
    common_args.add_argument("--loglevel", type=str, default="INFO",
                             help="log level settings DEBUG, INFO, ERROR, WARNING")
    common_args.add_argument("--epoch-timezone", type=str, choices=[tz.split(" ")[0].lower() for tz in timezones], required=False,
                             help="Set Epoch Timezone")

    parser = argparse.ArgumentParser(description="ECU Flashing Tool")
    # Create subparsers for different modes
    subparsers = parser.add_subparsers(dest="mode", help="Execution Mode")

    # --- VFLASH MODE SUBPARSER ---
    vflash_parser = subparsers.add_parser("vflash", aliases=['VFLASH'], parents=[common_args], help="Run in vFlash Mode")
    vflash_parser.add_argument("--config", type=str, required=True, help="Path to .vflashpack file")
    # vflash_parser.add_argument("--dll", type=str, required=True, help="Path to Vector DLL")
    # vflash_parser.add_argument("--loglevel", type=str, default="INFO", help="log level settings DEBUG,INFO,ERROR,WARNING")
    # vflash_parser.add_argument("--epoch-timezone", type=str, choices=timezones, required=False, help="Set Epoch Timezone")

    # --- TDA4-SCP MODE SUBPARSER ---
    tda4_parser = subparsers.add_parser("tda4-scp", parents=[common_args], help="Run in tda4 Mode")
    tda4_parser.add_argument("--variant", type=str.lower, required=True, choices=["ospas1", "ospas2"],  # Limits input to these two options
        help="Target hardware version (ospas1 or ospas2)"
    )

    others_parser = subparsers.add_parser("tda4", aliases=['TDA4'], parents=[common_args], help="Run in TDA4 Mode")
    others_parser.add_argument("--binary", type=str, required=True, help="binary file path")


    json_config, path = load_config("config.json")
    log_queue = None
    if not json_config:
        logger.error(f"Config file not correct or empty at {path}")
        return

    # 1. Detection Logic for GUI vs CLI
    if len(sys.argv) == 1:
        log_queue = queue.Queue()
        gui_handler = GuiLogHandler(log_queue)
        formatter = CustomFormatter("[%(asctime)s][%(levelname)s] - %(message)s")
        gui_handler.setFormatter(formatter)
        # Attach to root to catch "Defaulting to GUI", "vFlash env init", etc.
        logging.getLogger().addHandler(gui_handler)

        # Launch GUI
        logger.debug("Defaulting to GUI...")
        # Default: Launch HMI
        from hmi.flash_tool_app import FlashToolApp
        # with open("firmware.bin", "wb") as f:
        #     f.write(os.urandom(50000))
        FlashToolApp(path, json_config, log_queue, SESSION_ID).mainloop()
    else:
        # 2. Parse CLI Arguments
        args = parser.parse_args()
        flash_modes.update({"vflash": "vflash","uds_doip": "TDA4", "tda4scp": "TDA4-SCP"})
        loglevel = str(args.loglevel).upper()
        if loglevel in log_levels:
            logger.info(f"Setting log level to user value: {args.loglevel}")
            set_runtime_log_level(loglevel)
        if args.epoch_timezone:
            user_tz = args.epoch_timezone.upper()
            match_index = next((i for i, full_tz in enumerate(timezones)
                                if full_tz.startswith(user_tz + " ")), None)
            if match_index is not None:
                selected_tz_string = timezones[match_index]
                update_time_config('EPOCH', selected_tz_string)
                logger.info(f"Timezone set to {timezones[match_index]}")
            else:
                logger.warning("Incorrect Timezone selected, setting system time as default")
        logger.debug("Starting in CLI mode...")
        from hmi.flash_tool_cli import RunCLI
        if args.mode.lower() == flash_modes.get("vflash").lower():
            if os_type == "Windows":
                if not args.config or not args.config.endswith('.vflashpack'):
                    logger.error(f"Invalid configuration provided: config:{args.config}")
                    return
                cli_obj = RunCLI(args.mode, path, json_config, SESSION_ID, vflash_path=args.config)
                cli_obj.run_cli()
            else:
                logger.info(f"mode: {args.mode.lower()} not supported on {os_type}")
        elif args.mode.lower() == flash_modes.get("uds_doip").lower():
            if not args.binary or not args.binary.endswith('.bin'):
                logger.error(f"Invalid configuration provided: binary:{args.binary}")
                return
            print(f"mode: {args.mode}")
            cli_obj = RunCLI(args.mode, path, json_config, SESSION_ID, bin_file=args.binary)
            cli_obj.run_cli()
        elif args.mode == flash_modes.get("tda4scp").lower():
            if os_type == "Linux":
                print(f"mode: {args.mode}")
                print(f"variant: {args.variant}")
                print(f"loglevel: {args.loglevel}")
                from hal.tda4_flash import ensure_sshpass_installed
                ensure_sshpass_installed()
                target_pwd = getpass.getpass("Enter QNX Password: ")
                # emmc_pwd = getpass.getpass("Enter EMMC Password: ")
                if "tda4_scp" not in json_config:
                    json_config["tda4_scp"] = {}
                json_config["tda4_scp"].update({
                    "variant": args.variant,
                    # "passwords": {
                         "qnx": target_pwd,
                    #     "emmc": emmc_pwd
                    # }
                })
                cli_obj = RunCLI(args.mode, path, json_config, SESSION_ID)
                cli_obj.run_cli()
            else:
                logger.info(f"mode:{args.mode.lower()} not supported on {os_type}")
        else:
            logger.warning(f"Engine for {args.mode} is not yet implemented.")


if __name__ == "__main__":
    # python main.py vflash --config "C:\Actevia\Flashing\Arun\ADAS1_App_C480RC2.vflashpack" --dll "C:\Program Files (x86)\Vector vFlash 10\Bin\VFlashAutomation64.dll"
    # python main.py tda4-scp --variant "ospas1"
    # python main.py tda4 --binary "C:\Actevia\Flashing\ActFlashTool\Cursor_Integration\integrated_phase123\firmware.bin"
    main()