"""Resolve Home Assistant [%key:...] references and validate translation parity."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
INTEGRATION_DIR = ROOT / "custom_components" / "meteoswiss"
STRINGS_PATH = INTEGRATION_DIR / "strings.json"
TRANSLATIONS_DIR = INTEGRATION_DIR / "translations"
EN_TRANSLATIONS_PATH = TRANSLATIONS_DIR / "en.json"
REQUIRED_LOCALES = ("en", "de", "fr", "it")

COMMON_STRINGS: dict[str, Any] = {
    "config_flow": {
        "data": {
            "language": "Language",
            "latitude": "Latitude",
            "longitude": "Longitude",
            "name": "Name",
        },
        "abort": {
            "already_configured_location": "Location is already configured",
            "reconfigure_successful": "Reconfiguration was successful",
        },
        "error": {
            "cannot_connect": "Failed to connect",
            "unknown": "Unexpected error",
        },
    },
}

KEY_RE = re.compile(r"^\[%key:(.+)%\]$")
PLACEHOLDER_RE = re.compile(r"\{([a-zA-Z0-9_]+)\}")


def _lookup(ref: str, data: dict[str, Any]) -> Any:
    """Resolve a single Home Assistant translation key reference."""
    parts = ref.split("::")
    if len(parts) >= 3 and parts[0] == "component" and parts[1] == "meteoswiss":
        cur: Any = data
        for part in parts[2:]:
            cur = cur[part]
        return cur
    if len(parts) >= 2 and parts[0] == "common":
        cur = COMMON_STRINGS
        for part in parts[1:]:
            cur = cur[part]
        return cur
    raise KeyError(f"Unsupported translation key reference: {ref}")


def _resolve(obj: Any, data: dict[str, Any]) -> Any:
    """Recursively resolve [%key:...] references in a strings dictionary."""
    if isinstance(obj, dict):
        return {k: _resolve(v, data) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_resolve(v, data) for v in obj]
    if isinstance(obj, str):
        match = KEY_RE.match(obj)
        if match:
            return _resolve(_lookup(match.group(1), data), data)
    return obj


def _render_en(strings_path: Path = STRINGS_PATH) -> tuple[dict[str, Any], str]:
    """Load strings.json and return the resolved English dict and JSON string."""
    raw: dict[str, Any] = json.loads(strings_path.read_text(encoding="utf-8"))
    resolved = _resolve(raw, raw)
    if not isinstance(resolved, dict):
        raise TypeError("Resolved strings.json root must be a JSON object")
    rendered = json.dumps(resolved, indent=2, ensure_ascii=False) + "\n"
    if "[%key:" in rendered:
        raise RuntimeError(
            "Unresolved [%key:...] references remain in translations/en.json"
        )
    return resolved, rendered


def _extract_placeholders(text: str) -> set[str]:
    """Extract named {placeholder} tokens from a translation string."""
    return set(PLACEHOLDER_RE.findall(text))


def _compare_structure(
    reference: Any,
    candidate: Any,
    locale: str,
    path: str = "",
) -> list[str]:
    """Recursively verify key structure and placeholder parity against English."""
    errors: list[str] = []
    prefix = f"{locale}:{path or '<root>'}"

    if type(reference) is not type(candidate):
        errors.append(
            f"{prefix}: type mismatch (expected {type(reference).__name__}, "
            f"got {type(candidate).__name__})"
        )
        return errors

    if isinstance(reference, dict):
        ref_keys = set(reference.keys())
        cand_keys = set(candidate.keys())
        missing = sorted(ref_keys - cand_keys)
        extra = sorted(cand_keys - ref_keys)
        if missing:
            errors.append(f"{prefix}: missing keys: {', '.join(missing)}")
        if extra:
            errors.append(f"{prefix}: unexpected keys: {', '.join(extra)}")
        for key in sorted(ref_keys & cand_keys):
            child_path = f"{path}.{key}" if path else key
            errors.extend(
                _compare_structure(reference[key], candidate[key], locale, child_path)
            )
    elif isinstance(reference, str):
        if "[%key:" in candidate:
            errors.append(f"{prefix}: contains unresolved [%key:...] reference")
        if not candidate.strip():
            errors.append(f"{prefix}: empty translation string")
        ref_placeholders = _extract_placeholders(reference)
        cand_placeholders = _extract_placeholders(candidate)
        if ref_placeholders != cand_placeholders:
            errors.append(
                f"{prefix}: placeholder mismatch "
                f"(expected {sorted(ref_placeholders)}, got {sorted(cand_placeholders)})"
            )

    return errors


def _validate_locales(en_data: dict[str, Any]) -> list[str]:
    """Verify all required locale files match English keys and placeholders."""
    errors: list[str] = []
    for locale in REQUIRED_LOCALES:
        if locale == "en":
            continue
        locale_path = TRANSLATIONS_DIR / f"{locale}.json"
        if not locale_path.exists():
            errors.append(f"Missing required translation file: {locale_path}")
            continue
        try:
            locale_data = json.loads(locale_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as err:
            errors.append(f"{locale_path}: invalid JSON: {err}")
            continue
        errors.extend(_compare_structure(en_data, locale_data, locale))
    return errors


def main(argv: list[str] | None = None) -> int:
    """Run translation sync or verification check."""
    parser = argparse.ArgumentParser(
        description=(
            "Resolve strings.json into translations/en.json and verify "
            "key/placeholder parity across all locales."
        )
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Check that translations/en.json is in sync and all locales match.",
    )
    args = parser.parse_args(argv)

    en_data, rendered_en = _render_en()

    if args.check:
        errors: list[str] = []
        if not EN_TRANSLATIONS_PATH.exists():
            errors.append(f"Missing {EN_TRANSLATIONS_PATH}")
        else:
            existing = EN_TRANSLATIONS_PATH.read_text(encoding="utf-8")
            if existing != rendered_en:
                errors.append(
                    f"{EN_TRANSLATIONS_PATH} is out of sync with {STRINGS_PATH}. "
                    "Run `python3 scripts/sync_translations.py` to regenerate."
                )
        errors.extend(_validate_locales(en_data))
        if errors:
            for error in errors:
                print(f"ERROR: {error}", file=sys.stderr)
            return 1
        print(
            "OK: translations/en.json is in sync with strings.json and all locales "
            f"({', '.join(REQUIRED_LOCALES)}) have 100% key and placeholder parity."
        )
        return 0

    EN_TRANSLATIONS_PATH.parent.mkdir(parents=True, exist_ok=True)
    EN_TRANSLATIONS_PATH.write_text(rendered_en, encoding="utf-8")
    print(f"Wrote {EN_TRANSLATIONS_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
