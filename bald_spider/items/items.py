from collections.abc import MutableMapping
from copy import deepcopy
from pprint import pformat

from bald_spider.exceptions import ItemAttribuError, ItemInError
from bald_spider.items import Field, ItemMeta


class Item(MutableMapping, metaclass=ItemMeta):

    FIELDS: dict

    def __init__(self, *args, **kwargs) -> None:
        self._values: dict = {}
        if args:
            raise ItemInError(f"{self.__class__.__name__} : position args is not suppored,use keywords args.")
        if kwargs:
            for key, value in kwargs.items():
                self[key] = value

    def __setitem__(self, key, value):
        if key in self.FIELDS:
            self._values[key] = value
        else:
            raise KeyError(f"{self.__class__.__name__} does not support field: {key}")

    def __repr__(self) -> str:
        return pformat(dict(self))

    def __getitem__(self, key):
        return self._values[key]

    def __delitem__(self, key):
        del self._values[key]

    def __setattr__(self, key, value):
        # 允许设置内部属性：以 _ 开头的，或者特定的内部属性
        if key.startswith("_") or key in ["values"]:
            super().__setattr__(key, value)
        else:
            raise AttributeError(f"use item[{key!r}]={value!r} to set field value.")

    def __getattr__(self, item):
        # ItemMeta 已把 Field 从类属性中移除，字段名的属性访问会落到这里。
        # 不拦截 __getattribute__：字段若与 keys / items 等映射方法同名，拦截会让 dict(item) 失效。
        if item in type(self).FIELDS:
            raise ItemAttribuError(f"use item[{item!r}] to get field value.")
        raise AttributeError(
            f"{self.__class__.__name__} does not support field: {item}."
            f"please add the `{item}` field to the {self.__class__.__name__},"
            f"and use item `{item!r}` to get field value!"
        )

    __str__ = __repr__

    def __iter__(self):
        return iter(self._values)

    def __len__(self):
        return len(self._values)

    def to_dict(self):
        return dict(self)

    def copy(self):
        return deepcopy(self)


if __name__ == "__main__":

    class TestItem(Item):
        url = Field()
        title = Field()

    test_item = TestItem("www.baidu.com")
    # test_item["url"] = "www.baidu.com"
    print(test_item["url"])
