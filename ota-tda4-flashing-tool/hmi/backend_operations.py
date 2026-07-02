"""
Backend operations for manufacturing steps
Handles Linux/Windows with simulation support
"""
import os
import platform
import subprocess
import threading
import time
import re
import random
from datetime import datetime


class ManufacturingBackend:
    """Backend class for manufacturing operations"""
    
    def __init__(self, log_callback=None):
        self.log_callback = log_callback
        self.is_windows = platform.system().lower() == 'windows'
        self.base_path = os.path.dirname(os.path.abspath(__file__))
        self.scanned_ips = []
        
    def _log(self, message, level="INFO"):
        if self.log_callback:
            self.log_callback(message, level)
    
    def _execute(self, cmd, name, simulate=False, cwd=None):
        """Execute command with simulation support"""
        self._log(f"Starting {name}...", "INFO")
        self._log(f"Command: {cmd}", "DEBUG")
        
        if self.is_windows or simulate:
            self._log(f"Simulating {name} on {platform.system()}", "WARNING")
            self._simulate(name)
            return True
        
        def run():
            try:
                proc = subprocess.Popen(cmd, shell=True, stdout=subprocess.PIPE, 
                                       stderr=subprocess.PIPE, text=True, bufsize=1, cwd=cwd)
                while True:
                    out = proc.stdout.readline()
                    if out == '' and proc.poll() is not None:
                        break
                    if out:
                        self._log(f"  {out.strip()}", "INFO")
                stdout, stderr = proc.communicate()
                if stdout:
                    self._log(f"  {stdout.strip()}", "INFO")
                if proc.returncode == 0:
                    self._log(f"✓ {name} completed", "SUCCESS")
                    return True
                self._log(f"✗ {name} failed: {stderr}", "ERROR")
                return False
            except Exception as e:
                self._log(f"✗ Error: {str(e)}", "ERROR")
                return False
        
        threading.Thread(target=run, daemon=True).start()
        return True
    
    def _simulate(self, name):
        """Simulate operation with progress"""
        steps = ["Initializing", "Processing", "Validating", "Finalizing"]
        for i, step in enumerate(steps):
            time.sleep(0.3)
            self._log(f"  {step}... {int(((i+1)/len(steps))*100)}%", "INFO")
        
        # Specific operation details
        details = {
            "Delete Complete EMMC": ("EMMC erase complete", 0.5),
            "Unlock Boot0 and Boot1": ("Boot0 and Boot1 unlocked", 0.5),
            "Boot Conditions": ("Boot conditions configured", 0.5),
            "DD EMMC0": ("DD operation complete", 0.5),
            "DD Operation": ("DD operation complete", 0.5),
            "Flash": ("Flash operation complete", 0.5),
        }
        for key, (msg, delay) in details.items():
            if key in name:
                time.sleep(delay)
                self._log(f"  {msg}", "INFO")
                break
        
        if "File Transfer" in name:
            for i in range(0, 101, 10):
                time.sleep(0.15)
                self._log(f"  Progress: {i}%", "INFO")
            self._log("  File transferred to /tmp/", "INFO")
        
        if random.random() < 0.95:
            self._log(f"✓ {name} completed (simulated)", "SUCCESS")
        else:
            self._log(f"✗ {name} failed (simulated)", "ERROR")
    
    # ================= NETWORK FUNCTIONS =================
    
    def scan_network(self, ip_range="192.168.1."):
        """Scan network for boards"""
        self._log("="*50, "INFO")
        self._log("SCANNING NETWORK", "INFO")
        self._log("="*50, "INFO")
        
        detected = []
        common = [f"{ip_range}{i}" for i in [50, 100, 150, 200, 250]]
        
        for ip in common:
            if self.ping(ip)[0]:
                detected.append(ip)
                self._log(f"✓ Found {ip}", "SUCCESS")
        
        if not detected:
            self._log("Scanning broader range...", "INFO")
            for i in range(1, 255, 5):
                ip = f"{ip_range}{i}"
                if ip not in common and self.ping(ip)[0]:
                    detected.append(ip)
                    self._log(f"✓ Found {ip}", "SUCCESS")
                    if len(detected) >= 3:
                        break
        
        self.scanned_ips = detected
        self._log(f"Found {len(detected)} board(s)", "INFO")
        return detected
    
    def ping(self, ip, timeout=1):
        """Ping host"""
        try:
            cmd = f"ping -n 1 -w {timeout*1000} {ip}" if self.is_windows else f"ping -c 1 -W {timeout} {ip}"
            result = subprocess.run(cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=timeout+1)
            return result.returncode == 0, "Ping successful" if result.returncode == 0 else "Ping failed"
        except:
            return False, "Ping error"

    def test_ssh(self, ip, username="root", timeout=3):
        """Test SSH connection"""
        self._log(f"Testing SSH to {username}@{ip}...", "INFO")
        if self.is_windows:
            time.sleep(0.5)
            self._log("✓ SSH simulated", "SUCCESS")
            return True, "SSH simulated"
        
        try:
            cmd = f"ssh -o ConnectTimeout={timeout} -o StrictHostKeyChecking=no -o BatchMode=yes {username}@{ip} exit"
            result = subprocess.run(cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=timeout+2)
            if result.returncode == 0:
                self._log(f"✓ SSH to {ip} successful", "SUCCESS")
                return True, "SSH successful"
            self._log(f"✗ SSH to {ip} failed", "ERROR")
            return False, f"SSH failed: {result.stderr.strip()}"
        except:
            return False, "SSH timeout"
    
    def connect_board(self, ip, username="root", timeout=5):
        """Complete board connection test"""
        self._log("="*50, "INFO")
        self._log(f"CONNECTING TO {ip}", "INFO")
        self._log("="*50, "INFO")
        
        ping_ok, ping_msg = self.ping(ip, timeout)
        if not ping_ok:
            return False, f"Ping failed: {ping_msg}", None
        
        self._log("✓ Network OK", "SUCCESS")
        ssh_ok, ssh_msg = self.test_ssh(ip, username, timeout)
        if not ssh_ok:
            return False, f"SSH failed: {ssh_msg}", None
        
        self._log("✓ SSH OK", "SUCCESS")
        self._log(f"✓ Connected to {ip}", "SUCCESS")
        return True, f"Connected to {ip}", {"ip": ip, "username": username, "connected": True}
    
    def _find_exe(self, name):
        """Find executable"""
        paths = [os.path.join(self.base_path, name), f"./{name}"]
        for p in paths:
            if os.path.exists(p):
                return p
        self._log(f"Warning: {name} not found", "WARNING")
        return f"./{name}"
    
    def _scp(self, file_path, board_ip, dest="/tmp/"):
        """SCP file to board"""
        fname = os.path.basename(file_path)
        size = os.path.getsize(file_path) / (1024*1024) if os.path.exists(file_path) else 0
        
        self._log("="*50, "INFO")
        self._log(f"SCP: {fname} ({size:.2f} MB) → root@{board_ip}:{dest}", "INFO")
        
        cmd = f"scp -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null {file_path} root@{board_ip}:{dest}"
        
        if self.is_linux:
            try:
                proc = subprocess.Popen(cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1)
                while True:
                    out = proc.stderr.readline()
                    if out == '' and proc.poll() is not None:
                        break
                    if out:
                        m = re.search(r'(\d+)%', out)
                        if m:
                            self._log(f"  Progress: {m.group(1)}%", "INFO")
                stdout, stderr = proc.communicate()
                if proc.returncode == 0:
                    self._log(f"✓ {fname} transferred", "SUCCESS")
                    return True
                self._log(f"✗ SCP failed: {stderr}", "ERROR")
                return False
            except Exception as e:
                self._log(f"✗ SCP error: {str(e)}", "ERROR")
                return False
        else:
            # Simulate on Windows
            for i in range(0, 101, 5):
                time.sleep(0.1)
                self._log(f"  Progress: {i}%", "INFO")
            self._log(f"✓ {fname} transferred (simulated)", "SUCCESS")
            return True
    
    # ================= STEP 1 OPERATIONS =================
    
    def delete_emmc(self):
        cmd = "dd if=/dev/zero of=/dev/emmc0 bs=1M status=progress"
        return self._execute(cmd if self.is_linux else cmd, "Delete Complete EMMC", simulate=not self.is_linux)
    
    def unlock_boot(self):
        self._log("Unlocking Boot0/Boot1: ./qnx_emmc_ext_csd_aptiv -w 179 0x49", "INFO")
        if self.is_linux:
            exe = self._find_exe("qnx_emmc_ext_csd_aptiv")
            return self._execute(f"{exe} -w 179 0x49", "Set Unlock Boot0 and Boot1", cwd=os.path.dirname(exe) or ".")
        return self._execute("./qnx_emmc_ext_csd_aptiv -w 179 0x49", "Set Unlock Boot0 and Boot1", simulate=True)
    
    def boot_conditions(self):
        self._log("Setting boot conditions: ./qnx_emmc_ext_csd_aptiv -w 177 0x55", "INFO")
        if self.is_linux:
            exe = self._find_exe("qnx_emmc_ext_csd_aptiv")
            return self._execute(f"{exe} -w 177 0x55", "Set Boot Conditions", cwd=os.path.dirname(exe) or ".")
        return self._execute("./qnx_emmc_ext_csd_aptiv -w 177 0x55", "Set Boot Conditions", simulate=True)
    
    # ================= STEP 2 OPERATIONS =================
    
    def transfer2(self, file_path, board_ip):
        return self._scp(file_path, board_ip, "/tmp/")
    
    def dd_emmc0(self, file_path, board_ip):
        fname = os.path.basename(file_path)
        self._log(f"DD EMMC0: {fname} → /dev/emmc0", "INFO")
        if self.is_linux:
            cmd = f"scp -o StrictHostKeyChecking=no {file_path} root@{board_ip}:/tmp/ && ssh root@{board_ip} 'dd if=/tmp/{fname} of=/dev/emmc0 bs=1M status=progress'"
            return self._execute(cmd, "DD EMMC0")
        self._log("Simulating DD EMMC0", "INFO")
        for i in range(0, 101, 10):
            time.sleep(0.1)
            self._log(f"  Progress: {i}%", "INFO")
        self._log("✓ DD EMMC0 completed (simulated)", "SUCCESS")
        return True
    
    # ================= STEP 3 OPERATIONS =================
    
    def qnx_read(self, board_ip):
        self._log("QNX Read: ./qnx_emmc_ext_csd_aptiv -r 179", "INFO")
        if self.is_linux:
            exe = self._find_exe("qnx_emmc_ext_csd_aptiv")
            return self._execute(f"{exe} -r 179", "QNX Read", cwd=os.path.dirname(exe) or ".")
        self._log("  Register 179 value: 0x49 (simulated)", "INFO")
        self._log("✓ QNX read completed (simulated)", "SUCCESS")
        return True
    
    def unlock_boot3(self, board_ip):
        self._log("Unlock Boot3: ./qnx_emmc_ext_csd_aptiv -w 179 0x49", "INFO")
        if self.is_linux:
            exe = self._find_exe("qnx_emmc_ext_csd_aptiv")
            return self._execute(f"{exe} -w 179 0x49", "Unlock Boot3", cwd=os.path.dirname(exe) or ".")
        time.sleep(0.5)
        self._log("✓ Boot0/Boot1 unlocked (simulated)", "SUCCESS")
        return True
    
    def transfer3(self, file_path, board_ip):
        return self._scp(file_path, board_ip)
    
    def dd3(self, file_path, board_ip):
        fname = os.path.basename(file_path)
        self._log(f"DD3: {fname} → /dev/emmc3", "INFO")
        if self.is_linux:
            cmd = f"scp -o StrictHostKeyChecking=no {file_path} root@{board_ip}:/tmp/ && ssh root@{board_ip} 'dd if=/tmp/{fname} of=/dev/emmc3 bs=1M status=progress'"
            return self._execute(cmd, "DD3")
        self._log("Simulating DD3", "INFO")
        for i in range(0, 101, 10):
            time.sleep(0.1)
            self._log(f"  Progress: {i}%", "INFO")
        self._log("✓ DD3 completed (simulated)", "SUCCESS")
        return True
    
    # ================= STEP 4 OPERATIONS =================
    
    def flash_emmc0(self, file_path, board_ip):
        fname = os.path.basename(file_path)
        self._log(f"FLASH: {fname} → /dev/emmc0", "INFO")
        return self._scp(file_path, board_ip)
    
    def extract_file(self, fname, board_ip):
        self._log(f"Extracting: {fname}", "INFO")
        ext = os.path.splitext(fname)[1].lower()
        cmds = {
            '.gz': f"gunzip -f /tmp/{fname}",
            '.tar.gz': f"tar -xzf /tmp/{fname} -C /tmp/",
            '.zip': f"unzip -o /tmp/{fname} -d /tmp/",
        }
        if fname.endswith('.img'):
            self._log("Already .img", "INFO")
            return True
        
        cmd = cmds.get(ext if ext in cmds else None, None)
        if not cmd:
            self._log(f"Unknown type, skipping", "WARNING")
            return True
        
        self._log(f"Extract: {cmd}", "INFO")
        if self.is_linux:
            ssh_cmd = f"ssh root@{board_ip} '{cmd}'"
            try:
                proc = subprocess.Popen(ssh_cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1)
                while True:
                    out = proc.stdout.readline()
                    if out == '' and proc.poll() is not None:
                        break
                    if out:
                        self._log(f"  {out.strip()}", "INFO")
                stdout, stderr = proc.communicate()
                if proc.returncode == 0:
                    self._log("✓ Extraction complete", "SUCCESS")
                    return True
                self._log(f"✗ Extract failed: {stderr}", "ERROR")
                return False
            except Exception as e:
                self._log(f"✗ Extract error: {str(e)}", "ERROR")
                return False
        self._log("Simulating extraction", "INFO")
        for i in range(0, 101, 5):
            time.sleep(0.15)
            self._log(f"  Progress: {i}%", "INFO")
        self._log("✓ Extraction complete (simulated)", "SUCCESS")
        return True
    
    def step4_complete(self, file_path, board_ip):
        fname = os.path.basename(file_path)
        self._log("STEP 4: Complete Flash", "INFO")
        if not self._scp(file_path, board_ip):
            return False
        if not self.extract_file(fname, board_ip):
            return False
        return self.dd_emmc0(file_path, board_ip)
    
    # ================= STEP 5 OPERATIONS =================
    
    def step5_complete(self, file_path, board_ip):
        fname = os.path.basename(file_path)
        self._log("STEP 5: TDA4 NOR Flash", "INFO")
        self._log(f"File: {fname}", "INFO")
        
        if not self._scp(file_path, board_ip):
            return False
        
        self._log("Waiting 2 minutes...", "INFO")
        for i in range(10, 121, 10):
            time.sleep(10)
            self._log(f"  Wait: {i//60}m {i%60}s ({int(i/120*100)}%)", "INFO")
        self._log("✓ Wait complete", "SUCCESS")
        
        if self.is_linux:
            cmd = f"ssh -o StrictHostKeyChecking=no root@{board_ip} 'flashctl -p /dev/fs1 -e && dd if=/tmp/{fname} of=/dev/fs1 bs=64k'"
            return self._execute(cmd, "Flash to /dev/fs1")
        
        self._log("Simulating flash to /dev/fs1", "INFO")
        for i in range(0, 101, 10):
            time.sleep(0.2)
            self._log(f"  Progress: {i}%", "INFO")
        self._log("✓ Flash complete (simulated)", "SUCCESS")
        return True


if __name__ == "__main__":
    def test_log(m, l="INFO"):
        print(f"[{l}] {m}")
    b = ManufacturingBackend(test_log)
    b.delete_emmc()
    b.unlock_boot()
    b.boot_conditions()