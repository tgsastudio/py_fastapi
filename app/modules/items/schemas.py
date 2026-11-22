from pydantic import BaseModel, ConfigDict, Field


class ItemCreate(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [{"name": "Notebook", "description": "A blank notebook"}]
        }
    )

    name: str = Field(min_length=1, max_length=200, description="項目名稱。")
    description: str = Field(
        default="",
        description="項目描述；可為空字串。",
    )


class ItemRead(ItemCreate):
    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "examples": [
                {
                    "id": 1,
                    "name": "Notebook",
                    "description": "A blank notebook",
                }
            ]
        },
    )

    id: int = Field(description="項目識別碼。")
