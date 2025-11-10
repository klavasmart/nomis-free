from app.math_utils import add


def test_add_pos():
    assert add(1, 2) == 3


def test_add_neg():
    assert add(-4, -8) == -12


def test_add_mix_zero():
    assert add(-4, 4) == 0
