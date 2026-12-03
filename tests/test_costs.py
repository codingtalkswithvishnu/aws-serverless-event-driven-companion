import pytest
from careflow.costs import estimate


def test_cost_math_keeps_quantity_and_price_denominator_explicit():
    q={"description":"example","items":{"work":{"quantity":3000000,"unit":"request"}}}
    r={"currency":"USD","basis":"hypothetical","items":{"work":{"unit":"request","per":1000000,"price":"0.50"}}}
    assert estimate(q,r)["total"]=="1.50"


def test_missing_rate_is_not_silently_zero():
    with pytest.raises(ValueError,match="missing rate"):
        estimate({"description":"example","items":{"work":{"quantity":1,"unit":"request"}}},{"currency":"USD","basis":"hypothetical","items":{}})


def test_incompatible_units_are_rejected():
    with pytest.raises(ValueError,match="incompatible units"):
        estimate({"description":"example","items":{"work":{"quantity":1,"unit":"GB-second"}}},{"currency":"USD","basis":"hypothetical","items":{"work":{"unit":"request","per":1,"price":1}}})
