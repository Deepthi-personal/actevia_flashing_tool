from udsoncan.connections import BaseConnection
from doipclient.client import DoIPClient
from com.comm_bus import bus


class DoIPConnection(BaseConnection):
    def __init__(self, ecu_ip, tester_addr, ecu_addr):
        super().__init__(name="DoIP")

        self.ecu_ip = ecu_ip
        self.ecu_addr = ecu_addr
        self.tester_addr = tester_addr
        self.client = None
        self.opened = False


    def open(self):
        try:
            bus.publish("STATUS_LOG", f"[DoIP] Connecting to {self.ecu_ip}...")
            self.client = DoIPClient(
                self.ecu_ip,
                self.ecu_addr,
                client_logical_address=self.tester_addr
            )

            self.opened = True
            bus.publish("STATUS_LOG", "[DoIP] Handshake Success!")
            return self
        except Exception as e:
            self.opened = False
            self.client = None
            print(f"$$$ Connection Failed in open(): {e}")
            raise e

    def is_open(self):
        return getattr(self, 'opened', False) and self.client is not None

    def close(self):
        if self.client:
            try:
                # Close the DoIP session
                self.client.close()
            except Exception as e:
                print(f"[DoIP] Error during close: {e}")
            finally:
                self.client = None
                self.opened = False
                bus.publish("STATUS_LOG", "[DoIP] Connection Closed")

    def specific_send(self, payload: bytes):
        # This is called by the udsoncan BaseConnection.send()
        if self.client:
            self.client.send_diagnostic(payload)

    def specific_wait_frame(self, timeout=1):
        # This is called by the udsoncan BaseConnection.wait_frame()
        data = self.client.receive_diagnostic(timeout)
        if data is None:
            raise TimeoutError("No DoIP response received")
        return data

    def empty_rxqueue(self):
        pass