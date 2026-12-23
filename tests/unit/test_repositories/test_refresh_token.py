"""RefreshTokenRepositoryのユニットテスト（現行スキーマ準拠）。

現行モデルはRefreshToken.idをJTIとして兼用し、jti/token_typeカラムは
持たない。失効状態はis_revoked + revoked_atで管理する。
本テストはPostgreSQLバックエンド復帰時に備えたリポジトリ契約を、
SQLiteインメモリDBで検証する。
"""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from app.models.refresh_token import RefreshToken
from app.repositories.refresh_token import RefreshTokenRepository


def _utcnow() -> datetime:
    # SQLiteはタイムゾーン付きdatetimeのオフセットを保持しないため、
    # リポジトリ比較でaware/naive混在エラーを起こさないようnaiveで統一する。
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _token_data(
    *,
    user_id: str,
    jti: str | None = None,
    expires_at: datetime | None = None,
) -> dict:
    """現行モデルに対応したトークン作成データを返す。"""
    return {
        "id": jti or str(uuid4()),
        "user_id": user_id,
        "token_hash": f"hash_{uuid4().hex[:12]}",
        "expires_at": expires_at or (_utcnow() + timedelta(days=7)),
        "is_revoked": False,
        "revoked_at": None,
    }


class TestRefreshTokenRepository:
    """リフレッシュトークンリポジトリのテストクラス"""

    @pytest.mark.asyncio
    async def test_create_token(self, db_session):
        """id（JTI）指定でトークンを作成できること。"""
        repo = RefreshTokenRepository(db_session)
        jti = str(uuid4())

        token = await repo.create(_token_data(user_id="user123", jti=jti))

        assert token.id == jti
        assert token.user_id == "user123"
        assert token.token_hash
        assert token.is_revoked is False
        assert token.revoked_at is None

    @pytest.mark.asyncio
    async def test_get_by_id(self, db_session):
        """id（JTI）でトークンを取得できること。"""
        repo = RefreshTokenRepository(db_session)
        jti = str(uuid4())
        created = await repo.create(_token_data(user_id="user123", jti=jti))

        retrieved = await repo.get_by_id(jti)

        assert retrieved is not None
        assert retrieved.id == created.id
        assert retrieved.user_id == "user123"

    @pytest.mark.asyncio
    async def test_is_token_valid(self, db_session):
        """有効トークンはTrue、誤ハッシュ・失効トークンはFalseになること。"""
        repo = RefreshTokenRepository(db_session)
        data = _token_data(user_id="user123")
        token = await repo.create(data)

        assert await repo.is_token_valid(token.id, token.token_hash) is True
        assert await repo.is_token_valid(token.id, "wrong_hash") is False

        await repo.revoke_token(token.id)
        assert await repo.is_token_valid(token.id, token.token_hash) is False

    @pytest.mark.asyncio
    async def test_get_valid_tokens_by_user_id(self, db_session):
        """失効済みトークンを除外して有効トークンのみ取得できること。"""
        repo = RefreshTokenRepository(db_session)
        user_id = str(uuid4())

        await repo.create(_token_data(user_id=user_id))
        await repo.create(_token_data(user_id=user_id))
        revoked = await repo.create(_token_data(user_id=user_id))
        await repo.revoke_token(revoked.id)

        valid_tokens = await repo.get_valid_tokens_by_user_id(user_id)

        assert len(valid_tokens) == 2
        assert all(token.is_revoked is False for token in valid_tokens)

    @pytest.mark.asyncio
    async def test_revoke_token(self, db_session):
        """トークン失効でis_revokedとrevoked_atが設定されること。"""
        repo = RefreshTokenRepository(db_session)
        token = await repo.create(_token_data(user_id="user123"))

        assert await repo.revoke_token(token.id) is True

        revoked = await repo.get_by_id(token.id)
        assert revoked is not None
        assert revoked.is_revoked is True
        assert revoked.revoked_at is not None

    @pytest.mark.asyncio
    async def test_rotate_token(self, db_session):
        """旧トークンを失効させつつ新トークンを作成できること。"""
        repo = RefreshTokenRepository(db_session)
        old = await repo.create(_token_data(user_id="user123"))
        new_jti = str(uuid4())
        new_hash = f"hash_{uuid4().hex[:12]}"

        new_token = await repo.rotate_token(
            old_token_id=old.id,
            new_token_data=_token_data(
                user_id="user123",
                jti=new_jti,
            ) | {"token_hash": new_hash},
        )

        assert new_token.id == new_jti
        assert new_token.token_hash == new_hash
        assert new_token.user_id == old.user_id

        old_reloaded = await repo.get_by_id(old.id)
        assert old_reloaded is not None
        assert old_reloaded.is_revoked is True

    @pytest.mark.asyncio
    async def test_delete_expired_tokens(self, db_session):
        """期限切れかつ失効済みのトークンだけ削除されること。"""
        repo = RefreshTokenRepository(db_session)
        user_id = str(uuid4())

        # 残る: 有効期限内・未失効
        await repo.create(_token_data(user_id=user_id))

        # 残る: 期限切れでも未失効
        await repo.create(
            _token_data(user_id=user_id, expires_at=_utcnow() - timedelta(days=1))
        )

        # 削除対象: 期限切れ・失効済み
        target = await repo.create(
            _token_data(user_id=user_id, expires_at=_utcnow() - timedelta(days=2))
        )
        await repo.revoke_token(target.id)

        deleted_count = await repo.delete_expired_tokens(
            before_date=datetime.now(timezone.utc).replace(tzinfo=None)
        )

        assert deleted_count == 1
        assert await repo.get_by_id(target.id) is None

    @pytest.mark.asyncio
    async def test_cleanup_revoked_tokens(self, db_session):
        """指定日数より前に失効したトークンだけ削除されること。"""
        repo = RefreshTokenRepository(db_session)
        user_id = str(uuid4())

        old_revoked = await repo.create(_token_data(user_id=user_id))
        old_revoked.revoke()
        # cleanup_revoked_tokensはawareな現在時刻でカットオフを組むため、
        # 評価対象のrevoked_atだけはawareで揃える（SQLite特有の調整）。
        old_revoked.revoked_at = datetime.now(timezone.utc) - timedelta(days=40)

        recent_revoked = await repo.create(_token_data(user_id=user_id))
        recent_revoked.revoke()
        recent_revoked.revoked_at = datetime.now(timezone.utc) - timedelta(days=1)
        await db_session.flush()

        deleted_count = await repo.cleanup_revoked_tokens(days_old=30)

        assert deleted_count == 1
        assert await repo.get_by_id(old_revoked.id) is None
        assert await repo.get_by_id(recent_revoked.id) is not None

    @pytest.mark.asyncio
    async def test_revoke_all_user_tokens(self, db_session):
        """ユーザーの全トークンを一括失効できること。"""
        repo = RefreshTokenRepository(db_session)
        user_id = str(uuid4())
        token_ids = [
            (await repo.create(_token_data(user_id=user_id))).id for _ in range(3)
        ]

        revoked_count = await repo.revoke_all_user_tokens(user_id)

        assert revoked_count == 3
        for token_id in token_ids:
            token = await repo.get_by_id(token_id)
            assert token is not None
            assert token.is_revoked is True

    @pytest.mark.asyncio
    async def test_revoke_oldest_tokens(self, db_session):
        """複数端末上限用に、古いトークンから失効できること。"""
        repo = RefreshTokenRepository(db_session)
        user_id = str(uuid4())
        now = _utcnow()

        oldest = await repo.create(
            _token_data(user_id=user_id)
            | {"created_at": now - timedelta(days=3)}
        )
        middle = await repo.create(
            _token_data(user_id=user_id)
            | {"created_at": now - timedelta(days=2)}
        )
        newest = await repo.create(
            _token_data(user_id=user_id)
            | {"created_at": now - timedelta(days=1)}
        )

        revoked_count = await repo.revoke_oldest_tokens(user_id, keep_count=2)

        assert revoked_count == 1
        assert (await repo.get_by_id(oldest.id)).is_revoked is True
        assert (await repo.get_by_id(middle.id)).is_revoked is False
        assert (await repo.get_by_id(newest.id)).is_revoked is False
