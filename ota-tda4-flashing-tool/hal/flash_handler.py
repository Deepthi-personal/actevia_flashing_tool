import os
import time

from udsoncan import MemoryLocation
from com.comm_bus import bus
from .security import calculate_crc

class FlashHandler:
    
    def __init__(self, client, tester_present):
        self.client = client
        self.tester_present = tester_present


    def get_file_size(self, file_path):
        """Returns the total byte count for progress bar normalization."""
        if os.path.exists(file_path):
            return os.path.getsize(file_path)
        return 0

    def read_chunks(self, file_path, chunk_size=1024):
        """
        A Generator that yields blocks of data.
        Using a generator prevents loading a massive 10MB+ firmware
        into RAM all at once.
        """
        try:
            with open(file_path, "rb") as f:
                while True:
                    chunk = f.read(chunk_size)
                    if not chunk:
                        break
                    yield chunk
        except IOError as e:
            bus.publish("UDS_ERROR", f"File Read Error: {str(e)}")

    # -------------------------------------------------
    # Transfer Type Selector (ONLY routing logic)
    # -------------------------------------------------
    def select_transfer_type(self, transfer_type="memory", **kwargs):
        """
        Routes to file-based or memory-based transfer request
        """
        encoded_size = kwargs.get("encoded_size")
        if transfer_type.lower() == "file":
            firmware_file = kwargs.get("firmware_file", "")
            if not firmware_file:
                raise ValueError("firmware_file is required for file transfer")

            return self.request_file_transfer(firmware_file, manual_size=encoded_size)

        elif transfer_type.lower() == "memory":
            firmware_file = kwargs.get("firmware_file")
            memory_address = kwargs.get("memory_address")

            if not firmware_file or memory_address is None:
                raise ValueError(
                    "firmware_file and memory_address are required for memory transfer"
                )

            return self.request_download(
                firmware_file=firmware_file,
                memory_address=memory_address,
                manual_size=encoded_size
            )

        else:
            raise ValueError("transfer_type must be 'file' or 'memory'")
    # -------------------------------------------------
    # Step 1: Request Download
    # -------------------------------------------------
    def request_download(self, firmware_file, memory_address, manual_size=None):
        firmware_size = manual_size if manual_size is not None else os.path.getsize(firmware_file)
        print(f"Transmission size: {firmware_size}")
        print(f"Memory address: {memory_address}")
        mem_loc = MemoryLocation(memory_address, firmware_size, address_format=32, memorysize_format=32)

        bus.publish("STATUS_LOG", f"Requesting download (Size: {firmware_size})")
        response = self.client.request_download(mem_loc)

        max_block_len = response.service_data.max_length
        bus.publish("STATUS_LOG", f"Download accepted, max block length {max_block_len}")
        # max_block_len = max_block_len * 4 # for pc based testing
        return firmware_size, max_block_len

    # -------------------------------------------------
    # Request File Transfer (File based)
    # -------------------------------------------------
    def request_file_transfer(self, firmware_file, manual_size=None):
        firmware_size = manual_size if manual_size is not None else os.path.getsize(firmware_file)

        print("Requesting file transfer")
        response = self.client.request_file_transfer(
            moop=0x01,
            path=firmware_file,
            dfi=None,
            filesize=firmware_size
        )

        max_block_len = response.service_data.max_length
        print(f"File transfer accepted, max block length {max_block_len}")

        return firmware_size, max_block_len
    # -------------------------------------------------
    # Step 2: Transfer Data
    # -------------------------------------------------
    # def transfer_data(self, firmware_file, firmware_size, max_block_len):
    #     bus.publish("STATUS_LOG", "Starting transfer data")
    #
    #     block_counter = 1
    #     bytes_sent = 0
    #
    #     with open(firmware_file, "rb") as fw:
    #         while bytes_sent < firmware_size:
    #             remaining = firmware_size - bytes_sent
    #             chunk = fw.read(min(max_block_len, remaining))
    #
    #             if not chunk:
    #                 break
    #
    #             self.tester_present.check()
    #
    #             self.client.transfer_data(
    #                 sequence_number=block_counter,
    #                 data=chunk
    #             )
    #
    #             bytes_sent += len(chunk)
    #             block_counter = (block_counter + 1) & 0xFF #or 1
    #             bus.publish("FLASH_PROGRESS", {"sent": bytes_sent, "total": firmware_size})
    #
    #     bus.publish("STATUS_LOG", f"Transfer data completed, {bytes_sent} bytes sent")
    #     return True
    # -------------------------------------------------
    # Step 2: Transfer Data (Single Block)
    # -------------------------------------------------
    def transfer_data(self, block_counter, chunk):
        """
        Transfer one data block. The State Machine must handle the file loop and retries.
        """
        # if block_counter == 5 and not hasattr(self, '_test_failed'):
        #     self._test_failed = 1
        #     raise Exception("SIMULATED_BLOCK_FAILURE")
        # elif block_counter == 5 and self._test_failed < 3:
        #     self._test_failed += 1
        #     raise Exception("SIMULATED_BLOCK_FAILURE")
        return self.client.transfer_data(
            sequence_number=block_counter,
            data=chunk
        )
    # -------------------------------------------------
    # Step 3: Transfer Exit
    # -------------------------------------------------
    def transfer_exit(self, firmware_file):
        bus.publish("STATUS_LOG", "Requesting transfer exit")
        # with open(firmware_file, "rb") as f:
        #     fw_content = f.read()
        # crc = calculate_crc(fw_content)
        # crc_bytes = crc.to_bytes(4, "big")
        # data = crc_bytes
        self.client.request_transfer_exit()
        bus.publish("STATUS_LOG", "Transfer exit done")
        return True
