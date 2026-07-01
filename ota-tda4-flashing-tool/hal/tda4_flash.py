import subprocess
import time
import platform
import os
import json
import signal
import datetime
from com.com_lib import subnet_to_prefix
from utils.logger import get_logger

import sys


def get_base_path():
    if getattr(sys, 'frozen', False):
        return os.getcwd()  # when running EXE
    else:
        return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


logger = get_logger(__name__)

# BACKUP_DIR = "ecu_backup"
BASE_PATH = get_base_path()
BACKUP_DIR = os.path.join(BASE_PATH, "ecu_backup")

modified_files = []


class TDA4FlasherHAL:
    def __init__(self, user, password=None):
        self.user = user  # Default based on your script
        self.password = password
        self.current_proc = None
        self.timeout = 10

    def _restore_original_ip(self):
        if not hasattr(self, "original_ip") or not self.original_ip:
            logger.warning("No original IP to restore")
            return False, "No original IP"

        logger.info(f"Restoring IP to original: {self.original_ip}")

        status, response = self.hal.configure_interface(
            self.interface,
            self.original_ip,
            self.subnet
        )

        if status:
            logger.info("IP restored successfully")
        else:
            logger.error(f"Failed to restore IP: {response}")

        return status, response

    def create_backup_dir(self):
        if not os.path.exists(BACKUP_DIR):
            os.makedirs(BACKUP_DIR, exist_ok=True)

        logger.info(f"Backup directory ready: {BACKUP_DIR}")
        print("Backup dir full path:", BACKUP_DIR)


    def backup_file(self, ip, remote_path):
        self.create_backup_dir()
        try:
            # 1. Use the new ssh_cmd with options
            _, check_cmd = self.ssh_cmd(ip, f"ls {remote_path}")
            success, stdout, stderr = self.run_cmd(check_cmd, use_sshpass=True)

            if not success:
                logger.warning(f"Backup skipped (file not present): {remote_path}")
                return False, f"{stdout} {stderr}"
            else:
                logger.debug(f"File exists: {remote_path}")

            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"{timestamp}_{os.path.basename(remote_path)}"
            local_path = os.path.join(BACKUP_DIR, filename)

            # 2. Use the new scp_cmd with options
            _, scp_cmd_str = self.scp_cmd(f"{self.user}@{ip}:{remote_path}", None, None)
            # Note: Overriding the scp_cmd logic for specific remote->local backup:
            opts = "-o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null"
            scp_final = f"scp {opts} {self.user}@{ip}:{remote_path} {local_path}"

            success, stdout, stderr = self.run_cmd(scp_final, use_sshpass=True)

            if success:
                modified_files.append((local_path, remote_path))

            return success, f"{stdout} {stderr}"
        except Exception as e:
            logger.exception(f"Exception during backup of {remote_path}")
            return False, str(e)

    def restore_backup(self, ip, abort_event=None):
        logger.warning("Starting recovery: restoring files from host backup")
        results = []
        success_overall = True
        error_messages = []
        opts = "-o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null"

        for local_file, remote_path in reversed(modified_files):
            if abort_event and abort_event.is_set():
                return False, "Abort Event Set"

            logger.info(f"Restoring {local_file} -> {remote_path}")
            try:
                scp_cmd = f"scp {opts} {local_file} {self.user}@{ip}:{remote_path}"
                success, stdout, stderr = self.run_cmd(scp_cmd, use_sshpass=True)

                if success:
                    results.append(f"Success: {remote_path}")
                    # ADDED LS CHECK (no variable change)
                    _, check_cmd = self.ssh_cmd(ip, f"ls {remote_path}")
                    ls_success, ls_stdout, ls_stderr = self.run_cmd(check_cmd, use_sshpass=True)

                    if ls_success:
                        results.append(f"Success: {remote_path}")
                        logger.info(f"Restore verified: {remote_path}")
                    else:
                        success_overall = False
                        error_messages.append(f"{remote_path}: verification failed {ls_stderr.strip()}")
                else:
                    success_overall = False
                    error_messages.append(f"{remote_path}: {stderr.strip()}")
            except Exception as e:
                success_overall = False
                error_messages.append(f"{remote_path} exception: {str(e)}")

        return success_overall, "All files restored" if success_overall else "; ".join(error_messages)

    def run_cmd(self, cmd, abort_event=None, timeout=30, **kwargs):
        """
        Executes a command. If 'use_sshpass' is True and self.password exists,
        it prefixes the command with sshpass.
        """
        # Prefix with sshpass if it's an ssh/scp command and password is provided
        log_cmd = cmd
        if self.password:
            if cmd.startswith("ssh") or cmd.startswith("scp"):
                cmd = f"sshpass -p '{self.password}' {cmd}"
                log_cmd = f"sshpass -p '' {cmd}"

        logger.debug(f"Running CMD: {log_cmd}")
        self.current_proc = None
        start_time = time.time()

        try:
            self.current_proc = subprocess.Popen(
                cmd,
                shell=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                # Note: Windows doesn't support sshpass natively,
                # this logic assumes Linux/WSL environment.
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if platform.system() == "Windows" else 0
            )

            while self.current_proc.poll() is None:
                if abort_event and abort_event.is_set():
                    logger.warning("Abort detected!")
                    self.terminate_current_process()
                    return False, "User Aborted", "Process terminated by user"

                if (time.time() - start_time) > timeout:
                    logger.error(f"Command timed out after {timeout} seconds!")
                    self.terminate_current_process()
                    return False, "Timed Out", f"Command exceeded {timeout}s"

                time.sleep(0.1)

            stdout, stderr = self.current_proc.communicate()
            return_code = self.current_proc.returncode

            # Handle specific sshpass error codes
            if return_code == 6:
                stderr = "sshpass: Host public key is unknown. Use ssh-keyscan or connect manually once."

            if kwargs.get("ping") and return_code == 0:
                if "ttl=" in stdout.lower():
                    return True, stdout.strip(), stderr.strip()
                return False, stdout.strip(), "No TTL found"

            return return_code == 0, stdout.strip(), stderr.strip()

        except Exception as e:
            return False, "", str(e)
        finally:
            self.current_proc = None

    def terminate_current_process(self):
        if self.current_proc and self.current_proc.poll() is None:
            logger.warning("Terminating active hardware process...")
            try:
                if platform.system() == "Windows":
                    subprocess.run(
                        f"taskkill /F /T /PID {self.current_proc.pid}",
                        shell=True, capture_output=True
                    )
                else:
                    pgid = os.getpgid(self.current_proc.pid)
                    os.killpg(pgid, signal.SIGTERM)
                    time.sleep(0.5)
                    os.killpg(pgid, signal.SIGKILL)  # force kill if needed
            except Exception as e:
                logger.error(f"Failed to terminate process: {e}")
            finally:
                self.current_proc = None

    def ping_cmd(self, ip):
        try:
            param = "-n" if platform.system().lower() == "windows" else "-c"
            cmd = f"ping {param} 1 {ip}"
            logger.debug(f"Ping command: {cmd}")
            return True, cmd
        except Exception as e:
            return False, str(e)


    def ssh_cmd(self, ip, command=None, connect_timeout=5):
        """Executes a command via SSH with host key checking disabled."""
        opts = f"-o ConnectTimeout={connect_timeout} -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null"
        try:
            if command:
                full_cmd = f'ssh {opts} {self.user}@{ip} "{command}"'
            else:
                full_cmd = f'ssh {opts} {self.user}@{ip}'
            return True, full_cmd
        except Exception as e:
            return False, str(e)


    def scp_cmd(self, src, ip, dst):
        """Copies files via SCP with host key checking disabled."""
        opts = "-o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null"
        try:
            if isinstance(src, list):
                src_str = " ".join([f'"{s}"' for s in src])
            else:
                src_str = f'"{src}"'
            full_cmd = f'scp {opts} {src_str} {self.user}@{ip}:"{dst}"'
            return True, full_cmd
        except Exception as e:
            return False, str(e)

    def configure_interface(self, interface, ip, subnet, gateway=None):
        system = platform.system()

        try:
            if system == "Linux":
                prefix = subnet_to_prefix(subnet)

                commands = [
                    ["sudo", "ip", "addr", "flush", "dev", interface],
                    ["sudo", "ip", "addr", "add", f"{ip}/{prefix}", "dev", interface],
                    ["sudo", "ip", "link", "set", interface, "up"]
                ]

                if gateway:
                    commands.append(["sudo", "ip", "route", "add", "default", "via", gateway])

                stdout_all = ""
                stderr_all = ""

                for cmd in commands:
                    logger.debug(f"Running command: {' '.join(cmd)}")
                    result = subprocess.run(cmd, capture_output=True, text=True)
                    stdout_all += result.stdout
                    stderr_all += result.stderr

                    if result.returncode != 0:
                        return False, f"Error: {stderr_all.strip()}"

                return True, stdout_all.strip()

            else:
                raise NotImplementedError(f"{system} not supported")

        except Exception as e:
            return False, str(e)

    def static_ip_cmd(self, interface, ip, subnet='255.255.255.0'):
        """Configures Windows Network Interface."""
        logger.debug(f"Command to set static ip: interface:{interface}, ip:{ip}, subnet:{subnet}")
        try:
            # cmd = f'netsh interface ip set address name="{interface}" static {ip} 255.255.255.0'
            status, cmd = self.configure_interface(interface, ip, subnet)
            logger.debug(cmd)
            if status:
                return self.run_cmd(cmd)
            else:
                return False, "", cmd
        except Exception as e:
            return False, str(e)

    def is_interface_up(self, interface):
        print(f"interface entered")
        system = platform.system()

        if system == "Linux":
            cmd = ["ip", "link", "show", interface]
            result = subprocess.run(cmd, capture_output=True, text=True)

            if result.returncode != 0:
                return {
                    "status": False,
                    "stderr": result.stderr.strip(),
                    "stdout": result.stdout.strip()
                }

            return {
                "status": "state UP" in result.stdout,
                "stderr": result.stderr.strip(),
                "stdout": result.stdout.strip()
            }

        else:
            raise NotImplementedError(f"{system} not supported")


def ensure_sshpass_installed():
    if platform.system() != "Linux":
        print("sshpass auto-install supported only on Linux")
        return False

        # Check if installed
    result = subprocess.run(
        "which sshpass",
        shell=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE
    )

    if result.returncode == 0:
        print("✅ sshpass already installed")
        return True

    print("⚠️ sshpass not found. Installing...")

    try:
        # Install sshpass
        install_cmd = "sudo apt-get update && sudo apt-get install -y sshpass"
        proc = subprocess.run(install_cmd, shell=True)

        if proc.returncode == 0:
            print("sshpass installed successfully")
            return True
        else:
            print("Failed to install sshpass")
            return False

    except Exception as e:
        print(f"Exception during installation: {e}")
        return False