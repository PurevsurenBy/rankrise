from importlib.metadata import PackageNotFoundError, version


def package_version() -> str:
    """Version of the installed rankrise package, or 0.0.0 when running from a bare checkout."""
    try:
        return version("rankrise")
    except PackageNotFoundError:
        return "0.0.0"
