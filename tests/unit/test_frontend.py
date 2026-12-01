"""Streamlit application regression tests."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

APP_PATH = Path(__file__).resolve().parents[2] / "frontend" / "app.py"


def test_frontend_rendering_and_mode_selection() -> None:
    app = AppTest.from_file(str(APP_PATH)).run(timeout=30)

    assert len(app.exception) == 0
    assert app.title[0].value == "PayVision"
    assert len(app.metric) == 3
    assert app.radio[0].value == "standard"

    app.radio[0].set_value("agreement_checked").run()

    assert len(app.exception) == 0
    assert app.radio[0].value == "agreement_checked"
