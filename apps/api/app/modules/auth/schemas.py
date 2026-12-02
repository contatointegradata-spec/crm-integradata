import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class LoginIn(BaseModel):
    # No login basta comparar com o cadastro; a validação estrita de formato (EmailStr)
    # rejeitaria domínios internos como ".local".
    email: str = Field(min_length=3, max_length=320, pattern=r"^[^@\s]+@[^@\s]+$")
    password: str = Field(min_length=1, max_length=256)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    name: str
    role: str
    last_login_at: datetime | None = None


class SessionOut(BaseModel):
    user: UserOut
    # Enviado no header X-CSRF-Token em toda requisição que altera dados.
    csrf_token: str


class PasswordChangeIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=10, max_length=256)
