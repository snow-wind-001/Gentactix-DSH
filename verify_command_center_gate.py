"""The workspace must not bypass the lazy command panel during an open turn."""
from pathlib import Path


SOURCE = Path(__file__).resolve().parent / "frontend/src/App.vue"


def test_next_waits_for_command_center() -> None:
    text = SOURCE.read_text(encoding="utf-8")
    assert "const commandCenterReady = computed" in text
    assert "战棋指挥面板尚未载入，请稍候再推进；本轮未执行。" in text
    assert "commandCenter.value!.next(turnInstruction.value)" in text
    assert "commandCenter.value?.next(turnInstruction.value) ?? api.next" not in text


def test_buttons_expose_loading_state() -> None:
    text = SOURCE.read_text(encoding="utf-8")
    assert 'data-testid="command-center-loading"' in text
    assert "!commandCenterReady" in text


if __name__ == "__main__":
    test_next_waits_for_command_center()
    test_buttons_expose_loading_state()
    print("command center gate: 2 passed")
