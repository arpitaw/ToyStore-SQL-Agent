import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

QueryType = Literal[
    "SELECT_SIMPLE", "SELECT_AGGREGATE", "SELECT_JOIN", "SELECT_TEMPORAL"
]

DEFAULT_PATH = Path(__file__).resolve().parent.parent / "prompts" / "few_shot.json"
MIN_EXAMPLES = 30


class FewShotExample(BaseModel):
    id: int
    query_type: QueryType
    question: str = Field(min_length=3)
    sql: str = Field(min_length=6)


class FewShotFile(BaseModel):
    dialect: str
    examples: list[FewShotExample]


def load_examples(path: Path = DEFAULT_PATH) -> list[FewShotExample]:
    """Load and validate the few-shot library. Fails loudly on bad data."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    parsed = FewShotFile.model_validate(raw)

    ids = [e.id for e in parsed.examples]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate example ids in few_shot.json")
    if len(parsed.examples) < MIN_EXAMPLES:
        raise ValueError(
            f"Need at least {MIN_EXAMPLES} examples, found {len(parsed.examples)}"
        )
    return parsed.examples
