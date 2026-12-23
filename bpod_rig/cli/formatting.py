from enum import Enum

from rich import print as rprint
from rich.errors import StyleSyntaxError
from rich.markup import escape
from rich.style import Style

from bpod_rig.log import BpodLogger, get_logger

logger: BpodLogger = get_logger(__name__)

BASIC_FORMAT = "[{fmt}]{msg}[/{fmt}]"
ERROR_FORMAT = BASIC_FORMAT.format(msg="✖ {msg}", fmt="red")
WARNING_FORMAT = BASIC_FORMAT.format(msg="! {msg}", fmt="yellow")
SUCCESS_FORMAT = BASIC_FORMAT.format(msg="✓ {msg}", fmt="green")


class MsgType(Enum):
    ERROR = "ERROR"
    WARNING = "WARNING"
    SUCCESS = "SUCCESS"


format_map: dict[MsgType, str] = {
    MsgType.ERROR: ERROR_FORMAT,
    MsgType.WARNING: WARNING_FORMAT,
    MsgType.SUCCESS: SUCCESS_FORMAT,
}


def format_str(
    msg: str, color: str | None = None, msg_type: MsgType | None = None
) -> str:
    if color is not None and not isinstance(color, str):
        raise TypeError(
            f"{type(color)} is not a valid type for argument color."
            " must be of type string"
        )

    if msg_type is not None and not isinstance(msg_type, MsgType):
        raise TypeError(
            f"{type(msg_type)} is not a valid type for argument msg_type."
            " must be of type MsgType"
        )

    if color is not None and msg_type is not None:
        logger.warning(
            "format_str called with `color` and `msg_type` arguments. `msg_type`"
            " will take priority over `color`"
        )
        color = None

    escaped_msg = escape(msg)

    if color is not None:
        style = color.strip()
        if not style:
            raise StyleSyntaxError("Color/style cannot be empty")

        # use rich to check the provided color/style is valid
        _ = Style.parse(style)
        return BASIC_FORMAT.format(msg=escaped_msg, fmt=style)

    if msg_type is not None:
        msg_format = format_map[msg_type]
        return msg_format.format(msg=escaped_msg)

    return escaped_msg


def rprintf(
    msg: str, color: str | None = None, msg_type: MsgType | None = None
) -> None:
    rprint(format_str(msg, color=color, msg_type=msg_type))
