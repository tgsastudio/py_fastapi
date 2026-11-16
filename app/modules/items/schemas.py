from pydantic import BaseModel, ConfigDict, Field


class ItemCreate(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [{"name": "Notebook", "description": "A blank notebook"}]
        }
    )

    name: str = Field(min_length=1, max_length=200, description="Item name.")
    description: str = Field(
        default="",
        description="Item description; may be empty.",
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

    id: int = Field(description="Item identifier.")
