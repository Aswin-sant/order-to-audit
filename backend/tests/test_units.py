from decimal import Decimal as D

import pytest

from app.services.units import UnitError, convert


def test_mass_and_volume():
    assert convert(2, "kg", "g") == D(2000)
    assert convert(500, "g", "kg") == D("0.5")
    assert convert("1.5", "litre", "ml") == D(1500)


def test_cartons_of_packets():
    assert convert(3, "carton", "packet", carton_size=20) == D(60)
    assert convert(60, "packet", "carton", carton_size=20) == D(3)
    assert convert(30, "packets", "carton", carton_size=20) == D("1.5")


def test_bad_conversions():
    with pytest.raises(UnitError):
        convert(1, "kg", "l")
    with pytest.raises(UnitError):
        convert(1, "carton", "packet")  # no carton size known
