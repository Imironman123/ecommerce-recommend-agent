"""Pydantic请求/响应模型"""
from pydantic import BaseModel, Field, EmailStr
from typing import Any


class SuccessResponse(BaseModel):
    success: bool = True; message: str = "OK"; data: Any = None


class PaginatedResponse(BaseModel):
    success: bool = True; items: list[Any] = []; total: int = 0; page: int = 1; page_size: int = 20


class UserRegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    email: EmailStr; password: str = Field(..., min_length=6)


class UserLoginRequest(BaseModel):
    email: EmailStr; password: str


class ProductQuery(BaseModel):
    keyword: str | None = None
    category_id: str | None = None
    min_price: float | None = None
    max_price: float | None = None
    brand: str | None = None
    sort_by: str = "relevance"
    page: int = 1; page_size: int = 20


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=5000)
    stream: bool = True


class RecommendRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=500)
    budget: float | None = None
    category: str | None = None
