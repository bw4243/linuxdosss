from browser_worker.config import BrowserWorkerConfig, resolve_browser_worker_paths


def test_worker_config_uses_user_data_socket_and_profile(tmp_path):
    config = BrowserWorkerConfig.from_root(tmp_path)

    assert config.socket_path == tmp_path / "browser_worker.sock"
    assert config.profile_path == tmp_path / "browser_profile"
    assert config.request_timeout_ms > 0


def test_environment_resolver_keeps_socket_and_profile_under_one_data_dir(tmp_path):
    root = tmp_path / "worker-data"

    paths = resolve_browser_worker_paths(
        {"WEB_ADMIN_BROWSER_WORKER_DATA_DIR": str(root)}
    )
    config = BrowserWorkerConfig.from_environment(
        {"WEB_ADMIN_BROWSER_WORKER_DATA_DIR": str(root)}
    )

    assert paths.socket_path == root / "browser_worker.sock"
    assert paths.profile_path == root / "browser_profile"
    assert config.socket_path == paths.socket_path
    assert config.profile_path == paths.profile_path


def test_explicit_socket_overrides_only_socket_path(tmp_path):
    root = tmp_path / "worker-data"
    socket = tmp_path / "run" / "worker.sock"

    paths = resolve_browser_worker_paths(
        {
            "WEB_ADMIN_BROWSER_WORKER_DATA_DIR": str(root),
            "WEB_ADMIN_BROWSER_WORKER_SOCKET_PATH": str(socket),
        }
    )

    assert paths.socket_path == socket
    assert paths.profile_path == root / "browser_profile"


def test_max_consecutive_failures_defaults_to_five(tmp_path):
    config = BrowserWorkerConfig.from_environment(
        {"WEB_ADMIN_BROWSER_WORKER_DATA_DIR": str(tmp_path)}
    )

    assert config.max_consecutive_failures == 5


def test_max_consecutive_failures_env_override(tmp_path):
    config = BrowserWorkerConfig.from_environment(
        {
            "WEB_ADMIN_BROWSER_WORKER_DATA_DIR": str(tmp_path),
            "WEB_ADMIN_BROWSER_WORKER_MAX_CONSECUTIVE_FAILURES": "9",
        }
    )

    assert config.max_consecutive_failures == 9


def test_max_consecutive_failures_zero_disables_fallback(tmp_path):
    config = BrowserWorkerConfig.from_environment(
        {
            "WEB_ADMIN_BROWSER_WORKER_DATA_DIR": str(tmp_path),
            "WEB_ADMIN_BROWSER_WORKER_MAX_CONSECUTIVE_FAILURES": "0",
        }
    )

    assert config.max_consecutive_failures == 0


def test_max_consecutive_failures_invalid_values_fall_back_to_default(tmp_path):
    for invalid in ("nope", "-3", "", "  "):
        config = BrowserWorkerConfig.from_environment(
            {
                "WEB_ADMIN_BROWSER_WORKER_DATA_DIR": str(tmp_path),
                "WEB_ADMIN_BROWSER_WORKER_MAX_CONSECUTIVE_FAILURES": invalid,
            }
        )

        assert config.max_consecutive_failures == 5


def test_explicit_profile_is_shared_without_changing_socket_default(tmp_path):
    root = tmp_path / "worker-data"
    profile = tmp_path / "profiles" / "linuxdo"

    paths = resolve_browser_worker_paths(
        {
            "WEB_ADMIN_BROWSER_WORKER_DATA_DIR": str(root),
            "WEB_ADMIN_BROWSER_WORKER_PROFILE_PATH": str(profile),
        }
    )

    assert paths.socket_path == root / "browser_worker.sock"
    assert paths.profile_path == profile
