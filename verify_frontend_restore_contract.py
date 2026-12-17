"""An initialized saved battle must reopen in the workspace, not the launch page."""
from pathlib import Path


SOURCE = Path(__file__).resolve().parent / "frontend/src/App.vue"
MAP_VIEW = Path(__file__).resolve().parent / "frontend/src/components/MapView.vue"


def test_saved_initialized_session_enters_workspace():
    full = SOURCE.read_text(encoding="utf-8")
    start = full.index('async function restoreLastSession()')
    text = full[start:full.index('async function refreshBackend(', start)]
    assert 'restoreRequest === request && sameResumeSelection(readBrowserResume(), saved)' in text
    accepted = (
        'await readRecoverySnapshot(id,', 'if (!stillSelected()) return false;',
        'apply(savedState)', 'sessionId.value = id', "screen.value = 'workspace'",
    )
    order = [text.index(check) for check in accepted]
    assert order == sorted(order)
    # Only a confirmed absence of this session clears its saved selection.
    failure = text.split('} catch (e) {', 1)[1].split('} finally {', 1)[0]
    assert 'if (!stillSelected()) return false;' in failure
    assert 'if (isConfirmedMissingSession(e,id))' in failure
    assert 'await forgetSessionIfSelected(saved);' in failure
    assert failure.count('forgetSessionIfSelected(') == 1


def test_docker_web_resume_does_not_treat_backend_url_as_electron_ipc():
    full = SOURCE.read_text(encoding="utf-8")
    start = full.index('function hasDesktopResumeStore(')
    end = full.index('function commandSnapshot(', start)
    block = full[start:end]
    assert 'desktop?.readResumeId && desktop?.writeResumeId' in block
    assert 'backendUrl' not in block


def test_map_trail_arrow_rotates_from_east_glyph_orientation():
    text = MAP_VIEW.read_text(encoding="utf-8")
    start = text.index('function arrowAt(')
    end = text.index('function drawTrails(', start)
    block = text[start:end]
    assert 'const rotation = bearing - 90;' in block
    assert 'Math.cos(' in block


if __name__ == "__main__":
    test_saved_initialized_session_enters_workspace()
    test_docker_web_resume_does_not_treat_backend_url_as_electron_ipc()
    test_map_trail_arrow_rotates_from_east_glyph_orientation()
    print("frontend restore contract: 3 passed")
