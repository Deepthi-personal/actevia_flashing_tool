import time
from utils.logger import get_logger, log_dir

logger = get_logger(__name__)

class FlashingEngine:
    def __init__(self, abstraction, is_cli=False):
        self.is_cli = is_cli
        self.abstraction = abstraction
        self.is_flashing = False
        self._thread_active = False
        self.sm_config = {
            "running": False,
            "progress": 0,
            "result": None,
            "start_time": 0.0,
            "timeout": 0  # You can also make this configurable
        }

    def validate_and_load(self, **params):
        success, msg = self.abstraction.link_hardware()
        if not success: return False, msg
        return self.abstraction.parse_project_details(**params)

    def run_flash_sequence(self, config_path, progress_handler, completion_handler):
        try:
            self._thread_active = True
            logger.info("******* STARTING FLASH SEQUENCE *******")
            if not self.abstraction.init_flag:
                if not self.abstraction.initialize():
                    raise RuntimeError(f"{self.abstraction.last_error}")
            if not self.abstraction.load_project(config_path):
                raise RuntimeError(f"{self.abstraction.last_error}")
            if not self.abstraction.activate_reporting(log_dir):
               raise RuntimeError(f"{self.abstraction.last_error}")

            def internal_status_mgr(s):
                error_info = ""
                logger.debug("Before flashoutcome")
                if s != 0:
                    error_info = self.abstraction.get_error_code(s, check_status=True, step='FlashOutcome')
                completion_handler(s, error_msg=error_info)
                self.is_flashing = False
                self._session_active = False

            self.sm_config["start_time"] = time.time()
            if not self.abstraction.start_flash(progress_handler, internal_status_mgr):
                raise RuntimeError(f"{self.abstraction.last_error}")

            self.is_flashing = True
            self.sm_config["running"] = True
            while self.is_flashing:
                time.sleep(0.1)
            # Brief pause to let DLL threads settle after callback
            time.sleep(0.2)
        except Exception as e:
            self.is_flashing = False
            completion_handler(-1, error_msg=str(e))
        finally:
            logger.debug("Starting hardware cleanup...")
            try:
                # CLI: delinkdll=True (Hard Cleanup)
                # GUI: delinkdll=False (Soft Cleanup for re-flashing)
                self.cleanup(delinkdll=self.is_cli)
            except Exception as e:
                logger.error(f"Cleanup error: {e}")
            self._thread_active = False
            logger.debug("Thread finished. Hardware is now safe to use again.")
            logger.info("******* FLASH SEQUENCE COMPLETE *******")

    def abort(self, delinkdll=False):
        logger.debug("[ABORTING] Signal received.")
        if self.is_flashing:
            self.abstraction.stop_flash()
            self.is_flashing = False
            logger.debug("Abort signal sent to DLL.")

    def cleanup(self, delinkdll=False):
        """Unified cleanup to ensure hardware is released."""
        try:
            logger.debug(f"[CLEANING UP delink={delinkdll}]")
            self.sm_config["running"] = False
            stopflash_needed = self.is_flashing
            self.is_flashing = False
            # shutdown() handles stop_flash and deinitialize internally
            self.abstraction.shutdown(stopflash=stopflash_needed, delinkdll=delinkdll)
        except Exception as e:
            logger.warning(f"[WARN] Cleanup failed safely: {e}")