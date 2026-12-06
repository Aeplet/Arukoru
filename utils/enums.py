from enum import Enum, auto

class ActionType(Enum):
    Ban = auto()
    Kick = auto()
    Unban = auto()
    Timeout = auto()
    TimeoutRemoval = auto()
    ScamKick = auto()
    Warn = auto()
    WarnRemove = auto()
    AddedRestrictionToGuild = auto()
    RemovedRestrictionFromGuild = auto()
    ApplyRestrictionToUser = auto()
    RemoveRestrictionFromUser = auto()
    MessagePurge = auto()
    Speak = auto()

class ServerAction(Enum):
    Join = auto()
    Leave = auto()
    Ban = auto()
    Unban = auto()
    KillboxTrigger = auto()

class MessageLog(Enum):
    Delete = auto()
    Edit = auto()

class ServerJoinLog(Enum):
    Join = auto()
    Leave = auto()

class LogChannelType(Enum):
    ModLogs = auto()
    ServerLogs = auto()
    MessageLogs = auto()