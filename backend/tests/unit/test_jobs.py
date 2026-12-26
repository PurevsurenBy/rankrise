from rankrise import bootstrap
from rankrise.platform.config import get_settings
from rankrise.platform.jobs import create_job_app, libpq_conninfo


def test_conninfo_drops_the_sqlalchemy_driver_suffix() -> None:
    assert (
        libpq_conninfo("postgresql+psycopg://rankrise:p%40ss@db:5432/rankrise")
        == "postgresql://rankrise:p%40ss@db:5432/rankrise"
    )


def test_each_job_app_registers_tasks_under_their_namespace() -> None:
    from rankrise.platform import heartbeat

    for _ in range(2):  # a second app must not see "platform:platform:heartbeat"
        app = create_job_app(
            "postgresql+psycopg://u:p@localhost/x", {"platform": heartbeat.build_blueprint()}
        )
        assert "platform:heartbeat" in app.tasks


def test_the_worker_schedules_every_periodic_job() -> None:
    app = bootstrap.job_app(get_settings())
    schedule = {task.task.name: task.cron for task in app.periodic_registry.periodic_tasks.values()}
    assert schedule == {
        "platform:heartbeat": "*/5 * * * *",
        "backup:nightly": "0 3 * * *",
        "chat:purge_processed_updates": "30 3 * * *",
        "identity:purge_deletion_tombstones": "45 3 * * *",
        "quests:close_days": "1,16,31,46 * * * *",
        "reminders:penalties": "2,17,32,47 * * * *",
    }
