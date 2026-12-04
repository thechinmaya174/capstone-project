from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints


UserRole = Literal["admin", "viewer"]
Username = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
Password = Annotated[str, StringConstraints(min_length=1, max_length=1024)]


class LoginRequest(BaseModel):
	username: Username
	password: Password


class UserResponse(BaseModel):
	model_config = ConfigDict(from_attributes=True)

	id: int
	username: Username
	role: UserRole
	is_active: bool
	created_at: datetime


class TokenResponse(BaseModel):
	access_token: str
	token_type: Literal["bearer"] = "bearer"
