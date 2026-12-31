import re
from pydantic import BaseModel, ConfigDict, Field, field_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra='forbid')


class Register(StrictModel):
    name: str = Field(min_length=2, max_length=80)
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=10, max_length=128)

    @field_validator('email')
    @classmethod
    def valid_email(cls, value):
        value = value.strip().lower()
        if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', value):
            raise ValueError('Adresse e-mail invalide')
        return value

    @field_validator('name')
    @classmethod
    def valid_name(cls, value):
        value = value.strip()
        if len(value) < 2:
            raise ValueError('Nom trop court')
        return value


class Login(StrictModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=128)


class CartChange(StrictModel):
    product_id: int = Field(gt=0)
    quantity: int = Field(ge=0, le=99)
    expected_version: int = Field(gt=0)


class Checkout(StrictModel):
    cart_version: int = Field(gt=0)
    idempotency_key: str = Field(min_length=16, max_length=80, pattern=r'^[a-zA-Z0-9_-]+$')

