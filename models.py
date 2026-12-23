import re
from pydantic import BaseModel, field_validator

try:
    from pydantic import EmailStr
    import email_validator  # noqa: F401
    _HAS_EMAIL_VALIDATOR = True
except ImportError:
    EmailStr = str
    _HAS_EMAIL_VALIDATOR = False

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class RegisterModel(BaseModel):
    username: str
    email: EmailStr
    password: str

    @field_validator("username")
    @classmethod
    def validate_username(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 2:
            raise ValueError("Есіміңіз кемінде 2 таңбадан тұруы керек")
        return v

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        v = str(v).strip().lower()
        if not EMAIL_RE.match(v):
            raise ValueError("Дұрыс электрондық пошта енгізіңіз")
        return v

    @field_validator("password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        if len(v) < 6:
            raise ValueError("Құпиясөз кемінде 6 таңбадан тұруы керек")
        if not any(ch.isdigit() for ch in v):
            raise ValueError("Құпиясөзде кемінде бір сан болуы керек")
        return v


class ProfileUpdateModel(BaseModel):
    username: str
    email: EmailStr

    @field_validator("username")
    @classmethod
    def validate_username(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 2:
            raise ValueError("Есіміңіз кемінде 2 таңбадан тұруы керек")
        return v

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        v = str(v).strip().lower()
        if not EMAIL_RE.match(v):
            raise ValueError("Дұрыс электрондық пошта енгізіңіз")
        return v
