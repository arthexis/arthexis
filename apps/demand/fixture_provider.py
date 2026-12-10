"""Read-only bounded fixture snapshots, never a GitHub API client."""

from dataclasses import dataclass

from apps.configuration.codec import ConfigurationError

PROVIDER = "github-fixture-v1"
MAX_PAGE_SIZE = 50
MAX_PAGES = 8


@dataclass(frozen=True)
class Page:
    issues: tuple
    status: str = "ok"  # ok, rate_limited, unavailable, incomplete
    next_cursor: int | None = None


@dataclass(frozen=True)
class FixtureSource:
    repository_id: int
    name: str
    pages: tuple[Page, ...]

    def read(self, cursor):
        if type(self.pages) is not tuple or len(self.pages) > 128:
            raise ConfigurationError("Invalid fixture snapshot bounds.")
        if type(cursor) is not int or not 0 <= cursor < len(self.pages):
            return Page((), "incomplete")
        page = self.pages[cursor]
        if (
            type(page) is not Page or type(page.issues) is not tuple
            or len(page.issues) > MAX_PAGE_SIZE
            or page.status not in ("ok", "rate_limited", "unavailable", "incomplete")
        ):
            raise ConfigurationError("Invalid fixture page.")
        if page.next_cursor is not None and (
            type(page.next_cursor) is not int or page.next_cursor != cursor + 1
        ):
            raise ConfigurationError("Invalid fixture cursor.")
        if page.status == "ok" and page.next_cursor is None and cursor + 1 < len(self.pages):
            raise ConfigurationError("Premature fixture end of snapshot.")
        if page.status != "ok" and (page.issues or page.next_cursor is not None):
            raise ConfigurationError("Failed page cannot assert issue data.")
        return page
