import pytest

from spreadlab.pricing import (
    LegBook,
    close_natural,
    close_prices,
    legs_valid,
    mid_price,
    open_natural,
    open_prices,
)

# Put credit spread: sell 3.00/3.20, buy 1.00/1.20.
VERT = [LegBook(-1, 3.00, 3.20), LegBook(1, 1.00, 1.20)]


def test_vertical_prices():
    assert mid_price(VERT) == pytest.approx(-2.00)        # 2.00 credit at mid
    assert open_natural(VERT) == pytest.approx(-1.80)     # sell at bid, buy at ask
    assert close_natural(VERT) == pytest.approx(-2.20)    # buy back at ask, sell at bid


def test_modeled_is_between_mid_and_natural():
    o = open_prices(VERT, 0.25)
    assert o.modeled == pytest.approx(-1.95)
    assert o.natural < o.modeled < o.mid or o.mid < o.modeled < o.natural
    assert open_prices(VERT, 0).modeled == pytest.approx(o.mid)
    assert open_prices(VERT, 1).modeled == pytest.approx(o.natural)
    c = close_prices(VERT, 0.25)
    assert c.modeled == pytest.approx(-2.05)
    assert c.get("natural") == c.natural and c.get("mid") == c.mid


def test_arbitrary_legs_butterfly_with_ratio_and_calendar_mix():
    # +1 @ (1.00/1.10), -2 @ (2.00/2.20), +1 @ (3.00/3.30)
    fly = [LegBook(1, 1.00, 1.10), LegBook(-2, 2.00, 2.20), LegBook(1, 3.00, 3.30)]
    assert mid_price(fly) == pytest.approx(1.05 - 2 * 2.10 + 3.15)
    assert open_natural(fly) == pytest.approx(1.10 - 2 * 2.00 + 3.30)
    assert close_natural(fly) == pytest.approx(1.00 - 2 * 2.20 + 3.00)
    # Ratio spread: buy 1, sell 3.
    ratio = [LegBook(1, 5.0, 5.4), LegBook(-3, 2.0, 2.2)]
    assert open_natural(ratio) == pytest.approx(5.4 - 3 * 2.0)
    assert close_natural(ratio) == pytest.approx(5.0 - 3 * 2.2)


def test_close_is_never_better_than_mid_and_open_never_cheaper():
    for legs in (VERT, [LegBook(2, 1.0, 1.2), LegBook(-1, 4.0, 4.5)]):
        assert close_natural(legs) <= mid_price(legs) <= open_natural(legs)


def test_validity():
    assert legs_valid(VERT)
    assert not legs_valid([LegBook(1, 0.0, 1.0)])      # zero bid
    assert not legs_valid([LegBook(1, 1.0, 1.0)])      # locked
    assert not legs_valid([LegBook(1, 1.2, 1.0)])      # crossed
