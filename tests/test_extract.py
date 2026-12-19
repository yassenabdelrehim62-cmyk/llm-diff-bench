from llm_diff_bench.extract import extract_code


def test_no_code_block():
    assert extract_code("I can't help with that.") is None


def test_single_python_block():
    reply = "Sure:\n```python\ndef f():\n    return 1\n```\nDone."
    assert extract_code(reply) == "def f():\n    return 1\n"


def test_prefers_python_tagged_over_other_languages():
    reply = "```bash\npip install nothing-much-here-at-all\n```\n```python\nx = 1\n```"
    assert extract_code(reply) == "x = 1\n"


def test_prefers_longest_python_block_over_trailing_usage_example():
    reply = (
        "```python\nclass A:\n    def go(self):\n        return 42\n```\n"
        "Usage:\n```python\nA().go()\n```"
    )
    assert extract_code(reply).startswith("class A:")


def test_accepts_py_tag_and_untagged_blocks():
    assert extract_code("```py\ny = 2\n```") == "y = 2\n"
    assert extract_code("```\nz = 3\n```") == "z = 3\n"


def test_tag_with_trailing_info():
    assert extract_code("```python title=lru.py\nq = 4\n```") == "q = 4\n"


def test_unclosed_fence_is_used_when_nothing_else():
    assert extract_code("Here you go:\n```python\ndef f():\n    return 1\n") == "def f():\n    return 1\n"


def test_empty_unclosed_fence_is_no_code():
    assert extract_code("Sure!\n```python\n") is None
