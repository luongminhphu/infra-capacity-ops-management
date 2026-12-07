"""One validation error for every Tài chính route: 400 + Vietnamese `detail` (always a string) and, when one input is to blame,
a top-level `field` = the camelCase API key so the form can show the message under that box."""
from typing import NoReturn, Optional

from fastapi import HTTPException


class FieldError(HTTPException):
    def __init__(self, msg: str, field: Optional[str] = None):
        super().__init__(400, msg)
        self.field = field


def bad(msg: str, field: Optional[str] = None) -> NoReturn:
    raise FieldError(msg, field)
