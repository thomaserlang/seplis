from collections import OrderedDict
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal

import pydantic_core
import pytest
from pydantic import BaseModel

from seplis.utils.jsonutils import (
    json_dumps,
    json_dumps_bytes,
    json_loads,
    json_to_python,
)


@dataclass(slots=True)
class SampleDataclass:
    name: str
    count: int


class SampleModel(BaseModel):
    id: int
    created_at: datetime


def test_json_dumps_and_loads_types() -> None:
    payload = {
        'dc': SampleDataclass(name='test', count=2),
        'model': SampleModel(id=1, created_at=datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)),
        'date': date(2026, 1, 2),
        'set': {'only'},
        'decimal': Decimal('12.34'),
        'ordered': OrderedDict([('a', 1), ('b', 2)]),
    }

    encoded = json_dumps(payload)
    encoded_bytes = json_dumps_bytes(payload)
    assert isinstance(encoded, str)
    assert isinstance(encoded_bytes, bytes)
    assert encoded_bytes == encoded.encode('utf-8')

    expected = {
        'dc': {'name': 'test', 'count': 2},
        'model': {'id': 1, 'created_at': '2026-01-02T03:04:05Z'},
        'date': '2026-01-02',
        'set': ['only'],
        'decimal': '12.34',
        'ordered': {'a': 1, 'b': 2},
    }
    assert json_loads(encoded) == expected
    assert json_loads(encoded_bytes) == expected
    assert json_loads(encoded_bytes, cache_strings='keys') == expected
    assert json_to_python(payload) == expected


def test_json_dumps_unserializable_raises() -> None:
    class Unknown:
        pass

    with pytest.raises(pydantic_core.PydanticSerializationError):
        json_dumps(Unknown())
