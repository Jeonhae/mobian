# Remove Legacy Model Cleanup Design

**Date:** 2026-11-28

**Status:** Approved for planning

## Context

The application is fully local and no longer uses a model. `app.py` still runs a startup migration that scans `config.json` for legacy model fields and Windows Credential Manager for an old API Key, then prompts the user to delete them. The migration is no longer useful, and declining the prompt makes it reappear on every launch.

The durable specs do not describe this migration; the OpenSpec change is a pure removal with `skip_specs: true`.

## Approved Approach

Delete the migration completely:

```text
Before:
main()
  -> _startup_legacy_warnings()
       -> read legacy config fields
       -> read Windows credentials
       -> prompt and optionally delete
  -> build services/window

After:
main()
  -> build services/window
```

Old `config.json` fields and old Windows credentials remain untouched. The application continues to ignore the fields when loading settings.

## File Boundaries

Delete:

- `src/mobian/infra/legacy_cleanup.py`
- `tests/infra/test_legacy_cleanup.py`

Modify:

- `src/mobian/app.py`
  - Remove legacy imports, `_make_legacy_cleaner()`, `_startup_legacy_warnings()`, startup call, and `legacy_warnings`.
  - Remove the now-unused `QMessageBox` import.
- `tests/test_app.py`
  - Remove `FakeLegacyCleaner`, the `legacy_cleaner` fake parameter, legacy cleanup tests, and the fake cleaner patch.
  - Add a regression test proving a legacy config does not trigger a prompt.
- `tests/integration/test_end_to_end.py`
  - Remove legacy cleanup imports, `FakeCredentialBackend`, and the two cleanup tests.
- `tests/services/test_settings_service.py`
  - Remove cleanup imports and `NoCredentials`.
  - Replace the cleanup-dependent preservation test with one that verifies settings save preserves legacy/unknown fields without invoking cleanup.
- `README.md`
  - Remove the startup cleanup instructions.
  - Keep the statement that legacy model fields do not affect startup.

Do not change `ConfigStore`; it must continue to ignore legacy fields on load and preserve unknown fields on save.

## Behavior

- No startup detection of legacy model configuration or API keys.
- No cleanup dialog.
- No Windows Credential Manager access from the app.
- Legacy config fields remain in `config.json` but are ignored.
- Recognition, dictionaries, notebook, settings, and packaging are unchanged.

## Testing

- Regression test: app starts with legacy config fields and never prompts.
- Settings test: load ignores legacy fields; save preserves legacy/unknown fields.
- Static check: no references to `legacy_cleanup`, `LegacyCredentialCleaner`, or `_startup_legacy_warnings`.
- Full `pytest`, `ruff`, and `mypy`.
- Build exe and perform a startup smoke; report that interactive dialog absence is covered by the unit test, not by unattended GUI inspection.

## Risks

- Old API Key remains in Windows Credential Manager indefinitely. Accepted: the app no longer reads it.
- Test helper removal can leave stale imports. Mitigation: search for all legacy symbols and run the full suite.
- Accidentally changing `ConfigStore` semantics. Mitigation: no changes to `ConfigStore`; retain preservation coverage in settings tests.
