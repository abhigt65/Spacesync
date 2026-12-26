from typing import Annotated

from fastapi import Depends, Path

from .models import ID_PATTERN
from .security import CurrentUser, get_current_user, get_customer, require_admin

IdPath = Annotated[str, Path(pattern=ID_PATTERN)]
User = Annotated[CurrentUser, Depends(get_current_user)]
Customer = Annotated[CurrentUser, Depends(get_customer)]
Admin = Annotated[CurrentUser, Depends(require_admin)]
