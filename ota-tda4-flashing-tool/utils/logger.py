import logging
import logging.config
import yaml
import os
import sys
from datetime import datetime
from logging.handlers import RotatingFileHandler
from com.com_lib import get_current_timestamp #MODIFIED

# CUSTOM FORMATTER FOR EPOCH TIME START
class CustomFormatter(logging.Formatter):
    def formatTime(self, record, datefmt=None):
        return get_current_timestamp()

_uds_logging_enabled = False
_logger_initialized = False
output_dir = ""
log_dir = ""
run_log_dir = ""#added
log_levels = ["DEBUG", "INFO", "WARNING", "ERROR"]
def resource_path(relative_path, is_config=False):
    """
    Safely resolves paths for both Development and PyInstaller.
    """
    # 1. HANDLE EXE (PyInstaller)
    if hasattr(sys, '_MEIPASS'):
        if is_config:
            # User-editable config stays next to the .exe
            exe_dir = os.path.dirname(os.path.abspath(sys.argv[0]))
            return os.path.join(exe_dir, relative_path)
        else:
            # Static assets (YAML, images) stay inside the temp bundle
            return os.path.join(sys._MEIPASS, relative_path)

    # 2. HANDLE DEVELOPMENT (Standard Python)
    # Start looking from the Project Root (where main.py is)
    # This assumes your structure is: Project/utils/logger.py
    current_file_dir = os.path.dirname(os.path.abspath(__file__))

    # Try 3 potential locations to find the file
    search_locations = [
        os.path.normpath(os.path.join(current_file_dir, relative_path)),  # Same folder
        os.path.normpath(os.path.join(current_file_dir, "..", relative_path)),  # One level up (Root)
        os.path.normpath(os.path.join(current_file_dir, "..", "..", relative_path))  # Two levels up
    ]

    for loc in search_locations:
        if os.path.isfile(loc):
            return loc

    # Fallback: if not found, return the most likely path (Root)
    # project_root = os.path.abspath(os.path.join(current_file_dir, ".."))
    # return os.path.normpath(os.path.join(project_root, relative_path))
    return search_locations[1]

class GuiLogHandler(logging.Handler):
    def __init__(self, log_queue):
        super().__init__()
        self.log_queue = log_queue

    def emit(self, record):
        # REMOVE the "if record.name == 'flash.ui': return" line.
        # We want ALL logs to go to the UI now that it's thread-safe.
        try:
            root_level = logging.getLogger().getEffectiveLevel()
            # FILTER HERE
            if record.levelno < root_level:
                return
            msg = self.format(record)
            # This is the thread-safe "bucket"
            self.log_queue.put_nowait((msg, record.levelname))
        except Exception:
            pass

class ProgressAwareStreamHandler(logging.StreamHandler):
    """
    Custom console handler used by YAML config.
    """
    def emit(self, record):
        try:
            msg = self.format(record)

            if getattr(record, "progress", False):
                # \r → go to line start
                # \033[K → clear line (ANSI)
                self.stream.write("\r\033[K" + msg)
            else:
                self.stream.write(msg + "\n")

            self.flush()
        except Exception:
            self.handleError(record)


def setup_logger(config_path=None, user_level="INFO"):
    global _logger_initialized
    if _logger_initialized:
        return

    logger = logging.getLogger()

    if config_path is None:
        config_path = resource_path(os.path.join("config","logger_config.yaml"), is_config=False)

    if not os.path.exists(config_path):
        raise FileNotFoundError(f"Logger config not found: {config_path}")

    with open(config_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)

    # if 'flash' in config['loggers']:
    #     config['loggers']['flash']['level'] = user_level
    #
    # # 2. Update the Console Handler level (crucial!)
    # # Even if the logger is DEBUG, the console handler will block it if it stays INFO
    # if 'console' in config['handlers']:
    #     config['handlers']['console']['level'] = user_level

    # Base directory (script or exe)
    if hasattr(sys, "_MEIPASS"):
        # Running as EXE
        base_dir = os.path.dirname(os.path.abspath(sys.executable))
    else:
        # Running as script
        import __main__
        if hasattr(__main__, '__file__'):
            base_dir = os.path.dirname(os.path.abspath(__main__.__file__))
        else:
            base_dir = os.path.dirname(os.path.abspath(sys.argv[0]))

    # logs/
    global log_dir
    log_dir = os.path.normpath(os.path.join(base_dir, "logs"))
    os.makedirs(log_dir, exist_ok=True)
    global output_dir
    output_dir = os.path.normpath(os.path.join(base_dir, "output"))

    # 🔑 Create ONE folder per run
    global run_log_dir

    if not run_log_dir:
        pid = os.getpid()
        run_ts = datetime.now().strftime("%Y%m%d_%H%M%S")

        run_log_dir = os.path.join(log_dir, f"run_{run_ts}_{pid}")
        os.makedirs(run_log_dir, exist_ok=True)
    # 3. Define the filename WITHOUT repeating the "logs/" folder name
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    # Inject filenames INSIDE run folder
    # config["handlers"]["vflash_file"]["filename"] = os.path.join(
    #     run_dir, f"vflash_log_{timestamp}.log"
    # )
    #
    # config["handlers"]["app_file"]["filename"] = os.path.join(
    #     run_dir, f"application_{timestamp}.log"
    # )
    #
    # config["handlers"]["uds_file"]["filename"] = os.path.join(
    #     run_dir, f"udsoncan_{timestamp}.log"
    # )
    #
    # config["handlers"]["doip_file"]["filename"] = os.path.join(
    #     run_dir, f"doip_{timestamp}.log"
    # )
    #
    # config["handlers"]["protocol_combined_file"]["filename"] = os.path.join(
    #     run_dir, f"udsoncan_doip_{timestamp}.log"
    # )
    #
    # config["handlers"]["generic_file"]["filename"] = os.path.join(
    #     run_dir, f"generic_logs_{timestamp}.log"
    # )
    try:
        # Apply logging
        logging.config.dictConfig(config)
        file_format = "[%(asctime)s] - [%(name)s] - [%(levelname)s] - %(message)s"
        console_format = "[%(asctime)s] [%(levelname)s] - %(message)s"
        # FORCE ALL LOGGERS TO FLOW INTO GENERIC.LOG
        # for name in logging.root.manager.loggerDict:
        #     logger = logging.getLogger(name)
        #     logger.propagate = True
        #
        # from logging.handlers import RotatingFileHandler
        # Create generic.log manually
        # formatter = CustomFormatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s")
        file_formatter = CustomFormatter(file_format)
        console_formatter = CustomFormatter(console_format)
        #MODIFIED END

        root = logging.getLogger()

        for handler in root.handlers:
            if isinstance(handler, ProgressAwareStreamHandler):
                handler.setFormatter(console_formatter)
            else:
                # Default for files (application.log, etc.)
                handler.setFormatter(file_formatter)

        generic_log_path = os.path.join(run_log_dir, "generic.log")

        file_handler = RotatingFileHandler(
            generic_log_path,
            maxBytes=5 * 1024 * 1024,
            backupCount=5,
            encoding='utf-8'
        )

        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(file_formatter)
        #end of logger changes
        # Attach to root logger
        # logging.getLogger().addHandler(file_handler)
        root = logging.getLogger()
        if not any(isinstance(h, RotatingFileHandler) for h in root.handlers):
            root.addHandler(file_handler)
        _logger_initialized = True
    except Exception as e:
        # If it fails, print exactly where it was trying to write for debugging
        print(f"CRITICAL: Logging failed to initialize {e}")
        raise e


def get_logger(name):
    return logging.getLogger(name)

def set_runtime_log_level(level_name):
    level = getattr(logging, level_name.upper(), logging.INFO)

    root_logger = logging.getLogger()
    root_logger.setLevel(level)

    # IMPORTANT: update ALL handlers dynamically
    for handler in root_logger.handlers:
        handler.setLevel(level)

    # ALSO update ALL existing loggers
    for name in logging.root.manager.loggerDict:
        logger = logging.getLogger(name)
        logger.setLevel(level)

def enable_vflash_logging(run_dir):
    vflash_dir = os.path.join(run_dir, "vflash")
    os.makedirs(vflash_dir, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = os.path.join(vflash_dir, f"vflash_{timestamp}.log")

    formatter = CustomFormatter(
        "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )

    handler = RotatingFileHandler(log_file, maxBytes=5*1024*1024, backupCount=5, encoding='utf-8')
    handler.setLevel(logging.DEBUG)
    handler.setFormatter(formatter)

    vflash_loggers = [
        "hal.vector_vflash",
        "core.flashing_engine",
        "hmi.flash_tool_app",
        "hmi.flash_tool_cli",
        "hmi.ui_handler",
        "hmi.data_handler"
    ]

    for name in vflash_loggers:
        logger = logging.getLogger(name)

        logger.addHandler(handler)
        logger.setLevel(logging.DEBUG)

        logger.propagate = True

    print(f"[DEBUG] vflash logging enabled → {log_file}")

def enable_tda4scp_logging(run_dir):
    tda4scp_dir = os.path.join(run_dir, "tda4_scp")
    os.makedirs(tda4scp_dir, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = os.path.join(tda4scp_dir, f"tda4scp_dir_{timestamp}.log")

    formatter = CustomFormatter(
        "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )

    handler = RotatingFileHandler(log_file, maxBytes=5*1024*1024, backupCount=5, encoding='utf-8')
    handler.setLevel(logging.DEBUG)
    handler.setFormatter(formatter)

    tda4scp_dir_loggers = [
        "hal.tda4_flash",
        "core.tda4_engine",
        "hmi.flash_tool_app",
        "hmi.flash_tool_cli",
        "hmi.ui_handler",
        "hmi.data_handler"
    ]

    for name in tda4scp_dir_loggers:
        logger = logging.getLogger(name)

        logger.addHandler(handler)
        logger.setLevel(logging.DEBUG)

        logger.propagate = True

    print(f"[DEBUG] tda4scp logging enabled → {log_file}")

def enable_uds_doip_logging(run_dir):
    global _uds_logging_enabled

    if _uds_logging_enabled:
        return

    _uds_logging_enabled = True

    # Create folder
    uds_doip_dir = os.path.join(run_dir, "uds_doip")
    os.makedirs(uds_doip_dir, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    # File paths
    log_files = {
        "application": os.path.join(uds_doip_dir, f"application_{timestamp}.log"),
        "doip": os.path.join(uds_doip_dir, f"doip_{timestamp}.log"),
        "udsoncan": os.path.join(uds_doip_dir, f"udsoncan_{timestamp}.log"),
        "combined": os.path.join(uds_doip_dir, f"udsoncan_doip_{timestamp}.log"),
    }

    formatter = CustomFormatter(
        "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )

    # =========================
    # APPLICATION (ROOT)
    # =========================
    root_logger = logging.getLogger()

    app_handler = RotatingFileHandler(
        log_files["application"], maxBytes=5*1024*1024, backupCount=5, encoding='utf-8'
    )
    app_handler.setFormatter(formatter)
    app_handler.setLevel(logging.DEBUG)

    app_logger = logging.getLogger("flash")
    app_logger.addHandler(app_handler)

    hmi_logger = logging.getLogger("hmi.flash_tool_app")
    hmi_logger.addHandler(app_handler)

    app_logger.propagate = True
    hmi_logger.propagate = True

    # =========================
    # UDS LOGGER
    # =========================
    uds_logger = logging.getLogger("UdsClient")

    udsoncan_handler = RotatingFileHandler(
        log_files["udsoncan"], maxBytes=5*1024*1024, backupCount=5, encoding='utf-8'
    )
    udsoncan_handler.setFormatter(formatter)
    udsoncan_handler.setLevel(logging.DEBUG)

    combined_handler = RotatingFileHandler(
        log_files["combined"], maxBytes=5*1024*1024, backupCount=5, encoding='utf-8'
    )
    combined_handler.setFormatter(formatter)
    combined_handler.setLevel(logging.DEBUG)

    uds_logger.addHandler(udsoncan_handler)
    uds_logger.addHandler(combined_handler)
    # uds_logger.setLevel(logging.DEBUG)
    uds_logger.setLevel(logging.NOTSET) # Modified

    uds_logger.propagate = True

    # =========================
    # DOIP LOGGER
    # =========================
    doip_logger = logging.getLogger("doipclient")

    doip_handler = RotatingFileHandler(
        log_files["doip"], maxBytes=5*1024*1024, backupCount=5, encoding='utf-8'
    )
    doip_handler.setFormatter(formatter)
    doip_handler.setLevel(logging.DEBUG)

    doip_logger.addHandler(doip_handler)
    doip_logger.addHandler(combined_handler)
    # doip_logger.setLevel(logging.DEBUG)
    doip_logger.setLevel(logging.NOTSET) # Modified

    doip_logger.propagate = True

    print(f"[DEBUG] UDS/DoIP logging enabled → {uds_doip_dir}")

