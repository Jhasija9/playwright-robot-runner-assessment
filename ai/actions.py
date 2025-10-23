from __future__ import annotations
from typing import List, Optional, Literal, Union
from pydantic import BaseModel, Field, HttpUrl, constr


class Navigate(BaseModel):
    type: Literal["navigate"]
    url: HttpUrl


class ClickByRole(BaseModel):
    type: Literal["click_by_role"]
    role: constr(strip_whitespace=True)
    name: Optional[str] = None


class Click(BaseModel):
    type: Literal["click"]
    selector: str


class TypeText(BaseModel):
    type: Literal["type"]
    selector: str
    text: str
    clear_first: Optional[bool] = True


class WaitFor(BaseModel):
    type: Literal["wait_for"]
    selector: Optional[str] = None
    url_contains: Optional[str] = None
    url_regex: Optional[str] = None
    title_contains: Optional[str] = None


class ExpectText(BaseModel):
    type: Literal["expect_text"]
    selector: str
    contains: str


class ExtractText(BaseModel):
    type: Literal["extract_text"]
    selector: str
    var: str


Action = Union[Navigate, ClickByRole, Click, TypeText, WaitFor, ExpectText, ExtractText]


class Plan(BaseModel):
    actions: List[Action] = Field(default_factory=list)
    done: Optional[bool] = False
    notes: Optional[str] = None
