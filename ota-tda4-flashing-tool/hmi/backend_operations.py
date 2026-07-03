"""
Backend operations for manufacturing steps - REAL SSH CONNECTIONS
All operations are performed via paramiko SSH
"""
import os
import platform
import subprocess
import threading
import time
import random
import re
from datetime import datetime
import paramiko
import socket


class ManufacturingBackend:
    """Backend class for manufacturing operations with paramiko SSH"""
    
    def __init__(self, log_callback=None):
        """Initialize backend with optional log callback"""
        self.log_callback = log_callback
        self.is_linux = platform.system().lower() == 'linux'
        self.is_windows = platform.system().lower() == 'windows'
        self.running_operations = {}
        self.base_path = os.path.dirname(os.path.abspath(__file__))
        self.board_ips = ["192.168.1.50", "192.168.1.100"]
        self.ssh_connections = {}  # Store SSH connections
        self.connected_boards = set()  # Track connected boards
        self.default_username = "debian"
        self.default_password = "pass123"
        
    def _log(self, message, level="INFO"):
        """Internal logging function"""
        if self.log_callback:
            self.log_callback(message, level)
        else:
            print(f"[{level}] {message}")
    
    # ================= SSH CONNECTION FUNCTIONS =================
    
    def test_ssh_connection(self, board_ip="192.168.1.50", timeout=10):
        """
        Test SSH connection using paramiko with default credentials
        Returns: (success, ssh_client, error_message)
        """
        username = self.default_username
        password = self.default_password
        
        self._log(f"Testing SSH connection to {username}@{board_ip}...", "INFO")
        
        try:
            ssh = paramiko.SSHClient()
            ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            
            # Connect with password authentication
            ssh.connect(
                hostname=board_ip,
                username=username,
                password=password,
                timeout=timeout,
                allow_agent=False,
                look_for_keys=False
            )
            
            # Test connection by executing a simple command
            stdin, stdout, stderr = ssh.exec_command('echo "Connection test successful"')
            output = stdout.read().decode('utf-8').strip()
            
            if "Connection test successful" in output:
                self._log("✓ SSH connection successful!", "SUCCESS")
                self._log(f"  Connected to: {board_ip}", "INFO")
                
                # Get system info
                stdin, stdout, stderr = ssh.exec_command('uname -a')
                system_info = stdout.read().decode('utf-8').strip()
                self._log(f"  System: {system_info}", "INFO")
                
                # Get hostname
                stdin, stdout, stderr = ssh.exec_command('hostname')
                hostname = stdout.read().decode('utf-8').strip()
                self._log(f"  Hostname: {hostname}", "INFO")
                
                # Store connection
                self.ssh_connections[board_ip] = ssh
                self.connected_boards.add(board_ip)
                
                return True, ssh, None
            else:
                ssh.close()
                error_msg = "Connection test failed"
                self._log(f"✗ {error_msg}", "ERROR")
                return False, None, error_msg
                
        except paramiko.AuthenticationException:
            error_msg = f"Authentication failed - check credentials for {username}@{board_ip}"
            self._log(f"✗ {error_msg}", "ERROR")
            return False, None, error_msg
            
        except paramiko.SSHException as e:
            error_msg = f"SSH connection error: {str(e)}"
            self._log(f"✗ {error_msg}", "ERROR")
            return False, None, error_msg
            
        except socket.timeout:
            error_msg = f"Connection timeout to {board_ip}"
            self._log(f"✗ {error_msg}", "ERROR")
            return False, None, error_msg
            
        except socket.error as e:
            error_msg = f"Socket error: {str(e)}"
            self._log(f"✗ {error_msg}", "ERROR")
            return False, None, error_msg
            
        except Exception as e:
            error_msg = f"Unexpected error: {str(e)}"
            self._log(f"✗ {error_msg}", "ERROR")
            return False, None, error_msg
    
    def get_ssh_client(self, board_ip="192.168.1.50"):
        """Get existing SSH client or create new one"""
        if board_ip in self.ssh_connections:
            # Check if connection is still alive
            try:
                transport = self.ssh_connections[board_ip].get_transport()
                if transport and transport.is_active():
                    return self.ssh_connections[board_ip]
                else:
                    self._log(f"SSH connection to {board_ip} is stale, reconnecting...", "WARNING")
                    del self.ssh_connections[board_ip]
            except:
                pass
        
        # Create new connection
        self._log(f"Creating new SSH connection to {board_ip}...", "INFO")
        success, ssh, error = self.test_ssh_connection(board_ip)
        if success:
            return ssh
        else:
            self._log(f"Failed to get SSH client: {error}", "ERROR")
            return None
    
    def close_ssh_connections(self):
        """Close all SSH connections"""
        for ip, ssh in self.ssh_connections.items():
            try:
                ssh.close()
                self._log(f"Closed SSH connection to {ip}", "INFO")
            except:
                pass
        self.ssh_connections.clear()
        self.connected_boards.clear()
    
    def is_board_connected(self, board_ip):
        """Check if board is connected"""
        return board_ip in self.connected_boards
    
    def get_connected_boards(self):
        """Get list of connected boards"""
        return list(self.connected_boards)
    
    # ================= COMMAND EXECUTION FUNCTIONS =================
    
    def _execute_command_with_ssh(self, ssh_client, command, timeout=300):
        """
        Execute command via SSH with real output capture
        Returns: (success, stdout, stderr)
        """
        try:
            self._log(f"Executing: {command}", "DEBUG")
            stdin, stdout, stderr = ssh_client.exec_command(command, timeout=timeout)
            
            # Read output in real-time
            output_lines = []
            error_lines = []
            
            # Read stdout
            for line in stdout:
                output_lines.append(line.strip())
                self._log(f"  {line.strip()}", "INFO")
            
            # Read stderr
            for line in stderr:
                error_lines.append(line.strip())
                if line.strip():
                    self._log(f"  [STDERR] {line.strip()}", "WARNING")
            
            exit_status = stdout.channel.recv_exit_status()
            
            if exit_status == 0:
                return True, '\n'.join(output_lines), '\n'.join(error_lines)
            else:
                self._log(f"Command failed with exit code: {exit_status}", "ERROR")
                return False, '\n'.join(output_lines), '\n'.join(error_lines)
                
        except paramiko.SSHException as e:
            self._log(f"SSH execution error: {str(e)}", "ERROR")
            return False, "", str(e)
        except Exception as e:
            self._log(f"Unexpected execution error: {str(e)}", "ERROR")
            return False, "", str(e)
    
    def _execute_command(self, command, operation_name, working_dir=None):
        """
        Execute a command via SSH
        """
        self._log(f"Starting {operation_name}...", "INFO")
        self._log(f"Command: {command}", "DEBUG")
        
        # Try to use real SSH if we have a board IP
        if self.connected_boards:
            board_ip = list(self.connected_boards)[0]
            ssh_client = self.get_ssh_client(board_ip)
            
            if ssh_client:
                self._log(f"Executing command on {board_ip} via real SSH", "INFO")
                success, stdout, stderr = self._execute_command_with_ssh(ssh_client, command)
                if success:
                    self._log(f"✓ {operation_name} completed successfully", "SUCCESS")
                    return True
                else:
                    self._log(f"✗ {operation_name} failed", "ERROR")
                    return False
        
        # No SSH connection available
        self._log("No active SSH connection available", "ERROR")
        self._log(f"✗ {operation_name} failed - board not connected", "ERROR")
        return False
    
    # ================= FILE TRANSFER FUNCTIONS =================
    
    def transfer_file_scp(self, file_path, board_ip, dest_path="/tmp/"):
        """
        File Transfer via SFTP using paramiko
        """
        self._log("="*60, "INFO")
        self._log("FILE TRANSFER VIA SCP", "INFO")
        self._log("="*60, "INFO")
        
        file_name = os.path.basename(file_path)
        if not os.path.exists(file_path):
            self._log(f"File not found: {file_path}", "ERROR")
            return False
            
        file_size_mb = os.path.getsize(file_path) / (1024 * 1024)
        
        self._log(f"File: {file_name} ({file_size_mb:.2f} MB)", "INFO")
        self._log(f"Destination: {self.default_username}@{board_ip}:{dest_path}", "INFO")
        
        # Get SSH client
        ssh_client = self.get_ssh_client(board_ip)
        if not ssh_client:
            self._log("No SSH connection available", "ERROR")
            return False
        
        try:
            # Use SFTP for file transfer
            sftp = ssh_client.open_sftp()
            
            self._log(f"Starting transfer of {file_name}...", "INFO")
            
            # Transfer file with progress callback
            def progress_callback(transferred, total):
                if total > 0:
                    percent = int((transferred / total) * 100)
                    if percent % 10 == 0 and percent > 0:
                        transferred_mb = transferred / (1024 * 1024)
                        total_mb = total / (1024 * 1024)
                        self._log(f"  Progress: {percent}% ({transferred_mb:.1f}/{total_mb:.1f} MB)", "INFO")
            
            # Upload file
            remote_path = os.path.join(dest_path, file_name)
            sftp.put(file_path, remote_path, callback=progress_callback)
            
            # Verify transfer
            try:
                remote_stat = sftp.stat(remote_path)
                remote_size = remote_stat.st_size
                local_size = os.path.getsize(file_path)
                
                if remote_size == local_size:
                    self._log(f"✓ File size verified: {remote_size} bytes", "SUCCESS")
                else:
                    self._log(f"⚠️ File size mismatch: local={local_size}, remote={remote_size}", "WARNING")
            except:
                pass
            
            sftp.close()
            
            self._log("="*60, "INFO")
            self._log("FILE TRANSFER COMPLETE", "SUCCESS")
            self._log("="*60, "INFO")
            self._log(f"✓ File '{file_name}' transferred successfully!", "SUCCESS")
            self._log(f"  Source: {file_path}", "INFO")
            self._log(f"  Destination: {self.default_username}@{board_ip}:{remote_path}", "INFO")
            self._log(f"  File size: {file_size_mb:.2f} MB", "INFO")
            
            return True
            
        except Exception as e:
            self._log(f"✗ File transfer failed: {str(e)}", "ERROR")
            return False
    
    def _transfer_file_sftp(self, file_path, board_ip, dest_path="/tmp/"):
        """SFTP transfer"""
        return self.transfer_file_scp(file_path, board_ip, dest_path)
    
    # ================= STEP 1 OPERATIONS =================
    
    def delete_complete_emmc(self):
        """Delete complete EMMC"""
        operation_name = "Delete Complete EMMC"
        command = "sudo dd if=/dev/zero of=/dev/emmc0 bs=1M status=progress"
        
        self._log("="*60, "INFO")
        self._log("DELETE COMPLETE EMMC", "INFO")
        self._log("="*60, "INFO")
        self._log("Command: dd if=/dev/zero of=/dev/emmc0 bs=1M status=progress", "INFO")
        self._log("This will erase all data on /dev/emmc0", "WARNING")
        
        return self._execute_command(command, operation_name)
    
    def delete_emmc_with_count(self):
        """Delete EMMC with count"""
        operation_name = "Delete EMMC with Count"
        command = "sudo dd if=/dev/zero of=/dev/emmc bs=1 count=0x3B9ACA00"
        
        self._log("="*60, "INFO")
        self._log("DELETE EMMC WITH COUNT", "INFO")
        self._log("="*60, "INFO")
        self._log("Command: dd if=/dev/zero of=/dev/emmc bs=1 count=0x3B9ACA00", "INFO")
        self._log("This will erase /dev/emmc with specific count", "WARNING")
        
        return self._execute_command(command, operation_name)
    
    def set_unlock_boot0_boot1(self):
        """Set unlock boot0 and boot1"""
        operation_name = "Set Unlock Boot0 and Boot1"
        command = "./qnx_emmc_ext_csd_aptiv -w 179 0x49"
        
        self._log("="*60, "INFO")
        self._log("SET UNLOCK BOOT0 AND BOOT1", "INFO")
        self._log("="*60, "INFO")
        self._log("Command: ./qnx_emmc_ext_csd_aptiv -w 179 0x49", "INFO")
        self._log("Writing to EMMC EXT CSD register 179 with value 0x49", "INFO")
        
        return self._execute_command(command, operation_name)
    
    def set_boot_conditions(self):
        """Set boot conditions"""
        operation_name = "Set Boot Conditions"
        command = "./qnx_emmc_ext_csd_aptiv -w 177 0x55"
        
        self._log("="*60, "INFO")
        self._log("SET BOOT CONDITIONS", "INFO")
        self._log("="*60, "INFO")
        self._log("Command: ./qnx_emmc_ext_csd_aptiv -w 177 0x55", "INFO")
        self._log("Writing to EMMC EXT CSD register 177 with value 0x55", "INFO")
        
        return self._execute_command(command, operation_name)
    
    def dd_operation(self, if_path="/dev/zero", of_path="/dev/emmc", bs="1M", count="0x3B9ACA00"):
        """Custom DD operation"""
        operation_name = "DD Operation"
        command = f"sudo dd if={if_path} of={of_path} bs={bs} count={count}"
        self._log(f"DD Command: {command}", "INFO")
        
        return self._execute_command(command, operation_name)
    
    # ================= STEP 2 OPERATIONS =================
    
    def transfer_file_scp_step2(self, file_path, board_ip, dest_path="/tmp/"):
        """File Transfer2 - Step 2.1"""
        return self.transfer_file_scp(file_path, board_ip, dest_path)
    
    def dd_emmc0_operation(self, file_path, board_ip):
        """DD EMMC0 - Step 2.2"""
        file_name = os.path.basename(file_path)
        self._log("="*60, "INFO")
        self._log("DD EMMC0 - STEP 2.2", "INFO")
        self._log("="*60, "INFO")
        self._log(f"File: {file_name}", "INFO")
        self._log("Destination: /dev/emmc0", "INFO")
        
        command = f"sudo dd if=/tmp/{file_name} of=/dev/emmc0 bs=1M status=progress"
        return self._execute_command(command, "DD EMMC0")
    
    # ================= STEP 3 OPERATIONS =================
    
    def qnx_read_in_tda4(self, board_ip):
        """QNX Read in TDA4 - Step 3.1"""
        self._log("="*60, "INFO")
        self._log("QNX READ IN TDA4 - STEP 3.1", "INFO")
        self._log("="*60, "INFO")
        self._log("Reading EMMC EXT CSD register 179...", "INFO")
        
        command = "./qnx_emmc_ext_csd_aptiv -r 179"
        return self._execute_command(command, "QNX Read in TDA4")
    
    def set_unlock_boot0_boot1_step3(self, board_ip):
        """Set Unlock Boot0 and Boot1 - Step 3.2"""
        self._log("="*60, "INFO")
        self._log("SET UNLOCK BOOT0 AND BOOT1 - STEP 3.2", "INFO")
        self._log("="*60, "INFO")
        self._log("Writing to register 179 with 0x49", "INFO")
        
        command = "./qnx_emmc_ext_csd_aptiv -w 179 0x49"
        return self._execute_command(command, "Set Unlock Boot0 and Boot1 (Step 3)")
    
    def file_transfer3(self, file_path, board_ip, dest_path="/tmp/"):
        """File Transfer3 - Step 3.3"""
        return self.transfer_file_scp(file_path, board_ip, dest_path)
    
    def dd_operation_step3(self, file_path, board_ip, of_path="/dev/emmc1"):
        """DD 3 - Step 3.4"""
        file_name = os.path.basename(file_path)
        self._log("="*60, "INFO")
        self._log("DD 3 - STEP 3.4", "INFO")
        self._log("="*60, "INFO")
        self._log(f"File: {file_name}", "INFO")
        self._log(f"Destination: {of_path}", "INFO")
        
        command = f"sudo dd if=/tmp/{file_name} of={of_path} bs=1M status=progress"
        return self._execute_command(command, "DD 3")
    
    # ================= STEP 4 OPERATIONS =================
    
    def transfer_file_to_tmp(self, file_path, board_ip, dest_path="/tmp/"):
        """Transfer file to /tmp/ on the board"""
        return self.transfer_file_scp(file_path, board_ip, dest_path)
    
    def unzip_file_on_board(self, file_name, board_ip, dest_path="/tmp/"):
        """Unzip/extract file on the board"""
        full_path = f"{dest_path}{file_name}"
        self._log("="*60, "INFO")
        self._log("UNZIP/EXTRACT FILE - STEP 4", "INFO")
        self._log("="*60, "INFO")
        self._log(f"File: {full_path}", "INFO")
        
        # Determine file type
        if file_name.endswith('.gz') or file_name.endswith('.tgz'):
            extract_cmd = f"gunzip -f {full_path}"
            output_file = os.path.splitext(file_name)[0]
            self._log("File type: GZIP compressed", "INFO")
        elif file_name.endswith('.tar.gz') or file_name.endswith('.tgz'):
            extract_cmd = f"tar -xzf {full_path} -C {dest_path}"
            output_file = os.path.splitext(file_name)[0]
            self._log("File type: TAR.GZ compressed", "INFO")
        elif file_name.endswith('.zip'):
            extract_cmd = f"unzip -o {full_path} -d {dest_path}"
            output_file = os.path.splitext(file_name)[0]
            self._log("File type: ZIP compressed", "INFO")
        elif file_name.endswith('.img'):
            self._log("File is already an image (.img)", "INFO")
            return True
        else:
            self._log(f"Unknown file type, skipping extraction", "WARNING")
            return True
        
        self._log(f"Extract command: {extract_cmd}", "INFO")
        return self._execute_command(extract_cmd, "Extract File")
    
    def flash_to_emmc0(self, file_name, board_ip, dest_path="/tmp/"):
        """Flash the extracted image to /dev/emmc0"""
        base_name = os.path.splitext(file_name)[0]
        input_file = f"{dest_path}{file_name}" if file_name.endswith('.img') else f"{dest_path}{base_name}"
        
        self._log("="*60, "INFO")
        self._log("FLASH TO /dev/emmc0 - STEP 4", "INFO")
        self._log("="*60, "INFO")
        self._log(f"Input: {input_file}", "INFO")
        self._log("Output: /dev/emmc0", "INFO")
        
        dd_command = f"sudo dd if={input_file} of=/dev/emmc0 bs=1M status=progress"
        self._log(f"Command: {dd_command}", "INFO")
        
        return self._execute_command(dd_command, "Flash to /dev/emmc0")
    
    def step4_complete_operation(self, file_path, board_ip):
        """Complete Step 4 operation"""
        self._log("="*60, "INFO")
        self._log("STEP 4: COMPLETE FLASH OPERATION", "INFO")
        self._log("="*60, "INFO")
        self._log(f"File: {os.path.basename(file_path)}", "INFO")
        self._log(f"Board IP: {board_ip}", "INFO")
        self._log("This will: Transfer → Extract → Flash", "INFO")
        
        # Step 4.1: Transfer
        self._log("Step 4.1: Transferring file...", "INFO")
        if not self.transfer_file_to_tmp(file_path, board_ip):
            self._log("✗ Step 4.1 failed", "ERROR")
            return False
        
        # Step 4.2: Extract
        self._log("Step 4.2: Extracting file...", "INFO")
        file_name = os.path.basename(file_path)
        if not self.unzip_file_on_board(file_name, board_ip):
            self._log("✗ Step 4.2 failed", "ERROR")
            return False
        
        # Step 4.3: Flash
        self._log("Step 4.3: Flashing to /dev/emmc0...", "INFO")
        if not self.flash_to_emmc0(file_name, board_ip):
            self._log("✗ Step 4.3 failed", "ERROR")
            return False
        
        self._log("="*60, "SUCCESS")
        self._log("STEP 4 COMPLETE!", "SUCCESS")
        self._log("="*60, "SUCCESS")
        return True
    
    # ================= STEP 5 OPERATIONS =================
    
    def step5_customer_release_tda4_nor(self, file_path, board_ip):
        """Step 5: Customer Release TDA4 NOR"""
        file_name = os.path.basename(file_path)
        if os.path.exists(file_path):
            file_size_gb = os.path.getsize(file_path) / (1024 * 1024 * 1024)
        else:
            file_size_gb = 2.5
            self._log(f"File not found locally: {file_path}", "WARNING")
        
        self._log("="*60, "INFO")
        self._log("STEP 5: CUSTOMER RELEASE TDA4 NOR", "INFO")
        self._log("="*60, "INFO")
        self._log(f"File: {file_name} ({file_size_gb:.2f} GB)", "INFO")
        self._log(f"Board IP: {board_ip}", "INFO")
        self._log("Steps: Transfer → Wait 2min → Erase → Flash", "INFO")
        self._log("="*60, "INFO")
        
        # Step 5.1: Transfer
        self._log("Step 5.1: Transferring file...", "INFO")
        if not self.transfer_file_to_tmp(file_path, board_ip):
            self._log("✗ Step 5.1 failed", "ERROR")
            return False
        
        # Step 5.2: Wait 2 minutes (real wait)
        self._log("Step 5.2: Waiting 2 minutes for preparation...", "INFO")
        total_wait = 120  # 2 minutes in seconds
        for i in range(0, total_wait + 1, 10):
            time.sleep(10)
            progress = int((i / total_wait) * 100)
            self._log(f"  Wait progress: {progress}% ({i}s / {total_wait}s)", "INFO")
        self._log("✓ Wait completed!", "SUCCESS")
        
        # Step 5.3: Flash to /dev/fs1
        self._log("Step 5.3: Flashing to /dev/fs1...", "INFO")
        if not self.flash_to_fs1_step5(file_name, board_ip):
            self._log("✗ Step 5.3 failed", "ERROR")
            return False
        
        self._log("="*60, "SUCCESS")
        self._log("STEP 5 COMPLETE!", "SUCCESS")
        self._log("="*60, "SUCCESS")
        return True
    
    def transfer_file_to_tmp_step5(self, file_path, board_ip, dest_path="/tmp/"):
        """Transfer file to /tmp/ for Step 5"""
        return self.transfer_file_scp(file_path, board_ip, dest_path)
    
    def flash_to_fs1_step5(self, file_name, board_ip, dest_path="/tmp/"):
        """Flash to /dev/fs1 for Step 5"""
        input_file = f"{dest_path}{file_name}"
        
        self._log("="*60, "INFO")
        self._log("FLASH TO /dev/fs1 - STEP 5", "INFO")
        self._log("="*60, "INFO")
        self._log(f"Input: {input_file}", "INFO")
        self._log("Output: /dev/fs1", "INFO")
        self._log("Block size: 64k", "INFO")
        
        combined_command = f"sudo flashctl -p /dev/fs1 -e && sudo dd if={input_file} of=/dev/fs1 bs=64k"
        self._log(f"Command: {combined_command}", "INFO")
        
        return self._execute_command(combined_command, "Flash to /dev/fs1")