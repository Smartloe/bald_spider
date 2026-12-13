"""SettingsManager 行为测试。"""

import pytest

from bald_spider.settings import default_settings
from bald_spider.settings.settings_manager import SettingsManager


def test_default_settings_are_loaded():
    settings = SettingsManager()

    assert settings["CONCURRENCY"] == default_settings.CONCURRENCY
    assert settings["RETRY_HTTP_CODES"] == default_settings.RETRY_HTTP_CODES
    assert settings["LOG_LEVEL"] == "INFO"


def test_mutable_defaults_are_isolated_between_managers(monkeypatch):
    monkeypatch.setattr(default_settings, "MIDDLEWARES", [])
    monkeypatch.setattr(default_settings, "DEFAULT_HEADERS", {})
    settings = SettingsManager()
    settings["MIDDLEWARES"].append("custom.Middleware")
    settings.getdict("DEFAULT_HEADERS")["X-Test"] = "custom"

    other = SettingsManager()
    assert other["MIDDLEWARES"] == []
    assert other["DEFAULT_HEADERS"] == {}
    assert default_settings.MIDDLEWARES == []
    assert default_settings.DEFAULT_HEADERS == {}


def test_user_values_override_defaults():
    settings = SettingsManager({"CONCURRENCY": 4, "LOG_LEVEL": "DEBUG"})

    assert settings["CONCURRENCY"] == 4
    assert settings["LOG_LEVEL"] == "DEBUG"
    assert settings["REQUEST_TIMEOUT"] == default_settings.REQUEST_TIMEOUT


def test_getitem_missing_key_returns_none():
    # 现有行为：缺失键返回 None 而不是抛 KeyError。
    settings = SettingsManager()

    assert settings["DOES_NOT_EXIST"] is None


def test_get_returns_value_or_default():
    settings = SettingsManager({"VALUE": 0})
    settings.set("NONE_VALUE", None)

    assert settings.get("VALUE", 123) == 0
    assert settings.get("NONE_VALUE", "fallback") == "fallback"
    assert settings.get("MISSING", "fallback") == "fallback"
    assert settings.get("MISSING") is None


def test_getint_conversions_and_defaults():
    settings = SettingsManager({"PORT": "8080", "EMPTY": None})

    assert settings.getint("PORT") == 8080
    assert settings.getint("CONCURRENCY", 99) == 16
    assert settings.getint("MISSING", 7) == 7
    assert settings.getint("EMPTY", 3) == 3
    assert settings.getint("MISSING", None) is None
    with pytest.raises(ValueError):
        settings.getint("LOG_LEVEL")


def test_getfloat_conversions_and_defaults():
    settings = SettingsManager({"RATIO": "1.5", "COUNT": 3, "EMPTY": None})

    assert settings.getfloat("RATIO") == 1.5
    assert settings.getfloat("COUNT") == 3.0
    assert isinstance(settings.getfloat("COUNT"), float)
    assert settings.getfloat("MISSING", 2.5) == 2.5
    assert settings.getfloat("EMPTY", 4.5) == 4.5
    assert settings.getfloat("MISSING", None) is None
    with pytest.raises(ValueError):
        settings.getfloat("LOG_LEVEL")


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (True, True),
        (False, False),
        ("true", True),
        ("TRUE", True),
        ("yes", True),
        ("on", True),
        ("1", True),
        (1, True),
        ("false", False),
        ("FALSE", False),
        ("no", False),
        ("off", False),
        ("0", False),
        (0, False),
    ],
)
def test_getbool_supported_values(value, expected):
    settings = SettingsManager({"FLAG": value})

    assert settings.getbool("FLAG") is expected


def test_getbool_defaults_and_invalid_values():
    settings = SettingsManager({"FLAG": None})

    assert settings.getbool("MISSING", True) is True
    assert settings.getbool("MISSING") is False
    assert settings.getbool("FLAG", True) is True
    assert settings.getbool("MISSING", None) is None
    with pytest.raises(ValueError, match="Invalid boolean value"):
        settings.getbool("LOG_LEVEL")


def test_getlist_handles_strings_lists_scalars_and_none():
    settings = SettingsManager(
        {
            "CSV": "a, b ,, c",
            "AS_LIST": ["x", "y"],
            "AS_TUPLE": ("x", "y"),
            "SCALAR": 5,
            "NONE_VALUE": None,
        }
    )

    assert settings.getlist("CSV") == ["a", "b", "c"]
    assert settings.getlist("AS_LIST") == ["x", "y"]
    assert settings.getlist("AS_TUPLE") == ["x", "y"]
    assert settings.getlist("SCALAR") == [5]
    assert settings.getlist("NONE_VALUE", ["default"]) == ["default"]
    assert settings.getlist("MISSING") == []
    assert settings.getlist("MISSING", ["default"]) == ["default"]
    assert settings.getlist("RETRY_HTTP_CODES") == default_settings.RETRY_HTTP_CODES


def test_getdict_handles_json_strings_and_mappings():
    settings = SettingsManager(
        {
            "JSON": '{"a": 1, "b": [2]}',
            "AS_DICT": {"x": 1},
            "PAIRS": [("a", 1), ("b", 2)],
        }
    )

    assert settings.getdict("JSON") == {"a": 1, "b": [2]}
    assert settings.getdict("AS_DICT") == {"x": 1}
    assert settings.getdict("PAIRS") == {"a": 1, "b": 2}


def test_getdict_invalid_json_raises_value_error():
    settings = SettingsManager({"BROKEN": "{not json"})

    with pytest.raises(ValueError, match="Invalid JSON string"):
        settings.getdict("BROKEN")


def test_getdict_unconvertible_value_falls_back_to_default():
    settings = SettingsManager({"NUMBER": 5, "NONE_VALUE": None})

    assert settings.getdict("NUMBER", {"default": True}) == {"default": True}
    assert settings.getdict("NONE_VALUE", {"default": True}) == {"default": True}
    assert settings.getdict("MISSING") == {}
    assert settings.getdict("MISSING", {"d": 1}) == {"d": 1}


def test_set_settings_accepts_module_object():
    settings = SettingsManager()
    settings.set_settings(default_settings)

    assert settings["USER_AGENT"] == ""
    assert settings["STATS_DUMP"] is True


def test_set_settings_accepts_module_name():
    settings = SettingsManager()
    settings.set_settings("bald_spider.settings.default_settings")

    assert settings["MAX_RETRY_TIMES"] == default_settings.MAX_RETRY_TIMES


def test_set_settings_only_loads_uppercase_names():
    class FakeModule:
        UPPER_VALUE = 1
        lower_value = 2

    settings = SettingsManager()
    settings.set_settings(FakeModule)

    assert settings["UPPER_VALUE"] == 1
    assert "lower_value" not in settings


def test_update_values_rejects_non_mapping():
    settings = SettingsManager()

    with pytest.raises(TypeError, match="Expected dict-like object"):
        settings.update_values([("A", 1)])


def test_update_values_none_is_noop():
    settings = SettingsManager()
    before = len(settings)

    settings.update_values(None)

    assert len(settings) == before


def test_update_values_accepts_mapping_like_object():
    class MappingLike:
        def items(self):
            return [("CUSTOM_KEY", "custom")]

    settings = SettingsManager()
    settings.update_values(MappingLike())

    assert settings["CUSTOM_KEY"] == "custom"


def test_setitem_set_delete_and_delitem():
    settings = SettingsManager()

    settings["A"] = 1
    settings.set("B", 2)
    assert settings["A"] == 1
    assert settings["B"] == 2

    settings.delete("A")
    assert "A" not in settings
    del settings["B"]
    assert "B" not in settings
    with pytest.raises(KeyError):
        settings.delete("MISSING")


def test_copy_is_deep():
    settings = SettingsManager({"NESTED": {"items": [1]}})
    copied = settings.copy()

    assert copied is not settings
    assert copied["NESTED"] == settings["NESTED"]
    assert copied["NESTED"] is not settings["NESTED"]

    copied["NESTED"]["items"].append(2)
    copied.set("ONLY_IN_COPY", True)

    assert settings["NESTED"]["items"] == [1]
    assert "ONLY_IN_COPY" not in settings


def test_contains_iter_and_len():
    settings = SettingsManager({"ONLY_KEY": 1})
    settings.attributes = {"ONLY_KEY": 1}

    assert "ONLY_KEY" in settings
    assert "MISSING" not in settings
    assert list(iter(settings)) == ["ONLY_KEY"]
    assert len(settings) == 1


def test_str_and_repr_include_values():
    settings = SettingsManager({"ONLY_KEY": 1})
    settings.attributes = {"ONLY_KEY": 1}

    assert str(settings) == "<Settings values = {'ONLY_KEY': 1}>"
    assert repr(settings) == str(settings)


def test_mapping_protocol_keys_and_values():
    settings = SettingsManager({"ONLY_KEY": 1})
    settings.attributes = {"ONLY_KEY": 1}

    assert list(settings.keys()) == ["ONLY_KEY"]
    assert list(settings.values()) == [1]
    assert settings.get("ONLY_KEY") == 1
