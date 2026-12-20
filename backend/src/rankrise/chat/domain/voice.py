"""The System voice: short, structured, impersonal. Original wording."""

from dataclasses import dataclass

HEADER = "▣ RANKRISE // SYSTEM"


@dataclass(frozen=True, slots=True)
class BuildInfo:
    version: str
    commit: str

    def line(self) -> str:
        return f"build {self.version} ({self.commit[:7]})"


def welcome_new(name: str, build: BuildInfo) -> str:
    return "\n".join(
        [
            HEADER,
            f"Signal acquired. Player registered: {name}.",
            "Further instructions will follow.",
            build.line(),
        ]
    )


def welcome_back(name: str, build: BuildInfo) -> str:
    return "\n".join(
        [
            HEADER,
            f"Signal reacquired. Welcome back, {name}.",
            "Further instructions will follow.",
            build.line(),
        ]
    )
