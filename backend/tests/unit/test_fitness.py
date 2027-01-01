from rankrise.quests.domain.catalog import ACTIVE_TASKS, CATALOG
from rankrise.quests.domain.fitness import Fitness, FitnessLevel, personal_targets

LOW, MEDIUM, HIGH = FitnessLevel
USUAL = {task.key: task.target for task in CATALOG}


def test_without_an_answer_or_in_the_middle_targets_are_the_usual_ones() -> None:
    assert personal_targets(CATALOG, None) == USUAL
    assert personal_targets(CATALOG, Fitness(MEDIUM, MEDIUM)) == USUAL


def test_strength_and_endurance_count_for_their_own_exercises() -> None:
    targets = personal_targets(CATALOG, Fitness(LOW, HIGH))
    picked = ("push_ups", "pull_ups", "plank", "running", "walk", "water", "reading")
    assert [targets[key] for key in picked] == [10, 3, 15, 15, 30, 6, 15]
    targets = personal_targets(CATALOG, Fitness(HIGH, LOW))
    assert [targets[key] for key in picked] == [30, 8, 45, 5, 10, 6, 15]


def test_only_exercise_changes_and_always_in_the_right_direction() -> None:
    easier = personal_targets(ACTIVE_TASKS, Fitness(LOW, LOW))
    harder = personal_targets(ACTIVE_TASKS, Fitness(HIGH, HIGH))
    for task in ACTIVE_TASKS:
        if task.physical:
            assert 0 < easier[task.key] < task.target < harder[task.key]
            assert easier[task.key] % task.step == harder[task.key] % task.step == 0
            assert harder[task.key] <= (task.ceiling or harder[task.key])
        else:
            assert easier[task.key] == task.target == harder[task.key]
