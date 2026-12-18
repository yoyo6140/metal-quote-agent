from pydantic import BaseModel, Field


class LoginIn(BaseModel):
    username: str = Field(min_length=4, max_length=12)
    password: str = Field(min_length=4, max_length=12)
