from pomodoro.app import _unique_name


def test_unique_name_keeps_free_name():
    assert _unique_name("Work", {"Study"}) == "Work"


def test_unique_name_numbers_duplicates():
    assert _unique_name("Work", {"Work", "Work 2"}) == "Work 3"


def test_unique_name_does_not_stack_numbers():
    assert _unique_name("Work 2", {"Work", "Work 2"}) == "Work 3"
