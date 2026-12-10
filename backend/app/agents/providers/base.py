"""A provider's contract: a prompt in, validated structured output out.

A provider never returns raw text for a caller to parse itself — it takes
the Pydantic model the caller expects back, and returns `None` instead of
a half-parsed result when the response doesn't validate against it. A
provider failure or a schema mismatch is just "no result," the same as
any other missing agent input, never something retried blindly into
whatever text came back. See docs/decisions/0010-llm-provider-strategy.md.
"""

from dataclasses import dataclass
from typing import Protocol, TypeVar

from pydantic import BaseModel

# Only for `LLMProvider.complete`'s signature below, which needs the
# classic `TypeVar` spelling: a `Protocol` method's type parameter must
# still resolve to the same `ResponseModelT` other modules import and
# bind to their own call sites.
ResponseModelT = TypeVar("ResponseModelT", bound=BaseModel)


@dataclass
class StructuredResult[T: BaseModel]:
    data: T
    model: str
    input_tokens: int
    output_tokens: int
    latency_ms: int


class LLMProvider(Protocol):
    name: str

    def complete(
        self, prompt: str, *, response_model: type[ResponseModelT]
    ) -> StructuredResult[ResponseModelT] | None: ...
