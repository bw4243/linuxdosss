from browser_worker.config import BrowserWorkerConfig


def test_worker_config_uses_user_data_socket_and_profile(tmp_path):
    config = BrowserWorkerConfig.from_root(tmp_path)

    assert config.socket_path == tmp_path / "browser_worker.sock"
    assert config.profile_path == tmp_path / "browser_profile"
    assert config.request_timeout_ms > 0
