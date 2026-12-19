import time

import pytest

from lru import LRUCache


def test_basic_get_put():
    c = LRUCache(2)
    assert c.put("a", 1) is None
    assert c.get("a") == 1
    assert c.get("missing") is None
    assert c.get("missing", "dflt") == "dflt"


def test_evicts_least_recently_used_and_reports_it():
    c = LRUCache(2)
    c.put("a", 1)
    c.put("b", 2)
    assert c.put("c", 3) == ("a", 1)
    assert "a" not in c
    assert c.keys() == ["b", "c"]


def test_get_refreshes_recency():
    c = LRUCache(2)
    c.put("a", 1)
    c.put("b", 2)
    c.get("a")
    assert c.put("c", 3) == ("b", 2)
    assert c.keys() == ["a", "c"]


def test_failed_get_does_not_change_order():
    c = LRUCache(2)
    c.put("a", 1)
    c.put("b", 2)
    c.get("zzz")
    assert c.keys() == ["a", "b"]


def test_update_refreshes_and_never_evicts():
    c = LRUCache(2)
    c.put("a", 1)
    c.put("b", 2)
    assert c.put("a", 10) is None
    assert len(c) == 2
    assert c.keys() == ["b", "a"]
    assert c.get("a") == 10
    assert c.put("c", 3) == ("b", 2)


def test_contains_does_not_touch_recency():
    c = LRUCache(2)
    c.put("a", 1)
    c.put("b", 2)
    assert "a" in c
    assert c.put("c", 3) == ("a", 1)


def test_none_values_are_real_entries():
    c = LRUCache(2)
    c.put("a", None)
    c.put("b", 2)
    assert c.get("a", "dflt") is None      # present, value None -> not the default
    assert c.keys() == ["b", "a"]          # and the get refreshed it
    assert c.put("c", 3) == ("b", 2)


def test_capacity_zero():
    c = LRUCache(0)
    assert c.put("a", 1) is None
    assert len(c) == 0
    assert "a" not in c
    assert c.get("a") is None
    assert c.keys() == []


def test_capacity_one():
    c = LRUCache(1)
    c.put("a", 1)
    assert c.put("b", 2) == ("a", 1)
    assert c.keys() == ["b"]


def test_len_and_keys_type():
    c = LRUCache(3)
    for k in "xyz":
        c.put(k, k.upper())
    assert len(c) == 3
    keys = c.keys()
    assert isinstance(keys, list) and keys == ["x", "y", "z"]


def test_capacity_is_read_only():
    c = LRUCache(5)
    assert c.capacity == 5
    with pytest.raises(AttributeError):
        c.capacity = 10


@pytest.mark.parametrize("bad", [True, False, 2.0, "3", None])
def test_capacity_type_errors(bad):
    with pytest.raises(TypeError):
        LRUCache(bad)


def test_negative_capacity():
    with pytest.raises(ValueError):
        LRUCache(-1)


def test_mixed_key_types():
    c = LRUCache(3)
    c.put(1, "int")
    c.put((1, 2), "tuple")
    c.put("1", "str")
    assert c.get(1) == "int" and c.get((1, 2)) == "tuple" and c.get("1") == "str"


def test_constant_time_operations():
    # 200k operations on a 50k cache; a list-based O(n) cache takes far longer.
    c = LRUCache(50_000)
    start = time.perf_counter()
    for i in range(100_000):
        c.put(i, i)
        c.get(i - 25_000)
    elapsed = time.perf_counter() - start
    assert len(c) == 50_000
    assert elapsed < 5.0
