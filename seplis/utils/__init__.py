import codecs
import io
import mimetypes
import os
import secrets
import uuid
from collections.abc import Iterable, Iterator, Mapping, MutableMapping, Sequence
from collections.abc import Set as AbstractSet
from datetime import datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Dialect

from . import sqlalchemy as sqlalchemy
from .datetime_now_util import datetime_now as datetime_now
from .jsonutils import json_dumps as json_dumps
from .jsonutils import json_dumps_bytes as json_dumps_bytes
from .jsonutils import json_loads as json_loads
from .jsonutils import json_to_python as json_to_python


def random_key(nbytes: int = 16) -> str:
    return secrets.token_hex(nbytes)


def parse_link_header(link_header: str) -> dict[str, str]:
    """
    Parses a Link header into a dict according to:
    http://tools.ietf.org/html/rfc5988#page-6.

    Example:

        <https://api.example.com/1/users?page=2&per_page=1>; rel="next",
        <https://api.example.com/1/users?page=3&per_page=1>; rel="last"

    Turns into:

        {
            'next': 'https://api.example.com/1/users?page=2&per_page=1',
            'last': 'https://api.example.com/1/users?page=3&per_page=1'
        }

    :param link_header: str
    :returns: dict
    """
    links = link_header.split(',')
    parsed_links = {}
    for link in links:
        segments = link.split(';')
        if len(segments) < 2:
            continue
        link_part = segments.pop(0).strip()
        if not link_part.startswith('<') or not link_part.endswith('>'):
            continue
        link_part = link_part[1:-1]
        for segment in segments:
            rel = segment.strip().split('=')
            if len(rel) < 2 or rel[0] != 'rel':
                continue
            rel_value = rel[1]
            if rel_value.startswith('"') and rel_value.endswith('"'):
                rel_value = rel_value[1:-1]
            parsed_links[rel_value] = link_part
    return parsed_links


def flatten(d: Mapping[str, Any], parent_key: str = '', sep: str = '_') -> dict[str, Any]:
    items: list[tuple[str, Any]] = []
    for k, v in d.items():
        new_key = parent_key + sep + k if parent_key else k
        items.append((new_key, v))
    return dict(items)


def keys_to_remove(keys: Iterable[str], d: MutableMapping[str, Any]) -> None:
    """
    Removes one or more keys from a dict.

    :param keys: list of str
    :param d: dict
    """
    for key in keys:
        if key in d:
            del d[key]


# From http://stackoverflow.com/a/18888633
class MultipartFormdataEncoder:
    def __init__(self) -> None:
        self.boundary = uuid.uuid4().hex
        self.content_type = f'multipart/form-data; boundary={self.boundary}'

    @classmethod
    def u(cls, s: str | bytes) -> str:
        if isinstance(s, bytes):
            return s.decode('utf-8')
        return s

    def iter(
        self,
        fields: Sequence[tuple[str | bytes, str | bytes | int | float]],
        files: Sequence[tuple[str | bytes, str | bytes, bytes]],
    ) -> Iterator[tuple[bytes, int]]:
        """
        fields is a sequence of (name, value) elements for regular form fields.
        files is a sequence of (name, filename, file-type) elements for data to be
        uploaded as files
        Yield body's chunk as bytes
        """
        encoder = codecs.getencoder('utf-8')
        for key, value in fields:
            key = self.u(key)
            yield encoder(f'--{self.boundary}\r\n')
            yield encoder(
                self.u('Content-Disposition: form-data; name="{}"\r\n').format(key)
            )
            yield encoder('\r\n')
            if isinstance(value, int) or isinstance(value, float):
                value = str(value)
            yield encoder(self.u(value))
            yield encoder('\r\n')
        for key, filename, fd in files:
            key = self.u(key)
            filename = self.u(filename)
            yield encoder(f'--{self.boundary}\r\n')
            yield encoder(
                self.u(
                    'Content-Disposition: form-data; name="{}"; filename="{}"\r\n'
                ).format(key, filename)
            )
            yield encoder(
                'Content-Type: {}\r\n'.format(
                    mimetypes.guess_type(filename)[0] or 'application/octet-stream'
                )
            )
            yield encoder('\r\n')
            yield (fd, len(fd))
            yield encoder('\r\n')
        yield encoder(f'--{self.boundary}--\r\n')

    def encode(
        self,
        fields: Sequence[tuple[str | bytes, str | bytes | int | float]],
        files: Sequence[tuple[str | bytes, str | bytes, bytes]],
    ) -> tuple[str, bytes]:
        body = io.BytesIO()
        for chunk, _chunk_len in self.iter(fields, files):
            body.write(chunk)
        return self.content_type, body.getvalue()


def get_files(
    path: str, ext: str, skip: AbstractSet[str] | Sequence[str] | None = None
) -> list[str]:
    if skip is None:
        skip = []
    files = []
    for dirname, _dirnames, filenames in os.walk(path):
        for file_ in filenames:
            info = os.path.splitext(file_)
            if len(info) != 2:
                continue
            if info[1] != ext:
                continue
            if file_ in skip:
                continue
            files.append(os.path.join(dirname, file_))
    return files


class JSONEncodedDict(sa.TypeDecorator):
    impl = sa.Text

    def process_bind_param(self, value: Any, dialect: Dialect) -> str | None:
        if value is None:
            return None
        if isinstance(value, str):
            return value
        return json_dumps(value)

    def process_result_value(self, value: str | bytes | None, dialect: Dialect) -> Any:
        if not value:
            return None
        return json_loads(value)

    @classmethod
    def empty_list(cls) -> list[Any]:
        return []

    @classmethod
    def empty_dict(cls) -> dict[str, Any]:
        return {}


class YesNoBoolean(sa.TypeDecorator):
    true_str = 'Y'
    false_str = 'N'
    impl = sa.Enum(true_str, false_str)

    def process_bind_param(self, value: Any, dialect: Dialect) -> str:
        return self.true_str if value else self.false_str

    def process_result_value(self, value: str | None, dialect: Dialect) -> bool:
        return True if value == self.true_str else False


class dotdict(dict):
    def __getattr__(self, attr: str) -> Any:
        return self.get(attr)

    __setattr__ = dict.__setitem__

    __delattr__ = dict.__delitem__


def isoformat(dt: datetime) -> str:
    r = dt.isoformat()
    if isinstance(dt, datetime) and not dt.tzinfo:
        r += 'Z'
    return r


def row_to_dict(row: Any) -> dict[str, Any] | None:
    if not row:
        return None
    if isinstance(row, sa.engine.Row):
        return dict(row._mapping)

    ir = sa.inspect(row)
    if ir.expired:
        session = row.session
        if session:
            session.refresh(row)
    unloaded = ir.unloaded
    ignore = getattr(row, '__serialize_ignore__', None) or ()
    d: dict[str, Any] = {}
    for attr in ir.attrs:
        if attr.key.startswith('_') or attr.key in unloaded or attr.key in ignore:
            continue
        if hasattr(attr.value, 'serialize'):
            d[attr.key] = attr.value.serialize()
        elif hasattr(attr.value, 'to_dict'):
            d[attr.key] = attr.value.to_dict()
        else:
            d[attr.key] = attr.value
    return d


def _None_check_str(v: Any) -> str | None:
    """Converts 'None' to None.

    :param v: str
    :returns: str or None
    """
    if v == 'None':
        return None
    return v


def _None_check_int(v: Any) -> int | None:
    if v == 'None':
        return None
    return int(v)


def redis_sa_model_dict(
    rd: MutableMapping[str, Any], cls: Any
) -> MutableMapping[str, Any]:
    """Takes a dict returned from redis and
    converts values to the same type as specified
    in the model.

    :param rd: dict from redis
    :param cls: SQLAlchemy model class
    """
    types = {
        sa.Integer: _None_check_int,
        sa.DateTime: _None_check_str,
        sa.String: _None_check_str,
    }
    for key in rd:
        if key not in cls.__table__.columns:
            continue
        t = types.get(type(cls.__table__.columns[key].type))
        if t:
            rd[key] = t(rd[key])
    return rd


def calculate_weighted_rating(
    rating: float, votes: int, min_votes: int = 3000, mean_vote_global: float = 6.9
) -> float:
    """True Bayesian Estimate"""
    return (votes / (votes + min_votes)) * rating + (
        min_votes / (votes + min_votes)
    ) * mean_vote_global
