"""The System voice: short, structured, impersonal. Original wording."""

from dataclasses import dataclass

HEADER = "▣ RANKRISE // SYSTEM"


@dataclass(frozen=True, slots=True)
class BuildInfo:
    version: str
    commit: str

    def line(self) -> str:
        return f"build {self.version} ({self.commit[:7]})"


def system_online(name: str, build: BuildInfo) -> str:
    """Reply to the admin's /start while there is no player record yet."""
    return "\n".join(
        [
            HEADER,
            f"Signal acquired. Welcome, {name}.",
            "The System is online. Registration is not yet available.",
            build.line(),
        ]
    )
