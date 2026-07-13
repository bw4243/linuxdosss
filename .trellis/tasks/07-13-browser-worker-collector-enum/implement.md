# Implement: browser_worker collector enum

## Order

1. Add failing tests for `browser_worker` cdkey/watch run persistence.
2. Update `models.py` collector kind set.
3. Update `store.py` validation + bootstrap DDL.
4. Add migration `028_allow_browser_worker_collector.sql` + rollback.
5. Run:

```bash
cd /home/oa/Develop/linuxdosss-web-admin-production
python3 -m pytest content_watch/tests/test_cdkey_store.py content_watch/tests/test_api_collector.py content_watch/tests/test_gui_collector.py -q
```

6. Syntax-check changed Python files.
7. If safe, apply migrator against a DB copy and verify CHECK accepts browser_worker.

## Validation

- pytest green
- temporary DB: insert collector=`browser_worker` succeeds
- illegal collector still rejected

## Rollback

- Apply rollback migration or restore DB backup before migration.
