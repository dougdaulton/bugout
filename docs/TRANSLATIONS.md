# Translations

Bugout's words live in string files, one per language, on Sane's translations
foundation (Sane's `core/docs/TRANSLATIONS.md`). English is the base. Spanish
and French are machine translations waiting for a person to check them.

## Where the words are

| What | Files |
| --- | --- |
| Screens (next-intl, ICU syntax) | `frontend/messages/en.json`, `es.json`, `fr.json` |
| Backend errors and the demo notice (Babel) | `backend/app/locales/<language>/LC_MESSAGES/bugout.po` |

Every key starts with `bugout.` (`bugout.map.route.check`,
`bugout.error.landmark_not_found`). The English sentence is never the key. Lists
in the code (kit items, services, hazards, statuses) hold ids; their words are
in the files under that id. Place names in the zone picker are data and stay as
they are.

## Which language is used

The `sane_locale` cookie (set by the language picker in the map's footer), then
the browser's Accept-Language, then English. `<html lang>` follows it, dates and
numbers are formatted for it, and API calls send it as Accept-Language so error
messages match the screens. Bugout's users have no stored language yet, so the
choice is kept in the browser only.

## Reviewing a machine translation

1. Read the language's JSON file and `.po` file next to English and fix the
   text. Keep `{placeholders}` and `<b>`-style tags exactly as in English; the
   tests check them.
2. When every string is checked, remove the marks:
   - JSON: set `"machine_translated"` to `"false"` in `_meta`, and drop the
     language from `MACHINE_TRANSLATED_LANGUAGES` in `frontend/i18n/config.ts`
     (a test keeps the two in step);
   - `.po`: delete the `# MACHINE-TRANSLATED` header line and set
     `Last-Translator` to the reviewer.

Until then the footer says "Machine translation" next to the picker.

## Adding a string

Add the key to `en.json` (or `bugout.po`) and the same key to every other
language. `pnpm test` and `uv run pytest` fail when a language is missing a key
or changes a placeholder.
