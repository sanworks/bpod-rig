from enum import Enum,StrEnum
from rich import print as rprint
from rich.color import Color, ColorParseError

from bpod_rig.log import get_logger, BpodLogger

logger: BpodLogger = get_logger(__name__)

class MsgType(Enum):
    ERROR = "ERROR"
    WARNING = "WARNING"
    SUCCESS = "SUCCESS"

BASIC_FORMAT = "[{format}]{msg}[/{format}]"
ERROR_FORMAT = BASIC_FORMAT.format(msg="✖ {msg}", color="red")
WARNING_FORMAT = BASIC_FORMAT.format(msg="! {msg}", color="orange")
SUCCESS_FORMAT = BASIC_FORMAT.format(msg="{msg}", color="green")


def rprintf(msg: str, color: str | None = None, msg_type: MsgType | None = None):
    if color and msg_type:
        logger.warning("rprintf called with `color` and `msg_type` arguments. `msg_type`"
                       "will take priority over `color`")
        color = None

    if color:
        # use rich to check the provided color is valid
        try:
            rcolor = Color.parse(color)
            fmsg = BASIC_FORMAT.format(msg=msg, color=color)
            print(fmsg)
            rprint(fmsg)
        except ColorParseError:
            logger.error("Color: %s is not a valid color", color)
            return None




