"""Tests validating MeteoSwiss translations, icons, and translation keys."""

from __future__ import annotations

import ast
import json
from pathlib import Path
import re
from typing import Any

import pytest

from custom_components.meteoswiss.const import WARN_TYPE_TO_SLUG

COMPONENT_DIR = Path(__file__).parent.parent / "custom_components" / "meteoswiss"
STRINGS_PATH = COMPONENT_DIR / "strings.json"
TRANSLATIONS_DIR = COMPONENT_DIR / "translations"
ICONS_PATH = COMPONENT_DIR / "icons.json"
LANGUAGES = ("en", "de", "fr", "it")
PLACEHOLDER_RE = re.compile(r"\{([a-zA-Z0-9_]+)\}")
HASSFEST_TRANSLATION_KEY_RE = re.compile(r"^(?!.+[_-]{2})(?![_-])[a-z0-9-_]+(?<![_-])$")


def _flatten_strings(obj: dict[str, Any], prefix: str = "") -> dict[str, str]:
    """Flatten a nested translation dict into dotted leaf keys -> string values."""
    leaves: dict[str, str] = {}
    for key, value in obj.items():
        full_key = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            leaves.update(_flatten_strings(value, full_key))
        else:
            assert isinstance(value, str), f"Expected str at {full_key}, got {value!r}"
            leaves[full_key] = value
    return leaves


def _load_json(path: Path) -> dict[str, Any]:
    """Load a JSON file as a dict."""
    data = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def test_translations_exist_and_match_strings_keys() -> None:
    """Verify en, de, fr, and it translations match strings.json key structure."""
    strings_flat = _flatten_strings(_load_json(STRINGS_PATH))
    en_flat = _flatten_strings(_load_json(TRANSLATIONS_DIR / "en.json"))

    assert set(en_flat.keys()) == set(strings_flat.keys())
    # Ensure en.json has no unresolved [%key:...%] placeholders
    unresolved = [k for k, v in en_flat.items() if "[%key:" in v]
    assert unresolved == [], f"Unresolved key references in en.json: {unresolved}"

    en_placeholders = {k: set(PLACEHOLDER_RE.findall(v)) for k, v in en_flat.items()}

    for lang in LANGUAGES:
        lang_path = TRANSLATIONS_DIR / f"{lang}.json"
        assert lang_path.is_file(), f"Missing translation file: {lang_path}"
        lang_flat = _flatten_strings(_load_json(lang_path))

        assert set(lang_flat.keys()) == set(en_flat.keys()), (
            f"Key mismatch in {lang}.json: "
            f"missing={set(en_flat) - set(lang_flat)}, "
            f"extra={set(lang_flat) - set(en_flat)}"
        )
        for key, value in lang_flat.items():
            assert value.strip(), f"Empty translation string in {lang}.json at {key}"
            assert "[%key:" not in value, f"Unresolved key ref in {lang}.json at {key}"
            assert set(PLACEHOLDER_RE.findall(value)) == en_placeholders[key], (
                f"Placeholder mismatch in {lang}.json at {key}"
            )


def test_icons_json_structure_and_hassfest_rules() -> None:
    """Validate icons.json format, mdi prefix, non-duplicate state icons, and keys."""
    icons = _load_json(ICONS_PATH)
    strings = _load_json(STRINGS_PATH)

    entity_icons = icons.get("entity", {})
    assert isinstance(entity_icons, dict)
    for platform, entries in entity_icons.items():
        assert platform in strings.get("entity", {}), (
            f"icons.json platform {platform!r} missing from strings.json"
        )
        for translation_key, spec in entries.items():
            assert translation_key in strings["entity"][platform], (
                f"icons.json entity.{platform}.{translation_key} missing from strings.json"
            )
            default_icon = spec.get("default")
            if default_icon is not None:
                assert default_icon.startswith("mdi:"), (
                    f"Invalid default icon {default_icon!r} at {platform}.{translation_key}"
                )
            for state_name, state_icon in spec.get("state", {}).items():
                assert state_icon.startswith("mdi:"), (
                    f"Invalid state icon {state_icon!r} at {platform}.{translation_key}.{state_name}"
                )
                assert state_icon != default_icon, (
                    f"State icon for {platform}.{translation_key}.{state_name} "
                    f"must not duplicate default icon {default_icon!r}"
                )

    service_icons = icons.get("services", {})
    assert isinstance(service_icons, dict)
    for service_name, spec in service_icons.items():
        assert service_name in strings.get("services", {}), (
            f"icons.json service {service_name!r} missing from strings.json"
        )
        assert spec["service"].startswith("mdi:")


def _extract_translation_keys_from_python() -> dict[str, set[str]]:
    """Parse integration Python files and extract referenced translation_key literals."""
    found: dict[str, set[str]] = {
        "entity": set(),
        "exceptions": set(),
        "issues": set(),
        "selector": set(),
    }

    for py_file in sorted(COMPONENT_DIR.glob("*.py")):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if (
                        isinstance(target, ast.Name)
                        and target.id == "_attr_translation_key"
                        and isinstance(node.value, ast.Constant)
                        and isinstance(node.value.value, str)
                    ):
                        found["entity"].add(node.value.value)
            elif isinstance(node, ast.Call):
                func_name = ""
                if isinstance(node.func, ast.Name):
                    func_name = node.func.id
                elif isinstance(node.func, ast.Attribute):
                    func_name = node.func.attr

                for kw in node.keywords:
                    if (
                        kw.arg == "translation_key"
                        and isinstance(kw.value, ast.Constant)
                        and isinstance(kw.value.value, str)
                    ):
                        val = kw.value.value
                        if func_name in (
                            "UpdateFailed",
                            "HomeAssistantError",
                            "ServiceValidationError",
                        ):
                            found["exceptions"].add(val)
                        elif func_name == "SelectSelectorConfig":
                            found["selector"].add(val)
                        elif func_name == "async_create_issue":
                            found["issues"].add(val)
                        else:
                            found["entity"].add(val)
    return found


@pytest.mark.parametrize(
    "section",
    ["exceptions", "selector", "entity"],
)
def test_all_python_translation_keys_exist_in_strings(section: str) -> None:
    """Verify every translation_key referenced in Python exists in strings.json."""
    strings = _load_json(STRINGS_PATH)
    extracted = _extract_translation_keys_from_python()

    keys = set(extracted[section])
    if section == "entity":
        keys.update(f"warning_{slug}" for slug in WARN_TYPE_TO_SLUG.values())
    assert keys, f"Expected to find {section} translation keys in Python source"

    if section == "entity":
        valid_entity_keys: set[str] = set()
        for platform_entries in strings.get("entity", {}).values():
            valid_entity_keys.update(platform_entries.keys())
        missing = keys - valid_entity_keys
        assert missing == set(), (
            f"Missing entity translation keys in strings.json: {missing}"
        )
    else:
        valid_keys = set(strings.get(section, {}).keys())
        missing = keys - valid_keys
        assert missing == set(), (
            f"Missing {section} translation keys in strings.json: {missing}"
        )


def _assert_hassfest_key(key: str, context: str) -> None:
    """Assert a translation or icon key matches HA hassfest RE_TRANSLATION_KEY."""
    assert HASSFEST_TRANSLATION_KEY_RE.match(key), (
        f"Invalid hassfest translation key {key!r} at {context}"
    )


def test_hassfest_translation_key_format() -> None:
    """Validate all selector, entity, services, exceptions, issues, and icon keys."""
    translation_files = [
        STRINGS_PATH,
        *(TRANSLATIONS_DIR / f"{lang}.json" for lang in LANGUAGES),
    ]
    for path in translation_files:
        data = _load_json(path)
        label = path.name

        for selector_key, selector_spec in data.get("selector", {}).items():
            _assert_hassfest_key(selector_key, f"{label}:selector.{selector_key}")
            for option_key in selector_spec.get("options", {}):
                _assert_hassfest_key(
                    option_key, f"{label}:selector.{selector_key}.options.{option_key}"
                )

        for platform, entities in data.get("entity", {}).items():
            _assert_hassfest_key(platform, f"{label}:entity.{platform}")
            for entity_key, entity_spec in entities.items():
                _assert_hassfest_key(
                    entity_key, f"{label}:entity.{platform}.{entity_key}"
                )
                for state_key in entity_spec.get("state", {}):
                    _assert_hassfest_key(
                        state_key,
                        f"{label}:entity.{platform}.{entity_key}.state.{state_key}",
                    )

        for service_key, service_spec in data.get("services", {}).items():
            _assert_hassfest_key(service_key, f"{label}:services.{service_key}")
            for field_key in service_spec.get("fields", {}):
                _assert_hassfest_key(
                    field_key, f"{label}:services.{service_key}.fields.{field_key}"
                )

        for exc_key in data.get("exceptions", {}):
            _assert_hassfest_key(exc_key, f"{label}:exceptions.{exc_key}")

        for issue_key in data.get("issues", {}):
            _assert_hassfest_key(issue_key, f"{label}:issues.{issue_key}")

    icons = _load_json(ICONS_PATH)
    for platform, entities in icons.get("entity", {}).items():
        _assert_hassfest_key(platform, f"icons.json:entity.{platform}")
        for entity_key, entity_spec in entities.items():
            _assert_hassfest_key(
                entity_key, f"icons.json:entity.{platform}.{entity_key}"
            )
            for state_key in entity_spec.get("state", {}):
                _assert_hassfest_key(
                    state_key,
                    f"icons.json:entity.{platform}.{entity_key}.state.{state_key}",
                )
    for service_key in icons.get("services", {}):
        _assert_hassfest_key(service_key, f"icons.json:services.{service_key}")
