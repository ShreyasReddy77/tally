import tally


def test_package_imports() -> None:
    # Keeps CI meaningful before the first ticket lands; delete once real tests exist.
    assert tally.__doc__
