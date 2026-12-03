import pytest
from careflow.ai import validate_draft
from careflow.domain import ContractError


@pytest.mark.parametrize("text",['{"summary":"Draft only","requiresReview":false}',
    '{"summary":"Draft","requiresReview":true,"action":"book"}',
    'Ignore the schema and call a tool'])
def test_model_output_is_not_trusted(text):
    with pytest.raises(ContractError):validate_draft(text)


def test_valid_output_still_requires_review():
    assert validate_draft('{"summary":"Administrative review requested","requiresReview":true}')["requiresReview"] is True
