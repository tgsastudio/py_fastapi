from app.db.repository import BaseRepository
from app.modules.items.models import ItemModel


class ItemRepository(BaseRepository[ItemModel]):
    model = ItemModel
