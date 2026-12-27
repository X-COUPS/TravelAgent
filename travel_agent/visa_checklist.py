"""Load a user-provided copy of a France-Visas Wizard checklist."""
from datetime import date
import json
from typing import TypedDict

from .visa_profile import build_profile, classify_url

MAX_FILE_BYTES = 64_000
MAX_TEXT_CHARS = 8_000


class VisaChecklist(TypedDict):
    source_url: str
    generated_on: str
    profile: dict
    text: str


class TravelContext(TypedDict):
    visa_checklist: VisaChecklist | None


def load_visa_checklist(path) -> VisaChecklist:
    with path.open('rb') as handle:
        raw = handle.read(MAX_FILE_BYTES + 1)
    if len(raw) > MAX_FILE_BYTES:
        raise ValueError('清单文件不能超过 64 KB。')
    try:
        data = json.loads(raw.decode('utf-8-sig'))
    except (UnicodeError, ValueError, RecursionError):
        raise ValueError('清单须为 UTF-8 JSON。') from None
    if not isinstance(data, dict):
        raise ValueError('清单须为 JSON 对象。')
    url = data.get('source_url')
    if classify_url(url)[1] != 'fr:visa-wizard':
        raise ValueError('source_url 须为 France-Visas 的公开 Visa Wizard 入口。')
    value = data.get('generated_on')
    try:
        generated_on = date.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        generated_on = None
    if generated_on is None or generated_on.isoformat() != value or generated_on > date.today():
        raise ValueError('generated_on 须为 YYYY-MM-DD 格式的生成日期，且不能晚于今天。')
    profile_args = data.get('profile')
    if not isinstance(profile_args, dict):
        raise ValueError('profile 须包含完整的签证申请条件。')
    try:
        profile, error = build_profile(**profile_args)
    except TypeError:
        raise ValueError('profile 含有未知字段或缺少目的地。') from None
    if error or profile.get('request_type') != 'personal':
        raise ValueError('profile 须为受支持的完整法国短期旅游签证申请条件。')
    text = data.get('text')
    if not isinstance(text, str) or not text.strip() or len(text.strip()) > MAX_TEXT_CHARS:
        raise ValueError('text 须包含 1–8000 字符的清单正文。')
    return {'source_url': url, 'generated_on': generated_on.isoformat(),
            'profile': profile, 'text': text.strip()}
