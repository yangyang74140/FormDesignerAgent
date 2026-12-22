"""Field naming is shared by the registered inline-custom workflow."""
import hashlib
import json
import unittest
from compiler_package import load_compiler_module

field_names = load_compiler_module("field_names")


class FieldNameTests(unittest.TestCase):
    def test_pinyin_storage_preserves_complete_original_mapping(self):
        initials = load_compiler_module("_pinyin_initials").CHARS_BY_INITIAL
        canonical = json.dumps(initials, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
        self.assertEqual(len(initials), 23)
        self.assertEqual(sum(map(len, initials.values())), 44348)
        self.assertEqual(hashlib.sha256(canonical).hexdigest(),
                         "c113c7f06f8ac82cb33e96db4894e295542bbd9723da3c03f822392cef512697")

    def test_component_fallback_normalizes_component_key(self):
        name = field_names.generate_field_name("API", "Input.TextArea", {}, set(), answer_key="example")
        self.assertRegex(name, r"^input_textarea_[a-z0-9]{4}$")

    def test_generated_name_avoids_reserved_and_used_names(self):
        host = {"fieldNameRules": {"maxLength": 8, "reserved": []}}
        key = {"answer_key": "same-answer"}
        first = field_names.generate_field_name("采购数量", "NumberPicker", host, set(), **key)
        host["fieldNameRules"]["reserved"].append(first)
        names = set()
        second = field_names.generate_field_name("采购数量", "NumberPicker", host, names, **key)
        third = field_names.generate_field_name("采购数量", "NumberPicker", host, names, **key)
        self.assertEqual(len({first, second, third}), 3)
        for name in (first, second, third):
            self.assertRegex(name, r"^cgs_[a-z0-9]{4}$")
