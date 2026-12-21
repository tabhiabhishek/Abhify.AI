"""9.2 audit regression: tests never touch the real Abhify.AI data folder, even when ABHIFY_DATA_DIR wasn't set by the caller."""
import os
import tempfile
from pathlib import Path


def test_session_data_root_is_a_throwaway_temp_folder():
    import local_file_service as lfs
    env = Path(os.environ["ABHIFY_DATA_DIR"]).resolve()
    assert str(env).startswith(str(Path(tempfile.gettempdir()).resolve()))
    assert lfs.default_root().resolve() != env                       # never the real per-user folder


def test_speed_and_privacy_logs_land_in_the_temp_root():
    import local_file_service as lfs
    import adaptive_service
    import privacy_firewall
    tmp = Path(tempfile.gettempdir()).resolve()
    for p in (adaptive_service._file(), privacy_firewall._log_path()):
        assert str(Path(p).resolve()).startswith(str(tmp)), p
        assert not str(Path(p).resolve()).startswith(str(lfs.default_root().resolve()))
