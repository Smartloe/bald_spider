"""bald_spider.utils.project 行为测试。"""

import asyncio
import os
import sys
from types import SimpleNamespace

import pytest

from bald_spider.settings.settings_manager import SettingsManager
from bald_spider.utils import project as project_utils
from bald_spider.utils.project import (
    _get_closest,
    _init_env,
    common_call,
    get_settings,
    load_class,
    merge_settings,
)


def test_common_call_runs_sync_function():
    def add(a, b):
        return a + b

    assert asyncio.run(common_call(add, 1, b=2)) == 3


def test_common_call_awaits_coroutine_function():
    async def add(a, b):
        return a + b

    assert asyncio.run(common_call(add, 3, b=4)) == 7


def test_load_class_resolves_string_path():
    loaded = load_class("bald_spider.settings.settings_manager.SettingsManager")

    assert loaded is SettingsManager


def test_load_class_returns_callable_object_unchanged():
    def factory():
        return "built"

    assert load_class(factory) is factory

    class MyClass:
        pass

    assert load_class(MyClass) is MyClass


def test_load_class_rejects_non_string_non_callable():
    with pytest.raises(TypeError, match="excepted string or object"):
        load_class(123)


def test_load_class_missing_attribute_raises_name_error():
    with pytest.raises(NameError, match="doesn't define any object named"):
        load_class("bald_spider.settings.settings_manager.NoSuchSetting")


def test_load_class_missing_module_raises_module_not_found():
    with pytest.raises(ModuleNotFoundError):
        load_class("definitely_not_a_real_package.module.Thing")


def test_merge_settings_updates_from_custom_settings():
    settings = SettingsManager()
    spider = SimpleNamespace(custom_settings={"CONCURRENCY": 2, "NEW_KEY": "value"})

    merge_settings(spider, settings)

    assert settings["CONCURRENCY"] == 2
    assert settings["NEW_KEY"] == "value"


def test_merge_settings_without_custom_settings_is_noop():
    settings = SettingsManager()
    before = dict(settings.attributes)
    spider = SimpleNamespace()

    merge_settings(spider, settings)

    assert settings.attributes == before


def test_get_closest_returns_absolute_path(tmp_path):
    result = _get_closest(str(tmp_path))

    assert result == str(tmp_path.resolve())
    assert os.path.isabs(result)
    assert isinstance(result, str)


def test_init_env_appends_parent_of_cwd_to_sys_path(tmp_path, monkeypatch):
    # 用副本替换 sys.path，避免 _init_env 的 append 污染其他测试。
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.chdir(tmp_path)

    _init_env()

    assert str(tmp_path.parent) in sys.path


def test_get_settings_imports_settings_module(tmp_path, monkeypatch):
    module_name = "bs_unique_project_settings_for_tests"
    (tmp_path / f"{module_name}.py").write_text(
        'UPPER_VALUE = "loaded"\nlower_value = "ignored"\n',
        encoding="utf-8",
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.delitem(sys.modules, module_name, raising=False)

    try:
        settings = get_settings(module_name)
    finally:
        sys.modules.pop(module_name, None)

    assert settings["UPPER_VALUE"] == "loaded"
    assert "lower_value" not in settings
    # get_settings 同时加载默认配置。
    assert settings["CONCURRENCY"] >= 1


def test_get_settings_returns_settings_manager_instance(tmp_path, monkeypatch):
    module_name = "bs_unique_empty_settings_for_tests"
    (tmp_path / f"{module_name}.py").write_text("", encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.delitem(sys.modules, module_name, raising=False)

    try:
        settings = get_settings(module_name)
    finally:
        sys.modules.pop(module_name, None)

    assert isinstance(settings, SettingsManager)
    assert settings["LOG_LEVEL"] == "INFO"


def test_public_module_exports_expected_helpers():
    assert project_utils.common_call is common_call
    assert project_utils.load_class is load_class
    assert project_utils.merge_settings is merge_settings
