"""Custom column types and helpers shared by the models."""

from enum import StrEnum
from typing import Any

from pydantic import TypeAdapter
from sqlalchemy import CheckConstraint, Dialect
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.types import TypeDecorator


class PydanticJSONB(TypeDecorator[Any]):
    """A JSONB column whose contents must match a Pydantic type.

    - On write, the value is validated and converted to plain JSON. Invalid data raises
      a pydantic.ValidationError before anything reaches Postgres.
    - On read, the JSON is parsed back into the Pydantic type, so code gets typed objects
      (job_extraction.comp.currency), not raw dicts.

    If a schema changes incompatibly, existing rows must be migrated too, or reads fail.
    That's deliberate: it surfaces stale data instead of hiding it.

    Usage: mapped_column(PydanticJSONB(Compensation)), PydanticJSONB(list[JobLocation]), ...
    """

    impl = JSONB
    cache_ok = True

    def __init__(self, pydantic_type: Any) -> None:
        super().__init__()
        self.pydantic_type = pydantic_type
        self._adapter: TypeAdapter[Any] = TypeAdapter(pydantic_type)

    def process_bind_param(self, value: Any, dialect: Dialect) -> Any:
        if value is None:
            return None
        return self._adapter.dump_python(self._adapter.validate_python(value), mode="json")

    def process_result_value(self, value: Any, dialect: Dialect) -> Any:
        if value is None:
            return None
        return self._adapter.validate_python(value)


def enum_check(column: str, enum: type[StrEnum], *, nullable: bool = False) -> CheckConstraint:
    """A CHECK constraint that only allows the enum's values in `column`.

    Text + CHECK instead of a native Postgres ENUM type, because adding a value to a
    native enum needs a special migration, while changing a CHECK is an ordinary one.
    """
    values = ", ".join(f"'{member.value}'" for member in enum)
    condition = f"{column} IN ({values})"
    if nullable:
        condition = f"{column} IS NULL OR {condition}"
    return CheckConstraint(condition, name=f"{column}_valid")
