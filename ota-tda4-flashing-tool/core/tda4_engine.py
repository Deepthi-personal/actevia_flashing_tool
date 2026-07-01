import time
import os
from hal.tda4_flash import TDA4FlasherHAL
from utils.logger import get_logger, log_dir
import threading
import subprocess
import re
import posixpath
# from config.conf import (MAX_RETRIES, RETRY_DELAY, step3_boot_scr_dst, step3_remove_qnx_rm, step4_remove_qnx, step4_remove_qnx_ls,
#                          step5_copy_tinyqnx_dst, step5_copy_dtb_ethfw_dst, step5_copy_ls, step10_copy_nor_dst, step10_ls_nor,
#                          step11_flash_nor, step12_pidin_ar_dsk, step12_boot_copy, step12_flash_boot_emmc1,
#                          step12_flash_boot_emmc2, step13_flash_emmc)
# from com.comm_bus import bus
from config.conf import CMDS

from config.conf import (MAX_RETRIES, RETRY_DELAY)

logger = get_logger(__name__)


class TDA4Engine:
    def __init__(self, is_cli=False):
        self.is_cli = is_cli
        self.is_flashing = False
        self._thread_active = False
        self.sm_config = {"start_time": 0, "timeout": 50000000}  # bb
        self.abort_requested = False
        self.current_target_ip = None

    def validate_and_load(self, engine_data):
        # Map variant IPs from engine_data
        # print(f"engine_data: {engine_data}")
        self.engine_data = engine_data
        self.variant = self.engine_data.get("variant", "ospas1")
        self.interface = self.engine_data.get("linux", {}).get("interface")
        self.subnet = self.engine_data.get("linux", {}).get("subnet")
        self.static_ip = self.engine_data.get("linux", {}).get("static_ip")
        self.initial_ip = self.engine_data.get("linux", {}).get("initial_ip")
        self.target_ip = self.engine_data.get("network", {}).get(f"{self.variant}_ip", "")
        self.tiny_ip = self.engine_data.get("network", {}).get("tiny_ip", "192.168.1.50")
        self.target_pwd = self.engine_data.get("passwords", {}).get("qnx", "*")
        self.emmc_pwd = self.engine_data.get("passwords", {}).get("emmc", "*")
        self.src = self.engine_data.get("src", {})
        self.dst = self.engine_data.get("dst", {})
        self.cmds = self.engine_data.get("cmds", {})
        self.tda4_mock = self.engine_data.get("tda4_mock")
        self.retries = self.engine_data.get("retries", {}).get("step8", 10)
        self.mock_cmds = CMDS
        self.hal = TDA4FlasherHAL(self.engine_data.get("network", {}).get("user", "user"), self.engine_data.get("qnx"))

    def run_flash_sequence(self, progress_cb, complete_cb):
        """The main sequence orchestrator."""
        self.is_flashing = True
        self._thread_active = True
        self.sm_config["start_time"] = time.time()
        self._abort_event = threading.Event()
        # bus.publish("STATUS_LOG", "TDA4_FLASHING_STARTED")
        self.hal.create_backup_dir()

        self.current_proc = None
        error_msg = None
        self.max_retries = MAX_RETRIES
        self.retry_delay = RETRY_DELAY
        self.ping_retries = 10
        status = -1

        try:
            # List of steps matching your standalone logic
            steps = [
                ("Step1:Subnet Check", self._step_subnet_check, None),
                ("Step2:Network Precheck", self._step_networkprecheck, 5),
                ("Step3:Replace BootScr", self._step_bootscr, 15),
                ("Step4:Remove QNX", self._step_remove_qnx, 20),
                ("Step5:Copy Tiny", self._step_copy_tiny, 35),
                ("Step6:Shutdown", self._step_shutdown, 45),
                ("Step7:Set Static IP", self._step_static_ip, 50),
                ("Step8:Wait for TinyQnx", self._step_wait_tiny, 55),
                ("Step9:Connect To TinyQnx", self._step_connect_tiny, 65),
                ("Step10:Copy NOR", self._step_copy_nor, 75),
                ("Step11:Flash NOR", self._step_flash_nor, 80),
                ("Step12:Flash Boot", self._step_flash_boot, 85),
                ("Step13:Flash eMMC", self._step_flash_emmc, 95),
                ("Step14:Reset", self._step_reset, 100)
            ]
            self._abort_event.clear()
            for i, (name, func, weight) in enumerate(steps):
                if self._abort_event.is_set():
                    status = 1
                    error_msg = "User Aborted"
                    # bus.publish("STATUS_LOG", "User Aborted")
                    break

                logger.info(f"Step {i + 1}/{len(steps)}: {name}")
                # bus.publish("STATUS_LOG", f"Executing {name}...")
                success, msg = func()

                if not success:
                    # If we aborted during the function, override the error
                    status = 1
                    error_msg = "User Aborted" if self._abort_event.is_set() else f"{name} Failed: {msg}"
                    # bus.publish("STEP_FAIL", {"step": name, "error": error_msg})
                    break
                if weight is not None:
                    progress_cb(weight, None)  # r=0 as we don't have accurate time remaining
                # bus.publish("STEP_OK", {"step": name, "progress": weight})
            if status == -1:
                status = 0
                error_msg = ""

        except Exception as e:
            status = 1
            error_msg = str(e)
            # bus.publish("STEP_FAIL", {"step": "System", "error": str(e)})
        finally:
            self.is_flashing = False
            self._thread_active = False
            restore_status = False
            try:
                # self.hal._restore_original_ip()
                if status != 0:
                    print(f"starting recovery")
                    print(f"current_target_ip: {self.current_target_ip}")
                    if self.current_target_ip:
                        restore_status, message = self.hal.restore_backup(self.current_target_ip,
                                                                          abort_event=self._abort_event)
                        if restore_status:
                            logger.info("ECU Recovery Successful!")
                        else:
                            logger.error(f"Recovery Error: {message}")
                        print(f"recovery complete")

                logger.info("Reverting IP to original network...")
                self.hal._restore_original_ip()
                if complete_cb:
                    complete_cb(status, error_msg)
            except Exception as e:
                logger.debug(f"Could not execute completion callback (UI likely closed): {e}")

    def abort(self, delinkdll=False):
        self._abort_event.set()
        self.is_flashing = False
        logger.warning("Abort requested: TDA4 sequence will stop after current step.")
        # Force kill any active subprocess if the HAL supports it
        if hasattr(self, 'hal') and hasattr(self.hal, 'terminate_current_process'):
            self.hal.terminate_current_process()

    def cleanup(self, delinkdll=False):
        # No DLLs to delink for TDA4, but placeholder for interface consistency
        pass

    # --- Step Implementations ---

    def _execute_step_with_retry(self, step_name, cmd, **kwargs):
        attempts = 0
        max_retries = kwargs.get("retries", self.max_retries)
        step_timeout = kwargs.get("timeout", 60)
        while attempts <= max_retries:
            # Check abort before starting
            if self._abort_event.is_set():
                return False, "Abort Requested"

            try:
                # Pass the abort event into run_cmd
                status, stdout, stderr = self.hal.run_cmd(
                    cmd,
                    abort_event=self._abort_event,
                    timeout=step_timeout,
                    ping=kwargs.get("ping"),
                    use_sshpass=True
                )

                if status:
                    logger.debug(f"STEP_OK: {step_name} | Result: {stdout}")
                    return True, stdout

                if not status:
                    logger.error(f"[STEP FAILED] {step_name}")
                    logger.error(f"[STDOUT] {stdout}")
                    logger.error(f"[STDERR] {stderr}")

                # If the status was False because of an abort, don't retry
                if stdout == "User Aborted":
                    return False, "User Aborted"

                error_info = stderr if stderr else stdout
                raise Exception(error_info)

            except Exception as e:
                if self._abort_event.is_set():
                    raise KeyboardInterrupt("User aborted")
                    # return False, "User Aborted"

                attempts += 1
                if attempts <= max_retries:
                    logger.debug(f"Retry {attempts}/{max_retries} for {step_name}")
                    # Wait for retry delay, but keep checking for abort during the sleep
                    for _ in range(int(self.retry_delay * 10)):
                        if self._abort_event.is_set():
                            return False, "User Aborted"
                        time.sleep(0.1)
                    continue

                return False, str(e)

    def _step_subnet_check(self):
        logger.info("=====Step1: Subnet Check Begin")

        try:
            interface = self.interface
            target_ip = self.target_ip
            fallback_ip = self.static_ip  # reuse your configured static IP

            # Get current host IP
            result = subprocess.run(
                f"ip -4 addr show {interface}",
                shell=True,
                capture_output=True,
                text=True
            )

            output = result.stdout
            logger.debug(f"IP command output:\n{output}")

            match = re.search(r"inet (\d+\.\d+\.\d+\.\d+)/", output)

            if match:
                self.original_ip = match.group(1)
                logger.debug(f"Saved original IP: {self.original_ip}")
            else:
                logger.error("Failed to detect IP address!")
                self.original_ip = None

            # if not match:
            #     print("Could not detect host IP")
            target_subnet = ".".join(target_ip.split(".")[:3])
            if match:
                host_ip = match.group(1)

                logger.debug(f"Host IP: {host_ip}, Target IP: {target_ip}")

                # Extract subnet
                host_subnet = ".".join(host_ip.split(".")[:3])

                logger.debug(f"Host subnet: {host_subnet}, Target subnet: {target_subnet}")

                if host_subnet == target_subnet:
                    self.current_target_ip = self.target_ip  # ADD THIS
                    logger.debug("Host and target are in same subnet")
                    return True, "Same subnet"

                logger.warning("Subnet mismatch! Changing host IP...")

            # Generate new IP
            new_ip = f"{target_subnet}.{fallback_ip.split('.')[-1]}"
            logger.debug(f"Switching host IP to: {new_ip}")

            # Reuse your existing HAL method
            status, response = self.hal.configure_interface(interface, new_ip, self.subnet)

            if not status:
                return False, response
            self.current_target_ip = self.target_ip
            logger.info("=====Step1: Subnet Check Complete")
            return True, response

        except Exception as e:
            return False, str(e)

    def _step_networkprecheck(self):
        logger.info("=====Step2:Network Precheck Begin")
        # 1. Generate Ping Command
        status, cmd_str = self.hal.ping_cmd(self.target_ip)
        if not status: return False, cmd_str

        # 2. Execute Ping with Retry
        status, response = self._execute_step_with_retry('Step2:_step_networkprecheck_ping', cmd_str,
                                                         ping=True)
        if not status: return False, response

        route_ip = self.target_ip
        route_cmd = f"ip route get {route_ip}"
        status, response = self._execute_step_with_retry('Step2:_step_networkprecheck_ping', route_cmd)
        print(f"router get result is :{response}")
        if not status: return False, response

        # 3. Generate SSH Command
        status, cmd_str = self.hal.ssh_cmd(self.target_ip, command="echo SSH_OK")
        if not status: return False, cmd_str

        # 4. Execute SSH with Retry
        status, response = self._execute_step_with_retry('Step2:_step_networkprecheckk_ssh', cmd_str)
        logger.info("=====Step2:Network Precheck Completed")
        return status, response

    def _step_bootscr(self):
        logger.info("=====Step3:Replace BootScr Begin")
        # logger.debug(f"dst: {self.dst}")
        # logger.debug(f"boot_scr file: {self.src.get('boot_scr')}")
        status, response = self.hal.backup_file(self.target_ip, posixpath.join(self.dst.get("step3_boot_scr_dst"),
                                                                               os.path.split(self.src.get("boot_scr"))[
                                                                                   -1]))
        if not status:
            logger.warning(f"Backup failed: {response}")
            return False, response
        status, response = self.hal.scp_cmd(self.src.get("boot_scr"), self.target_ip,
                                            self.dst.get("step3_boot_scr_dst"))
        # status, response = self.hal.scp_cmd("/home/dell/Downloads/sanmathi/v3_tda4_vflash1/v3_tda4_vflash/nonexistent_file", self.target_ip, step3_boot_scr_dst)
        if not status: return False, response
        status, response = self._execute_step_with_retry('Step3:_step_bootscr_scp', response)
        if not status: return False, response

        # cmd= f"ls {self.dst.get('step3_boot_scr_dst_ls')} | grep {os.path.split(self.src.get('boot_scr'))[-1]} && echo 'file present' || echo 'file not present'"
        cmd_template = self.cmds.get("step3_bootscr_verify") if not self.tda4_mock else self.mock_cmds.get(
            "step3_bootscr_verify")

        cmd = cmd_template.format(
            step3_boot_scr_dst_ls=self.dst.get('step3_boot_scr_dst_ls'),
            filename=os.path.split(self.src.get('boot_scr'))[-1]
        )
        status, response = self.hal.ssh_cmd(self.target_ip, command=cmd)
        if not status: return False, response
        # stdout = response.get("stdout", "")

        status, response = self._execute_step_with_retry('Step3:_step_bootscr_verify', response)
        if "file present" in response.lower().strip():
            logger.debug("file present")
        else:
            logger.error("file not present")
            return False, "file not present"

        logger.info("=====Step3:Replace BootScr Complete")
        return status, response

    def _step_remove_qnx(self):
        logger.info("=====Step4:Remove QNX Begin")
        status, response = self.hal.backup_file(self.target_ip, self.dst.get("step4_remove_qnx"))
        if not status:
            logger.warning(f"Backup failed: {response}")
            return False, response

        cmd_template = self.cmds.get("step4_remove_qnx") if not self.tda4_mock else self.mock_cmds.get(
            "step4_remove_qnx")
        cmd = cmd_template.format(step4_remove_qnx=self.dst.get("step4_remove_qnx"))
        # cmd = self.cmds.get("step4_remove_qnx")
        status, response = self.hal.ssh_cmd(self.target_ip, command=cmd)
        if not status: return False, response
        status, response = self._execute_step_with_retry('Step4:_step_remove_qnx_fileremove', response)
        if not status: return False, response

        cmd_template = self.cmds.get("step4_remove_qnx_ls") if not self.tda4_mock else self.mock_cmds.get(
            "step4_remove_qnx_ls")

        cmd = cmd_template.format(
            step4_remove_qnx_ls=self.dst.get("step4_remove_qnx_ls"),
            filename=os.path.split(self.dst.get("step4_remove_qnx"))[-1]
        )
        status, response = self.hal.ssh_cmd(self.target_ip, command=cmd)
        if not status: return False, response
        status, response = self._execute_step_with_retry('Step4:_step_remove_qnx_rm_ls', response)
        if "removed successfully" in response.lower():
            logger.debug("File removed confirmed")
        else:
            logger.error("File still exists!")
            return False, "File not removed"
        logger.info("=====Step4:Remove QNX Complete")
        return status, response

    def _step_copy_tiny(self):
        logger.info("=====Step5:Copy Tiny Begin")
        status, response = self.hal.backup_file(self.target_ip, posixpath.join(self.dst.get("step5_copy_tinyqnx_dst"),
                                                                               os.path.split(self.src.get("tiny_ifs"))[
                                                                                   -1]))
        if not status:
            logger.warning(f"Backup failed: {response}")
            return False, response
        status, response = self.hal.scp_cmd(self.src.get("tiny_ifs"), self.target_ip,
                                            self.dst.get("step5_copy_tinyqnx_dst"))
        if not status: return False, response
        status, response = self._execute_step_with_retry('Step5:'
                                                         '', response)
        if not status: return False, response

        status, response = self.hal.backup_file(self.target_ip, posixpath.join(self.dst.get("step5_copy_dtb_ethfw_dst"),
                                                                               os.path.split(self.src.get("dtb"))[-1]))
        if not status:
            logger.warning(f"Backup failed: {response}")
            return False, response
        status, response = self.hal.backup_file(self.target_ip, posixpath.join(self.dst.get("step5_copy_dtb_ethfw_dst"),
                                                                               os.path.split(self.src.get("ethfw"))[
                                                                                   -1]))
        if not status:
            logger.warning(f"Backup failed: {response}")
            return False, response
        status, response = self.hal.scp_cmd([self.src.get("dtb"), self.src.get("ethfw")], self.target_ip,
                                            self.dst.get("step5_copy_dtb_ethfw_dst"))
        if not status: return False, response
        status, response = self._execute_step_with_retry('Step5:_step_copy_tiny_scp_dtb_ethfw', response)
        if not status: return False, response

        files = [
            os.path.basename(self.src.get('tiny_ifs')),
            os.path.basename(self.src.get('dtb')),
            os.path.basename(self.src.get('ethfw'))
        ]

        check_cmd = " && ".join([
            f"ls {self.dst.get('step5_copy_ls')}/{f} >/dev/null 2>&1 || echo '{f} missing'"
            for f in files
        ])

        status, response = self.hal.ssh_cmd(self.target_ip, command=check_cmd)
        if not status:
            return False, response

        status, response = self._execute_step_with_retry(
            'Step5:_step_copy_tiny_verify', response
        )

        #  Final validation
        if "missing" in response.lower():
            logger.error(f"Some files missing: {response}")
            return False, response
        else:
            logger.debug("All files copied successfully")
        logger.info("=====Step5:Copy Tiny Complete")
        return status, response

    def _step_shutdown(self):
        logger.info("=====Step6:Shutdown Begin")
        cmd = self.cmds.get("step6_sync") if not self.tda4_mock else self.mock_cmds.get("step6_sync")

        # cmd = self.cmds.get("step6_sync")
        status, response = self.hal.ssh_cmd(self.target_ip, command=cmd)
        if not status: return False, response
        status, response = self._execute_step_with_retry('Step6:_step_shutdown_sync', response)
        if not status: return False, response
        logger.info("=====Step6:Shutdown Complete")
        return status, response

    def _step_static_ip(self):
        logger.info("=====Step7: Set Static IP Begin")
        logger.debug(
            f"_step_static_ip called, interface={self.interface}, static_ip={self.static_ip}, subnet={self.subnet}")
        result = self.hal.is_interface_up(self.interface)
        logger.debug(f"Interface status: {result}")
        if not result.get("status"):
            return False, result.get("stderr")

        status, response = self.hal.configure_interface(self.interface, self.static_ip, self.subnet)
        if not status:
            return False, response

        self.current_target_ip = self.tiny_ip

        # Optional retry mechanism
        status, response = self._execute_step_with_retry('Step7:_step_static_ip', response)
        logger.info("=====Step7: Set Static IP Complete")
        route_ip = self.tiny_ip
        route_cmd = f"ip route get {route_ip}"
        status, response = self._execute_step_with_retry('Step7:_step_static_ip', route_cmd)
        if not status: return False, response
        logger.debug(f"after static ip router get result is :{response}")
        return status, response

    def _step_wait_tiny(self):
        logger.info("=====Step8:Wait for TinyQnx Begin")
        status, response = self.hal.ping_cmd(self.tiny_ip)
        if not status: return False, response
        status, response = self._execute_step_with_retry('Step8:_step_wait_tiny', response,
                                                         ping=True, retries=self.retries)
        if not status: return False, response
        logger.info("=====Step8:Wait for TinyQnx Complete")
        return status, response

    def _step_connect_tiny(self):
        logger.info("=====Step9:Connect To TinyQnx Begin")
        status, response = self.hal.ssh_cmd(self.tiny_ip, command="echo SSH_OK")
        if not status: return False, response
        status, response = self._execute_step_with_retry('Step9:_step_connect_tiny', response)
        if not status: return False, response
        logger.info("=====Step9:Connect To TinyQnx Complete")
        return status, response

    def _step_copy_nor(self):
        logger.info("=====Step10:Copy NOR Begin")
        status, response = self.hal.backup_file(self.tiny_ip, posixpath.join(self.dst.get("step10_copy_nor_dst"),
                                                                             os.path.split(self.src.get("nor"))[-1]))
        if not status:
            logger.warning(f"Backup failed: {response}")
            return False, response
        status, response = self.hal.scp_cmd(self.src.get("nor"), self.tiny_ip, self.dst.get("step10_copy_nor_dst"))
        if not status: return False, response
        status, response = self._execute_step_with_retry('Step10:_step_copy_nor_scp', response)
        if not status: return False, response

        nor_file = os.path.split(self.src.get('nor'))[-1]
        cmd_template = self.cmds.get("step10_verify_nor") if not self.tda4_mock else self.mock_cmds.get(
            "step10_verify_nor")

        cmd = cmd_template.format(
            step10_ls_nor=self.dst.get("step10_ls_nor"),
            nor_file=nor_file
        )
        status, response = self.hal.ssh_cmd(self.tiny_ip, command=cmd)
        if not status: return False, response
        status, response = self._execute_step_with_retry('Step10:_step_copy_nor_ssh', response)
        if not status: return False, response
        if "copy successful" in response.lower():
            logger.debug("NOR file copied successfully ")
        else:
            logger.error("NOR file copy failed ")
            return False, "NOR file not found after SCP"
        logger.info("=====Step10:Copy NOR Complete")
        return status, response

    def _step_flash_nor(self):
        logger.info("Step11:Flash NOR Begin")
        # cmd = "flashctl -p /dev/fs1 -e && dd if=/tmp/nor_image_sbl.img of=/dev/fs1 bs=64k"
        # cmd = "truncate -s 0 /home/bas/Downloads/fake_nor_flash.bin && dd if=/home/bas/Downloads/nor_image_sbl.img of=/home/bas/Downloads/fake_nor_flash.bin bs=64k"
        cmd = self.cmds.get("step11_flash_nor") if not self.tda4_mock else self.mock_cmds.get("step11_flash_nor")

        # cmd = self.cmds.get("step11_flash_nor")
        status, response = self.hal.ssh_cmd(self.tiny_ip, command=cmd)
        if not status: return False, response
        status, response = self._execute_step_with_retry('Step11:_step_flash_nor', response, timeout=120)
        if not status: return False, response
        logger.info("Step11:Flash NOR Complete")
        return status, response

    def _step_flash_boot(self):
        logger.info("=====Step12:Flash Boot Begin")
        # NOTE: PID handling will need careful integration in the UI step
        # For now, following the command flow

        # date-02-april
        # cmd = self.cmds.get("step12_pidin")

        # status, response = self.hal.ssh_cmd(self.tiny_ip, command=cmd)
        # if not status: return False, response
        # status, response = self._execute_step_with_retry('Step12:_step_flash_boot_pidinar', response)
        # if not status: return False, response

        # # ✅ Extract PID automatically
        # pid = None

        # for line in response.splitlines():
        #     if "devb-sdmmc-am65x" in line:
        #         parts = line.split()
        #         if parts:
        #             pid = parts[0]
        #             break

        # if not pid:
        #     return False, "PID for devb-sdmmc-am65x not found"

        # logger.info(f"Detected PID: {pid}")
        # logger.debug(f"pidin output:\n{response}")
        # cmd = self.cmds.get("step12_slay").format(pid=pid)
        # status, response = self.hal.ssh_cmd(self.tiny_ip, command=cmd)
        # if not status: return False, response
        # status, response = self._execute_step_with_retry('Step12:_step_flash_boot_pidinar_ssh', response)
        # if not status: return False, response

        # =========================================linux============================
        # status, response = self.hal.ssh_cmd(self.tiny_ip, command="ps -ef")
        # if not status: return False, response

        # status, output = self._execute_step_with_retry('Step12:get_process_list', response)
        # if not status: return False, output
        # pids = []

        # for line in output.splitlines():
        #     if "code.py" in line and "grep" not in line:
        #         pids.append(line.split()[1])

        # if not pids:
        #     return False, "Process not found"

        # for pid in pids:
        #     logger.info(f"Killing PID: {pid}")
        #     status, response = self.hal.ssh_cmd(self.tiny_ip, command=f"kill -9 {pid}")
        #     if not status:
        #         return False, response

        #     status, response = self._execute_step_with_retry('Step12:kill_process', response)
        #     if not status:
        #         return False, response

        # =====================linux====================
        # date-02-april
        # ---------------- QNX (JSON) ----------------
        if not self.tda4_mock:

            cmd = self.cmds.get("step12_pidin")
            status, response = self.hal.ssh_cmd(self.tiny_ip, command=cmd)
            if not status: return False, response

            status, response = self._execute_step_with_retry(
                'Step12:_step_flash_boot_pidinar', response
            )
            if not status: return False, response

            # Extract PID (QNX → first column)
            pid = None
            for line in response.splitlines():
                if "devb-sdmmc-am65x" in line:
                    parts = line.split()
                    if parts:
                        pid = parts[0]
                        break

            if not pid:
                return False, "PID not found"

            logger.info(f"Detected PID: {pid}")

            cmd = self.cmds.get("step12_slay").format(pid=pid)
            status, response = self.hal.ssh_cmd(self.tiny_ip, command=cmd)
            if not status: return False, response

            status, response = self._execute_step_with_retry(
                'Step12:_step_flash_boot_slay', response
            )
            if not status: return False, response

        # ---------------- LINUX (config.py) ----------------
        else:

            # Step 1: get process list
            cmd = self.mock_cmds.get("step12_ps")

            status, response = self.hal.ssh_cmd(self.tiny_ip, command=cmd)
            if not status: return False, response

            status, output = self._execute_step_with_retry('Step12:get_process_list', response)
            if not status: return False, output
            pids = []

            for line in output.splitlines():
                if "code.py" in line and "grep" not in line:
                    pids.append(line.split()[1])

            if not pids:
                return False, "Process not found"

            for pid in pids:
                logger.info(f"Killing PID: {pid}")
                cmd = self.mock_cmds.get("step12_kill").format(pid=pid)
                status, response = self.hal.ssh_cmd(self.tiny_ip, command=cmd)
                if not status:
                    return False, response

                status, response = self._execute_step_with_retry('Step12:kill_process', response)
                if not status:
                    return False, response

        # cmd = self.cmds.get("step12_pidin_ar_dsk")
        cmd = self.cmds.get("step12_pidin_ar_dsk") if not self.tda4_mock else self.mock_cmds.get("step12_pidin_ar_dsk")
        status, response = self.hal.ssh_cmd(self.tiny_ip, command=cmd)
        if not status: return False, response
        status, response = self._execute_step_with_retry('Step12:_step_flash_boot_pidinar_disk', response)
        if not status: return False, response

        # ===========scp
        status, response = self.hal.backup_file(self.tiny_ip, posixpath.join(self.dst.get("step12_boot_copy"),
                                                                             os.path.split(self.src.get("boot0"))[-1]))
        if not status:
            logger.warning(f"Backup failed: {response}")
            return False, response
        status, response = self.hal.scp_cmd(self.src.get("boot0"), self.tiny_ip, self.dst.get("step12_boot_copy"))
        if not status: return False, response
        status, response = self._execute_step_with_retry('Step12:_step_flash_boot_copy', response)
        if not status: return False, response

        cmd_template = self.cmds.get("step12_boot_verify") if not self.tda4_mock else self.mock_cmds.get(
            "step12_boot_verify")

        cmd = cmd_template.format(
            step12_boot_copy=self.dst.get("step12_boot_copy"),
            filename=os.path.split(self.src.get("boot0"))[-1]
        )

        status, response = self.hal.ssh_cmd(self.tiny_ip, command=cmd)
        if not status: return False, response

        status, response = self._execute_step_with_retry('Step12:_step_boot_verify', response)

        if "file present" in response.lower().strip():
            logger.debug("Boot file copied successfully")
        else:
            logger.error("Boot file not present")
            return False, "Boot file copy failed"

        # =====================scp

        # cmd = self.cmds.get("step12_flash_boot_emmc1")
        cmd = self.cmds.get("step12_flash_boot_emmc1") if not self.tda4_mock else self.mock_cmds.get(
            "step12_flash_boot_emmc1")
        status, response = self.hal.ssh_cmd(self.tiny_ip, command=cmd)
        if not status: return False, response
        status, response = self._execute_step_with_retry('Step12:_step_flash_boot_ssh_emmc1', response)
        if not status: return False, response

        # cmd = self.cmds.get("step12_flash_boot_emmc2")
        cmd = self.cmds.get("step12_flash_boot_emmc2") if not self.tda4_mock else self.mock_cmds.get(
            "step12_flash_boot_emmc2")
        status, response = self.hal.ssh_cmd(self.tiny_ip, command=cmd)
        if not status: return False, response
        status, response = self._execute_step_with_retry('Step12:_step_flash_boot_ssh_emmc2', response)
        if not status: return False, response

        logger.info("=====Step12:Flash Boot Complete")
        return status, response

    def _step_flash_emmc(self):
        logger.info("=====Step13:Flash eMMC Begin")
        status, response = self.hal.backup_file(self.tiny_ip, posixpath.join(self.dst.get("step13_flash_emmc"),
                                                                             os.path.split(self.src.get("emmc"))[-1]))
        if not status:
            logger.warning(f"Backup failed: {response}")
            return False, response
        status, response = self.hal.scp_cmd(self.src.get("emmc"), self.tiny_ip, self.dst.get("step13_flash_emmc"))
        if not status: return False, response
        status, response = self._execute_step_with_retry('Step13:_step_flash_boot_copy', response)
        if not status: return False, response
        cmd_template = self.cmds.get("step13_emmc_verify") if not self.tda4_mock else self.mock_cmds.get(
            "step13_emmc_verify")

        cmd = cmd_template.format(
            step13_flash_emmc=self.dst.get("step13_flash_emmc"),
            filename=os.path.split(self.src.get("emmc"))[-1]
        )

        status, response = self.hal.ssh_cmd(self.tiny_ip, command=cmd)
        if not status: return False, response

        status, response = self._execute_step_with_retry('Step13:_step_emmc_verify', response)

        if "file present" in response.lower().strip():
            logger.debug("eMMC file copied successfully")
        else:
            logger.error("eMMC file not present")
            return False, "eMMC file copy failed"
        logger.info("=====Step13:Flash eMMC Complete")
        return status, response

    def _step_reset(self):
        logger.info("=====Step14:Reset Begin")
        # In CLI/UI this usually waits for input.
        # For the engine, we just verify if it comes back up if pingable.
        logger.info("Perform 1101 hardware reset now.")
        logger.warning("Waiting for manual hardware reset")
        input("Press Enter after reset...")

        status, response = self.hal.ping_cmd(self.tiny_ip)
        if not status: return False, response
        status, response = self._execute_step_with_retry('Step14:_step_reset', response,
                                                         ping="ping", retries=self.retries)
        if not status: return False, response
        logger.info("=====Step14:Reset Complete")
        return status, response
