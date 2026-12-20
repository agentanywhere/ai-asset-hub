from pydantic import BaseModel


class SavedSearchCreate(BaseModel):
    name: str
    params: dict  # { "q": "...", "asset_type": "...", "owner": "...", "tag": "..." }


class SavedSearchRead(BaseModel):
    id: str
    user_id: str
    name: str
    params: dict

    class Config:
        from_attributes = True
