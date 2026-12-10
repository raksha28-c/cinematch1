
from pydantic import BaseModel, Field
from typing import Optional


class UserMovie(BaseModel):
    user_email: str = Field(min_length=3, max_length=254)
    tmdb_id: int = Field(gt=0)
    title: str = Field(min_length=1, max_length=300)
    poster_url: Optional[str] = None
    release_date: Optional[str] = None


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1500)
    history: list[dict[str, str]] = Field(
        default_factory=list,
        max_length=12
    )


class FeedbackRequest(UserMovie):
    rating: int = Field(ge=1, le=5)


class BookingSearchRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    city: str = Field(min_length=2, max_length=100)
