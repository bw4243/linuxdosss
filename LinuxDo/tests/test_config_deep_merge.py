import json
import os
import tempfile

from linuxdo.multi_site_manager import MultiSiteManager


def test_deep_merge_preserves_nested_defaults(monkeypatch):
    """
    When sites_config.json overrides only a nested field (e.g., selectors.title_link),
    defaults for other nested fields (e.g., selectors.post_list) should be preserved.
    """
    # Prepare a minimal override that only changes one nested selector for zuanke8
    override = {
        "linuxdo": {"enabled": False},
        "zuanke8": {
            "enabled": False,
            "selectors": {
                "title_link": "a.custom-selector"
            }
        }
    }

    # Write to a temporary config file
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tf:
        json.dump(override, tf, ensure_ascii=False)
        temp_path = tf.name

    try:
        monkeypatch.setenv("SITES_CONFIG_FILE", temp_path)

        # Do NOT enable any site to avoid network calls; we only need get_all_site_configs
        msm = MultiSiteManager()
        merged = msm.get_all_site_configs()

        z8 = merged.get("zuanke8", {})
        selectors = z8.get("selectors", {})

        # Overridden field takes effect
        assert selectors.get("title_link") == "a.custom-selector"

        # Defaults from manager must be preserved
        assert selectors.get("post_list") == 'tbody[id^="normalthread_"]'
        assert selectors.get("author") == 'cite a'
        assert selectors.get("post_time") == 'em span'
        assert selectors.get("post_id_pattern") == 'thread-(\\d+)'
    finally:
        try:
            os.remove(temp_path)
        except OSError:
            pass
