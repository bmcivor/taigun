import datetime
from typing import Dict, List, Tuple, Union

import frontmatter

from taigun.exceptions import ParseError
from taigun.models import Epic, Issue, Milestone, Story, Task


class FrontmatterParser:
    """Parses YAML frontmatter from a markdown ticket file.

    Validates required fields, rejects unknown keys, and constructs a
    partially populated ticket dataclass with body fields left empty.
    """

    KNOWN_KEYS = {
        "type",
        "project",
        "epic",
        "color",
        "assignee",
        "milestone",
        "tags",
        "status",
        "parent",
        "issue_type",
        "severity",
        "priority",
        "estimated_start",
        "estimated_finish",
        "closed",
    }

    TICKET_TYPES = {"story", "issue", "task", "epic", "milestone"}

    def parse(self, text: str) -> Tuple[Dict, str]:
        """Split a markdown string into frontmatter fields and body text.

        Args:
            text: Raw markdown file content.

        Returns:
            A tuple of (metadata dict, body string).

        Raises:
            ParseError: If required fields are missing or unknown keys are present.
        """
        post = frontmatter.loads(text)
        metadata = dict(post.metadata)
        body = post.content

        unknown = set(metadata.keys()) - self.KNOWN_KEYS
        if unknown:
            raise ParseError(
                f"Unknown frontmatter fields: {', '.join(sorted(unknown))}"
            )

        for required in ("type", "project"):
            if required not in metadata:
                raise ParseError(f"Missing required frontmatter field: '{required}'")

        ticket_type = metadata["type"]
        if ticket_type not in self.TICKET_TYPES:
            raise ParseError(
                f"Invalid ticket type '{ticket_type}'."
                f" Must be one of: {', '.join(sorted(self.TICKET_TYPES))}"
            )

        if "color" in metadata and ticket_type != "epic":
            raise ParseError("The 'color' field is only supported on epic tickets.")

        if "tags" in metadata:
            metadata["tags"] = self._parse_tags(metadata["tags"])

        return metadata, body

    def build_partial(
        self, metadata: dict
    ) -> Union[Story, Issue, Task, Epic, Milestone]:
        """Construct a partial ticket dataclass from frontmatter metadata.

        Body fields (subject, description) are left at their defaults.

        Args:
            metadata: Parsed frontmatter dict.

        Returns:
            A partially populated Story, Issue, Task, Epic, or Milestone dataclass.

        Raises:
            ParseError: If required milestone fields are missing or of the wrong type.
        """
        ticket_type = metadata["type"]

        if ticket_type == "milestone":
            for required in ("estimated_start", "estimated_finish"):
                if required not in metadata:
                    raise ParseError(
                        f"Milestone missing required frontmatter field: '{required}'"
                    )

            return Milestone(
                project=metadata["project"],
                subject="",
                estimated_start=_as_date(
                    metadata["estimated_start"], "estimated_start"
                ),
                estimated_finish=_as_date(
                    metadata["estimated_finish"], "estimated_finish"
                ),
                closed=bool(metadata.get("closed", False)),
                assignee=metadata.get("assignee"),
            )

        common = {
            "project": metadata["project"],
            "subject": "",
            "assignee": metadata.get("assignee"),
            "milestone": metadata.get("milestone"),
            "tags": metadata.get("tags", []),
            "status": metadata.get("status"),
        }

        match ticket_type:
            case "story":
                return Story(
                    **common,
                    epic=metadata.get("epic"),
                    priority=metadata.get("priority"),
                )
            case "issue":
                return Issue(
                    **common,
                    issue_type=metadata.get("issue_type"),
                    severity=metadata.get("severity"),
                    priority=metadata.get("priority"),
                )
            case "task":
                return Task(
                    **common,
                    parent=metadata.get("parent"),
                    epic=metadata.get("epic"),
                )
            case "epic":
                return Epic(
                    project=metadata["project"],
                    subject="",
                    assignee=metadata.get("assignee"),
                    tags=metadata.get("tags", []),
                    status=metadata.get("status"),
                    color=metadata.get("color"),
                )
            case _:
                raise ParseError(f"Invalid ticket type '{ticket_type}'")

    def _parse_tags(self, value) -> List[str]:
        """Parse tags from either a comma-separated string or a list.

        Args:
            value: Either a string like "backend, auth" or a list like ["backend", "auth"].

        Returns:
            List of stripped tag strings.
        """
        if isinstance(value, list):
            return [str(t).strip() for t in value]

        return [t.strip() for t in str(value).split(",") if t.strip()]


def _as_date(value, field_name: str) -> datetime.date:
    """Coerce a frontmatter value to a datetime.date.

    YAML parses `2026-08-01` as a native date, but a quoted or otherwise
    stringy value comes through as a string that needs parsing.
    """
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    try:
        return datetime.date.fromisoformat(str(value))
    except ValueError as e:
        raise ParseError(f"Invalid date for '{field_name}': {value!r} ({e})") from e
