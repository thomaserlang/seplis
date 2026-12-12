from typing import Any

from pydantic_core import from_json, to_json, to_jsonable_python

json_dumps_bytes = to_json
json_loads = from_json
json_to_python = to_jsonable_python


def json_dumps(obj: Any) -> str:
    return to_json(obj).decode()
