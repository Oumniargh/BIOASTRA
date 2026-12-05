
import heapq


class PriorityQueue:
    """
    Priority queue for BIOASTRA DTN packets.

    CRITICAL > ADVISORY > ROUTINE.
    Packets with the same priority follow FIFO order.
    """

    PRIORITY_LEVELS = {
        "CRITICAL": 1,
        "ADVISORY": 2,
        "ROUTINE": 3
    }

    def __init__(self):
        self._queue = []
        self._counter = 0

    def add_packet(self, packet):

        if packet.priority not in self.PRIORITY_LEVELS:
            raise ValueError(
                f"Invalid packet priority: {packet.priority}"
            )

        priority_level = self.PRIORITY_LEVELS[packet.priority]

        heapq.heappush(
            self._queue,
            (priority_level, self._counter, packet)
        )

        self._counter += 1

    def get_next_packet(self):

        if not self._queue:
            return None

        return heapq.heappop(self._queue)[2]

    def is_empty(self):
        return len(self._queue) == 0

    def size(self):
        return len(self._queue)

    def peek(self):

        if not self._queue:
            return None

        return self._queue[0][2]
