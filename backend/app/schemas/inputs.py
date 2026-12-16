from pydantic import BaseModel, EmailStr, Field, ConfigDict


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Login(Input):
    email: EmailStr = Field(max_length=254)
    password: str = Field(min_length=10, max_length=128)


class Register(Login):
    name: str = Field(min_length=1, max_length=80, pattern=r"\S")


class Profile(Input):
    name: str = Field(min_length=1, max_length=80, pattern=r"\S")
    genres: list[str] = Field(max_length=50)


class Interaction(Input):
    movie_id: int = Field(gt=0)


class Vote(Interaction):
    score: float = Field(ge=0.5, le=5, multiple_of=0.5)
    review: str = Field(default="", max_length=1500)


class Progress(Interaction):
    progress: int = Field(gt=0, le=100)


class Reaction(Interaction):
    liked: bool


class Bookmark(Interaction):
    saved: bool = True
