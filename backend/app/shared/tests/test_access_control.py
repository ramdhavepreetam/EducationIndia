"""
Tests for shared/access_control.py — ADR-014 gate functions.

Uses mock DB results to test gate logic without a live database.
"""

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from app.shared.access_control import (
    AccessContext,
    can_start_exam,
    can_see_full_analysis,
    can_download_pdf,
    get_tier,
)

pytestmark = pytest.mark.asyncio


def _ctx(is_paid: bool, free_exam_id: int = 1, free_max_attempts: int = 3, entitled_exam_ids=None):
    return AccessContext(
        parent_id=uuid4(),
        is_paid=is_paid,
        free_exam_id=free_exam_id,
        free_max_attempts=free_max_attempts,
        entitled_exam_ids=set(entitled_exam_ids or []),
    )


class TestCanStartExam:

    async def test_paid_user_can_access_all_exams(self):
        """Paid user can start any exam, including Paper II."""
        ctx = _ctx(is_paid=True, entitled_exam_ids={2})
        db = AsyncMock()
        allowed, reason = await can_start_exam(ctx, exam_id=2, child_profile_id=uuid4(), db=db)
        assert allowed is True
        assert reason == ""

    async def test_free_user_blocked_from_paper_II(self):
        """Free user cannot start Paper II (exam_id != free_tier_exam_id)."""
        ctx = _ctx(is_paid=False, free_exam_id=1)
        db = AsyncMock()
        allowed, reason = await can_start_exam(ctx, exam_id=2, child_profile_id=uuid4(), db=db)
        assert allowed is False
        assert reason == "upgrade_required_exam"

    async def test_free_user_allowed_paper_I(self):
        """Free user can start Paper I when under attempt limit."""
        ctx = _ctx(is_paid=False, free_exam_id=1, free_max_attempts=3)
        db = AsyncMock()

        # Mock: 1 completed attempt exists
        mock_result = MagicMock()
        mock_result.scalar.return_value = 1
        db.execute = AsyncMock(return_value=mock_result)

        allowed, reason = await can_start_exam(ctx, exam_id=1, child_profile_id=uuid4(), db=db)
        assert allowed is True
        assert reason == ""

    async def test_free_user_blocked_after_max_attempts(self):
        """Free user blocked when max attempts reached."""
        ctx = _ctx(is_paid=False, free_exam_id=1, free_max_attempts=3)
        db = AsyncMock()

        # Mock: 3 completed attempts
        mock_result = MagicMock()
        mock_result.scalar.return_value = 3
        db.execute = AsyncMock(return_value=mock_result)

        allowed, reason = await can_start_exam(ctx, exam_id=1, child_profile_id=uuid4(), db=db)
        assert allowed is False
        assert reason == "upgrade_required_attempts"


class TestAnalysisGates:

    async def test_paid_user_sees_full_analysis(self):
        ctx = _ctx(is_paid=True, entitled_exam_ids={2})
        db = AsyncMock()
        assert await can_see_full_analysis(ctx, 2, db) is True
        assert await can_download_pdf(ctx, 2, db) is True

    async def test_free_user_sees_score_only(self):
        ctx = _ctx(is_paid=False)
        mock_result = MagicMock()
        mock_result.all.return_value = []
        db = AsyncMock()
        db.execute = AsyncMock(return_value=mock_result)
        assert await can_see_full_analysis(ctx, 2, db) is False
        assert await can_download_pdf(ctx, 2, db) is False


class TestGetTier:

    def test_paid_tier(self):
        assert get_tier(_ctx(is_paid=True)) == "paid"

    def test_free_tier(self):
        assert get_tier(_ctx(is_paid=False)) == "free"


class TestSchoolAccess:
    """ADR-015: school learners get full access without a subscription."""

    async def test_school_learner_can_start_any_exam(self):
        ctx = AccessContext(parent_id=uuid4(), is_paid=True, free_exam_id=1,
                            free_max_attempts=3, school_access=True)
        db = AsyncMock()
        allowed, reason = await can_start_exam(ctx, exam_id=99, child_profile_id=uuid4(), db=db)
        assert (allowed, reason) == (True, "")
        db.execute.assert_not_called()

    async def test_school_learner_sees_full_analysis(self):
        ctx = AccessContext(parent_id=uuid4(), is_paid=True, free_exam_id=1,
                            free_max_attempts=3, school_access=True)
        assert await can_see_full_analysis(ctx, exam_id=99, db=AsyncMock()) is True

    async def test_b2c_default_has_no_school_access(self):
        assert _ctx(is_paid=False).school_access is False
