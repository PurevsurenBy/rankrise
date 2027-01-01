import pytest

from rankrise.quests.domain.catalog import ACTIVE_TASKS, CATALOG, EQUIPMENT, parse_catalog

WALK = '[walk]\nid = 2\nname = "Walk"\nstat = "vitality"\ntarget = 20\nstep = 5\n'

BIKE = '[equipment.bike]\nid = 0\nname = "Bike"\n'

# Add new tasks and equipment here once they are released.
RELEASED = {
    "push_ups": 0,
    "squats": 1,
    "walk": 2,
    "water": 3,
    "reading": 5,
    "deep_work": 6,
    "meditation": 8,
    "sit_ups": 10,
    "lunges": 11,
    "plank": 12,
    "running": 13,
    "stretching": 14,
    "study": 15,
    "breathing": 16,
    "dumbbell_curls": 17,
    "dumbbell_rows": 18,
    "dumbbell_press": 19,
    "kettlebell_swings": 20,
    "pull_ups": 21,
    "dead_hang": 22,
    "band_rows": 23,
    "band_pull_aparts": 24,
    "jump_rope": 25,
    "cycling": 26,
}
RELEASED_EQUIPMENT = {
    "dumbbells": 0,
    "kettlebell": 1,
    "pull_up_bar": 2,
    "resistance_band": 3,
    "jump_rope": 4,
    "bike": 5,
}


def test_released_tasks_keep_their_key_and_id() -> None:
    """Old records and buttons refer to them. Retire a task instead of deleting it."""
    ids = {task.key: task.id for task in CATALOG}
    assert ids | RELEASED == ids
    assert not {4, 7, 9} & set(ids.values())  # removed tasks had these
    equipment = {item.key: item.id for item in EQUIPMENT}
    assert equipment | RELEASED_EQUIPMENT == equipment


def test_all_equipment_is_good_for_something() -> None:
    assert {task.equipment for task in ACTIVE_TASKS} == {None, *(item.key for item in EQUIPMENT)}


def test_retired_tasks_are_no_longer_given_out() -> None:
    [walk], _ = parse_catalog(WALK + "retired = true")
    assert walk.retired
    assert not any(task.retired for task in ACTIVE_TASKS)


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        (WALK + "goal = 3", "task walk: unknown field goal"),
        (WALK + 'ceiling = "90"', "ceiling must be of type int"),
        (WALK + "penalty = true", "penalty must be of type int"),
        (WALK.replace("id = 2\n", ""), "missing id"),
        (WALK.replace("id = 2", "id = -1"), "id must be at least 0"),
        (WALK.replace("vitality", "luck"), "'luck' is not a valid Stat"),
        (WALK.replace("step = 5", "step = 0"), "step at least 1"),
        (WALK.replace("step = 5", "step = 3"), "multiples of step"),
        (WALK + "ceiling = 15", "ceiling must not be below target"),
        (WALK.replace("target = 20\n", ""), "missing target"),
        (WALK + WALK.replace("[walk]", "[run]"), "same id is used twice"),
        (WALK + 'equipment = "boat"', "task walk: unknown equipment boat"),
        (BIKE + "weight = 9", "equipment bike: unknown field weight"),
        (BIKE.replace("id = 0", "id = -1"), "id must be at least 0"),
    ],
)
def test_mistakes_in_the_file_are_refused(text: str, problem: str) -> None:
    with pytest.raises(ValueError, match=problem):
        parse_catalog(text)
