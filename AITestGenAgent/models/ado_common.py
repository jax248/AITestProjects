"""Shared ADO entity models used across more than one flow (e.g. project selection,
used by both the test case flow and the exploratory flow)."""

from typing import List

from pydantic import BaseModel


class ProjectInfo(BaseModel):
    id: str
    name: str


class ProjectList(BaseModel):
    projects: List[ProjectInfo]


class UserStoryInfo(BaseModel):
    id: str
    name: str  # holds the user story's title - named `name` so it works with the
    # shared _choose_from_list() picker helper used across flows


class UserStoryList(BaseModel):
    stories: List[UserStoryInfo]