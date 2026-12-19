"""Repository pattern: the controllers never write a query. All database work is in these classes,
so a controller only says WHAT it needs (for example `quizzes.get_in_course(...)`), not HOW to read it."""
from extensions import db


class BaseRepository:
    model = None

    # ---- generic operations
    def get(self, entity_id):
        return db.session.get(self.model, entity_id) if entity_id else None

    def add(self, entity):
        db.session.add(entity)
        return entity

    def add_all(self, entities):
        db.session.add_all(entities)

    def delete(self, entity):
        db.session.delete(entity)

    def flush(self):
        db.session.flush()

    def refresh(self, entity):
        db.session.refresh(entity)

    def commit(self):
        db.session.commit()

    def rollback(self):
        db.session.rollback()

    def expire_all(self):
        db.session.expire_all()

    def count(self):
        return self.model.query.count()
