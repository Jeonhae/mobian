from mobian.infra import timing


def test_timing_log_path_uses_appdata(monkeypatch, tmp_path):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    assert timing.timing_log_path() == tmp_path / "mobian" / "logs" / "timing.log"


def test_log_timing_writes_stage_and_elapsed(tmp_path):
    log = tmp_path / "timing.log"
    timing.configure_timing_log(log, force=True)
    try:
        timing.log_timing("http_response", 12.3, status=200, mode="image")
    finally:
        timing.disable_timing_log()
    text = log.read_text(encoding="utf-8")
    assert "stage=http_response" in text
    assert "elapsed_ms=12.3" in text
    assert "status=200" in text
    assert "mode=image" in text
