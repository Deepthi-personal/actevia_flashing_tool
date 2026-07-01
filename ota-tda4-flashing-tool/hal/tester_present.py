import time
import errno
from com.comm_bus import bus


class TesterPresentScheduler:
    def __init__(self, client, interval=5):
        self.client = client
        self.interval = interval
        self.last_sent = 0

        # Connection state guard
        self.connection_alive = True

    def check(self):
        # ---------------------------------
        # Connection object missing
        # ---------------------------------
        if not self.client or not self.client.conn or not self.client.conn.opened:
            if self.connection_alive:
                self._report_connection_lost("UDS client or DoIP connection missing")
            return
        if not self.connection_alive:
            return
        now = time.time()

        # Not time yet → return (NO polling)
        if now - self.last_sent < self.interval:
            return

        try:
            with self.client.suppress_positive_response():
                self.client.tester_present()

            self.last_sent = now

            # LOST → ALIVE
            if not self.connection_alive:
                self.connection_alive = True
                bus.publish("CONNECTION_ALIVE", "ECU connection restored")

        except Exception as e:
            if isinstance(e, OSError):
                ignore_codes = [
                    errno.EBADF,  # Bad file descriptor (Socket closed)
                    errno.ENOTSOCK,  # Operation on non-socket
                    errno.ECONNABORTED,  # Software caused connection abort
                    errno.ECONNRESET  # Connection reset by peer
                ]

                if e.errno in ignore_codes:
                    self._report_connection_lost(str(e)) # MODIFIED
                    return
            print(f"Connection Lost: {str(e)}")
            self._report_connection_lost(str(e))

    # ---------------------------------
    # ---------------------------------
    def _report_connection_lost(self, reason):
        if self.connection_alive:
            self.connection_alive = False
            bus.publish("CONNECTION_LOST", reason)