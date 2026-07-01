# core/mock_vflash_engine.py
 
import time
import ctypes
from ctypes import c_void_p, POINTER, cast
from enum import IntEnum
 
# Copy these enums from your old script (or import if you have them shared)
class FlashStatus(IntEnum):
    FS_Success = 0
    FS_Aborted = 10
    # Add others if needed
 
class FlashResult(IntEnum):
    FR_Success = 0
 
# Global state for mock
flash_state = {
    "running": False,
    "is_flashing": False
}
 
class MockVFlashEngine:
    def __init__(self):
        self.is_flashing = False
        self.abort_requested = False
        self.interrupt_requested = False
        self.sm_config = {
            "running": False,
            "progress": 0,
            "remaining": 0,
            "result": None,
            "start_time": 0.0,
            "timeout": 0  # You can also make this configurable
        }
 
    def request_interrupt(self, reason="INTERRUPT"):
        print(f"[MOCK] Interrupt requested: {reason}")
        self.interrupt_requested = True
        flash_state["running"] = False
 
    def validate_and_load(self, **kwargs):
        # Simulate successful config load
        config_path = kwargs.get("config_path", "")
        print(f"[MOCK] Validating and loading project: {config_path}")
        return True, {"ecu": "Mock ECU XYZ", "binaries": "mock_file.s19"}
 
    def run_flash_sequence(self, config_path, progress_callback, complete_callback):
        print("[MOCK] Starting mock flash sequence...")
        self.is_flashing = True
        self.abort_requested = False
        flash_state["running"] = True
        flash_state["is_flashing"] = True
        self.sm_config["start_time"] = time.time()
 
        try:
            for progress in range(0, 101, 5):  # Slow enough to test timeout
                if self.abort_requested or self.interrupt_requested or not flash_state["running"]:
                      complete_callback(FlashStatus.FS_Aborted, "Interrupted")
                      return
 
                time.sleep(0.5)  # Simulate real flashing time (total ~100 seconds → triggers timeout)
                if progress_callback:
                    remaining = (100 - progress) // 5
                    progress_callback(progress, remaining)
 
            # Success
            complete_callback(FlashStatus.FS_Success)
        finally:
            self.is_flashing = False
            flash_state["is_flashing"] = False
 
    def abort(self, **kwargs):
        print("[MOCK] Abort requested")
        self.abort_requested = True
        flash_state["running"] = False
 
    def cleanup(self):
        print("[MOCK] Cleanup → abstraction shutdown simulated")
        # abstraction.shutdown() would be here in real engine
        time.sleep(0.2)
        self.reset()   # THIS MAKES START FLASH WORK AGAIN

    def reset(self):
        print("[MOCK] Engine reset to IDLE")
        self.is_flashing = False
        self.abort_requested = False
        self.interrupt_requested = False
        flash_state["running"] = False
        flash_state["is_flashing"] = False
 