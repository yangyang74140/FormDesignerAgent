"""Internal names for new fields submitted through inline clarification."""

import random
import re
from string import ascii_lowercase, digits
from unicodedata import normalize


def _title_prefix(title):
    from ._pinyin_initials import CHARS_BY_INITIAL

    title = normalize("NFKC", title)
    unique_chars = set(title)
    initials = {char: initial for initial, chars in CHARS_BY_INITIAL.items()
                for char in unique_chars if char in chars}
    if not initials:
        return ""
    return re.sub(r"[^a-z0-9_]", "", "".join(initials.get(char, char) for char in title).lower())


def _safe_prefix(prefix):
    prefix = prefix.strip("_")
    return prefix if prefix[:1].isalpha() else "f_" + prefix


def generate_field_name(title, component, host, used_names, *, answer_key):
    from .proposal import _field_name_rules, _positive_int, _validate_field_name

    prefix_limit = _positive_int(_field_name_rules(host).get("maxLength"), 50) - 5
    component_prefix = re.sub(r"[^a-z0-9]+", "_", component.lower())
    prefixes = dict.fromkeys(filter(None, (_title_prefix(title), component_prefix)))
    # The frozen answer key keeps the randomly distributed suffix stable on replay.
    rng = random.Random(repr((answer_key, title, component)))
    if prefix_limit > 0:
        for prefix in prefixes:
            prefix = _safe_prefix(prefix)[:prefix_limit]
            for _ in range(128):
                suffix = "".join(rng.choices(ascii_lowercase + digits, k=4))
                name = f"{prefix}_{suffix}"
                try:
                    _validate_field_name(name, host, used_names)
                except ValueError:
                    continue
                used_names.add(name)
                return name
    raise ValueError(f'“{title}”无法生成符合宿主规则的唯一字段名。')
