"""진짜 모델로 확인합니다. 처음에 모델을 내려받으므로 따로 실행합니다: python -m pytest -m models"""

import pytest

from app import models

pytestmark = pytest.mark.models


@pytest.mark.parametrize(
    "question, close, far",
    [
        ("끈적이지 않는 크림", "산뜻하게 마무리되는 가벼운 수분 크림", "진한 색을 내는 립스틱"),
        ("자외선 차단제", "햇빛으로부터 피부를 지키는 선크림", "각질을 정리하는 토너"),
    ],
)
def test_similar_meaning_scores_higher(question, close, far):
    assert models.similarity(question, close) > models.similarity(question, far)
