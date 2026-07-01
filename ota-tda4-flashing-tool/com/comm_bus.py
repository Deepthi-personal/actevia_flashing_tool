import queue

class CommBus:
    def __init__(self):
        # The thread-safe "mailbox"
        self.queue = queue.Queue()

    def publish(self, event_type, data=None):
        """Layers call this to send an update."""
        self.queue.put({"type": event_type, "data": data})

    def subscribe(self):
        """The Listener calls this to check for messages."""
        return self.queue.get(block=True)


# Singleton instance
bus = CommBus()
