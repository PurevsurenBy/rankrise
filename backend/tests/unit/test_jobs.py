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
