from enum import Enum


class MountState(str, Enum):
    STOPPED = "Not mounted"
    STARTING = "Connecting..."
    MOUNTED = "Mounted"
    RETRYING = "Reconnecting..."
    FAILED = "Failed"
