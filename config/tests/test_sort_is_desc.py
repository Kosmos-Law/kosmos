from config.helpers import sort_is_desc


def test_sort_is_desc():
    assert sort_is_desc("-date") is True
    assert sort_is_desc("date") is False
    assert sort_is_desc("") is False
    assert sort_is_desc(None) is False
    assert sort_is_desc(["-created_at"]) is True
    assert sort_is_desc(["name", "-id"]) is False
    assert sort_is_desc([]) is False
