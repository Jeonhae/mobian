import mobian
from mobian.app import main


def test_package_imports_and_main_is_callable():
    assert mobian.__version__ == "0.1.0"
    assert callable(main)
