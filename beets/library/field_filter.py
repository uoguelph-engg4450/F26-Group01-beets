"""Validate and resolve an optional selection of writable metadata fields."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable


class FieldFilter:
    """Resolve exclusions against a snapshot of registered writable fields."""

    def __init__(self, writable_fields: Iterable[str]) -> None:
        self.writable_fields = frozenset(writable_fields)

    def resolve(
        self,
        fields: Iterable[str] | None = None,
        exclude_fields: Iterable[str] | None = None,
    ) -> frozenset[str] | None:
        """Return permitted fields, or ``None`` for an unrestricted write.

        An empty result means write nothing. Validate both lists before
        applying exclusions, so exclusions cannot hide invalid inclusions.
        """
        if fields is None and exclude_fields is None:
            return None

        included = self.writable_fields if fields is None else frozenset(fields)
        excluded = frozenset(exclude_fields or ())
        invalid = (included | excluded) - self.writable_fields
        if invalid:
            raise ValueError(
                "Unknown or non-writable metadata fields: "
                + ", ".join(sorted(invalid))
            )
        return included - excluded
