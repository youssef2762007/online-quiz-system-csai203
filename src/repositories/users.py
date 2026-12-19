from models.user_course import RevokedToken, User
from repositories.base import BaseRepository


class UserRepository(BaseRepository):
    model = User

    def by_email(self, email):
        return User.query.filter_by(email=email).first()


class RevokedTokenRepository(BaseRepository):
    model = RevokedToken

    def is_revoked(self, jti):
        return bool(jti) and RevokedToken.query.filter_by(jti=jti).first() is not None

    def revoke(self, jti):
        if jti and not self.is_revoked(jti):
            self.add(RevokedToken(jti=jti))
            self.commit()
